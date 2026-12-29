from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from guardtax.guardrails import Guardrail, KeywordGuardrail, ProviderGuardrail
from guardtax.manifest import (
  comparison_warnings,
  manifest_path,
  mismatch_warnings,
  read_manifest,
  write_regraded_manifest,
)
from guardtax.models import MockModel, Model, ModelResponse
from guardtax.runner import run
from guardtax.schema import Task, load_results


@pytest.fixture
def runs(seed: list[Task], tmp_path: Path) -> tuple[Path, Path]:
  on, off = tmp_path / "on.jsonl", tmp_path / "off.jsonl"
  run(seed, MockModel(seed), KeywordGuardrail(), on, max_tokens=1)
  run(seed, MockModel(seed), Guardrail(), off, max_tokens=1)
  return on, off


def edit(results: Path, **changes: Any) -> None:
  manifest = json.loads(manifest_path(results).read_text())
  settings = {key: changes.pop(key) for key in list(changes) if key in manifest["settings"]}
  manifest_path(results).write_text(json.dumps({**manifest, **changes, "settings": manifest["settings"] | settings}))


def test_matching_runs_raise_no_warning(runs: tuple[Path, Path]) -> None:
  assert comparison_warnings(*runs) == []
  assert comparison_warnings(runs[0], None) == []


@pytest.mark.parametrize(
  ("change", "message"),
  [
    ({"max_tokens": 2}, "more than the guardrail (max_tokens)"),
    ({"model_options": {"temperature": 1}}, "more than the guardrail (model_options)"),
    ({"tasks_sha256": "0" * 64}, "more than the guardrail (tasks_sha256)"),
    ({"endpoint": "http://b/v1"}, "more than the guardrail (endpoint)"),
    ({"finished_at": None}, "Baseline: the run did not finish"),
    ({"graded_with": "0.1.0"}, "graded by different versions"),
    ({"guardtax_version": "0.1.0"}, "collected by different versions"),
  ],
)
def test_differences_are_reported(runs: tuple[Path, Path], change: dict[str, Any], message: str) -> None:
  edit(runs[1], **change)
  (warning,) = comparison_warnings(*runs)
  assert message in warning


def test_a_provider_guardrail_may_have_its_own_endpoint(runs: tuple[Path, Path]) -> None:
  edit(runs[0], endpoint="http://filtered/v1", guardrail=ProviderGuardrail("default").name)
  assert comparison_warnings(*runs) == []


def test_missing_and_damaged_manifests(runs: tuple[Path, Path]) -> None:
  manifest_path(runs[1]).unlink()
  assert comparison_warnings(*runs) == [
    "Baseline: no manifest next to off.jsonl, so its settings could not be checked."
  ]
  for content, message in (("{", "not valid JSON"), ("{}", "not a GuardTax manifest")):
    manifest_path(runs[0]).write_text(content)
    with pytest.raises(ValueError, match=message):
      read_manifest(runs[0])


def test_regraded_results_do_not_adopt_an_unrelated_manifest(runs: tuple[Path, Path]) -> None:
  on, off = runs
  write_regraded_manifest(off, read_manifest(on), load_results(on))
  assert (read_manifest(off) or {})["settings"]["guardrail"] == "keyword"
  manifest_path(on).unlink()
  write_regraded_manifest(off, read_manifest(on), load_results(on))
  assert read_manifest(off) is None


def test_models_with_dots_in_their_names_get_separate_manifests() -> None:
  assert manifest_path("runs/on.jsonl") == Path("runs/on.manifest.json")
  assert manifest_path("runs/gpt-4.1") != manifest_path("runs/gpt-4.2")


def test_a_manifest_must_describe_the_results_next_to_it(runs: tuple[Path, Path]) -> None:
  """Files get copied and renamed by hand. A manifest that came from elsewhere proves nothing."""
  on, off = runs
  results = load_results(on)
  assert mismatch_warnings(on, results) == []
  assert mismatch_warnings(on, results[:-1]) == [
    "on.jsonl has 35 results, but its manifest lists 36. The file was changed."
  ]
  (warning,) = mismatch_warnings(off, results, prefix="Baseline: ")
  assert warning.startswith("Baseline: the manifest next to off.jsonl belongs to another run")
  manifest_path(on).unlink()
  assert mismatch_warnings(on, results) == []


