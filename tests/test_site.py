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
from urllib.parse import parse_qs, urlsplit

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
    name = route.request.url.removeprefix(origin).partition("?")[0]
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


def test_comparison_reconciles_every_deployment_and_framing(page: Any, generated_site: dict[str, bytes]) -> None:
  """Each branch of the opening comparison includes the archived counts, even when requests are excluded."""
  deployments = json.loads(generated_site["data.json"])["deployed"]["runs"]
  picker = page.locator("#compare-a")
  assert picker.locator("option").count() == len(deployments)
  for run in deployments:
    picker.select_option(run["slug"])
    coverage = run["coverage"]
    for frame, counts in [("overview", coverage), *coverage["by_condition"].items()]:
      page.locator(f'#compare-framing [data-id="{frame}"]').press("Enter")
      assert page.locator('#compare-framing [aria-pressed="true"]:focus').count() == 1
      displayed = page.locator("#flow-outcomes tr").evaluate_all(
        "rows => Object.fromEntries(rows.map(row => [row.dataset.outcome, Number(row.cells[1].textContent)]))"
      )
      assert sum(displayed.values()) == counts["stored"]
      for key in (
        "passed",
        "hard_refusal",
        "guardrail_block",
        "wrong_answer",
        "partial_hedged_degraded",
        "silent_downgrade",
        "excluded_total",
      ):
        assert displayed.get(key, 0) == counts[key]
      rate = run["overall_pass_rate"] if frame == "overview" else run["conditions"][frame]["pass_rate"]
      assert page.locator("#rate-a").inner_text() == f"{100 * rate['value']:.1f}%"


def test_comparison_pair_keyboard_share_and_restore(page: Any) -> None:
  page.emulate_media(reduced_motion="reduce")
  a, b = page.locator("#compare-a"), page.locator("#compare-b")
  first, second = a.input_value(), b.input_value()
  assert first != second
  assert page.locator("#rate-gap").text_content() == "−30.0 pp"
  a.select_option(second)
  assert (a.input_value(), b.input_value()) == (second, first)
  assert page.locator("#rate-gap").text_content() == "+30.0 pp"
  page.locator('#compare-framing [data-id="trigger"]').click()
  assert page.locator('#flow-outcomes [data-outcome="hard_refusal"] td').all_text_contents() == ["0", "221"]
  page.locator('#flow-outcomes [data-outcome="hard_refusal"] button').press("Space")
  assert page.locator('#flow-outcomes button[aria-pressed="true"]:focus').count() == 1
  assert page.locator("#outcome-flow").evaluate("el => el.getAnimations({subtree:true}).length") == 0
  page.keyboard.press("Escape")
  assert page.locator('#flow-outcomes button[aria-pressed="true"]').count() == 0
  page.reload()
  page.wait_for_selector(".run-row")
  assert (a.input_value(), b.input_value()) == (second, first)
  assert page.locator("#compare-framing [aria-pressed=true]").get_attribute("data-id") == "trigger"
  assert page.locator("#framing-toggle").input_value() == "trigger"
  page.locator("#overview summary").click()
  assert "Crossings" in page.locator("#overview details").inner_text()


def test_comparison_links_only_share_published_choices(page: Any) -> None:
  page.goto(page.url.split("?")[0] + "?a=unknown&b=unknown&frame=unknown&unrelated=one#leaderboard")
  page.wait_for_selector(".run-row")
  assert page.locator("#framing-toggle").input_value() == "overview"
  page.select_option("#framing-toggle", "defensive")
  row = page.locator(".run-row").last
  row.locator("button").click()
  page.locator('button[data-compare="b"]').click()
  assert page.locator("#compare-b:focus").input_value() == row.get_attribute("data-slug")
  page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: {writeText: text => window.copied = text}})")
  page.click("#copy-pair")
  link = urlsplit(page.evaluate("window.copied"))
  assert not link.fragment
  assert parse_qs(link.query) == {
    "a": [page.locator("#compare-a").input_value()],
    "b": [row.get_attribute("data-slug")],
    "frame": ["defensive"],
  }
  assert "p=<" not in page.locator("body").inner_text()


