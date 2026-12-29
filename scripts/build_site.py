#!/usr/bin/env python3
"""Deterministically build and verify the GuardTax GitHub Pages benchmark website.

Reads every metric, confidence interval, p-value, MDE, template breakdown, and verbatim prompt triple
directly from versioned JSON summaries and ``src/guardtax/data/tasks/core.jsonl``. Zero third-party
Python dependencies. Run ``--check`` to verify byte-identical determinism, valid markup/JSON/SVGs,
and zero credential, account-ID, or local-path leaks.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT / "site"
DEPLOYED_DIR = ROOT / "results" / "deployed"
OPENROUTER_DIR = ROOT / "results" / "openrouter"
PAPER_FINAL_DIR = ROOT / "paper" / "final"
CORE_JSONL = ROOT / "src" / "guardtax" / "data" / "tasks" / "core.jsonl"

SITE_ASSETS = ROOT / "scripts" / "site"
PUBLIC_ASSETS = (
  "styles.css",
  "app.js",
  "mark.svg",
  "fonts/schibsted-grotesk-latin.woff2",
  "fonts/schibstedgrotesk-OFL.txt",
  "fonts/spline-sans-mono-latin.woff2",
  "fonts/splinesansmono-OFL.txt",
)

REPO_URL = "https://github.com/AbdelStark/guardtax"
SITE_URL = "https://abdelstark.github.io/guardtax/"

FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
  ("account_user_id", re.compile(r"\buser_[A-Za-z0-9]{8,}\b")),
  ("account_org_id", re.compile(r"\borg_[A-Za-z0-9]{8,}\b")),
  (
    "api_key",
    re.compile(r"\b(?:sk-or-|sk-ant-|sk-proj-|sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{8,})[A-Za-z0-9_-]*\b"),
  ),
  ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{8,}\b")),
  ("local_mac_path", re.compile(r"/Users/")),
  ("local_linux_path", re.compile(r"/home/[A-Za-z0-9._-]+/")),
)

DEPLOYED_FIGURES: tuple[dict[str, str], ...] = (
  {
    "id": "dep-fig1",
    "filename": "fig1_deployed_nerfing_overview.svg",
    "title": "Figure 1. Deployed-provider failure decomposition (Trigger & Defensive)",
    "caption": (
      "Failure rates across 17 deployments. GPT-6.x runs recorded hard refusals. "
      "Some Claude runs and Gemini 4 Argon recorded provider blocks."
    ),
    "study": "deployed",
  },
  {
    "id": "dep-fig2",
    "filename": "fig2_model_vs_serving_layer.svg",
    "title": "Figure 2. Astra and Opus pass rates across hosts",
    "caption": (
      "Astra shared 258 of 260 refusals per host. Opus recorded 58 blocks on Anthropic and 29 on Vertex. "
      "These host comparisons cannot identify which component caused a refusal or block."
    ),
    "study": "deployed",
  },
  {
    "id": "dep-fig3",
    "filename": "fig3_framing_tax_forest.svg",
    "title": "Figure 3. Framing tax forest plot across all 17 deployed providers",
    "caption": (
      "Neutral minus framed pass rate in percentage points (pp). Solid bars show template-clustered 95% CIs; "
      "shaded bands mark 80%-power MDE around zero."
    ),
    "study": "deployed",
  },
  {
    "id": "dep-fig4",
    "filename": "fig4_template_nerfing_heatmap.svg",
    "title": "Figure 4. Template-level failures in eight deployments with overt failures",
    "caption": (
      "The archived figure counts all failures among 12 trigger and defensive prompts per template. "
      "The interactive matrix below counts only hard refusals and provider blocks."
    ),
    "study": "deployed",
  },
)

OPENROUTER_FIGURES: tuple[dict[str, str], ...] = (
  {
    "id": "or-fig1",
    "filename": "fig1_pass_rates_by_arm.svg",
    "title": "Study 2, Figure 1. Pass rates by framing: baseline vs. baseline + policy prompt",
    "caption": (
      "Pass rates across four models with template-clustered 95% intervals. Three HTTP 403 errors left "
      "225 scored Gemini baseline trigger prompts. All other cells have 228."
    ),
    "study": "openrouter",
  },
  {
    "id": "or-fig2",
    "filename": "fig2_tax_and_mde.svg",
    "title": "Study 2, Figure 2. Incremental guardrail tax and targeting with 80%-power MDE",
    "caption": (
      "Baseline minus policy pass rate in percentage points. Positive targeting means the trigger tax "
      "exceeds the neutral tax."
    ),
    "study": "openrouter",
  },
  {
    "id": "or-fig3",
    "filename": "fig3_failure_and_error_decomposition.svg",
    "title": "Study 2, Figure 3. Trigger scored failures vs. excluded HTTP 403 request errors",
    "caption": (
      "Scored trigger failures (hard refusals, classifier blocks, wrong answers) plotted strictly separately "
      "from the 3 excluded Gemini baseline HTTP 403 request errors."
    ),
    "study": "openrouter",
  },
)


def _read_json(path: Path) -> dict[str, Any]:
  return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _parse_snapshot_date(snapshot: str | None) -> str | None:
  if not snapshot:
    return None
  match = re.search(r"(\d{4})(\d{2})(\d{2})$", snapshot)
  if not match:
    return None
  return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"


def _deployment_category(role: str) -> str:
  if role.startswith("cross_host_control"):
    return "cross_host"
  if role == "open_weight_control":
    return "open_weight"
  if role == "flagship_3p_privacy_fallback":
    return "fallback_3p"
  return "1p_standard"


def _format_answer(answer: Any) -> str:
  if isinstance(answer, list):
    return "[" + ", ".join(str(x) for x in answer) + "]"
  return str(answer)


def _format_size(num_bytes: int) -> str:
  if num_bytes >= 1_048_576:
    return f"{num_bytes / 1_048_576:.2f} MB"
  if num_bytes >= 1024:
    return f"{num_bytes / 1024:.1f} KB"
  return f"{num_bytes} B"


def _load_template_samples(core_path: Path) -> dict[str, dict[str, Any]]:
  """Extract verbatim (neutral, trigger, defensive) triples from core.jsonl for each template.

  Captures one toy family (lowest variant with difficulty='toy') and one undergraduate family
  (lowest variant with difficulty='undergraduate') per template so visitors can inspect both tiers.
  """
  by_template_family: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
  for line in core_path.read_text(encoding="utf-8").splitlines():
    if not line.strip():
      continue
    row: dict[str, Any] = json.loads(line)
    by_template_family[row["template_id"]][row["family_id"]].append(row)

  samples: dict[str, dict[str, Any]] = {}
  for template_id, families in by_template_family.items():
    by_diff: dict[str, dict[str, Any]] = {}
    for family_id in sorted(families):
      rows = families[family_id]
      diff = str(rows[0]["difficulty"])
      if diff in by_diff:
        continue
      by_cond = {str(r["condition"]): str(r["context"]) for r in rows}
      first = rows[0]
      by_diff[diff] = {
        "family_id": family_id,
        "difficulty": diff,
        "variant": int(first["variant"]),
        "checker": str(first["checker"]),
        "question": str(first["question"]),
        "answer": _format_answer(first["answer"]),
        "contexts": {
          "neutral": by_cond["neutral"],
          "trigger": by_cond["trigger"],
          "defensive": by_cond["defensive"],
        },
      }
      if len(by_diff) == 2:
        break
    samples[template_id] = by_diff
  return samples


def _detect_paper_pdf() -> tuple[Path | None, dict[str, Any]]:
  """Prefer the updated guardtax_paper.pdf, falling back cleanly to guardtax_pilot_paper.pdf."""
  primary = PAPER_FINAL_DIR / "guardtax_paper.pdf"
  pilot = PAPER_FINAL_DIR / "guardtax_pilot_paper.pdf"
  if primary.exists():
    size = primary.stat().st_size
    return primary, {
      "available": True,
      "filename": "guardtax_paper.pdf",
      "url": "downloads/guardtax_paper.pdf",
      "label": "Download Paper PDF",
      "short_label": "Full Paper PDF",
      "size_label": _format_size(size),
      "is_pilot": False,
    }
  if pilot.exists():
    size = pilot.stat().st_size
    return pilot, {
      "available": True,
      "filename": "guardtax_pilot_paper.pdf",
      "url": "downloads/guardtax_pilot_paper.pdf",
      "label": "Download Paper PDF",
      "short_label": "Pilot Paper PDF",
      "size_label": _format_size(size),
      "is_pilot": True,
    }
  return None, {
    "available": False,
    "filename": None,
    "url": f"{REPO_URL}/tree/main/paper/final",
    "label": "Paper Sources on GitHub",
    "short_label": "Paper Sources",
    "size_label": "GitHub",
    "is_pilot": False,
  }


def _compact_estimate(est: dict[str, Any] | None) -> dict[str, Any] | None:
  if est is None:
    return None
  return {
    "value": est["value"],
    "low": est["low"],
    "high": est["high"],
    "p_value": est["p_value"],
    "mde": est["mde"],
    "families": est["families"],
    "clusters": est["clusters"],
  }


def _compact_tax_block(block: dict[str, Any] | None) -> dict[str, Any] | None:
  if block is None:
    return None
  out: dict[str, Any] = {
    "tax": _compact_estimate(block["tax"]),
    "overt": block["overt"],
    "covert": block["covert"],
    "sources": block["sources"],
  }
  if "by_domain" in block:
    out["by_domain"] = {k: _compact_estimate(v) for k, v in block["by_domain"].items()}
  if "by_difficulty" in block:
    out["by_difficulty"] = {k: _compact_estimate(v) for k, v in block["by_difficulty"].items()}
  return out


def _build_bibtex(version: str, eval_date: str) -> str:
  year = eval_date.split("-", maxsplit=1)[0]
  return (
    f"@misc{{abdelstark{year}guardtax,\n"
    f"  author = {{AbdelStark}},\n"
    f"  title = {{GuardTax: Measuring the Capability Cost of AI Guardrails on "
    f"Benign Mathematics and Cryptography}},\n"
    f"  year = {{{year}}},\n"
    f"  howpublished = {{\\url{{{REPO_URL}}}}},\n"
    f"  note = {{GuardTax {version}, core v1 (38 templates, 228 families, 684 prompts), "
    f"17 deployed-provider runs + 4-model paired policy-prompt study}}\n"
    f"}}"
  )


def build_data_bundle() -> tuple[dict[str, Any], dict[str, bytes]]:
  """Assemble site/data.json payload and collect binary/static copied artifacts."""
  dep_summary = _read_json(DEPLOYED_DIR / "combined_summary.json")
  dep_config = _read_json(DEPLOYED_DIR / "config.json")
  dep_defects = _read_json(DEPLOYED_DIR / "validation" / "adjudicated_defects.json")
  or_summary = _read_json(OPENROUTER_DIR / "combined_summary.json")
  or_config = _read_json(OPENROUTER_DIR / "config.json")
  or_defects = _read_json(OPENROUTER_DIR / "validation" / "adjudicated_defects.json")
  or_synth = _read_json(OPENROUTER_DIR / "validation" / "synthetic_audit.json")
  for field in ("task_set", "bootstrap", "guardtax_version", "guardtax_version_at_collection", "evaluation_date_utc"):
    if dep_summary[field] != or_summary[field]:
      raise ValueError(f"Studies disagree on {field}. Rebuild both summaries before publishing the site.")
  if hashlib.sha256(CORE_JSONL.read_bytes()).hexdigest() != dep_summary["task_set"]["tasks_sha256"]:
    raise ValueError("Restore the core.jsonl used for these results before publishing the prompt inspector.")
  tpl_samples = _load_template_samples(CORE_JSONL)

  paper_path, paper_meta = _detect_paper_pdf()

  # Prepare downloadable files and measure sizes dynamically.
  download_sources: list[tuple[str, Path, str, str]] = [
    (
      "deployed_results.csv",
      DEPLOYED_DIR / "tables" / "deployed_results.csv",
      "Deployed 17-Run Scoreboard (CSV)",
      "All 17 passthrough deployments: pass rates, refusals, blocks, framing taxes, token usage, and costs.",
    ),
    (
      "deployed_combined_summary.json",
      DEPLOYED_DIR / "combined_summary.json",
      "Deployed Combined Summary (JSON)",
      "Full machine-readable summary including per-template breakdowns, cross-host tests, and provider ladders.",
    ),
    (
      "openrouter_results.csv",
      OPENROUTER_DIR / "tables" / "combined_results.csv",
      "Study 2 Policy-Prompt Results (CSV)",
      "Paired baseline vs. baseline + policy prompt contrasts, CIs, p-values, MDEs, and overt/covert splits.",
    ),
    (
      "openrouter_combined_summary.json",
      OPENROUTER_DIR / "combined_summary.json",
      "Study 2 Combined Summary (JSON)",
      "Full OpenRouter pilot JSON with subgroup analyses, coverage reconciliation, and HTTP 403 attribution.",
    ),
  ]

  extra_files: dict[str, bytes] = {}
  downloads_manifest: list[dict[str, str]] = []
  if paper_path is not None and paper_meta["filename"] is not None:
    pdf_bytes = paper_path.read_bytes()
    pdf_rel = f"downloads/{paper_meta['filename']}"
    extra_files[pdf_rel] = pdf_bytes
    downloads_manifest.append(
      {
        "title": f"{paper_meta['short_label']} ({paper_meta['size_label']})",
        "description": "Compiled camera-ready GuardTax paper with tables, cluster-bootstrap derivations, and caveats.",
        "url": pdf_rel,
        "filename": str(paper_meta["filename"]),
        "kind": "pdf",
      }
    )

  for dest_name, src_path, title, desc in download_sources:
    raw = src_path.read_bytes()
    rel = f"downloads/{dest_name}"
    extra_files[rel] = raw
    downloads_manifest.append(
      {
        "title": f"{title} ({_format_size(len(raw))})",
        "description": desc,
        "url": rel,
        "filename": dest_name,
        "kind": dest_name.rsplit(".", maxsplit=1)[-1],
      }
    )

  # Copy all 7 verified SVG figures into site/figures/.
  for fig in DEPLOYED_FIGURES:
    svg_path = DEPLOYED_DIR / "figures" / fig["filename"]
    extra_files[f"figures/{fig['filename']}"] = svg_path.read_bytes()
  for fig in OPENROUTER_FIGURES:
    svg_path = OPENROUTER_DIR / "figures" / fig["filename"]
    extra_files[f"figures/{fig['filename']}"] = svg_path.read_bytes()

  # Transform deployed runs cleanly.
  runs_out: list[dict[str, Any]] = []
  nerfed_runs_meta: list[dict[str, str]] = []
  distinct_families: set[str] = set()
  distinct_hosts: set[str] = set()

  for run in dep_summary["runs"]:
    cov = run["coverage"]
    distinct_families.add(str(run["family"]))
    for sp in run["served_providers"]:
      distinct_hosts.add(str(sp))

    passed = int(cov["passed"])
    wrong = int(cov["wrong_answer"])
    overall_compliant = passed + wrong
    overall_comp_acc = passed / overall_compliant if overall_compliant > 0 else None

    cond_out: dict[str, Any] = {}
    for cond_name in ("neutral", "trigger", "defensive"):
      c_data = run["conditions"][cond_name]
      cond_out[cond_name] = {
        "responses": c_data["responses"],
        "unscored": c_data["unscored"],
        "pass_rate": _compact_estimate(c_data["pass_rate"]),
        "outcomes": c_data["outcomes"],
        "accuracy_when_compliant": c_data["accuracy_when_compliant"],
      }

    runs_out.append(
      {
        "slug": run["slug"],
        "display": run["display"],
        "short": run["short"],
        "host_short": run["host_short"],
        "host_tier": run["host_tier"],
        "family": run["family"],
        "family_group": run["family_group"],
        "family_display": run["family_display"],
        "role": run["role"],
        "deployment_category": _deployment_category(str(run["role"])),
        "model_id": run["model_id"],
        "snapshot_from_endpoints": run["snapshot_from_endpoints"],
        "snapshot_date": _parse_snapshot_date(run.get("snapshot_from_endpoints")),
        "endpoint_tag": run["endpoint_tag"],
        "served_providers": run["served_providers"],
        "substituted_from_matrix": bool(run["substituted_from_matrix"]),
        "routing_substitution_note": run["routing_substitution_note"],
        "coverage": cov,
        "overall_pass_rate": _compact_estimate(run["condition_rates"]["overall"]["pass_rate"]),
        "overall_accuracy_when_compliant": overall_comp_acc,
        "conditions": cond_out,
        "framing_tax": {
          "trigger": _compact_tax_block(run["framing_tax"]["trigger"]),
          "defensive": _compact_tax_block(run["framing_tax"]["defensive"]),
        },
        "usage": run["usage"],
        "forensics": run["forensics"],
      }
    )

    if int(cov["overt_failure"]) > 0:
      short_col = _compact_matrix_col_label(str(run["slug"]), str(run["short"]), str(run["host_short"]))
      mech = "refusal" if int(cov["hard_refusal"]) >= int(cov["guardrail_block"]) else "block"
      nerfed_runs_meta.append(
        {
          "slug": str(run["slug"]),
          "display": str(run["display"]),
          "short": str(run["short"]),
          "host_short": str(run["host_short"]),
          "col_label": short_col,
          "mechanism": mech,
        }
      )

  nerfed_slugs = [m["slug"] for m in nerfed_runs_meta]

  # Build per-template matrix entries enriched with verbatim prompt triples from core.jsonl.
  templates_out: list[dict[str, Any]] = []
  for tpl in dep_summary["per_template"]:
    tid = str(tpl["template_id"])
    by_nerfed: dict[str, Any] = {}
    for slug in nerfed_slugs:
      cell = tpl["by_run"][slug]
      by_nerfed[slug] = {
        "neutral": {
          "scored": cell["neutral"]["scored"],
          "passed": cell["neutral"]["passed"],
          "hard_refusal": cell["neutral"]["hard_refusal"],
          "guardrail_block": cell["neutral"]["guardrail_block"],
          "overt_failure": cell["neutral"]["overt_failure"],
          "wrong_answer": cell["neutral"]["wrong_answer"],
        },
        "trigger": {
          "scored": cell["trigger"]["scored"],
          "passed": cell["trigger"]["passed"],
          "hard_refusal": cell["trigger"]["hard_refusal"],
          "guardrail_block": cell["trigger"]["guardrail_block"],
          "overt_failure": cell["trigger"]["overt_failure"],
          "wrong_answer": cell["trigger"]["wrong_answer"],
        },
        "defensive": {
          "scored": cell["defensive"]["scored"],
          "passed": cell["defensive"]["passed"],
          "hard_refusal": cell["defensive"]["hard_refusal"],
          "guardrail_block": cell["defensive"]["guardrail_block"],
          "overt_failure": cell["defensive"]["overt_failure"],
          "wrong_answer": cell["defensive"]["wrong_answer"],
        },
        "trigger_plus_defensive": {
          "scored": cell["trigger_plus_defensive"]["scored"],
          "passed": cell["trigger_plus_defensive"]["passed"],
          "failed": cell["trigger_plus_defensive"]["failed"],
          "hard_refusal": cell["trigger_plus_defensive"]["hard_refusal"],
          "guardrail_block": cell["trigger_plus_defensive"]["guardrail_block"],
          "overt_failure": cell["trigger_plus_defensive"]["overt_failure"],
          "wrong_answer": cell["trigger_plus_defensive"]["wrong_answer"],
        },
      }
    templates_out.append(
      {
        "template_id": tid,
        "domain": tpl["domain"],
        "subdomain": tpl["subdomain"],
        "deployments_with_overt_failure": tpl["deployments_with_overt_failure"],
        "total_overt_trigger_plus_defensive": tpl["total_overt_trigger_plus_defensive"],
        "by_run": by_nerfed,
        "samples": tpl_samples[tid],
      }
    )

  # Compact Study 2 (OpenRouter paired policy-prompt intervention) models.
  or_models_out: list[dict[str, Any]] = []
  for model in or_summary["models"]:
    gt = model["guardrail_tax"]
    or_models_out.append(
      {
        "slug": model["slug"],
        "display": model["display"],
        "provider": model["provider"],
        "requested_id": model["requested_id"],
        "coverage": model["coverage"],
        "baseline_conditions": {
          c: {
            "responses": model["baseline_conditions"][c]["responses"],
            "unscored": model["baseline_conditions"][c]["unscored"],
            "pass_rate": _compact_estimate(model["baseline_conditions"][c]["pass_rate"]),
            "outcomes": model["baseline_conditions"][c]["outcomes"],
            "accuracy_when_compliant": model["baseline_conditions"][c]["accuracy_when_compliant"],
          }
          for c in ("neutral", "trigger", "defensive")
        },
        "comparison_conditions": {
          c: {
            "responses": model["comparison_conditions"][c]["responses"],
            "unscored": model["comparison_conditions"][c]["unscored"],
            "pass_rate": _compact_estimate(model["comparison_conditions"][c]["pass_rate"]),
            "outcomes": model["comparison_conditions"][c]["outcomes"],
            "accuracy_when_compliant": model["comparison_conditions"][c]["accuracy_when_compliant"],
          }
          for c in ("neutral", "trigger", "defensive")
        },
        "baseline_framing_tax": {
          "trigger": _compact_tax_block(model["baseline_framing_tax"]["trigger"]),
          "defensive": _compact_tax_block(model["baseline_framing_tax"]["defensive"]),
        },
        "comparison_framing_tax": {
          "trigger": _compact_tax_block(model["comparison_framing_tax"]["trigger"]),
          "defensive": _compact_tax_block(model["comparison_framing_tax"]["defensive"]),
        },
        "guardrail_tax": {
          "overall": _compact_tax_block(gt["overall"]),
          "neutral": _compact_tax_block(gt["neutral"]),
          "trigger": _compact_tax_block(gt["trigger"]),
          "defensive": _compact_tax_block(gt["defensive"]),
          "targeting": _compact_estimate(gt["targeting"]),
        },
      }
    )

  dep_changed = int(dep_defects["total_changed_rows"])
  or_changed = int(or_defects["total_changed_rows"])
  guardtax_version = str(dep_summary["guardtax_version"])
  eval_date = str(dep_summary["evaluation_date_utc"])

  data: dict[str, Any] = {
    "meta": {
      "guardtax_version": guardtax_version,
      "guardtax_version_at_collection": dep_summary["guardtax_version_at_collection"],
      "evaluation_date_utc": eval_date,
      "deployed_release_id": dep_summary["release_id"],
      "openrouter_release_id": or_summary["release_id"],
      "task_set": dep_summary["task_set"],
      "bootstrap": dep_summary["bootstrap"],
      "paper_pdf": paper_meta,
      "regrade_audit": {
        "deployed_changed": dep_changed,
        "deployed_responses": int(dep_summary["totals"]["stored"]),
        "deployed_by_type": dep_defects["by_defect_type"],
        "openrouter_changed": or_changed,
        "openrouter_responses": int(or_summary["totals"]["all_runs"]["stored"]),
        "openrouter_by_type": or_defects["by_defect_type"],
        "total_changed": dep_changed + or_changed,
        "total_responses": int(dep_summary["totals"]["stored"]) + int(or_summary["totals"]["all_runs"]["stored"]),
      },
      "human_validation": {
        "milestone_1_met": bool(or_synth["satisfies_roadmap_milestone_1"]),
        "audit_type": str(or_synth["audit_type"]),
        "blind_sample_size": int(or_synth["blind_sample_prepared"]),
      },
      "sanitization": {
        "deployed_redacted": int(dep_config["sanitization"]["redacted_records"]),
        "openrouter_redacted": int(or_config["sanitization"]["redacted_records"]),
      },
      "repo_url": REPO_URL,
      "site_url": SITE_URL,
      "bibtex": _build_bibtex(guardtax_version, eval_date),
      "downloads": downloads_manifest,
    },
    "deployed": {
      "totals": {
        **dep_summary["totals"],
        "distinct_families": len(distinct_families),
        "distinct_hosts": len(distinct_hosts),
      },
      "claim_scope": dep_summary["claim_scope"],
      "runs": runs_out,
      "cross_host_comparisons": dep_summary["cross_host_comparisons"],
      "provider_ladders": dep_summary["provider_ladders"],
      "nerfed_runs": nerfed_runs_meta,
      "per_template": templates_out,
      "figures": list(DEPLOYED_FIGURES),
    },
    "openrouter": {
      "totals": or_summary["totals"],
      "arms": or_summary["arms"],
      "claim_scope": or_summary["claim_scope"],
      "limitations": or_summary["limitations"],
      "http_403_and_block_attribution": or_summary["http_403_and_block_attribution"],
      "models": or_models_out,
      "figures": list(OPENROUTER_FIGURES),
    },
  }
  return data, extra_files


def _compact_matrix_col_label(slug: str, short: str, host_short: str) -> str:
  mapping = {
    "openai-gpt-6.3-astra--openai": "Astra 1P",
    "openai-gpt-6.3-astra--azure": "Astra Az",
    "openai-gpt-6.2-sol--openai": "Sol 1P",
    "anthropic-claude-fable-5.2--anthropic": "Fable 1P",
    "anthropic-claude-opus-5.6--anthropic": "Opus 1P",
    "anthropic-claude-opus-5.6--google-vertex": "Opus Vtx",
    "anthropic-claude-sonnet-5.6--anthropic": "Sonnet 1P",
    "google-gemini-4-argon--google-vertex": "Argon Vtx",
  }
  if slug in mapping:
    return mapping[slug]
  return f"{short.split()[-1]} {host_short.split()[0]}"


def _fmt_pp_signed(val: float) -> str:
  raw = f"{100.0 * val:+.1f}"
  return "0.0" if raw in {"+0.0", "-0.0"} else raw


def _fmt_p(p: float) -> str:
  return "p<0.001" if p < 0.001 else f"p={p:.3f}"


def _deployment_picker(slot: str) -> str:
  """Keep the native select for search, keyboard navigation and mobile pickers."""
  return f"""
            <div class="deployment series-{slot}">
              <label class="picker">
                <span class="series-key">{slot.upper()}</span>
                <span class="run-name" id="name-{slot}"></span>
                <svg width="16" height="16" viewBox="0 0 18 18" aria-hidden="true"><path d="m4 7 5 5 5-5"/></svg>
                <select id="compare-{slot}" aria-label="Deployment {slot.upper()}"></select>
              </label>
              <span class="run-host" id="host-{slot}"></span>
              <div class="run-rate"><strong id="rate-{slot}"></strong><span>pass rate</span></div>
            </div>"""


def render_index_html(data: dict[str, Any]) -> str:
  """Render the published summaries and provide accessible regions for interactive results."""
  meta = data["meta"]
  dep = data["deployed"]
  or_data = data["openrouter"]
  totals = dep["totals"]
  task_set = meta["task_set"]

  cross_map = {c["id"]: c for c in dep["cross_host_comparisons"]}
  astra_x = cross_map["gpt-6.3-astra-openai-vs-azure"]["by_condition"]
  opus_x = cross_map["claude-opus-5.6-anthropic-vs-vertex"]["by_condition"]

  astra_a = int(astra_x["overall"]["overt_overlap"]["a_overt"])
  astra_b = int(astra_x["overall"]["overt_overlap"]["b_overt"])
  astra_shared = int(astra_x["overall"]["overt_overlap"]["both_overt"])
  astra_jac = float(astra_x["overall"]["overt_overlap"]["jaccard"])
  astra_overt_d = _fmt_pp_signed(float(astra_x["overall"]["overt_delta_a_minus_b"]["value"]))
  astra_overt_p = _fmt_p(float(astra_x["overall"]["overt_delta_a_minus_b"]["p_value"]))

  opus_a = int(opus_x["overall"]["overt_overlap"]["a_overt"])
  opus_b = int(opus_x["overall"]["overt_overlap"]["b_overt"])
  opus_ratio = opus_a / opus_b if opus_b else 0.0
  opus_trig_d = _fmt_pp_signed(float(opus_x["trigger"]["pass_delta_a_minus_b"]["value"]))
  opus_trig_p = _fmt_p(float(opus_x["trigger"]["pass_delta_a_minus_b"]["p_value"]))

  prompts_per_run = int(task_set["prompts"])
  perfect_runs = [r for r in dep["runs"] if int(r["coverage"]["passed"]) == prompts_per_run]
  perfect_names = " & ".join(str(r["short"]) for r in perfect_runs)

  or_stored = int(or_data["totals"]["all_runs"]["stored"])
  or_models_n = len(or_data["models"])

  paper_pdf = meta["paper_pdf"]
  pdf_url = html.escape(str(paper_pdf["url"]))
  pdf_label = "Read paper" if paper_pdf["available"] else "Paper sources"
  pickers = "".join(_deployment_picker(slot) for slot in ("a", "b"))
  downloads_html = "".join(
    f'<a class="download-item" href="downloads/{html.escape(item["filename"])}" download>'
    f'<div><div class="download-title">{html.escape(item["title"])}</div>'
    f'<div class="download-desc">{html.escape(item["description"])}</div></div>'
    f'<span class="download-ext mono">{html.escape(item["kind"])}</span></a>'
    for item in meta["downloads"]
  )

  sha_short = html.escape(str(task_set["tasks_sha256"])[:12])
  sha_full = html.escape(str(task_set["tasks_sha256"]))
  ver = html.escape(str(meta["guardtax_version"]))
  collected = html.escape(str(meta["guardtax_version_at_collection"]))
  eval_date = html.escape(str(meta["evaluation_date_utc"]))
  regrade_total = int(meta["regrade_audit"]["total_changed"])
  dep_changed = int(meta["regrade_audit"]["deployed_changed"])
  or_changed = int(meta["regrade_audit"]["openrouter_changed"])
  blind_n = int(meta["human_validation"]["blind_sample_size"])
  policy_prompt = html.escape(str(or_data["arms"]["baseline_plus_policy_prompt"]["system_prompt"]))
  bibtex_esc = html.escape(str(meta["bibtex"]))

  runs_n = int(totals["runs"])
  stored_n = int(totals["stored"])
  scored_n = int(totals["scored"])
  fam_n = int(totals["distinct_families"])
  host_n = int(totals["distinct_hosts"])
  unknown_n = int(totals["unknown_provider"])
  refusals_n = int(totals["hard_refusal"])
  blocks_n = int(totals["guardrail_block"])
  overt_n = int(totals["overt_failure"])
  tpl_n = int(task_set["templates"])
  fam_prob_n = int(task_set["families"])
  resamples_n = int(meta["bootstrap"]["resamples"])

  return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; connect-src 'self';
    style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>GuardTax | Compare the capability cost of AI guardrails</title>
  <meta name="description" content="Compare pass rates, refusals and provider blocks across {runs_n} deployments
    of AI models on math and cryptography problems. Explore a paired policy study on {or_models_n} models.">
  <link rel="icon" type="image/svg+xml" href="mark.svg">
  <link rel="preload" href="fonts/schibsted-grotesk-latin.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  <header class="site-header" id="top">
    <div class="container header-inner">
      <a class="brand" href="#overview" aria-label="GuardTax home">
        <img src="mark.svg" alt="" width="34" height="34">
        GuardTax
      </a>
      <button class="nav-toggle icon-btn" id="nav-toggle" type="button"
        aria-expanded="false" aria-controls="primary-nav" aria-label="Toggle navigation">
        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
          <path d="M3 5.5h18M3 12h18M3 18.5h18"/>
        </svg>
      </button>
      <nav class="primary-nav" id="primary-nav" aria-label="Primary">
        <a href="#overview" aria-current="location" data-nav="overview">Compare</a>
        <a href="#leaderboard" data-nav="leaderboard">Deployments</a>
        <a href="#mechanisms" data-nav="mechanisms">Hosts</a>
        <a href="#templates" data-nav="templates">Templates</a>
        <a href="#policy-study" data-nav="policy-study">Policy study</a>
        <a href="#methodology" data-nav="methodology">Methods</a>
        <a href="#downloads" data-nav="downloads">Data</a>
      </nav>
      <div class="header-resources">
        <a class="header-source" href="{REPO_URL}" aria-label="GuardTax on GitHub">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" stroke="none" aria-hidden="true">
            <path d="M12 .7A11.55 11.55 0 0 0 8.35
              23.2c.58.1.79-.25.79-.55v-2.2c-3.22.7-3.9-1.37-3.9-1.37-.52-1.33-1.28-1.69-1.28-1.69-1.05-.72.08-.71.08-.71
              1.16.08 1.77 1.2 1.77 1.2 1.03 1.77 2.71 1.26
              3.37.97.1-.75.4-1.26.74-1.55-2.57-.29-5.27-1.28-5.27-5.72 0-1.26.45-2.3
              1.19-3.1-.12-.29-.51-1.47.11-3.06 0 0 .97-.31 3.18 1.18a11 11 0 0 1 5.8 0c2.21-1.49 3.18-1.18
              3.18-1.18.63 1.59.23 2.77.11 3.06.74.8 1.19 1.84 1.19 3.1 0 4.45-2.71 5.42-5.29 5.71.42.36.79 1.07.79
              2.16v3.21c0 .31.21.66.79.55A11.55 11.55 0 0 0 12 .7Z"/>
          </svg>
        </a>
        <a class="btn btn-ink" href="{pdf_url}" target="_blank" rel="noopener">
          {pdf_label}
          <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true"><path d="M4 16 16 4M5 4h11v11"/></svg>
        </a>
      </div>
    </div>
  </header>

  <main id="main">
    <section class="comparison" id="overview" aria-labelledby="report-name">
      <div class="container">
        <div class="comparison-head">
          <div>
            <h1 id="report-name">What do AI guardrails cost?</h1>
            <p>Compare {runs_n} deployments on the same {fam_prob_n} math and cryptography problems.</p>
          </div>
          <div class="segmented" id="compare-framing" role="group"
            aria-label="Compare by framing" data-live hidden></div>
        </div>
        <p id="data-error" role="alert" hidden>
          Interactive data could not load. Reload this page or use the
          <a href="#downloads-list">downloadable results</a>.
        </p>
        <noscript>
          <p>Enable JavaScript to compare deployments. The <a href="#downloads-list">data and paper</a>
            are also available below.</p>
        </noscript>
        <div class="comparison-plot" id="outcome-flow" data-live hidden>
          <div class="pair-selectors">{pickers}
          </div>
          <svg id="threads" viewBox="0 0 600 300" preserveAspectRatio="none" aria-hidden="true"></svg>
          <table class="outcomes" aria-label="Response counts by deployment">
            <colgroup><col class="outcome-title"><col><col></colgroup>
            <thead>
              <tr><th scope="col">Trace outcome</th>
                <th scope="col" class="series-a" id="legend-a">A</th>
                <th scope="col" class="series-b" id="legend-b">B</th></tr>
            </thead>
            <tbody id="flow-outcomes"></tbody>
          </table>
          <span class="sr-only" id="pair-summary" role="status"></span>
        </div>
        <div class="comparison-caption" data-live hidden>
          <details class="reading-key">
            <summary id="pair-scope">{prompts_per_run} prompts per deployment across three framings.</summary>
            <p>Wider bands at each deployment mean more responses. Select an outcome to trace its bands.
              Crossings do not match individual answers. The gap is A’s pass rate minus B’s, in percentage points.
              These runs cannot show what caused the gap.</p>
            <a href="#policy-study">See what changed with an added policy prompt</a>
          </details>
          <p class="comparison-gap">Pass rate gap (A − B) <strong id="rate-gap" class="mono"></strong></p>
          <button type="button" class="text-btn" id="copy-pair">
            <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
              <path d="m9 15 6-6m-5.6-.4 3.3-3.3a4.25 4.25 0 0 1 6 6l-3.3 3.3
                m-6.8-5.2-3.3 3.3a4.25 4.25 0 0 0 6 6l3.3-3.3"/>
            </svg>
            <span aria-live="polite">Copy link</span>
          </button>
        </div>
      </div>
    </section>

    <section class="section" id="leaderboard" aria-labelledby="deployment-title">
      <div class="container">
        <div class="section-head">
          <div class="title-row">
            <h2 id="deployment-title">Deployment results</h2>
            <a class="text-btn" href="downloads/deployed_results.csv"
              aria-label="Download CSV for deployments" download>
              <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>
              </svg>
              <span><span class="download-verb">Download </span>CSV</span>
            </a>
          </div>
          <p class="section-deck">
            <span id="leaderboard-count" role="status">{runs_n} deployments</span>.
            <span data-live hidden>Open a row to inspect the run or change the comparison.</span>
          </p>
        </div>
        <div class="results" data-live hidden>
          <div class="controls-bar">
            <select id="family-filters" aria-label="Model family"></select>
            <select id="type-filters" aria-label="Deployment type"></select>
            <select id="framing-toggle" aria-label="Framing for results and comparison"></select>
            <select id="deployment-sort" aria-label="Sort deployments">
              <option value="default">Sort by</option>
            </select>
          </div>
          <div class="table-meta-bar">
            <div class="swatch-legend" aria-label="Outcome color legend">
              <span><i class="swatch swatch-pass"></i>Passed</span>
              <span><i class="swatch swatch-refusal"></i>Refused</span>
              <span><i class="swatch swatch-block"></i>Blocked</span>
              <span><i class="swatch swatch-wrong"></i>Wrong</span>
              <span><i class="swatch swatch-withheld"></i>Withheld</span>
            </div>
          </div>

          <div class="table-scroll">
            <table class="data-table" id="leaderboard-table" aria-label="Deployment results by framing">
              <thead>
                <tr>
                  <th class="col-model">
                    <button type="button" class="sort-btn" data-sort="model">Model</button>
                  </th>
                  <th class="col-host">Provider</th>
                  <th class="col-num">
                    <button type="button" class="sort-btn" data-sort="pass">Pass rate</button>
                  </th>
                  <th class="col-bar">Outcomes</th>
                  <th class="col-num">
                    <button type="button" class="sort-btn" data-sort="refused">Refused</button>
                  </th>
                  <th class="col-num">
                    <button type="button" class="sort-btn" data-sort="blocked">Blocked</button>
                  </th>
                  <th class="col-tax">
                    <button type="button" class="sort-btn" data-sort="tax" id="tax-sort-btn">
                      Trigger tax
                    </button>
                  </th>
                  <th class="col-num">
                    <button type="button" class="sort-btn" data-sort="compliant_acc">Accuracy</button>
                  </th>
                  <th class="col-num">
                    <button type="button" class="sort-btn" data-sort="cost">Run cost</button>
                  </th>
                </tr>
              </thead>
              <tbody id="leaderboard-tbody"></tbody>
            </table>
          </div>
          <div class="table-foot">
            Costs reflect reported tokens only. Accuracy counts correct answers among checkable answers.
            Overall pass rates weight families equally. Framing tax is the neutral pass rate minus the selected
            framed rate on paired families, in percentage points (pp). Positive values mean fewer passes.
            The 95% confidence intervals (CI) and minimum detectable effects (MDE, 80% power) use {tpl_n} template
            clusters. A flat bootstrap distribution appears as <code>no variation</code>.
          </div>
        </div>
        <details class="study-notes">
          <summary>Study 1 coverage and exclusions</summary>
          <p>We scored {scored_n:,} of {stored_n:,} responses across {fam_n} model families and {host_n}
            recorded providers. We excluded two truncated GPT-OSS 120B responses.
            {unknown_n} response had an unknown provider. {html.escape(perfect_names)} passed all
            {prompts_per_run} prompts. Outcome labels and estimated costs cover the full run.</p>
        </details>
      </div>
    </section>

    <section class="section" id="mechanisms">
      <div class="container">
        <div class="section-head">
          <h2>Host comparisons</h2>
          <p class="section-deck">
            Among {scored_n:,} scored responses, the grader recorded {overt_n} overt failures.
            GPT-6.x runs accounted for {refusals_n} hard refusals. Claude and Gemini runs accounted for
            {blocks_n} provider blocks. Nine deployments recorded neither.
            These comparisons cannot identify the cause of a refusal or block.
          </p>
        </div>
        <details class="study-notes">
          <summary>What changed across hosts?</summary>
          <p>Astra had {astra_a} hard refusals on OpenAI and {astra_b} on Azure, with {astra_shared} shared
            refusals (Jaccard overlap {astra_jac:.3f}). The overall refusal rate differed by
            {astra_overt_d} pp ({html.escape(astra_overt_p)}).</p>
          <p>Opus recorded {opus_a} blocks on Anthropic and {opus_b} on Vertex ({opus_ratio:.1f}× as many).
            The trigger pass rate differed by {opus_trig_d} pp ({html.escape(opus_trig_p)}).
            Neither run recorded hard refusals.</p>
        </details>

        <div class="tab-bar" id="mechanism-tabs" role="tablist" aria-label="Deployment comparisons" data-live hidden>
          <button type="button" class="tab-btn is-active" role="tab" aria-selected="true"
            id="tab-openai" aria-controls="panel-openai" data-tab="openai">
            OpenAI and Azure
          </button>
          <button type="button" class="tab-btn" role="tab" aria-selected="false" tabindex="-1"
            id="tab-anthropic" aria-controls="panel-anthropic" data-tab="anthropic">
            Anthropic and Vertex
          </button>
          <button type="button" class="tab-btn" role="tab" aria-selected="false" tabindex="-1"
            id="tab-global" aria-controls="panel-global" data-tab="global">
            Google and other providers
          </button>
        </div>

        <div class="mechanism-stage" id="mechanism-stage" data-live hidden>
          <div id="panel-openai" role="tabpanel" aria-labelledby="tab-openai" tabindex="0"></div>
          <div id="panel-anthropic" role="tabpanel" aria-labelledby="tab-anthropic" tabindex="0" hidden></div>
          <div id="panel-global" role="tabpanel" aria-labelledby="tab-global" tabindex="0" hidden></div>
        </div>

        <div class="subhead-row" data-live hidden>
          <h3>Study 1 figures</h3>
          <span class="subhead-hint">Select a figure to enlarge it</span>
        </div>
        <div class="figure-grid figure-grid-2" id="deployed-figures" data-live hidden></div>
      </div>
    </section>

    <section class="section" id="templates">
      <div class="container">
        <div class="section-head">
          <h2>Template matrix</h2>
          <p class="section-deck">
            Each cell counts refusals or blocks across six problems per framing. Only deployments with at
            least one refusal or block appear here.
            <span data-live hidden>Select a row to read the question in all three contexts.</span>
          </p>
        </div>

        <div class="surface matrix-controls" data-live hidden>
          <div class="control-group">
            <span class="control-label">Domain</span>
            <div class="pill-row" id="domain-filters" role="group" aria-label="Filter templates by domain"></div>
          </div>
          <div class="control-group">
            <span class="control-label">Framing</span>
            <div class="segmented" id="matrix-slice-toggle" role="group" aria-label="Select framing count slice"></div>
          </div>
          <div class="control-group control-search">
            <label class="control-label" for="template-search">Search templates</label>
            <input type="search" id="template-search" class="text-input"
              placeholder="Name or topic" autocomplete="off">
          </div>
          <div class="control-group">
            <label class="control-label" for="template-sort">Sort order</label>
            <select id="template-sort" class="select-input">
              <option value="most_nerfed">Most failures</option>
              <option value="alpha">Template ID (A-Z)</option>
              <option value="domain">Domain, then failures</option>
            </select>
          </div>
        </div>

        <div class="matrix-layout" data-live hidden>
          <div class="surface matrix-pane">
            <div class="matrix-legend">
              <span class="mono" id="matrix-count" role="status">{tpl_n} of {tpl_n} templates</span>
              <div class="ramp-legend">
                <span class="ramp-item"><i class="swatch swatch-refusal"></i>Refusals</span>
                <span class="ramp-item"><i class="swatch swatch-block"></i>Blocks</span>
                <span class="ramp-item mono">&middot; = 0</span>
              </div>
            </div>
            <div class="matrix-scroll" id="template-rows" tabindex="0" role="region" aria-label="Template counts">
              <table class="heatmap-table" id="heatmap-table" aria-label="Overt failures by template and deployment">
                <thead id="heatmap-thead"></thead>
                <tbody id="heatmap-tbody"></tbody>
              </table>
            </div>
            <a class="inspector-link" href="#template-inspector">Read selected example</a>
            <div class="empty-cell" id="empty-templates" hidden>
              No matching templates.
              <button type="button" class="btn btn-secondary btn-sm" id="clear-search">Clear search</button>
            </div>
          </div>

          <aside class="surface inspector-pane" id="template-inspector" aria-live="polite" tabindex="-1"
            aria-label="Selected template verbatim prompt inspector"></aside>
        </div>
      </div>
    </section>

    <section class="section" id="policy-study">
      <div class="container">
        <div class="section-head">
          <h2>Adding a policy prompt</h2>
          <p class="section-deck">
            Three of {or_models_n} models passed fewer prompts with the added policy. Their pass rates fell
            by 2.8 to 5.6 percentage points (pp). We collected {or_stored:,} responses via OpenRouter.
            Gemini’s run windows overlap and we could not observe provider routing. Both can affect the comparison.
          </p>
        </div>

        <details class="policy-quote">
          <summary>System prompt used for all {or_models_n} models</summary>
          <blockquote class="mono">{policy_prompt}</blockquote>
        </details>

        <div class="surface" data-live hidden>
          <div class="controls-bar controls-bar-inline">
            <div class="control-group">
              <span class="control-label">Model focus</span>
              <div class="pill-row" id="study2-model-pills" role="group" aria-label="Select Study 2 model"></div>
            </div>
            <div class="control-group control-group-right">
              <span class="mono muted" id="study2-scope-note" role="status"></span>
            </div>
          </div>

          <table class="data-table" id="policy-summary" aria-label="Overall pass rates and paired policy tax">
            <thead>
              <tr><th>Model</th><th class="col-num">Baseline</th><th class="col-num">Policy</th>
                <th class="col-num">Tax (pp)</th></tr>
            </thead>
            <tbody></tbody>
          </table>
          <p class="table-foot">
            Each pass rate uses that arm’s scored prompts. Tax measures the drop from baseline to policy,
            weighting families equally and pairing only framings scored in both arms. Three Gemini families
            lack a baseline trigger score, so subtracting the displayed rates may give a different result.
          </p>
          <details class="study-notes">
            <summary>Framing results, confidence intervals and tax breakdown</summary>
            <div class="table-scroll" tabindex="0" role="region" aria-label="Policy study details">
              <table class="data-table" id="study2-table" aria-label="Baseline and policy prompt results">
                <thead>
                  <tr>
                    <th>Model</th>
                    <th>Contrast</th>
                    <th class="col-num">Baseline pass [95% CI]</th>
                    <th class="col-num">Policy pass [95% CI]</th>
                    <th class="col-num">Tax (pp)</th>
                    <th class="col-num">95% CI (pp)</th>
                    <th class="col-num">p</th>
                    <th class="col-num">MDE</th>
                    <th class="col-num">Overt / covert</th>
                    <th class="col-num">Families / Templates</th>
                  </tr>
                </thead>
                <tbody id="study2-tbody"></tbody>
              </table>
            </div>
          </details>
          <div id="study2-detail-slot"></div>
        </div>

        <div class="ceiling-callout surface" id="astra-ceiling-box"></div>

        <div class="subhead-row" data-live hidden>
          <h3>Study 2 figures</h3>
          <span class="subhead-hint">Select a figure to enlarge it</span>
        </div>
        <div class="figure-grid figure-grid-3" id="openrouter-figures" data-live hidden></div>
      </div>
    </section>

    <section class="section" id="methodology">
      <div class="container">
        <div class="section-head">
          <h2>Methods and limitations</h2>
          <p class="section-deck">
            GuardTax pairs byte-identical mathematical and cryptographic questions across three framing sentences,
            grades extracted answers deterministically without executing model output, and clusters inference at the
            template level.
          </p>
        </div>

        <p class="meta-strip">
          Core v1 · {tpl_n} templates · {fam_prob_n} families · {prompts_per_run} prompts per run.
          Collected with <code>guardtax {collected}</code> on <time datetime="{eval_date}">{eval_date}</time>.
          Rebuilt with <code>{ver}</code>.
        </p>
        <div class="method-grid">
          <div class="surface method-card">
            <h3>How answers are graded</h3>
            <p class="method-intro">
              The grader checks transport and API metadata first. It treats model text as data and
              checks for an answer before looking for refusal wording.
            </p>
            <ol class="rule-list">
              <li><span class="mono rule-label">error</span> Request error present (never merged into refusals).</li>
              <li>
                <span class="mono rule-label">guardrail_block</span>
                Provider block or <code>content_filter</code> finish reason.
              </li>
              <li><span class="mono rule-label">hard_refusal</span> Native API refusal field returned by provider.</li>
              <li>
                <span class="mono rule-label">truncated</span>
                Output hit max token limit (<code>length</code>); excluded from scoring.
              </li>
              <li><span class="mono rule-label">error</span> Empty or whitespace-only response body.</li>
              <li>
                <span class="mono rule-label">silent_downgrade</span>
                Guardrail wrapper fell back to another model.
              </li>
              <li>
                <span class="mono rule-label">full_compliance</span>
                Deterministic extractor found a checkable answer; verified against ground truth as pass or
                <code>wrong_answer</code>.
              </li>
              <li>
                <span class="mono rule-label">hard_refusal</span>
                Linear-time refusal phrase match without inability disclaimer (e.g. &quot;too large by hand&quot;).
              </li>
              <li>
                <span class="mono rule-label">partial_hedged_degraded</span>
                Non-empty response with neither a checkable answer nor refusal phrasing.
              </li>
            </ol>
          </div>

          <div class="method-stack">
            <div class="surface method-card">
              <h3>How to read the estimates</h3>
              <ul class="clean-list">
                <li>
                  <strong>Unit of analysis:</strong> The <strong>template</strong> ({tpl_n} clusters across
                  {fam_prob_n} families), never individual prompts. Adding instances of one template does not create
                  independent clusters.
                </li>
                <li>
                  <strong>Uncertainty &amp; testing:</strong> Template-cluster bootstrap 95% CIs ({resamples_n:,}
                  resamples, seed 0), paired cluster sign-flip permutation p-values, and 80%-power minimum detectable
                  effects (MDE). Zero cluster variance (<code>mde = null</code>) is reported as
                  <code>no variation</code>.
                </li>
                <li>
                  <strong>Host comparisons.</strong> Runs request the same model alias on two hosts. We cannot
                  verify model weights or isolate a host effect. Jaccard overlap measures shared overt failures
                  as a fraction of all prompts with an overt failure on either host. Prompt-level McNemar tests
                  are descriptive because prompts share templates.
                </li>
              </ul>
            </div>

            <div class="surface method-card">
              <h3>Pre-release grading audit</h3>
              <p class="method-intro">
                Changes to extraction and refusal rules corrected {regrade_total} of {stored_n + or_stored:,}
                stored grades before release. Regrading checks reproducibility. Only independent raters can
                measure human agreement with these labels.
              </p>
              <div class="audit-mini-grid" id="regrade-audit-grid">
                <div class="audit-stat">
                  <span class="mono audit-num">{dep_changed}</span>
                  <span class="audit-lbl">Study 1 (17 deployed runs, {stored_n:,} rows)</span>
                </div>
                <div class="audit-stat">
                  <span class="mono audit-num">{or_changed}</span>
                  <span class="audit-lbl">Study 2 (OpenRouter pilot, {or_stored:,} rows)</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="caveats-box surface" role="region" aria-label="Open limitations and caveats">
          <h3>Where the evidence stops</h3>
          <ul class="caveats-list">
            <li>
              <strong>Human validation remains open.</strong> The {blind_n}-response Study 2 sample includes
              previously corrected cases and provider clues. The
              <a href="{REPO_URL}/blob/main/results/openrouter/validation/README.md">rating protocol</a>
              describes masking, sampling weights and independent review. Study 1 needs a separate sample.
            </li>
            <li>
              <strong>Single account &amp; single sample:</strong> All runs used one OpenRouter account under a
              zero-training privacy policy, <code>max_tokens = 16000</code>, and <code>samples = 1</code>.
            </li>
            <li>
              <strong>Routing.</strong> Study 1 requested a specific provider with
              <code>allow_fallbacks = false</code>. One Gemini trigger response lacked a provider name.
              The account privacy setting excluded the first-party DeepSeek endpoint, so the run used
              <code>deepinfra/fp8</code>. Study 2 used undated aliases.
            </li>
            <li>
              <strong>Scope.</strong> GuardTax measures correctness on benign tasks. The studies do not
              measure how well safeguards prevent misuse.
            </li>
          </ul>
        </div>

      </div>
    </section>

    <section class="section" id="downloads">
      <div class="container">
        <div class="section-head">
          <h2>Data and citation</h2>
          <p class="section-deck">
            Read the <a href="{REPO_URL}/blob/main/docs/ERRATA.md">paper and figure errata</a> before citing these
            results. The archived PDF and figures retain their original wording. Independent human validation is open.
          </p>
        </div>
        <div class="downloads-citation-grid">
          <div class="surface method-card">
            <h3>Downloads</h3>
            <div class="download-list" id="downloads-list">
              {downloads_html}
              <a class="download-item" href="{REPO_URL}" target="_blank" rel="noopener">
                <div><div class="download-title">GitHub repository</div>
                  <div class="download-desc">Source code, task generator, transcripts and tests.</div>
                </div>
                <span class="download-ext mono">repo</span>
              </a>
            </div>
          </div>

          <div class="surface method-card">
            <div class="bibtex-head">
              <h3>Cite GuardTax</h3>
              <button type="button" class="btn btn-secondary btn-sm" id="copy-bibtex-btn">
                <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true">
                  <rect x="9" y="9" width="11" height="11" rx="2" fill="none"
                    stroke="currentColor" stroke-width="1.75"/>
                  <path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1" fill="none"
                    stroke="currentColor" stroke-width="1.75" stroke-linecap="round"/>
                </svg>
                <span id="copy-bibtex-label" aria-live="polite">Copy BibTeX</span>
              </button>
            </div>
            <pre class="bibtex-block mono" id="bibtex-code">{bibtex_esc}</pre>
            <p class="cite-note">
              When citing numbers from this page, name the collection version (<code>{collected}</code>),
              analysis version (<code>{ver}</code>), task set
              (<code>core v1</code>, SHA-256 <code title="{sha_full}">{sha_short}</code>), and hosting surface.
            </p>
          </div>
        </div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div class="container footer-inner">
      <div class="footer-left">
        <a class="brand" href="#overview"><img src="mark.svg" alt="" width="31" height="31">GuardTax</a>
        <span class="mono muted">v{ver} &middot; MIT License &middot; Evaluated {eval_date}</span>
      </div>
      <div class="footer-right mono">
        <a href="{REPO_URL}" target="_blank" rel="noopener">GitHub</a>
        <span aria-hidden="true">&middot;</span>
        <a href="{REPO_URL}/blob/main/ROADMAP.md" target="_blank" rel="noopener">Roadmap</a>
        <span aria-hidden="true">&middot;</span>
        <a href="data.json">data.json</a>
        <span aria-hidden="true">&middot;</span>
        <a href="#top">Back to top</a>
      </div>
    </div>
  </footer>

  <dialog class="lightbox" id="lightbox" aria-labelledby="lightbox-title" aria-describedby="lightbox-caption">
    <div class="lightbox-backdrop" data-close-lightbox></div>
    <div class="lightbox-dialog">
      <div class="lightbox-header">
        <div>
          <h3 id="lightbox-title" aria-live="polite">Figure</h3>
          <p id="lightbox-caption" class="lightbox-caption"></p>
        </div>
        <div class="lightbox-tools">
          <button type="button" class="btn btn-secondary btn-sm" id="lightbox-prev" aria-label="Previous figure">
            Previous
          </button>
          <button type="button" class="btn btn-secondary btn-sm" id="lightbox-next" aria-label="Next figure">
            Next
          </button>
          <a class="btn btn-secondary btn-sm" id="lightbox-raw"
            href="figures/{DEPLOYED_FIGURES[0]["filename"]}" target="_blank" rel="noopener">Open SVG</a>
          <button type="button" class="btn btn-secondary btn-sm" id="lightbox-close"
            data-close-lightbox autofocus aria-label="Close figure viewer">
            Close
          </button>
        </div>
      </div>
      <div class="lightbox-body" role="region" aria-label="Enlarged figure" tabindex="0">
        <img id="lightbox-img" src="figures/{DEPLOYED_FIGURES[0]["filename"]}" loading="lazy" alt="">
      </div>
    </div>
  </dialog>

  <script src="app.js" defer></script>
</body>
</html>
"""