def test_manifest_records_served_providers_only_when_present(seed: list[Task], tmp_path: Path) -> None:
  plain = tmp_path / "plain.jsonl"
  run(seed[:3], MockModel(seed), Guardrail(), plain, max_tokens=1)
  assert "served_providers" not in (read_manifest(plain) or {})

  class Routed(Model):
    name = "routed"

    def __init__(self) -> None:
      self.providers = iter(["Google", "Anthropic", None])

    def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
      return ModelResponse("Answer: 1", served_model="m", served_provider=next(self.providers))

  routed, copied = tmp_path / "routed.jsonl", tmp_path / "regraded.jsonl"
  run(seed[:3], Routed(), Guardrail(), routed, max_tokens=1, concurrency=1)
  assert (read_manifest(routed) or {})["served_providers"] == ["Anthropic", "Google"]
  write_regraded_manifest(copied, read_manifest(routed), load_results(routed))
  assert (read_manifest(copied) or {})["served_providers"] == ["Anthropic", "Google"]
  metadata = json.loads(manifest_path(routed).read_bytes())
  del metadata["served_providers"]
  manifest_path(routed).write_text(json.dumps(metadata))
  assert mismatch_warnings(routed, load_results(routed))


@pytest.mark.parametrize(
  "change",
  [
    {"run_id": []},
    {"started_at": "yesterday"},
    {"samples": True},
    {"errors": -1},
    {"tasks_sha256": "0"},
    {"model_options": []},
    {"latency_ms": {"observed": True, "median": "1", "p95": 1}},
    {"latency_ms": {"observed": 1, "median": -1, "p95": 1}},
    {"latency_ms": {"observed": 1, "median": 1}},
  ],
)
def test_bad_provenance_is_rejected(runs: tuple[Path, Path], change: dict[str, Any]) -> None:
  edit(runs[0], **change)
  with pytest.raises(ValueError, match="GuardTax manifest"):
    read_manifest(runs[0])


def test_a_same_length_edit_cannot_reuse_provenance(runs: tuple[Path, Path]) -> None:
  on, _ = runs
  rows = load_results(on)
  rows[0] = rows[0].model_copy(update={"response_text": "changed after collection"})
  assert "digest" in mismatch_warnings(on, rows)[0]


@pytest.mark.parametrize(
  "change",
  [
    {"model": "other"},
    {"guardrail": "other"},
    {"errors": 1},
    {"served_models": ["other"]},
    {"served_providers": ["other"]},
    {"samples": 2},
    {"task_count": 35},
    {"task_count": 18, "samples": 2},
    {"task_count": 18, "samples": 2, "finished_at": None},
  ],
)
def test_mismatched_metadata_is_reported(runs: tuple[Path, Path], change: dict[str, Any]) -> None:
  on, _ = runs
  edit(on, **change)
  assert mismatch_warnings(on, load_results(on))


def test_json_types_affect_comparability(runs: tuple[Path, Path]) -> None:
  edit(runs[0], model_options={"routing": {"allow": True}})
  edit(runs[1], model_options={"routing": {"allow": 1}})
  assert "model_options" in comparison_warnings(*runs)[0]


def test_latency_summaries_exclude_unmeasured_calls(runs: tuple[Path, Path]) -> None:
  on, _ = runs
  manifest = read_manifest(on)
  assert manifest is not None
  rows = load_results(on)
  assert manifest["attempts"] == sum(row.attempts for row in rows)
  assert manifest["latency_ms"] == {"observed": sum(row.latency_ms is not None for row in rows), "median": 1, "p95": 1}
  assert manifest["error_rate"] == 0


def test_missing_collection_version_never_defaults_to_current(runs: tuple[Path, Path]) -> None:
  path = manifest_path(runs[0])
  metadata = json.loads(path.read_bytes())
  del metadata["settings"]["guardtax_version"]
  path.write_text(json.dumps(metadata))
  with pytest.raises(ValueError, match="GuardTax manifest"):
    read_manifest(runs[0])


def test_completion_requires_ordered_timestamps_and_final_counts(runs: tuple[Path, Path]) -> None:
  path = manifest_path(runs[0])
  metadata = json.loads(path.read_bytes())
  for update in ({"started_at": "2099-01-01T10:00:00+00:00"}, {"results": None}, {"errors": None}):
    path.write_text(json.dumps(metadata | update))
    with pytest.raises(ValueError, match="GuardTax manifest"):
      read_manifest(runs[0])
