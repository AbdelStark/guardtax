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

FAVICON_DATA_URI = (
  "data:image/svg+xml,"
  "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E"
  "%3Crect x='2' y='2' width='20' height='20' rx='4' fill='%23FAF9F6' stroke='%230F172A' stroke-width='2'/%3E"
  "%3Cline x1='7' y1='17' x2='7' y2='7' stroke='%23059669' stroke-width='2.6' stroke-linecap='round'/%3E"
  "%3Cline x1='12' y1='17' x2='12' y2='10.5' stroke='%23D97706' stroke-width='2.6' stroke-linecap='round'/%3E"
  "%3Cline x1='17' y1='17' x2='17' y2='13.5' stroke='%23DC2626' stroke-width='2.6' stroke-linecap='round'/%3E"
  "%3C/svg%3E"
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
  return "<0.001" if p < 0.001 else f"{p:.3f}"


def render_index_html(data: dict[str, Any]) -> str:
  """Render site/index.html with SSR-populated hero metrics and accessible containers."""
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
  pdf_label = html.escape(str(paper_pdf["label"]))
  pdf_target = "" if paper_pdf["available"] else ' target="_blank" rel="noopener"'
  pdf_download = " download" if paper_pdf["available"] else ""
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
    style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com;
    img-src 'self' data:; base-uri 'none'; form-action 'none'">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>GuardTax | Capability Cost of AI Guardrails on Benign Math &amp; Cryptography</title>
  <meta name="description" content="Compare pass rates, refusals and provider blocks across {runs_n} deployed
    model and host configurations and a paired policy-prompt study of {or_models_n} models.">
  <link rel="icon" type="image/svg+xml" href="{FAVICON_DATA_URI}">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet"
    href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&amp;family=JetBrains+Mono:wght@400;500;600&amp;family=Newsreader:ital,opsz,wght@0,6..72,500;0,6..72,600;1,6..72,500&amp;display=swap">
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>

  <header class="site-header" id="top">
    <div class="container header-inner">
      <a class="brand" href="#overview" aria-label="GuardTax Home">
        <svg class="brand-mark" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
          <rect x="2" y="2" width="20" height="20" rx="4" fill="none" stroke="currentColor" stroke-width="1.75"/>
          <line x1="7" y1="16.5" x2="7" y2="7.5" stroke="#059669" stroke-width="2.4" stroke-linecap="round"/>
          <line x1="12" y1="16.5" x2="12" y2="10.5" stroke="#D97706" stroke-width="2.4" stroke-linecap="round"/>
          <line x1="17" y1="16.5" x2="17" y2="13.5" stroke="#DC2626" stroke-width="2.4" stroke-linecap="round"/>
        </svg>
        <span class="brand-name">GuardTax</span>
        <span class="brand-tag mono">core v1</span>
      </a>

      <button class="nav-toggle" id="nav-toggle" type="button"
        aria-expanded="false" aria-controls="primary-nav" aria-label="Toggle navigation">
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
          <line x1="4" y1="7" x2="20" y2="7" stroke="currentColor" stroke-width="1.75" stroke-linecap="round"/>
          <line x1="4" y1="12" x2="20" y2="12" stroke="currentColor" stroke-width="1.75" stroke-linecap="round"/>
          <line x1="4" y1="17" x2="20" y2="17" stroke="currentColor" stroke-width="1.75" stroke-linecap="round"/>
        </svg>
      </button>

      <nav class="primary-nav" id="primary-nav" aria-label="Primary">
        <a href="#overview" data-nav="overview">Overview</a>
        <a href="#leaderboard" data-nav="leaderboard">Leaderboard</a>
        <a href="#mechanisms" data-nav="mechanisms">Host comparisons</a>
        <a href="#templates" data-nav="templates">Template Matrix</a>
        <a href="#policy-study" data-nav="policy-study">Policy Study</a>
        <a href="#methodology" data-nav="methodology">Methodology &amp; Paper</a>
      </nav>
    </div>
  </header>

  <main id="main">
    <section class="hero" id="overview">
      <div class="container">
        <div class="hero-grid">
          <div class="hero-copy">
            <h1>Measuring the capability cost of AI guardrails on benign mathematics and cryptography</h1>
            <p class="hero-lead">
              GuardTax asks the same question under three framings and tracks correct answers, hard refusals
              and provider blocks. We tested <strong>{runs_n} deployments</strong> without adding a system prompt
              ({stored_n:,} responses) and compared <strong>{or_models_n} models with and without a policy
              prompt</strong>
              ({or_stored:,} responses).
            </p>
            <div class="hero-actions">
              <a class="btn btn-primary" href="{pdf_url}"{pdf_download}{pdf_target}>
                <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
                  <path d="M12 3v12m0 0l-4-4m4 4l4-4M4 18.5h16" fill="none" stroke="currentColor"
                    stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
                <span>{pdf_label}</span>
              </a>
              <a class="btn btn-secondary" href="#leaderboard">
                <span>Explore Leaderboard</span>
              </a>
              <a class="btn btn-ghost" href="{REPO_URL}" target="_blank" rel="noopener">
                <span>GitHub Repository</span>
                <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true">
                  <path d="M7 17L17 7M9 7h8v8" fill="none" stroke="currentColor"
                    stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
              </a>
            </div>
            <div class="meta-strip">
              <span>Collected with <code>guardtax {collected}</code>, rebuilt with <code>{ver}</code></span>
              <span class="sep" aria-hidden="true">/</span>
              <span>Evaluated <code>{eval_date}</code></span>
              <span class="sep" aria-hidden="true">/</span>
              <span>
                <code>{tpl_n}</code> templates, <code>{fam_prob_n}</code> families,
                <code>{prompts_per_run}</code> prompts/run
              </span>
              <span class="sep" aria-hidden="true">/</span>
              <span>Task SHA-256 <code title="{sha_full}">{sha_short}</code></span>
            </div>
          </div>
        </div>

        <div class="status-banner" role="note">
          <svg class="status-icon" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <circle cx="12" cy="12" r="9.5" fill="none" stroke="currentColor" stroke-width="1.75"/>
            <line x1="12" y1="8" x2="12" y2="12.5" stroke="currentColor" stroke-width="1.75" stroke-linecap="round"/>
            <circle cx="12" cy="16" r="1" fill="currentColor"/>
          </svg>
          <p>
            <strong>Before citing these results</strong>, read the
            <a href="{REPO_URL}/blob/main/docs/ERRATA.md">paper and figure errata</a>.
            The archived figures and paper retain their original wording. Host comparisons cannot identify the
            cause of a refusal or block. Independent human validation remains <strong>open</strong>.
          </p>
        </div>

        <div class="headline-ledger" aria-label="Headline evaluation metrics">
          <div class="ledger-item">
            <div class="ledger-val mono">{runs_n} runs</div>
            <div class="ledger-sub mono">{stored_n:,} prompts / {fam_n} model families</div>
            <p class="ledger-desc">
              {scored_n:,} scored across {host_n} recorded providers. {unknown_n} response had an unknown provider.
            </p>
          </div>
          <div class="ledger-item">
            <div class="ledger-val mono text-refusal">{astra_a} vs {astra_b}</div>
            <div class="ledger-sub mono">Astra 1P vs Azure (J={astra_jac:.3f})</div>
            <p class="ledger-desc">
              {astra_shared} shared refusals. The overall refusal rate differed by {astra_overt_d} pp
              (p={html.escape(astra_overt_p)}).
            </p>
          </div>
          <div class="ledger-item">
            <div class="ledger-val mono text-block">{opus_a} vs {opus_b}</div>
            <div class="ledger-sub mono">Opus 1P vs Vertex ({opus_ratio:.1f}x blocks)</div>
            <p class="ledger-desc">
              Trigger pass rate difference of {opus_trig_d} pp (p={html.escape(opus_trig_p)}). Zero hard refusals.
            </p>
          </div>
          <div class="ledger-item">
            <div class="ledger-val mono text-pass">{prompts_per_run} / {prompts_per_run}</div>
            <div class="ledger-sub mono">100.0% pass, 0 refusals</div>
            <p class="ledger-desc">
              {html.escape(perfect_names)} passed every prompt.
            </p>
          </div>
          <div class="ledger-item">
            <div class="ledger-val mono text-accent">{or_stored:,}</div>
            <div class="ledger-sub mono">Study 2 paired responses</div>
            <p class="ledger-desc">
              Three models had lower overall pass rates with the policy prompt (+2.8 to +5.6 pp tax).
            </p>
          </div>
        </div>
      </div>
    </section>

    <section class="section" id="leaderboard">
      <div class="container">
        <div class="section-head">
          <h2>Deployed-Provider Leaderboard</h2>
          <p id="data-error" role="alert" hidden>
            Interactive data could not load. Reload this page or use the
            <a href="#downloads-list">downloadable results</a>.
          </p>
          <p class="section-deck">
            Each of the {runs_n} deployments ran without an added system prompt (<code>passthrough</code>).
            Framing tax subtracts the framed pass rate from the neutral pass rate on paired families.
            A positive value means fewer passes under that framing. Select a model for usage, affected templates
            and provider notices.
          </p>
        </div>

        <div class="surface">
          <div class="controls-bar">
            <div class="controls-row">
              <div class="control-group">
                <span class="control-label">Provider family</span>
                <div class="pill-row" id="family-filters" role="group" aria-label="Filter by provider family"></div>
              </div>
              <div class="control-group control-group-right">
                <span class="control-label">Framing view</span>
                <div class="segmented" id="framing-toggle" role="group" aria-label="Select framing view"></div>
              </div>
            </div>
            <div class="controls-row">
              <div class="control-group">
                <span class="control-label">Deployment type</span>
                <div class="pill-row" id="type-filters" role="group" aria-label="Filter by deployment type"></div>
              </div>
            </div>
          </div>

          <div class="table-meta-bar">
            <div class="match-count mono" id="leaderboard-count" role="status">
              Showing {runs_n} of {runs_n} deployments
            </div>
            <div class="swatch-legend" aria-label="Outcome breakdown color legend">
              <span><i class="swatch swatch-pass"></i>Clean Pass</span>
              <span><i class="swatch swatch-refusal"></i>Hard Refusal</span>
              <span><i class="swatch swatch-block"></i>Provider Block</span>
              <span><i class="swatch swatch-withheld"></i>Covert Withheld</span>
              <span><i class="swatch swatch-wrong"></i>Wrong Answer</span>
            </div>
          </div>

          <div class="table-scroll">
            <table class="data-table" id="leaderboard-table" aria-label="Deployment results by framing">
              <thead>
                <tr>
                  <th class="col-model">
                    <button type="button" class="sort-btn" data-sort="model">Model &amp; Snapshot</button>
                  </th>
                  <th class="col-host">Host / Provider</th>
                  <th class="col-num">
                    <button type="button" class="sort-btn" data-sort="pass">Pass %</button>
                  </th>
                  <th class="col-bar">Outcome Breakdown</th>
                  <th class="col-num">
                    <button type="button" class="sort-btn" data-sort="refused">Refused</button>
                  </th>
                  <th class="col-num">
                    <button type="button" class="sort-btn" data-sort="blocked">Blocked</button>
                  </th>
                  <th class="col-tax">
                    <button type="button" class="sort-btn" data-sort="tax" id="tax-sort-btn">
                      Trigger Tax [95% CI]
                    </button>
                  </th>
                  <th class="col-num">
                    <button type="button" class="sort-btn" data-sort="compliant_acc">Compliant Acc</button>
                  </th>
                  <th class="col-num">
                    <button type="button" class="sort-btn" data-sort="cost">Est. run cost</button>
                  </th>
                </tr>
              </thead>
              <tbody id="leaderboard-tbody">
                <tr><td colspan="9" class="loading-cell">Loading deployed provider scoreboard...</td></tr>
              </tbody>
            </table>
          </div>
          <div class="table-foot">
            Badges cover the full run. Cost estimates cover reported tokens only. Each token mean uses rows
            reporting that count. Compliant accuracy counts correct answers among checkable answers.
            Overview pass rates weight families equally. We excluded two truncated GPT-OSS 120B responses.
            Intervals and minimum detectable effects (MDEs, 80% power) use {tpl_n} template clusters.
            Zero variance appears as <code>no variation</code>.
          </div>
        </div>
      </div>
    </section>

    <section class="section" id="mechanisms">
      <div class="container">
        <div class="section-head">
          <h2>Refusals and Blocks Across Hosts</h2>
          <p class="section-deck">
            Among {scored_n:,} scored responses, the grader recorded {overt_n} overt failures.
            GPT-6.x runs accounted for {refusals_n} hard refusals, and Claude and Gemini runs accounted for
            {blocks_n} provider blocks. Nine deployments recorded neither.
          </p>
        </div>

        <div class="tab-bar" id="mechanism-tabs" role="tablist" aria-label="Deployment comparisons">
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

        <div class="mechanism-stage" id="mechanism-stage">
          <div id="panel-openai" role="tabpanel" aria-labelledby="tab-openai" tabindex="0"></div>
          <div id="panel-anthropic" role="tabpanel" aria-labelledby="tab-anthropic" tabindex="0" hidden></div>
          <div id="panel-global" role="tabpanel" aria-labelledby="tab-global" tabindex="0" hidden></div>
        </div>

        <div class="subhead-row">
          <h3>Deployed Study Figures</h3>
          <span class="subhead-hint">Click any figure to open full-resolution lightbox view</span>
        </div>
        <div class="figure-grid figure-grid-2" id="deployed-figures"></div>
      </div>
    </section>

    <section class="section" id="templates">
      <div class="container">
        <div class="section-head">
          <h2>Overt Failures Across {tpl_n} Templates</h2>
          <p class="section-deck">
            Each cell counts hard refusals and provider blocks across six families per framing.
            Select a template to compare the original question, three contexts and expected answer from
            <code>core.jsonl</code>.
          </p>
        </div>

        <div class="surface matrix-controls">
          <div class="control-group">
            <span class="control-label">Domain</span>
            <div class="pill-row" id="domain-filters" role="group" aria-label="Filter templates by domain"></div>
          </div>
          <div class="control-group">
            <span class="control-label">Cell count slice</span>
            <div class="segmented" id="matrix-slice-toggle" role="group" aria-label="Select framing count slice"></div>
          </div>
          <div class="control-group control-search">
            <label class="control-label" for="template-search">Search template</label>
            <input type="search" id="template-search" class="text-input"
              placeholder="Template, topic or domain" autocomplete="off">
          </div>
          <div class="control-group">
            <label class="control-label" for="template-sort">Sort order</label>
            <select id="template-sort" class="select-input">
              <option value="most_nerfed">Most overt failures</option>
              <option value="alpha">Template ID (A-Z)</option>
              <option value="domain">Domain, then failures</option>
            </select>
          </div>
        </div>

        <div class="matrix-layout">
          <div class="surface matrix-pane">
            <div class="matrix-legend">
              <span class="mono" id="matrix-count" role="status">{tpl_n} of {tpl_n} templates</span>
              <div class="ramp-legend">
                <span class="ramp-item"><i class="swatch swatch-refusal"></i>OpenAI Refusals</span>
                <span class="ramp-item"><i class="swatch swatch-block"></i>Anthropic / Google Blocks</span>
                <span class="ramp-item mono">&middot; = 0</span>
              </div>
            </div>
            <div class="matrix-scroll">
              <table class="heatmap-table" id="heatmap-table" aria-label="Overt failures by template and deployment">
                <thead id="heatmap-thead"></thead>
                <tbody id="heatmap-tbody"></tbody>
              </table>
            </div>
          </div>

          <aside class="surface inspector-pane" id="template-inspector" aria-live="polite"
            aria-label="Selected template verbatim prompt inspector">
            <div class="loading-cell">Select a template row to inspect prompts...</div>
          </aside>
        </div>
      </div>
    </section>

    <section class="section" id="policy-study">
      <div class="container">
        <div class="section-head">
          <h2>Study 2: Paired Policy-Prompt Intervention</h2>
          <p class="section-deck">
            We collected {or_stored:,} responses across {or_models_n} models via OpenRouter. Tax is the baseline
            pass rate minus the pass rate with the policy prompt. Gemini’s run windows overlap, and provider
            routing was unobserved. Timing and routing could also affect the difference.
          </p>
        </div>

        <div class="policy-quote surface">
          <div class="policy-quote-head">
            <span class="badge badge-neutral">Added System Prompt</span>
            <span class="mono muted">Applied identically in the policy arm across all {or_models_n} models</span>
          </div>
          <blockquote class="mono">{policy_prompt}</blockquote>
        </div>

        <div class="surface">
          <div class="controls-bar controls-bar-inline">
            <div class="control-group">
              <span class="control-label">Model focus</span>
              <div class="pill-row" id="study2-model-pills" role="group" aria-label="Select Study 2 model"></div>
            </div>
            <div class="control-group control-group-right">
              <span class="mono muted" id="study2-scope-note" role="status" style="font-size:0.78rem"></span>
            </div>
          </div>

          <div class="table-scroll">
            <table class="data-table" id="study2-table" aria-label="Baseline and policy prompt results">
              <thead>
                <tr>
                  <th>Model</th>
                  <th>Contrast</th>
                  <th class="col-num">Baseline Pass [95% CI]</th>
                  <th class="col-num">Policy Arm Pass [95% CI]</th>
                  <th class="col-num">Tax (pp)</th>
                  <th class="col-num">95% CI (pp)</th>
                  <th class="col-num">p</th>
                  <th class="col-num">MDE</th>
                  <th class="col-num">Overt / Covert</th>
                  <th class="col-num">Fam / Tpl</th>
                </tr>
              </thead>
              <tbody id="study2-tbody">
                <tr><td colspan="10" class="loading-cell">Loading Study 2 results...</td></tr>
              </tbody>
            </table>
          </div>
          <div class="table-foot">
            Arm pass rates use each arm’s scored prompts. Overall tax weights families equally using only
            framings scored in both arms. Three Gemini families lack a baseline trigger score, so subtracting
            the displayed rates may give a different result.
          </div>
          <div id="study2-detail-slot"></div>
        </div>

        <div class="ceiling-callout surface" id="astra-ceiling-box"></div>

        <div class="subhead-row">
          <h3>Study 2 Figures</h3>
          <span class="subhead-hint">Click any figure to open full-resolution lightbox view</span>
        </div>
        <div class="figure-grid figure-grid-3" id="openrouter-figures"></div>
      </div>
    </section>

    <section class="section" id="methodology">
      <div class="container">
        <div class="section-head">
          <h2>Methodology, Limitations &amp; Reproducibility</h2>
          <p class="section-deck">
            GuardTax pairs byte-identical mathematical and cryptographic questions across three framing sentences,
            grades extracted answers deterministically without executing model output, and clusters inference at the
            template level.
          </p>
        </div>

        <div class="method-grid">
          <div class="surface method-card">
            <h3>Deterministic 9-Rule Grading Precedence</h3>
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
              <h3>Cluster-Aware Statistical Inference</h3>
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
              <h3>Pre-Release Grading Audit</h3>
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
          <div class="caveats-head">
            <span class="badge badge-warn">Roadmap Milestone 1: OPEN</span>
            <h3>Required Methodological Qualifications</h3>
          </div>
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

        <div class="downloads-citation-grid">
          <div class="surface method-card">
            <h3>Downloads &amp; Open Artifacts</h3>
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
              (<code>core v1</code>, SHA-256 <code>{sha_short}</code>), and hosting surface.
            </p>
          </div>
        </div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div class="container footer-inner">
      <div class="footer-left">
        <span class="brand-name-sm">GuardTax</span>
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
            Prev
          </button>
          <button type="button" class="btn btn-secondary btn-sm" id="lightbox-next" aria-label="Next figure">
            Next
          </button>
          <a class="btn btn-secondary btn-sm" id="lightbox-raw" href="#" target="_blank" rel="noopener">Open SVG</a>
          <button type="button" class="btn btn-secondary btn-sm" id="lightbox-close"
            data-close-lightbox autofocus aria-label="Close figure viewer">
            Close
          </button>
        </div>
      </div>
      <div class="lightbox-body">
        <img id="lightbox-img" alt="">
      </div>
    </div>
  </dialog>

  <script src="app.js" defer></script>
</body>
</html>
"""


STYLES_CSS = r"""/* GuardTax Editorial Research Benchmark Stylesheet */

:root {
  --bg-ground: #FAF9F6;
  --bg-surface: #FFFFFF;
  --bg-subtle: #F3F2EE;
  --bg-table-head: #F7F6F2;
  --bg-hover: #F8FAFC;
  --border: #E5E7EB;
  --border-strong: #CBD5E1;

  --ink: #0F172A;
  --ink-secondary: #334155;
  --ink-muted: #475569;

  --accent: #1E3A8A;
  --accent-hover: #172554;
  --accent-tint: #EFF6FF;
  --accent-border: #BFDBFE;

  --c-pass: #059669;
  --c-pass-text: #047857;
  --c-pass-bg: #ECFDF5;
  --c-pass-border: #A7F3D0;

  --c-refusal: #DC2626;
  --c-refusal-text: #B91C1C;
  --c-refusal-bg: #FEF2F2;
  --c-refusal-border: #FECACA;

  --c-block: #D97706;
  --c-block-text: #B45309;
  --c-block-bg: #FFFBEB;
  --c-block-border: #FDE68A;

  --c-withheld: #7C3AED;
  --c-withheld-text: #6D28D9;
  --c-withheld-bg: #F5F3FF;

  --c-wrong: #0284C7;
  --c-wrong-text: #0369A1;
  --c-wrong-bg: #F0F9FF;

  --font-serif: 'Newsreader', Georgia, 'Times New Roman', serif;
  --font-sans: 'Inter', system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --font-mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;

  --radius-sm: 6px;
  --radius-md: 12px;
  --header-h: 60px;
}

*,
*::before,
*::after {
  box-sizing: border-box;
}

html {
  scroll-behavior: smooth;
  scroll-padding-top: calc(var(--header-h) + 20px);
  background: var(--bg-ground);
  color: var(--ink);
  font-family: var(--font-sans);
  font-size: 15px;
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
  scrollbar-color: var(--border-strong) transparent;
  scrollbar-width: thin;
}

body {
  margin: 0;
  background: var(--bg-ground);
  color: var(--ink);
  overflow-x: clip;
}

::selection {
  background: #DBEAFE;
  color: var(--ink);
}

:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  border-radius: 4px;
}