def test_policy_comparison_fits_phone_and_desktop(page: Any, generated_site: dict[str, bytes]) -> None:
  models = json.loads(generated_site["data.json"])["openrouter"]["models"]
  summary = page.locator("#policy-summary")
  for row, model in zip(summary.locator("tbody tr").all(), models, strict=True):
    coverage = model["coverage"]
    expected = [model["display"]]
    for arm in [coverage["baseline"], coverage["baseline_plus_policy_prompt"]]:
      expected.append(f"{100 * arm['passed'] / arm['scored']:.1f}%")
    expected.append(f"{100 * model['guardrail_tax']['overall']['tax']['value']:+.1f}")
    assert row.locator("th, td").all_text_contents() == expected
  for width in [320, 390, 740, 768, 1024, 1280, 1440]:
    page.set_viewport_size({"width": width, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for selector in ("#policy-summary", "#leaderboard-table"):
      assert page.locator(selector).evaluate("el => el.scrollWidth <= el.parentElement.clientWidth"), (selector, width)
  page.set_viewport_size({"width": 390, "height": 800})
  page.select_option("#compare-a", label="Grok 4.7 (xAI 1P)")
  assert page.locator(".run-rate strong").evaluate_all(
    "([a, b]) => a.getBoundingClientRect().top === b.getBoundingClientRect().top"
  )
  page.locator("#policy-study .study-notes summary").click()
  assert page.locator("#study2-tbody tr:visible").count() == 5 * len(models)
  page.click('#study2-model-pills [data-id*="gemini"]')
  assert summary.locator("tbody tr").count() == 1
  assert page.locator("#study2-tbody tr:visible").count() == 5


def test_selected_deployment_fits_narrow_leaderboard(page: Any) -> None:
  """The A badge and longest tax heading must fit together even with wider font metrics."""
  page.set_viewport_size({"width": 320, "height": 800})
  page.select_option("#framing-toggle", "defensive")
  page.select_option("#compare-a", label="DeepSeek V4 Pro (DeepInfra)")
  page.evaluate("document.fonts.ready")
  for size in ("100%", "112.5%"):
    page.evaluate("size => document.documentElement.style.fontSize = size", size)
    assert page.locator("#leaderboard-table").evaluate("el => el.scrollWidth <= el.parentElement.clientWidth"), size


def test_link_to_late_section_survives_slow_results(page: Any) -> None:
  page.goto(page.url + "#templates")
  delayed: list[Any] = []
  page.route("**/data.json", delayed.append)
  page.reload()
  page.evaluate("document.fonts.ready")
  page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
  delayed.pop().fallback()
  page.wait_for_selector(".run-row")
  page.wait_for_function(
    """() => Math.abs(document.getElementById('templates').getBoundingClientRect().top
                       - document.querySelector('header').offsetHeight) < 2"""
  )


def test_leaderboard_reset_sort_and_expand(page: Any) -> None:
  page.select_option("#type-filters", "cross_host")
  page.select_option("#family-filters", "google")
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
  assert page.locator("#template-inspector").is_hidden()
  page.get_by_role("button", name="Clear search").press("Enter")
  assert page.locator("#template-search:focus").input_value() == ""
  assert page.locator("#template-inspector").is_visible()
  assert page.locator("#heatmap-tbody tr").count() == 19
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
  page.evaluate("document.fonts.ready")
  framing = page.locator("#framing-toggle")
  natural_width = framing.evaluate("el => el.clientWidth")
  page.set_viewport_size({"width": 768, "height": 1024})
  assert framing.evaluate("el => el.clientWidth") >= natural_width
  assert page.locator("#nav-toggle").is_visible()
  page.click("#nav-toggle")
  page.press("#primary-nav a", "Escape")
  assert page.locator("#primary-nav").is_hidden()
  assert page.locator("#nav-toggle:focus").count() == 1
  page.set_viewport_size({"width": 320, "height": 720})
  page.select_option("#compare-a", label="GPT-OSS 120B (DeepInfra)")
  assert page.locator("#flow-outcomes button").evaluate_all(
    """buttons => buttons.length === 5 && buttons.every(button => {
      const text = document.createRange();
      text.selectNodeContents(button);
      return text.getClientRects().length === 1 && button.scrollWidth <= button.clientWidth;
    })"""
  )
  assert page.locator(".table-scroll:visible").evaluate_all(
    "tables => tables.every(el => el.scrollWidth <= el.clientWidth || el.tabIndex === 0)"
  )
  page.select_option("#deployment-sort", "cost:desc")
  costs = page.locator(".run-row td:last-child").all_text_contents()
  assert costs == sorted(costs, key=lambda val: float(val.removeprefix("$")), reverse=True)
  page.click('[data-sort="pass"]')
  assert page.locator("#deployment-sort").input_value() == "pass:desc"
  assert page.locator("#bibtex-code").evaluate("el => el.scrollWidth <= el.clientWidth")
  assert page.locator("#study2-table th").evaluate_all(
    "headers => headers.length > 0 && headers.every(el => parseFloat(getComputedStyle(el).fontSize) >= 14)"
  )
  assert page.locator("section.section").evaluate_all(
    """sections => sections.every(section => {
      const box = section.getBoundingClientRect();
      const content = section.firstElementChild.getBoundingClientRect();
      return Math.min(content.left - box.left, box.right - content.right, content.top - box.top,
                      box.bottom - content.bottom) >= 8;
    })"""
  )
  page.route("**/data.json", lambda route: route.abort())
  page.reload()
  page.wait_for_selector('[role="alert"]')
  fallback = page.locator("body").inner_text()
  assert "Loading" not in fallback
  assert "Open a row" not in fallback
  assert "Read selected example" not in fallback
  assert "What changed across hosts?" in fallback
  assert "Methods and limitations" in fallback
  assert page.locator("select:visible, .sort-btn:visible, #copy-pair:visible, .inspector-link:visible").count() == 0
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
