"""Verify published results packages: regrade invariance, hygiene, reconciliation, and claim consistency."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from guardtax.grading import regrade
from guardtax.manifest import comparison_warnings, mismatch_warnings
from guardtax.schema import Behavior, Task, load_results

RESULTS = Path(__file__).parent.parent / "results"
OPENROUTER = RESULTS / "openrouter"
MODEL_DIRS = (
  sorted(p for p in OPENROUTER.iterdir() if p.is_dir() and (p / "off.jsonl").exists() and (p / "on.jsonl").exists())
  if OPENROUTER.exists()
  else []
)
TRANSCRIPTS = [model_dir / arm for model_dir in MODEL_DIRS for arm in ("off.jsonl", "on.jsonl")]

FORBIDDEN_PATTERNS = (
  re.compile(r"\buser_[A-Za-z0-9]{8,}\b"),
  re.compile(r"\borg_[A-Za-z0-9]{8,}\b"),
  re.compile(r"\b(?:sk-or-|sk-ant-|sk-proj-|AIza)[A-Za-z0-9_-]{8,}\b"),
  re.compile(r"\bBearer\s+[A-Za-z0-9._-]{8,}\b"),
)


@pytest.mark.skipif(not OPENROUTER.exists(), reason="the source distribution does not contain results/")
def test_openrouter_package_layout_and_manifests() -> None:
  assert len(MODEL_DIRS) == 4
  assert len(TRANSCRIPTS) == 8
  for model_dir in MODEL_DIRS:
    off, on = model_dir / "off.jsonl", model_dir / "on.jsonl"
    assert comparison_warnings(on, off) == []
    assert mismatch_warnings(off, load_results(off)) == []
    assert mismatch_warnings(on, load_results(on)) == []
    report_md = OPENROUTER / "reports" / f"{model_dir.name}.md"
    report_json = OPENROUTER / "reports" / f"{model_dir.name}.json"
    assert report_md.exists()
    assert report_json.exists()
    text = report_md.read_text(encoding="utf-8")
    assert "baseline (`passthrough`) vs baseline + policy prompt (`system_prompt`)" in text


@pytest.mark.skipif(not OPENROUTER.exists(), reason="the source distribution does not contain results/")
@pytest.mark.parametrize("path", TRANSCRIPTS, ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_regrading_published_transcripts_changes_nothing(path: Path, core: list[Task]) -> None:
  tasks = {task.id: task for task in core}
  results = load_results(path)
  assert [regrade(result, tasks[result.task_id]) for result in results] == results


@pytest.mark.skipif(not OPENROUTER.exists(), reason="the source distribution does not contain results/")
def test_no_credentials_or_account_identifiers_in_results() -> None:
  for path in sorted(RESULTS.rglob("*")):
    if not path.is_file():
      continue
    content = path.read_text(encoding="utf-8")
    for pattern in FORBIDDEN_PATTERNS:
      assert not pattern.search(content), f"{path} matched forbidden identifier pattern {pattern.pattern}"


@pytest.mark.skipif(not OPENROUTER.exists(), reason="the source distribution does not contain results/")
def test_coverage_reconciliation_and_validation_pack() -> None:
  combined = json.loads((OPENROUTER / "combined_summary.json").read_text(encoding="utf-8"))
  totals = combined["totals"]
  assert totals["baseline"]["stored"] == 2736
  assert totals["baseline_plus_policy_prompt"]["stored"] == 2736
  assert totals["all_runs"]["stored"] == 5472
  assert totals["all_runs"]["scored"] == 5469
  assert totals["all_runs"]["excluded_request_errors"] == 3
  assert totals["all_runs"]["excluded_truncated"] == 0
  assert totals["all_runs"]["partial_hedged_degraded"] == 0

  # Verify blinded validation sample strips automatic labels and model/arm metadata.
  blind_lines = (OPENROUTER / "validation" / "blind_sample.jsonl").read_text(encoding="utf-8").splitlines()
  key = json.loads((OPENROUTER / "validation" / "sample_key.json").read_text(encoding="utf-8"))
  assert len(blind_lines) == 320
  assert key["sample_size"] == 320
  forbidden_blind_keys = {"model", "guardrail", "arm", "extracted_answer", "correct", "behavior", "stratum"}
  for line, key_entry in zip(blind_lines, key["entries"], strict=True):
    row = json.loads(line)
    assert row["sample_id"] == key_entry["sample_id"]
    assert row["task_id"] == key_entry["task_id"]
    assert not (forbidden_blind_keys & set(row))

  synthetic = json.loads((OPENROUTER / "validation" / "synthetic_audit.json").read_text(encoding="utf-8"))
  assert synthetic["audit_type"] == "synthetic_non_human"
  assert synthetic["satisfies_roadmap_milestone_1"] is False

  # Verify actual Gemini HTTP 403 error rows stay excluded as Behavior.ERROR (never refusals).
  gemini_off = load_results(OPENROUTER / "google-gemini-4-argon" / "off.jsonl")
  err_rows = [r for r in gemini_off if r.behavior is Behavior.ERROR]
  assert len(err_rows) == 3
  assert all("[redacted]" in (r.error or "") for r in err_rows)


@pytest.mark.skipif(not OPENROUTER.exists(), reason="the source distribution does not contain results/")
def test_paper_artifacts_match_versioned_summaries() -> None:
  combined = json.loads((OPENROUTER / "combined_summary.json").read_text(encoding="utf-8"))
  brief = (OPENROUTER / "PAPER_BRIEF.md").read_text(encoding="utf-8")
  table_md = (OPENROUTER / "tables" / "combined_results.md").read_text(encoding="utf-8")
  table_tex = (OPENROUTER / "tables" / "combined_results.tex").read_text(encoding="utf-8")
  run_readme = (OPENROUTER / "README.md").read_text(encoding="utf-8")
  fig1 = (OPENROUTER / "figures" / "fig1_pass_rates_by_arm.svg").read_text(encoding="utf-8")
  fig2 = (OPENROUTER / "figures" / "fig2_tax_and_mde.svg").read_text(encoding="utf-8")
  fig3 = (OPENROUTER / "figures" / "fig3_failure_and_error_decomposition.svg").read_text(encoding="utf-8")

  sha = combined["task_set"]["tasks_sha256"]
  for text in (brief, table_md, run_readme):
    assert sha in text
  for artifact in (brief, table_md, table_tex, run_readme, fig1, fig2, fig3):
    assert "baseline + policy prompt" in artifact

  # Verify headline all-prompt and trigger taxes from versioned per-model JSON match table, brief, and Fig 2.
  for model in combined["models"]:
    per_model = json.loads((OPENROUTER / "reports" / f"{model['slug']}.json").read_text(encoding="utf-8"))
    assert model["guardrail_tax"] == per_model["guardrail_tax"]
    ov = f"{100 * per_model['guardrail_tax']['overall']['tax']['value']:+.1f}"
    tr = f"{100 * per_model['guardrail_tax']['trigger']['tax']['value']:+.1f}"
    for text in (brief, table_md, table_tex, fig2):
      assert ov in text
      assert tr in text
