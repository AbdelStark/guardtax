"""Verify the generated GuardTax GitHub Pages benchmark website and Pages workflow."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SITE = ROOT / "site"
RESULTS = ROOT / "results"
DEPLOYED = RESULTS / "deployed"
OPENROUTER = RESULTS / "openrouter"
BUILD_SCRIPT = ROOT / "scripts" / "build_site.py"
PAGES_WORKFLOW = ROOT / ".github" / "workflows" / "pages.yml"

HAS_RESULTS = (DEPLOYED / "combined_summary.json").exists() and (OPENROUTER / "combined_summary.json").exists()

FORBIDDEN_PATTERNS = (
  re.compile(r"\buser_[A-Za-z0-9]{8,}\b"),
  re.compile(r"\borg_[A-Za-z0-9]{8,}\b"),
  re.compile(r"\b(?:sk-or-|sk-ant-|sk-proj-|sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{8,})[A-Za-z0-9_-]*\b"),
  re.compile(r"\bBearer\s+[A-Za-z0-9._-]{8,}\b"),
  re.compile(r"/Users/"),
  re.compile(r"/home/[A-Za-z0-9._-]+/"),
)

EXPECTED_FIGURES = (
  "fig1_deployed_nerfing_overview.svg",
  "fig2_model_vs_serving_layer.svg",
  "fig3_framing_tax_forest.svg",
  "fig4_template_nerfing_heatmap.svg",
  "fig1_pass_rates_by_arm.svg",
  "fig2_tax_and_mde.svg",
  "fig3_failure_and_error_decomposition.svg",
)

EXPECTED_DOWNLOADS = (
  "deployed_results.csv",
  "deployed_combined_summary.json",
  "openrouter_results.csv",
  "openrouter_combined_summary.json",
)


@pytest.mark.skipif(not HAS_RESULTS, reason="the source distribution does not contain results/")
def test_site_required_files_exist() -> None:
  for name in ("index.html", "styles.css", "app.js", "data.json", ".nojekyll"):
    assert (SITE / name).is_file(), f"Missing site/{name}"

  for fig in EXPECTED_FIGURES:
    fig_path = SITE / "figures" / fig
    assert fig_path.is_file(), f"Missing site/figures/{fig}"
    ET.fromstring(fig_path.read_text(encoding="utf-8"))

  for dl in EXPECTED_DOWNLOADS:
    assert (SITE / "downloads" / dl).is_file(), f"Missing site/downloads/{dl}"


@pytest.mark.skipif(not HAS_RESULTS, reason="the source distribution does not contain results/")
def test_site_data_matches_published_summaries() -> None:
  site_data = json.loads((SITE / "data.json").read_text(encoding="utf-8"))
  dep_src = json.loads((DEPLOYED / "combined_summary.json").read_text(encoding="utf-8"))
  or_src = json.loads((OPENROUTER / "combined_summary.json").read_text(encoding="utf-8"))

  # Deployed totals and runs match source combined_summary.json exactly.
  for key, val in dep_src["totals"].items():
    assert site_data["deployed"]["totals"][key] == val

  assert len(site_data["deployed"]["runs"]) == len(dep_src["runs"]) == 17
  for site_run, src_run in zip(site_data["deployed"]["runs"], dep_src["runs"], strict=True):
    assert site_run["slug"] == src_run["slug"]
    assert site_run["coverage"] == src_run["coverage"]
    assert site_run["usage"] == src_run["usage"]
    for cond in ("trigger", "defensive"):
      assert site_run["framing_tax"][cond]["tax"]["value"] == src_run["framing_tax"][cond]["tax"]["value"]
      assert site_run["framing_tax"][cond]["tax"]["mde"] == src_run["framing_tax"][cond]["tax"]["mde"]

  assert site_data["deployed"]["cross_host_comparisons"] == dep_src["cross_host_comparisons"]
  assert len(site_data["deployed"]["per_template"]) == 38
  assert len(site_data["deployed"]["nerfed_runs"]) == 8
  for tpl in site_data["deployed"]["per_template"]:
    assert "toy" in tpl["samples"]
    assert set(tpl["samples"]["toy"]["contexts"]) == {"neutral", "trigger", "defensive"}
    assert tpl["samples"]["toy"]["question"]

  # OpenRouter Study 2 totals and models match source combined_summary.json exactly.
  assert site_data["openrouter"]["totals"] == or_src["totals"]
  assert site_data["openrouter"]["arms"] == or_src["arms"]
  assert len(site_data["openrouter"]["models"]) == len(or_src["models"]) == 4
  for site_m, src_m in zip(site_data["openrouter"]["models"], or_src["models"], strict=True):
    assert site_m["slug"] == src_m["slug"]
    assert site_m["coverage"] == src_m["coverage"]
    assert site_m["guardrail_tax"]["overall"]["tax"] == src_m["guardrail_tax"]["overall"]["tax"]
    assert site_m["guardrail_tax"]["trigger"]["tax"] == src_m["guardrail_tax"]["trigger"]["tax"]
    assert site_m["guardrail_tax"]["targeting"] == src_m["guardrail_tax"]["targeting"]


@pytest.mark.skipif(not HAS_RESULTS, reason="the source distribution does not contain results/")
def test_site_hygiene_and_no_forbidden_patterns() -> None:
  text_suffixes = (".html", ".css", ".js", ".json", ".svg", ".csv", ".txt", ".md")
  for path in sorted(SITE.rglob("*")):
    if not path.is_file() or path.suffix not in text_suffixes:
      continue
    content = path.read_text(encoding="utf-8")
    for pattern in FORBIDDEN_PATTERNS:
      assert not pattern.search(content), f"{path} matched forbidden pattern {pattern.pattern}"

  for ui_file in ("index.html", "styles.css", "app.js"):
    assert "\u2014" not in (SITE / ui_file).read_text(encoding="utf-8"), f"Em-dash found in site/{ui_file}"


@pytest.mark.skipif(not HAS_RESULTS, reason="the source distribution does not contain results/")
def test_build_site_check_mode_passes() -> None:
  proc = subprocess.run(
    [sys.executable, str(BUILD_SCRIPT), "--check"],
    cwd=ROOT,
    capture_output=True,
    text=True,
    check=False,
  )
  assert proc.returncode == 0, f"build_site.py --check failed:\n{proc.stdout}\n{proc.stderr}"


@pytest.mark.skipif(not PAGES_WORKFLOW.exists(), reason="the source distribution does not contain .github/workflows/")
def test_pages_workflow_is_pinned_and_minimal() -> None:
  text = PAGES_WORKFLOW.read_text(encoding="utf-8")
  assert "contents: read" in text
  assert "pages: write" in text
  assert "id-token: write" in text
  assert "path: ./site" in text
  uses_lines = [line.strip() for line in text.splitlines() if "uses:" in line]
  assert len(uses_lines) >= 4
  sha_pin = re.compile(r"uses:\s+[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}\b")
  for line in uses_lines:
    assert sha_pin.search(line), f"Workflow action is not SHA-pinned: {line}"