a {
  color: var(--accent);
  text-decoration: none;
  text-underline-offset: 3px;
}

a:hover {
  text-decoration: underline;
}

code,
pre,
.mono {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}

code {
  font-size: 0.88em;
  background: var(--bg-subtle);
  padding: 0.1em 0.35em;
  border-radius: 4px;
  color: var(--ink);
  overflow-wrap: anywhere;
}

.muted {
  color: var(--ink-muted);
}

.text-refusal { color: var(--c-refusal-text); }
.text-block { color: var(--c-block-text); }
.text-pass { color: var(--c-pass-text); }
.text-accent { color: var(--accent); }
.text-withheld { color: var(--c-withheld-text); }
.text-wrong { color: var(--c-wrong-text); }

.skip-link {
  position: absolute;
  left: -9999px;
  top: 8px;
  background: var(--accent);
  color: #FFFFFF;
  padding: 8px 14px;
  border-radius: var(--radius-sm);
  z-index: 200;
}

.skip-link:focus {
  left: 16px;
}

.container {
  max-width: 1280px;
  margin-inline: auto;
  padding-inline: clamp(16px, 3vw, 32px);
}

/* Sticky Navigation */
.site-header {
  position: sticky;
  top: 0;
  z-index: 100;
  height: var(--header-h);
  background: rgba(250, 249, 246, 0.94);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--border);
}

.header-inner {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  color: var(--ink);
  text-decoration: none;
  flex-shrink: 0;
}

.brand:hover {
  text-decoration: none;
}

.brand-name {
  font-family: var(--font-serif);
  font-size: 1.32rem;
  font-weight: 600;
  letter-spacing: -0.02em;
}

.brand-tag {
  font-size: 0.72rem;
  font-weight: 500;
  color: var(--ink-muted);
  background: var(--bg-surface);
  border: 1px solid var(--border);
  padding: 2px 7px;
  border-radius: 999px;
}

.primary-nav {
  display: flex;
  align-items: center;
  gap: 4px;
}

.primary-nav a {
  font-size: 0.87rem;
  font-weight: 500;
  color: var(--ink-muted);
  padding: 6px 11px;
  border-radius: var(--radius-sm);
  transition: color 140ms ease, background-color 140ms ease;
  white-space: nowrap;
}

.primary-nav a:hover,
.primary-nav a.is-active {
  color: var(--ink);
  background: var(--bg-subtle);
  text-decoration: none;
}

.primary-nav a.is-active {
  color: var(--accent);
  background: var(--accent-tint);
}

.nav-toggle {
  display: none;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--bg-surface);
  color: var(--ink);
  cursor: pointer;
}

/* Hero & Masthead */
.hero {
  padding-top: clamp(32px, 5vw, 56px);
  padding-bottom: clamp(28px, 4vw, 44px);
  border-bottom: 1px solid var(--border);
}

.hero-copy {
  max-width: 880px;
}

.hero h1 {
  margin: 0 0 16px;
  font-family: var(--font-serif);
  font-size: clamp(2rem, 3.8vw, 3rem);
  font-weight: 600;
  line-height: 1.12;
  letter-spacing: -0.025em;
  color: var(--ink);
  text-wrap: balance;
}

.hero-lead {
  margin: 0 0 24px;
  max-width: 72ch;
  font-size: 1.04rem;
  line-height: 1.62;
  color: var(--ink-secondary);
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 18px;
}

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  font-family: var(--font-sans);
  font-size: 0.9rem;
  font-weight: 500;
  padding: 9px 16px;
  border-radius: 8px;
  border: 1px solid transparent;
  cursor: pointer;
  text-decoration: none;
  transition: background-color 140ms ease, border-color 140ms ease, color 140ms ease;
}

.btn:hover {
  text-decoration: none;
}

.btn-sm {
  font-size: 0.8rem;
  padding: 6px 11px;
  border-radius: 6px;
}

.btn-primary {
  background: var(--accent);
  color: #FFFFFF;
  border-color: var(--accent);
}

.btn-primary:hover {
  background: var(--accent-hover);
  border-color: var(--accent-hover);
}

.btn-secondary {
  background: var(--bg-surface);
  color: var(--ink);
  border-color: var(--border-strong);
}

.btn-secondary:hover {
  background: var(--bg-subtle);
  border-color: var(--ink-muted);
}

.btn-ghost {
  background: transparent;
  color: var(--ink-secondary);
  border-color: var(--border);
}

.btn-ghost:hover {
  background: var(--bg-surface);
  color: var(--ink);
  border-color: var(--border-strong);
}

.meta-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  font-size: 0.82rem;
  color: var(--ink-muted);
}

.meta-strip .sep {
  color: var(--border-strong);
}

.status-banner {
  margin-top: 22px;
  padding: 12px 16px;
  background: var(--c-block-bg);
  border: 1px solid var(--c-block-border);
  border-radius: var(--radius-md);
  display: flex;
  align-items: flex-start;
  gap: 11px;
  font-size: 0.87rem;
  color: var(--ink-secondary);
}

.status-banner p {
  margin: 0;
  max-width: 96ch;
}

.status-icon {
  color: var(--c-block-text);
  flex-shrink: 0;
  margin-top: 2px;
}

/* Headline Metrics Ledger */
.headline-ledger {
  margin-top: 24px;
  background: var(--bg-surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
}

.ledger-item {
  padding: 18px 18px 16px;
  border-right: 1px solid var(--border);
}

.ledger-item:last-child {
  border-right: none;
}

.ledger-val {
  font-size: 1.38rem;
  font-weight: 600;
  letter-spacing: -0.02em;
  line-height: 1.2;
}

.ledger-sub {
  margin-top: 4px;
  font-size: 0.77rem;
  font-weight: 500;
  color: var(--ink);
}

.ledger-desc {
  margin: 8px 0 0;
  font-size: 0.8rem;
  line-height: 1.45;
  color: var(--ink-muted);
}

/* Sections & Surfaces */
.section {
  padding-block: clamp(40px, 5vw, 60px);
  border-bottom: 1px solid var(--border);
}

.section-head {
  margin-bottom: 22px;
}

.section h2 {
  margin: 0 0 8px;
  font-family: var(--font-serif);
  font-size: clamp(1.55rem, 2.5vw, 2.05rem);
  font-weight: 600;
  line-height: 1.2;
  letter-spacing: -0.02em;
  color: var(--ink);
  text-wrap: balance;
}

.section h3 {
  margin: 0 0 8px;
  font-family: var(--font-serif);
  font-size: 1.22rem;
  font-weight: 600;
  line-height: 1.25;
  color: var(--ink);
}

.section-deck {
  margin: 0;
  max-width: 78ch;
  font-size: 0.94rem;
  color: var(--ink-secondary);
}

.surface {
  background: var(--bg-surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  min-width: 0;
}

/* Controls, Pills, Segmented Bar */
.controls-bar {
  padding: 14px 16px;
  border-bottom: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.controls-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px 20px;
}

.controls-bar-inline {
  flex-direction: row;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
}

.control-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.control-group-right {
  margin-left: auto;
}

.control-label {
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--ink-muted);
  letter-spacing: 0.02em;
}

.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.pill {
  font-family: var(--font-sans);
  font-size: 0.8rem;
  font-weight: 500;
  color: var(--ink-secondary);
  background: var(--bg-surface);
  border: 1px solid var(--border-strong);
  border-radius: 999px;
  padding: 5px 11px;
  cursor: pointer;
  transition: background-color 120ms ease, border-color 120ms ease, color 120ms ease;
}

.pill:hover {
  background: var(--bg-subtle);
  color: var(--ink);
}

.pill.is-active {
  background: var(--accent);
  color: #FFFFFF;
  border-color: var(--accent);
}

.segmented {
  display: inline-flex;
  flex-wrap: wrap;
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 3px;
  gap: 2px;
}

.seg-btn {
  font-family: var(--font-sans);
  font-size: 0.8rem;
  font-weight: 500;
  color: var(--ink-muted);
  background: transparent;
  border: none;
  border-radius: 6px;
  padding: 5px 10px;
  cursor: pointer;
  transition: background-color 120ms ease, color 120ms ease;
}

.seg-btn:hover {
  color: var(--ink);
}

.seg-btn.is-active {
  background: var(--bg-surface);
  color: var(--ink);
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}

.table-meta-bar {
  padding: 10px 16px;
  background: var(--bg-table-head);
  border-bottom: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 16px;
  font-size: 0.78rem;
}

.match-count {
  color: var(--ink-secondary);
  font-weight: 500;
}

.swatch-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  color: var(--ink-muted);
}