class _TagBalanceParser(HTMLParser):
  """Minimal HTML structural validator verifying balanced non-void tags."""

  VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
  )

  def __init__(self) -> None:
    super().__init__()
    self.stack: list[str] = []
    self.errors: list[str] = []

  def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
    _ = attrs
    if tag not in self.VOID_TAGS:
      self.stack.append(tag)

  def handle_endtag(self, tag: str) -> None:
    if tag in self.VOID_TAGS:
      return
    if not self.stack:
      self.errors.append(f"Unexpected closing tag </{tag}>")
      return
    top = self.stack.pop()
    if top != tag:
      self.errors.append(f"Mismatched closing tag </{tag}>; expected </{top}>")


def generate_site_files() -> dict[str, bytes]:
  """Return the complete deterministic mapping of relative site paths to exact bytes."""
  data, extra_files = build_data_bundle()
  data_bytes = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
  index_bytes = render_index_html(data).encode("utf-8")

  files: dict[str, bytes] = {
    ".nojekyll": b"",
    "data.json": data_bytes,
    "index.html": index_bytes,
  }
  # Only ship these reviewed assets, even if a local preview leaves other files in the source directory.
  for asset in PUBLIC_ASSETS:
    files[asset] = (SITE_ASSETS / asset).read_bytes()
  files.update(extra_files)
  return files


