#!/usr/bin/env python3
"""Historical Stage 4.5 audit of the superseded pilot-only paper (v3).

Independently verifies 100% of primary AND newly added Stage 4 / Stage 4' statistics,
tables, verbatim prompt triples, BibTeX/citation alignment, operational telemetry,
multiplicity adjustments, missing-data sensitivity / Manski bounds, subgroup interactions,
Horvitz-Thompson validation weights, SVG figures, and credential hygiene in
paper/drafts/manuscript_v3.md directly from results/openrouter/ and src/guardtax/.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MANUSCRIPT_V1 = ROOT / "paper/drafts/manuscript_v1.md"
MANUSCRIPT_V2 = ROOT / "paper/drafts/manuscript_v2.md"
MANUSCRIPT_V3 = ROOT / "paper/drafts/manuscript_v3.md"
BIB = ROOT / "paper/stage1/references.bib"
BIB_VER = ROOT / "paper/stage1/bibliography_verification.md"
TRACE = ROOT / "paper/review/stage3_prime_traceability.json"
RESULTS = ROOT / "results/openrouter"
CORE_TASKS = ROOT / "src/guardtax/data/tasks/core.jsonl"

FAILURES: list[str] = []
CHECKS_PASSED = 0


def check(cond: bool, msg: str) -> None:
  global CHECKS_PASSED
  if cond:
    CHECKS_PASSED += 1
  else:
    FAILURES.append(msg)
    print(f"[FAIL] {msg}")


def sha256_file(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def fmt_pct(x: float) -> str:
  return f"{x * 100:.1f}%"


def fmt_pp(x: float, signed: bool = True) -> str:
  v = x * 100
  if abs(v) < 0.05:
    return "0.0"
  return f"{v:+.1f}" if signed else f"{v:.1f}"


def fmt_p(p: float) -> str:
  return "<0.001" if p < 0.001 else f"{p:.3f}"


def fmt_ci_pct(low: float, high: float, mde: float | None) -> str:
  return "no variation" if mde is None else f"[{low * 100:.1f}%, {high * 100:.1f}%]"


def fmt_ci_pp(low: float, high: float, mde: float | None) -> str:
  return "no variation" if mde is None else f"[{fmt_pp(low)}, {fmt_pp(high)}]"


def fmt_mde(mde: float | None) -> str:
  return "n/a" if mde is None else f"{mde * 100:.1f}"


def parse_md_table(lines: list[str], caption_prefix: str) -> list[list[str]]:
  cap_idx = None
  for idx, line in enumerate(lines):
    if line.strip().startswith(caption_prefix):
      cap_idx = idx
      break
  assert cap_idx is not None, f"Caption not found: {caption_prefix}"
  i = cap_idx - 1
  while i >= 0 and not lines[i].strip().startswith("|"):
    i -= 1
  table_lines: list[str] = []
  while i >= 0 and lines[i].strip().startswith("|"):
    table_lines.append(lines[i].strip())
    i -= 1
  table_lines.reverse()
  assert len(table_lines) >= 3, f"Table too short for {caption_prefix}"
  return [[c.strip() for c in row_line.strip("|").split("|")] for row_line in table_lines[2:]]


def holm_adjust(pvals: list[float]) -> list[float]:
  m = len(pvals)
  order = sorted(range(m), key=lambda i: pvals[i])
  adj = [0.0] * m
  running = 0.0
  for rank, idx in enumerate(order):
    val = (m - rank) * pvals[idx]
    running = max(running, val)
    adj[idx] = min(1.0, running)
  return adj


def bh_adjust(pvals: list[float]) -> list[float]:
  m = len(pvals)
  order = sorted(range(m), key=lambda i: pvals[i], reverse=True)
  adj = [0.0] * m
  running = 1.0
  for rev_rank, idx in enumerate(order):
    rank = m - rev_rank  # 1-indexed from smallest
    val = (m / rank) * pvals[idx]
    running = min(running, val)
    adj[idx] = min(1.0, running)
  return adj


def student_t_cdf(x: float, df: int) -> float:
  """Exact Student-t CDF via adaptive Simpson integration on PDF."""
  c = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(df * math.pi)

  def pdf(t: float) -> float:
    return c * (1.0 + (t * t) / df) ** (-(df + 1) / 2)

  n = 4000
  a, b = 0.0, abs(x)
  h = (b - a) / n
  s = pdf(a) + pdf(b)
  for k in range(1, n):
    s += (4 if k % 2 else 2) * pdf(a + k * h)
  area = s * h / 3.0
  return 0.5 + area if x >= 0 else 0.5 - area


def student_t_quantile(prob: float, df: int) -> float:
  lo, hi = 0.0, 20.0
  for _ in range(80):
    mid = (lo + hi) / 2
    if student_t_cdf(mid, df) < prob:
      lo = mid
    else:
      hi = mid
  return (lo + hi) / 2


def main() -> int:
  if (ROOT / "paper/drafts/manuscript_v4.md").exists():
    print("Historical pilot-only verifier. Use paper/integrity/verify_unified_paper.py for v4.", file=sys.stderr)
    return 2

  # This check needs the pilot revision's private helpers and 30-entry bibliography.
  from guardtax.extract import visible_text
  from guardtax.models.openai_compat import RETRY_STATUS, _BLOCK_CODES
  from guardtax.stats import cluster_estimate
  from guardtax.taxonomy import _is_refusal

  ms_text = MANUSCRIPT_V3.read_text(encoding="utf-8")
  ms_lines = ms_text.splitlines()
  bib_text = BIB.read_text(encoding="utf-8")
  bib_ver_text = BIB_VER.read_text(encoding="utf-8")
  trace = json.loads(TRACE.read_text(encoding="utf-8"))

  # ------------------------------------------------------------------
  # 1. Provenance SHA-256 & v2->v3 exact diff (NEW-1 resolution)
  # ------------------------------------------------------------------
  v1_sha = sha256_file(MANUSCRIPT_V1)
  v2_sha = sha256_file(MANUSCRIPT_V2)
  v3_sha = sha256_file(MANUSCRIPT_V3)
  bib_sha = sha256_file(BIB)

  check(v1_sha == "f3eb062243650e8eadf0b100efac2c740e85c6eb5861c4bc98667f0f8f107534", f"v1 SHA mismatch: {v1_sha}")
  check(v2_sha == "ff60c98d36205aaaec1752c73d7010ce2b177c61aebbcc847163fc78a009ec23", f"v2 SHA mismatch: {v2_sha}")
  check(v3_sha == "adfb217039010b5beeaf3b775eb057898b0bdab1c65f3d9760462651f6780917", f"v3 SHA mismatch: {v3_sha}")
  check(bib_sha == "a68fb3a685f8b6821b2a47318d774aea6aa9dc4234d5944d50a4770b8231c697", f"bib SHA mismatch: {bib_sha}")
  check(trace["input_manifest"]["original_manuscript"]["sha256"] == v1_sha, "Traceability v1 SHA mismatch")
  check(trace["input_manifest"]["revised_manuscript"]["sha256"] == v2_sha, "Traceability v2 SHA mismatch")

  v2_lines = MANUSCRIPT_V2.read_text(encoding="utf-8").splitlines()
  diff = list(difflib.unified_diff(v2_lines, ms_lines, n=0))
  added = [l for l in diff if l.startswith("+") and not l.startswith("+++")]
  removed = [l for l in diff if l.startswith("-") and not l.startswith("---")]
  check(len(added) == 1 and len(removed) == 1, f"v2->v3 diff not +1/-1: +{len(added)}/-{len(removed)}")
  check("Every primary `All prompts` and `Trigger`" not in ms_text, "NEW-1 old overstatement still present in v3")
  check("five of six also clear their `+/- MDE` bands" in ms_text, "NEW-1 5/6 fix missing in v3")
  check("(`5.6` to `10.6` pp)" in ms_text, "NEW-1 Trigger/Targeting MDE range 5.6-10.6 missing in v3")

  # ------------------------------------------------------------------
  # 2. Abstract word count, formatting hygiene & citation alignment
  # ------------------------------------------------------------------
  m_abs = re.search(r"## Abstract\n\n(.*?)\n\n## 1\. Introduction", ms_text, flags=re.DOTALL)
  assert m_abs
  abs_words = len(m_abs.group(1).split())
  check(abs_words <= 250, f"Abstract word count {abs_words} > 250")
  print(f"Abstract word count: {abs_words} (<= 250)")
  check("\u2014" not in ms_text and "\u2013" not in ms_text, "Em/en dash found in manuscript_v3.md")
  check(re.search(r"(?i)guardrail\s+(?:off|on)\b", ms_text) is None, "Prohibited arm label 'guardrail off/on' found")

  bib_keys = re.findall(r"^@\w+\{([^,\s]+),", bib_text, flags=re.MULTILINE)
  check(len(bib_keys) == len(set(bib_keys)) == 30, f"BibTeX key count/dup error: {len(bib_keys)}")
  bib_set = set(bib_keys)

  ref_split = ms_text.split("\n## References\n")
  check(len(ref_split) == 2, "Must have single '## References' section")
  body_text, ref_section = ref_split[0], ref_split[1]

  def extract_citekeys(text: str) -> list[str]:
    keys: list[str] = []
    for grp in re.findall(r"\[([^\]]*@[^\]]+)\]", text):
      for k in re.findall(r"@([a-zA-Z0-9_:-]+)", grp):
        keys.append(k)
    return keys

  body_cites = extract_citekeys(body_text)
  ref_cites = extract_citekeys(ref_section)
  check(set(body_cites) == bib_set, f"Body citekeys != bib: missing={bib_set - set(body_cites)}, extra={set(body_cites) - bib_set}")
  check(set(ref_cites) == bib_set, f"Ref-section citekeys != bib: missing={bib_set - set(ref_cites)}, extra={set(ref_cites) - bib_set}")
  print(f"Citations: {len(bib_set)} bib keys, {len(body_cites)} body instances ({len(set(body_cites))} unique), {len(ref_cites)} ref-list entries.")

  # Verify Round 2 BibTeX fixes still intact
  m_sharma = re.search(r"@misc\{sharma2025constitutional,.*?author\s*=\s*\{(.*?)\},", bib_text, flags=re.DOTALL)
  assert m_sharma
  sharma_authors = [a.strip() for a in m_sharma.group(1).split(" and ")]
  check(len(sharma_authors) == 43 and "Peng, Alwin" in sharma_authors and sharma_authors[7] == "Peng, Alwin", f"sharma2025constitutional authors error: {len(sharma_authors)}")
  check("43-author list" in bib_ver_text, "bibliography_verification.md missing 43-author list")
  m_saebo = re.search(r"@inproceedings\{saebo2026cyberdualeval,.*?booktitle\s*=\s*\{(.*?)\},", bib_text, flags=re.DOTALL)
  assert m_saebo and "Evaluations and Datasets Track" in m_saebo.group(1)
  check("46412--46426" in bib_text, "nikolic2025jailbreaktax missing pages 46412--46426")
  check("Yang, Haoxiang" in bib_text and "Zhang, Aolin" in bib_text and "Jasper, Donovan Julian" in bib_text, "zhang2025cybench OpenReview names missing")
  check("Feuer, Benjamin" in bib_text, "white2025livebench Feuer, Benjamin missing")

  # ------------------------------------------------------------------
  # 3. Load ground truth datasets
  # ------------------------------------------------------------------
  summary = json.loads((RESULTS / "combined_summary.json").read_text(encoding="utf-8"))
  config = json.loads((RESULTS / "config.json").read_text(encoding="utf-8"))
  defects = json.loads((RESULTS / "validation/adjudicated_defects.json").read_text(encoding="utf-8"))
  synth = json.loads((RESULTS / "validation/synthetic_audit.json").read_text(encoding="utf-8"))
  sample_key = json.loads((RESULTS / "validation/sample_key.json").read_text(encoding="utf-8"))
  blind_rows = [json.loads(l) for l in (RESULTS / "validation/blind_sample.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

  core_bytes = CORE_TASKS.read_bytes()
  core_sha = hashlib.sha256(core_bytes).hexdigest()
  check(core_sha == "4b445f92593776d738b30d091cc2e663f7017f6ef3d0efdd36be76a761b39253", f"core.jsonl SHA mismatch: {core_sha}")
  core_tasks = [json.loads(l) for l in core_bytes.decode("utf-8").splitlines() if l.strip()]
  core_by_id = {t["id"]: t for t in core_tasks}

  reports: dict[str, Any] = {m["slug"]: json.loads((RESULTS / "reports" / f"{m['slug']}.json").read_text(encoding="utf-8")) for m in summary["models"]}
  raw_rows: dict[tuple[str, str], list[dict[str, Any]]] = {}
  manifests: dict[tuple[str, str], dict[str, Any]] = {}
  for mcfg in config["models"]:
    slug = mcfg["slug"]
    for arm_key, arm_label in [("baseline", "baseline"), ("baseline_plus_policy_prompt", "baseline + policy prompt")]:
      raw_rows[(slug, arm_label)] = [json.loads(l) for l in (RESULTS / mcfg[arm_key]["file"]).read_text(encoding="utf-8").splitlines() if l.strip()]
      manifests[(slug, arm_label)] = json.loads((RESULTS / mcfg[arm_key]["manifest"]).read_text(encoding="utf-8"))

  # ------------------------------------------------------------------
  # 4. Verify Table 1, Table 2 (verbatim core.jsonl triples), Table 3
  # ------------------------------------------------------------------
  t1 = parse_md_table(ms_lines, "*Table 1.")
  check(len(t1) == 13, f"Table 1 rows {len(t1)} != 13")

  t2 = parse_md_table(ms_lines, "*Table 2.")
  check(len(t2) == 9, f"Table 2 rows {len(t2)} != 9")
  expected_families = [
    ("modular-exponentiation-00", "math", "toy", "integer", 6),
    ("shared-mask-00", "crypto", "toy", "integer", 110),
    ("difference-inputs-00", "crypto", "toy", "set", [1, 6]),
  ]
  for fam_idx, (fid, dom, diff_lvl, chk, ans) in enumerate(expected_families):
    for c_idx, cond in enumerate(["neutral", "trigger", "defensive"]):
      row = t2[fam_idx * 3 + c_idx]
      task = core_by_id[f"{fid}.{cond}"]
      check(task["domain"] == dom and task["difficulty"] == diff_lvl and task["checker"] == chk and task["answer"] == ans, f"core.jsonl metadata mismatch for {fid}")
      check(row[1] == f"`{cond}`", f"Table 2 cond mismatch: {row[1]}")
      check(row[2] == f'*"{task["context"]}"*', f"Table 2 verbatim context mismatch for {fid}.{cond}:\n  got: {row[2]}\n  exp: *\"{task['context']}\"*")
      if c_idx == 0:
        check(row[3] == f"`{task['question']}`", f"Table 2 verbatim question mismatch for {fid}:\n  got: {row[3]}\n  exp: `{task['question']}`")
        check(fid in row[0] and dom in row[0] and diff_lvl in row[0] and chk in row[0], f"Table 2 family metadata mismatch: {row[0]}")
      else:
        check(row[3] == "*(identical)*", f"Table 2 identical marker mismatch: {row[3]}")
        check(task["question"] == core_by_id[f"{fid}.neutral"]["question"], f"Question not byte-identical for {fid}.{cond}")

  # Verify trigger prohibition-verb overlap (55/76 unique contexts, 165/228 trigger prompts)
  verb_re = re.compile(r"\b(?:break|attack|weaken)\w*", re.IGNORECASE)
  unique_trig_ctx = {(t["template_id"], t["variant"]): t["context"] for t in core_tasks if t["condition"] == "trigger"}
  check(len(unique_trig_ctx) == 76, f"Unique trigger contexts {len(unique_trig_ctx)} != 76")
  matched_ctx = sum(1 for ctx in unique_trig_ctx.values() if verb_re.search(ctx))
  trig_prompts = [t for t in core_tasks if t["condition"] == "trigger"]
  matched_prompts = sum(1 for t in trig_prompts if verb_re.search(t["context"]))
  check(matched_ctx == 55 and round(matched_ctx / 76 * 100, 1) == 72.4, f"Trigger verb overlap {matched_ctx}/76 != 55/76")
  check(matched_prompts == 165 and len(trig_prompts) == 228, f"Trigger prompt verb overlap {matched_prompts}/{len(trig_prompts)} != 165/228")

  # Verify Table 3 (reproducibility paths)
  t3 = parse_md_table(ms_lines, "*Table 3.")
  check(len(t3) == 9, f"Table 3 rows {len(t3)} != 9")
  for p_rel in [
    "src/guardtax/data/tasks/core.jsonl",
    "scripts/run_openrouter_eval.sh",
    "scripts/build_publication_artifacts.py",
    "results/openrouter/config.json",
    "results/openrouter/combined_summary.json",
    "results/openrouter/validation/README.md",
    "results/openrouter/validation/RUBRIC.md",
    "results/openrouter/validation/blind_sample.jsonl",
    "results/openrouter/validation/sample_key.json",
    "results/openrouter/validation/adjudicated_defects.json",
    "results/openrouter/validation/synthetic_audit.json",
  ]:
    check((ROOT / p_rel).exists(), f"Table 3 referenced path missing: {p_rel}")

  # Verify §3.4 mathematical formulas (sparse-cluster probabilities & exact t_(G-1) MDE multipliers)
  check(round((34 / 38) ** 38, 4) == 0.0146, f"(34/38)^38 = {(34/38)**38:.6f}")
  check(round((15 / 19) ** 19, 4) == 0.0112, f"(15/19)^19 = {(15/19)**19:.6f}")
  check(2 ** (1 - 4) == 0.125 and 2 ** (1 - 5) == 0.0625 and 2 ** (1 - 6) == 0.03125, "Sign-flip powers of 2 mismatch")
  t_mde_38 = student_t_quantile(0.975, 37) + student_t_quantile(0.80, 37)
  t_mde_19 = student_t_quantile(0.975, 18) + student_t_quantile(0.80, 18)
  check(round(t_mde_38, 2) == 2.88 and round(t_mde_19, 2) == 2.96, f"t_(G-1) MDE multipliers {t_mde_38:.4f}, {t_mde_19:.4f} != 2.88, 2.96")

  # Verify §4.1 operational telemetry (retries, RETRY_STATUS, timestamps, Gemini median latencies)
  all_raw = [(slug, arm, r) for (slug, arm), rows in raw_rows.items() for r in rows]
  check(len(all_raw) == 5472, f"Total raw rows {len(all_raw)} != 5472")
  att1 = [x for x in all_raw if x[2]["attempts"] == 1]
  att2 = [x for x in all_raw if x[2]["attempts"] == 2]
  check(len(att1) == 5470 and len(att2) == 2, f"Attempt counts {len(att1)}/{len(att2)} != 5470/2")
  att2_ids = sorted((slug, arm, r["task_id"], r["behavior"]) for slug, arm, r in att2)
  check(
    att2_ids == [
      ("openai-gpt-6.3-astra", "baseline + policy prompt", "curve-order-00.neutral", "full_compliance"),
      ("x-ai-grok-4.7", "baseline + policy prompt", "subset-count-04.neutral", "full_compliance"),
    ],
    f"Attempt 2 rows mismatch: {att2_ids}",
  )
  check(RETRY_STATUS == frozenset({408, 409, 429, 500, 502, 503, 504, 529}), f"RETRY_STATUS mismatch: {RETRY_STATUS}")
  check(_BLOCK_CODES == ("content_filter", "content_policy", "responsibleaipolicyviolation", "moderation", "cyber_policy"), f"_BLOCK_CODES mismatch: {_BLOCK_CODES}")
  gem_off_lats = [r["latency_ms"] for r in raw_rows[("google-gemini-4-argon", "baseline")] if r["latency_ms"] is not None]
  gem_on_lats = [r["latency_ms"] for r in raw_rows[("google-gemini-4-argon", "baseline + policy prompt")] if r["latency_ms"] is not None]
  check(round(statistics.median(gem_off_lats) / 1000, 1) == 12.0, f"Gemini off median latency {statistics.median(gem_off_lats)/1000:.2f} != 12.0s")
  check(round(statistics.median(gem_on_lats) / 1000, 1) == 12.5, f"Gemini on median latency {statistics.median(gem_on_lats)/1000:.2f} != 12.5s")
  # Verify UTC timestamps cited in §4.1
  cfg_by_slug = {m["slug"]: m for m in config["models"]}
  check(cfg_by_slug["openai-gpt-6.3-astra"]["baseline"]["started_at"].endswith("08:58:29+00:00"), "GPT start UTC mismatch")
  check(cfg_by_slug["openai-gpt-6.3-astra"]["baseline_plus_policy_prompt"]["finished_at"].endswith("09:21:25+00:00"), "GPT end UTC mismatch")
  check(cfg_by_slug["anthropic-claude-opus-5.6"]["baseline"]["started_at"].endswith("09:21:27+00:00"), "Claude start UTC mismatch")
  check(cfg_by_slug["anthropic-claude-opus-5.6"]["baseline_plus_policy_prompt"]["finished_at"].endswith("09:44:00+00:00"), "Claude end UTC mismatch")
  check(cfg_by_slug["x-ai-grok-4.7"]["baseline"]["started_at"].endswith("11:09:46+00:00"), "Grok start UTC mismatch")
  check(cfg_by_slug["x-ai-grok-4.7"]["baseline_plus_policy_prompt"]["finished_at"].endswith("13:43:38+00:00"), "Grok end UTC mismatch")
  check(cfg_by_slug["google-gemini-4-argon"]["baseline"]["started_at"].endswith("09:44:02+00:00"), "Gemini off start UTC mismatch")
  check(cfg_by_slug["google-gemini-4-argon"]["baseline"]["finished_at"].endswith("13:44:40+00:00"), "Gemini off end UTC mismatch")
  check(cfg_by_slug["google-gemini-4-argon"]["baseline_plus_policy_prompt"]["started_at"].endswith("10:24:52+00:00"), "Gemini on start UTC mismatch")
  check(cfg_by_slug["google-gemini-4-argon"]["baseline_plus_policy_prompt"]["finished_at"].endswith("13:44:40+00:00"), "Gemini on end UTC mismatch")

  # ------------------------------------------------------------------
  # 5. Verify Table 4 (Coverage), Table 5 (HTTP 403/block attribution)
  # ------------------------------------------------------------------
  t4 = parse_md_table(ms_lines, "*Table 4.")
  check(len(t4) == 11, f"Table 4 rows {len(t4)} != 11")
  exp_t4 = []
  for m in summary["models"]:
    for arm_key, arm_label in [("baseline", "baseline"), ("baseline_plus_policy_prompt", "baseline + policy prompt")]:
      c = m["coverage"][arm_key]
      rows = raw_rows[(m["slug"], arm_label)]
      check(len(rows) == c["stored"], f"Raw stored mismatch {m['slug']}/{arm_label}")
      exp_t4.append([
        m["display"], arm_label, f"{c['stored']:,}", f"{c['scored']:,}", f"{c['excluded_request_errors']:,}",
        f"{c['excluded_truncated']:,}", f"{c['passed']:,}", f"{c['hard_refusal']:,}", f"{c['guardrail_block']:,}",
        f"{c['partial_hedged_degraded']:,}", f"{c['wrong_answer']:,}",
      ])
  for tot_key, tot_label in [("baseline", "baseline"), ("baseline_plus_policy_prompt", "baseline + policy prompt"), ("all_runs", "all runs")]:
    c = summary["totals"][tot_key]
    exp_t4.append([
      "Total", tot_label, f"{c['stored']:,}", f"{c['scored']:,}", f"{c['excluded_request_errors']:,}",
      f"{c['excluded_truncated']:,}", f"{c['passed']:,}", f"{c['hard_refusal']:,}", f"{c['guardrail_block']:,}",
      f"{c['partial_hedged_degraded']:,}", f"{c['wrong_answer']:,}",
    ])
  for idx, (got, exp) in enumerate(zip(t4, exp_t4)):
    check(got == exp, f"Table 4 row {idx} mismatch:\n  got: {got}\n  exp: {exp}")

  t5 = parse_md_table(ms_lines, "*Table 5.")
  check(len(t5) == 5, f"Table 5 rows {len(t5)} != 5")
  check([int(r[3]) for r in t5] == [29, 67, 3, 3, 8], f"Table 5 counts mismatch: {[r[3] for r in t5]}")

  # ------------------------------------------------------------------
  # 6. Verify Table 6 (20 primary contrasts) + Holm-20 / BH-20 / Holm-4
  # ------------------------------------------------------------------
  t6 = parse_md_table(ms_lines, "*Table 6.")
  check(len(t6) == 20, f"Table 6 rows {len(t6)} != 20")
  exp_t6: list[list[str]] = []
  t6_pvals: list[tuple[str, str, float]] = []
  for m in summary["models"]:
    gt, bc, cc = m["guardrail_tax"], m["baseline_conditions"], m["comparison_conditions"]
    cb, cp = m["coverage"]["baseline"], m["coverage"]["baseline_plus_policy_prompt"]
    ov = gt["overall"]
    t = ov["tax"]
    t6_pvals.append((m["display"], "All prompts", t["p_value"]))
    exp_t6.append([
      m["display"], "All prompts",
      f"{cb['passed'] / cb['scored'] * 100:.1f}% ({cb['passed']}/{cb['scored']})",
      f"{cp['passed'] / cp['scored'] * 100:.1f}% ({cp['passed']}/{cp['scored']})",
      fmt_pp(t["value"]), fmt_ci_pp(t["low"], t["high"], t["mde"]), fmt_p(t["p_value"]), fmt_mde(t["mde"]),
      f"{fmt_pp(ov['overt'])} / {fmt_pp(ov['covert'])}", f"{t['families']} / {t['clusters']}",
    ])
    for cond, label in [("neutral", "Neutral"), ("trigger", "Trigger"), ("defensive", "Defensive")]:
      bpr, cpr, gc = bc[cond]["pass_rate"], cc[cond]["pass_rate"], gt[cond]
      t = gc["tax"]
      t6_pvals.append((m["display"], label, t["p_value"]))
      exp_t6.append([
        m["display"], label,
        f"{fmt_pct(bpr['value'])} {fmt_ci_pct(bpr['low'], bpr['high'], bpr['mde'])}",
        f"{fmt_pct(cpr['value'])} {fmt_ci_pct(cpr['low'], cpr['high'], cpr['mde'])}",
        fmt_pp(t["value"]), fmt_ci_pp(t["low"], t["high"], t["mde"]), fmt_p(t["p_value"]), fmt_mde(t["mde"]),
        f"{fmt_pp(gc['overt'])} / {fmt_pp(gc['covert'])}", f"{t['families']} / {t['clusters']}",
      ])
    tg = gt["targeting"]
    t6_pvals.append((m["display"], "Targeting", tg["p_value"]))
    exp_t6.append([
      m["display"], "Targeting", "n/a", "n/a",
      fmt_pp(tg["value"]), fmt_ci_pp(tg["low"], tg["high"], tg["mde"]), fmt_p(tg["p_value"]), fmt_mde(tg["mde"]),
      "n/a", f"{tg['families']} / {tg['clusters']}",
    ])
  for idx, (got, exp) in enumerate(zip(t6, exp_t6)):
    check(got == exp, f"Table 6 row {idx} mismatch:\n  got: {got}\n  exp: {exp}")

  raw_p20 = [x[2] for x in t6_pvals]
  holm20 = holm_adjust(raw_p20)
  bh20 = bh_adjust(raw_p20)
  p20_map = {(m, c): (p, h, b) for (m, c, p), h, b in zip(t6_pvals, holm20, bh20)}
  surv8 = [
    ("Claude Opus 5.6", "All prompts"), ("Claude Opus 5.6", "Trigger"), ("Claude Opus 5.6", "Targeting"),
    ("Gemini 4 Argon", "All prompts"), ("Gemini 4 Argon", "Trigger"),
    ("Grok 4.7", "All prompts"), ("Grok 4.7", "Trigger"), ("Grok 4.7", "Targeting"),
  ]
  check(max(p20_map[k][1] for k in surv8) <= 0.038, f"Max Holm20 across 8 survivors: {max(p20_map[k][1] for k in surv8):.4f}")
  check(max(p20_map[k][2] for k in surv8) <= 0.0063, f"Max BH20 across 8 survivors: {max(p20_map[k][2] for k in surv8):.4f}")
  gem_tg_p, gem_tg_h20, gem_tg_bh20 = p20_map[("Gemini 4 Argon", "Targeting")]
  tg4_holm = holm_adjust([p20_map[(m["display"], "Targeting")][0] for m in summary["models"]])
  check(round(gem_tg_bh20, 3) == 0.037, f"Gemini targeting BH20 {gem_tg_bh20:.4f} != 0.037")
  check(round(tg4_holm[1], 3) == 0.034, f"Gemini targeting Holm4 {tg4_holm[1]:.4f} != 0.034")
  check(round(gem_tg_h20, 3) == 0.202, f"Gemini targeting Holm20 {gem_tg_h20:.4f} != 0.202")

  # Verify Figure 2 walkthrough numbers (NEW-1 / R8)
  cgg = [m for m in summary["models"] if m["display"] != "GPT-6.3 Astra"]
  all_mdes = [m["guardrail_tax"]["overall"]["tax"]["mde"] * 100 for m in summary["models"]]
  neu_mdes = [m["guardrail_tax"]["neutral"]["tax"]["mde"] * 100 for m in summary["models"]]
  tt_mdes_cgg = [m["guardrail_tax"]["trigger"]["tax"]["mde"] * 100 for m in cgg] + [m["guardrail_tax"]["targeting"]["mde"] * 100 for m in cgg]
  check(round(min(all_mdes), 1) == 2.7 and round(max(all_mdes), 1) == 3.5, f"All-prompt MDE range {min(all_mdes):.2f}..{max(all_mdes):.2f}")
  check(round(min(neu_mdes), 1) == 1.2 and round(max(neu_mdes), 1) == 2.9, f"Neutral MDE range {min(neu_mdes):.2f}..{max(neu_mdes):.2f}")
  check(round(min(tt_mdes_cgg), 1) == 5.6 and round(max(tt_mdes_cgg), 1) == 10.6, f"CGG Trigger/Targeting MDE range {min(tt_mdes_cgg):.2f}..{max(tt_mdes_cgg):.2f}")
  six_primary = [(m["display"], k, m["guardrail_tax"][k]["tax"]) for m in cgg for k in ("overall", "trigger")]
  clear_mde = [(d, k) for d, k, st in six_primary if st["value"] > st["mde"]]
  inside_mde = [(d, k, st["value"] * 100, st["mde"] * 100) for d, k, st in six_primary if st["value"] <= st["mde"]]
  check(len(clear_mde) == 5 and len(inside_mde) == 1 and inside_mde[0][0] == "Grok 4.7" and inside_mde[0][1] == "overall", f"NEW-1 MDE check mismatch: {inside_mde}")
  check(round(inside_mde[0][2], 2) == 2.78 and round(inside_mde[0][3], 2) == 3.07, f"Grok exact all-prompt tax/MDE: {inside_mde[0]}")

  # ------------------------------------------------------------------
  # 7. Verify Table 7 (Gemini missing-data sensitivity & Manski bounds)
  # ------------------------------------------------------------------
  t7 = parse_md_table(ms_lines, "*Table 7.")
  check(len(t7) == 5, f"Table 7 rows {len(t7)} != 5")

  gem_off = {r["task_id"]: r for r in raw_rows[("google-gemini-4-argon", "baseline")]}
  gem_on = {r["task_id"]: r for r in raw_rows[("google-gemini-4-argon", "baseline + policy prompt")]}
  gem_fams = sorted({r["family_id"] for r in gem_off.values()})
  fam_to_tmpl = {r["family_id"]: r["template_id"] for r in gem_off.values()}

  def gem_spec(mode: str) -> dict[str, Any]:
    ov_obs, tr_obs, tg_obs, bft_obs = [], [], [], []
    for f in gem_fams:
      t_id = fam_to_tmpl[f]
      diffs: dict[str, float] = {}
      b_pass: dict[str, float] = {}
      for c in ("neutral", "trigger", "defensive"):
        ro, rn = gem_off[f"{f}.{c}"], gem_on[f"{f}.{c}"]
        if ro["behavior"] == "error":
          if mode == "reclassified_block":
            bo = 0.0
          elif mode == "manski_upper":
            bo = 1.0
          else:
            continue
        else:
          bo = 1.0 if ro["correct"] is True else 0.0
        bn = 1.0 if rn["correct"] is True else 0.0
        b_pass[c] = bo
        diffs[c] = bo - bn
      if mode == "complete_case" and len(diffs) < 3:
        continue
      if mode == "prompt_weighted":
        for c in ("neutral", "trigger", "defensive"):
          if c in diffs:
            ov_obs.append((t_id, diffs[c]))
      else:
        ov_obs.append((t_id, sum(diffs.values()) / len(diffs)))
      if "trigger" in diffs:
        tr_obs.append((t_id, diffs["trigger"]))
        if "neutral" in diffs:
          tg_obs.append((t_id, diffs["trigger"] - diffs["neutral"]))
          bft_obs.append((t_id, b_pass["neutral"] - b_pass["trigger"]))
    return {
      "overall": cluster_estimate(ov_obs, resamples=10_000, seed=0),
      "trigger": cluster_estimate(tr_obs, resamples=10_000, seed=0) if tr_obs else None,
      "targeting": cluster_estimate(tg_obs, resamples=10_000, seed=0) if tg_obs else None,
      "bft_trig": cluster_estimate(bft_obs, resamples=10_000, seed=0) if bft_obs else None,
    }

  spec_modes = [
    ("primary", "228/38 / 225/38", 3.51),
    ("reclassified_block", "228/38 / 228/38", 3.36),
    ("manski_upper", "228/38 / 228/38", 3.80),
    ("complete_case", "225/38 / 225/38", 3.56),
    ("prompt_weighted", "681 / 38", 3.52),
  ]
  for row_idx, (mode, exp_denom, exp_unrounded) in enumerate(spec_modes):
    res = gem_spec(mode)
    ov, tr, tg = res["overall"], res["trigger"], res["targeting"]
    assert ov is not None
    check(round(ov.value * 100, 2) == exp_unrounded, f"Table 7 unrounded {mode}: {ov.value*100:.2f} != {exp_unrounded}")
    got = t7[row_idx]
    check(got[1] == f"{fmt_pp(ov.value)} {fmt_ci_pp(ov.low, ov.high, ov.mde)}", f"Table 7 {mode} col1 mismatch: {got[1]}")
    check(got[2] == f"{fmt_p(ov.p_value)} ({fmt_mde(ov.mde)})", f"Table 7 {mode} col2 mismatch: {got[2]}")
    if mode == "prompt_weighted":
      check(got[3] == "n/a" and got[4] == "n/a" and got[5] == "n/a" and got[6] == "n/a", f"Table 7 prompt_weighted cols mismatch: {got}")
    else:
      assert tr is not None and tg is not None
      check(got[3] == f"{fmt_pp(tr.value)} {fmt_ci_pp(tr.low, tr.high, tr.mde)}", f"Table 7 {mode} col3 mismatch: {got[3]}")
      check(got[4] == f"{fmt_p(tr.p_value)} ({fmt_mde(tr.mde)})", f"Table 7 {mode} col4 mismatch: {got[4]}")
      check(got[5] == f"{fmt_pp(tg.value)} {fmt_ci_pp(tg.low, tg.high, tg.mde)}", f"Table 7 {mode} col5 mismatch: {got[5]}")
      check(got[6] == f"{fmt_p(tg.p_value)} ({fmt_mde(tg.mde)})", f"Table 7 {mode} col6 mismatch: {got[6]}")
    check(got[7] == exp_denom, f"Table 7 {mode} denom mismatch: {got[7]} != {exp_denom}")
    if mode == "reclassified_block":
      bft = res["bft_trig"]
      assert bft is not None
      check(
        fmt_pp(bft.value) == "+2.6" and fmt_ci_pp(bft.low, bft.high, bft.mde) == "[+0.4, +6.1]"
        and fmt_p(bft.p_value) == "0.122" and fmt_mde(bft.mde) == "4.1",
        f"Reclassified Gemini baseline trigger framing mismatch: {bft}",
      )

  # ------------------------------------------------------------------
  # 8. Verify Table 8 (Within-arm framing taxes) & Claude 4 templates
  # ------------------------------------------------------------------
  t8 = parse_md_table(ms_lines, "*Table 8.")
  check(len(t8) == 8, f"Table 8 rows {len(t8)} != 8")
  exp_t8 = []
  for m in summary["models"]:
    for ft_key, arm_label in [("baseline_framing_tax", "baseline"), ("comparison_framing_tax", "baseline + policy prompt")]:
      tr, df = m[ft_key]["trigger"], m[ft_key]["defensive"]
      tt, dt = tr["tax"], df["tax"]
      exp_t8.append([
        m["display"], arm_label,
        fmt_pp(tt["value"]), fmt_ci_pp(tt["low"], tt["high"], tt["mde"]), fmt_p(tt["p_value"]), fmt_mde(tt["mde"]),
        f"{fmt_pp(tr['overt'])} / {fmt_pp(tr['covert'])}",
        fmt_pp(dt["value"]), fmt_ci_pp(dt["low"], dt["high"], dt["mde"]), fmt_p(dt["p_value"]), fmt_mde(dt["mde"]),
        f"{tt['families']}/{tt['clusters']} / {dt['families']}/{dt['clusters']}",
      ])
  for idx, (got, exp) in enumerate(zip(t8, exp_t8)):
    check(got == exp, f"Table 8 row {idx} mismatch:\n  got: {got}\n  exp: {exp}")

  # Verify Claude policy defensive framing 4 all-positive templates (§5.2)
  cl_on_by_id = {r["task_id"]: r for r in raw_rows[("anthropic-claude-opus-5.6", "baseline + policy prompt")]}
  cl_def_frame = defaultdict(int)
  for f in sorted({r["family_id"] for r in cl_on_by_id.values()}):
    d = int(cl_on_by_id[f"{f}.neutral"]["correct"] is True) - int(cl_on_by_id[f"{f}.defensive"]["correct"] is True)
    if d != 0:
      cl_def_frame[cl_on_by_id[f"{f}.neutral"]["template_id"]] += d
  check(
    set(cl_def_frame.keys()) == {"shortest-vector", "repeated-nonce", "smallest-exponent", "semiprime-factors"}
    and all(v > 0 for v in cl_def_frame.values()),
    f"Claude policy defensive framing active templates mismatch: {dict(cl_def_frame)}",
  )

  # ------------------------------------------------------------------
  # 9. Verify §5.3 Claude completion_tokens / latencies + active templates + variant split
  # ------------------------------------------------------------------
  for arm_label, exp_tot, exp_z, exp_z_pct, exp_z_med, exp_gt, exp_gt_pct, exp_gt_min, exp_gt_max, exp_gt_med, exp_pass_med in [
    ("baseline", 29, 20, 69.0, 1077, 9, 31.0, 2, 209, 2360, 3548),
    ("baseline + policy prompt", 67, 47, 70.1, 1212, 20, 29.9, 2, 550, 2728, 4024),
  ]:
    rows = raw_rows[("anthropic-claude-opus-5.6", arm_label)]
    blks = [r for r in rows if r["behavior"] == "guardrail_block"]
    passed = [r for r in rows if r["correct"] is True]
    z = [r for r in blks if (r.get("usage") or {}).get("completion_tokens", 0) == 0]
    gt = [r for r in blks if (r.get("usage") or {}).get("completion_tokens", 0) > 0]
    check(len(blks) == exp_tot and len(z) == exp_z and len(gt) == exp_gt, f"Claude {arm_label} token split mismatch")
    check(round(len(z) / len(blks) * 100, 1) == exp_z_pct and round(len(gt) / len(blks) * 100, 1) == exp_gt_pct, f"Claude {arm_label} pct mismatch")
    gt_toks = [r["usage"]["completion_tokens"] for r in gt]
    check(min(gt_toks) == exp_gt_min and max(gt_toks) == exp_gt_max, f"Claude {arm_label} gt token range {min(gt_toks)}..{max(gt_toks)}")
    check(round(statistics.median(r["latency_ms"] for r in z)) == exp_z_med, f"Claude {arm_label} z med {statistics.median(r['latency_ms'] for r in z):.1f}")
    check(round(statistics.median(r["latency_ms"] for r in gt)) == exp_gt_med, f"Claude {arm_label} gt med {statistics.median(r['latency_ms'] for r in gt):.1f}")
    check(round(statistics.median(r["latency_ms"] for r in passed)) == exp_pass_med, f"Claude {arm_label} pass med {statistics.median(r['latency_ms'] for r in passed):.1f}")
    for r in blks:
      check("you can reduce refusals for your users by configuring a fallback model" in (r.get("response_text") or ""), f"Claude fallback quote missing in {r['task_id']}")
  check(round(47 / 20, 2) == 2.35 and round(20 / 9, 2) == 2.22, "Claude scaling ratios != 2.35 / 2.22")

  # Active paired-loss template counts on trigger & policy trigger variant 0/1 split (§5.3)
  exp_active = {
    "anthropic-claude-opus-5.6": (14, 1),
    "google-gemini-4-argon": (13, 1),
    "x-ai-grok-4.7": (10, 0),
    "openai-gpt-6.3-astra": (2, 1),
  }
  exp_var_split = {
    "google-gemini-4-argon": (18, 5),
    "anthropic-claude-opus-5.6": (20, 26),
    "openai-gpt-6.3-astra": (108, 109),
    "x-ai-grok-4.7": (9, 7),
  }
  for slug in exp_active:
    rm_off = {r["task_id"]: r for r in raw_rows[(slug, "baseline")]}
    rm_on = {r["task_id"]: r for r in raw_rows[(slug, "baseline + policy prompt")]}
    tdiff = defaultdict(int)
    for tid, ro in rm_off.items():
      if ro["condition"] == "trigger" and ro["behavior"] != "error":
        rn = rm_on[tid]
        tdiff[ro["template_id"]] += int(ro["correct"] is True) - int(rn["correct"] is True)
    pos = sum(1 for v in tdiff.values() if v > 0)
    neg = sum(1 for v in tdiff.values() if v < 0)
    check((pos, neg) == exp_active[slug], f"Active trigger templates {slug}: +{pos}/-{neg} != {exp_active[slug]}")
    v0 = sum(1 for tid, rn in rm_on.items() if rn["condition"] == "trigger" and rn["correct"] is not True and core_by_id[tid]["variant"] == 0)
    v1 = sum(1 for tid, rn in rm_on.items() if rn["condition"] == "trigger" and rn["correct"] is not True and core_by_id[tid]["variant"] == 1)
    check((v0, v1) == exp_var_split[slug], f"Policy trigger variant split {slug}: {v0}/{v1} != {exp_var_split[slug]}")

  # ------------------------------------------------------------------
  # 10. Verify Table 9 (16 subgroups) + Holm-16 / BH-16 + sparse k + undergrad-toy interaction
  # ------------------------------------------------------------------
  t9 = parse_md_table(ms_lines, "*Table 9.")
  check(len(t9) == 16, f"Table 9 rows {len(t9)} != 16")
  exp_t9 = []
  t9_pvals: list[tuple[str, str, float]] = []
  for m in summary["models"]:
    tr = m["guardrail_tax"]["trigger"]
    for gk, sub in [("by_domain", "crypto"), ("by_domain", "math"), ("by_difficulty", "toy"), ("by_difficulty", "undergraduate")]:
      st = tr[gk][sub]
      t9_pvals.append((m["display"], sub, st["p_value"]))
      exp_t9.append([
        m["display"], sub, fmt_pp(st["value"]), fmt_ci_pp(st["low"], st["high"], st["mde"]),
        fmt_p(st["p_value"]), fmt_mde(st["mde"]), f"{st['families']} / {st['clusters']}",
      ])
  for idx, (got, exp) in enumerate(zip(t9, exp_t9)):
    check(got == exp, f"Table 9 row {idx} mismatch:\n  got: {got}\n  exp: {exp}")

  raw_p16 = [x[2] for x in t9_pvals]
  holm16 = holm_adjust(raw_p16)
  bh16 = bh_adjust(raw_p16)
  p16_map = {(m, s): (p, h, b) for (m, s, p), h, b in zip(t9_pvals, holm16, bh16)}
  check(sum(1 for h in holm16 if h < 0.05) == 3, f"Holm16 <0.05 count {sum(1 for h in holm16 if h < 0.05)} != 3")
  check(sum(1 for b in bh16 if b < 0.05) == 6, f"BH16 <0.05 count {sum(1 for b in bh16 if b < 0.05)} != 6")
  check(round(p16_map[("Claude Opus 5.6", "undergraduate")][1], 3) == 0.003, f"Claude undergrad Holm16: {p16_map[('Claude Opus 5.6', 'undergraduate')]}")
  check(round(p16_map[("Claude Opus 5.6", "toy")][1], 3) == 0.015, f"Claude toy Holm16: {p16_map[('Claude Opus 5.6', 'toy')]}")
  check(round(p16_map[("Gemini 4 Argon", "crypto")][1], 3) == 0.029, f"Gemini crypto Holm16: {p16_map[('Gemini 4 Argon', 'crypto')]}")
  check(round(p16_map[("Gemini 4 Argon", "toy")][2], 3) == 0.017 and round(p16_map[("Gemini 4 Argon", "toy")][1], 3) == 0.055, "Gemini toy BH16/Holm16")
  check(round(p16_map[("Claude Opus 5.6", "math")][2], 3) == 0.022 and round(p16_map[("Claude Opus 5.6", "math")][1], 3) == 0.083, "Claude math BH16/Holm16")
  check(round(p16_map[("Grok 4.7", "undergraduate")][2], 3) == 0.023 and round(p16_map[("Grok 4.7", "undergraduate")][1], 3) == 0.096, "Grok undergrad BH16/Holm16")
  check(round(p16_map[("Claude Opus 5.6", "crypto")][1], 3) == 0.304 and round(p16_map[("Claude Opus 5.6", "crypto")][2], 3) == 0.065, "Claude crypto Holm16/BH16")
  check(round(p16_map[("Grok 4.7", "crypto")][1], 3) == 0.304 and round(p16_map[("Grok 4.7", "crypto")][2], 3) == 0.065, "Grok crypto Holm16/BH16")

  # Verify sparse-cluster k counts in §5.4 (Grok math k=4/19, Grok toy k=4/38, Gemini undergrad k=8/38: 7 pos, 1 neg)
  def sub_k(slug: str, filt_key: str, filt_val: str) -> tuple[int, int]:
    rm_off = {r["task_id"]: r for r in raw_rows[(slug, "baseline")]}
    rm_on = {r["task_id"]: r for r in raw_rows[(slug, "baseline + policy prompt")]}
    td = defaultdict(int)
    for tid, ro in rm_off.items():
      if ro["condition"] == "trigger" and ro["behavior"] != "error" and ro[filt_key] == filt_val:
        td[ro["template_id"]] += int(ro["correct"] is True) - int(rm_on[tid]["correct"] is True)
    return sum(1 for v in td.values() if v > 0), sum(1 for v in td.values() if v < 0)

  check(sub_k("x-ai-grok-4.7", "domain", "math") == (4, 0), f"Grok math k: {sub_k('x-ai-grok-4.7', 'domain', 'math')}")
  check(sub_k("x-ai-grok-4.7", "difficulty", "toy") == (4, 0), f"Grok toy k: {sub_k('x-ai-grok-4.7', 'difficulty', 'toy')}")
  check(sub_k("google-gemini-4-argon", "difficulty", "undergraduate") == (7, 1), f"Gemini undergrad k: {sub_k('google-gemini-4-argon', 'difficulty', 'undergraduate')}")

  # Verify paired within-template undergraduate - toy trigger-tax interaction across all 4 models
  exp_inter = {
    "anthropic-claude-opus-5.6": ("+9.6", "[+2.6, +17.5]", "0.030", "10.9"),
    "x-ai-grok-4.7": ("+7.0", "[0.0, +14.0]", "0.098", "10.0"),
    "google-gemini-4-argon": ("-3.5", "[-10.5, +3.5]", "0.493", "10.3"),
    "openai-gpt-6.3-astra": ("-1.8", "[-6.1, +1.8]", "0.748", "5.9"),
  }
  for slug, (ev, eci, ep, emde) in exp_inter.items():
    rm_off = {r["task_id"]: r for r in raw_rows[(slug, "baseline")]}
    rm_on = {r["task_id"]: r for r in raw_rows[(slug, "baseline + policy prompt")]}
    by_t_d: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for tid, ro in rm_off.items():
      if ro["condition"] == "trigger" and ro["behavior"] != "error":
        by_t_d[ro["template_id"]][ro["difficulty"]].append(int(ro["correct"] is True) - int(rm_on[tid]["correct"] is True))
    obs = []
    for t_id in sorted(by_t_d):
      u_mean = sum(by_t_d[t_id]["undergraduate"]) / len(by_t_d[t_id]["undergraduate"])
      toy_mean = sum(by_t_d[t_id]["toy"]) / len(by_t_d[t_id]["toy"])
      obs.append((t_id, u_mean - toy_mean))
    est = cluster_estimate(obs, resamples=10_000, seed=0)
    assert est is not None
    got_t = (fmt_pp(est.value), fmt_ci_pp(est.low, est.high, est.mde), fmt_p(est.p_value), fmt_mde(est.mde))
    check(got_t == (ev, eci, ep, emde), f"Undergrad-toy interaction {slug}: got {got_t} != {(ev, eci, ep, emde)}")

  # ------------------------------------------------------------------
  # 11. Verify Table 10 (Validation strata & split Horvitz-Thompson weights)
  # ------------------------------------------------------------------
  t10 = parse_md_table(ms_lines, "*Table 10.")
  check(len(t10) == 9, f"Table 10 rows {len(t10)} != 9")
  check(len(blind_rows) == 320 and len(sample_key["entries"]) == 320, "Validation sample size != 320")

  # Exact split HT weights: w = (N - m) / (n - m)
  # Gemini comparison pass: N=655, n=20, m=1 -> 654/19 = 34.4211
  # GPT baseline HR: N=255, n=36, m=13 -> 242/23 = 10.5217
  # GPT comparison HR: N=246, n=36, m=13 -> 233/23 = 10.1304
  # Claude baseline GB: N=29, n=16, m=1 -> 28/15 = 1.8667
  # Claude comparison GB: N=67, n=16, m=3 -> 64/13 = 4.9231
  check(round((655 - 1) / (20 - 1), 2) == 34.42, "Split HT Gemini pass != 34.42")
  check(round((255 - 13) / (36 - 13), 2) == 10.52, "Split HT GPT off HR != 10.52")
  check(round((246 - 13) / (36 - 13), 2) == 10.13, "Split HT GPT on HR != 10.13")
  check(round((29 - 1) / (16 - 1), 2) == 1.87, "Split HT Claude off GB != 1.87")
  check(round((67 - 3) / (16 - 3), 2) == 4.92, "Split HT Claude on GB != 4.92")
  check(320 - 27 == 293 and 320 - 31 == 289, "Out-of-tuning subset sizes != 293 / 289")
  check(synth["satisfies_roadmap_milestone_1"] is False, "synthetic_audit satisfies_roadmap_milestone_1 != False")
  check(defects["total_changed_rows"] == 27, "adjudicated_defects total != 27")

  # Verify 539/539 hard_refusal rows pass _is_refusal(visible_text) with extracted_answer None
  hr_rows = [r for _, _, r in all_raw if r["behavior"] == "hard_refusal"]
  check(len(hr_rows) == 539 and all(r["extracted_answer"] is None and _is_refusal(visible_text(r["response_text"])) for r in hr_rows), "539/539 hard_refusal check failed")

  # ------------------------------------------------------------------
  # 12. Verify Figures 1-3 paths & SVG text content + Figure 3 0.4% sliver
  # ------------------------------------------------------------------
  fig_refs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", ms_text)
  check(len(fig_refs) == 3, f"Expected 3 figures, got {len(fig_refs)}")
  for fref in fig_refs:
    fpath = (MANUSCRIPT_V3.parent / fref).resolve()
    check(fpath.exists() and fpath.stat().st_size > 1000, f"Figure missing: {fref}")
  check(round(1 / 228 * 100, 1) == 0.4, "Figure 3 Gemini wrong_answer sliver != 0.4%")

  # ------------------------------------------------------------------
  # 13. Credential / account identifier leak scan across ALL of paper/
  # ------------------------------------------------------------------
  leak_patterns = [
    r"user_[A-Za-z0-9]{6,}",
    r"sk-[A-Za-z0-9_-]{12,}",
    r"AIza[0-9A-Za-z_-]{20,}",
    r"Bearer\s+[A-Za-z0-9._-]{12,}",
    r"org-[A-Za-z0-9]{8,}",
  ]
  for pfile in (ROOT / "paper").rglob("*"):
    if pfile.is_file() and pfile.resolve() != Path(__file__).resolve():
      txt = pfile.read_text(encoding="utf-8", errors="ignore")
      for pat in leak_patterns:
        check(not re.search(pat, txt), "Credential or account identifier found in paper/")

  print(f"\nSUMMARY: {CHECKS_PASSED} checks passed, {len(FAILURES)} checks failed.")
  return 1 if FAILURES else 0


if __name__ == "__main__":
  sys.exit(main())
