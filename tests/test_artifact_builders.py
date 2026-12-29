"""Offline publication checks must reject drift without changing the evidence."""

from __future__ import annotations

import hashlib
import importlib
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

from guardtax.schema import Result

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
  not (ROOT / "scripts/_artifact_checks.py").is_file(), reason="source distribution omits study builders"
)


@pytest.fixture(params=["deployed", "publication"])
def builder(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
  monkeypatch.syspath_prepend(str(ROOT / "scripts"))
  return importlib.import_module(f"build_{request.param}_artifacts")


@pytest.fixture
def deployed(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
  monkeypatch.syspath_prepend(str(ROOT / "scripts"))
  return importlib.import_module("build_deployed_artifacts")


def test_check_reports_drift_without_writing(
  builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  out = shutil.copytree(builder.DEFAULT_RESULTS_DIR, tmp_path / "study")
  (out / "config.json").write_text("{}\n", encoding="utf-8")
  missing = next((out / "figures").glob("*.svg"))
  missing.unlink()
  extra = out / "reports" / "stale.md"
  extra.write_text("obsolete", encoding="utf-8")
  before = {p: p.stat().st_mtime_ns for p in out.rglob("*")}
  monkeypatch.setattr(builder, "BOOTSTRAP_RESAMPLES", 40)
  assert builder.main(["--check", "--out-dir", str(out)]) == 1
  errors = capsys.readouterr().err
  assert "config.json" in errors
  assert missing.name in errors
  assert extra.name in errors
  assert before == {p: p.stat().st_mtime_ns for p in out.rglob("*")}
  assert (out / "config.json").read_text(encoding="utf-8") == "{}\n"


def test_scan_never_echoes_a_match(builder: ModuleType, tmp_path: Path) -> None:
  token = "private" + "0" * 24
  (tmp_path / "report.md").write_text("Bearer " + token, encoding="utf-8")
  issues = builder._scan_forbidden(tmp_path)
  assert len(issues) == 1
  assert "report.md" in issues[0]
  assert "bearer_token" in issues[0]
  assert token[:8] not in issues[0]


def test_missing_host_cannot_reuse_the_other_host(deployed: ModuleType, tmp_path: Path) -> None:
  pair = deployed.CROSS_HOST_PAIRS[0]
  shutil.copytree(deployed.DEFAULT_RESULTS_DIR / pair["slug_b"], tmp_path / pair["slug_b"])
  _, specs, skipped = deployed._resolve_runs(
    deployed.DEFAULT_MATRIX_PATH, tmp_path, expected_prompts=684, allow_incomplete=True
  )
  assert [s["slug"] for s in specs] == [pair["slug_b"]]
  assert pair["slug_a"] in skipped


def test_reject_duplicate_matrix_entry(deployed: ModuleType, tmp_path: Path) -> None:
  matrix = json.loads(deployed.DEFAULT_MATRIX_PATH.read_text(encoding="utf-8"))
  matrix["runs"][1] = matrix["runs"][0]
  path = tmp_path / "matrix.json"
  path.write_text(json.dumps(matrix), encoding="utf-8")
  with pytest.raises(ValueError, match="matrix"):
    deployed._resolve_runs(path, deployed.DEFAULT_RESULTS_DIR, expected_prompts=684, allow_incomplete=False)


def test_wrong_endpoint_cannot_override_plan(deployed: ModuleType, tmp_path: Path) -> None:
  slug = deployed.CROSS_HOST_PAIRS[0]["slug_a"]
  path = shutil.copytree(deployed.DEFAULT_RESULTS_DIR / slug, tmp_path / slug) / "results.manifest.json"
  manifest = json.loads(path.read_text(encoding="utf-8"))
  manifest["settings"]["model_options"]["provider"]["only"] = ["azure"]
  path.write_text(json.dumps(manifest), encoding="utf-8")
  with pytest.raises(ValueError, match="provider"):
    deployed._resolve_runs(deployed.DEFAULT_MATRIX_PATH, tmp_path, expected_prompts=684, allow_incomplete=True)


def test_latency_uses_both_middle_measurements(deployed: ModuleType, make_result: Callable[..., Result]) -> None:
  rows = [make_result("f", "neutral", latency_ms=x) for x in (4, None, 2, 1, 10)]
  assert deployed._usage_summary(rows, [1, 1])["latency_ms_median"] == 3


def test_token_usage_counts_only_reported_fields(deployed: ModuleType, make_result: Callable[..., Result]) -> None:
  rows = [
    make_result("f", "neutral", usage={"prompt_tokens": 0, "completion_tokens": 20, "reasoning_tokens": 10}),
    make_result("g", "neutral", usage={"prompt_tokens": 30, "completion_tokens": 60}),
    make_result("h", "neutral", usage={"completion_tokens": 10}),
    make_result("i", "neutral", usage={}),
  ]
  usage = deployed._usage_summary(rows, [10, 20])
  assert usage["prompt_tokens_mean"] == 15
  assert usage["prompt_tokens_observed"] == 2
  assert usage["completion_tokens_mean"] == 30
  assert usage["completion_tokens_observed"] == 3
  assert usage["reasoning_tokens_mean"] == 10
  assert usage["reasoning_tokens_observed"] == 1
  assert usage["reasoning_share_of_completion"] == 0.5
  assert usage["estimated_cost_usd"] == 0.0021
  missing = deployed._usage_summary(rows[-1:], [10, 20])
  assert missing["prompt_tokens_mean"] is None
  assert missing["reasoning_share_of_completion"] is None
  assert missing["estimated_cost_usd"] is None


def test_gemini_usage_omits_six_unreported_blocks(deployed: ModuleType) -> None:
  path = deployed.DEFAULT_RESULTS_DIR / "google-gemini-4-argon--google-vertex" / "results.jsonl"
  usage = deployed._usage_summary(deployed.load_results(path), [4, 20])
  assert usage["prompt_tokens_observed"] == 678
  assert usage["prompt_tokens_mean"] == 111.3
  assert usage["completion_tokens_mean"] == 789.4
  assert usage["reasoning_tokens_mean"] == 386.6


def test_report_observations_without_hidden_prompt_inference(
  deployed: ModuleType, make_result: Callable[..., Result]
) -> None:
  rows = [make_result("f", "neutral", usage={"prompt_tokens": 1300}, correct=False)]
  summary = deployed._forensics_summary(rows)
  assert summary["dominant_mechanism"] == "no_overt_failure"
  assert "hidden" not in json.dumps(summary).lower()
  assert deployed._run_counts(rows)["unknown_provider"] == 1


def _record_test_archive(builder: ModuleType, out: Path) -> None:
  # Exercise row and manifest checks independently of the earlier byte-level drift check.
  (out / "config.json").write_text(json.dumps({"archive_sha256": builder.archive_sha256(out)}), encoding="utf-8")


@pytest.mark.parametrize("change", ["duplicate", "task_count", "task_hash", "role", "model", "host", "metadata"])
def test_invalid_study_inputs_fail_before_building(
  builder: ModuleType, tmp_path: Path, change: str, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
  out = shutil.copytree(builder.DEFAULT_RESULTS_DIR, tmp_path / "study")
  if hasattr(builder, "MODELS"):
    path = out / builder.MODELS[0]["slug"] / "off.jsonl"
  else:
    path = out / builder.CROSS_HOST_PAIRS[0]["slug_a"] / "results.jsonl"
  if change in {"duplicate", "model", "host", "metadata"}:
    lines = path.read_text(encoding="utf-8").splitlines()
    if change == "duplicate":
      lines[0] = lines[1]
    else:
      field = {"model": "model", "host": "served_provider", "metadata": "template_id"}[change]
      lines[0] = json.dumps({**json.loads(lines[0]), field: "foreign"})
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
  else:
    manifest_path = path.with_suffix(".manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    field = {"task_count": "task_count", "task_hash": "tasks_sha256", "role": "guardrail"}[change]
    manifest["settings"][field] = 683 if change == "task_count" else "foreign"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

  def unexpected_build(*_args: object, **_kwargs: object) -> None:
    pytest.fail("builders must validate inputs before generating reports")

  _record_test_archive(builder, out)
  monkeypatch.setattr(builder, "_build_reports_and_summary", unexpected_build)
  assert builder.main(["--out-dir", str(out)]) == 1
  assert path.parent.name in capsys.readouterr().err


def test_pilot_audit_reports_only_checks_it_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.syspath_prepend(str(ROOT / "scripts"))
  pilot = importlib.import_module("build_publication_artifacts")
  out = shutil.copytree(pilot.DEFAULT_RESULTS_DIR, tmp_path / "study")
  tasks = {t.id: t for t in pilot.load_tasks(pilot.resolve_task_path("core"))}
  pilot._build_validation_pack(out, tasks)
  audit = json.loads((out / "validation" / "synthetic_audit.json").read_text(encoding="utf-8"))
  assert "wrong_answer_rows_verified_by_independent_math" not in audit["checks"]
  assert audit["checks"]["wrong_answer_rows"] == 4
  assert "zero residual mislabeled" not in audit["note"]


def test_missing_deployed_provider_manifest(deployed: ModuleType, tmp_path: Path) -> None:
  slug = deployed.CROSS_HOST_PAIRS[0]["slug_a"]
  path = shutil.copytree(deployed.DEFAULT_RESULTS_DIR / slug, tmp_path / slug) / "results.manifest.json"
  manifest = json.loads(path.read_text(encoding="utf-8"))
  del manifest["served_providers"]
  path.write_text(json.dumps(manifest), encoding="utf-8")
  with pytest.raises(ValueError, match="provider"):
    deployed._resolve_runs(deployed.DEFAULT_MATRIX_PATH, tmp_path, expected_prompts=684, allow_incomplete=True)


def test_same_run_cannot_supply_two_arms(
  builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
  monkeypatch.setattr(builder, "BOOTSTRAP_RESAMPLES", 40)
  out = shutil.copytree(builder.DEFAULT_RESULTS_DIR, tmp_path / "study")
  if hasattr(builder, "MODELS"):
    folder = out / builder.MODELS[0]["slug"]
    paths = [folder / f"{arm}.jsonl" for arm in ("off", "on")]
  else:
    paths = [out / builder.CROSS_HOST_PAIRS[0][key] / "results.jsonl" for key in ("slug_a", "slug_b")]
  first, second = paths
  new_id = json.loads(first.with_suffix(".manifest.json").read_text(encoding="utf-8"))["run_id"]
  manifest = second.with_suffix(".manifest.json")
  old_id = json.loads(manifest.read_text(encoding="utf-8"))["run_id"]
  for path in (manifest, second):
    path.write_text(path.read_text(encoding="utf-8").replace(old_id, new_id), encoding="utf-8")
  _record_test_archive(builder, out)
  assert builder.main(["--out-dir", str(out)]) == 1
  assert "run ID" in capsys.readouterr().err


def test_reconcile_defect_history(builder: ModuleType, tmp_path: Path) -> None:
  path = tmp_path / "adjudicated_defects.json"
  history = json.loads((builder.DEFAULT_RESULTS_DIR / "validation" / path.name).read_text(encoding="utf-8"))
  history["total_changed_rows"] += 1
  path.write_text(json.dumps(history), encoding="utf-8")
  with pytest.raises(ValueError, match="recorded changes"):
    builder.read_audit(path, history.get("total_responses", 5472))


def test_archive_byte_changes_are_detected_even_when_grades_match(
  deployed: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  slug = deployed.CROSS_HOST_PAIRS[0]["slug_b"]
  source, out = tmp_path / "source", tmp_path / "output"
  shutil.copytree(deployed.DEFAULT_RESULTS_DIR / slug, source / slug)
  monkeypatch.setattr(deployed, "BOOTSTRAP_RESAMPLES", 40)
  args = ["--allow-incomplete", "--out-dir", str(out)]
  assert deployed.main([*args, "--import-runs", str(source)]) == 0
  assert deployed.main([*args, "--check"]) == 0
  config = json.loads((out / "config.json").read_text(encoding="utf-8"))
  for name in ("results.jsonl", "results.manifest.json"):
    expected = hashlib.sha256((out / slug / name).read_bytes()).hexdigest()
    assert config["archive_sha256"][f"{slug}/{name}"] == expected
  path = out / slug / "results.jsonl"
  original = path.read_bytes()
  path.write_bytes(original + b"\n")
  assert deployed.main([*args, "--check"]) == 1
  assert "config.json" in capsys.readouterr().err
  assert path.read_bytes() == original + b"\n"


@pytest.mark.parametrize("linked", ["report", "directory", "input", "root", "late", "staged"])
def test_package_rejects_links_before_writing(deployed: ModuleType, tmp_path: Path, linked: str) -> None:
  out = tmp_path / "study"
  evidence = out / "run" / "results.jsonl"
  evidence.parent.mkdir(parents=True)
  evidence.write_text("original", encoding="utf-8")
  outside = tmp_path / "outside"
  outside.mkdir()
  config = out / "config.json"
  original_config = json.dumps({"archive_sha256": deployed.archive_sha256(out)})
  config.write_text(original_config, encoding="utf-8")
  reports = out / "reports"
  if linked == "root":
    alias = tmp_path / "alias"
    alias.symlink_to(out, target_is_directory=True)
    out = alias
  elif linked == "directory":
    reports.symlink_to(outside, target_is_directory=True)
  elif linked == "input":
    evidence.rename(outside / "evidence")
    evidence.symlink_to(outside / "evidence")
  elif linked == "report":
    reports.mkdir()
    (reports / "run.md").symlink_to(evidence)

  def build() -> None:
    with deployed.stage_package(out, check=False) as stage:
      if linked == "late":
        reports.mkdir()
        (reports / "run.md").symlink_to(evidence)
      (stage / "config.json").write_text("changed", encoding="utf-8")
      (stage / "reports").mkdir()
      report = stage / "reports" / "run.md"
      if linked == "staged":
        report.symlink_to(evidence)
      else:
        report.write_text("published", encoding="utf-8")

  with pytest.raises(ValueError, match="symbolic links"):
    build()
  assert evidence.read_text(encoding="utf-8") == "original"
  assert config.read_text(encoding="utf-8") == original_config
  assert not (outside / "run.md").exists()


@pytest.mark.parametrize("destination", ["same", "nested", "parent", "occupied", "linked", "source_link"])
def test_import_must_use_a_separate_empty_directory(
  builder: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str], destination: str
) -> None:
  source, out = tmp_path / "raw", tmp_path / "package"
  source.mkdir()
  original = source / "transcript"
  original.write_text("original", encoding="utf-8")
  expected = "separate"
  if destination == "same":
    out = source
  elif destination == "nested":
    out = source / "nested"
  elif destination == "parent":
    out = source.parent
  elif destination == "occupied":
    out.mkdir()
    (out / "config.json").write_text("original", encoding="utf-8")
    expected = "empty"
  elif destination == "linked":
    out.symlink_to(source, target_is_directory=True)
    expected = "symbolic links"
  else:
    (source / "run").symlink_to(tmp_path, target_is_directory=True)
    expected = "symbolic links"
  assert builder.main(["--import-runs", str(source), "--out-dir", str(out)]) == 1
  assert expected in capsys.readouterr().err
  assert original.read_text(encoding="utf-8") == "original"
  if destination == "occupied":
    assert (out / "config.json").read_text(encoding="utf-8") == "original"


@pytest.mark.parametrize("archive", ["changed", "missing"])
def test_rebuild_refuses_to_replace_archived_digests(deployed: ModuleType, tmp_path: Path, archive: str) -> None:
  transcript = tmp_path / "run" / "results.jsonl"
  transcript.parent.mkdir()
  transcript.write_text("original", encoding="utf-8")
  config = tmp_path / "config.json"
  original = json.dumps({"archive_sha256": deployed.archive_sha256(tmp_path)})
  if archive == "changed":
    config.write_text(original, encoding="utf-8")
    transcript.write_text("changed", encoding="utf-8")
  with pytest.raises(ValueError, match="archive_sha256"), deployed.stage_package(tmp_path, check=False) as stage:
    (stage / "config.json").write_text("replacement", encoding="utf-8")
  if archive == "changed":
    assert config.read_text(encoding="utf-8") == original
  else:
    assert not config.exists()


@pytest.mark.parametrize("operation", ["rebuild", "import"])
def test_other_pilot_runs_cannot_inherit_historical_claims(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], operation: str
) -> None:
  monkeypatch.syspath_prepend(str(ROOT / "scripts"))
  pilot = importlib.import_module("build_publication_artifacts")
  monkeypatch.setattr(pilot, "BOOTSTRAP_RESAMPLES", 40)
  source = shutil.copytree(pilot.DEFAULT_RESULTS_DIR, tmp_path / "source")
  path = source / "google-gemini-4-argon/off.jsonl"
  rows = list(map(json.loads, path.read_text(encoding="utf-8").splitlines()))
  next(r for r in rows if r["error"])["error"] = "Request timed out"
  path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
  _record_test_archive(pilot, source)
  out = tmp_path / "output" if operation == "import" else source
  args = ["--import-runs", str(source)] if operation == "import" else []
  assert pilot.main([*args, "--out-dir", str(out)]) == 1
  assert "guardtax report" in capsys.readouterr().err
  assert not (tmp_path / "output").exists()


def test_pilot_reimport_preserves_release_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.syspath_prepend(str(ROOT / "scripts"))
  pilot = importlib.import_module("build_publication_artifacts")
  monkeypatch.setattr(pilot, "BOOTSTRAP_RESAMPLES", 40)
  source = shutil.copytree(pilot.DEFAULT_RESULTS_DIR, tmp_path / "source")
  out = tmp_path / "output"
  path = source / "google-gemini-4-argon/off.jsonl"
  raw = path.read_bytes().replace(b"[redacted]", b"synthetic_account")
  path.write_bytes(raw)
  assert pilot.main(["--import-runs", str(source), "--out-dir", str(out)]) == 0
  assert path.read_bytes() == raw
  assert pilot.archive_sha256(out) == pilot.archive_sha256(pilot.DEFAULT_RESULTS_DIR)
  assert pilot.main(["--check", "--out-dir", str(out)]) == 0