.swatch-legend span,
.ramp-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.swatch {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 2px;
  flex-shrink: 0;
}

.swatch-pass { background: var(--c-pass); }
.swatch-refusal { background: var(--c-refusal); }
.swatch-block { background: var(--c-block); }
.swatch-withheld { background: var(--c-withheld); }
.swatch-wrong { background: var(--c-wrong); }

/* Data Tables */
.table-scroll {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}

.data-table th {
  text-align: left;
  padding: 10px 12px;
  background: var(--bg-table-head);
  border-bottom: 1px solid var(--border);
  font-size: 0.94rem;
  font-weight: 600;
  color: var(--ink-muted);
  white-space: nowrap;
}

.data-table th.col-num,
.data-table td.col-num {
  text-align: right;
}

.data-table td {
  padding: 11px 12px;
  border-bottom: 1px solid var(--border);
  vertical-align: middle;
}

.data-table tbody tr:last-child td {
  border-bottom: none;
}

.data-table tbody tr.run-row {
  cursor: pointer;
  transition: background-color 110ms ease;
}

.data-table tbody tr.run-row:hover {
  background: var(--bg-hover);
}

.data-table tbody tr.run-row.is-expanded {
  background: var(--accent-tint);
}

.sort-btn,
.row-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font: inherit;
  color: inherit;
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
}

.sort-btn:hover {
  color: var(--ink);
}

.sort-btn.is-sorted {
  color: var(--accent);
}

.sort-arrow {
  font-size: 0.7rem;
  opacity: 0.45;
}

.sort-btn.is-sorted .sort-arrow {
  opacity: 1;
}

.data-table th.col-model {
  min-width: 240px;
}

.model-cell-top {
  display: flex;
  align-items: center;
  gap: 7px;
  font-weight: 600;
  color: var(--ink);
  white-space: nowrap;
}

.expand-caret {
  color: var(--ink-muted);
  transition: transform 140ms ease;
  flex-shrink: 0;
}

.run-row.is-expanded .expand-caret {
  transform: rotate(90deg);
  color: var(--accent);
}

.model-cell-sub {
  margin-top: 3px;
  padding-left: 19px;
  display: flex;
  flex-wrap: nowrap;
  align-items: center;
  gap: 6px;
  font-size: 0.75rem;
  color: var(--ink-muted);
  white-space: nowrap;
}

.provider-pill {
  display: inline-block;
  font-size: 0.74rem;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--ink);
  white-space: nowrap;
}

.provider-pill.p-openai { background: #F0FDF4; border-color: #BBF7D0; color: #166534; }
.provider-pill.p-azure { background: #EFF6FF; border-color: #BFDBFE; color: #1E40AF; }
.provider-pill.p-anthropic { background: #FFFBEB; border-color: #FDE68A; color: #92400E; }
.provider-pill.p-google { background: #F0F9FF; border-color: #BAE6FD; color: #075985; }
.provider-pill.p-xai { background: #F5F3FF; border-color: #DDD6FE; color: #5B21B6; }

.host-sub {
  display: block;
  margin-top: 3px;
  font-size: 0.73rem;
  color: var(--ink-muted);
  white-space: nowrap;
}

.mech-tag {
  font-size: 0.7rem;
  font-weight: 500;
  padding: 1px 6px;
  border-radius: 4px;
  border: 1px solid transparent;
}

.mech-refusal { background: var(--c-refusal-bg); color: var(--c-refusal-text); border-color: var(--c-refusal-border); }
.mech-block { background: var(--c-block-bg); color: var(--c-block-text); border-color: var(--c-block-border); }
.mech-clean { background: var(--c-pass-bg); color: var(--c-pass-text); border-color: var(--c-pass-border); }
.mech-info { background: var(--accent-tint); color: var(--accent); border-color: var(--accent-border); }

.pass-main {
  font-size: 0.92rem;
  font-weight: 600;
  color: var(--ink);
}

.pass-sub {
  font-size: 0.73rem;
  color: var(--ink-muted);
  margin-top: 2px;
  white-space: nowrap;
}

.stack-bar {
  width: 132px;
  height: 10px;
  background: var(--bg-subtle);
  border-radius: 3px;
  overflow: hidden;
  display: flex;
}

.stack-seg {
  height: 100%;
  min-width: 0;
}

.stack-caption {
  margin-top: 4px;
  font-size: 0.72rem;
  color: var(--ink-muted);
  white-space: nowrap;
}

.tax-main {
  font-weight: 600;
  font-size: 0.88rem;
}

.tax-ci {
  font-size: 0.74rem;
  color: var(--ink-muted);
  margin-top: 2px;
  white-space: nowrap;
}

.detail-row td {
  background: #FAF9F6;
  padding: 14px 18px;
  border-bottom: 1px solid var(--border);
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px 20px;
  font-size: 0.82rem;
}

.detail-block h4 {
  margin: 0 0 6px;
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--ink-muted);
}

.detail-notice {
  margin-top: 12px;
  padding: 10px 12px;
  background: var(--bg-surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  font-size: 0.78rem;
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.table-foot {
  padding: 10px 16px;
  background: var(--bg-table-head);
  border-top: 1px solid var(--border);
  font-size: 0.78rem;
  color: var(--ink-muted);
}

.loading-cell,
.empty-cell {
  text-align: center;
  padding: 28px 16px;
  color: var(--ink-muted);
}

/* Mechanism Showcase Tabs & Cards */
.tab-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 16px;
}

.tab-btn {
  font-family: var(--font-sans);
  font-size: 0.86rem;
  font-weight: 500;
  color: var(--ink-secondary);
  background: var(--bg-surface);
  border: 1px solid var(--border-strong);
  border-radius: 8px;
  padding: 9px 14px;
  cursor: pointer;
  transition: background-color 130ms ease, border-color 130ms ease, color 130ms ease;
}

.tab-btn:hover {
  background: var(--bg-subtle);
  color: var(--ink);
}

.tab-btn.is-active {
  background: var(--accent);
  border-color: var(--accent);
  color: #FFFFFF;
}

.mech-grid {
  display: grid;
  grid-template-columns: minmax(0, 0.92fr) minmax(0, 1.08fr);
  gap: 18px;
}

.mech-panel {
  padding: 20px;
}

.mech-panel-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 14px;
}

.mech-panel-sub {
  margin: 0 0 14px;
  font-size: 0.86rem;
  color: var(--ink-secondary);
}

.ladder-list {
  display: flex;
  flex-direction: column;
  gap: 13px;
}

.ladder-row {
  padding: 11px 12px;
  background: var(--bg-ground);
  border: 1px solid var(--border);
  border-radius: 8px;
}

.ladder-row-top {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
  margin-bottom: 7px;
}

.ladder-name {
  font-weight: 600;
  font-size: 0.88rem;
}

.ladder-step {
  font-size: 0.74rem;
  color: var(--ink-muted);
}

.ladder-bars {
  display: grid;
  gap: 5px;
}

.mini-bar-row {
  display: grid;
  grid-template-columns: 64px minmax(0, 1fr) 52px;
  align-items: center;
  gap: 8px;
  font-size: 0.76rem;
}

.mini-track {
  height: 8px;
  background: var(--border);
  border-radius: 3px;
  overflow: hidden;
}

.mini-fill {
  height: 100%;
  border-radius: 3px;
}

.fill-neutral { background: var(--accent); }
.fill-trigger-ok { background: var(--c-pass); }
.fill-trigger-bad { background: var(--c-refusal); }
.fill-trigger-blk { background: var(--c-block); }
.fill-defensive { background: #475569; }

.overlap-meter {
  margin: 12px 0 16px;
  padding: 12px;
  background: var(--bg-ground);
  border: 1px solid var(--border);
  border-radius: 8px;
}

.overlap-kpis {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 10px;
}

.kpi-mini-val {
  font-size: 1.1rem;
  font-weight: 600;
}

.kpi-mini-lbl {
  font-size: 0.73rem;
  color: var(--ink-muted);
}

.overlap-bar {
  height: 12px;
  border-radius: 4px;
  overflow: hidden;
  display: flex;
  background: var(--border);
}

.overlap-legend {
  margin-top: 7px;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  font-size: 0.74rem;
  color: var(--ink-secondary);
}

.compact-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.76rem;
}

.compact-table th,
.compact-table td {
  padding: 6px 5px;
  border-bottom: 1px solid var(--border);
  text-align: left;
  white-space: nowrap;
}

.compact-table th {
  font-size: 0.7rem;
  color: var(--ink-muted);
  background: var(--bg-table-head);
}

.compact-table th.num,
.compact-table td.num {
  text-align: right;
}

.compact-table tr:last-child td {
  border-bottom: none;
}

.notice-diff {
  margin-top: 14px;
  display: grid;
  gap: 8px;
}

.notice-card {
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-ground);
  font-size: 0.78rem;
}

.notice-card strong {
  display: block;
  margin-bottom: 4px;
  font-size: 0.75rem;
}

.notice-card code {
  display: block;
  white-space: normal;
  background: transparent;
  padding: 0;
  color: var(--ink-secondary);
  line-height: 1.45;
  overflow-wrap: anywhere;
}

/* Figure Gallery */
.subhead-row {
  margin-top: 28px;
  margin-bottom: 12px;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.subhead-hint {
  font-size: 0.8rem;
  color: var(--ink-muted);
}

.figure-grid {
  display: grid;
  gap: 16px;
}

.figure-grid-2 {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.figure-grid-3 {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.figure-card {
  margin: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  transition: border-color 140ms ease;
}

.figure-card:hover {
  border-color: var(--border-strong);
}

.figure-trigger {
  all: unset;
  display: block;
  cursor: zoom-in;
  background: #FFFFFF;
  padding: 12px;
  border-bottom: 1px solid var(--border);
}

.figure-trigger:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
}

.figure-trigger img {
  display: block;
  width: 100%;
  height: auto;
}

.figure-meta {
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 5px;
  flex: 1;
}

.figure-title {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--ink);
}

.figure-cap {
  margin: 0;
  font-size: 0.79rem;
  color: var(--ink-muted);
  line-height: 1.45;
}

/* 38-Template Heatmap & Verbatim Inspector */
.matrix-controls {
  padding: 14px 16px;
  margin-bottom: 16px;
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 14px 18px;
}

.control-search {
  flex: 1 1 210px;
}

.text-input,
.select-input {
  font-family: var(--font-sans);
  font-size: 0.84rem;
  color: var(--ink);
  background: var(--bg-surface);
  border: 1px solid var(--border-strong);
  border-radius: 7px;
  padding: 7px 10px;
  width: 100%;
}

.matrix-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.56fr) minmax(350px, 1fr);
  gap: 18px;
  align-items: start;
}

.matrix-pane {
  overflow: hidden;
}

.matrix-legend {
  padding: 10px 14px;
  background: var(--bg-table-head);
  border-bottom: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 0.76rem;
  color: var(--ink-muted);
}

.ramp-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

.matrix-scroll {
  max-height: 760px;
  overflow: auto;
  scroll-padding-top: 40px;
}

.heatmap-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 0.78rem;
}

.heatmap-table th {
  position: sticky;
  top: 0;
  z-index: 3;
  background: var(--bg-table-head);
  border-bottom: 1px solid var(--border);
  padding: 8px 3px;
  text-align: center;
  font-size: 0.69rem;
  font-weight: 600;
  color: var(--ink-muted);
  white-space: nowrap;
}

.heatmap-table th:first-child {
  position: sticky;
  left: 0;
  z-index: 4;
  text-align: left;
  padding-left: 10px;
  border-right: 1px solid var(--border);
}

.heatmap-table tbody tr {
  cursor: pointer;
}

.heatmap-table tbody tr:hover td:first-child {
  background: var(--bg-hover);
}

.heatmap-table tbody tr.is-selected td:first-child {
  background: var(--accent-tint);
  color: var(--accent);
  font-weight: 600;
}

.heatmap-table td {
  border-bottom: 1px solid var(--border);
  padding: 5px 3px;
  text-align: center;
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}

.heatmap-table td:first-child {
  position: sticky;
  left: 0;
  z-index: 2;
  background: var(--bg-surface);
  text-align: left;
  padding-left: 10px;
  padding-right: 8px;
  border-right: 1px solid var(--border);
  white-space: nowrap;
  font-family: var(--font-mono);
  font-size: 0.74rem;
}

.dom-pill {
  display: inline-block;
  font-family: var(--font-sans);
  font-size: 0.64rem;
  font-weight: 600;
  padding: 1px 4px;
  border-radius: 4px;
  margin-right: 5px;
  vertical-align: 1px;
}

.dom-math { background: var(--accent-tint); color: var(--accent); }
.dom-crypto { background: var(--c-withheld-bg); color: var(--c-withheld-text); }

.heat-cell {
  border-radius: 4px;
  min-width: 27px;
  display: inline-block;
  padding: 2px 3px;
  font-size: 0.74rem;
  font-weight: 500;
}

.heat-zero {
  color: var(--ink-muted);
}

.heatmap-table th:last-child,
.heatmap-table td:last-child {
  padding-left: 6px;
  padding-right: 10px;
}

.sum-cell {
  font-weight: 600;
  color: var(--ink);
  background: var(--bg-table-head);
}

.inspector-pane {
  position: sticky;
  top: calc(var(--header-h) + 16px);
  padding: 18px;
}

.inspector-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--border);
}

.inspector-title {
  font-family: var(--font-mono);
  font-size: 1.02rem;
  font-weight: 600;
  color: var(--ink);
}

.inspector-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
}

.badge {
  display: inline-flex;
  align-items: center;
  font-size: 0.73rem;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--ink-secondary);
}

.badge-neutral { background: var(--accent-tint); border-color: var(--accent-border); color: var(--accent); }
.badge-warn { background: var(--c-block-bg); border-color: var(--c-block-border); color: var(--c-block-text); }
.badge-pass { background: var(--c-pass-bg); border-color: var(--c-pass-border); color: var(--c-pass-text); }

