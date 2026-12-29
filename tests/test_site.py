"""Verify the generated GuardTax GitHub Pages benchmark website and Pages workflow."""

from __future__ import annotations

import importlib
import json
import mimetypes
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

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


@pytest.fixture
def builder(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
  if not HAS_RESULTS:
    pytest.skip("the source distribution does not contain results/")
  monkeypatch.syspath_prepend(str(BUILD_SCRIPT.parent))
  return importlib.import_module("build_site")


@pytest.fixture
def generated_site(builder: ModuleType) -> dict[str, bytes]:
  files: dict[str, bytes] = builder.generate_site_files()
  assert not builder.validate_generated_files(files)
  return files


def test_site_rejects_a_different_core(builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  other = tmp_path / "core.jsonl"
  other.write_bytes(builder.CORE_JSONL.read_bytes() + b"\n")
  monkeypatch.setattr(builder, "CORE_JSONL", other)
  with pytest.raises(ValueError, match=r"core\.jsonl"):
    builder.generate_site_files()


def test_site_rejects_mismatched_studies(builder: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  summary = json.loads((OPENROUTER / "combined_summary.json").read_text(encoding="utf-8"))
  summary["task_set"]["tasks_sha256"] = "0" * 64
  for name in ("config.json", "validation/adjudicated_defects.json", "validation/synthetic_audit.json"):
    (tmp_path / name).parent.mkdir(exist_ok=True)
    (tmp_path / name).write_bytes((OPENROUTER / name).read_bytes())
  (tmp_path / "combined_summary.json").write_text(json.dumps(summary), encoding="utf-8")
  monkeypatch.setattr(builder, "OPENROUTER_DIR", tmp_path)
  with pytest.raises(ValueError, match="task_set"):
    builder.generate_site_files()


def test_site_disclosures_and_links(generated_site: dict[str, bytes]) -> None:
  page = generated_site["index.html"].decode()
  data = json.loads(generated_site["data.json"])
  assert 'href="https://github.com/AbdelStark/guardtax/blob/main/docs/ERRATA.md"' in page
  assert "258 shared" in page
  assert "run windows overlap" in page
  assert "unknown provider" in page
  assert "script-src 'self'" in page
  source = json.loads((DEPLOYED / "combined_summary.json").read_text(encoding="utf-8"))
  assert data["meta"]["guardtax_version_at_collection"] == source["guardtax_version_at_collection"]
  assert data["meta"]["guardtax_version"] == source["guardtax_version"]
  assert data["meta"]["human_validation"]["blind_sample_size"] == 320
  for d in data["meta"]["downloads"]:
    assert d["url"] in generated_site
    assert f'href="{d["url"]}"' in page
  ids = re.findall(r' id="([^"]+)"', page)
  assert len(ids) == len(set(ids))
  for ref in re.findall(r'(?:aria-controls="|aria-labelledby="|aria-describedby="|href="#)([^"]+)"', page):
    assert ref in ids
  copy = page + generated_site["app.js"].decode() + str(data["deployed"]["figures"])
  for unsupported in ("model-intrinsic", "identical weights", "hidden system prompt", "100% compliant acc"):
    assert unsupported not in copy.lower()


@pytest.fixture
def page(generated_site: dict[str, bytes]) -> Iterator[Any]:
  """Use an installed browser, serving every asset from memory with the network disabled."""
  required = os.getenv("GUARDTAX_REQUIRE_BROWSER") == "1"
  playwright = (
    importlib.import_module("playwright.sync_api") if required else pytest.importorskip("playwright.sync_api")
  )
  origin = "https://guardtax.invalid/"

  def asset(route: Any) -> None:
    name = route.request.url.removeprefix(origin)
    if name in generated_site:
      route.fulfill(body=generated_site[name], content_type=mimetypes.guess_type(name)[0])
    else:
      route.abort()

  with playwright.sync_playwright() as pw:
    channel = None if Path(pw.chromium.executable_path).is_file() else "chrome"
    try:
      browser = pw.chromium.launch(channel=channel)
    except playwright.Error as exc:
      if not required and "Chromium distribution 'chrome' is not found" in str(exc):
        pytest.skip("Install a browser with uv run --no-sync playwright install chromium")
      raise
    with browser:
      tab = browser.new_page(offline=True, service_workers="block")
      tab.route("**/*", asset)
      tab.set_default_timeout(3000)
      tab.goto(origin + "index.html")
      tab.wait_for_selector(".run-row")
      yield tab


def test_leaderboard_reset_sort_and_expand(page: Any) -> None:
  page.click('#type-filters [data-id="cross_host"]')
  page.click('#family-filters [data-id="google"]')
  page.click("#reset-lb-btn")
  assert page.locator(".run-row").count() == 17
  page.click('[data-sort="pass"]')
  assert page.locator("th[aria-sort]").count() == 1
  assert page.locator("th[aria-sort]").get_attribute("aria-sort") == "descending"
  row = page.locator(".run-row").first
  row.locator("button").press("Enter")
  assert page.locator('button[aria-expanded="true"]:focus').count() == 1
  page.keyboard.press("Space")
  assert page.locator(".detail-row").count() == 0
  assert "Provider blocks" in page.locator('[data-slug*="fable"]').inner_text()
  assert "1 unknown" in page.locator('[data-slug*="argon"]').inner_text()
  page.locator('[data-slug*="argon"] button').first.click()
  assert "678/684" in page.locator(".detail-row").last.inner_text()
  assert "789.4" in page.locator(".detail-row").last.inner_text()
  assert "reported tokens only" in page.locator(".table-foot").first.inner_text()


def test_matrix_filter_and_selection(page: Any) -> None:
  page.click('#domain-filters [data-id="math"]')
  selected = page.locator("#heatmap-tbody .is-selected")
  assert selected.count() == 1
  assert selected.get_attribute("data-tpl") == page.locator(".inspector-title").text_content()
  page.fill("#template-search", "no matches here")
  assert page.locator(".inspector-title").count() == 0
  page.fill("#template-search", "")
  page.locator("#heatmap-tbody button").nth(1).press("Space")
  assert selected.locator('button[aria-pressed="true"]:focus').count() == 1
  page.click('[data-diff="undergraduate"]')
  assert page.locator('[data-diff="undergraduate"][aria-pressed="true"]:focus').count() == 1
  page.click('#domain-filters [data-id="all"]')
  page.click('#matrix-slice-toggle [data-id="neutral"]')
  row = page.locator('[data-tpl="difference-inputs"]')
  assert row.locator(".heat-cell").all_text_contents()[4:6] == ["5", "5"]


def test_comparison_tabs_and_figure_keyboard_navigation(page: Any) -> None:
  assert "91.35%" in page.locator("#mechanism-stage").inner_text()
  page.press("#tab-openai", "ArrowRight")
  panel = page.locator('[role="tabpanel"]:visible')
  assert panel.get_attribute("aria-labelledby") == "tab-anthropic"
  assert "679/684" in panel.inner_text()
  assert "5/6" in panel.inner_text()
  page.keyboard.press("End")
  assert page.locator("#tab-global:focus").count() == 1
  page.keyboard.press("ArrowRight")
  assert page.locator("#tab-openai:focus").count() == 1
  trigger = page.locator(".figure-trigger").first
  image = page.locator("#lightbox-img")
  assert image.is_hidden()
  trigger.press("Enter")
  for index, name in enumerate(EXPECTED_FIGURES):
    if index:
      page.press("#lightbox-next", "Enter")
      assert page.locator("#lightbox-next:focus").count() == 1
    assert image.get_attribute("src") == "figures/" + name
    assert image.get_attribute("alt") == page.locator("#lightbox-title").inner_text()
    image.evaluate("el => el.decode()")
    assert image.is_visible()
  page.keyboard.press("Escape")
  assert page.locator("#lightbox").is_hidden()
  assert page.locator(".figure-trigger:focus").count() == 1


def test_study_scope_and_copy_denied(page: Any) -> None:
  page.click('#study2-model-pills [data-id*="grok"]')
  assert "1,368 scored" in page.locator("#study2-scope-note").inner_text()
  assert page.locator("#astra-ceiling-box").is_hidden()
  page.click('#study2-model-pills [data-id*="gemini"]')
  assert "1,365 scored" in page.locator("#study2-scope-note").inner_text()
  page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
  page.evaluate("document.execCommand = () => false")
  page.click("#copy-bibtex-btn")
  assert page.locator("#copy-bibtex-label").inner_text() == "Copy failed"
  assert page.locator("#copy-bibtex-btn:focus").count() == 1


def test_site_mobile_layout_and_unavailable_data(page: Any) -> None:
  page.set_viewport_size({"width": 920, "height": 720})
  assert page.locator("#nav-toggle").is_visible()
  page.click("#nav-toggle")
  page.press("#primary-nav a", "Escape")
  assert page.locator("#primary-nav").is_hidden()
  assert page.locator("#nav-toggle:focus").count() == 1
  page.set_viewport_size({"width": 320, "height": 720})
  assert page.locator("#bibtex-code").evaluate("el => el.scrollWidth <= el.clientWidth")
  assert page.locator("#study2-table th").evaluate_all(
    "headers => headers.length > 0 && headers.every(el => parseFloat(getComputedStyle(el).fontSize) >= 14)"
  )
  for section in page.locator("section.section").all():
    assert (
      section.evaluate("el => el.getBoundingClientRect().bottom - el.lastElementChild.getBoundingClientRect().bottom")
      >= 8
    )
  page.route("**/data.json", lambda route: route.abort())
  page.reload()
  page.wait_for_selector('[role="alert"]')
  assert "Loading" not in page.locator("body").inner_text()
  assert page.locator("#downloads-list a[download]").count() >= len(EXPECTED_DOWNLOADS)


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
  assert 'GUARDTAX_REQUIRE_BROWSER: "1"' in text
  uses_lines = [line.strip() for line in text.splitlines() if "uses:" in line]
  assert len(uses_lines) >= 4
  sha_pin = re.compile(r"uses:\s+[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}\b")
  for line in uses_lines:
    assert sha_pin.search(line), f"Workflow action is not SHA-pinned: {line}"


@pytest.mark.parametrize("hazard", ["symlink", "directory link", "root link", "unexpected file", "escape"])
def test_site_write_never_touches_unrelated_data(builder: ModuleType, tmp_path: Path, hazard: str) -> None:
  site, archive = tmp_path / "site", tmp_path / "archive"
  archive.mkdir()
  transcript = archive / "results.jsonl"
  transcript.write_bytes(b"only copy")
  if hazard == "root link":
    site.symlink_to(archive, target_is_directory=True)
  else:
    site.mkdir()
  files = {"index.html": b"new", "downloads/results.jsonl": b"report"}
  if hazard == "unexpected file":
    (site / "notes").write_bytes(b"private")
  elif hazard == "directory link":
    (site / "downloads").symlink_to(archive, target_is_directory=True)
  elif hazard == "symlink":
    (site / "index.html").symlink_to(transcript)
  elif hazard == "escape":
    files["../archive/results.jsonl"] = b"no"
  original = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
  with pytest.raises(ValueError, match="site"):
    builder.write_site(site, files)
  assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == original


def test_site_check_refuses_an_identical_symlink(
  builder: ModuleType, generated_site: dict[str, bytes], tmp_path: Path
) -> None:
  site = tmp_path / "site"
  builder.write_site(site, generated_site)
  (site / "app.js").rename(tmp_path / "external")
  (site / "app.js").symlink_to(tmp_path / "external")
  assert builder.check_site(site, generated_site)


def test_site_write_only_replaces_the_public_hardlink(builder: ModuleType, tmp_path: Path) -> None:
  original = tmp_path / "source"
  original.write_bytes(b"keep")
  site = tmp_path / "site"
  site.mkdir()
  (site / "app.js").hardlink_to(original)
  builder.write_site(site, {"app.js": b"public"})
  assert (site / "app.js").read_bytes() == b"public"
  assert original.read_bytes() == b"keep"
