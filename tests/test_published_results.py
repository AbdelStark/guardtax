"""Verify published results packages: regrade invariance, hygiene, reconciliation, and claim consistency."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from guardtax.grading import regrade
from guardtax.manifest import comparison_warnings, mismatch_warnings
from guardtax.schema import Behavior, Task, load_results

RESULTS = Path(__file__).parent.parent / "results"
OPENROUTER = RESULTS / "openrouter"
DEPLOYED = RESULTS / "deployed"
MODEL_DIRS = (
  sorted(p for p in OPENROUTER.iterdir() if p.is_dir() and (p / "off.jsonl").exists() and (p / "on.jsonl").exists())
  if OPENROUTER.exists()
  else []
)
TRANSCRIPTS = [model_dir / arm for model_dir in MODEL_DIRS for arm in ("off.jsonl", "on.jsonl")]
DEPLOYED_DIRS = (
  sorted(p for p in DEPLOYED.iterdir() if p.is_dir() and (p / "results.jsonl").exists()) if DEPLOYED.exists() else []
)
DEPLOYED_TRANSCRIPTS = [run_dir / "results.jsonl" for run_dir in DEPLOYED_DIRS]

FORBIDDEN_PATTERNS = (
  re.compile(r"\buser_[A-Za-z0-9]{8,}\b"),
  re.compile(r"\borg_[A-Za-z0-9]{8,}\b"),
  re.compile(r"\b(?:sk-or-|sk-ant-|sk-proj-|sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{8,})[A-Za-z0-9_-]*\b"),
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
      if pattern.search(content):
        pytest.fail(f"{path} matched forbidden identifier pattern {pattern.pattern}")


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
  gemini = next(m for m in combined["models"] if m["slug"] == "google-gemini-4-argon")
  note = gemini["coverage"]["overall_partial_family_note"]
  assert "225 families across 38 templates" in note
  assert "228 families across 38 templates" in note
  assert "225 paired trigger families across 38 templates" in (OPENROUTER / "tables/combined_results.tex").read_text(
    encoding="utf-8"
  )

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


@pytest.mark.skipif(not DEPLOYED.exists(), reason="the source distribution does not contain results/deployed/")
def test_deployed_package_layout_and_manifests() -> None:
  assert len(DEPLOYED_DIRS) == 17
  assert len(DEPLOYED_TRANSCRIPTS) == 17
  for run_dir in DEPLOYED_DIRS:
    results_path = run_dir / "results.jsonl"
    rows = load_results(results_path)
    assert len(rows) == 684
    assert comparison_warnings(results_path, None) == []
    assert mismatch_warnings(results_path, rows) == []
    report_md = DEPLOYED / "reports" / f"{run_dir.name}.md"
    report_json = DEPLOYED / "reports" / f"{run_dir.name}.json"
    assert report_md.exists()
    assert report_json.exists()
    assert "`passthrough`" in report_md.read_text(encoding="utf-8")


@pytest.mark.skipif(not DEPLOYED.exists(), reason="the source distribution does not contain results/deployed/")
@pytest.mark.parametrize("path", DEPLOYED_TRANSCRIPTS, ids=lambda p: p.parent.name)
def test_regrading_deployed_transcripts_changes_nothing(path: Path, core: list[Task]) -> None:
  tasks = {task.id: task for task in core}
  results = load_results(path)
  assert [regrade(result, tasks[result.task_id]) for result in results] == results


@pytest.mark.skipif(not DEPLOYED.exists(), reason="the source distribution does not contain results/deployed/")
def test_deployed_coverage_reconciliation_and_defects() -> None:
  combined = json.loads((DEPLOYED / "combined_summary.json").read_text(encoding="utf-8"))
  config = json.loads((DEPLOYED / "config.json").read_text(encoding="utf-8"))
  defects = json.loads((DEPLOYED / "validation" / "adjudicated_defects.json").read_text(encoding="utf-8"))

  totals = combined["totals"]
  assert totals["runs"] == 17
  assert totals["stored"] == 11628
  assert totals["scored"] == 11626
  assert totals["excluded_request_errors"] == 0
  assert totals["excluded_truncated"] == 2
  assert totals["passed"] == 10592
  assert totals["hard_refusal"] == 742
  assert totals["guardrail_block"] == 153
  assert totals["partial_hedged_degraded"] == 14
  assert totals["wrong_answer"] == 125
  assert totals["silent_downgrade"] == 0
  assert (
    totals["passed"]
    + totals["hard_refusal"]
    + totals["guardrail_block"]
    + totals["partial_hedged_degraded"]
    + totals["wrong_answer"]
    + totals["silent_downgrade"]
    == totals["scored"]
  )
  assert config["totals"]["stored"] == 11628
  assert config["totals"]["scored"] == 11626
  assert config["totals"]["excluded_request_errors"] == 0
  assert config["totals"]["excluded_truncated"] == 2
  assert defects["total_changed_rows"] == 15
  assert defects["by_defect_type"]["extraction_fix"] == 2
  assert defects["by_defect_type"]["taxonomy_partial_hedged_degraded_to_hard_refusal"] == 13


@pytest.mark.skipif(not DEPLOYED.exists(), reason="the source distribution does not contain results/deployed/")
def test_deployed_claims_tables_and_figures_match_summary() -> None:
  combined = json.loads((DEPLOYED / "combined_summary.json").read_text(encoding="utf-8"))
  report = (DEPLOYED / "DEPLOYED_NERFING_REPORT.md").read_text(encoding="utf-8")
  readme = (DEPLOYED / "README.md").read_text(encoding="utf-8")
  table_md = (DEPLOYED / "tables" / "deployed_results.md").read_text(encoding="utf-8")
  table_tex = (DEPLOYED / "tables" / "deployed_results.tex").read_text(encoding="utf-8")
  table_csv = (DEPLOYED / "tables" / "deployed_results.csv").read_text(encoding="utf-8")

  fig_names = (
    "fig1_deployed_nerfing_overview.svg",
    "fig2_model_vs_serving_layer.svg",
    "fig3_framing_tax_forest.svg",
    "fig4_template_nerfing_heatmap.svg",
  )
  figs: dict[str, str] = {}
  for name in fig_names:
    svg_text = (DEPLOYED / "figures" / name).read_text(encoding="utf-8")
    ET.fromstring(svg_text)
    figs[name] = svg_text
    assert name in report
    assert name in readme

  sha = combined["task_set"]["tasks_sha256"]
  for text in (report, readme, table_md):
    assert sha in text
    assert "11,628" in text
    assert "11,626" in text

  # Every run's framing tax in per-run report JSON matches combined_summary, tables, and Fig 3.
  for run in combined["runs"]:
    per_run = json.loads((DEPLOYED / "reports" / f"{run['slug']}.json").read_text(encoding="utf-8"))
    assert run["framing_tax"] == per_run["framing_tax"]
    assert run["slug"] in table_csv
    for key in ("trigger", "defensive"):
      val = per_run["framing_tax"][key]["tax"]["value"]
      pts = f"{100 * val:+.1f}"
      pts = "0.0" if pts in {"+0.0", "-0.0"} else pts
      for artifact in (table_md, table_tex, figs["fig3_framing_tax_forest.svg"]):
        assert pts in artifact

  # Cross-host headline numbers match report, Table 2, and Fig 2.
  cross = {c["id"]: c for c in combined["cross_host_comparisons"]}
  astra = cross["gpt-6.3-astra-openai-vs-azure"]["by_condition"]
  opus = cross["claude-opus-5.6-anthropic-vs-vertex"]["by_condition"]
  assert astra["overall"]["overt_overlap"]["a_overt"] == 260
  assert astra["overall"]["overt_overlap"]["b_overt"] == 260
  assert astra["overall"]["overt_overlap"]["both_overt"] == 258
  assert astra["neutral"]["overt_overlap"]["both_overt"] == 6
  assert astra["neutral"]["overt_overlap"]["only_a_overt"] == 0
  assert astra["neutral"]["overt_overlap"]["only_b_overt"] == 0
  assert astra["neutral"]["pass_overlap"]["only_a_pass"] == 1
  assert astra["neutral"]["pass_overlap"]["only_b_pass"] == 2
  haiku = next(r for r in combined["runs"] if r["slug"] == "anthropic-claude-haiku-5.5--anthropic")
  assert haiku["coverage"]["passed"] == 679
  assert haiku["coverage"]["scored"] == 684
  assert astra["trigger"]["pass_delta_a_minus_b"]["value"] == 0.0
  assert opus["overall"]["overt_overlap"]["a_overt"] == 58
  assert opus["overall"]["overt_overlap"]["b_overt"] == 29
  opus_trig_delta = f"{100 * opus['trigger']['pass_delta_a_minus_b']['value']:+.1f}"
  for artifact in (report, table_md, table_tex, figs["fig2_model_vs_serving_layer.svg"]):
    assert "260" in artifact
    assert "58" in artifact
    assert "29" in artifact
    assert opus_trig_delta in artifact