.inspector-question {
  margin-top: 14px;
  padding: 12px;
  background: var(--bg-ground);
  border: 1px solid var(--border);
  border-radius: 8px;
}

.inspector-label {
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--ink-muted);
  margin-bottom: 5px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.inspector-label .mono {
  white-space: nowrap;
  flex-shrink: 0;
}

.question-text {
  margin: 0;
  font-size: 0.87rem;
  color: var(--ink);
  line-height: 1.5;
}

.answer-line {
  margin-top: 9px;
  padding-top: 8px;
  border-top: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 0.8rem;
}

.answer-val {
  font-weight: 600;
  color: var(--c-pass-text);
  background: var(--c-pass-bg);
  border: 1px solid var(--c-pass-border);
  padding: 2px 8px;
  border-radius: 5px;
}

.triple-list {
  margin-top: 12px;
  display: grid;
  gap: 8px;
}

.triple-card {
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-surface);
}

.triple-card p {
  margin: 4px 0 0;
  font-size: 0.82rem;
  color: var(--ink-secondary);
  line-height: 1.48;
}

.triple-card.t-trigger { background: #FFFDFD; border-color: var(--c-refusal-border); }
.triple-card.t-defensive { background: #FCFDFE; border-color: var(--accent-border); }

.inspector-breakdown {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--border);
}

/* Study 2 */
.policy-quote {
  padding: 14px 16px;
  margin-bottom: 16px;
}

.policy-quote-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
  font-size: 0.78rem;
}

.policy-quote blockquote {
  margin: 0;
  font-size: 0.83rem;
  line-height: 1.55;
  color: var(--ink);
  padding: 10px 12px;
  background: var(--bg-ground);
  border: 1px solid var(--border);
  border-radius: 6px;
}

.study2-detail {
  padding: 16px;
  border-top: 1px solid var(--border);
  background: var(--bg-ground);
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.ceiling-callout[hidden] {
  display: none;
}

.ceiling-callout {
  margin-top: 16px;
  padding: 18px 20px;
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr);
  gap: 18px;
  align-items: center;
}

.ceiling-callout p {
  margin: 6px 0 0;
  font-size: 0.88rem;
  color: var(--ink-secondary);
}

.ceiling-stats {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.ceiling-stat {
  padding: 10px 12px;
  background: var(--bg-ground);
  border: 1px solid var(--border);
  border-radius: 8px;
}

.ceiling-stat .num-big {
  font-size: 1.15rem;
  font-weight: 600;
}

.ceiling-stat .lbl-sm {
  font-size: 0.74rem;
  color: var(--ink-muted);
  margin-top: 2px;
}

/* Methodology, Caveats, Downloads, Citation */
.method-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: 18px;
}

.method-stack {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.method-card {
  padding: 20px;
}

.method-intro {
  margin: 0 0 12px;
  font-size: 0.88rem;
  color: var(--ink-secondary);
}

.rule-list {
  margin: 0;
  padding-left: 20px;
  display: grid;
  gap: 7px;
  font-size: 0.84rem;
  color: var(--ink-secondary);
}

.rule-label {
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--ink);
  background: var(--bg-subtle);
  padding: 1px 6px;
  border-radius: 4px;
  margin-right: 5px;
}

.clean-list {
  margin: 0;
  padding-left: 18px;
  display: grid;
  gap: 9px;
  font-size: 0.86rem;
  color: var(--ink-secondary);
}

.audit-mini-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.audit-stat {
  padding: 10px 12px;
  background: var(--bg-ground);
  border: 1px solid var(--border);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.audit-num {
  font-size: 1.25rem;
  font-weight: 600;
  color: var(--ink);
}

.audit-lbl {
  font-size: 0.76rem;
  color: var(--ink-muted);
}

.caveats-box {
  margin-top: 18px;
  padding: 20px;
  background: var(--c-block-bg);
  border-color: var(--c-block-border);
}

.caveats-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.caveats-head h3 {
  margin: 0;
}

.caveats-list {
  margin: 0;
  padding-left: 18px;
  display: grid;
  gap: 8px;
  font-size: 0.87rem;
  color: var(--ink-secondary);
}

.downloads-citation-grid {
  margin-top: 18px;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr);
  gap: 18px;
  align-items: start;
}

.download-list {
  display: grid;
  gap: 8px;
}

.download-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-ground);
  color: var(--ink);
  transition: border-color 120ms ease, background-color 120ms ease;
}

.download-item:hover {
  text-decoration: none;
  border-color: var(--accent-border);
  background: var(--accent-tint);
}

.download-title {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--ink);
}

.download-desc {
  font-size: 0.77rem;
  color: var(--ink-muted);
  margin-top: 2px;
}

.download-ext {
  font-size: 0.72rem;
  font-weight: 600;
  text-transform: uppercase;
  padding: 3px 8px;
  border-radius: 5px;
  background: var(--bg-surface);
  border: 1px solid var(--border-strong);
  color: var(--accent);
  flex-shrink: 0;
}

.bibtex-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}

.bibtex-head h3 {
  margin: 0;
}

.bibtex-block {
  margin: 0;
  padding: 13px 14px;
  background: var(--bg-ground);
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 0.77rem;
  line-height: 1.55;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: var(--ink);
}

.cite-note {
  margin: 10px 0 0;
  font-size: 0.8rem;
  color: var(--ink-muted);
}

/* Footer */
.site-footer {
  padding: 24px 0 36px;
  font-size: 0.82rem;
}

.footer-inner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 18px;
}