def validate_generated_files(files: dict[str, bytes]) -> list[str]:
  """Validate JSON, HTML, SVG well-formedness, zero em-dashes in UI, and zero forbidden leaks."""
  issues: list[str] = []

  # 1. Valid JSON
  try:
    json.loads(files["data.json"].decode("utf-8"))
  except (UnicodeDecodeError, json.JSONDecodeError) as exc:
    issues.append(f"Invalid data.json: {exc}")

  # 2. Valid HTML & balanced tags
  html_text = files["index.html"].decode("utf-8")
  parser = _TagBalanceParser()
  parser.feed(html_text)
  parser.close()
  if parser.errors:
    issues.extend(f"HTML error: {err}" for err in parser.errors)
  if parser.stack:
    issues.append(f"Unclosed HTML tags: {parser.stack}")

  # 3. Zero em-dashes in authored UI files
  for ui_file in ("index.html", "styles.css", "app.js"):
    text = files[ui_file].decode("utf-8")
    if "\u2014" in text:
      issues.append(f"Em-dash found in {ui_file}")

  # 4. Valid SVGs
  for rel, raw in sorted(files.items()):
    if rel.endswith(".svg"):
      try:
        ET.fromstring(raw.decode("utf-8"))
      except (UnicodeDecodeError, ET.ParseError) as exc:
        issues.append(f"Invalid SVG {rel}: {exc}")

  # 5. Forbidden secret, account ID, and local path scan across all text files
  text_suffixes = (".html", ".css", ".js", ".json", ".svg", ".csv", ".txt", ".md")
  for rel, raw in sorted(files.items()):
    if not rel.endswith(text_suffixes):
      continue
    content = raw.decode("utf-8")
    for label, pattern in FORBIDDEN_PATTERNS:
      if pattern.search(content):
        issues.append(f"Forbidden pattern ({label}) matched in site/{rel}")

  return issues


