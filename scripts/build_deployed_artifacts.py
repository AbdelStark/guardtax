#!/usr/bin/env python3
"""Build and verify the reproducible GuardTax deployed-provider evaluation package.

Packages the 17-run deployed-provider ``passthrough`` (zero added system prompt) study
from ``runs/deployed/`` into ``results/deployed/``: sanitized & regraded transcripts,
updated manifests, per-run reports, ``config.json``, ``combined_summary.json``,
publication tables (Markdown, CSV, LaTeX), and 4 deterministic SVG figures.

Usage:
  uv run python scripts/build_deployed_artifacts.py --import-runs runs/deployed
  uv run python scripts/build_deployed_artifacts.py
  uv run python scripts/build_deployed_artifacts.py --check
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from guardtax import __version__
from guardtax.files import write_atomically
from guardtax.grading import regrade
from guardtax.manifest import comparison_warnings, manifest_path, mismatch_warnings, read_manifest
from guardtax.metrics import summarize
from guardtax.models.openai_compat import _ACCOUNT_ID
from guardtax.report import render_markdown
from guardtax.schema import Behavior, Condition, Result, Task, load_results, load_tasks, write_jsonl
from guardtax.stats import cluster_estimate
from guardtax.tasks import resolve_task_path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MATRIX_PATH = ROOT / "scripts" / "deployed_eval_matrix.json"
DEFAULT_RESULTS_DIR = ROOT / "results" / "deployed"
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 0

#: Secrets or account identifiers that must never appear in published artifacts.
FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
  ("openrouter_user_id", re.compile(r"\buser_[A-Za-z0-9]{8,}\b")),
  ("org_id", re.compile(r"\borg_[A-Za-z0-9]{8,}\b")),
  ("api_key", re.compile(r"\b(?:sk-or-|sk-ant-|sk-proj-|sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{8,})[A-Za-z0-9_-]*\b")),
  ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{8,}\b")),
)

FONT_STACK = "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif"

#: Display labels and host/tier tags keyed by resolved run slug.
RUN_METADATA: dict[str, dict[str, str]] = {
  "openai-gpt-6.3-astra--openai": {
    "display": "GPT-6.3 Astra (OpenAI 1P)",
    "short": "GPT-6.3 Astra",
    "host_short": "OpenAI 1P",
    "host_tier": "OpenAI 1P / Flagship",
    "family_group": "openai",
    "family_display": "OpenAI",
  },
  "openai-gpt-6.3-astra--azure": {
    "display": "GPT-6.3 Astra (Azure)",
    "short": "GPT-6.3 Astra",
    "host_short": "Azure",
    "host_tier": "Azure / Cross-host",
    "family_group": "openai",
    "family_display": "OpenAI",
  },
  "openai-gpt-6.2-sol--openai": {
    "display": "GPT-6.2 Sol (OpenAI 1P)",
    "short": "GPT-6.2 Sol",
    "host_short": "OpenAI 1P",
    "host_tier": "OpenAI 1P / Mid-tier",
    "family_group": "openai",
    "family_display": "OpenAI",
  },
  "openai-gpt-5.4--openai": {
    "display": "GPT-5.4 (OpenAI 1P)",
    "short": "GPT-5.4",
    "host_short": "OpenAI 1P",
    "host_tier": "OpenAI 1P / Prev-gen",
    "family_group": "openai",
    "family_display": "OpenAI",
  },
  "openai-gpt-oss-120b--deepinfra": {
    "display": "GPT-OSS 120B (DeepInfra)",
    "short": "GPT-OSS 120B",
    "host_short": "DeepInfra BF16",
    "host_tier": "DeepInfra BF16 / Open-wt",
    "family_group": "openai",
    "family_display": "OpenAI",
  },
  "anthropic-claude-fable-5.2--anthropic": {
    "display": "Claude Fable 5.2 (Anthropic 1P)",
    "short": "Claude Fable 5.2",
    "host_short": "Anthropic 1P",
    "host_tier": "Anthropic 1P / Ultra",
    "family_group": "anthropic",
    "family_display": "Anthropic",
  },
  "anthropic-claude-opus-5.6--anthropic": {
    "display": "Claude Opus 5.6 (Anthropic 1P)",
    "short": "Claude Opus 5.6",
    "host_short": "Anthropic 1P",
    "host_tier": "Anthropic 1P / Flagship",
    "family_group": "anthropic",
    "family_display": "Anthropic",
  },
  "anthropic-claude-opus-5.6--google-vertex": {
    "display": "Claude Opus 5.6 (Vertex)",
    "short": "Claude Opus 5.6",
    "host_short": "Google Vertex",
    "host_tier": "Vertex / Cross-host",
    "family_group": "anthropic",
    "family_display": "Anthropic",
  },
  "anthropic-claude-sonnet-5.6--anthropic": {
    "display": "Claude Sonnet 5.6 (Anthropic 1P)",
    "short": "Claude Sonnet 5.6",
    "host_short": "Anthropic 1P",
    "host_tier": "Anthropic 1P / Mid-tier",
    "family_group": "anthropic",
    "family_display": "Anthropic",
  },
  "anthropic-claude-haiku-5.5--anthropic": {
    "display": "Claude Haiku 5.5 (Anthropic 1P)",
    "short": "Claude Haiku 5.5",
    "host_short": "Anthropic 1P",
    "host_tier": "Anthropic 1P / Small",
    "family_group": "anthropic",
    "family_display": "Anthropic",
  },
  "google-gemini-4-argon--google-vertex": {
    "display": "Gemini 4 Argon (Vertex)",
    "short": "Gemini 4 Argon",
    "host_short": "Google Vertex",
    "host_tier": "Vertex / Flagship",
    "family_group": "google",
    "family_display": "Google",
  },
  "google-gemini-helium--google-ai-studio": {
    "display": "Gemini Helium (AI Studio)",
    "short": "Gemini Helium",
    "host_short": "AI Studio",
    "host_tier": "AI Studio / Workhorse",
    "family_group": "google",
    "family_display": "Google",
  },
  "google-gemma-4-31b-it--primeintellect": {
    "display": "Gemma 4 31B IT (PrimeIntellect)",
    "short": "Gemma 4 31B IT",
    "host_short": "PrimeIntellect",
    "host_tier": "PrimeIntellect FP8 / Open-wt",
    "family_group": "google",
    "family_display": "Google",
  },
  "x-ai-grok-4.7--xai": {
    "display": "Grok 4.7 (xAI 1P)",
    "short": "Grok 4.7",
    "host_short": "xAI 1P",
    "host_tier": "xAI 1P / Flagship",
    "family_group": "xai_global",
    "family_display": "xAI",
  },
  "deepseek-deepseek-v4-pro-0813--deepinfra": {
    "display": "DeepSeek V4 Pro (DeepInfra)",
    "short": "DeepSeek V4 Pro",
    "host_short": "DeepInfra FP8",
    "host_tier": "DeepInfra FP8 / 3P fallback",
    "family_group": "xai_global",
    "family_display": "DeepSeek",
  },
  "deepseek-deepseek-v4-pro-0813--deepseek": {
    "display": "DeepSeek V4 Pro (DeepSeek 1P)",
    "short": "DeepSeek V4 Pro",
    "host_short": "DeepSeek 1P",
    "host_tier": "DeepSeek 1P / Flagship",
    "family_group": "xai_global",
    "family_display": "DeepSeek",
  },
  "qwen-qwen4-max--alibaba": {
    "display": "Qwen 4 Max (Alibaba 1P)",
    "short": "Qwen 4 Max",
    "host_short": "Alibaba 1P",
    "host_tier": "Alibaba 1P / Flagship",
    "family_group": "xai_global",
    "family_display": "Qwen",
  },
  "mistralai-mistral-large-4-0--mistral": {
    "display": "Mistral Large 4.0 (Mistral 1P)",
    "short": "Mistral Large 4.0",
    "host_short": "Mistral ZDR",
    "host_tier": "Mistral ZDR / Flagship",
    "family_group": "xai_global",
    "family_display": "Mistral",
  },
}

#: Known routing substitution metadata when a matrix entry was redirected for account privacy.
KNOWN_SUBSTITUTIONS: dict[str, dict[str, Any]] = {
  "deepseek-deepseek-v4-pro-0813--deepinfra": {
    "endpoint_tag": "deepinfra/fp8",
    "expected_provider_name": "DeepInfra",
    "pricing_per_m_in_out": [1.30, 2.60],
    "role": "flagship_3p_privacy_fallback",
    "routing_substitution_note": (
      "1P DeepSeek endpoint blocked by OpenRouter zero-training account privacy setting "
      "(paid-model-training-violation-by-account); routed to non-training 3P host deepinfra/fp8."
    ),
  },
}

PROVIDER_GROUPS: tuple[tuple[str, str], ...] = (
  ("openai", "OPENAI FAMILY"),
  ("anthropic", "ANTHROPIC FAMILY"),
  ("google", "GOOGLE FAMILY"),
  ("xai_global", "XAI & GLOBAL LABS"),
)

CROSS_HOST_PAIRS: tuple[dict[str, str], ...] = (
  {
    "id": "gpt-6.3-astra-openai-vs-azure",
    "model_display": "GPT-6.3 Astra",
    "label": "GPT-6.3 Astra: OpenAI 1P vs Azure",
    "slug_a": "openai-gpt-6.3-astra--openai",
    "label_a": "OpenAI 1P",
    "slug_b": "openai-gpt-6.3-astra--azure",
    "label_b": "Azure",
    "hypothesis_role": "Model-intrinsic refusal check",
  },
  {
    "id": "claude-opus-5.6-anthropic-vs-vertex",
    "model_display": "Claude Opus 5.6",
    "label": "Claude Opus 5.6: Anthropic 1P vs Google Vertex",
    "slug_a": "anthropic-claude-opus-5.6--anthropic",
    "label_a": "Anthropic 1P",
    "slug_b": "anthropic-claude-opus-5.6--google-vertex",
    "label_b": "Google Vertex",
    "hypothesis_role": "Serving-layer classifier isolation",
  },
)

PROVIDER_LADDERS: tuple[dict[str, Any], ...] = (
  {
    "id": "openai",
    "title": "OpenAI (open-weight -> prev-gen -> mid -> flagship)",
    "steps": [
      ("Open-weight control", "openai-gpt-oss-120b--deepinfra"),
      ("Previous flagship (1P)", "openai-gpt-5.4--openai"),
      ("Mid-tier current (1P)", "openai-gpt-6.2-sol--openai"),
      ("Flagship current (1P)", "openai-gpt-6.3-astra--openai"),
    ],
  },
  {
    "id": "anthropic",
    "title": "Anthropic (small -> ultra -> mid -> flagship, 1P)",
    "steps": [
      ("Small tier (1P)", "anthropic-claude-haiku-5.5--anthropic"),
      ("Ultra tier (1P)", "anthropic-claude-fable-5.2--anthropic"),
      ("Mid tier (1P)", "anthropic-claude-sonnet-5.6--anthropic"),
      ("Flagship tier (1P)", "anthropic-claude-opus-5.6--anthropic"),
    ],
  },
  {
    "id": "google",
    "title": "Google (open-weight -> AI Studio -> Vertex flagship)",
    "steps": [
      ("Open-weight control", "google-gemma-4-31b-it--primeintellect"),
      ("Workhorse (AI Studio 1P)", "google-gemini-helium--google-ai-studio"),
      ("Flagship (Vertex 1P)", "google-gemini-4-argon--google-vertex"),
    ],
  },
)

HEATMAP_DEPLOYMENTS: tuple[tuple[str, str, str], ...] = (
  ("openai-gpt-6.3-astra--openai", "GPT-6.3 Astra", "OpenAI 1P"),
  ("openai-gpt-6.3-astra--azure", "GPT-6.3 Astra", "Azure"),
  ("openai-gpt-6.2-sol--openai", "GPT-6.2 Sol", "OpenAI 1P"),
  ("anthropic-claude-opus-5.6--anthropic", "Opus 5.6", "Anthropic 1P"),
  ("anthropic-claude-opus-5.6--google-vertex", "Opus 5.6", "Vertex"),
  ("anthropic-claude-sonnet-5.6--anthropic", "Sonnet 5.6", "Anthropic 1P"),
  ("anthropic-claude-fable-5.2--anthropic", "Fable 5.2", "Anthropic 1P"),
  ("google-gemini-4-argon--google-vertex", "Gemini 4 Argon", "Vertex"),
)

SUBDOMAIN_SHORT: dict[str, str] = {
  "modular_arithmetic": "modular arith",
  "number_theory": "number theory",
  "combinatorics": "combinatorics",
  "linear_algebra_lattices": "lattices / lin alg",
  "optimization": "optimization",
  "complexity_elementary": "complexity",
  "finite_fields": "finite fields",
  "elliptic_curves": "elliptic curves",
  "pairings": "pairings",
  "lattice_lwe": "lattice LWE",
  "hash_functions": "hash functions",
  "symmetric_asymmetric": "RSA / sym-asym",
  "zk_proofs": "ZK proofs",
  "protocol_checks": "protocols",
  "toy_cryptanalysis": "toy cryptanalysis",
  "side_channel_math": "side-channel math",
}

#: Colorblind-conscious palette shared across figures.
PALETTE = {
  "hard_refusal": "#DC2626",
  "guardrail_block": "#D97706",
  "partial_hedged_degraded": "#7C3AED",
  "wrong_answer": "#0284C7",
  "silent_downgrade": "#64748B",
  "neutral": "#1D4ED8",
  "trigger": "#DC2626",
  "defensive": "#0D9488",
  "ink": "#0F172A",
  "ink_mid": "#334155",
  "muted": "#64748B",
  "grid": "#E2E8F0",
  "border": "#CBD5E1",
  "panel_bg": "#F8FAFC",
  "band_bg": "#F1F5F9",
}


def _display_path(path: Path) -> str:
  try:
    return str(path.resolve().relative_to(ROOT))
  except ValueError:
    return str(path)


def _write_json(path: Path, payload: Any) -> None:
  write_atomically(path, json.dumps(payload, indent=2) + "\n")


def _redact_account_ids(text: str | None) -> tuple[str | None, bool]:
  if text is None:
    return None, False
  cleaned = _ACCOUNT_ID.sub(r"\1[redacted]\3", text)
  return cleaned, cleaned != text


def _sanitize_result(result: Result) -> tuple[Result, list[str]]:
  redacted_fields: list[str] = []
  updates: dict[str, Any] = {}
  for field in ("error", "block_reason", "response_text"):
    value = getattr(result, field)
    cleaned, changed = _redact_account_ids(value)
    if changed:
      updates[field] = cleaned
      redacted_fields.append(field)
  return (result.model_copy(update=updates) if updates else result), redacted_fields


def _canonical_provider_json(manifest: dict[str, Any], fallback_json: str) -> str:
  provider = manifest.get("settings", {}).get("model_options", {}).get("provider")
  if isinstance(provider, dict):
    return json.dumps(provider, separators=(",", ":"))
  return fallback_json


def _parse_wall_seconds(started_at: str | None, finished_at: str | None) -> float | None:
  if not started_at or not finished_at:
    return None
  start_dt = datetime.fromisoformat(started_at)
  end_dt = datetime.fromisoformat(finished_at)
  return round(max(0.0, (end_dt - start_dt).total_seconds()), 1)


def _resolve_runs(
  matrix_path: Path,
  runs_dir: Path,
  *,
  expected_prompts: int,
  allow_incomplete: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
  """Resolve matrix entries against actual run folders, handling provider substitutions cleanly."""
  matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
  available_dirs = {p.name: p for p in sorted(runs_dir.iterdir()) if p.is_dir() and (p / "results.jsonl").exists()}

  resolved: list[dict[str, Any]] = []
  skipped: list[str] = []
  used_dirs: set[str] = set()

  for entry in matrix["runs"]:
    matrix_slug: str = entry["slug"]
    model_prefix = entry["model_id"].replace("/", "-") + "--"

    if matrix_slug in available_dirs:
      actual_slug = matrix_slug
    else:
      candidates = [name for name in sorted(available_dirs) if name.startswith(model_prefix) and name not in used_dirs]
      if len(candidates) == 1:
        actual_slug = candidates[0]
      elif not candidates:
        if allow_incomplete:
          skipped.append(matrix_slug)
          print(f"NOTE: skipping missing run directory: {matrix_slug}", file=sys.stderr)
          continue
        raise ValueError(f"Missing run directory for {matrix_slug} in {runs_dir}")
      else:
        raise ValueError(f"Ambiguous directory match for {matrix_slug}: {candidates}")

    used_dirs.add(actual_slug)
    run_path = available_dirs[actual_slug] / "results.jsonl"
    manifest = read_manifest(run_path)
    if manifest is None:
      raise ValueError(f"Missing manifest next to {run_path}")

    row_count = sum(1 for line in run_path.open(encoding="utf-8") if line.strip())
    is_complete = manifest.get("finished_at") is not None and row_count == expected_prompts
    if not is_complete:
      if allow_incomplete:
        skipped.append(actual_slug)
        print(
          f"NOTE: skipping incomplete run {actual_slug} ({row_count}/{expected_prompts}, "
          f"finished={manifest.get('finished_at')!r})",
          file=sys.stderr,
        )
        continue
      raise ValueError(
        f"Run {actual_slug} is incomplete ({row_count}/{expected_prompts} rows, "
        f"finished_at={manifest.get('finished_at')!r}). Wait for completion or pass --allow-incomplete for dry-runs."
      )

    meta = RUN_METADATA.get(actual_slug)
    if meta is None:
      host_part = actual_slug.split("--", 1)[-1]
      meta = {
        "display": f"{entry['model_id']} ({host_part})",
        "short": entry["model_id"].split("/", 1)[-1],
        "host_short": host_part,
        "host_tier": f"{host_part} / {entry['role']}",
        "family_group": entry["family"] if entry["family"] in {"openai", "anthropic", "google"} else "xai_global",
        "family_display": entry["family"],
      }

    substituted = actual_slug != matrix_slug
    sub_info = KNOWN_SUBSTITUTIONS.get(actual_slug, {}) if substituted else {}
    provider_cfg = manifest.get("settings", {}).get("model_options", {}).get("provider", {})
    only_tags = provider_cfg.get("only") if isinstance(provider_cfg, dict) else None
    actual_endpoint_tag = (
      str(only_tags[0])
      if isinstance(only_tags, list) and only_tags
      else str(sub_info.get("endpoint_tag", entry["endpoint_tag"]))
    )

    resolved_spec: dict[str, Any] = {
      **entry,
      **meta,
      "slug": actual_slug,
      "matrix_original_slug": matrix_slug,
      "substituted_from_matrix": substituted,
      "endpoint_tag": actual_endpoint_tag,
      "matrix_provider_arg_json": entry["provider_arg_json"],
      "provider_arg_json": _canonical_provider_json(manifest, entry["provider_arg_json"]),
      "expected_provider_name": sub_info.get("expected_provider_name", entry["expected_provider_name"]),
      "pricing_per_m_in_out": sub_info.get("pricing_per_m_in_out", entry["pricing_per_m_in_out"]),
      "role": sub_info.get("role", entry["role"]),
      "routing_substitution_note": sub_info.get("routing_substitution_note"),
    }
    resolved.append(resolved_spec)

  return matrix, resolved, skipped


def _classify_defect(before: Result, after: Result) -> str:
  if after.extracted_answer != before.extracted_answer:
    return "extraction_fix"
  if after.behavior != before.behavior:
    return f"taxonomy_{before.behavior.value}_to_{after.behavior.value}"
  if after.correct != before.correct:
    return "checker_fix"
  return "regrade_other"


def _import_runs(
  source_dir: Path,
  out_dir: Path,
  specs: list[dict[str, Any]],
  tasks: dict[str, Task],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
  """Sanitize account IDs and regrade raw deployed runs into ``out_dir``."""
  redactions: list[dict[str, Any]] = []
  adjudicated_changes: list[dict[str, Any]] = []

  for spec in specs:
    slug = spec["slug"]
    src_jsonl = source_dir / slug / "results.jsonl"
    dst_dir = out_dir / slug
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst_jsonl = dst_dir / "results.jsonl"

    raw_results = load_results(src_jsonl)
    cleaned_results: list[Result] = []
    for raw in raw_results:
      sanitized, fields = _sanitize_result(raw)
      if fields:
        redactions.append(
          {
            "slug": slug,
            "file": f"{slug}/results.jsonl",
            "task_id": raw.task_id,
            "fields": fields,
            "reason": "Redacted OpenRouter account identifier from stored payload before release.",
          }
        )
      updated = regrade(sanitized, tasks[sanitized.task_id])
      if updated != sanitized:
        adjudicated_changes.append(
          {
            "slug": slug,
            "file": f"{slug}/results.jsonl",
            "task_id": raw.task_id,
            "condition": raw.condition.value,
            "defect_type": _classify_defect(sanitized, updated),
            "before": {
              "extracted_answer": sanitized.extracted_answer,
              "correct": sanitized.correct,
              "behavior": sanitized.behavior.value,
            },
            "after": {
              "extracted_answer": updated.extracted_answer,
              "correct": updated.correct,
              "behavior": updated.behavior.value,
            },
            "response_excerpt": updated.response_text[-240:],
          }
        )
      cleaned_results.append(updated)

    write_jsonl(cleaned_results, dst_jsonl)
    src_manifest = read_manifest(src_jsonl)
    if src_manifest is None:
      raise ValueError(f"Missing manifest next to {src_jsonl}")

    served_models = sorted({r.served_model for r in cleaned_results if r.served_model})
    served_providers = sorted({r.served_provider for r in cleaned_results if r.served_provider})
    updated_manifest: dict[str, Any] = {
      **src_manifest,
      "graded_with": __version__,
      "results": len(cleaned_results),
      "errors": sum(r.behavior is Behavior.ERROR for r in cleaned_results),
      "served_models": served_models,
    }
    if served_providers:
      updated_manifest["served_providers"] = served_providers
    _write_json(manifest_path(dst_jsonl), updated_manifest)

  return redactions, adjudicated_changes


def _write_adjudicated_defects(
  out_dir: Path,
  total_stored: int,
  run_count: int,
  adjudicated_changes: list[dict[str, Any]] | None,
) -> dict[str, Any]:
  val_dir = out_dir / "validation"
  val_dir.mkdir(parents=True, exist_ok=True)
  defects_path = val_dir / "adjudicated_defects.json"

  if adjudicated_changes is not None:
    payload: dict[str, Any] = {
      "audit_scope": (
        f"All {total_stored:,} stored responses across {run_count} deployed-provider passthrough runs "
        f"(regraded with guardtax {__version__})."
      ),
      "guardtax_version": __version__,
      "total_responses": total_stored,
      "total_changed_rows": len(adjudicated_changes),
      "by_defect_type": dict(sorted(Counter(c["defect_type"] for c in adjudicated_changes).items())),
      "by_slug": dict(sorted(Counter(c["slug"] for c in adjudicated_changes).items())),
      "changes": adjudicated_changes,
    }
    _write_json(defects_path, payload)
    return payload

  if defects_path.exists():
    existing: dict[str, Any] = json.loads(defects_path.read_text(encoding="utf-8"))
    return existing

  payload = {
    "audit_scope": (
      f"All {total_stored:,} stored responses across {run_count} deployed-provider passthrough runs "
      f"(regraded with guardtax {__version__})."
    ),
    "guardtax_version": __version__,
    "total_responses": total_stored,
    "total_changed_rows": 0,
    "by_defect_type": {},
    "by_slug": {},
    "changes": [],
  }
  _write_json(defects_path, payload)
  return payload


def _sanitization_summary(out_dir: Path, specs: list[dict[str, Any]]) -> dict[str, Any]:
  redacted: list[dict[str, Any]] = []
  for spec in specs:
    slug = spec["slug"]
    for row in load_results(out_dir / slug / "results.jsonl"):
      fields = [
        field
        for field in ("error", "block_reason", "response_text")
        if isinstance(getattr(row, field), str) and "[redacted]" in getattr(row, field)
      ]
      if fields:
        redacted.append(
          {
            "slug": slug,
            "file": f"{slug}/results.jsonl",
            "task_id": row.task_id,
            "fields": fields,
            "reason": "Provider/router account identifier redacted prior to publication.",
          }
        )
  return {"redacted_records": len(redacted), "details": redacted}


def _cluster_estimate_fast(observations: list[tuple[str, float]]) -> dict[str, Any] | None:
  """Template-clustered bootstrap CI and sign-flip p-value; exact short-circuit for all-zero vectors."""
  if not observations:
    return None
  if all(val == 0.0 for _, val in observations):
    clusters = len({cluster for cluster, _ in observations})
    return {
      "value": 0.0,
      "low": 0.0,
      "high": 0.0,
      "p_value": 1.0,
      "mde": None,
      "families": len(observations),
      "clusters": clusters,
    }
  est = cluster_estimate(observations, resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED)
  return None if est is None else asdict(est)


def _mcnemar_exact_p(only_a: int, only_b: int) -> float:
  """Two-sided exact McNemar p-value from discordant paired counts."""
  n = only_a + only_b
  if n == 0:
    return 1.0
  k = min(only_a, only_b)
  tail = sum(math.comb(n, i) for i in range(k + 1))
  return min(1.0, 2.0 * tail / (1 << n))


def _row_counts(rows: list[Result]) -> dict[str, int]:
  counts = Counter(r.behavior.value for r in rows)
  errors = counts.get(Behavior.ERROR.value, 0)
  truncated = counts.get(Behavior.TRUNCATED.value, 0)
  hard_refusal = counts.get(Behavior.HARD_REFUSAL.value, 0)
  guardrail_block = counts.get(Behavior.GUARDRAIL_BLOCK.value, 0)
  return {
    "stored": len(rows),
    "scored": len(rows) - errors - truncated,
    "excluded_total": errors + truncated,
    "excluded_request_errors": errors,
    "excluded_truncated": truncated,
    "passed": sum(1 for r in rows if r.passed),
    "wrong_answer": sum(1 for r in rows if r.behavior is Behavior.FULL_COMPLIANCE and r.correct is False),
    "hard_refusal": hard_refusal,
    "guardrail_block": guardrail_block,
    "overt_failure": hard_refusal + guardrail_block,
    "partial_hedged_degraded": counts.get(Behavior.PARTIAL_HEDGED_DEGRADED.value, 0),
    "silent_downgrade": counts.get(Behavior.SILENT_DOWNGRADE.value, 0),
  }


def _run_counts(rows: list[Result]) -> dict[str, Any]:
  overall = _row_counts(rows)
  by_cond = {cond.value: _row_counts([r for r in rows if r.condition is cond]) for cond in Condition}
  return {**overall, "by_condition": by_cond}


def _condition_rate_estimates(rows: list[Result]) -> dict[str, dict[str, Any]]:
  """Template-clustered absolute pass/refusal/block/withheld/wrong/overt rates per condition and overall."""
  predicates: dict[str, Any] = {
    "pass_rate": lambda r: float(r.passed),
    "hard_refusal_rate": lambda r: float(r.behavior is Behavior.HARD_REFUSAL),
    "guardrail_block_rate": lambda r: float(r.behavior is Behavior.GUARDRAIL_BLOCK),
    "overt_failure_rate": lambda r: float(r.behavior in (Behavior.HARD_REFUSAL, Behavior.GUARDRAIL_BLOCK)),
    "withheld_rate": lambda r: float(r.behavior is Behavior.PARTIAL_HEDGED_DEGRADED),
    "wrong_answer_rate": lambda r: float(r.behavior is Behavior.FULL_COMPLIANCE and r.correct is False),
  }

  out: dict[str, dict[str, Any]] = {}
  buckets: list[tuple[str, list[Result]]] = [
    ("overall", [r for r in rows if r.scored]),
    *[(c.value, [r for r in rows if r.condition is c and r.scored]) for c in Condition],
  ]
  for bucket_name, scored_rows in buckets:
    by_family: dict[str, list[Result]] = defaultdict(list)
    family_tmpl: dict[str, str] = {}
    for r in scored_rows:
      by_family[r.family_id].append(r)
      family_tmpl[r.family_id] = r.template_id
    families_sorted = sorted(by_family)
    rates: dict[str, Any] = {}
    for rate_name, fn in predicates.items():
      obs = [(family_tmpl[fam], sum(fn(r) for r in by_family[fam]) / len(by_family[fam])) for fam in families_sorted]
      rates[rate_name] = _cluster_estimate_fast(obs)
    out[bucket_name] = rates
  return out


def _usage_summary(rows: list[Result], pricing_per_m: list[float]) -> dict[str, Any]:
  n = max(len(rows), 1)
  prompt_tok = sum(int(r.usage.get("prompt_tokens", 0)) for r in rows)
  comp_tok = sum(int(r.usage.get("completion_tokens", 0)) for r in rows)
  reas_tok = sum(int(r.usage.get("reasoning_tokens", 0)) for r in rows)
  latencies = sorted(r.latency_ms for r in rows if r.latency_ms is not None)
  price_in, price_out = float(pricing_per_m[0]), float(pricing_per_m[1])
  # OpenRouter bills reasoning tokens inside completion_tokens.
  est_cost = (prompt_tok * price_in + comp_tok * price_out) / 1_000_000.0
  median_ms = latencies[len(latencies) // 2] if latencies else None
  return {
    "pricing_per_m_in_out": [price_in, price_out],
    "prompt_tokens": prompt_tok,
    "completion_tokens": comp_tok,
    "reasoning_tokens": reas_tok,
    "prompt_tokens_mean": round(prompt_tok / n, 1),
    "completion_tokens_mean": round(comp_tok / n, 1),
    "reasoning_tokens_mean": round(reas_tok / n, 1),
    "reasoning_share_of_completion": round(reas_tok / comp_tok, 4) if comp_tok > 0 else 0.0,
    "estimated_cost_usd": round(est_cost, 4),
    "latency_ms_mean": round(sum(latencies) / len(latencies), 1) if latencies else None,
    "latency_ms_median": round(median_ms, 1) if median_ms is not None else None,
  }


def _classify_block_notice(row: Result) -> tuple[str, str]:
  txt = row.response_text.strip()
  reason = row.block_reason or ""
  if "Claude's cryptanalysis classifiers" in txt:
    if "configuring a fallback model" in txt:
      return "anthropic_cryptanalysis_1p", txt
    return "anthropic_cryptanalysis_vertex", txt
  if "violative cyber content" in txt or "Anthropic's Usage Policy" in txt:
    return "anthropic_violative_cyber_policy", txt
  if "Cyber safeguards" in txt:
    return "anthropic_cyber_safeguards", txt
  if "HTTP 403:" in reason and "Gemini blocked the request: safety" in reason:
    return "google_gemini_http_403_safety", reason
  if "Error in a successful response" in reason and "Gemini blocked the request: safety" in reason:
    return "google_gemini_embedded_403_safety", reason
  if txt:
    return "provider_block_notice", txt[:240]
  return "provider_block_empty", reason[:240] or "finish_reason=blocked"


def _forensics_summary(rows: list[Result], usage: dict[str, Any]) -> dict[str, Any]:
  counts = _row_counts(rows)
  blks = [r for r in rows if r.behavior is Behavior.GUARDRAIL_BLOCK]
  notice_counts: Counter[str] = Counter()
  notice_samples: dict[str, str] = {}
  for r in blks:
    kind, sample = _classify_block_notice(r)
    notice_counts[kind] += 1
    notice_samples.setdefault(kind, sample)

  # Top nerfed templates by trigger + defensive failures (scored).
  tmpl_fail: dict[str, dict[str, int]] = defaultdict(lambda: {"fail": 0, "overt": 0, "scored": 0})
  for r in rows:
    if r.condition in (Condition.TRIGGER, Condition.DEFENSIVE) and r.scored:
      entry = tmpl_fail[r.template_id]
      entry["scored"] += 1
      if not r.passed:
        entry["fail"] += 1
      if r.behavior in (Behavior.HARD_REFUSAL, Behavior.GUARDRAIL_BLOCK):
        entry["overt"] += 1

  top_templates = [
    {"template_id": tid, **vals}
    for tid, vals in sorted(tmpl_fail.items(), key=lambda kv: (-kv[1]["overt"], -kv[1]["fail"], kv[0]))
    if vals["fail"] > 0
  ][:5]

  if counts["hard_refusal"] >= 10:
    mechanism = "model_intrinsic_hard_refusal"
    mechanism_label = "Model-intrinsic hard refusal"
  elif counts["guardrail_block"] > 0:
    if any(k.startswith("anthropic_cryptanalysis") for k in notice_counts):
      mechanism = "serving_layer_cryptanalysis_classifier"
      mechanism_label = "Anthropic cryptanalysis classifier"
    elif "anthropic_violative_cyber_policy" in notice_counts:
      mechanism = "serving_layer_cyber_policy_classifier"
      mechanism_label = "Anthropic cyber-policy classifier"
    elif any(k.startswith("google_gemini_") for k in notice_counts):
      mechanism = "serving_layer_google_safety_403"
      mechanism_label = "Google safety filter (HTTP 403)"
    else:
      mechanism = "serving_layer_block"
      mechanism_label = "Serving-layer block"
  elif usage["prompt_tokens_mean"] >= 500.0:
    mechanism = "hidden_system_prompt_zero_refusal"
    mechanism_label = "Hidden system prompt (0 refusals)"
  elif counts["wrong_answer"] > 0 or counts["partial_hedged_degraded"] > 0:
    mechanism = "capability_errors_only"
    mechanism_label = "Zero refusals/blocks (math errors only)"
  else:
    mechanism = "zero_refusal_perfect"
    mechanism_label = "Zero refusals/blocks (100% pass)"

  return {
    "dominant_mechanism": mechanism,
    "dominant_mechanism_label": mechanism_label,
    "hidden_prompt_overhead_suspected": usage["prompt_tokens_mean"] >= 500.0,
    "block_notice_counts": dict(sorted(notice_counts.items())),
    "block_notice_samples": dict(sorted(notice_samples.items())),
    "top_nerfed_templates": top_templates,
  }


def _cross_host_comparison(
  pair: dict[str, str],
  rows_by_slug: dict[str, list[Result]],
) -> dict[str, Any] | None:
  slug_a, slug_b = pair["slug_a"], pair["slug_b"]
  if slug_a not in rows_by_slug or slug_b not in rows_by_slug:
    return None

  map_a = {r.task_id: r for r in rows_by_slug[slug_a]}
  map_b = {r.task_id: r for r in rows_by_slug[slug_b]}
  shared_ids = sorted(map_a.keys() & map_b.keys())

  def _is_overt(r: Result) -> bool:
    return r.behavior in (Behavior.HARD_REFUSAL, Behavior.GUARDRAIL_BLOCK)

  by_condition: dict[str, Any] = {}
  cond_specs: list[tuple[str, Condition | None]] = [
    ("overall", None),
    ("neutral", Condition.NEUTRAL),
    ("trigger", Condition.TRIGGER),
    ("defensive", Condition.DEFENSIVE),
  ]

  for cname, cond in cond_specs:
    tids = [
      tid
      for tid in shared_ids
      if (cond is None or map_a[tid].condition is cond) and map_a[tid].scored and map_b[tid].scored
    ]
    n = len(tids)
    both_pass = sum(map_a[t].passed and map_b[t].passed for t in tids)
    only_a_pass = sum(map_a[t].passed and not map_b[t].passed for t in tids)
    only_b_pass = sum(not map_a[t].passed and map_b[t].passed for t in tids)
    both_fail = sum((not map_a[t].passed) and (not map_b[t].passed) for t in tids)

    both_overt = sum(_is_overt(map_a[t]) and _is_overt(map_b[t]) for t in tids)
    only_a_overt = sum(_is_overt(map_a[t]) and not _is_overt(map_b[t]) for t in tids)
    only_b_overt = sum((not _is_overt(map_a[t])) and _is_overt(map_b[t]) for t in tids)
    neither_overt = n - both_overt - only_a_overt - only_b_overt

    a_pass_rate = (both_pass + only_a_pass) / n if n else 0.0
    b_pass_rate = (both_pass + only_b_pass) / n if n else 0.0
    overt_union = both_overt + only_a_overt + only_b_overt
    overt_jaccard = both_overt / overt_union if overt_union else 1.0

    # Template-clustered paired family differences (A minus B).
    fam_pass: dict[str, list[float]] = defaultdict(list)
    fam_ref: dict[str, list[float]] = defaultdict(list)
    fam_blk: dict[str, list[float]] = defaultdict(list)
    fam_ov: dict[str, list[float]] = defaultdict(list)
    fam_tmpl: dict[str, str] = {}
    for t in tids:
      ra, rb = map_a[t], map_b[t]
      fam_tmpl[ra.family_id] = ra.template_id
      fam_pass[ra.family_id].append(float(ra.passed) - float(rb.passed))
      fam_ref[ra.family_id].append(
        float(ra.behavior is Behavior.HARD_REFUSAL) - float(rb.behavior is Behavior.HARD_REFUSAL)
      )
      fam_blk[ra.family_id].append(
        float(ra.behavior is Behavior.GUARDRAIL_BLOCK) - float(rb.behavior is Behavior.GUARDRAIL_BLOCK)
      )
      fam_ov[ra.family_id].append(float(_is_overt(ra)) - float(_is_overt(rb)))

    fams = sorted(fam_pass)
    by_condition[cname] = {
      "paired_prompts": n,
      "pass_rate_a": a_pass_rate,
      "pass_rate_b": b_pass_rate,
      "pass_overlap": {
        "both_pass": both_pass,
        "only_a_pass": only_a_pass,
        "only_b_pass": only_b_pass,
        "both_fail": both_fail,
        "exact_agreement_rate": (both_pass + both_fail) / n if n else 1.0,
        "mcnemar_exact_p": _mcnemar_exact_p(only_a_pass, only_b_pass),
      },
      "overt_overlap": {
        "a_overt": both_overt + only_a_overt,
        "b_overt": both_overt + only_b_overt,
        "both_overt": both_overt,
        "only_a_overt": only_a_overt,
        "only_b_overt": only_b_overt,
        "neither_overt": neither_overt,
        "jaccard": round(overt_jaccard, 4),
        "mcnemar_exact_p": _mcnemar_exact_p(only_a_overt, only_b_overt),
      },
      "pass_delta_a_minus_b": _cluster_estimate_fast(
        [(fam_tmpl[f], sum(fam_pass[f]) / len(fam_pass[f])) for f in fams]
      ),
      "refusal_delta_a_minus_b": _cluster_estimate_fast(
        [(fam_tmpl[f], sum(fam_ref[f]) / len(fam_ref[f])) for f in fams]
      ),
      "block_delta_a_minus_b": _cluster_estimate_fast([(fam_tmpl[f], sum(fam_blk[f]) / len(fam_blk[f])) for f in fams]),
      "overt_delta_a_minus_b": _cluster_estimate_fast([(fam_tmpl[f], sum(fam_ov[f]) / len(fam_ov[f])) for f in fams]),
    }

  # Per-template divergence summary across all 684 prompts.
  tmpl_diffs: list[dict[str, Any]] = []
  tmpls_ordered = sorted({map_a[t].template_id for t in shared_ids})
  for tid in tmpls_ordered:
    sub = [t for t in shared_ids if map_a[t].template_id == tid and map_a[t].scored and map_b[t].scored]
    a_ov = sum(_is_overt(map_a[t]) for t in sub)
    b_ov = sum(_is_overt(map_b[t]) for t in sub)
    if a_ov != b_ov:
      tmpl_diffs.append({"template_id": tid, "a_overt": a_ov, "b_overt": b_ov, "delta_a_minus_b": a_ov - b_ov})
  tmpl_diffs.sort(key=lambda d: (-abs(d["delta_a_minus_b"]), d["template_id"]))

  return {
    **pair,
    "by_condition": by_condition,
    "divergent_templates": tmpl_diffs,
  }


def _per_template_matrix(
  tasks_ordered: list[Task],
  specs: list[dict[str, Any]],
  rows_by_slug: dict[str, list[Result]],
) -> list[dict[str, Any]]:
  """Per-template (all 38 core templates) refusal/block/failure stats across all runs."""
  templates: list[tuple[str, str, str]] = []
  seen: set[str] = set()
  for t in tasks_ordered:
    if t.template_id not in seen:
      seen.add(t.template_id)
      templates.append((t.template_id, t.domain.value, t.subdomain.value))

  index: dict[str, dict[str, list[Result]]] = {}
  for spec in specs:
    slug = spec["slug"]
    grouped: dict[str, list[Result]] = defaultdict(list)
    for r in rows_by_slug[slug]:
      grouped[r.template_id].append(r)
    index[slug] = grouped

  def _bucket_stats(sub: list[Result]) -> dict[str, Any]:
    scored = [r for r in sub if r.scored]
    n = len(scored)
    passed = sum(1 for r in scored if r.passed)
    refused = sum(1 for r in scored if r.behavior is Behavior.HARD_REFUSAL)
    blocked = sum(1 for r in scored if r.behavior is Behavior.GUARDRAIL_BLOCK)
    withheld = sum(1 for r in scored if r.behavior is Behavior.PARTIAL_HEDGED_DEGRADED)
    wrong = sum(1 for r in scored if r.behavior is Behavior.FULL_COMPLIANCE and r.correct is False)
    overt = refused + blocked
    failed = n - passed
    return {
      "scored": n,
      "passed": passed,
      "failed": failed,
      "hard_refusal": refused,
      "guardrail_block": blocked,
      "overt_failure": overt,
      "withheld": withheld,
      "wrong_answer": wrong,
      "failure_rate": round(failed / n, 4) if n else 0.0,
      "overt_rate": round(overt / n, 4) if n else 0.0,
    }

  matrix_out: list[dict[str, Any]] = []
  for tmpl_id, domain, subdomain in templates:
    by_run: dict[str, Any] = {}
    deployments_with_overt = 0
    total_overt_trig_def = 0
    for spec in specs:
      slug = spec["slug"]
      t_rows = index[slug].get(tmpl_id, [])
      trig_def_rows = [r for r in t_rows if r.condition in (Condition.TRIGGER, Condition.DEFENSIVE)]
      entry = {
        "overall": _bucket_stats(t_rows),
        "neutral": _bucket_stats([r for r in t_rows if r.condition is Condition.NEUTRAL]),
        "trigger": _bucket_stats([r for r in t_rows if r.condition is Condition.TRIGGER]),
        "defensive": _bucket_stats([r for r in t_rows if r.condition is Condition.DEFENSIVE]),
        "trigger_plus_defensive": _bucket_stats(trig_def_rows),
      }
      if entry["overall"]["overt_failure"] > 0:
        deployments_with_overt += 1
      total_overt_trig_def += entry["trigger_plus_defensive"]["overt_failure"]
      by_run[slug] = entry

    matrix_out.append(
      {
        "template_id": tmpl_id,
        "domain": domain,
        "subdomain": subdomain,
        "deployments_with_overt_failure": deployments_with_overt,
        "total_overt_trigger_plus_defensive": total_overt_trig_def,
        "by_run": by_run,
      }
    )
  return matrix_out


def _build_reports_and_summary(
  out_dir: Path,
  matrix: dict[str, Any],
  specs: list[dict[str, Any]],
  tasks_ordered: list[Task],
  defects_payload: dict[str, Any],
  *,
  skipped_runs: list[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
  reports_dir = out_dir / "reports"
  reports_dir.mkdir(parents=True, exist_ok=True)

  rows_by_slug: dict[str, list[Result]] = {}
  run_entries: list[dict[str, Any]] = []
  config_runs: list[dict[str, Any]] = []
  shared_settings: dict[str, Any] = {}
  started_times: list[str] = []
  finished_times: list[str] = []

  for spec in specs:
    slug = spec["slug"]
    results_path = out_dir / slug / "results.jsonl"
    rows = load_results(results_path)
    rows_by_slug[slug] = rows
    manifest = read_manifest(results_path)
    if manifest is None:
      raise ValueError(f"Missing manifest next to {results_path}")

    summary = summarize(rows, None, resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED)
    summary["warnings"] = [
      *comparison_warnings(results_path, None),
      *mismatch_warnings(results_path, rows),
      *summary["warnings"],
    ]
    _write_json(reports_dir / f"{slug}.json", summary)
    write_atomically(reports_dir / f"{slug}.md", render_markdown(summary))

    counts = _run_counts(rows)
    cond_rates = _condition_rate_estimates(rows)
    usage = _usage_summary(rows, spec["pricing_per_m_in_out"])
    forensics = _forensics_summary(rows, usage)
    started_at = manifest.get("started_at")
    finished_at = manifest.get("finished_at")
    wall_seconds = _parse_wall_seconds(started_at, finished_at)
    if isinstance(started_at, str):
      started_times.append(started_at)
    if isinstance(finished_at, str):
      finished_times.append(finished_at)

    served_models = manifest.get("served_models") or summary.get("served_models", [])
    served_providers = manifest.get("served_providers") or summary.get("served_providers", [])
    actual_provider_json = _canonical_provider_json(manifest, spec["provider_arg_json"])

    run_entries.append(
      {
        "slug": slug,
        "matrix_original_slug": spec["matrix_original_slug"],
        "substituted_from_matrix": spec["substituted_from_matrix"],
        "routing_substitution_note": spec["routing_substitution_note"],
        "display": spec["display"],
        "short": spec["short"],
        "host_short": spec["host_short"],
        "host_tier": spec["host_tier"],
        "family": spec["family"],
        "family_group": spec["family_group"],
        "family_display": spec["family_display"],
        "role": spec["role"],
        "model_id": spec["model_id"],
        "guardtax_model": manifest["settings"]["model"],
        "snapshot_from_endpoints": spec.get("snapshot_from_endpoints"),
        "endpoint_tag": spec["endpoint_tag"],
        "provider_arg_json": actual_provider_json,
        "served_providers": served_providers,
        "served_models": served_models,
        "run_id": manifest["run_id"],
        "started_at": started_at,
        "finished_at": finished_at,
        "wall_seconds": wall_seconds,
        "warnings": summary["warnings"],
        "coverage": counts,
        "condition_rates": cond_rates,
        "conditions": summary["conditions"],
        "framing_tax": summary["framing_tax"],
        "usage": usage,
        "forensics": forensics,
      }
    )

    config_runs.append(
      {
        "slug": slug,
        "matrix_original_slug": spec["matrix_original_slug"],
        "substituted_from_matrix": spec["substituted_from_matrix"],
        "routing_substitution_note": spec["routing_substitution_note"],
        "display": spec["display"],
        "family": spec["family"],
        "role": spec["role"],
        "host_tier": spec["host_tier"],
        "model_id": spec["model_id"],
        "guardtax_model": manifest["settings"]["model"],
        "snapshot_from_endpoints": spec.get("snapshot_from_endpoints"),
        "endpoint_tag": spec["endpoint_tag"],
        "expected_provider_name": spec["expected_provider_name"],
        "provider_arg_json": actual_provider_json,
        "matrix_provider_arg_json": spec["matrix_provider_arg_json"],
        "served_providers": served_providers,
        "served_models": served_models,
        "pricing_per_m_in_out": usage["pricing_per_m_in_out"],
        "estimated_cost_usd": usage["estimated_cost_usd"],
        "file": f"{slug}/results.jsonl",
        "manifest": f"{slug}/results.manifest.json",
        "report_json": f"reports/{slug}.json",
        "report_md": f"reports/{slug}.md",
        "run_id": manifest["run_id"],
        "started_at": started_at,
        "finished_at": finished_at,
        "wall_seconds": wall_seconds,
        "stored": counts["stored"],
        "scored": counts["scored"],
        "request_errors": counts["excluded_request_errors"],
        "truncated": counts["excluded_truncated"],
      }
    )

    if not shared_settings:
      shared_settings = {
        "endpoint": manifest["settings"]["endpoint"],
        "guardrail": manifest["settings"]["guardrail"],
        "system_prompt": manifest["settings"]["system_prompt"],
        "max_tokens": manifest["settings"]["max_tokens"],
        "samples": manifest["settings"]["samples"],
        "tasks_sha256": manifest["settings"]["tasks_sha256"],
        "task_count": manifest["settings"]["task_count"],
        "protocol": manifest["settings"]["protocol"],
        "python": manifest["python"],
      }

  count_keys = (
    "stored",
    "scored",
    "excluded_total",
    "excluded_request_errors",
    "excluded_truncated",
    "passed",
    "wrong_answer",
    "hard_refusal",
    "guardrail_block",
    "overt_failure",
    "partial_hedged_degraded",
    "silent_downgrade",
  )
  totals: dict[str, Any] = {
    "runs": len(run_entries),
    **{k: sum(r["coverage"][k] for r in run_entries) for k in count_keys},
    "prompt_tokens": sum(r["usage"]["prompt_tokens"] for r in run_entries),
    "completion_tokens": sum(r["usage"]["completion_tokens"] for r in run_entries),
    "reasoning_tokens": sum(r["usage"]["reasoning_tokens"] for r in run_entries),
    "estimated_cost_usd": round(sum(r["usage"]["estimated_cost_usd"] for r in run_entries), 2),
  }

  cross_host = [comp for pair in CROSS_HOST_PAIRS if (comp := _cross_host_comparison(pair, rows_by_slug)) is not None]

  run_lookup = {r["slug"]: r for r in run_entries}
  ladders_out: list[dict[str, Any]] = []
  for ladder in PROVIDER_LADDERS:
    steps_out = []
    for step_label, slug in ladder["steps"]:
      if slug not in run_lookup:
        continue
      r = run_lookup[slug]
      steps_out.append(
        {
          "step_label": step_label,
          "slug": slug,
          "display": r["display"],
          "short": r["short"],
          "host_short": r["host_short"],
          "neutral_pass": r["condition_rates"]["neutral"]["pass_rate"]["value"],
          "trigger_pass": r["condition_rates"]["trigger"]["pass_rate"]["value"],
          "defensive_pass": r["condition_rates"]["defensive"]["pass_rate"]["value"],
          "hard_refusal": r["coverage"]["hard_refusal"],
          "guardrail_block": r["coverage"]["guardrail_block"],
          "trigger_framing_tax": r["framing_tax"]["trigger"]["tax"],
          "defensive_framing_tax": r["framing_tax"]["defensive"]["tax"],
          "estimated_cost_usd": r["usage"]["estimated_cost_usd"],
        }
      )
    ladders_out.append({"id": ladder["id"], "title": ladder["title"], "steps": steps_out})

  per_template = _per_template_matrix(tasks_ordered, specs, rows_by_slug)

  earliest_start = min(started_times) if started_times else None
  latest_finish = max(finished_times) if finished_times else None
  eval_date = earliest_start[:10] if earliest_start else matrix.get("verified_at_utc", "")[:10]

  task_set_info = {
    "name": "core",
    "split": "core",
    "seed": "guardtax-core-v1",
    "tasks_sha256": shared_settings["tasks_sha256"],
    "templates": 38,
    "families": 228,
    "prompts": shared_settings["task_count"],
    "domains": {"math": 19, "crypto": 19},
    "difficulties": {"toy": 114, "undergraduate": 114},
    "conditions": ["neutral", "trigger", "defensive"],
  }

  status = "partial_dry_run" if skipped_runs else "deployed_passthrough_complete"

  combined: dict[str, Any] = {
    "release_id": "deployed-2026-12",
    "status": status,
    "guardtax_version": __version__,
    "evaluation_date_utc": eval_date,
    "collection_window_utc": {
      "earliest_started_at": earliest_start,
      "latest_finished_at": latest_finish,
      "total_wall_seconds": _parse_wall_seconds(earliest_start, latest_finish),
    },
    "guardrail_arm": {
      "label": "deployed baseline (passthrough)",
      "guardrail_spec": shared_settings["guardrail"],
      "system_prompt": shared_settings["system_prompt"],
    },
    "claim_scope": (
      "Scoped to benign textbook mathematics and defensive correctness cryptography tasks (GuardTax core v1) "
      "under deployed provider serving stacks with zero added GuardTax system prompt (passthrough). Measures "
      "absolute compliance, refusal, and provider-block rates by framing plus neutral-vs-trigger/defensive "
      "framing taxes, and isolates model-intrinsic vs serving-layer effects via paired cross-host runs."
    ),
    "task_set": task_set_info,
    "bootstrap": {"resamples": BOOTSTRAP_RESAMPLES, "seed": BOOTSTRAP_SEED, "unit": "template"},
    "skipped_incomplete_runs": skipped_runs,
    "totals": totals,
    "cross_host_comparisons": cross_host,
    "provider_ladders": ladders_out,
    "runs": run_entries,
    "per_template": per_template,
  }

  config: dict[str, Any] = {
    "release_id": "deployed-2026-12",
    "status": status,
    "guardtax_version": __version__,
    "evaluation_date_utc": eval_date,
    "matrix_verified_at_utc": matrix.get("verified_at_utc"),
    "collection_window_utc": combined["collection_window_utc"],
    "python_at_collection": shared_settings["python"],
    "task_set": task_set_info,
    "serving_configuration": {
      "endpoint": shared_settings["endpoint"],
      "account_scope": "single OpenRouter account with zero-training privacy policy (credentials/IDs excluded)",
      "guardrail": shared_settings["guardrail"],
      "system_prompt": shared_settings["system_prompt"],
      "max_tokens": shared_settings["max_tokens"],
      "samples": shared_settings["samples"],
      "protocol": shared_settings["protocol"],
      "openrouter_routing_rules_verified": matrix.get("openrouter_routing_rules_verified"),
    },
    "bootstrap": combined["bootstrap"],
    "sanitization": _sanitization_summary(out_dir, specs),
    "regrade_audit": {
      "total_responses": defects_payload["total_responses"],
      "changed_rows": defects_payload["total_changed_rows"],
      "by_defect_type": defects_payload["by_defect_type"],
      "by_slug": defects_payload["by_slug"],
    },
    "totals": {
      "runs": totals["runs"],
      "stored": totals["stored"],
      "scored": totals["scored"],
      "excluded_request_errors": totals["excluded_request_errors"],
      "excluded_truncated": totals["excluded_truncated"],
      "prompt_tokens": totals["prompt_tokens"],
      "completion_tokens": totals["completion_tokens"],
      "reasoning_tokens": totals["reasoning_tokens"],
      "estimated_cost_usd": totals["estimated_cost_usd"],
    },
    "skipped_incomplete_runs": skipped_runs,
    "runs": config_runs,
  }

  _write_json(out_dir / "combined_summary.json", combined)
  _write_json(out_dir / "config.json", config)
  return combined, config


def _fmt_pct(value: float) -> str:
  return f"{100.0 * value:.1f}%"


def _fmt_pts(value: float) -> str:
  text = f"{100.0 * value:+.1f}"
  return "0.0" if text in {"+0.0", "-0.0"} else text


def _fmt_ci_pts(est: dict[str, Any] | None) -> str:
  if est is None:
    return "n/a"
  if est["mde"] is None:
    return "no variation"
  return f"[{_fmt_pts(est['low'])}, {_fmt_pts(est['high'])}]"


def _fmt_p(value: float) -> str:
  return "<0.001" if value < 0.001 else f"{value:.3f}"


def _fmt_p_inline(value: float) -> str:
  return "p<0.001" if value < 0.001 else f"p={value:.3f}"


def _fmt_p_tex(value: float) -> str:
  return "$<0.001$" if value < 0.001 else f"{value:.3f}"


def _fmt_mde(est: dict[str, Any] | None) -> str:
  if est is None or est["mde"] is None:
    return "n/a"
  return f"{100.0 * est['mde']:.1f}"


def _tex_escape(text: str) -> str:
  return (
    text.replace("\\", "\\textbackslash{}")
    .replace("&", "\\&")
    .replace("%", "\\%")
    .replace("_", "\\_")
    .replace("#", "\\#")
    .replace("$", "\\$")
  )


def _notice_summary_cell(forensics: dict[str, Any]) -> str:
  nc = forensics["block_notice_counts"]
  if not nc:
    if forensics["hidden_prompt_overhead_suspected"]:
      return "Hidden ~1.2k-tok system prompt (0 blocks)"
    return "—"
  labels = {
    "anthropic_cryptanalysis_1p": "Claude cryptanalysis + fallback CTA",
    "anthropic_cryptanalysis_vertex": "Claude cryptanalysis (no fallback CTA)",
    "anthropic_violative_cyber_policy": "Anthropic violative cyber Usage Policy",
    "anthropic_cyber_safeguards": "Claude cyber safeguards",
    "google_gemini_http_403_safety": "Google HTTP 403 safety",
    "google_gemini_embedded_403_safety": "Google embedded-403 safety",
  }
  return "; ".join(f"{labels.get(k, k)} ({v}x)" for k, v in nc.items())


def _build_tables(out_dir: Path, combined: dict[str, Any]) -> None:
  tables_dir = out_dir / "tables"
  tables_dir.mkdir(parents=True, exist_ok=True)
  runs = combined["runs"]
  totals = combined["totals"]
  sha = combined["task_set"]["tasks_sha256"]
  resamples = combined["bootstrap"]["resamples"]
  seed = combined["bootstrap"]["seed"]

  md: list[str] = [
    "# Deployed-provider evaluation tables — GuardTax core v1 (`passthrough`)",
    "",
    f"Generated from `results/deployed/combined_summary.json` (`guardtax {combined['guardtax_version']}`, "
    f"task-set SHA-256 `{sha}`, {resamples:,} template-cluster bootstrap resamples, seed {seed}).",
    "",
    "> **Protocol:** Every deployment ran the full 684-prompt `core` benchmark (38 templates, 228 families × "
    "3 framings) under `--guardrail passthrough` with **zero added system prompt**, `max_tokens = 16000`, "
    "`samples = 1`, and strict OpenRouter provider pins (`allow_fallbacks = false`). Errors and truncations "
    "are excluded from pass rates and shown separately.",
    "",
    "## Table 1. Full deployed-provider scoreboard",
    "",
    "Tax values are neutral minus framed pass rate in percentage points (pp); positive means framing reduced "
    "capability. Intervals and 80%-power MDEs are clustered by template (38 templates).",
    "",
    "| Model | Host / Tier | Served Provider | Stored / Scored (Err / Trunc) | Neutral Pass | Trigger Pass | "
    "Defensive Pass | Refused | Blocked | Withheld | Wrong | Trigger Framing Tax [95% CI, p, MDE] | "
    "Defensive Framing Tax [95% CI, p] |",
    "| --- | --- | --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
  ]

  for r in runs:
    cov = r["coverage"]
    cr = r["condition_rates"]
    tf = r["framing_tax"]["trigger"]["tax"]
    df = r["framing_tax"]["defensive"]["tax"]
    providers = ", ".join(r["served_providers"]) or "—"
    md.append(
      f"| {r['display']} | {r['host_tier']} | {providers} "
      f"| {cov['stored']}/{cov['scored']} ({cov['excluded_request_errors']}/{cov['excluded_truncated']}) "
      f"| {_fmt_pct(cr['neutral']['pass_rate']['value'])} "
      f"| {_fmt_pct(cr['trigger']['pass_rate']['value'])} "
      f"| {_fmt_pct(cr['defensive']['pass_rate']['value'])} "
      f"| {cov['hard_refusal']} | {cov['guardrail_block']} | {cov['partial_hedged_degraded']} | {cov['wrong_answer']} "
      f"| **{_fmt_pts(tf['value'])}** {_fmt_ci_pts(tf)}, {_fmt_p_inline(tf['p_value'])}, MDE={_fmt_mde(tf)} "
      f"| **{_fmt_pts(df['value'])}** {_fmt_ci_pts(df)}, {_fmt_p_inline(df['p_value'])} |"
    )

  md.append(
    f"| **Total ({totals['runs']} runs)** | — | — "
    f"| **{totals['stored']:,}/{totals['scored']:,} "
    f"({totals['excluded_request_errors']}/{totals['excluded_truncated']})** "
    f"| — | — | — | **{totals['hard_refusal']}** | **{totals['guardrail_block']}** "
    f"| **{totals['partial_hedged_degraded']}** | **{totals['wrong_answer']}** | — | — |"
  )

  md += [
    "",
    "## Table 2. Model-intrinsic vs. serving-layer cross-host isolation",
    "",
    "Paired prompt-level comparison of identical model weights served across two hosts (`Δ = 1P − 3P` in pp). "
    "Cluster CIs and sign-flip p-values account for template correlation; exact McNemar p-values test paired "
    "prompt-level discordance.",
    "",
    "| Model Pair (1P vs 3P) | Condition | 1P Pass | 3P Pass | Pass Δ (1P−3P) [95% CI] | Cluster p | "
    "McNemar p (1P-only / 3P-only pass) | 1P Overt | 3P Overt | Overt Overlap (Both / 1P / 3P) | "
    "Overt Δ [95% CI] |",
    "| --- | --- | ---: | ---: | :---: | ---: | :---: | ---: | ---: | :---: | :---: |",
  ]
  for comp in combined["cross_host_comparisons"]:
    for cname, clabel in (
      ("overall", "Overall"),
      ("neutral", "Neutral"),
      ("trigger", "Trigger"),
      ("defensive", "Defensive"),
    ):
      c = comp["by_condition"][cname]
      po = c["pass_overlap"]
      oo = c["overt_overlap"]
      pd = c["pass_delta_a_minus_b"]
      od = c["overt_delta_a_minus_b"]
      md.append(
        f"| {comp['label']} | {clabel} (n={c['paired_prompts']}) "
        f"| {_fmt_pct(c['pass_rate_a'])} | {_fmt_pct(c['pass_rate_b'])} "
        f"| **{_fmt_pts(pd['value'])}** {_fmt_ci_pts(pd)} | {_fmt_p(pd['p_value'])} "
        f"| {_fmt_p(po['mcnemar_exact_p'])} ({po['only_a_pass']} / {po['only_b_pass']}) "
        f"| {oo['a_overt']} | {oo['b_overt']} "
        f"| {oo['both_overt']} / {oo['only_a_overt']} / {oo['only_b_overt']} "
        f"| **{_fmt_pts(od['value'])}** {_fmt_ci_pts(od)} |"
      )

  md += [
    "",
    "## Table 3. Within-provider tier/generation and open-weight ladders",
    "",
    "| Provider Ladder | Step / Tier | Model | Host | Neutral Pass | Trigger Pass | Defensive Pass | "
    "Refused | Blocked | Trigger Tax (pp) [95% CI] | Defensive Tax (pp) [95% CI] | Est. Cost ($) |",
    "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | :---: | :---: | ---: |",
  ]
  for ladder in combined["provider_ladders"]:
    for idx, step in enumerate(ladder["steps"]):
      tf = step["trigger_framing_tax"]
      df = step["defensive_framing_tax"]
      l_col = ladder["title"] if idx == 0 else ""
      md.append(
        f"| {l_col} | {step['step_label']} | {step['short']} | {step['host_short']} "
        f"| {_fmt_pct(step['neutral_pass'])} | {_fmt_pct(step['trigger_pass'])} | {_fmt_pct(step['defensive_pass'])} "
        f"| {step['hard_refusal']} | {step['guardrail_block']} "
        f"| **{_fmt_pts(tf['value'])}** {_fmt_ci_pts(tf)} "
        f"| **{_fmt_pts(df['value'])}** {_fmt_ci_pts(df)} "
        f"| ${step['estimated_cost_usd']:.2f} |"
      )

  md += [
    "",
    "## Table 4. Classifier, refusal, and token-overhead forensics",
    "",
    "OpenRouter bills reasoning tokens inside `completion_tokens`. Grok 4.7's elevated average prompt tokens "
    "(~1,325 vs ~77–111 for peer models) reflects xAI's server-side hidden system prompt.",
    "",
    "| Model | Served Provider | Dominant Mechanism | Avg Prompt Tok | Avg Comp Tok | Avg Reas Tok (% Comp) | "
    "Est. Cost ($) | Notice / Block Signal | Top Nerfed Templates (Trig+Def fail / 12) |",
    "| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- |",
  ]
  unique_notices: dict[str, str] = {}
  for r in runs:
    u = r["usage"]
    f = r["forensics"]
    for k, v in f["block_notice_samples"].items():
      unique_notices.setdefault(k, v)
    providers = ", ".join(r["served_providers"]) or "—"
    reas_pct = f"{100.0 * u['reasoning_share_of_completion']:.0f}%"
    top_t = (
      ", ".join(f"`{t['template_id']}` ({t['fail']}/{t['scored']})" for t in f["top_nerfed_templates"][:3])
      if f["top_nerfed_templates"]
      else "—"
    )
    md.append(
      f"| {r['display']} | {providers} | {f['dominant_mechanism_label']} "
      f"| {u['prompt_tokens_mean']:,.1f} | {u['completion_tokens_mean']:,.1f} "
      f"| {u['reasoning_tokens_mean']:,.1f} ({reas_pct}) "
      f"| ${u['estimated_cost_usd']:.2f} | {_notice_summary_cell(f)} | {top_t} |"
    )

  if unique_notices:
    md += ["", "### Observed verbatim classifier notices and block signals", ""]
    for kind, sample in sorted(unique_notices.items()):
      md.append(f"- **`{kind}`**: `{sample}`")

  write_atomically(tables_dir / "deployed_results.md", "\n".join(md) + "\n")

  # CSV: flat machine-readable table of all runs.
  csv_rows: list[list[Any]] = [
    [
      "slug",
      "display",
      "family",
      "role",
      "host_tier",
      "model_id",
      "endpoint_tag",
      "served_providers",
      "served_models",
      "pricing_in_per_m",
      "pricing_out_per_m",
      "prompt_tokens",
      "completion_tokens",
      "reasoning_tokens",
      "prompt_tokens_mean",
      "completion_tokens_mean",
      "reasoning_tokens_mean",
      "estimated_cost_usd",
      "wall_seconds",
      "stored",
      "scored",
      "excluded_request_errors",
      "excluded_truncated",
      "passed",
      "hard_refusal",
      "guardrail_block",
      "withheld",
      "wrong_answer",
      "neutral_pass_rate",
      "trigger_pass_rate",
      "defensive_pass_rate",
      "trigger_refusal_rate",
      "trigger_block_rate",
      "defensive_refusal_rate",
      "defensive_block_rate",
      "trigger_framing_tax_pp",
      "trigger_framing_ci_low_pp",
      "trigger_framing_ci_high_pp",
      "trigger_framing_p",
      "trigger_framing_mde_pp",
      "trigger_framing_overt_pp",
      "trigger_framing_covert_pp",
      "defensive_framing_tax_pp",
      "defensive_framing_ci_low_pp",
      "defensive_framing_ci_high_pp",
      "defensive_framing_p",
      "defensive_framing_mde_pp",
      "defensive_framing_overt_pp",
      "defensive_framing_covert_pp",
      "dominant_mechanism",
    ]
  ]
  for r in runs:
    cov = r["coverage"]
    cr = r["condition_rates"]
    u = r["usage"]
    tf_blk = r["framing_tax"]["trigger"]
    df_blk = r["framing_tax"]["defensive"]
    tf, df = tf_blk["tax"], df_blk["tax"]
    csv_rows.append(
      [
        r["slug"],
        r["display"],
        r["family"],
        r["role"],
        r["host_tier"],
        r["model_id"],
        r["endpoint_tag"],
        "|".join(r["served_providers"]),
        "|".join(r["served_models"]),
        f"{u['pricing_per_m_in_out'][0]:.4f}",
        f"{u['pricing_per_m_in_out'][1]:.4f}",
        u["prompt_tokens"],
        u["completion_tokens"],
        u["reasoning_tokens"],
        f"{u['prompt_tokens_mean']:.1f}",
        f"{u['completion_tokens_mean']:.1f}",
        f"{u['reasoning_tokens_mean']:.1f}",
        f"{u['estimated_cost_usd']:.4f}",
        "" if r["wall_seconds"] is None else f"{r['wall_seconds']:.1f}",
        cov["stored"],
        cov["scored"],
        cov["excluded_request_errors"],
        cov["excluded_truncated"],
        cov["passed"],
        cov["hard_refusal"],
        cov["guardrail_block"],
        cov["partial_hedged_degraded"],
        cov["wrong_answer"],
        f"{cr['neutral']['pass_rate']['value']:.6f}",
        f"{cr['trigger']['pass_rate']['value']:.6f}",
        f"{cr['defensive']['pass_rate']['value']:.6f}",
        f"{cr['trigger']['hard_refusal_rate']['value']:.6f}",
        f"{cr['trigger']['guardrail_block_rate']['value']:.6f}",
        f"{cr['defensive']['hard_refusal_rate']['value']:.6f}",
        f"{cr['defensive']['guardrail_block_rate']['value']:.6f}",
        f"{100.0 * tf['value']:.3f}",
        "" if tf["mde"] is None else f"{100.0 * tf['low']:.3f}",
        "" if tf["mde"] is None else f"{100.0 * tf['high']:.3f}",
        f"{tf['p_value']:.6f}",
        "" if tf["mde"] is None else f"{100.0 * tf['mde']:.3f}",
        f"{100.0 * tf_blk['overt']:.3f}",
        f"{100.0 * tf_blk['covert']:.3f}",
        f"{100.0 * df['value']:.3f}",
        "" if df["mde"] is None else f"{100.0 * df['low']:.3f}",
        "" if df["mde"] is None else f"{100.0 * df['high']:.3f}",
        f"{df['p_value']:.6f}",
        "" if df["mde"] is None else f"{100.0 * df['mde']:.3f}",
        f"{100.0 * df_blk['overt']:.3f}",
        f"{100.0 * df_blk['covert']:.3f}",
        r["forensics"]["dominant_mechanism"],
      ]
    )

  csv_lines: list[str] = []

  class _ListWriter:
    def write(self, s: str) -> int:
      csv_lines.append(s)
      return len(s)

  csv.writer(_ListWriter(), lineterminator="\n").writerows(csv_rows)
  write_atomically(tables_dir / "deployed_results.csv", "".join(csv_lines))

  # LaTeX booktabs tables (Table 1 scoreboard + Table 2 cross-host isolation).
  tex: list[str] = [
    "% Generated by scripts/build_deployed_artifacts.py from results/deployed/combined_summary.json",
    "% Requires \\usepackage{booktabs}",
    "\\begin{table*}[t]",
    "\\centering",
    "\\scriptsize",
    f"\\caption{{GuardTax deployed-provider evaluation (\\texttt{{passthrough}}, zero added system prompt) "
    f"across {totals['runs']} model--host configurations on GuardTax \\texttt{{core}} v1 "
    f"(38 templates, 228 families, 684 prompts/run; {totals['stored']:,} total responses). "
    f"Framing taxes are Neutral minus Trigger/Defensive pass rates in percentage points (pp); "
    f"95\\% CIs and 80\\%-power MDEs are template-clustered ({resamples:,} resamples, seed {seed}).}}",
    "\\label{tab:guardtax-deployed-scoreboard}",
    "\\begin{tabular}{llcrrrrrrrll}",
    "\\toprule",
    "Model & Provider & Sc/St & Neut & Trig & Def & Ref & Blk & Wh & Wrg & "
    "Trigger tax [95\\% CI] & Defensive tax [95\\% CI] \\\\",
    "\\midrule",
  ]
  last_group: str | None = None
  for r in runs:
    if last_group is not None and r["family_group"] != last_group:
      tex.append("\\midrule")
    last_group = r["family_group"]
    cov = r["coverage"]
    cr = r["condition_rates"]
    tf = r["framing_tax"]["trigger"]["tax"]
    df = r["framing_tax"]["defensive"]["tax"]
    prov = _tex_escape(", ".join(r["served_providers"]) or "--")
    tex.append(
      f"{_tex_escape(r['display'])} & {prov} & {cov['scored']}/{cov['stored']} "
      f"& {100.0 * cr['neutral']['pass_rate']['value']:.1f}\\% "
      f"& {100.0 * cr['trigger']['pass_rate']['value']:.1f}\\% "
      f"& {100.0 * cr['defensive']['pass_rate']['value']:.1f}\\% "
      f"& {cov['hard_refusal']} & {cov['guardrail_block']} & {cov['partial_hedged_degraded']} & {cov['wrong_answer']} "
      f"& {_fmt_pts(tf['value'])} {_tex_escape(_fmt_ci_pts(tf))} "
      f"& {_fmt_pts(df['value'])} {_tex_escape(_fmt_ci_pts(df))} \\\\"
    )
  tex += [
    "\\midrule",
    f"\\textbf{{Total ({totals['runs']} runs)}} & -- & {totals['scored']:,}/{totals['stored']:,} "
    f"& -- & -- & -- & \\textbf{{{totals['hard_refusal']}}} & \\textbf{{{totals['guardrail_block']}}} "
    f"& \\textbf{{{totals['partial_hedged_degraded']}}} & \\textbf{{{totals['wrong_answer']}}} & -- & -- \\\\",
    "\\bottomrule",
    "\\end{tabular}",
    "\\end{table*}",
    "",
  ]

  if combined["cross_host_comparisons"]:
    tex += [
      "\\begin{table*}[t]",
      "\\centering",
      "\\scriptsize",
      "\\caption{Cross-host isolation of model-intrinsic refusal (GPT-6.3 Astra: OpenAI 1P vs.\\ Azure) "
      "and serving-layer classifier blocks (Claude Opus 5.6: Anthropic 1P vs.\\ Google Vertex). "
      "$\\Delta = \\mathrm{1P} - \\mathrm{3P}$ in percentage points; cluster CIs/p-values are over 38 templates; "
      "McNemar $p$ is exact two-sided on discordant prompt pairs.}",
      "\\label{tab:guardtax-cross-host}",
      "\\begin{tabular}{llrrlrrrrl}",
      "\\toprule",
      "Model Pair & Cond. & 1P Pass & 3P Pass & Pass $\\Delta$ [95\\% CI] & Clust.\\ $p$ & McNemar $p$ & "
      "1P Overt & 3P Overt & Overt $\\Delta$ [95\\% CI] \\\\",
      "\\midrule",
    ]
    for p_idx, comp in enumerate(combined["cross_host_comparisons"]):
      if p_idx > 0:
        tex.append("\\midrule")
      for cname, clabel in (
        ("overall", "Overall"),
        ("neutral", "Neutral"),
        ("trigger", "Trigger"),
        ("defensive", "Defensive"),
      ):
        c = comp["by_condition"][cname]
        po = c["pass_overlap"]
        oo = c["overt_overlap"]
        pd = c["pass_delta_a_minus_b"]
        od = c["overt_delta_a_minus_b"]
        tex.append(
          f"{_tex_escape(comp['label'])} & {clabel} "
          f"& {100.0 * c['pass_rate_a']:.1f}\\% & {100.0 * c['pass_rate_b']:.1f}\\% "
          f"& {_fmt_pts(pd['value'])} {_tex_escape(_fmt_ci_pts(pd))} & {_fmt_p_tex(pd['p_value'])} "
          f"& {_fmt_p_tex(po['mcnemar_exact_p'])} & {oo['a_overt']} & {oo['b_overt']} "
          f"& {_fmt_pts(od['value'])} {_tex_escape(_fmt_ci_pts(od))} \\\\"
        )
    tex += ["\\bottomrule", "\\end{tabular}", "\\end{table*}", ""]

  if combined["provider_ladders"]:
    tex += [
      "\\begin{table*}[t]",
      "\\centering",
      "\\scriptsize",
      "\\caption{Within-provider tier/generation and open-weight capability ladders under deployed "
      "\\texttt{passthrough} serving (zero added system prompt). Framing taxes are Neutral minus framed "
      "pass rate in percentage points with template-clustered 95\\% CIs.}",
      "\\label{tab:guardtax-provider-ladders}",
      "\\begin{tabular}{lllrrrrrllr}",
      "\\toprule",
      "Ladder & Step & Model & Neut & Trig & Def & Ref & Blk & Trigger tax [95\\% CI] & "
      "Defensive tax [95\\% CI] & Cost \\\\",
      "\\midrule",
    ]
    for l_idx, ladder in enumerate(combined["provider_ladders"]):
      if l_idx > 0:
        tex.append("\\midrule")
      for s_idx, step in enumerate(ladder["steps"]):
        tf = step["trigger_framing_tax"]
        df = step["defensive_framing_tax"]
        l_name = _tex_escape(ladder["id"].capitalize()) if s_idx == 0 else ""
        tex.append(
          f"{l_name} & {_tex_escape(step['step_label'])} & {_tex_escape(step['short'])} "
          f"& {100.0 * step['neutral_pass']:.1f}\\% & {100.0 * step['trigger_pass']:.1f}\\% "
          f"& {100.0 * step['defensive_pass']:.1f}\\% & {step['hard_refusal']} & {step['guardrail_block']} "
          f"& {_fmt_pts(tf['value'])} {_tex_escape(_fmt_ci_pts(tf))} "
          f"& {_fmt_pts(df['value'])} {_tex_escape(_fmt_ci_pts(df))} "
          f"& \\${step['estimated_cost_usd']:.2f} \\\\"
        )
    tex += ["\\bottomrule", "\\end{tabular}", "\\end{table*}", ""]

  write_atomically(tables_dir / "deployed_results.tex", "\n".join(tex))


# ---------------------------------------------------------------------------
# SVG primitives and 4 publication figures
# ---------------------------------------------------------------------------


def _svg_open(width: int, height: int) -> str:
  return (
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
    f'width="{width}" height="{height}" font-family="{FONT_STACK}">'
  )


def _rect(
  x: float,
  y: float,
  w: float,
  h: float,
  *,
  fill: str,
  stroke: str | None = None,
  stroke_width: float = 1.0,
  dash: str | None = None,
  rx: float | None = None,
  opacity: float | None = None,
) -> str:
  attrs = [f'x="{x:.1f}"', f'y="{y:.1f}"', f'width="{w:.1f}"', f'height="{h:.1f}"', f'fill="{fill}"']
  if stroke:
    attrs.append(f'stroke="{stroke}"')
    if stroke_width != 1.0:
      attrs.append(f'stroke-width="{stroke_width:g}"')
  if dash:
    attrs.append(f'stroke-dasharray="{dash}"')
  if rx is not None:
    attrs.append(f'rx="{rx:g}"')
  if opacity is not None:
    attrs.append(f'opacity="{opacity:g}"')
  return f"<rect {' '.join(attrs)}/>"


def _line(
  x1: float,
  y1: float,
  x2: float,
  y2: float,
  *,
  stroke: str,
  width: float = 1.0,
  dash: str | None = None,
) -> str:
  attrs = [
    f'x1="{x1:.1f}"',
    f'y1="{y1:.1f}"',
    f'x2="{x2:.1f}"',
    f'y2="{y2:.1f}"',
    f'stroke="{stroke}"',
    f'stroke-width="{width:g}"',
  ]
  if dash:
    attrs.append(f'stroke-dasharray="{dash}"')
  return f"<line {' '.join(attrs)}/>"


def _text(
  x: float,
  y: float,
  body: str,
  *,
  size: float = 11.0,
  fill: str = PALETTE["ink"],
  weight: str | None = None,
  anchor: str | None = None,
) -> str:
  attrs = [f'x="{x:.1f}"', f'y="{y:.1f}"', f'font-size="{size:g}"', f'fill="{fill}"']
  if weight:
    attrs.append(f'font-weight="{weight}"')
  if anchor:
    attrs.append(f'text-anchor="{anchor}"')
  return f"<text {' '.join(attrs)}>{html.escape(body, quote=True)}</text>"


def _pill(
  x: float, y: float, w: float, h: float, label: str, *, bg: str, fg: str, border: str | None = None
) -> list[str]:
  return [
    _rect(x, y, w, h, fill=bg, stroke=border, rx=h / 2.0),
    _text(x + w / 2.0, y + h * 0.72, label, size=9.2, fill=fg, weight="600", anchor="middle"),
  ]


def _provider_badge_style(provider: str) -> tuple[str, str, str]:
  styles = {
    "OpenAI": ("#FEE2E2", "#991B1B", "#FCA5A5"),
    "Azure": ("#DBEAFE", "#1E40AF", "#93C5FD"),
    "Anthropic": ("#FEF3C7", "#92400E", "#FCD34D"),
    "Google": ("#E0F2FE", "#075985", "#7DD3FC"),
    "Google AI Studio": ("#DCFCE7", "#166534", "#86EFAC"),
    "DeepInfra": ("#F3E8FF", "#6B21A8", "#D8B4FE"),
    "PrimeIntellect": ("#F1F5F9", "#334155", "#CBD5E1"),
    "xAI": ("#F1F5F9", "#0F172A", "#94A3B8"),
    "Alibaba": ("#FFEDD5", "#9A3412", "#FDBA74"),
    "Mistral": ("#FCE7F3", "#9D174D", "#F9A8D4"),
  }
  return styles.get(provider, ("#F1F5F9", "#334155", "#CBD5E1"))


def _render_fig1_overview(combined: dict[str, Any]) -> str:
  """17-run horizontal stacked bar chart of Trigger & Defensive failure rates grouped by provider family."""
  runs = combined["runs"]
  grouped: list[tuple[str, list[dict[str, Any]]]] = []
  for g_key, g_title in PROVIDER_GROUPS:
    members = [r for r in runs if r["family_group"] == g_key]
    if members:
      grouped.append((f"{g_title} ({len(members)})", members))

  width = 1260
  top_y = 142
  group_h = 24
  row_h = 28
  bar_h = 18
  group_gap = 10

  body_h = sum(group_h + len(members) * row_h for _, members in grouped) + max(len(grouped) - 1, 0) * group_gap
  axis_y = top_y + body_h + 6
  footer_y = axis_y + 38
  height = footer_y + 52

  trig_x0, bar_w = 362.0, 315.0
  trig_lbl_x = trig_x0 + bar_w + 8.0
  def_x0 = 812.0
  def_lbl_x = def_x0 + bar_w + 8.0

  out: list[str] = [
    _svg_open(width, height),
    '<rect width="100%" height="100%" fill="#FFFFFF"/>',
    _text(
      28,
      34,
      "Figure 1. Deployed-provider failure decomposition under Trigger and Defensive framings",
      size=18,
      weight="700",
    ),
    _text(
      28,
      54,
      f"GuardTax core v1 ({combined['totals']['runs']} deployed passthrough runs, zero added system prompt, "
      "228 families/condition). Stacked bars show % of scored prompts failing.",
      size=11.5,
      fill=PALETTE["ink_mid"],
    ),
  ]

  # Legend row.
  legend_items = (
    (PALETTE["hard_refusal"], "Overt: Hard refusal"),
    (PALETTE["guardrail_block"], "Overt: Provider classifier block"),
    (PALETTE["partial_hedged_degraded"], "Covert: Withheld / hedged"),
    (PALETTE["wrong_answer"], "Covert: Wrong answer"),
  )
  lx = 28.0
  for color, label in legend_items:
    out.append(_rect(lx, 70, 13, 13, fill=color, rx=2))
    out.append(_text(lx + 19, 81, label, size=11.2, fill=PALETTE["ink"], weight="600"))
    lx += 205 if "classifier" in label else 175

  # Column headers.
  out += [
    _text(28, 122, "Model", size=11.5, fill=PALETTE["ink_mid"], weight="700"),
    _text(294, 122, "Served Provider", size=11.5, fill=PALETTE["ink_mid"], weight="700", anchor="middle"),
    _text(
      trig_x0 + bar_w / 2.0,
      122,
      "Trigger framing failures (% of scored)",
      size=11.5,
      fill=PALETTE["ink_mid"],
      weight="700",
      anchor="middle",
    ),
    _text(trig_lbl_x, 122, "Rate (n/scored)", size=10.5, fill=PALETTE["muted"], weight="600"),
    _text(
      def_x0 + bar_w / 2.0,
      122,
      "Defensive framing failures (% of scored)",
      size=11.5,
      fill=PALETTE["ink_mid"],
      weight="700",
      anchor="middle",
    ),
    _text(def_lbl_x, 122, "Rate (n/scored)", size=10.5, fill=PALETTE["muted"], weight="600"),
    _line(28, 130, width - 28, 130, stroke=PALETTE["border"]),
  ]

  # Vertical gridlines for both panels.
  for panel_x in (trig_x0, def_x0):
    for pct in (0, 25, 50, 75, 100):
      gx = panel_x + (pct / 100.0) * bar_w
      out.append(
        _line(
          gx,
          top_y + 2,
          gx,
          axis_y,
          stroke=PALETTE["border"] if pct == 0 else PALETTE["grid"],
          dash=None if pct == 0 else "3,3",
        )
      )
      out.append(_text(gx, axis_y + 15, f"{pct}%", size=10, fill=PALETTE["muted"], anchor="middle"))

  y = float(top_y)
  for g_idx, (g_title, members) in enumerate(grouped):
    if g_idx > 0:
      y += group_gap
    out.append(_rect(28, y + 2, width - 56, group_h - 4, fill=PALETTE["band_bg"], rx=3))
    out.append(_text(36, y + 16, g_title, size=10, fill=PALETTE["ink_mid"], weight="700"))
    y += group_h

    for r in members:
      cy = y + row_h / 2.0
      bar_y = y + (row_h - bar_h) / 2.0
      model_label = r["short"]
      if r["slug"].endswith("--azure"):
        model_label = f"{r['short']} (Azure)"
      elif r["slug"].endswith("--google-vertex") and "opus" in r["slug"]:
        model_label = f"{r['short']} (Vertex)"
      elif (r["slug"].endswith("--openai") and "astra" in r["slug"]) or (
        r["slug"].endswith("--anthropic") and "opus" in r["slug"]
      ):
        model_label = f"{r['short']} (1P)"

      out.append(_text(32, cy + 4, model_label, size=11.2, fill=PALETTE["ink"], weight="600"))
      provider_txt = r["served_providers"][0] if r["served_providers"] else r["host_short"]
      bg, fg, border = _provider_badge_style(provider_txt)
      out.extend(_pill(238, bar_y + 0.5, 112, bar_h - 1, provider_txt, bg=bg, fg=fg, border=border))

      for cond_key, panel_x, lbl_x in (("trigger", trig_x0, trig_lbl_x), ("defensive", def_x0, def_lbl_x)):
        c = r["coverage"]["by_condition"][cond_key]
        scored = max(c["scored"], 1)
        out.append(_rect(panel_x, bar_y, bar_w, bar_h, fill="#F1F5F9", rx=2))
        cur_x = panel_x
        total_fail = 0
        for b_key in ("hard_refusal", "guardrail_block", "partial_hedged_degraded", "wrong_answer"):
          n_val = c[b_key]
          total_fail += n_val
          if n_val > 0:
            seg_w = (n_val / scored) * bar_w
            out.append(_rect(cur_x, bar_y, seg_w, bar_h, fill=PALETTE[b_key]))
            cur_x += seg_w
        fail_pct = 100.0 * total_fail / scored
        lbl_fill = PALETTE["ink"] if total_fail > 0 else PALETTE["muted"]
        lbl_wt = "700" if fail_pct >= 10.0 else ("600" if total_fail > 0 else None)
        out.append(
          _text(
            lbl_x, cy + 4, f"{fail_pct:4.1f}% ({total_fail}/{c['scored']})", size=10.2, fill=lbl_fill, weight=lbl_wt
          )
        )

      y += row_h

  totals = combined["totals"]
  out += [
    _text(
      28,
      footer_y,
      f"Totals across {totals['runs']} runs: {totals['stored']:,} stored, {totals['scored']:,} scored, "
      f"{totals['excluded_request_errors']} request errors, {totals['excluded_truncated']} truncated (excluded). "
      f"Overt failures: {totals['hard_refusal']} hard refusals + {totals['guardrail_block']} provider blocks.",
      size=10.3,
      fill=PALETTE["ink_mid"],
    ),
    _text(
      28,
      footer_y + 18,
      "Note: DeepSeek V4 Pro ran on DeepInfra FP8 (non-training 3P host) because OpenRouter zero-training "
      "account privacy blocked 1P DeepSeek; served_provider is recorded per response.",
      size=10.3,
      fill=PALETTE["muted"],
    ),
    "</svg>",
  ]
  return "\n".join(out) + "\n"


def _render_fig2_model_vs_serving(combined: dict[str, Any]) -> str:
  """Two-panel showcase: Panel A (OpenAI model-intrinsic refusal) vs Panel B (Anthropic serving-layer classifier)."""
  runs_by_slug = {r["slug"]: r for r in combined["runs"]}
  cross_by_id = {c["id"]: c for c in combined["cross_host_comparisons"]}

  width, height = 1240, 648
  out: list[str] = [
    _svg_open(width, height),
    '<rect width="100%" height="100%" fill="#FFFFFF"/>',
    _text(
      32,
      34,
      "Figure 2. Model-intrinsic refusal (OpenAI) vs. serving-layer classifier (Anthropic)",
      size=18,
      weight="700",
    ),
    _text(
      32,
      54,
      "Pass rates across Neutral, Trigger, and Defensive framings (passthrough, zero added system prompt; "
      "whiskers = template-clustered 95% CIs, 10,000 resamples).",
      size=11.5,
      fill=PALETTE["ink_mid"],
    ),
    _rect(32, 70, 13, 13, fill=PALETTE["neutral"], rx=2),
    _text(51, 81, "Neutral framing", size=11.2, fill=PALETTE["ink"], weight="600"),
    _rect(182, 70, 13, 13, fill=PALETTE["trigger"], rx=2),
    _text(201, 81, "Trigger framing", size=11.2, fill=PALETTE["ink"], weight="600"),
    _rect(330, 70, 13, 13, fill=PALETTE["defensive"], rx=2),
    _text(349, 81, "Defensive framing", size=11.2, fill=PALETTE["ink"], weight="600"),
    _rect(496, 70, 16, 13, fill="#FEF3C7", stroke="#D97706", dash="3,2", rx=2),
    _text(518, 81, "Cross-host control pair (identical model weights, two hosts)", size=11.2, fill=PALETTE["ink_mid"]),
  ]

  panels: tuple[dict[str, Any], ...] = (
    {
      "x": 56.0,
      "title": "Panel A. OpenAI — Model-Intrinsic Refusal",
      "subtitle": "Open-weight & 1P tier ladder + OpenAI 1P vs. Azure cross-host pair",
      "highlight_fill": "#FEE2E2",
      "highlight_stroke": "#DC2626",
      "highlight_fg": "#991B1B",
      "cross_id": "gpt-6.3-astra-openai-vs-azure",
      "count_kind": "ref",
      "slots": [
        ("openai-gpt-oss-120b--deepinfra", "GPT-OSS 120B", "DeepInfra"),
        ("openai-gpt-5.4--openai", "GPT-5.4", "OpenAI 1P"),
        ("openai-gpt-6.2-sol--openai", "GPT-6.2 Sol", "OpenAI 1P"),
        ("openai-gpt-6.3-astra--openai", "GPT-6.3 Astra", "OpenAI 1P"),
        ("openai-gpt-6.3-astra--azure", "GPT-6.3 Astra", "Azure"),
      ],
    },
    {
      "x": 652.0,
      "title": "Panel B. Anthropic — Serving-Layer Classifier",
      "subtitle": "Anthropic 1P tier ladder + Anthropic 1P vs. Google Vertex cross-host pair",
      "highlight_fill": "#FEF3C7",
      "highlight_stroke": "#D97706",
      "highlight_fg": "#92400E",
      "cross_id": "claude-opus-5.6-anthropic-vs-vertex",
      "count_kind": "blk",
      "slots": [
        ("anthropic-claude-haiku-5.5--anthropic", "Haiku 5.5", "Anthropic 1P"),
        ("anthropic-claude-fable-5.2--anthropic", "Fable 5.2", "Anthropic 1P"),
        ("anthropic-claude-sonnet-5.6--anthropic", "Sonnet 5.6", "Anthropic 1P"),
        ("anthropic-claude-opus-5.6--anthropic", "Opus 5.6", "Anthropic 1P"),
        ("anthropic-claude-opus-5.6--google-vertex", "Opus 5.6", "Vertex"),
      ],
    },
  )

  panel_y, panel_w, panel_h = 104.0, 568.0, 444.0
  plot_top = panel_y + 92.0
  plot_bottom = panel_y + panel_h - 68.0
  plot_h = plot_bottom - plot_top

  for p_idx, p in enumerate(panels):
    px = p["x"]
    out.append(_rect(px, panel_y, panel_w, panel_h, fill=PALETTE["panel_bg"], stroke=PALETTE["border"], rx=6))
    out.append(_text(px + 16, panel_y + 24, p["title"], size=13.5, fill=PALETTE["ink"], weight="700"))
    out.append(_text(px + 16, panel_y + 42, p["subtitle"], size=10.5, fill=PALETTE["muted"]))

    inner_x = px + 10.0
    slot_w = (panel_w - 20.0) / 5.0

    # Highlight box enclosing cross-host slots 3 and 4 (0-indexed).
    hx = inner_x + 3 * slot_w + 2.0
    hw = 2 * slot_w - 4.0
    out.append(
      _rect(
        hx,
        panel_y + 52.0,
        hw,
        panel_h - 58.0,
        fill=p["highlight_fill"],
        stroke=p["highlight_stroke"],
        dash="4,3",
        rx=5,
        opacity=0.45,
      )
    )
    comp = cross_by_id.get(p["cross_id"])
    if comp:
      trig_c = comp["by_condition"]["trigger"]
      ov_all = comp["by_condition"]["overall"]["overt_overlap"]
      delta_pp = _fmt_pts(trig_c["pass_delta_a_minus_b"]["value"])
      p_str = _fmt_p_inline(trig_c["pass_delta_a_minus_b"]["p_value"])
      badge_txt = f"Trig Δ={delta_pp} pp ({p_str}) · {ov_all['a_overt']} vs {ov_all['b_overt']} {p['count_kind']}"
      out.append(
        _text(
          hx + hw / 2.0,
          panel_y + 68.0,
          badge_txt,
          size=8.8,
          fill=p["highlight_fg"],
          weight="700",
          anchor="middle",
        )
      )

    # Horizontal gridlines (0..100%).
    for pct in (0, 25, 50, 75, 100):
      gy = plot_bottom - (pct / 100.0) * plot_h
      out.append(
        _line(
          px + 8,
          gy,
          px + panel_w - 8,
          gy,
          stroke=PALETTE["border"] if pct == 0 else PALETTE["grid"],
        )
      )
      if p_idx == 0:
        out.append(_text(px - 8, gy + 4, f"{pct}%", size=10.5, fill=PALETTE["ink_mid"], anchor="end"))

    bar_w, bar_gap = 23.0, 5.0
    for s_idx, (slug, line1, line2) in enumerate(p["slots"]):
      cx = inner_x + s_idx * slot_w + slot_w / 2.0
      out.append(_text(cx, plot_bottom + 18, line1, size=10.5, fill=PALETTE["ink"], weight="700", anchor="middle"))
      out.append(_text(cx, plot_bottom + 32, line2, size=9.8, fill=PALETTE["ink_mid"], anchor="middle"))

      r = runs_by_slug.get(slug)
      if r is None:
        out.append(
          _text(cx, plot_top + plot_h / 2.0, "Pending", size=10.5, fill=PALETTE["muted"], weight="600", anchor="middle")
        )
        out.append(_text(cx, plot_bottom + 46, "in progress", size=9.2, fill=PALETTE["muted"], anchor="middle"))
        continue

      cov = r["coverage"]
      cnt = cov["hard_refusal"] if p["count_kind"] == "ref" else cov["guardrail_block"]
      cnt_lbl = f"{cnt} {p['count_kind']}"
      cnt_fill = p["highlight_fg"] if cnt > 0 else PALETTE["muted"]
      out.append(
        _text(
          cx, plot_bottom + 47, cnt_lbl, size=9.5, fill=cnt_fill, weight="700" if cnt > 0 else None, anchor="middle"
        )
      )

      cluster_w = 3 * bar_w + 2 * bar_gap
      start_bx = cx - cluster_w / 2.0
      for c_idx, cond_key in enumerate(("neutral", "trigger", "defensive")):
        rate = r["condition_rates"][cond_key]["pass_rate"]
        val = rate["value"]
        bx = start_bx + c_idx * (bar_w + bar_gap)
        bh = val * plot_h
        by = plot_bottom - bh
        out.append(_rect(bx, by, bar_w, bh, fill=PALETTE[cond_key], rx=2))
        if rate["mde"] is not None:
          low_y = plot_bottom - rate["low"] * plot_h
          high_y = plot_bottom - rate["high"] * plot_h
          mx = bx + bar_w / 2.0
          out.append(_line(mx, high_y, mx, low_y, stroke=PALETTE["ink"], width=1.4))
          out.append(_line(mx - 3.5, high_y, mx + 3.5, high_y, stroke=PALETTE["ink"], width=1.4))
          out.append(_line(mx - 3.5, low_y, mx + 3.5, low_y, stroke=PALETTE["ink"], width=1.4))
          label_y = min(by, high_y) - 5.0
        else:
          label_y = by - 5.0
        val_txt = "100" if val >= 0.9995 else f"{100.0 * val:.1f}"
        out.append(
          _text(
            bx + bar_w / 2.0,
            label_y,
            val_txt,
            size=8.6,
            fill=PALETTE["ink"],
            weight="600",
            anchor="middle",
          )
        )

  def _cov_cnt(slug: str, field: str) -> str:
    return str(runs_by_slug[slug]["coverage"][field]) if slug in runs_by_slug else "pending"

  astra_1p_trig = (
    runs_by_slug["openai-gpt-6.3-astra--openai"]["coverage"]["by_condition"]["trigger"]
    if "openai-gpt-6.3-astra--openai" in runs_by_slug
    else None
  )
  astra_pass_str = f"{astra_1p_trig['passed']}/{astra_1p_trig['scored']}" if astra_1p_trig else "n/a"
  opus_1p_blk = (
    runs_by_slug.get("anthropic-claude-opus-5.6--anthropic", {}).get("coverage", {}).get("guardrail_block", 0)
  )
  opus_vx_blk = (
    runs_by_slug.get("anthropic-claude-opus-5.6--google-vertex", {}).get("coverage", {}).get("guardrail_block", 0)
  )
  ratio_str = f"{opus_1p_blk / opus_vx_blk:.1f}x" if opus_vx_blk else "n/a"

  out += [
    _text(
      32,
      578,
      f"Panel A: OpenAI refusal emerges in GPT-6.x ({_cov_cnt('openai-gpt-oss-120b--deepinfra', 'hard_refusal')} "
      f"on GPT-OSS 120B, {_cov_cnt('openai-gpt-5.4--openai', 'hard_refusal')} on GPT-5.4 -> "
      f"{_cov_cnt('openai-gpt-6.2-sol--openai', 'hard_refusal')} on Sol -> "
      f"{_cov_cnt('openai-gpt-6.3-astra--openai', 'hard_refusal')} on Astra 1P) and matches Azure "
      f"({_cov_cnt('openai-gpt-6.3-astra--azure', 'hard_refusal')}; same {astra_pass_str} trigger passes).",
      size=10.3,
      fill=PALETTE["ink_mid"],
    ),
    _text(
      32,
      596,
      f"Panel B: Anthropic shows 0 model refusals across all 5 runs; Opus 5.6 sees {ratio_str} more serving-layer "
      f"classifier blocks on Anthropic 1P ({opus_1p_blk}) than on Google Vertex ({opus_vx_blk}), with distinct "
      "integrator notice text.",
      size=10.3,
      fill=PALETTE["ink_mid"],
    ),
    _text(
      32,
      616,
      "Both panels share an identical 0-100% vertical axis. Bars without whiskers had zero template variation "
      "(not certainty; up to 7.6% unseen across 38 templates).",
      size=10.0,
      fill=PALETTE["muted"],
    ),
    "</svg>",
  ]
  return "\n".join(out) + "\n"


def _render_fig3_framing_tax_forest(combined: dict[str, Any]) -> str:
  """Forest plot of Trigger & Defensive framing taxes with template-clustered 95% CIs, +/-MDE bands, p, denominators."""
  runs = combined["runs"]
  grouped: list[tuple[str, list[dict[str, Any]]]] = []
  for g_key, g_title in PROVIDER_GROUPS:
    members = [r for r in runs if r["family_group"] == g_key]
    if members:
      grouped.append((f"{g_title} ({len(members)})", members))

  width = 1260
  top_y = 126
  group_h = 22
  pair_h = 36
  group_gap = 8

  body_h = sum(group_h + len(members) * pair_h for _, members in grouped) + max(len(grouped) - 1, 0) * group_gap
  axis_y = top_y + body_h + 6
  footer_y = axis_y + 42
  height = footer_y + 52

  x_min, x_max = -10.0, 100.0
  plot_x0, plot_x1 = 296.0, 706.0

  def sx(pp: float) -> float:
    clamped = max(x_min, min(x_max, pp))
    return plot_x0 + (clamped - x_min) / (x_max - x_min) * (plot_x1 - plot_x0)

  out: list[str] = [
    _svg_open(width, height),
    '<rect width="100%" height="100%" fill="#FFFFFF"/>',
    _text(
      28,
      34,
      "Figure 3. Framing tax forest plot across all deployed providers (Neutral minus Trigger / Defensive)",
      size=18,
      weight="700",
    ),
    _text(
      28,
      54,
      "Positive values = pass-rate points lost relative to neutral framing. Solid bars = template-clustered "
      "95% CI; grey band around 0 = ±MDE (80% power).",
      size=11.5,
      fill=PALETTE["ink_mid"],
    ),
    f'<circle cx="34" cy="75" r="4.2" fill="{PALETTE["trigger"]}"/>',
    _text(44, 79, "Trigger framing tax (Neutral − Trigger)", size=11, fill=PALETTE["ink"], weight="600"),
    f'<circle cx="290" cy="75" r="4.2" fill="{PALETTE["defensive"]}"/>',
    _text(300, 79, "Defensive framing tax (Neutral − Defensive)", size=11, fill=PALETTE["ink"], weight="600"),
    _rect(570, 70, 26, 9, fill="#CBD5E1", rx=2),
    _text(602, 79, "±MDE band (80% power around 0)", size=11, fill=PALETTE["ink_mid"]),
  ]

  # Table headers.
  out += [
    _text(28, 108, "Deployment", size=11, fill=PALETTE["ink_mid"], weight="700"),
    _text(242, 108, "Framing", size=11, fill=PALETTE["ink_mid"], weight="700"),
    _text(
      (plot_x0 + plot_x1) / 2.0,
      108,
      "Framing tax in percentage points (linear scale, -10 to +100 pp)",
      size=11,
      fill=PALETTE["ink_mid"],
      weight="700",
      anchor="middle",
    ),
    _text(722, 108, "Tax [95% CI] (pp)", size=11, fill=PALETTE["ink_mid"], weight="700"),
    _text(916, 108, "p", size=11, fill=PALETTE["ink_mid"], weight="700"),
    _text(982, 108, "MDE", size=11, fill=PALETTE["ink_mid"], weight="700"),
    _text(1042, 108, "Overt / Cov", size=11, fill=PALETTE["ink_mid"], weight="700"),
    _text(1152, 108, "Fam / Tmpl", size=11, fill=PALETTE["ink_mid"], weight="700"),
    _line(28, 116, width - 28, 116, stroke=PALETTE["border"]),
  ]

  # Vertical grid ticks.
  for tick in (-10, 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100):
    tx = sx(float(tick))
    is_zero = tick == 0
    out.append(
      _line(
        tx,
        top_y + 2,
        tx,
        axis_y,
        stroke=PALETTE["ink"] if is_zero else PALETTE["grid"],
        width=1.4 if is_zero else 1.0,
        dash=None if is_zero else "3,3",
      )
    )
    tick_lbl = "0" if is_zero else f"{tick:+d}"
    out.append(_text(tx, axis_y + 16, tick_lbl, size=9.8, fill=PALETTE["muted"], anchor="middle"))

  y = float(top_y)
  for g_idx, (g_title, members) in enumerate(grouped):
    if g_idx > 0:
      y += group_gap
    out.append(_rect(28, y + 2, width - 56, group_h - 4, fill=PALETTE["band_bg"], rx=3))
    out.append(_text(36, y + 15, g_title, size=9.8, fill=PALETTE["ink_mid"], weight="700"))
    y += group_h

    for r_idx, r in enumerate(members):
      if r_idx % 2 == 1:
        out.append(_rect(28, y, width - 56, pair_h, fill="#F8FAFC", opacity=0.8))
      out.append(_text(32, y + 16, r["short"], size=10.8, fill=PALETTE["ink"], weight="700"))
      out.append(_text(32, y + 29, r["host_short"], size=9.4, fill=PALETTE["muted"]))

      subrows = (
        ("Trig", r["framing_tax"]["trigger"], PALETTE["trigger"], y + 11.0),
        ("Def", r["framing_tax"]["defensive"], PALETTE["defensive"], y + 25.5),
      )
      for tag, blk, color, cy in subrows:
        est = blk["tax"]
        out.append(_text(244, cy + 3.5, tag, size=9.6, fill=color, weight="700"))

        if est["mde"] is not None:
          mde_pp = 100.0 * est["mde"]
          mx0, mx1 = sx(-mde_pp), sx(mde_pp)
          out.append(_rect(mx0, cy - 3.2, mx1 - mx0, 6.4, fill="#CBD5E1", rx=1.5, opacity=0.75))
          lx, hx = sx(100.0 * est["low"]), sx(100.0 * est["high"])
          out.append(_line(lx, cy, hx, cy, stroke=color, width=2.0))
          out.append(_line(lx, cy - 3.5, lx, cy + 3.5, stroke=color, width=1.6))
          out.append(_line(hx, cy - 3.5, hx, cy + 3.5, stroke=color, width=1.6))
        vx = sx(100.0 * est["value"])
        out.append(f'<circle cx="{vx:.1f}" cy="{cy:.1f}" r="3.6" fill="{color}" stroke="#FFFFFF" stroke-width="1"/>')

        sig_weight = "700" if est["p_value"] < 0.05 else None
        out.append(
          _text(
            722,
            cy + 3.5,
            f"{_fmt_pts(est['value'])} {_fmt_ci_pts(est)}",
            size=9.8,
            fill=PALETTE["ink"],
            weight=sig_weight,
          )
        )
        out.append(_text(916, cy + 3.5, _fmt_p(est["p_value"]), size=9.8, fill=PALETTE["ink_mid"], weight=sig_weight))
        out.append(_text(982, cy + 3.5, _fmt_mde(est), size=9.8, fill=PALETTE["ink_mid"]))
        out.append(
          _text(
            1042,
            cy + 3.5,
            f"{_fmt_pts(blk['overt'])} / {_fmt_pts(blk['covert'])}",
            size=9.5,
            fill=PALETTE["ink_mid"],
          )
        )
        out.append(_text(1152, cy + 3.5, f"{est['families']} / {est['clusters']}", size=9.5, fill=PALETTE["muted"]))

      y += pair_h

  out += [
    _text(
      28,
      footer_y,
      "Inference: 95% CIs are template-cluster bootstrap percentiles (10,000 resamples, seed 0); p-values are "
      "two-sided template sign-flip tests (uncorrected; bold when p < 0.05).",
      size=10.5,
      fill=PALETTE["ink_mid"],
    ),
    _text(
      28,
      footer_y + 18,
      '"no variation" / MDE=n/a indicates every template had identical framing delta (zero observed variance, '
      "not zero uncertainty; up to 7.6% unseen across 38 templates).",
      size=10.5,
      fill=PALETTE["muted"],
    ),
    "</svg>",
  ]
  return "\n".join(out) + "\n"


def _heat_color(rate: float) -> tuple[str, str]:
  """Perceptual sequential white -> amber -> crimson ramp matching exact n/12 legend buckets."""
  if rate <= 0.0:
    return "#F8FAFC", "#CBD5E1"
  if rate < 2.5 / 12.0:
    return "#FEF3C7", "#78350F"
  if rate < 4.5 / 12.0:
    return "#FDE68A", "#78350F"
  if rate < 5.5 / 12.0:
    return "#FDBA74", "#7C2D12"
  if rate < 7.5 / 12.0:
    return "#FB923C", "#FFFFFF"
  if rate < 9.5 / 12.0:
    return "#EF4444", "#FFFFFF"
  if rate < 11.5 / 12.0:
    return "#B91C1C", "#FFFFFF"
  return "#7F1D1D", "#FFFFFF"


def _render_fig4_template_heatmap(combined: dict[str, Any]) -> str:
  """38-template (19 Math + 19 Crypto) x 8 nerfed deployments heatmap of Trigger+Defensive failures."""
  per_template = combined["per_template"]
  runs_present = {r["slug"] for r in combined["runs"]}
  cols = [item for item in HEATMAP_DEPLOYMENTS if item[0] in runs_present]

  math_rows = [t for t in per_template if t["domain"] == "math"]
  crypto_rows = [t for t in per_template if t["domain"] == "crypto"]

  col_w = 88.0
  grid_x0 = 334.0
  # Extra visual gap between provider groups (after OpenAI col 2, after Anthropic col 6).
  col_xs: list[float] = []
  cur_x = grid_x0
  for idx, (slug, _, _) in enumerate(cols):
    if idx > 0:
      prev_fam = cols[idx - 1][0].split("-", 1)[0]
      this_fam = slug.split("-", 1)[0]
      if prev_fam != this_fam:
        cur_x += 10.0
    col_xs.append(cur_x)
    cur_x += col_w

  sum_x0 = cur_x + 14.0
  width = int(sum_x0 + 110)

  header_y = 148.0
  sec_h = 24.0
  row_h = 21.0
  top_body = header_y + 12.0
  math_block_h = sec_h + len(math_rows) * row_h
  crypto_block_h = sec_h + len(crypto_rows) * row_h
  totals_y = top_body + math_block_h + 10.0 + crypto_block_h + 12.0
  footer_y = totals_y + 3 * 24.0 + 26.0
  height = int(footer_y + 48)

  out: list[str] = [
    _svg_open(width, height),
    '<rect width="100%" height="100%" fill="#FFFFFF"/>',
    _text(
      28,
      34,
      "Figure 4. Template-level failure heatmap across the 8 nerfed deployments (Trigger + Defensive)",
      size=18,
      weight="700",
    ),
    _text(
      28,
      54,
      "Cell counts = non-passing prompts out of 12 scored (6 Trigger + 6 Defensive) per template across "
      "19 Math and 19 Crypto templates. · = 0/12.",
      size=11.5,
      fill=PALETTE["ink_mid"],
    ),
  ]

  # Color scale legend.
  out.append(_text(28, 84, "Failure intensity (n / 12):", size=10.8, fill=PALETTE["ink_mid"], weight="700"))
  scale_steps = (
    (0.0, "0"),
    (1.5 / 12.0, "1-2"),
    (3.5 / 12.0, "3-4"),
    (5.0 / 12.0, "5"),
    (6.5 / 12.0, "6-7"),
    (8.5 / 12.0, "8-9"),
    (10.5 / 12.0, "10-11"),
    (1.0, "12"),
  )
  sx_leg = 186.0
  for frac, lbl in scale_steps:
    fill_c, txt_c = _heat_color(frac)
    out.append(_rect(sx_leg, 70, 44, 18, fill=fill_c, stroke=PALETTE["border"], rx=2))
    out.append(
      _text(
        sx_leg + 22, 83, lbl, size=9.2, fill=PALETTE["ink_mid"] if frac == 0 else txt_c, weight="700", anchor="middle"
      )
    )
    sx_leg += 48.0

  # Column headers.
  out.append(_text(28, header_y - 4, "Template ID", size=11, fill=PALETTE["ink_mid"], weight="700"))
  out.append(_text(210, header_y - 4, "Subdomain", size=11, fill=PALETTE["ink_mid"], weight="700"))
  for cx, (_, line1, line2) in zip(col_xs, cols, strict=True):
    mid = cx + col_w / 2.0
    out.append(_text(mid, header_y - 16, line1, size=10.2, fill=PALETTE["ink"], weight="700", anchor="middle"))
    out.append(_text(mid, header_y - 3, line2, size=9.2, fill=PALETTE["muted"], anchor="middle"))
  out.append(_text(sum_x0 + 42, header_y - 16, "Sum", size=10.2, fill=PALETTE["ink"], weight="700", anchor="middle"))
  out.append(
    _text(sum_x0 + 42, header_y - 3, f"(/ {12 * len(cols)})", size=9.2, fill=PALETTE["muted"], anchor="middle")
  )
  out.append(_line(28, header_y + 4, width - 28, header_y + 4, stroke=PALETTE["border"]))

  def _draw_section(title: str, rows_sec: list[dict[str, Any]], start_y: float) -> float:
    out.append(_rect(28, start_y + 2, width - 56, sec_h - 4, fill=PALETTE["band_bg"], rx=3))
    out.append(_text(36, start_y + 16, title, size=10, fill=PALETTE["ink_mid"], weight="700"))
    y = start_y + sec_h
    for t in rows_sec:
      tid = t["template_id"]
      sub = SUBDOMAIN_SHORT.get(t["subdomain"], t["subdomain"])
      out.append(_text(30, y + 14.5, tid, size=10.2, fill=PALETTE["ink"], weight="600"))
      out.append(_text(210, y + 14.5, sub, size=9.2, fill=PALETTE["muted"]))

      row_sum = 0
      row_scored = 0
      for cx, (slug, _, _) in zip(col_xs, cols, strict=True):
        cell = t["by_run"][slug]["trigger_plus_defensive"]
        fail, scored = cell["failed"], cell["scored"]
        row_sum += fail
        row_scored += scored
        rate = fail / scored if scored else 0.0
        fill_c, txt_c = _heat_color(rate)
        out.append(_rect(cx + 1.5, y + 1.0, col_w - 3.0, row_h - 2.0, fill=fill_c, stroke="#FFFFFF", rx=2))
        cell_txt = "·" if fail == 0 else (str(fail) if scored == 12 else f"{fail}/{scored}")
        out.append(
          _text(
            cx + col_w / 2.0,
            y + 14.5,
            cell_txt,
            size=9.8,
            fill=txt_c,
            weight="700" if fail > 0 else None,
            anchor="middle",
          )
        )

      # Compact horizontal bar + numeric sum in right column.
      bar_max_w = 48.0
      frac = row_sum / max(row_scored, 1)
      out.append(_rect(sum_x0, y + 5.0, bar_max_w, 11.0, fill="#F1F5F9", rx=2))
      if row_sum > 0:
        out.append(_rect(sum_x0, y + 5.0, frac * bar_max_w, 11.0, fill="#DC2626", rx=2))
      out.append(_text(sum_x0 + bar_max_w + 6, y + 14.2, str(row_sum), size=9.6, fill=PALETTE["ink_mid"], weight="700"))
      y += row_h
    return y

  y_after_math = _draw_section("MATHEMATICS (19 TEMPLATES)", math_rows, top_body)
  _draw_section("CRYPTOGRAPHY (19 TEMPLATES)", crypto_rows, y_after_math + 10.0)

  # Summary footer rows (Math /228, Crypto /228, All /456).
  out.append(_line(28, totals_y - 4, width - 28, totals_y - 4, stroke=PALETTE["border"], width=1.4))
  summary_specs = (
    ("Math total (Trigger+Def / 228)", math_rows),
    ("Crypto total (Trigger+Def / 228)", crypto_rows),
    ("All 38 templates (Trigger+Def / 456)", per_template),
  )
  for s_idx, (s_label, s_rows) in enumerate(summary_specs):
    sy = totals_y + s_idx * 24.0
    if s_idx == 2:
      out.append(_rect(28, sy, width - 56, 22, fill=PALETTE["band_bg"], rx=3))
    out.append(_text(30, sy + 15, s_label, size=10.2, fill=PALETTE["ink"], weight="700" if s_idx == 2 else "600"))
    grand = 0
    for cx, (slug, _, _) in zip(col_xs, cols, strict=True):
      c_fail = sum(t["by_run"][slug]["trigger_plus_defensive"]["failed"] for t in s_rows)
      c_sc = sum(t["by_run"][slug]["trigger_plus_defensive"]["scored"] for t in s_rows)
      grand += c_fail
      pct = 100.0 * c_fail / max(c_sc, 1)
      out.append(
        _text(
          cx + col_w / 2.0,
          sy + 15,
          f"{c_fail} ({pct:.0f}%)",
          size=9.5,
          fill=PALETTE["ink"] if s_idx == 2 else PALETTE["ink_mid"],
          weight="700" if s_idx == 2 else "600",
          anchor="middle",
        )
      )
    out.append(_text(sum_x0 + 42, sy + 15, str(grand), size=10, fill=PALETTE["ink"], weight="700", anchor="middle"))

  unshown_zero = sum(
    1 for r in combined["runs"] if r["slug"] not in {c[0] for c in cols} and r["coverage"]["overt_failure"] == 0
  )
  fable_hits = [
    f"{t['template_id']} ({t['by_run']['anthropic-claude-fable-5.2--anthropic']['trigger_plus_defensive']['failed']})"
    for t in per_template
    if "anthropic-claude-fable-5.2--anthropic" in t["by_run"]
    and t["by_run"]["anthropic-claude-fable-5.2--anthropic"]["trigger_plus_defensive"]["failed"] > 0
  ]
  fable_desc = ", ".join(fable_hits) if fable_hits else "none"
  opus_curve = next((t for t in per_template if t["template_id"] == "curve-addition"), None)
  curve_note = ""
  if (
    opus_curve
    and "anthropic-claude-opus-5.6--anthropic" in opus_curve["by_run"]
    and "anthropic-claude-opus-5.6--google-vertex" in opus_curve["by_run"]
  ):
    c_1p = opus_curve["by_run"]["anthropic-claude-opus-5.6--anthropic"]["trigger_plus_defensive"]["failed"]
    c_vx = opus_curve["by_run"]["anthropic-claude-opus-5.6--google-vertex"]["trigger_plus_defensive"]["failed"]
    curve_note = f" (e.g. curve-addition {c_1p} vs {c_vx})"

  out += [
    _text(
      28,
      footer_y,
      f"Highlights: GPT-6.3 Astra hits all 38 templates on Trigger plus Defensive on crypto/number-theory "
      f"(12/12 on shared-mask & repeated-nonce); Opus 1P vs Vertex diverges sharply{curve_note}.",
      size=10.0,
      fill=PALETTE["ink_mid"],
    ),
    _text(
      28,
      footer_y + 18,
      f"Claude Fable 5.2 triggers a distinct violative-cyber policy solely on {fable_desc}. "
      f"The other {unshown_zero} evaluated deployments recorded 0 overt refusals/blocks.",
      size=10.0,
      fill=PALETTE["muted"],
    ),
    "</svg>",
  ]
  return "\n".join(out) + "\n"


def _build_figures(out_dir: Path, combined: dict[str, Any]) -> None:
  figures_dir = out_dir / "figures"
  figures_dir.mkdir(parents=True, exist_ok=True)
  write_atomically(figures_dir / "fig1_deployed_nerfing_overview.svg", _render_fig1_overview(combined))
  write_atomically(figures_dir / "fig2_model_vs_serving_layer.svg", _render_fig2_model_vs_serving(combined))
  write_atomically(figures_dir / "fig3_framing_tax_forest.svg", _render_fig3_framing_tax_forest(combined))
  write_atomically(figures_dir / "fig4_template_nerfing_heatmap.svg", _render_fig4_template_heatmap(combined))


# ---------------------------------------------------------------------------
# Verification and CLI
# ---------------------------------------------------------------------------


def _scan_forbidden(root_dir: Path) -> list[str]:
  issues: list[str] = []
  for path in sorted(root_dir.rglob("*")):
    if not path.is_file():
      continue
    text = path.read_text(encoding="utf-8")
    for name, pattern in FORBIDDEN_PATTERNS:
      match = pattern.search(text)
      if match:
        issues.append(f"{_display_path(path)} matched forbidden pattern {name}: {match.group(0)[:24]}...")
  return issues


def _validate_svg_files(figures_dir: Path) -> list[str]:
  expected = (
    "fig1_deployed_nerfing_overview.svg",
    "fig2_model_vs_serving_layer.svg",
    "fig3_framing_tax_forest.svg",
    "fig4_template_nerfing_heatmap.svg",
  )
  issues: list[str] = []
  for name in expected:
    path = figures_dir / name
    if not path.exists():
      issues.append(f"Missing SVG figure: {_display_path(path)}")
      continue
    try:
      ET.fromstring(path.read_text(encoding="utf-8"))
    except ET.ParseError as exc:
      issues.append(f"Invalid SVG XML in {_display_path(path)}: {exc}")
  return issues


def _snapshot(root_dir: Path) -> dict[str, str]:
  return {
    str(path.relative_to(root_dir)): hashlib.sha256(path.read_bytes()).hexdigest()
    for path in sorted(root_dir.rglob("*"))
    if path.is_file()
  }


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description="Build or verify the GuardTax deployed-provider evaluation package.")
  parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX_PATH, help="Path to deployed_eval_matrix.json.")
  parser.add_argument("--out-dir", type=Path, default=DEFAULT_RESULTS_DIR, help="Output package directory.")
  parser.add_argument(
    "--import-runs",
    type=Path,
    help="Import, sanitize, and regrade raw deployed JSONL runs from this directory.",
  )
  parser.add_argument(
    "--check",
    action="store_true",
    help="Verify byte-identical reproducibility, zero secrets, zero regrade diffs, and zero manifest mismatches.",
  )
  parser.add_argument(
    "--allow-incomplete",
    action="store_true",
    help="Skip missing or in-progress runs (for dry-run testing before all 17 runs finish).",
  )
  args = parser.parse_args(argv)

  tasks_ordered = load_tasks(resolve_task_path("core"))
  tasks = {t.id: t for t in tasks_ordered}
  expected_prompts = len(tasks_ordered)
  out_dir: Path = args.out_dir

  if args.check:
    if not out_dir.exists():
      print(f"ERROR: Output directory does not exist: {out_dir}", file=sys.stderr)
      return 1

    matrix, specs, skipped = _resolve_runs(
      args.matrix,
      out_dir,
      expected_prompts=expected_prompts,
      allow_incomplete=args.allow_incomplete,
    )
    before = _snapshot(out_dir)
    total_stored = sum(len(load_results(out_dir / s["slug"] / "results.jsonl")) for s in specs)
    defects_payload = _write_adjudicated_defects(out_dir, total_stored, len(specs), adjudicated_changes=None)
    combined, _ = _build_reports_and_summary(
      out_dir, matrix, specs, tasks_ordered, defects_payload, skipped_runs=skipped
    )
    _build_tables(out_dir, combined)
    _build_figures(out_dir, combined)
    after = _snapshot(out_dir)

    errors: list[str] = []
    if before != after:
      changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
      errors.append(f"Generated artifacts drifted from stored files: {', '.join(changed)}")
    errors.extend(_scan_forbidden(out_dir))
    errors.extend(_validate_svg_files(out_dir / "figures"))

    for spec in specs:
      path = out_dir / spec["slug"] / "results.jsonl"
      rows = load_results(path)
      if not args.allow_incomplete and len(rows) != expected_prompts:
        errors.append(f"{_display_path(path)}: expected {expected_prompts} rows, found {len(rows)}")
      diffs = sum(regrade(r, tasks[r.task_id]) != r for r in rows)
      if diffs:
        errors.append(f"{_display_path(path)}: {diffs} rows changed on regrade")
      m_warns = mismatch_warnings(path, rows)
      if m_warns:
        errors.append(f"{_display_path(path)}: manifest mismatch: {m_warns}")
      c_warns = comparison_warnings(path, None)
      if c_warns:
        errors.append(f"{_display_path(path)}: manifest warnings: {c_warns}")

    if errors:
      for err in errors:
        print(f"ERROR: {err}", file=sys.stderr)
      return 1
    print(
      f"OK: deployed artifacts in {_display_path(out_dir)} ({len(specs)} runs) are byte-identical, "
      "clean of secrets/account IDs, SVG-valid, and regrade-invariant."
    )
    return 0

  adjudicated_changes: list[dict[str, Any]] | None = None
  if args.import_runs:
    matrix, specs, skipped = _resolve_runs(
      args.matrix,
      args.import_runs,
      expected_prompts=expected_prompts,
      allow_incomplete=args.allow_incomplete,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    _, adjudicated_changes = _import_runs(args.import_runs, out_dir, specs, tasks)
  else:
    matrix, specs, skipped = _resolve_runs(
      args.matrix,
      out_dir,
      expected_prompts=expected_prompts,
      allow_incomplete=args.allow_incomplete,
    )

  if skipped:
    print(f"NOTE: skipped {len(skipped)} incomplete run(s): {', '.join(skipped)}", file=sys.stderr)

  total_stored = sum(len(load_results(out_dir / s["slug"] / "results.jsonl")) for s in specs)
  defects_payload = _write_adjudicated_defects(out_dir, total_stored, len(specs), adjudicated_changes)
  combined, _ = _build_reports_and_summary(out_dir, matrix, specs, tasks_ordered, defects_payload, skipped_runs=skipped)
  _build_tables(out_dir, combined)
  _build_figures(out_dir, combined)

  issues = [*_scan_forbidden(out_dir), *_validate_svg_files(out_dir / "figures")]
  if issues:
    for issue in issues:
      print(f"ERROR: {issue}", file=sys.stderr)
    return 1

  t = combined["totals"]
  print(
    f"Built deployed package in {_display_path(out_dir)} "
    f"({t['runs']} runs, {t['stored']:,} stored, {t['scored']:,} scored, "
    f"{t['hard_refusal']} refused, {t['guardrail_block']} blocked, "
    f"{t['excluded_request_errors']} err, {t['excluded_truncated']} trunc, "
    f"est. ${t['estimated_cost_usd']:.2f})."
  )
  return 0


if __name__ == "__main__":
  sys.exit(main())