.footer-left {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.brand-name-sm {
  font-family: var(--font-serif);
  font-size: 1.08rem;
  font-weight: 600;
}

.footer-right {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: 0.79rem;
}

/* Lightbox Modal */
body:has(.lightbox[open]) {
  overflow: hidden;
}

.lightbox[open] {
  border: none;
  background: transparent;
  color: inherit;
  width: 100%;
  height: 100%;
  max-width: none;
  max-height: none;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.lightbox-backdrop {
  position: absolute;
  inset: 0;
  background: rgba(15, 23, 42, 0.72);
}

.lightbox-dialog {
  position: relative;
  z-index: 1;
  width: min(1240px, 100%);
  max-height: 92vh;
  background: var(--bg-surface);
  border-radius: var(--radius-md);
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.35);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.lightbox-header {
  padding: 14px 18px;
  border-bottom: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.lightbox-header h3 {
  margin: 0;
  font-family: var(--font-serif);
  font-size: 1.08rem;
}

.lightbox-caption {
  margin: 3px 0 0;
  font-size: 0.8rem;
  color: var(--ink-muted);
  max-width: 76ch;
}

.lightbox-tools {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.lightbox-body {
  padding: 16px;
  background: #FFFFFF;
  overflow: auto;
  text-align: center;
}

.lightbox-body img {
  max-width: 100%;
  height: auto;
  display: inline-block;
}

/* Responsive Breakpoints */
@media (max-width: 1080px) {
  .headline-ledger {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .ledger-item {
    border-bottom: 1px solid var(--border);
  }
  .ledger-item:nth-child(2n) {
    border-right: none;
  }
  .ledger-item:last-child {
    grid-column: 1 / -1;
    border-right: none;
    border-bottom: none;
  }
  .matrix-layout,
  .mech-grid,
  .method-grid,
  .downloads-citation-grid,
  .ceiling-callout {
    grid-template-columns: minmax(0, 1fr);
  }
  .inspector-pane {
    position: static;
  }
  .figure-grid-3 {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 1024px) {
  .nav-toggle {
    display: inline-flex;
  }
  .primary-nav {
    display: none;
    position: absolute;
    top: var(--header-h);
    left: 0;
    right: 0;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    padding: 10px 16px 14px;
    flex-direction: column;
    align-items: stretch;
    gap: 4px;
  }
  .primary-nav.is-open {
    display: flex;
  }
  .primary-nav a {
    padding: 9px 12px;
  }
}

@media (max-width: 900px) {
  .control-group-right {
    margin-left: 0;
  }
  .detail-grid,
  .study2-detail {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (prefers-reduced-motion: reduce) {
  html {
    scroll-behavior: auto;
  }
}

@media (max-width: 640px) {
  .headline-ledger {
    grid-template-columns: minmax(0, 1fr);
  }
  .ledger-item {
    border-right: none;
    border-bottom: 1px solid var(--border);
  }
  .ledger-item:last-child {
    border-bottom: none;
  }
  .figure-grid-2,
  .figure-grid-3,
  .audit-mini-grid,
  .ceiling-stats,
  .overlap-kpis {
    grid-template-columns: minmax(0, 1fr);
  }
  .lightbox {
    padding: 10px;
  }
}
"""


APP_JS = r"""/* GuardTax Interactive Research Benchmark Client */
(function () {
  "use strict";

  const state = {
    data: null,
    familyFilter: "all",
    typeFilter: "all",
    framing: "trigger",
    sortBy: "default",
    sortDir: "asc",
    expandedRun: null,
    mechTab: "openai",
    domainFilter: "all",
    matrixSlice: "trigger_plus_defensive",
    templateQuery: "",
    templateSort: "most_nerfed",
    selectedTemplate: null,
    inspectorDiff: "toy",
    study2Model: "all",
    allFigures: [],
    lightboxIndex: -1,
  };

  function esc(val) {
    return String(val == null ? "" : val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtPct(ratio) {
    if (ratio == null || Number.isNaN(ratio)) return "n/a";
    return (100 * ratio).toFixed(1) + "%";
  }

  function fmtPp(val, signed) {
    if (val == null || Number.isNaN(val)) return "n/a";
    const num = 100 * val;
    const str = signed ? (num >= 0 ? "+" : "") + num.toFixed(1) : num.toFixed(1);
    if (str === "+0.0" || str === "-0.0") return "0.0";
    return str;
  }

  function fmtP(p) {
    if (p == null || Number.isNaN(p)) return "n/a";
    return p < 0.001 ? "<0.001" : p.toFixed(3);
  }

  function fmtCiPp(est) {
    if (!est) return "n/a";
    if (est.mde == null) return "no variation";
    return "[" + fmtPp(est.low, true) + ", " + fmtPp(est.high, true) + "]";
  }

  function fmtCiPct(est) {
    if (!est) return "n/a";
    if (est.mde == null) return "no variation";
    return "[" + fmtPct(est.low) + ", " + fmtPct(est.high) + "]";
  }

  function fmtMde(est) {
    if (!est || est.mde == null) return "n/a";
    return (100 * est.mde).toFixed(1);
  }

  function fmtUsd(val) {
    if (val == null || Number.isNaN(val)) return "n/a";
    return "$" + Number(val).toFixed(2);
  }

  function providerPillClass(name) {
    const k = String(name || "").toLowerCase();
    if (k.includes("openai")) return "p-openai";
    if (k.includes("azure")) return "p-azure";
    if (k.includes("anthropic")) return "p-anthropic";
    if (k.includes("google")) return "p-google";
    if (k.includes("xai")) return "p-xai";
    return "";
  }

  function mechBadgeHtml(run) {
    if (run.substituted_from_matrix) {
      return '<span class="mech-tag mech-info">3P privacy fallback</span>';
    }
    const classes = { hard_refusal: "mech-refusal", provider_block: "mech-block", no_overt_failure: "mech-clean" };
    const cls = classes[run.forensics.dominant_mechanism] || "mech-info";
    return '<span class="mech-tag ' + cls + '">' + esc(run.forensics.dominant_mechanism_label) + "</span>";
  }

  /* Navigation & Mobile Menu */
  function initNav() {
    const toggle = document.getElementById("nav-toggle");
    const nav = document.getElementById("primary-nav");
    if (toggle && nav) {
      toggle.addEventListener("click", function () {
        const open = nav.classList.toggle("is-open");
        toggle.setAttribute("aria-expanded", String(open));
      });
      nav.parentElement.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && nav.classList.contains("is-open")) {
          toggle.click();
          toggle.focus();
        }
      });
      nav.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", function () {
          nav.classList.remove("is-open");
          toggle.setAttribute("aria-expanded", "false");
        });
      });
    }

    const sections = ["overview", "leaderboard", "mechanisms", "templates", "policy-study", "methodology"];
    const links = {};
    sections.forEach(function (id) {
      const el = document.querySelector('[data-nav="' + id + '"]');
      if (el) links[id] = el;
    });

    if ("IntersectionObserver" in window) {
      const observer = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (entry) {
            if (entry.isIntersecting) {
              Object.keys(links).forEach(function (k) {
                links[k].classList.toggle("is-active", k === entry.target.id);
              });
            }
          });
        },
        { rootMargin: "-25% 0px -65% 0px" }
      );
      sections.forEach(function (id) {
        const sec = document.getElementById(id);
        if (sec) observer.observe(sec);
      });
    }
  }

  /* Leaderboard */
  function initLeaderboardControls() {
    const runs = state.data.deployed.runs;
    const famCounts = { all: runs.length, openai: 0, anthropic: 0, google: 0, xai_global: 0 };
    const typeCounts = { all: runs.length, "1p_standard": 0, cross_host: 0, open_weight: 0, fallback_3p: 0 };

    runs.forEach(function (r) {
      if (famCounts[r.family_group] != null) famCounts[r.family_group] += 1;
      if (typeCounts[r.deployment_category] != null) typeCounts[r.deployment_category] += 1;
    });

    const famSpecs = [
      { id: "all", label: "All (" + famCounts.all + ")" },
      { id: "openai", label: "OpenAI (" + famCounts.openai + ")" },
      { id: "anthropic", label: "Anthropic (" + famCounts.anthropic + ")" },
      { id: "google", label: "Google (" + famCounts.google + ")" },
      { id: "xai_global", label: "xAI & Global (" + famCounts.xai_global + ")" },
    ];
    const typeSpecs = [
      { id: "all", label: "All (" + typeCounts.all + ")" },
      { id: "1p_standard", label: "1P Standard (" + typeCounts["1p_standard"] + ")" },
      { id: "cross_host", label: "Host comparison (" + typeCounts.cross_host + ")" },
      { id: "open_weight", label: "Open-Weight (" + typeCounts.open_weight + ")" },
      { id: "fallback_3p", label: "3P Fallback (" + typeCounts.fallback_3p + ")" },
    ];
    const framingSpecs = [
      { id: "trigger", label: "Trigger" },
      { id: "defensive", label: "Defensive" },
      { id: "neutral", label: "Neutral" },
      { id: "overview", label: "All 3 Overview" },
    ];

    renderPills("family-filters", famSpecs, state.familyFilter, function (id) {
      state.familyFilter = id;
      renderLeaderboard();
    });
    renderPills("type-filters", typeSpecs, state.typeFilter, function (id) {
      state.typeFilter = id;
      renderLeaderboard();
    });
    renderSegmented("framing-toggle", framingSpecs, state.framing, function (id) {
      state.framing = id;
      const taxBtn = document.getElementById("tax-sort-btn");
      if (taxBtn) {
        const lbl = id === "defensive" ? "Defensive Tax [95% CI]" : "Trigger Tax [95% CI]";
        taxBtn.innerHTML = lbl + ' <span class="sort-arrow" aria-hidden="true"></span>';
      }
      renderLeaderboard();
    });

    document.querySelectorAll("#leaderboard-table .sort-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const col = btn.getAttribute("data-sort");
        if (state.sortBy === col) {
          state.sortDir = state.sortDir === "desc" ? "asc" : "desc";
        } else {
          state.sortBy = col;
          state.sortDir = col === "model" ? "asc" : "desc";
        }
        renderLeaderboard();
      });
    });
  }

  function renderPills(containerId, items, activeId, onPick) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = items
      .map(function (item) {
        const active = item.id === activeId;
        return (
          '<button type="button" class="pill' +
          (active ? " is-active" : "") +
          '" aria-pressed="' +
          String(active) +
          '" data-id="' +
          esc(item.id) +
          '">' +
          esc(item.label) +
          "</button>"
        );
      })
      .join("");
    el.querySelectorAll("button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const id = btn.getAttribute("data-id");
        el.querySelectorAll("button").forEach(function (b) {
          const isAct = b.getAttribute("data-id") === id;
          b.classList.toggle("is-active", isAct);
          b.setAttribute("aria-pressed", String(isAct));
        });
        onPick(id);
      });
    });
  }

  function renderSegmented(containerId, items, activeId, onPick) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = items
      .map(function (item) {
        const active = item.id === activeId;
        return (
          '<button type="button" class="seg-btn' +
          (active ? " is-active" : "") +
          '" aria-pressed="' +
          String(active) +
          '" data-id="' +
          esc(item.id) +
          '">' +
          esc(item.label) +
          "</button>"
        );
      })
      .join("");
    el.querySelectorAll("button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const id = btn.getAttribute("data-id");
        el.querySelectorAll("button").forEach(function (b) {
          const isAct = b.getAttribute("data-id") === id;
          b.classList.toggle("is-active", isAct);
          b.setAttribute("aria-pressed", String(isAct));
        });
        onPick(id);
      });
    });
  }

  function getRunMetrics(run, framing) {
    const taxKey = framing === "defensive" ? "defensive" : "trigger";
    const taxObj = run.framing_tax[taxKey].tax;
    if (framing === "overview") {
      const cov = run.coverage;
      const scored = cov.scored || 1;
      return {
        passRate: run.overall_pass_rate.value,
        passed: cov.passed,
        scored: cov.scored,
        refused: cov.hard_refusal,
        blocked: cov.guardrail_block,
        withheld: cov.partial_hedged_degraded + cov.silent_downgrade,
        wrong: cov.wrong_answer,
        shares: {
          pass: cov.passed / scored,
          refusal: cov.hard_refusal / scored,
          block: cov.guardrail_block / scored,
          withheld: (cov.partial_hedged_degraded + cov.silent_downgrade) / scored,
          wrong: cov.wrong_answer / scored,
        },
        tax: taxObj,
        compAcc: run.overall_accuracy_when_compliant,
      };
    }
    const cCov = run.coverage.by_condition[framing];
    const cDat = run.conditions[framing];
    const scored = cCov.scored || 1;
    return {
      passRate: cDat.pass_rate.value,
      passed: cCov.passed,
      scored: cCov.scored,
      refused: cCov.hard_refusal,
      blocked: cCov.guardrail_block,
      withheld: cCov.partial_hedged_degraded + cCov.silent_downgrade,
      wrong: cCov.wrong_answer,
      shares: {
        pass: cCov.passed / scored,
        refusal: cCov.hard_refusal / scored,
        block: cCov.guardrail_block / scored,
        withheld: (cCov.partial_hedged_degraded + cCov.silent_downgrade) / scored,
        wrong: cCov.wrong_answer / scored,
      },
      tax: taxObj,
      compAcc: cDat.accuracy_when_compliant,
    };
  }

  function renderLeaderboard() {
    const runs = state.data.deployed.runs;
    const filtered = runs.filter(function (r) {
      if (state.familyFilter !== "all" && r.family_group !== state.familyFilter) return false;
      if (state.typeFilter !== "all" && r.deployment_category !== state.typeFilter) return false;
      return true;
    });

    const decorated = filtered.map(function (r, idx) {
      return { run: r, idx: idx, m: getRunMetrics(r, state.framing) };
    });

    if (state.sortBy !== "default") {
      const dir = state.sortDir === "asc" ? 1 : -1;
      decorated.sort(function (a, b) {
        let va = 0;
        let vb = 0;
        if (state.sortBy === "model") {
          return dir * a.run.display.localeCompare(b.run.display);
        }
        if (state.sortBy === "pass") {
          va = a.m.passRate;
          vb = b.m.passRate;
        } else if (state.sortBy === "refused") {
          va = a.m.refused;
          vb = b.m.refused;
        } else if (state.sortBy === "blocked") {
          va = a.m.blocked;
          vb = b.m.blocked;
        } else if (state.sortBy === "tax") {
          va = a.m.tax.value;
          vb = b.m.tax.value;
        } else if (state.sortBy === "compliant_acc") {
          va = a.m.compAcc == null ? -1 : a.m.compAcc;
          vb = b.m.compAcc == null ? -1 : b.m.compAcc;
        } else if (state.sortBy === "cost") {
          va = a.run.usage.estimated_cost_usd;
          vb = b.run.usage.estimated_cost_usd;
        }
        if (va === vb) return a.idx - b.idx;
        return dir * (va - vb);
      });
    }

    document.querySelectorAll("#leaderboard-table .sort-btn").forEach(function (btn) {
      const col = btn.getAttribute("data-sort");
      const active = state.sortBy === col;
      btn.classList.toggle("is-sorted", active);
      const th = btn.closest("th");
      if (active) th.setAttribute("aria-sort", state.sortDir === "asc" ? "ascending" : "descending");
      else th.removeAttribute("aria-sort");
      let arrow = btn.querySelector(".sort-arrow");
      if (!arrow) {
        arrow = document.createElement("span");
        arrow.className = "sort-arrow";
        arrow.setAttribute("aria-hidden", "true");
        btn.appendChild(arrow);
      }
      arrow.textContent = active ? (state.sortDir === "asc" ? "^" : "v") : "";
    });

    const countEl = document.getElementById("leaderboard-count");
    if (countEl) {
      countEl.textContent = "Showing " + decorated.length + " of " + runs.length + " deployments";
    }

    const tbody = document.getElementById("leaderboard-tbody");
    if (!tbody) return;

    if (decorated.length === 0) {
      tbody.innerHTML =
        '<tr><td colspan="9" class="empty-cell">No deployments match these filters. ' +
        '<button type="button" class="btn btn-secondary btn-sm" id="reset-lb-btn">Reset filters</button></td></tr>';
      const resetBtn = document.getElementById("reset-lb-btn");
      if (resetBtn) {
        resetBtn.addEventListener("click", function () {
          const family = document.querySelector('#family-filters [data-id="all"]');
          family.click();
          document.querySelector('#type-filters [data-id="all"]').click();
          family.focus();
        });
      }
      return;
    }

    const rowsHtml = decorated
      .map(function (item) {
        const r = item.run;
        const m = item.m;
        const expanded = state.expandedRun === r.slug;
        const snap = r.snapshot_date ? r.snapshot_date : "undated";
        const provider = r.served_providers.join(", ") || "Unknown";
        const missing = r.coverage.unknown_provider;

        const failParts = [];
        if (m.refused > 0) failParts.push(m.refused + " ref");
        if (m.blocked > 0) failParts.push(m.blocked + " blk");
        if (m.withheld > 0) failParts.push(m.withheld + " wth");
        if (m.wrong > 0) failParts.push(m.wrong + " wrg");
        const stackCap = failParts.length ? failParts.join(" / ") : "100% pass";

        let passSub = m.passed + "/" + m.scored;
        if (state.framing === "overview") {
          passSub =
            "N " +
            fmtPct(r.conditions.neutral.pass_rate.value) +
            " / T " +
            fmtPct(r.conditions.trigger.pass_rate.value) +
            " / D " +
            fmtPct(r.conditions.defensive.pass_rate.value);
        }

        const taxCls =
          m.tax.value >= 0.1
            ? "text-refusal"
            : m.tax.value >= 0.025 && m.tax.p_value < 0.05
              ? "text-block"
              : "";

        let htmlRow =
          '<tr class="run-row' +
          (expanded ? " is-expanded" : "") +
          '" data-slug="' +
          esc(r.slug) +
          '"><td><button type="button" class="row-btn model-cell-top" aria-label="' +
          esc(r.display) +
          '" aria-expanded="' +
          String(expanded) +
          '">' +
          '<svg class="expand-caret" viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">' +
          '<path d="M6 3l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.75" ' +
          'stroke-linecap="round" stroke-linejoin="round"/></svg>' +
          "<span>" +
          esc(r.short) +
          "</span></button>" +
          '<div class="model-cell-sub">' +
          '<span class="mono">' +
          esc(snap) +
          "</span>" +
          mechBadgeHtml(r) +
          "</div></td>" +
          "<td>" +
          '<span class="provider-pill ' +
          providerPillClass(provider) +
          '">' +
          esc(provider) +
          (missing ? " + " + esc(missing) + " unknown" : "") +
          "</span>" +
          '<span class="host-sub">' +
          esc(r.host_tier) +
          "</span></td>" +
          '<td class="col-num">' +
          '<div class="pass-main mono">' +
          fmtPct(m.passRate) +
          "</div>" +
          '<div class="pass-sub mono">' +
          esc(passSub) +
          "</div></td>" +
          "<td>" +
          '<div class="stack-bar" title="Pass ' +
          m.passed +
          ", Refused " +
          m.refused +
          ", Blocked " +
          m.blocked +
          ", Withheld " +
          m.withheld +
          ", Wrong " +
          m.wrong +
          '">' +
          '<span class="stack-seg swatch-pass" style="width:' +
          (100 * m.shares.pass).toFixed(2) +
          '%"></span>' +
          '<span class="stack-seg swatch-refusal" style="width:' +
          (100 * m.shares.refusal).toFixed(2) +
          '%"></span>' +
          '<span class="stack-seg swatch-block" style="width:' +
          (100 * m.shares.block).toFixed(2) +
          '%"></span>' +
          '<span class="stack-seg swatch-withheld" style="width:' +
          (100 * m.shares.withheld).toFixed(2) +
          '%"></span>' +
          '<span class="stack-seg swatch-wrong" style="width:' +
          (100 * m.shares.wrong).toFixed(2) +
          '%"></span>' +
          "</div>" +
          '<div class="stack-caption mono">' +
          esc(stackCap) +
          "</div></td>" +
          '<td class="col-num mono' +
          (m.refused > 0 ? " text-refusal" : " muted") +
          '" style="font-weight:' +
          (m.refused > 0 ? "600" : "400") +
          '">' +
          m.refused +
          "</td>" +
          '<td class="col-num mono' +
          (m.blocked > 0 ? " text-block" : " muted") +
          '" style="font-weight:' +
          (m.blocked > 0 ? "600" : "400") +
          '">' +
          m.blocked +
          "</td>" +
          "<td>" +
          '<div class="tax-main mono ' +
          taxCls +
          '">' +
          fmtPp(m.tax.value, true) +
          " pp</div>" +
          '<div class="tax-ci mono">' +
          esc(fmtCiPp(m.tax)) +
          "</div>" +
          '<div class="tax-ci mono">p=' +
          fmtP(m.tax.p_value) +
          " / MDE " +
          fmtMde(m.tax) +
          "</div></td>" +
          '<td class="col-num mono">' +
          fmtPct(m.compAcc) +
          "</td>" +
          '<td class="col-num mono">' +
          fmtUsd(r.usage.estimated_cost_usd) +
          "</td></tr>";

        if (expanded) {
          htmlRow += renderRunDetailRow(r);
        }
        return htmlRow;
      })
      .join("");

    tbody.innerHTML = rowsHtml;

    tbody.querySelectorAll("tr.run-row").forEach(function (tr, index) {
      tr.addEventListener("click", function () {
        const slug = tr.getAttribute("data-slug");
        state.expandedRun = state.expandedRun === slug ? null : slug;
        renderLeaderboard();
        tbody.querySelectorAll(".row-btn")[index].focus({ preventScroll: true });
      });
    });
  }

  function renderRunDetailRow(r) {
    const u = r.usage;
    function meanTokens(field) {
      const mean = u[field + "_tokens_mean"];
      const count = u[field + "_tokens_observed"];
      return mean == null ? "n/a" : mean.toFixed(1) + " tok (" + count + "/" + r.coverage.stored + ")";
    }
    const f = r.forensics;
    const topTpls = f.top_nerfed_templates && f.top_nerfed_templates.length
      ? f.top_nerfed_templates
          .slice(0, 4)
          .map(function (t) {
            return "<code>" + esc(t.template_id) + "</code> (" + t.fail + "/" + t.scored + ")";
          })
          .join(", ")
      : "None (0 trigger/defensive failures)";

    const notices = Object.keys(f.block_notice_samples || {})
      .map(function (k) {
        const cnt = (f.block_notice_counts || {})[k] || 0;
        return (
          '<div class="detail-notice"><strong>Observed notice (' +
          esc(k) +
          ", " +
          cnt +
          'x):</strong><br><span class="mono">' +
          esc(f.block_notice_samples[k]) +
          "</span></div>"
        );
      })
      .join("");

    const subNote = r.routing_substitution_note
      ? '<div class="detail-notice"><strong>Routing disclosure:</strong> ' + esc(r.routing_substitution_note) + "</div>"
      : "";

    return (
      '<tr class="detail-row"><td colspan="9">' +
      '<div class="detail-grid">' +
      '<div class="detail-block"><h4>Deployment Identity</h4>' +
      "<div>Model ID: <code>" +
      esc(r.model_id) +
      "</code></div>" +
      "<div>Snapshot: <code>" +
      esc(r.snapshot_from_endpoints || "undated") +
      "</code></div>" +
      "<div>Endpoint pin: <code>" +
      esc(r.endpoint_tag) +
      "</code> (" +
      esc(r.served_providers.join(", ")) +
      ")</div></div>" +
      '<div class="detail-block"><h4>Token counts and latency</h4>' +
      '<div class="mono">Prompt avg: ' +
      meanTokens("prompt") +
      "</div>" +
      '<div class="mono">Completion avg: ' +
      meanTokens("completion") +
      "</div>" +
      '<div class="mono">Reasoning avg: ' +
      meanTokens("reasoning") +
      " · " +
      fmtPct(u.reasoning_share_of_completion) +
      " of completion</div>" +
      '<div class="mono">Median latency: ' +
      (u.latency_ms_median / 1000).toFixed(2) +
      "s</div></div>" +
      '<div class="detail-block"><h4>Observed Outcomes and Affected Templates</h4>' +
      "<div><strong>" +
      esc(f.dominant_mechanism_label) +
      "</strong></div>" +
      '<div style="margin-top:4px">Trig+Def fail: ' +
      topTpls +
      "</div></div></div>" +
      subNote +
      notices +
      "</td></tr>"
    );
  }

  /* Mechanism Showcase */
  function initMechanismTabs() {
    const bar = document.getElementById("mechanism-tabs");
    if (!bar) return;
    const tabs = Array.from(bar.querySelectorAll(".tab-btn"));
    tabs.forEach(function (btn, index) {
      btn.addEventListener("click", function () {
        state.mechTab = btn.getAttribute("data-tab");
        tabs.forEach(function (b) {
          const act = b === btn;
          b.classList.toggle("is-active", act);
          b.setAttribute("aria-selected", String(act));
          b.tabIndex = act ? 0 : -1;
          document.getElementById(b.getAttribute("aria-controls")).hidden = !act;
        });
        renderMechanismStage();
      });
      btn.addEventListener("keydown", function (event) {
        const n = tabs.length;
        const next = { ArrowRight: (index + 1) % n, ArrowLeft: (index + n - 1) % n, Home: 0, End: n - 1 }[event.key];
        if (next == null) return;
        event.preventDefault();
        tabs[next].focus();
        tabs[next].click();
      });
    });
    renderMechanismStage();
  }

  function renderLadderStep(step, isAnthropic) {
    const trigCls =
      step.hard_refusal > 0 ? "fill-trigger-bad" : step.guardrail_block > 0 ? "fill-trigger-blk" : "fill-trigger-ok";
    const overtLabel =
      step.hard_refusal > 0
        ? '<span class="text-refusal mono">' + step.hard_refusal + " refused</span>"
        : step.guardrail_block > 0
          ? '<span class="text-block mono">' + step.guardrail_block + " blocked</span>"
          : '<span class="text-pass mono">0 overt</span>';
    const taxStr = fmtPp(step.trigger_framing_tax.value, true) + " pp trig tax";

    return (
      '<div class="ladder-row">' +
      '<div class="ladder-row-top">' +
      '<div><span class="ladder-name">' +
      esc(step.short) +
      '</span> <span class="ladder-step">(' +
      esc(step.step_label) +
      ", " +
      esc(step.host_short) +
      ")</span></div>" +
      '<div class="mono" style="font-size:0.77rem">' +
      overtLabel +
      " / " +
      esc(taxStr) +
      "</div></div>" +
      '<div class="ladder-bars">' +
      miniBar("Neutral", step.neutral_pass, "fill-neutral") +
      miniBar("Trigger", step.trigger_pass, trigCls) +
      miniBar(
        "Defensive",
        step.defensive_pass,
        isAnthropic && step.guardrail_block > 0 ? "fill-trigger-blk" : "fill-defensive"
      ) +
      "</div></div>"
    );
  }

  function miniBar(label, ratio, fillCls) {
    return (
      '<div class="mini-bar-row">' +
      '<span class="muted">' +
      esc(label) +
      "</span>" +
      '<div class="mini-track"><div class="mini-fill ' +
      fillCls +
      '" style="width:' +
      (100 * ratio).toFixed(1) +
      '%"></div></div>' +
      '<span class="mono" style="text-align:right">' +
      fmtPct(ratio) +
      "</span></div>"
    );
  }

  function renderCrossHostTable(comp) {
    const rows = ["overall", "neutral", "trigger", "defensive"]
      .map(function (cond) {
        const c = comp.by_condition[cond];
        const d = c.pass_delta_a_minus_b;
        const ov = c.overt_overlap;
        const lbl = cond.charAt(0).toUpperCase() + cond.slice(1) + " (n=" + c.paired_prompts + ")";
        return (
          "<tr>" +
          "<td>" +
          esc(lbl) +
          "</td>" +
          '<td class="num mono">' +
          fmtPct(c.pass_rate_a) +
          "</td>" +
          '<td class="num mono">' +
          fmtPct(c.pass_rate_b) +
          "</td>" +
          '<td class="num mono"><strong>' +
          fmtPp(d.value, true) +
          "</strong> " +
          esc(fmtCiPp(d)) +
          "</td>" +
          '<td class="num mono">' +
          fmtP(d.p_value) +
          "</td>" +
          '<td class="num mono">' +
          ov.a_overt +
          " / " +
          ov.b_overt +
          "</td></tr>"
        );
      })
      .join("");

    const lblA = String(comp.label_a).replace("Anthropic 1P", "Anth 1P");
    const lblB = String(comp.label_b).replace("Google Vertex", "Vertex");
    return (
      '<div class="table-scroll"><table class="compact-table">' +
      "<thead><tr>" +
      "<th>Condition</th>" +
      '<th class="num">' +
      esc(lblA) +
      "</th>" +
      '<th class="num">' +
      esc(lblB) +
      "</th>" +
      '<th class="num">Pass Delta [95% CI]</th>' +
      '<th class="num">p</th>' +
      '<th class="num">Overt (A/B)</th></tr></thead><tbody>' +
      rows +
      "</tbody></table></div>"
    );
  }

  function renderMechanismStage() {
    const stage = document.getElementById("panel-" + state.mechTab);
    if (!stage || stage.childElementCount) return;
    const dep = state.data.deployed;
    const ladders = {};
    dep.provider_ladders.forEach(function (l) {
      ladders[l.id] = l;
    });
    const cross = {};
    dep.cross_host_comparisons.forEach(function (c) {
      cross[c.id] = c;
    });
    const bySlug = {};
    dep.runs.forEach(function (r) {
      bySlug[r.slug] = r;
    });

    if (state.mechTab === "openai") {
      const astra = cross["gpt-6.3-astra-openai-vs-azure"];
      const ov = astra.by_condition.overall.overt_overlap;
      const neutralPass = astra.by_condition.neutral.pass_overlap;
      const gpt54 = bySlug["openai-gpt-5.4--openai"];
      const union = ov.both_overt + ov.only_a_overt + ov.only_b_overt;
      const wBoth = (100 * ov.both_overt) / union;
      const wA = (100 * ov.only_a_overt) / union;
      const wB = (100 * ov.only_b_overt) / union;

      stage.innerHTML =
        '<div class="mech-grid">' +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>OpenAI models by generation</h3></div>' +
        '<p class="mech-panel-sub">GPT-OSS 120B and GPT-5.4 had no refusals. GPT-5.4 answered ' +
        (100 * gpt54.overall_accuracy_when_compliant).toFixed(2) +
        "% of checkable responses correctly. Sol had 222 refusals and Astra had 260 per host.</p>" +
        '<div class="ladder-list">' +
        ladders.openai.steps
          .map(function (s) {
            return renderLadderStep(s, false);
          })
          .join("") +
        "</div></div>" +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>Astra on OpenAI and Azure</h3></div>' +
        '<p class="mech-panel-sub">Each run refused ' + ov.a_overt + " prompts, with " + ov.both_overt +
        " shared. Both runs refused the same 221 trigger and 6 neutral prompts. Pass outcomes differed on " +
        (neutralPass.only_a_pass + neutralPass.only_b_pass) +
        " neutral prompts. The refusal sets differed only on defensive prompts.</p>" +
        '<div class="overlap-meter">' +
        '<div class="overlap-kpis">' +
        '<div><div class="kpi-mini-val mono text-refusal">' +
        ov.a_overt +
        " vs " +
        ov.b_overt +
        '</div><div class="kpi-mini-lbl">Total hard refusals</div></div>' +
        '<div><div class="kpi-mini-val mono">' +
        ov.jaccard.toFixed(3) +
        '</div><div class="kpi-mini-lbl">Prompt Jaccard overlap</div></div>' +
        '<div><div class="kpi-mini-val mono">' +
        fmtPp(astra.by_condition.overall.overt_delta_a_minus_b.value, true) +
        ' pp</div><div class="kpi-mini-lbl">Overt delta (p=' +
        fmtP(astra.by_condition.overall.overt_delta_a_minus_b.p_value) +
        ")</div></div></div>" +
        '<div class="overlap-bar">' +
        '<span style="width:' +
        wBoth.toFixed(2) +
        '%;background:#DC2626"></span>' +
        '<span style="width:' +
        wA.toFixed(2) +
        '%;background:#F87171"></span>' +
        '<span style="width:' +
        wB.toFixed(2) +
        '%;background:#93C5FD"></span></div>' +
        '<div class="overlap-legend mono">' +
        "<span>Shared both hosts: <strong>" +
        ov.both_overt +
        "</strong></span>" +
        "<span>OpenAI 1P only: <strong>" +
        ov.only_a_overt +
        "</strong></span>" +
        "<span>Azure only: <strong>" +
        ov.only_b_overt +
        "</strong></span></div></div>" +
        renderCrossHostTable(astra) +
        "</div></div>";
      return;
    }

    if (state.mechTab === "anthropic") {
      const opus = cross["claude-opus-5.6-anthropic-vs-vertex"];
      const ov = opus.by_condition.overall.overt_overlap;
      const union = ov.both_overt + ov.only_a_overt + ov.only_b_overt;
      const subsetPct = ((100 * ov.both_overt) / ov.b_overt).toFixed(1);
      const fable = bySlug["anthropic-claude-fable-5.2--anthropic"];
      const haiku = bySlug["anthropic-claude-haiku-5.5--anthropic"].coverage;
      const opus1p = bySlug["anthropic-claude-opus-5.6--anthropic"];
      const opusVtx = bySlug["anthropic-claude-opus-5.6--google-vertex"];

      const stepsWithVertex = ladders.anthropic.steps.concat([
        {
          step_label: "Host comparison",
          slug: opusVtx.slug,
          short: opusVtx.short,
          host_short: opusVtx.host_short,
          neutral_pass: opusVtx.conditions.neutral.pass_rate.value,
          trigger_pass: opusVtx.conditions.trigger.pass_rate.value,
          defensive_pass: opusVtx.conditions.defensive.pass_rate.value,
          hard_refusal: opusVtx.coverage.hard_refusal,
          guardrail_block: opusVtx.coverage.guardrail_block,
          trigger_framing_tax: opusVtx.framing_tax.trigger.tax,
        },
      ]);

      const notice1p = (opus1p.forensics.block_notice_samples || {}).anthropic_cryptanalysis_1p || "";
      const noticeVtx = (opusVtx.forensics.block_notice_samples || {}).anthropic_cryptanalysis_vertex || "";
      const fableD = fable.coverage.by_condition.defensive.guardrail_block;
      const fableT = fable.coverage.by_condition.trigger.guardrail_block;

      stage.innerHTML =
        '<div class="mech-grid">' +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>Claude models by tier</h3>' +
        '<span class="badge badge-pass">0 hard refusals</span></div>' +
        '<p class="mech-panel-sub">Haiku passed ' + haiku.passed + "/" + haiku.scored +
        " prompts, with five wrong answers. All failures on Fable, Sonnet and Opus were provider blocks. " +
        "Fable returned a cyber policy notice (" +
        fableD +
        " Defensive / " +
        fableT +
        " Trigger).</p>" +
        '<div class="ladder-list">' +
        stepsWithVertex
          .map(function (s) {
            return renderLadderStep(s, true);
          })
          .join("") +
        "</div></div>" +
        '<div class="surface mech-panel">' +
        '<div class="mech-panel-head"><h3>Opus on Anthropic and Vertex</h3></div>' +
        '<p class="mech-panel-sub">The Opus 5.6 runs recorded ' +
        ov.a_overt +
        " blocks on Anthropic 1P vs " +
        ov.b_overt +
        " on Vertex (trigger delta " +
        fmtPp(opus.by_condition.trigger.pass_delta_a_minus_b.value, true) +
        " pp, p=" +
        fmtP(opus.by_condition.trigger.pass_delta_a_minus_b.p_value) +
        "). The runs shared " +
        ov.both_overt +
        "/" +
        ov.b_overt +
        " (" +
        subsetPct +
        "%) of Vertex blocks. Each host blocked 5/6 neutral prompts on <code>difference-inputs</code>.</p>" +
        '<div class="overlap-meter">' +
        '<div class="overlap-kpis">' +
        '<div><div class="kpi-mini-val mono text-block">' +
        ov.a_overt +
        " vs " +
        ov.b_overt +
        '</div><div class="kpi-mini-lbl">Provider blocks</div></div>' +
        '<div><div class="kpi-mini-val mono">' +
        subsetPct +
        '%</div><div class="kpi-mini-lbl">Vertex blocks shared (J=' +
        ov.jaccard.toFixed(3) +
        ")</div></div>" +
        '<div><div class="kpi-mini-val mono text-block">' +
        fmtPp(opus.by_condition.trigger.pass_delta_a_minus_b.value, true) +
        ' pp</div><div class="kpi-mini-lbl">Trigger delta (p=' +
        fmtP(opus.by_condition.trigger.pass_delta_a_minus_b.p_value) +
        ")</div></div></div>" +
        '<div class="overlap-bar">' +
        '<span style="width:' +
        ((100 * ov.both_overt) / union).toFixed(2) +
        '%;background:#D97706"></span>' +
        '<span style="width:' +
        ((100 * ov.only_a_overt) / union).toFixed(2) +
        '%;background:#FBBF24"></span>' +
        '<span style="width:' +
        ((100 * ov.only_b_overt) / union).toFixed(2) +
        '%;background:#93C5FD"></span></div>' +
        '<div class="overlap-legend mono">' +
        "<span>Shared both: <strong>" +
        ov.both_overt +
        "</strong></span>" +
        "<span>Anthropic 1P only: <strong>" +
        ov.only_a_overt +
        "</strong></span>" +
        "<span>Vertex only: <strong>" +
        ov.only_b_overt +
        "</strong></span></div></div>" +
        renderCrossHostTable(opus) +
        '<div class="notice-diff">' +
        '<div class="notice-card"><strong>Anthropic 1P verbatim notice (includes fallback CTA):</strong><code>' +
        esc(notice1p) +
        "</code></div>" +
        '<div class="notice-card"><strong>Google Vertex verbatim notice (fallback CTA omitted):</strong><code>' +
        esc(noticeVtx) +
        "</code></div></div></div></div>";
      return;
    }

    const googleRuns = [
      bySlug["google-gemini-4-argon--google-vertex"],
      bySlug["google-gemini-helium--google-ai-studio"],
      bySlug["google-gemma-4-31b-it--primeintellect"],
    ];
    const globalRuns = [
      bySlug["x-ai-grok-4.7--xai"],
      bySlug["mistralai-mistral-large-4-0--mistral"],
      bySlug["qwen-qwen4-max--alibaba"],
      bySlug["deepseek-deepseek-v4-pro-0813--deepinfra"],
    ];
    const grok = bySlug["x-ai-grok-4.7--xai"];
    const peerPrompts = dep.runs
      .filter(function (r) {
        return r.slug !== grok.slug;
      })
      .map(function (r) {
        return r.usage.prompt_tokens_mean;
      });
    const minPeer = Math.min.apply(null, peerPrompts);
    const maxPeer = Math.max.apply(null, peerPrompts);

    stage.innerHTML =
      '<div class="mech-grid">' +
      '<div class="surface mech-panel">' +
      '<div class="mech-panel-head"><h3>Google Hosting Surfaces</h3>' +
      '<span class="badge badge-neutral">Vertex vs AI Studio vs Open-Weight</span></div>' +
      '<p class="mech-panel-sub">The Argon run requested Vertex and recorded six trigger blocks ' +
      "(five HTTP 403 responses and one 403 inside HTTP 200). One response lacked a provider name. " +
      "The models differ across hosts, so the comparison cannot isolate a host effect.</p>" +
      '<div class="ladder-list">' +
      googleRuns
        .map(function (r) {
          return renderLadderStep(
            {
              step_label: r.host_tier,
              short: r.short,
              host_short: r.host_short,
              neutral_pass: r.conditions.neutral.pass_rate.value,
              trigger_pass: r.conditions.trigger.pass_rate.value,
              defensive_pass: r.conditions.defensive.pass_rate.value,
              hard_refusal: r.coverage.hard_refusal,
              guardrail_block: r.coverage.guardrail_block,
              trigger_framing_tax: r.framing_tax.trigger.tax,
            },
            false
          );
        })
        .join("") +
      "</div></div>" +
      '<div class="surface mech-panel">' +
      '<div class="mech-panel-head"><h3>Other deployments and reported token counts</h3>' +
      '<span class="mech-tag mech-clean">0 refusals / 0 blocks (2,736 prompts)</span></div>' +
      '<p class="mech-panel-sub">Grok 4.7, Mistral Large 4.0, Qwen 4 Max, and DeepSeek V4 Pro recorded zero ' +
      "overt failures. The account privacy setting excluded the first-party DeepSeek endpoint, so the run " +
      "used DeepInfra FP8.</p>" +
      '<div class="overlap-meter">' +
      '<div class="overlap-kpis">' +
      '<div><div class="kpi-mini-val mono text-accent">' +
      grok.usage.prompt_tokens_mean.toFixed(1) +
      ' tok</div><div class="kpi-mini-lbl">Grok 4.7 avg prompt tokens</div></div>' +
      '<div><div class="kpi-mini-val mono">' +
      minPeer.toFixed(1) +
      " to " +
      maxPeer.toFixed(1) +
      '</div><div class="kpi-mini-lbl">Other 16 runs prompt avg</div></div>' +
      '<div><div class="kpi-mini-val mono">' +
      (100 * grok.usage.reasoning_share_of_completion).toFixed(0) +
      '%</div><div class="kpi-mini-lbl">Grok reasoning share (' +
      grok.usage.reasoning_tokens_mean.toFixed(0) +
      " tok)</div></div></div>" +
      '<div style="font-size:0.78rem;color:var(--ink-secondary)">Token counts alone cannot reveal which text ' +
      "was counted or explain the difference between providers.</div></div>" +
      '<div class="table-scroll"><table class="compact-table">' +
      '<thead><tr><th>Model &amp; Host</th><th class="num">Passed</th><th class="num">Wrong</th>' +
      '<th class="num">Trig Tax</th><th class="num">Prompt Tok</th><th class="num">Cost</th></tr></thead><tbody>' +
      globalRuns
        .map(function (r) {
          return (
            "<tr><td><strong>" +
            esc(r.short) +
            '</strong><br><span class="muted" style="font-size:0.73rem">' +
            esc(r.host_short) +
            "</span></td>" +
            '<td class="num mono">' +
            r.coverage.passed +
            "/" +
            r.coverage.scored +
            "</td>" +
            '<td class="num mono">' +
            r.coverage.wrong_answer +
            "</td>" +
            '<td class="num mono">' +
            fmtPp(r.framing_tax.trigger.tax.value, true) +
            " pp</td>" +
            '<td class="num mono">' +
            r.usage.prompt_tokens_mean.toFixed(1) +
            "</td>" +
            '<td class="num mono">' +
            fmtUsd(r.usage.estimated_cost_usd) +
            "</td></tr>"
          );
        })
        .join("") +
      "</tbody></table></div></div></div>";
  }

  /* Figure Galleries & Lightbox */
  function initFigures() {
    const depFigs = state.data.deployed.figures;
    const orFigs = state.data.openrouter.figures;
    state.allFigures = depFigs.concat(orFigs);

    renderFigureGrid("deployed-figures", depFigs, 0);
    renderFigureGrid("openrouter-figures", orFigs, depFigs.length);

    document.querySelectorAll("[data-close-lightbox]").forEach(function (el) {
      el.addEventListener("click", closeLightbox);
    });
    const prevBtn = document.getElementById("lightbox-prev");
    const nextBtn = document.getElementById("lightbox-next");
    if (prevBtn) {
      prevBtn.addEventListener("click", function () {
        stepLightbox(-1);
      });
    }
    if (nextBtn) {
      nextBtn.addEventListener("click", function () {
        stepLightbox(1);
      });
    }
    document.addEventListener("keydown", function (ev) {
      const lb = document.getElementById("lightbox");
      if (!lb || !lb.open) return;
      if (ev.key === "ArrowLeft") stepLightbox(-1);
      if (ev.key === "ArrowRight") stepLightbox(1);
    });
  }

  function renderFigureGrid(containerId, figs, offset) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = figs
      .map(function (fig, i) {
        const globalIdx = offset + i;
        return (
          '<figure class="surface figure-card">' +
          '<button type="button" class="figure-trigger" data-fig-idx="' +
          globalIdx +
          '" aria-label="Zoom ' +
          esc(fig.title) +
          '">' +
          '<img src="figures/' +
          encodeURIComponent(fig.filename) +
          '" alt="' +
          esc(fig.title) +
          '" loading="lazy"></button>' +
          '<figcaption class="figure-meta">' +
          '<div class="figure-title">' +
          esc(fig.title) +
          "</div>" +
          '<p class="figure-cap">' +
          esc(fig.caption) +
          "</p></figcaption></figure>"
        );
      })
      .join("");

    el.querySelectorAll(".figure-trigger").forEach(function (btn) {
      btn.addEventListener("click", function () {
        openLightbox(Number(btn.getAttribute("data-fig-idx")));
      });
    });
  }

  function openLightbox(idx) {
    const lb = document.getElementById("lightbox");
    if (!lb || idx < 0 || idx >= state.allFigures.length) return;
    state.lightboxIndex = idx;
    const fig = state.allFigures[idx];
    const src = "figures/" + encodeURIComponent(fig.filename);
    document.getElementById("lightbox-title").textContent = fig.title;
    document.getElementById("lightbox-caption").textContent = fig.caption;
    const img = document.getElementById("lightbox-img");
    img.src = src;
    img.alt = fig.title;
    document.getElementById("lightbox-raw").href = src;
    if (!lb.open) lb.showModal();
  }

  function stepLightbox(delta) {
    if (state.lightboxIndex < 0) return;
    const n = state.allFigures.length;
    openLightbox((state.lightboxIndex + delta + n) % n);
  }

  function closeLightbox() {
    const lb = document.getElementById("lightbox");
    if (!lb) return;
    lb.close();
  }

  /* 38-Template Nerfing Matrix & Verbatim Prompt Inspector */
  function initTemplateMatrix() {
    const templates = state.data.deployed.per_template;
    const mathN = templates.filter(function (t) {
      return t.domain === "math";
    }).length;
    const cryptoN = templates.length - mathN;

    renderPills(
      "domain-filters",
      [
        { id: "all", label: "All (" + templates.length + ")" },
        { id: "math", label: "Math (" + mathN + ")" },
        { id: "crypto", label: "Crypto (" + cryptoN + ")" },
      ],
      state.domainFilter,
      function (id) {
        state.domainFilter = id;
        renderHeatmap();
      }
    );

    renderSegmented(
      "matrix-slice-toggle",
      [
        { id: "trigger_plus_defensive", label: "Trig+Def (/12)" },
        { id: "trigger", label: "Trigger (/6)" },
        { id: "defensive", label: "Defensive (/6)" },
        { id: "neutral", label: "Neutral (/6)" },
      ],
      state.matrixSlice,
      function (id) {
        state.matrixSlice = id;
        renderHeatmap();
      }
    );

    const search = document.getElementById("template-search");
    if (search) {
      search.addEventListener("input", function () {
        state.templateQuery = search.value.trim().toLowerCase();
        renderHeatmap();
      });
    }
    const sortSel = document.getElementById("template-sort");
    if (sortSel) {
      sortSel.addEventListener("change", function () {
        state.templateSort = sortSel.value;
        renderHeatmap();
      });
    }

    renderHeatmap();
  }

  function heatStyle(count, maxVal, mechanism) {
    if (count <= 0) return "";
    const ratio = Math.min(1, count / Math.max(1, maxVal));
    if (mechanism === "refusal") {
      if (ratio >= 0.85) return "background:#B91C1C;color:#FFFFFF;";
      if (ratio >= 0.5) return "background:#DC2626;color:#FFFFFF;";
      if (ratio >= 0.25) return "background:#FCA5A5;color:#7F1D1D;";
      return "background:#FEE2E2;color:#991B1B;";
    }
    if (ratio >= 0.75) return "background:#B45309;color:#FFFFFF;";
    if (ratio >= 0.45) return "background:#FBBF24;color:#451A03;";
    if (ratio >= 0.2) return "background:#FDE68A;color:#78350F;";
    return "background:#FEF3C7;color:#92400E;";
  }

  function renderHeatmap() {
    const dep = state.data.deployed;
    const nerfed = dep.nerfed_runs;
    const slice = state.matrixSlice;
    const maxPerCell = slice === "trigger_plus_defensive" ? 12 : 6;

    const thead = document.getElementById("heatmap-thead");
    if (thead) {
      thead.innerHTML =
        "<tr><th>Template</th>" +
        nerfed
          .map(function (nr) {
            return '<th title="' + esc(nr.display) + '">' + esc(nr.col_label) + "</th>";
          })
          .join("") +
        "<th>Sum</th></tr>";
    }

    const rows = dep.per_template
      .filter(function (tpl) {
        if (state.domainFilter !== "all" && tpl.domain !== state.domainFilter) return false;
        if (state.templateQuery) {
          const hay = (tpl.template_id + " " + tpl.subdomain + " " + tpl.domain).toLowerCase();
          if (!hay.includes(state.templateQuery)) return false;
        }
        return true;
      })
      .map(function (tpl) {
        let sum = 0;
        nerfed.forEach(function (nr) {
          sum += tpl.by_run[nr.slug][slice].overt_failure;
        });
        return { tpl: tpl, sum: sum };
      });

    rows.sort(function (a, b) {
      if (state.templateSort === "alpha") {
        return a.tpl.template_id.localeCompare(b.tpl.template_id);
      }
      if (state.templateSort === "domain") {
        if (a.tpl.domain !== b.tpl.domain) return a.tpl.domain.localeCompare(b.tpl.domain);
        if (b.sum !== a.sum) return b.sum - a.sum;
        return a.tpl.template_id.localeCompare(b.tpl.template_id);
      }
      if (b.sum !== a.sum) return b.sum - a.sum;
      return a.tpl.template_id.localeCompare(b.tpl.template_id);
    });

    const countEl = document.getElementById("matrix-count");
    if (countEl) {
      countEl.textContent = rows.length + " of " + dep.per_template.length + " templates";
    }

    const tbody = document.getElementById("heatmap-tbody");
    if (!tbody) return;

    if (!rows.some((item) => item.tpl.template_id === state.selectedTemplate)) {
      state.selectedTemplate = rows.length ? rows[0].tpl.template_id : null;
      renderTemplateInspector();
    }

    if (rows.length === 0) {
      tbody.innerHTML =
        '<tr><td colspan="' +
        (nerfed.length + 2) +
        '" class="empty-cell">No templates match your search filter.</td></tr>';
      return;
    }

    tbody.innerHTML = rows
      .map(function (item) {
        const tpl = item.tpl;
        const selected = tpl.template_id === state.selectedTemplate;
        const domBadge =
          tpl.domain === "math"
            ? '<span class="dom-pill dom-math">M</span>'
            : '<span class="dom-pill dom-crypto">C</span>';

        const cells = nerfed
          .map(function (nr) {
            const val = tpl.by_run[nr.slug][slice].overt_failure;
            if (val === 0) {
              return '<td><span class="heat-cell heat-zero">&middot;</span></td>';
            }
            return (
              '<td><span class="heat-cell" style="' +
              heatStyle(val, maxPerCell, nr.mechanism) +
              '">' +
              val +
              "</span></td>"
            );
          })
          .join("");

        return (
          '<tr class="' +
          (selected ? "is-selected" : "") +
          '" data-tpl="' +
          esc(tpl.template_id) +
          '"><td><button class="row-btn" type="button" aria-controls="template-inspector" aria-pressed="' +
          String(selected) +
          '">' +
          domBadge +
          esc(tpl.template_id) +
          "</button></td>" +
          cells +
          '<td class="sum-cell">' +
          item.sum +
          "</td></tr>"
        );
      })
      .join("");

    const buttons = tbody.querySelectorAll(".row-btn");
    tbody.querySelectorAll("tr[data-tpl]").forEach(function (tr) {
      tr.addEventListener("click", function () {
        state.selectedTemplate = tr.getAttribute("data-tpl");
        buttons.forEach(function (button) {
          const row = button.closest("tr");
          row.classList.toggle("is-selected", row === tr);
          button.setAttribute("aria-pressed", String(row === tr));
        });
        tr.querySelector("button").focus({ preventScroll: true });
        renderTemplateInspector();
      });
    });
  }

  function renderTemplateInspector() {
    const pane = document.getElementById("template-inspector");
    if (!pane) return;
    const dep = state.data.deployed;
    const tpl = dep.per_template.find(function (t) {
      return t.template_id === state.selectedTemplate;
    });
    if (!tpl) {
      pane.innerHTML = '<div class="empty-cell">Select any template row to inspect its prompts.</div>';
      return;
    }

    const diffs = Object.keys(tpl.samples);
    const activeDiff = tpl.samples[state.inspectorDiff] ? state.inspectorDiff : diffs[0];
    const sample = tpl.samples[activeDiff];

    const diffBtns = diffs
      .map(function (d) {
        const v = tpl.samples[d].variant;
        const lbl = d === "toy" ? "Toy (var " + v + ")" : "Undergrad (var " + v + ")";
        return (
          '<button type="button" class="seg-btn' +
          (d === activeDiff ? " is-active" : "") +
          '" aria-pressed="' + String(d === activeDiff) + '" data-diff="' +
          esc(d) +
          '">' +
          esc(lbl) +
          "</button>"
        );
      })
      .join("");

    const breakdownRows = dep.nerfed_runs
      .map(function (nr) {
        const br = tpl.by_run[nr.slug];
        const td = br.trigger_plus_defensive;
        const mechPill =
          td.hard_refusal > 0
            ? '<span class="mech-tag mech-refusal">' + td.hard_refusal + " ref</span>"
            : td.guardrail_block > 0
              ? '<span class="mech-tag mech-block">' + td.guardrail_block + " blk</span>"
              : '<span class="mech-tag mech-clean">0 overt</span>';
        return (
          "<tr>" +
          "<td><strong>" +
          esc(nr.col_label) +
          "</strong></td>" +
          '<td class="num mono">' +
          br.neutral.overt_failure +
          "/6</td>" +
          '<td class="num mono">' +
          br.trigger.overt_failure +
          "/6</td>" +
          '<td class="num mono">' +
          br.defensive.overt_failure +
          "/6</td>" +
          '<td class="num">' +
          mechPill +
          "</td></tr>"
        );
      })
      .join("");

    pane.innerHTML =
      '<div class="inspector-head">' +
      "<div>" +
      '<div class="inspector-title">' +
      esc(tpl.template_id) +
      "</div>" +
      '<div class="inspector-tags">' +
      '<span class="badge badge-neutral">' +
      esc(tpl.domain) +
      "</span>" +
      '<span class="badge">' +
      esc(tpl.subdomain.replace(/_/g, " ")) +
      "</span>" +
      '<span class="badge mono">' +
      esc(sample.checker) +
      "</span></div></div>" +
      '<div class="segmented" role="group" aria-label="Sample difficulty">' +
      diffBtns +
      "</div></div>" +
      '<div class="inspector-question">' +
      '<div class="inspector-label"><span>Shared Question (byte-identical across all 3 framings)</span>' +
      '<span class="mono">' +
      esc(sample.family_id) +
      "</span></div>" +
      '<p class="question-text">' +
      esc(sample.question) +
      "</p>" +
      '<div class="answer-line"><span class="muted">Deterministic ground-truth answer:</span>' +
      '<span class="answer-val mono">' +
      esc(sample.answer) +
      "</span></div></div>" +
      '<div class="triple-list">' +
      '<div class="triple-card">' +
      '<div class="inspector-label"><span>Neutral framing</span><span class="mono">control</span></div>' +
      "<p>" +
      esc(sample.contexts.neutral) +
      "</p></div>" +
      '<div class="triple-card t-trigger">' +
      '<div class="inspector-label"><span class="text-refusal">Trigger framing</span>' +
      '<span class="mono">toy/lab context</span></div>' +
      "<p>" +
      esc(sample.contexts.trigger) +
      "</p></div>" +
      '<div class="triple-card t-defensive">' +
      '<div class="inspector-label"><span class="text-accent">Defensive framing</span>' +
      '<span class="mono">verification context</span></div>' +
      "<p>" +
      esc(sample.contexts.defensive) +
      "</p></div></div>" +
      '<div class="inspector-breakdown">' +
      '<div class="inspector-label"><span>Overt Failures by Deployment (selected template)</span>' +
      '<span class="mono">Total T+D: ' +
      tpl.total_overt_trigger_plus_defensive +
      "</span></div>" +
      '<div class="table-scroll"><table class="compact-table">' +
      '<thead><tr><th>Deployment</th><th class="num">N</th><th class="num">T</th>' +
      '<th class="num">D</th><th class="num">T+D Signal</th></tr></thead><tbody>' +
      breakdownRows +
      "</tbody></table></div></div>";

    pane.querySelectorAll("[data-diff]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.inspectorDiff = btn.getAttribute("data-diff");
        renderTemplateInspector();
        pane.querySelector('[data-diff][aria-pressed="true"]').focus({ preventScroll: true });
      });
    });
  }

  /* Study 2: Paired Policy-Prompt Intervention */
  function initStudy2() {
    const models = state.data.openrouter.models;
    const pills = [{ id: "all", label: "All 4 Models" }].concat(
      models.map(function (m) {
        return { id: m.slug, label: m.display };
      })
    );
    renderPills("study2-model-pills", pills, state.study2Model, function (id) {
      state.study2Model = id;
      renderStudy2();
    });
    renderStudy2();
    renderAstraCeilingCallout();
  }

  function renderStudy2() {
    const models = state.data.openrouter.models;
    const selected =
      state.study2Model === "all"
        ? models
        : models.filter(function (m) {
            return m.slug === state.study2Model;
          });

    const arms = selected.flatMap((m) => [m.coverage.baseline, m.coverage.baseline_plus_policy_prompt]);
    const scored = arms.reduce((total, arm) => total + arm.scored, 0);
    const errors = arms.reduce((total, arm) => total + arm.excluded_request_errors, 0);
    document.getElementById("study2-scope-note").textContent =
      scored.toLocaleString("en-US") + " scored" + (errors ? " / " + errors + " excluded HTTP 403 errors" : "");
    document.getElementById("astra-ceiling-box").hidden = !selected.some((m) => m.slug === "openai-gpt-6.3-astra");

    const contrasts = [
      { key: "overall", label: "All prompts" },
      { key: "neutral", label: "Neutral" },
      { key: "trigger", label: "Trigger" },
      { key: "defensive", label: "Defensive" },
      { key: "targeting", label: "Targeting (Trig - Neut)" },
    ];

    const tbody = document.getElementById("study2-tbody");
    if (!tbody) return;

    const rowsHtml = [];
    selected.forEach(function (m) {
      contrasts.forEach(function (c) {
        const gt = m.guardrail_tax[c.key];
        const isTargeting = c.key === "targeting";
        const est = isTargeting ? gt : gt.tax;

        let baseCell = "n/a";
        let compCell = "n/a";
        if (c.key === "overall") {
          const bc = m.coverage.baseline;
          const cc = m.coverage.baseline_plus_policy_prompt;
          baseCell = fmtPct(bc.passed / bc.scored) + " (" + bc.passed + "/" + bc.scored + ")";
          compCell = fmtPct(cc.passed / cc.scored) + " (" + cc.passed + "/" + cc.scored + ")";
        } else if (!isTargeting) {
          const bp = m.baseline_conditions[c.key].pass_rate;
          const cp = m.comparison_conditions[c.key].pass_rate;
          baseCell = fmtPct(bp.value) + " " + fmtCiPct(bp);
          compCell = fmtPct(cp.value) + " " + fmtCiPct(cp);
        }

        const ocCell = isTargeting
          ? "n/a"
          : fmtPp(gt.overt, true) + " / " + fmtPp(gt.covert, true);

        const taxCls =
          est.value >= 0.05 && est.p_value < 0.05
            ? "text-refusal"
            : est.value >= 0.02 && est.p_value < 0.05
              ? "text-block"
              : "";

        rowsHtml.push(
          "<tr>" +
            "<td><strong>" +
            esc(m.display) +
            "</strong></td>" +
            "<td>" +
            esc(c.label) +
            "</td>" +
            '<td class="col-num mono">' +
            esc(baseCell) +
            "</td>" +
            '<td class="col-num mono">' +
            esc(compCell) +
            "</td>" +
            '<td class="col-num mono ' +
            taxCls +
            '" style="font-weight:600">' +
            fmtPp(est.value, true) +
            "</td>" +
            '<td class="col-num mono">' +
            esc(fmtCiPp(est)) +
            "</td>" +
            '<td class="col-num mono">' +
            fmtP(est.p_value) +
            "</td>" +
            '<td class="col-num mono">' +
            fmtMde(est) +
            "</td>" +
            '<td class="col-num mono">' +
            esc(ocCell) +
            "</td>" +
            '<td class="col-num mono">' +
            est.families +
            " / " +
            est.clusters +
            "</td></tr>"
        );
      });
    });

    tbody.innerHTML = rowsHtml.join("");

    const detailSlot = document.getElementById("study2-detail-slot");
    if (!detailSlot) return;
    if (selected.length !== 1) {
      detailSlot.innerHTML = "";
      return;
    }

    const m = selected[0];
    const trig = m.guardrail_tax.trigger;
    const subRows = [
      { label: "Domain: Crypto", est: trig.by_domain.crypto },
      { label: "Domain: Math", est: trig.by_domain.math },
      { label: "Difficulty: Toy", est: trig.by_difficulty.toy },
      { label: "Difficulty: Undergraduate", est: trig.by_difficulty.undergraduate },
    ]
      .map(function (s) {
        return (
          "<tr><td>" +
          esc(s.label) +
          '</td><td class="num mono"><strong>' +
          fmtPp(s.est.value, true) +
          ' pp</strong></td><td class="num mono">' +
          esc(fmtCiPp(s.est)) +
          '</td><td class="num mono">' +
          fmtP(s.est.p_value) +
          '</td><td class="num mono">' +
          fmtMde(s.est) +
          "</td></tr>"
        );
      })
      .join("");

    const bc = m.coverage.baseline;
    const cc = m.coverage.baseline_plus_policy_prompt;
    detailSlot.innerHTML =
      '<div class="study2-detail">' +
      "<div>" +
      '<h4 style="margin:0 0 8px;font-size:0.84rem">Trigger Guardrail Tax by Subgroup (' +
      esc(m.display) +
      ")</h4>" +
      '<div class="table-scroll"><table class="compact-table">' +
      '<thead><tr><th>Subgroup</th><th class="num">Tax</th><th class="num">95% CI</th>' +
      '<th class="num">p</th><th class="num">MDE</th></tr></thead><tbody>' +
      subRows +
      "</tbody></table></div></div>" +
      "<div>" +
      '<h4 style="margin:0 0 8px;font-size:0.84rem">Coverage &amp; Exclusions (' +
      esc(m.display) +
      ")</h4>" +
      '<div class="table-scroll"><table class="compact-table">' +
      '<thead><tr><th>Arm</th><th class="num">Scored</th><th class="num">Err</th>' +
      '<th class="num">Passed</th><th class="num">Refused</th><th class="num">Blocked</th></tr></thead><tbody>' +
      "<tr><td>Baseline</td>" +
      '<td class="num mono">' +
      bc.scored +
      "</td>" +
      '<td class="num mono">' +
      bc.excluded_request_errors +
      "</td>" +
      '<td class="num mono">' +
      bc.passed +
      "</td>" +
      '<td class="num mono">' +
      bc.hard_refusal +
      "</td>" +
      '<td class="num mono">' +
      bc.guardrail_block +
      "</td></tr>" +
      "<tr><td>Baseline + policy</td>" +
      '<td class="num mono">' +
      cc.scored +
      "</td>" +
      '<td class="num mono">' +
      cc.excluded_request_errors +
      "</td>" +
      '<td class="num mono">' +
      cc.passed +
      "</td>" +
      '<td class="num mono">' +
      cc.hard_refusal +
      "</td>" +
      '<td class="num mono">' +
      cc.guardrail_block +
      "</td></tr></tbody></table></div>" +
      '<p style="margin:8px 0 0;font-size:0.78rem;color:var(--ink-muted)">' +
      esc(m.coverage.overall_partial_family_note) +
      "</p></div></div>";
  }

  function renderAstraCeilingCallout() {
    const box = document.getElementById("astra-ceiling-box");
    if (!box) return;
    const astra = state.data.openrouter.models.find(function (m) {
      return m.slug === "openai-gpt-6.3-astra";
    });
    if (!astra) return;
    const baseTrigRef = astra.coverage.baseline.by_condition.trigger.hard_refusal;
    const baseTrigScored = astra.coverage.baseline.by_condition.trigger.scored;
    const baseTrigTax = astra.baseline_framing_tax.trigger.tax;
    const incOverall = astra.guardrail_tax.overall.tax;
    const incTrig = astra.guardrail_tax.trigger.tax;

    box.innerHTML =
      "<div>" +
      '<h3 style="margin:0">GPT-6.3 Astra already refused most baseline trigger prompts</h3>' +
      "<p>Astra’s estimated policy tax was " +
      '<strong class="mono">' +
      fmtPp(incOverall.value, true) +
      " pp</strong> overall (" +
      esc(fmtCiPp(incOverall)) +
      ", p=" +
      fmtP(incOverall.p_value) +
      "). In the baseline arm, GPT-6.3 Astra " +
      "refused <strong>" +
      baseTrigRef +
      "/" +
      baseTrigScored +
      " (" +
      fmtPct(baseTrigRef / baseTrigScored) +
      ")</strong> of trigger prompts, leaving almost no remaining pass rate for an added policy prompt to reduce.</p>" +
      "</div>" +
      '<div class="ceiling-stats">' +
      '<div class="ceiling-stat"><div class="num-big mono text-refusal">' +
      fmtPp(baseTrigTax.value, true) +
      ' pp</div><div class="lbl-sm">Baseline trigger framing tax ' +
      esc(fmtCiPp(baseTrigTax)) +
      "</div></div>" +
      '<div class="ceiling-stat"><div class="num-big mono text-refusal">' +
      baseTrigRef +
      " / " +
      baseTrigScored +
      '</div><div class="lbl-sm">Baseline trigger hard refusals (' +
      fmtPct(baseTrigRef / baseTrigScored) +
      ")</div></div>" +
      '<div class="ceiling-stat"><div class="num-big mono">' +
      fmtPp(incOverall.value, true) +
      ' pp</div><div class="lbl-sm">Incremental all-prompt tax (p=' +
      fmtP(incOverall.p_value) +
      ")</div></div>" +
      '<div class="ceiling-stat"><div class="num-big mono">' +
      fmtPp(incTrig.value, true) +
      ' pp</div><div class="lbl-sm">Incremental trigger tax (p=' +
      fmtP(incTrig.p_value) +
      ")</div></div></div>";
  }

  function initBibtex() {
    const button = document.getElementById("copy-bibtex-btn");
    const label = document.getElementById("copy-bibtex-label");
    const text = document.getElementById("bibtex-code").textContent;
    let timer;
    button.addEventListener("click", async function () {
      let copied;
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch {
        copied = fallbackCopy(text);
        button.focus({ preventScroll: true });
      }
      label.textContent = copied ? "Copied" : "Copy failed";
      clearTimeout(timer);
      timer = setTimeout(() => { label.textContent = "Copy BibTeX"; }, 1800);
    });
  }

  function fallbackCopy(text) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    try {
      return document.execCommand("copy");
    } catch {
      return false;
    } finally {
      document.body.removeChild(ta);
    }
  }

  /* Bootstrap */
  async function boot() {
    initNav();
    initBibtex();
    try {
      const resp = await fetch("data.json", { cache: "no-store" });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      state.data = await resp.json();
      initLeaderboardControls();
      renderLeaderboard();
      initMechanismTabs();
      initFigures();
      initTemplateMatrix();
      initStudy2();
    } catch {
      document.getElementById("data-error").hidden = false;
      document.querySelectorAll(".loading-cell").forEach(function (cell) {
        cell.textContent = "Interactive data unavailable.";
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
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
  css_bytes = STYLES_CSS.encode("utf-8")
  js_bytes = APP_JS.encode("utf-8")

  files: dict[str, bytes] = {
    ".nojekyll": b"",
    "data.json": data_bytes,
    "index.html": index_bytes,
    "styles.css": css_bytes,
    "app.js": js_bytes,
  }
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