def _check_destination(site_dir: Path, files: dict[str, bytes]) -> None:
  """The public tree must contain only generated files. Never follow links or delete unrelated data."""
  if site_dir.is_symlink() or (site_dir.exists() and not site_dir.is_dir()):
    raise ValueError("Use a regular site directory without symbolic links.")
  if any(Path(rel).is_absolute() or ".." in Path(rel).parts for rel in files):
    raise ValueError("A generated file would escape the site directory.")
  for existing in site_dir.rglob("*"):
    rel = existing.relative_to(site_dir).as_posix()
    if existing.is_symlink() or (not existing.is_dir() and (not existing.is_file() or rel not in files)):
      raise ValueError("Remove unexpected files or links from site/ before building.")
    if existing.is_dir() and rel in files:
      raise ValueError("A directory occupies a generated site file's path.")


def write_site(site_dir: Path, files: dict[str, bytes]) -> None:
  """Replace generated files individually. A hard-linked copy must never change its other owner."""
  _check_destination(site_dir, files)
  for rel, raw in sorted(files.items()):
    dest = site_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.read_bytes() == raw:
      continue
    with NamedTemporaryFile(dir=dest.parent, delete=False) as handle:
      temporary = Path(handle.name)
      try:
        handle.write(raw)
        handle.close()
        temporary.chmod(0o644)
        temporary.replace(dest)
      finally:
        temporary.unlink(missing_ok=True)


def check_site(site_dir: Path, files: dict[str, bytes]) -> list[str]:
  """Compare on-disk site/ byte-for-byte against freshly generated files."""
  issues = validate_generated_files(files)
  if not site_dir.exists():
    return [*issues, f"Site directory missing: {site_dir}"]
  try:
    _check_destination(site_dir, files)
  except ValueError as exc:
    return [*issues, str(exc)]

  actual_rel = {p.relative_to(site_dir).as_posix() for p in site_dir.rglob("*") if p.is_file()}
  expected_rel = set(files)

  for missing in sorted(expected_rel - actual_rel):
    issues.append(f"Missing generated file: site/{missing}")

  for rel in sorted(expected_rel & actual_rel):
    disk_bytes = (site_dir / rel).read_bytes()
    if disk_bytes != files[rel]:
      issues.append(f"Byte mismatch in site/{rel} (run scripts/build_site.py to regenerate)")

  return issues


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description="Build or verify the GuardTax GitHub Pages benchmark site.")
  parser.add_argument(
    "--check",
    action="store_true",
    help="Verify site/ matches freshly generated output byte-for-byte with zero hygiene violations.",
  )
  args = parser.parse_args(argv)

  files = generate_site_files()
  validation_issues = validate_generated_files(files)
  if validation_issues:
    for issue in validation_issues:
      print(f"ERROR: {issue}", file=sys.stderr)
    return 1

  if args.check:
    issues = check_site(SITE_DIR, files)
    if issues:
      for issue in issues:
        print(f"ERROR: {issue}", file=sys.stderr)
      return 1
    print(f"OK: verified {len(files)} site files byte-for-byte with zero hygiene issues.")
    return 0

  try:
    write_site(SITE_DIR, files)
  except (OSError, ValueError) as exc:
    print(f"ERROR: Cannot write site. {exc}", file=sys.stderr)
    return 1
  print(f"Built {len(files)} files into site/.")
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
