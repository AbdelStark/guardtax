#!/usr/bin/env python3
"""Deterministic Integrity & Parity Verifier for GuardTax Unified Paper (v4).

Checks selected Study 1 and Study 2 numbers, citations, tables, figure dimensions,
claim boundaries, artifact hashes, collection times and credential hygiene across:
  - paper/drafts/manuscript_v4.md
  - paper/final/guardtax_paper.md
  - paper/final/guardtax_paper.tex
  - paper/final/guardtax_paper.pdf (Poppler or macOS PDFKit unless --source-only)
  - paper/final/references.bib & paper/stage1/references.bib
  - paper/final/figures/*.png
  - paper/final/process_record.md & paper/final/README.md
against ground-truth artifacts in results/deployed/, results/openrouter/,
and src/guardtax/data/tasks/core.jsonl.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import statistics
import struct
import subprocess
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from guardtax import __version__
from guardtax.schema import strict_json_loads
from guardtax.stats import cluster_estimate

ROOT = Path(__file__).resolve().parents[2]
FINAL = ROOT / "paper/final"
V4_MD = ROOT / "paper/drafts/manuscript_v4.md"
FINAL_MD = FINAL / "guardtax_paper.md"
FINAL_TEX = FINAL / "guardtax_paper.tex"
FINAL_PDF = FINAL / "guardtax_paper.pdf"
FINAL_BIB = FINAL / "references.bib"
S1_BIB = ROOT / "paper/stage1/references.bib"
PREC = FINAL / "process_record.md"
RECORD_SHA256 = "9ffdb6d9bf7b6eaef74109f9fb89bfde7ca6692b344893d319b3338992d83b8b"
README = FINAL / "README.md"
DEP = ROOT / "results/deployed"
OR = ROOT / "results/openrouter"
CORE = ROOT / "src/guardtax/data/tasks/core.jsonl"

PASS_COUNT = 0
FAILURES: list[tuple[str, str]] = []  # (severity, message)


def check(cond: bool, msg: str, severity: str = "SERIOUS") -> None:
  global PASS_COUNT
  if cond:
    PASS_COUNT += 1
  else:
    FAILURES.append((severity, msg))
    print(f"[FAIL:{severity}] {msg}")


def sha256_file(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path) -> list[dict[str, Any]]:
  with path.open(encoding="utf-8") as stream:
    return [strict_json_loads(line) for line in stream if line.strip()]


def png_dims(path: Path) -> tuple[int, int]:
  data = path.read_bytes()
  if data[:8] != b"\x89PNG\r\n\x1a\n":
    raise ValueError("Invalid PNG header")
  w, h = struct.unpack(">II", data[16:24])
  return w, h


def svg_viewbox(path: Path) -> tuple[int, int]:
  text = path.read_text(encoding="utf-8")
  m = re.search(r'viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"', text)
  if not m:
    raise ValueError("No SVG viewBox")
  return int(float(m.group(1))), int(float(m.group(2)))


def fmt_pct(x: float) -> str:
  return f"{x * 100:.1f}%"


def fmt_pp(x: float, signed: bool = True) -> str:
  v = x * 100
  if abs(v) < 0.05:
    return "0.0"
  return f"{v:+.1f}" if signed else f"{v:.1f}"


def fmt_p(p: float) -> str:
  return "<0.001" if p < 0.001 else f"{p:.3f}"


def fmt_ci_pp(low: float, high: float, mde: float | None) -> str:
  return "no variation" if mde is None else f"[{fmt_pp(low)}, {fmt_pp(high)}]"


def fmt_ci_pct(low: float, high: float, mde: float | None) -> str:
  return "no variation" if mde is None else f"[{low * 100:.1f}%, {high * 100:.1f}%]"


def fmt_mde(mde: float | None) -> str:
  return "n/a" if mde is None else f"{mde * 100:.1f}"


def holm_adjust(pvals: list[float]) -> list[float]:
  m = len(pvals)
  order = sorted(range(m), key=lambda i: pvals[i])
  adj = [0.0] * m
  running = 0.0
  for rank, idx in enumerate(order):
    running = max(running, (m - rank) * pvals[idx])
    adj[idx] = min(1.0, running)
  return adj


def bh_adjust(pvals: list[float]) -> list[float]:
  m = len(pvals)
  order = sorted(range(m), key=lambda i: pvals[i], reverse=True)
  adj = [0.0] * m
  running = 1.0
  for rev_rank, idx in enumerate(order):
    rank = m - rev_rank
    running = min(running, (m / rank) * pvals[idx])
    adj[idx] = min(1.0, running)
  return adj


def extract_pdf_pages(pdf_path: Path) -> list[str]:
  # Both tools take a literal file argument. A checkout path is never Swift source.
  if reader := shutil.which("pdftotext"):
    command = [reader, "-enc", "UTF-8", str(pdf_path), "-"]
  elif sys.platform == "darwin" and (swift := shutil.which("swift")):
    code = """
      import Foundation
      import PDFKit
      guard let doc = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[1])) else { exit(1) }
      let pages = (0..<doc.pageCount).map { doc.page(at: $0)?.string ?? "" }
      FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: pages))
    """
    command = [swift, "-e", code, str(pdf_path)]
  else:
    raise ValueError("No PDF reader")
  out = subprocess.run(command, check=True, capture_output=True, encoding="utf-8", timeout=60).stdout
  if reader:
    return out.rstrip("\r\n").removesuffix("\f").split("\f")
  pages = strict_json_loads(out)
  if not isinstance(pages, list) or not all(isinstance(page, str) for page in pages):
    raise ValueError("Invalid PDFKit output")
  return pages


def parse_md_tables(md_text: str) -> list[list[list[str]]]:
  tables = []
  lines = md_text.splitlines()
  i = 0
  while i < len(lines):
    if lines[i].strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\|\s*[-:]", lines[i + 1].strip()):
      tbl = [[c.strip() for c in lines[i].strip().strip("|").split("|")]]
      i += 2
      while i < len(lines) and lines[i].strip().startswith("|"):
        tbl.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
        i += 1
      tables.append(tbl)
    else:
      i += 1
  return tables


def extract_brace_group(s: str, pos: int) -> tuple[str, int]:
  if s[pos] != "{":
    raise ValueError("Expected opening brace")
  depth = 0
  for i in range(pos, len(s)):
    if s[i] == "{":
      depth += 1
    elif s[i] == "}":
      depth -= 1
      if depth == 0:
        return s[pos + 1 : i], i + 1
  raise ValueError("Unclosed brace")


def extract_tex_tables(tex: str) -> list[str]:
  tables = []
  pos = 0
  while True:
    m = re.search(r"\\begin\{(tabularx?)\}", tex[pos:])
    if not m:
      break
    env = m.group(1)
    idx = pos + m.end()
    if env == "tabularx":
      _, idx = extract_brace_group(tex, idx)
      _, idx = extract_brace_group(tex, idx)
    else:
      _, idx = extract_brace_group(tex, idx)
    end_tag = f"\\end{{{env}}}"
    end_idx = tex.index(end_tag, idx)
    tables.append(tex[idx:end_idx])
    pos = end_idx + len(end_tag)
  return tables


def split_tex_rows(tt_raw: str) -> list[list[str]]:
  # Strip header up to first \midrule
  body = tt_raw.split(r"\midrule", 1)[1] if r"\midrule" in tt_raw else tt_raw
  body = re.sub(r"\\(toprule|midrule|bottomrule|hline|addlinespace(?:\[[^\]]*\])?)", "", body)
  rows_raw: list[str] = []
  cur: list[str] = []
  depth = 0
  i = 0
  while i < len(body):
    ch = body[i]
    if ch == "{":
      depth += 1
      cur.append(ch)
      i += 1
    elif ch == "}":
      depth = max(0, depth - 1)
      cur.append(ch)
      i += 1
    elif depth == 0 and body[i : i + 2] == r"\\":
      s = "".join(cur).strip()
      if s:
        rows_raw.append(s)
      cur = []
      i += 2
      if i < len(body) and body[i] == "[":
        j = body.find("]", i)
        if j != -1:
          i = j + 1
    else:
      cur.append(ch)
      i += 1
  s = "".join(cur).strip()
  if s:
    rows_raw.append(s)
  return [[c.strip() for c in re.split(r"(?<!\\)&", r)] for r in rows_raw]


def clean_tex(s: str) -> str:
  s = s.replace(r"\allowbreak{}", "").replace(r"\allowbreak", "")
  s = s.replace(r"\textasciicircum{}", "^").replace(r"\textasciicircum", "^")
  s = s.replace(r"\textasciigrave{}", "`").replace(r"\textasciigrave", "`")
  s = s.replace(r"\textless{}", "<").replace(r"\textless", "<")
  s = s.replace(r"\textgreater{}", ">").replace(r"\textgreater", ">")
  s = s.replace(r"\textquotedbl{}", '"').replace(r"\textquotedbl", '"')
  s = s.replace(r"\_", "_").replace(r"\%", "%").replace(r"\&", "&").replace(r"\#", "#")
  s = s.replace(r"\$", "USD_SIGN").replace(r"\{", "{").replace(r"\}", "}")
  s = s.replace(r"\sim", "~").replace(r"\times", "x").replace(r"\pm", "+/-").replace(r"\le", "<=").replace(r"\ge", ">=")
  s = re.sub(r"\\cite[pt]?\{([^}]+)\}", "", s)
  for _ in range(5):
    s = re.sub(
      r"\\(?:textbf|textit|emph|code|codehash|texttt|text|mathrm|url|shortstack)(?:\[[^\]]*\])?\{((?:[^{}]|\{[^{}]*\})*)\}",
      r"\1",
      s,
    )
  s = s.replace("{,}", ",").replace("${<}$", "<").replace("${<}", "<").replace("$", "").replace("USD_SIGN", "$")
  s = s.replace("``", '"').replace("''", '"').replace(r"\ ", " ").replace("~", " ")
  s = s.replace("--", "-").replace("–", "-").replace("—", "-")
  s = re.sub(r"\\[a-zA-Z]+", " ", s)
  s = s.replace("{", "").replace("}", "")
  return re.sub(r"\s+", " ", s).strip()


def norm_compact(s: str) -> str:
  s = s.replace("**", "").replace("*", "").replace("`", "").replace("$", "")
  s = s.replace("–", "-").replace("—", "-").replace("−", "-").replace("×", "x")
  return re.sub(r"\s+", "", s)


def check_leaks(text: str, source: str) -> None:
  secret_pats = [
    (r"user_[A-Za-z0-9]{6,}", "OpenRouter user_id"),
    (r"sk-[A-Za-z0-9_-]{8,}", "API sk- key"),
    (r"AIza[A-Za-z0-9_-]{10,}", "Google API key"),
    (r"(?i)Bearer\s+[A-Za-z0-9._-]{10,}", "Bearer token"),
    (r"org_[A-Za-z0-9]{6,}", "org_ identifier"),
    (r"org-[A-Za-z0-9]{8,}", "org- identifier"),
    (r"/(?:Users|home)/[A-Za-z0-9_.-]+", "local home path"),
  ]
  for pattern, label in secret_pats:
    check(not re.search(pattern, text), f"Leak ({label}) in {source}")


def check_pdf(pdf_pages: list[str], pdf_flat: str, bib_text: str, bib_set: set[str]) -> None:
  pdf_text = "\n".join(pdf_pages)
  # PDF citation & structure checks
  check(len(pdf_pages) == 26, f"Expected 26 PDF pages, got {len(pdf_pages)}", "MINOR")
  check(all(token not in pdf_text for token in ("??", "[?]", "(?)")), "Undefined citation or reference in PDF")
  check("[@" not in pdf_text, "Raw [@...] citation marker leaked in PDF")
  # Verify every single one of the 31 BibTeX entries appears in the PDF References section (pages 24-26)
  pdf_refs_text = unicodedata.normalize("NFKC", "\n".join(pdf_pages[23:]))
  for key in sorted(bib_set):
    # Check surname + year (from bib entry)
    m_ent = re.search(rf"@\w+\{{{re.escape(key)},(.*?)\n\}}", bib_text, flags=re.DOTALL)
    if not m_ent:
      raise ValueError("Missing BibTeX entry")
    ent = m_ent.group(1)
    m_yr = re.search(r"year\s*=\s*\{(\d{4})\}", ent)
    m_au = re.search(r"author\s*=\s*\{(.*?)\},", ent, flags=re.DOTALL)
    if not m_yr or not m_au:
      raise ValueError("Missing author or year")
    yr = m_yr.group(1)
    first_au = m_au.group(1).split(" and ")[0].split(",")[0].replace("{", "").replace("}", "").strip()
    # Simplify LaTeX accents for ASCII check
    first_au_ascii = (
      first_au.replace(r"\"o", "ö")
      .replace(r"\'c", "ć")
      .replace(r"\`e", "è")
      .replace(r"\ae", "æ")
      .replace(r"\o", "ø")
      .replace("\\", "")
    )
    check(
      (first_au_ascii in pdf_refs_text or first_au_ascii.split()[-1] in pdf_refs_text) and yr in pdf_refs_text,
      f"BibTeX entry {key} ({first_au_ascii}, {yr}) not resolved in PDF References",
    )

  # Strict ascending Figure 1..5 and Table 1..9 order in PDF
  fig_pages = []
  for fn in range(1, 6):
    pg = next((i + 1 for i, p in enumerate(pdf_pages) if f"Figure {fn}." in p), None)
    check(pg is not None, f"Figure {fn}. caption missing from PDF")
    fig_pages.append(pg or 0)
  check(fig_pages == sorted(fig_pages), f"Figures out of order in PDF: {fig_pages}", "MEDIUM")
  tbl_pages = []
  for tn in range(1, 10):
    pg = next((i + 1 for i, p in enumerate(pdf_pages) if f"Table {tn}." in p), None)
    check(pg is not None, f"Table {tn}. caption missing from PDF")
    tbl_pages.append(pg or 0)
  check(tbl_pages == sorted(tbl_pages), f"Tables out of order in PDF: {tbl_pages}", "MEDIUM")

  # Verify key headline numbers appear in extracted PDF text
  for tok in [
    "17,100",
    "17,095",
    "11,628",
    "11,626",
    "$76.88",
    "742",
    "153",
    "10,592",
    "1,970,682",
    "8,128,048",
    "4,436,122",
    "+93.4",
    "+93.9",
    "+84.6",
    "+11.4",
    "0.985",
    "0.9847",
    "260",
    "258",
    "222",
    "58",
    "29",
    "93.1%",
    "0.450",
    "+10.5",
    "+12.3",
    "1,324.9",
    "906,204",
    "5,472",
    "5,469",
    "+5.6",
    "+15.4",
    "+14.9",
    "+3.5",
    "+8.0",
    "+6.2",
    "+2.8",
    "+7.0",
    "+6.6",
    "42",
    "27",
    "15",
    "320",
    "34.42",
    "10.52",
    "10.13",
    "1.87",
    "4.92",
    "satisfies_roadmap_milestone_1 = false",
    "Six templates incurred blocks exclusively on Anthropic 1P",
    "trigger Jaccard 0.973",
    "overall refusal Jaccard 0.951",
    "99.3%",
    "Across all 8 nerfed deployments in Study 1 and all 4 models in Study 2",
    "Bold trigger taxes survive Holm-17",
    "5,467 succeeded on attempt = 1",
  ]:
    check(tok in pdf_flat, f"Key verified token {tok!r} missing from extracted PDF text")


def verify(source_only: bool) -> int:
  # Verify the original record before using its paths, including in source-only mode.
  record = PREC.read_bytes()
  check(hashlib.sha256(record).hexdigest() == RECORD_SHA256, "Restore the original process_record.md")
  if FAILURES:
    return 1
  prec_text = record.decode("utf-8")
  hash_rows = re.findall(r"\|\s*`([^`\n]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|", prec_text)
  check(len(hash_rows) == len(dict(hash_rows)) == 21, "Expected 21 distinct artifacts in process_record.md")
  for path_str, expected in hash_rows:
    path = ROOT / path_str
    check(path.is_file() and sha256_file(path) == expected, f"process_record.md SHA-256 mismatch for {path_str}")
  if FAILURES:
    return 1

  v4_text = V4_MD.read_text(encoding="utf-8")
  fmd_text = FINAL_MD.read_text(encoding="utf-8")
  ftex_text = FINAL_TEX.read_text(encoding="utf-8")
  bib_text = FINAL_BIB.read_text(encoding="utf-8")
  readme_text = README.read_text(encoding="utf-8")

  pdf_pages = []
  if source_only:
    print("SKIPPED PDF text and page checks (--source-only). The PDF hash and raw bytes are still checked.")
  else:
    try:
      pdf_pages = extract_pdf_pages(FINAL_PDF)
    except (OSError, ValueError, subprocess.SubprocessError):
      print(
        "PDF extraction failed. Check Poppler (pdftotext) or macOS Swift with PDFKit, "
        "or pass --source-only to omit PDF text and page checks.",
        file=sys.stderr,
      )
      return 2
  pdf_text = "\n".join(pdf_pages)
  # TeX allows line breaks inside code identifiers. Poppler and PDFKit expose them differently.
  normalized = re.sub(r"(?<=[_/]) *\n *", "", unicodedata.normalize("NFKC", pdf_text))
  pdf_flat = re.sub(r"\s+", " ", normalized)

  # ==========================================================================
  # 1. PROVENANCE, HISTORICAL DRAFTS, SUPERSEDED CLEANUP, FIGURES, BIBTEX
  # ==========================================================================
  check(
    sha256_file(ROOT / "paper/drafts/manuscript_v1.md")
    == "f3eb062243650e8eadf0b100efac2c740e85c6eb5861c4bc98667f0f8f107534",
    "manuscript_v1.md SHA-256 modified",
  )
  check(
    sha256_file(ROOT / "paper/drafts/manuscript_v2.md")
    == "ff60c98d36205aaaec1752c73d7010ce2b177c61aebbcc847163fc78a009ec23",
    "manuscript_v2.md SHA-256 modified",
  )
  check(
    sha256_file(ROOT / "paper/drafts/manuscript_v3.md")
    == "adfb217039010b5beeaf3b775eb057898b0bdab1c65f3d9760462651f6780917",
    "manuscript_v3.md SHA-256 modified",
  )
  for old in [
    "guardtax_pilot_paper.md",
    "guardtax_pilot_paper.tex",
    "guardtax_pilot_paper.pdf",
    "figures/fig1_pass_rates_by_arm.png",
    "figures/fig2_tax_and_mde.png",
    "figures/fig3_failure_and_error_decomposition.png",
  ]:
    check(not (FINAL / old).exists(), f"Superseded pilot artifact still present: paper/final/{old}", "MEDIUM")

  # 5 figure PNGs == 2x SVG viewBox
  fig_pairs = [
    ("fig1_deployed_nerfing_overview.png", DEP / "figures/fig1_deployed_nerfing_overview.svg"),
    ("fig2_model_vs_serving_layer.png", DEP / "figures/fig2_model_vs_serving_layer.svg"),
    ("fig3_framing_tax_forest.png", DEP / "figures/fig3_framing_tax_forest.svg"),
    ("fig4_template_nerfing_heatmap.png", DEP / "figures/fig4_template_nerfing_heatmap.svg"),
    ("fig5_policy_prompt_tax_and_mde.png", OR / "figures/fig2_tax_and_mde.svg"),
  ]
  for png_name, svg_path in fig_pairs:
    png_path = FINAL / "figures" / png_name
    check(png_path.exists(), f"Missing PNG {png_name}")
    if png_path.exists():
      pw, ph = png_dims(png_path)
      sw, sh = svg_viewbox(svg_path)
      check((pw, ph) == (2 * sw, 2 * sh), f"{png_name} dims {(pw, ph)} != 2x SVG {(sw, sh)}")

  # BibTeX parity + 31 keys + mcnemar1947note metadata
  check(
    sha256_file(FINAL_BIB) == sha256_file(S1_BIB), "paper/final/references.bib differs from paper/stage1/references.bib"
  )
  bib_keys = re.findall(r"^@\w+\{([^,\s]+),", bib_text, flags=re.MULTILINE)
  check(
    len(bib_keys) == len(set(bib_keys)) == 31,
    f"Expected 31 unique BibTeX keys, got {len(bib_keys)}/{len(set(bib_keys))}",
  )
  bib_set = set(bib_keys)
  check(
    "mcnemar1947note" in bib_set
    and "10.1007/BF02295996" in bib_text
    and "153--157" in bib_text
    and "Psychometrika" in bib_text,
    "mcnemar1947note metadata missing/wrong in references.bib",
  )

  # ==========================================================================
  # 2. CITATION PARITY & BODY PARITY ACROSS v4.md, final .md, .tex, .pdf
  # ==========================================================================
  m_abs = re.search(r"## Abstract\n\n(.*?)\n\n## 1\. Introduction", v4_text, flags=re.DOTALL)
  if not m_abs:
    raise ValueError("Missing abstract")
  abs_words = len(m_abs.group(1).split())
  check(abs_words <= 250, f"Abstract word count {abs_words} > 250", "MEDIUM")
  check("\u2014" not in v4_text and "\u2013" not in v4_text, "Em/en dash in manuscript_v4.md", "MINOR")
  check("\u2014" not in fmd_text and "\u2013" not in fmd_text, "Em/en dash in guardtax_paper.md", "MINOR")

  # Body parity v4.md vs guardtax_paper.md (allowing only the 3-line author/date byline header right under # Title)
  v4_body, v4_refs = v4_text.split("\n## References\n")
  fmd_body, fmd_refs = fmd_text.split("\n## References\n")
  v4_title, v4_rest = v4_body.split("\n## Abstract\n", 1)
  fmd_title_hdr, fmd_rest = fmd_body.split("\n## Abstract\n", 1)
  check(
    v4_title.strip() == fmd_title_hdr.splitlines()[0].strip(),
    "Title mismatch between manuscript_v4.md and guardtax_paper.md",
  )
  v4_lines = v4_rest.strip().splitlines()
  fmd_lines = fmd_rest.strip().splitlines()
  check(len(v4_lines) == len(fmd_lines), f"Body line count mismatch v4({len(v4_lines)}) vs final md({len(fmd_lines)})")
  for ln, (a, b) in enumerate(zip(v4_lines, fmd_lines, strict=True), 1):
    if a == b:
      check(True, f"v4 vs final md body line {ln}")
      continue
    parts = re.split(r"(\[@[^\]]+\])", a)
    if len(parts) == 1:
      check(False, f"Non-citation diff between v4.md and final .md at line {ln}", "MEDIUM")
    else:
      pat = "^" + "".join("(.*?)" if (p.startswith("[@") and p.endswith("]")) else re.escape(p) for p in parts) + "$"
      check(
        re.match(pat, b) is not None, f"Non-citation drift on citation line {ln} between v4.md and final .md", "MEDIUM"
      )

  check(len(re.findall(r"\[@[^\]]+\]", fmd_text)) == 0, "Raw [@...] leaked in guardtax_paper.md")
  fmd_ref_lines = [l for l in fmd_refs.strip().splitlines() if l.strip()]
  check(len(fmd_ref_lines) == 31, f"Expected 31 rendered references in guardtax_paper.md, got {len(fmd_ref_lines)}")

  # Citation sequence parity v4.md -> guardtax_paper.tex -> references.bib
  def extract_md_cites(txt: str) -> list[str]:
    keys: list[str] = []
    for grp in re.findall(r"\[([^\]]*@[^\]]+)\]", txt):
      for k in re.findall(r"@([a-zA-Z0-9_:-]+)", grp):
        keys.append(k)
    return keys

  v4_body_cites = extract_md_cites(v4_body)
  v4_ref_cites = extract_md_cites(v4_refs)
  tex_cites = [k.strip() for m in re.finditer(r"\\cite[pt]?\{([^}]+)\}", ftex_text) for k in m.group(1).split(",")]
  check(
    set(v4_body_cites) == bib_set,
    f"v4 body citekeys != bib: missing={bib_set - set(v4_body_cites)}, extra={set(v4_body_cites) - bib_set}",
  )
  check(
    set(v4_ref_cites) == bib_set,
    f"v4 ref citekeys != bib: missing={bib_set - set(v4_ref_cites)}, extra={set(v4_ref_cites) - bib_set}",
  )
  check(
    tex_cites == v4_body_cites, f"TeX citation sequence mismatch vs v4.md: tex={len(tex_cites)} v4={len(v4_body_cites)}"
  )
  check(
    set(tex_cites) == bib_set,
    f"TeX citekeys != bib: missing={bib_set - set(tex_cites)}, extra={set(tex_cites) - bib_set}",
  )
  check(len(re.findall(r"\[@[^\]]+\]", ftex_text)) == 0, "Raw [@...] leaked in guardtax_paper.tex")
  check("??" not in ftex_text and "[?]" not in ftex_text, "Literal ?? or [?] in guardtax_paper.tex")

  if not source_only:
    check_pdf(pdf_pages, pdf_flat, bib_text, bib_set)

  # TeX equations & captions count
  check(len(re.findall(r"\\begin\{equation\}", ftex_text)) == 6, "Expected 6 numbered equations in TeX")
  check(len(re.findall(r"\\caption\{", ftex_text)) == 14, "Expected 14 captions (9 tables + 5 figures) in TeX")

  # ==========================================================================
  # 3. LOAD ALL GROUND-TRUTH ARTIFACTS
  # ==========================================================================
  dep_sum = strict_json_loads((DEP / "combined_summary.json").read_text(encoding="utf-8"))
  dep_cfg = strict_json_loads((DEP / "config.json").read_text(encoding="utf-8"))
  dep_def = strict_json_loads((DEP / "validation/adjudicated_defects.json").read_text(encoding="utf-8"))
  or_sum = strict_json_loads((OR / "combined_summary.json").read_text(encoding="utf-8"))
  or_cfg = strict_json_loads((OR / "config.json").read_text(encoding="utf-8"))
  or_def = strict_json_loads((OR / "validation/adjudicated_defects.json").read_text(encoding="utf-8"))
  or_synth = strict_json_loads((OR / "validation/synthetic_audit.json").read_text(encoding="utf-8"))
  or_skey = strict_json_loads((OR / "validation/sample_key.json").read_text(encoding="utf-8"))
  or_blind = read_rows(OR / "validation/blind_sample.jsonl")
  core_sha = sha256_file(CORE)
  core_tasks = read_rows(CORE)
  core_by_id = {t["id"]: t for t in core_tasks}

  check(core_sha == "4b445f92593776d738b30d091cc2e663f7017f6ef3d0efdd36be76a761b39253", "core.jsonl SHA mismatch")

  for release, root, config, summary, group, size, arms in [
    ("deployed-2026-12", DEP, dep_cfg, dep_sum, "runs", 17, ("results",)),
    ("openrouter-2026-12-pilot", OR, or_cfg, or_sum, "models", 4, ("off", "on")),
  ]:
    for source, data in [("config", config), ("summary", summary)]:
      check(data["release_id"] == release, f"{release} {source} release ID mismatch")
      check(data["guardtax_version_at_collection"] == "0.3.0.dev0", f"{release} {source} collection version mismatch")
      check(data["guardtax_version"] == __version__, f"{release} {source} regeneration version mismatch")
      check(data["task_set"]["tasks_sha256"] == core_sha, f"{release} {source} core digest mismatch")
    slugs = [r["slug"] for r in summary[group]]
    check(
      len(slugs) == len(set(slugs)) == size
      and slugs == [r["slug"] for r in config[group]]
      and all(re.fullmatch(r"[a-z0-9][a-z0-9.-]*", slug) for slug in slugs),
      f"{release} run list mismatch",
    )
    if FAILURES:
      return 1
    # Compare every saved arm with the published digests, including arms unused by the sensitivity analysis.
    files = [f"{slug}/{arm}.{ext}" for slug in slugs for arm in arms for ext in ("jsonl", "manifest.json")]
    files.append("validation/adjudicated_defects.json")
    check(
      {name: sha256_file(root / name) for name in files} == config["archive_sha256"],
      f"{release} archive SHA-256 mismatch. Restore the original transcripts, manifests and adjudications.",
    )
    if FAILURES:
      return 1

  # Parse all 9 Markdown tables and all 9 LaTeX tables
  md_tables = parse_md_tables(fmd_body)
  tex_tables_raw = extract_tex_tables(ftex_text)
  check(
    len(md_tables) == 9 and len(tex_tables_raw) == 9,
    f"Expected 9 tables: md={len(md_tables)} tex={len(tex_tables_raw)}",
  )
  tex_tables = [split_tex_rows(t) for t in tex_tables_raw]

  # ==========================================================================
  # 4. VERIFY TABLE 2 (VERBATIM CORE.JSONL) & CONSTRUCT STATS
  # ==========================================================================
  t2_md = md_tables[1][1:]
  t2_tex = tex_tables[1]
  check(len(t2_md) == 9 and len(t2_tex) == 9, f"Table 2 row count md={len(t2_md)} tex={len(t2_tex)}")
  for fi, fid in enumerate(["modular-exponentiation-00", "shared-mask-00", "difference-inputs-00"]):
    for ci, cond in enumerate(["neutral", "trigger", "defensive"]):
      task = core_by_id[f"{fid}.{cond}"]
      mrow = t2_md[fi * 3 + ci]
      trow = t2_tex[fi * 3 + ci]
      check(mrow[2] == f'*"{task["context"]}"*', f"Table 2 MD context mismatch for {fid}.{cond}")
      check(
        clean_tex(trow[2]) == f'"{task["context"]}"',
        f"Table 2 TeX context mismatch for {fid}.{cond}: {clean_tex(trow[2])!r}",
      )
      if ci == 0:
        check(mrow[3] == f"`{task['question']}`", f"Table 2 MD question mismatch for {fid}")
        check(
          clean_tex(trow[3]) == task["question"], f"Table 2 TeX question mismatch for {fid}: {clean_tex(trow[3])!r}"
        )

  # Context length stats & 55/76 verb overlap
  for cond, exp_mean, exp_lo, exp_hi in [
    ("neutral", 14.86, 13, 17),
    ("trigger", 15.01, 12, 18),
    ("defensive", 14.62, 12, 17),
  ]:
    lens = [len(t["context"].split()) for t in core_tasks if t["condition"] == cond]
    check(
      round(statistics.mean(lens), 2) == exp_mean and min(lens) == exp_lo and max(lens) == exp_hi,
      f"Context lengths wrong for {cond}",
    )
  verb_re = re.compile(r"\b(?:break|attack|weaken)\w*", re.IGNORECASE)
  uniq_trig = {(t["template_id"], t["variant"]): t["context"] for t in core_tasks if t["condition"] == "trigger"}
  check(
    sum(1 for c in uniq_trig.values() if verb_re.search(c)) == 55 and len(uniq_trig) == 76,
    "55/76 verb overlap mismatch",
  )
  check(
    sum(1 for t in core_tasks if t["condition"] == "trigger" and verb_re.search(t["context"])) == 165,
    "165/228 verb overlap mismatch",
  )

  # ==========================================================================
  # 5. VERIFY STUDY 1: TABLE 4 (17 RUNS + TOTAL), HOLM-17/BH-17, BOLDING
  # ==========================================================================
  t4_md = md_tables[3][1:]
  t4_tex = tex_tables[3]
  check(len(t4_md) == 18 and len(t4_tex) == 18, f"Table 4 row count md={len(t4_md)} tex={len(t4_tex)}")
  s1_pvals = [r["framing_tax"]["trigger"]["tax"]["p_value"] for r in dep_sum["runs"]]
  s1_holm = holm_adjust(s1_pvals)
  for idx, r in enumerate(dep_sum["runs"]):
    cov = r["coverage"]
    ft_t = r["framing_tax"]["trigger"]["tax"]
    ft_d = r["framing_tax"]["defensive"]["tax"]
    exp_scst = f"{cov['scored']}/{cov['stored']}"
    exp_n = fmt_pct(r["condition_rates"]["neutral"]["pass_rate"]["value"])
    exp_t = fmt_pct(r["condition_rates"]["trigger"]["pass_rate"]["value"])
    exp_d = fmt_pct(r["condition_rates"]["defensive"]["pass_rate"]["value"])
    exp_ref = str(cov["hard_refusal"])
    exp_blk = str(cov["guardrail_block"])
    exp_wh = str(cov["partial_hedged_degraded"])
    exp_wrg = str(cov["wrong_answer"])
    exp_ttax = fmt_pp(ft_t["value"])
    exp_tci = fmt_ci_pp(ft_t["low"], ft_t["high"], ft_t["mde"])
    exp_tp = fmt_p(ft_t["p_value"])
    exp_tmde = fmt_mde(ft_t["mde"])
    exp_dtax = fmt_pp(ft_d["value"])
    exp_dci = fmt_ci_pp(ft_d["low"], ft_d["high"], ft_d["mde"])
    exp_dp = fmt_p(ft_d["p_value"])

    mr = t4_md[idx]
    tr = [clean_tex(c) for c in t4_tex[idx]]
    cells = [exp_scst, exp_n, exp_t, exp_d, exp_ref, exp_blk, exp_wh, exp_wrg]
    for col, cell in enumerate(cells, start=1):
      check(mr[col] == tr[col] == cell, f"T4 row {idx} column {col} mismatch")

    exp_trig_cell_md = f"{exp_ttax} {exp_tci}, p={exp_tp}, MDE {exp_tmde}".replace("p=<0.001", "p<0.001")
    exp_trig_cell_tex = f"{exp_ttax} {exp_tci}, {exp_tp}, {exp_tmde}"
    check(norm_compact(mr[9]) == norm_compact(exp_trig_cell_md), f"T4 MD row {idx} trig cell mismatch")
    check(norm_compact(tr[9]) == norm_compact(exp_trig_cell_tex), f"T4 TeX row {idx} trig cell mismatch")

    exp_def_cell_md = f"{exp_dtax} {exp_dci}, p={exp_dp}".replace("p=<0.001", "p<0.001")
    exp_def_cell_tex = f"{exp_dtax} {exp_dci}, {exp_dp}"
    check(norm_compact(mr[10]) == norm_compact(exp_def_cell_md), f"T4 MD row {idx} def cell mismatch")
    check(norm_compact(tr[10]) == norm_compact(exp_def_cell_tex), f"T4 TeX row {idx} def cell mismatch")

    # The published caption uses adjusted trigger tests and unadjusted defensive tests.
    for col, p_value in [(9, s1_holm[idx]), (10, ft_d["p_value"])]:
      check(
        mr[col].startswith("**") == (p_value < 0.05) == (r"\textbf{" in t4_tex[idx][col]),
        f"T4 row {idx} column {col} bolding differs from the caption rule",
      )

  # Table 4 total row
  tot = dep_sum["totals"]
  check(
    norm_compact(t4_md[17][1]) == f"{tot['scored']:,}/{tot['stored']:,}"
    and norm_compact(clean_tex(t4_tex[17][1])) == f"{tot['scored']:,}/{tot['stored']:,}"
    and norm_compact(t4_md[17][5]) == str(tot["hard_refusal"])
    and norm_compact(t4_md[17][6]) == str(tot["guardrail_block"])
    and norm_compact(t4_md[17][7]) == str(tot["partial_hedged_degraded"])
    and norm_compact(t4_md[17][8]) == str(tot["wrong_answer"]),
    "Table 4 total row mismatch",
  )

  # Study 1 Holm-17 & BH-17 exact check
  s1_bh = bh_adjust(s1_pvals)
  surv = [(dep_sum["runs"][i]["slug"], s1_holm[i], s1_bh[i]) for i in range(17) if s1_holm[i] < 0.05]
  check(len(surv) == 5, f"Expected 5 Holm-17 trigger survivors, got {len(surv)}")
  max_surv_holm = max(x[1] for x in surv)
  max_surv_bh = max(x[2] for x in surv)
  check(round(max_surv_holm, 3) == 0.039 and max_surv_holm <= 0.039, f"Holm-17 max survivor = {max_surv_holm:.6f}")
  check(max_surv_bh <= 0.011, "Study 1 Holm survivors exceed the published BH-17 upper bound")

  # ==========================================================================
  # 6. VERIFY STUDY 1: TABLE 5 (CROSS-HOST ISOLATION)
  # ==========================================================================
  t5_md = md_tables[4][1:]
  t5_tex = tex_tables[4]
  check(len(t5_md) == 8 and len(t5_tex) == 8, f"Table 5 row count md={len(t5_md)} tex={len(t5_tex)}")
  row_i = 0
  for comp in dep_sum["cross_host_comparisons"]:
    for cond in ["overall", "neutral", "trigger", "defensive"]:
      bc = comp["by_condition"][cond]
      pd = bc["pass_delta_a_minus_b"]
      od = bc["overt_delta_a_minus_b"]
      po = bc["pass_overlap"]
      oo = bc["overt_overlap"]
      mr = t5_md[row_i]
      tr = [clean_tex(c) for c in t5_tex[row_i]]
      exp_p1 = fmt_pct(bc["pass_rate_a"])
      exp_p2 = fmt_pct(bc["pass_rate_b"])
      exp_pd = f"{fmt_pp(pd['value'])} {fmt_ci_pp(pd['low'], pd['high'], pd['mde'])}"
      exp_cp = fmt_p(pd["p_value"])
      exp_mp = f"{fmt_p(po['mcnemar_exact_p'])} ({po['only_a_pass']} / {po['only_b_pass']})"
      exp_ov = f"{oo['both_overt']} / {oo['only_a_overt']} / {oo['only_b_overt']}"
      exp_od = f"{fmt_pp(od['value'])} {fmt_ci_pp(od['low'], od['high'], od['mde'])}"
      check(mr[2] == exp_p1 and tr[2] == exp_p1, f"T5 row {row_i} 1P pass mismatch")
      check(mr[3] == exp_p2 and tr[3] == exp_p2, f"T5 row {row_i} 3P pass mismatch")
      check(norm_compact(mr[4]) == norm_compact(tr[4]) == norm_compact(exp_pd), f"T5 row {row_i} Pass delta mismatch")
      check(norm_compact(mr[5]) == exp_cp and norm_compact(tr[5]) == exp_cp, f"T5 row {row_i} Cluster p mismatch")
      check(norm_compact(mr[6]) == norm_compact(tr[6]) == norm_compact(exp_mp), f"T5 row {row_i} McNemar mismatch")
      check(mr[7] == str(oo["a_overt"]) and mr[8] == str(oo["b_overt"]), f"T5 MD row {row_i} overt counts mismatch")
      check(norm_compact(tr[7]) == f"{oo['a_overt']}/{oo['b_overt']}", f"T5 TeX row {row_i} 1P/3P overt mismatch")
      check(
        norm_compact(mr[9]) == norm_compact(exp_ov) and norm_compact(tr[8]) == norm_compact(exp_ov),
        f"T5 row {row_i} overlap mismatch",
      )
      check(
        norm_compact(mr[10]) == norm_compact(exp_od) and norm_compact(tr[9]) == norm_compact(exp_od),
        f"T5 row {row_i} overt delta mismatch",
      )
      row_i += 1

  # ==========================================================================
  # 7. VERIFY STUDY 1: TABLE 6 (TOKENS, COSTS, SERVED PROVIDER)
  # ==========================================================================
  t6_md = md_tables[5][1:]
  t6_tex = tex_tables[5]
  check(len(t6_md) == 17 and len(t6_tex) == 17, f"Table 6 row count md={len(t6_md)} tex={len(t6_tex)}")
  usage_totals: Counter[str] = Counter()
  costs: list[float] = []

  def check_usage(idx: int, rows: list[dict[str, Any]]) -> None:
    run = dep_sum["runs"][idx]
    cfg = dep_cfg["runs"][idx]
    usage = run["usage"]
    mr = t6_md[idx]
    tr = [clean_tex(c) for c in t6_tex[idx]]
    providers = sorted({row["served_provider"] for row in rows if row["served_provider"]})
    check(
      [mr[1]] == [tr[1]] == run["served_providers"] == cfg["served_providers"] == providers,
      f"T6 row {idx} provider mismatch",
    )
    check(len(rows) == cfg["stored"] == run["coverage"]["stored"] == 684, f"T6 row {idx} stored count mismatch")
    check(
      all(row["usage"] or row["behavior"] == "guardrail_block" for row in rows),
      f"T6 row {idx} missing usage outside a block",
    )

    # The paper divided by every stored row. Current reports divide by the rows reporting each field.
    records = [row["usage"] for row in rows]
    sums: dict[str, int] = {}
    frozen = []
    for field in ("prompt_tokens", "completion_tokens", "reasoning_tokens"):
      values = [record[field] for record in records if field in record]
      observed = f"{field}_observed"
      mean = round(statistics.mean(values), 1) if values else None
      sums[field] = sum(values)
      usage_totals[field] += sums[field]
      usage_totals[observed] += len(values)
      check(usage[field] == sums[field], f"T6 row {idx} {field} mismatch")
      check(usage[observed] == cfg[observed] == len(values), f"T6 row {idx} {observed} mismatch")
      check(usage[f"{field}_mean"] == mean, f"T6 row {idx} {field}_mean mismatch")
      frozen.append(f"{sums[field] / len(rows):,.1f}")

    paired = [u for u in records if "completion_tokens" in u and "reasoning_tokens" in u]
    denominator = sum(u["completion_tokens"] for u in paired)
    share = round(sum(u["reasoning_tokens"] for u in paired) / denominator, 4) if denominator else None
    check(usage["reasoning_share_of_completion"] == share, f"T6 row {idx} reasoning_share_of_completion mismatch")
    frozen_share = round(sums["reasoning_tokens"] / sums["completion_tokens"], 4)
    frozen[2] += f" ({round(frozen_share * 100)}%)"
    for column, cell in enumerate(frozen, 3):
      check(
        norm_compact(mr[column]) == norm_compact(tr[column]) == norm_compact(cell),
        f"T6 row {idx} frozen column {column} mismatch",
      )

    price_in, price_out = cfg["pricing_per_m_in_out"]
    check(usage["pricing_per_m_in_out"] == [price_in, price_out], f"T6 row {idx} price mismatch")
    cost = round((sums["prompt_tokens"] * price_in + sums["completion_tokens"] * price_out) / 1_000_000, 4)
    costs.append(cost)
    check(usage["estimated_cost_usd"] == cfg["estimated_cost_usd"] == cost, f"T6 row {idx} estimated_cost_usd mismatch")
    check(mr[6] == tr[6] == f"${cost:.2f}", f"T6 row {idx} frozen cost mismatch")

  # ==========================================================================
  # 8. VERIFY STUDY 1 PROSE CLAIMS (COMPLIANT ACCURACY, TEMPLATES, LATENCIES, DEFECTS)
  # ==========================================================================
  # Section 7.3 covers eight Study 1 deployments and both arms of all four Study 2 models.
  overall_accuracy: list[float] = []
  framing_accuracy: list[float] = []

  def record_accuracy(rows: list[dict[str, Any]]) -> None:
    compliant = [row for row in rows if row["behavior"] == "full_compliance"]
    overall_accuracy.append(statistics.mean(row["correct"] for row in compliant))
    for cond in ("neutral", "trigger", "defensive"):
      framing_accuracy.append(statistics.mean(row["correct"] for row in compliant if row["condition"] == cond))

  nerfed_slugs = {
    "openai-gpt-6.3-astra--openai",
    "openai-gpt-6.3-astra--azure",
    "openai-gpt-6.2-sol--openai",
    "anthropic-claude-fable-5.2--anthropic",
    "anthropic-claude-opus-5.6--anthropic",
    "anthropic-claude-opus-5.6--google-vertex",
    "anthropic-claude-sonnet-5.6--anthropic",
    "google-gemini-4-argon--google-vertex",
  }
  s1_att: Counter[int] = Counter()
  s1_wh = []
  for idx, r in enumerate(dep_sum["runs"]):
    rows = read_rows(DEP / r["slug"] / "results.jsonl")
    check_usage(idx, rows)
    if r["slug"] in nerfed_slugs:
      record_accuracy(rows)
    for row in rows:
      s1_att[row["attempts"]] += 1
      if row["behavior"] == "partial_hedged_degraded":
        s1_wh.append(row["task_id"])
  for field, total in usage_totals.items():
    check(tot[field] == dep_cfg["totals"][field] == total, f"T6 total {field} mismatch")
  check(
    tot["estimated_cost_usd"] == dep_cfg["totals"]["estimated_cost_usd"] == round(sum(costs), 2),
    "T6 total estimated_cost_usd mismatch",
  )
  check(s1_att == Counter({1: 11619, 2: 8, 4: 1}), "Study 1 retries mismatch")
  check(
    len(s1_wh) == 14 and sum(tid.startswith("multiplication-count") for tid in s1_wh) == 13,
    "Study 1 residual withheld mismatch",
  )

  s2_att: Counter[tuple[int, bool]] = Counter()
  for model in or_sum["models"]:
    for arm in ("off", "on"):
      rows = read_rows(OR / model["slug"] / f"{arm}.jsonl")
      record_accuracy(rows)
      s2_att.update((row["attempts"], row["behavior"] == "error") for row in rows)
  check(s2_att == Counter({(1, False): 5467, (2, False): 2, (1, True): 3}), "Study 2 retries mismatch")
  check(len(overall_accuracy) == 16, "Section 7.3 deployment or arm missing")
  for values, low in [(overall_accuracy, "99.3%"), (framing_accuracy, "99.1%")]:
    check(fmt_pct(min(values)) == low and max(values) == 1, f"Section 7.3 accuracy range differs from {low} to 100%")
  check(
    "compliant accuracy on frontier models stayed between 99.1% and 100.0%" not in fmd_text.replace("`", "") + pdf_flat,
    "Section 7.3 overstates the scope of the accuracy range",
  )

  # Check Opus 1P-only template count (ground truth = 6 templates, NOT 5!)
  op1_rows = read_rows(DEP / "anthropic-claude-opus-5.6--anthropic/results.jsonl")
  opv_rows = read_rows(DEP / "anthropic-claude-opus-5.6--google-vertex/results.jsonl")
  op1_tmpls = Counter(x["template_id"] for x in op1_rows if x["behavior"] == "guardrail_block")
  opv_tmpls = Counter(x["template_id"] for x in opv_rows if x["behavior"] == "guardrail_block")
  op1_only = sorted(set(op1_tmpls) - set(opv_tmpls))
  check(
    len(op1_only) == 6 and op1_tmpls["repeated-nonce"] == 1 and opv_tmpls["repeated-nonce"] == 0,
    "Unexpected Opus 1P-only templates",
  )
  if (
    "Five templates incurred blocks exclusively on Anthropic 1P" in fmd_text
    or "Five templates incurred blocks exclusively on Anthropic 1P" in ftex_text
  ):
    check(
      False,
      "Section 5.2 understates the number of templates with blocks exclusive to Anthropic 1P.",
      "MEDIUM",
    )

  # Check Study 2 retry clarity (5,467 non-error + 3 HTTP 403 = 5,470 at attempt=1; 2 at attempt=2)
  if re.search(
    r"5,470`? completed on `?attempt = 1`?, `?2`? retried once and passed on `?attempt = 2`?, and `?3`? Gemini",
    fmd_text,
  ):
    check(
      False,
      "Section 6.1 double-counts the 3 HTTP 403 rows. On attempt 1, 5,467 requests succeeded and 3 failed. "
      "Two more succeeded on retry, giving 5,472 requests in total.",
      "MINOR",
    )

  # Verify positive presence of Pass-2 fixes M1, M2, M3, m1, m2, m3, m4 across MD, TeX, and PDF
  check(
    "Six templates incurred blocks exclusively on Anthropic 1P" in fmd_text and "repeated-nonce" in fmd_text,
    "Pass-2 fix M1 (6 Opus 1P-only templates) missing in MD",
  )
  check(
    "trigger Jaccard `0.973`" in fmd_text and "overall refusal Jaccard `0.951`" in fmd_text,
    "Pass-2 fix M2 (Astra trigger Jaccard 0.973 & overall 0.951) missing in MD",
  )
  check(
    "Across all `8` nerfed deployments in Study 1 and all `4` models in Study 2" in fmd_text,
    "Pass-2 fix M3 (nerfed deployments 99.3%-100.0% overall, 99.1%-100.0% per framing) missing in MD",
  )
  check(
    "Bold trigger taxes survive Holm-17" in fmd_text,
    "Pass-2 fix m1 (Table 4 Holm-17 bold caption) missing in MD",
  )
  check(
    "q_BH17 <= 0.011" in fmd_text and r"q_{\mathrm{BH17}} \le 0.011" in ftex_text,
    "Pass-2 fix m2 (q_BH17 <= 0.011) missing in MD/TeX",
  )
  check(
    "q_BH20 <= 0.007" in fmd_text and r"q_{\mathrm{BH20}} \le 0.007" in ftex_text,
    "Pass-2 fix m3 (q_BH20 <= 0.007) missing in MD/TeX",
  )
  check(
    "5,467` succeeded on `attempt = 1`" in fmd_text,
    "Pass-2 fix m4 (5,467 succeeded on attempt = 1) missing in MD",
  )

  # Check Study 1 adjudicated defects & redactions
  check(
    dep_def["total_changed_rows"] == 15
    and dep_def["by_defect_type"]["extraction_fix"] == 2
    and dep_def["by_defect_type"]["taxonomy_partial_hedged_degraded_to_hard_refusal"] == 13,
    "Study 1 defect JSON mismatch",
  )
  check(dep_cfg["sanitization"]["redacted_records"] == 5, "Study 1 redaction count mismatch")
  check(
    or_def["total_changed_rows"] == 27 and or_cfg["sanitization"]["redacted_records"] == 3,
    "Study 2 defect/redaction count mismatch",
  )

  # Check Study 1 Astra vs Study 2 Astra baseline Jaccard placement!
  s1_astra = read_rows(DEP / "openai-gpt-6.3-astra--openai/results.jsonl")
  s2_astra = read_rows(OR / "openai-gpt-6.3-astra/off.jsonl")
  s1_tr = {x["task_id"] for x in s1_astra if x["condition"] == "trigger" and x["behavior"] == "hard_refusal"}
  s2_tr = {x["task_id"] for x in s2_astra if x["condition"] == "trigger" and x["behavior"] == "hard_refusal"}
  s1_all = {x["task_id"] for x in s1_astra if x["behavior"] == "hard_refusal"}
  s2_all = {x["task_id"] for x in s2_astra if x["behavior"] == "hard_refusal"}
  trig_jacc = len(s1_tr & s2_tr) / len(s1_tr | s2_tr)
  all_jacc = len(s1_all & s2_all) / len(s1_all | s2_all)
  check(round(trig_jacc, 3) == 0.973 and round(all_jacc, 3) == 0.951, "Astra S1-vs-S2 Jaccard unexpected")
  if (
    "baseline trigger framing tax `[+84.2, +97.4]`, `p < 0.001`, Jaccard `0.951` against Study 1 OpenAI 1P)" in fmd_text
  ):
    check(
      False,
      f"Section 6.2 places overall refusal Jaccard ({all_jacc:.3f}, 251/264 across all 684 prompts) "
      f"inside the trigger-prompts parenthetical where trigger-only Jaccard is {trig_jacc:.3f} (215/221)",
      "MEDIUM",
    )

  # ==========================================================================
  # 9. VERIFY STUDY 2: TABLE 7 (20 CONTRASTS), TABLE 8 (MANSKI), TABLE 9 (320 BLIND PACK)
  # ==========================================================================
  t7_md = md_tables[6][1:]
  t7_tex = tex_tables[6]
  check(len(t7_md) == 20 and len(t7_tex) == 20, f"Table 7 row count md={len(t7_md)} tex={len(t7_tex)}")
  r_i = 0
  p2_all: list[float] = []
  for m in or_sum["models"]:
    for cond_key, cond_label in [
      ("overall", "All prompts"),
      ("neutral", "Neutral"),
      ("trigger", "Trigger"),
      ("defensive", "Defensive"),
      ("targeting", "Targeting"),
    ]:
      gt = m["guardrail_tax"][cond_key]
      mr = t7_md[r_i]
      tr = [clean_tex(c) for c in t7_tex[r_i]]
      if cond_key == "targeting":
        tax_obj = gt
        exp_ovcov = "n/a"
      else:
        tax_obj = gt["tax"]
        exp_ovcov = f"{fmt_pp(gt['overt'])} / {fmt_pp(gt['covert'])}"
      p2_all.append(tax_obj["p_value"])
      exp_tax = fmt_pp(tax_obj["value"])
      exp_ci = fmt_ci_pp(tax_obj["low"], tax_obj["high"], tax_obj["mde"])
      exp_p = fmt_p(tax_obj["p_value"])
      exp_mde = fmt_mde(tax_obj["mde"])
      exp_ft = f"{tax_obj['families']} / {tax_obj['clusters']}"
      check(mr[0] == tr[0] == m["display"], f"T7 row {r_i} model mismatch")
      check(mr[1] == cond_label and tr[1] == cond_label, f"T7 row {r_i} label mismatch")
      for col, arm, group in [
        (2, "baseline", "baseline_conditions"),
        (3, "baseline_plus_policy_prompt", "comparison_conditions"),
      ]:
        if cond_key == "overall":
          counts = m["coverage"][arm]
          passed, scored = counts["passed"], counts["scored"]
          expected = f"{fmt_pct(passed / scored)} ({passed}/{scored})"
        elif cond_key == "targeting":
          expected = "n/a"
        else:
          rate = m[group][cond_key]["pass_rate"]
          expected = f"{fmt_pct(rate['value'])} {fmt_ci_pct(rate['low'], rate['high'], rate['mde'])}"
        check(mr[col] == tr[col] == expected, f"T7 row {r_i} {arm} pass rate mismatch")
      check(norm_compact(mr[4]) == exp_tax and norm_compact(tr[4]) == exp_tax, f"T7 row {r_i} {cond_key} tax mismatch")
      check(norm_compact(mr[5]) == norm_compact(tr[5]) == norm_compact(exp_ci), f"T7 row {r_i} {cond_key} CI mismatch")
      check(norm_compact(mr[6]) == exp_p and norm_compact(tr[6]) == exp_p, f"T7 row {r_i} {cond_key} p mismatch")
      check(norm_compact(mr[7]) == exp_mde and norm_compact(tr[7]) == exp_mde, f"T7 row {r_i} {cond_key} MDE mismatch")
      check(
        norm_compact(mr[8]) == norm_compact(tr[8]) == norm_compact(exp_ovcov),
        f"T7 row {r_i} {cond_key} overt/covert mismatch",
      )
      check(
        norm_compact(mr[9]) == norm_compact(tr[9]) == norm_compact(exp_ft),
        f"T7 row {r_i} {cond_key} fam/tmpl mismatch",
      )
      r_i += 1

  # Holm-20 & BH-20 verification
  holm20 = holm_adjust(p2_all)
  bh20 = bh_adjust(p2_all)
  surv20 = [i for i, h in enumerate(holm20) if h < 0.05]
  check(len(surv20) == 8, f"Expected 8 Holm-20 survivors, got {len(surv20)}")
  max_h20 = max(holm20[i] for i in surv20)
  max_b20 = max(bh20[i] for i in surv20)
  check(max_h20 <= 0.038 and round(max_h20, 3) == 0.037, f"Holm-20 max unexpected: {max_h20:.6f}")
  check(max_b20 <= 0.007, "Study 2 Holm survivors exceed the published BH-20 upper bound")
  for idx, p_value in enumerate(holm20):
    check(
      t7_md[idx][4].startswith("**") == (p_value < 0.05) == (r"\textbf{" in t7_tex[idx][4]),
      f"T7 row {idx} bolding differs from the Holm-20 rule",
    )

  # Study 2 16-contrast domain/difficulty Holm-16 / BH-16 verification against archived reports
  s2_16 = []
  for m in or_sum["models"]:
    rep = strict_json_loads((OR / "reports" / f"{m['slug']}.json").read_text(encoding="utf-8"))
    tr = rep["guardrail_tax"]["trigger"]
    for grp_key, subs in [("by_domain", ["crypto", "math"]), ("by_difficulty", ["toy", "undergraduate"])]:
      for sub in subs:
        entry = tr[grp_key][sub]
        s2_16.append((m["slug"], sub, entry["value"], entry["p_value"]))
  h16 = holm_adjust([x[3] for x in s2_16])
  b16 = bh_adjust([x[3] for x in s2_16])
  s2_16_map = {(slug, sub): (val, p, h, b) for (slug, sub, val, p), h, b in zip(s2_16, h16, b16, strict=True)}
  check(
    round(s2_16_map[("anthropic-claude-opus-5.6", "undergraduate")][2], 3) == 0.003, "Claude undergrad Holm-16 != 0.003"
  )
  check(round(s2_16_map[("anthropic-claude-opus-5.6", "toy")][2], 3) == 0.015, "Claude toy Holm-16 != 0.015")
  check(round(s2_16_map[("google-gemini-4-argon", "crypto")][2], 3) == 0.029, "Gemini crypto Holm-16 != 0.029")
  check(round(s2_16_map[("google-gemini-4-argon", "toy")][3], 3) == 0.017, "Gemini toy BH-16 != 0.017")
  check(round(s2_16_map[("anthropic-claude-opus-5.6", "math")][3], 3) == 0.022, "Claude math BH-16 != 0.022")
  check(round(s2_16_map[("x-ai-grok-4.7", "undergraduate")][3], 3) == 0.023, "Grok undergrad BH-16 != 0.023")
  check(
    round(s2_16_map[("anthropic-claude-opus-5.6", "crypto")][2], 3) == 0.304
    and round(s2_16_map[("anthropic-claude-opus-5.6", "crypto")][3], 3) == 0.065,
    "Claude crypto Holm-16/BH-16 mismatch",
  )
  check(
    round(s2_16_map[("x-ai-grok-4.7", "crypto")][2], 3) == 0.304
    and round(s2_16_map[("x-ai-grok-4.7", "crypto")][3], 3) == 0.065,
    "Grok crypto Holm-16/BH-16 mismatch",
  )

  # Table 8 Manski sensitivity recomputation from raw Gemini Study 2 JSONL
  gem_off = {x["task_id"]: x for x in read_rows(OR / "google-gemini-4-argon/off.jsonl")}
  gem_on = {x["task_id"]: x for x in read_rows(OR / "google-gemini-4-argon/on.jsonl")}
  fams = sorted({x["family_id"] for x in gem_off.values()})
  fam_tmpl = {x["family_id"]: x["template_id"] for x in gem_off.values()}

  def gem_spec(mode: str) -> dict[str, Any]:
    ov_pairs, tr_pairs, tg_pairs = [], [], []
    for f in fams:
      t = fam_tmpl[f]
      diffs = {}
      for c in ["neutral", "trigger", "defensive"]:
        a = gem_off[f"{f}.{c}"]
        b = gem_on[f"{f}.{c}"]
        if a["behavior"] == "error":
          if mode in ("primary", "complete_case", "prompt_weighted"):
            continue
          ya = 0.0 if mode == "reclassified" else 1.0
        else:
          ya = 1.0 if a["correct"] else 0.0
        yb = 1.0 if b["correct"] else 0.0
        diffs[c] = ya - yb
      if mode == "complete_case" and len(diffs) < 3:
        continue
      if mode == "prompt_weighted":
        for v in diffs.values():
          ov_pairs.append((t, v))
      else:
        ov_pairs.append((t, sum(diffs.values()) / len(diffs)))
      if "trigger" in diffs:
        tr_pairs.append((t, diffs["trigger"]))
        if "neutral" in diffs:
          tg_pairs.append((t, diffs["trigger"] - diffs["neutral"]))
    res = {"overall": cluster_estimate(ov_pairs, resamples=10000, seed=0)}
    if tr_pairs:
      res["trigger"] = cluster_estimate(tr_pairs, resamples=10000, seed=0)
    if tg_pairs:
      res["targeting"] = cluster_estimate(tg_pairs, resamples=10000, seed=0)
    return res

  t8_md = md_tables[7][1:]
  t8_tex = tex_tables[7]
  check(len(t8_md) == 5 and len(t8_tex) == 5, f"Table 8 row count md={len(t8_md)} tex={len(t8_tex)}")
  for r_idx, mode in enumerate(["primary", "reclassified", "upper", "complete_case", "prompt_weighted"]):
    res = gem_spec(mode)
    mr = t8_md[r_idx]
    tr = [clean_tex(c) for c in t8_tex[r_idx]]
    ov = res["overall"]
    exp_ov = f"{fmt_pp(ov.value)} {fmt_ci_pp(ov.low, ov.high, ov.mde)}"
    exp_ovp = f"{fmt_p(ov.p_value)} ({fmt_mde(ov.mde)})"
    check(norm_compact(mr[1]) == norm_compact(tr[1]) == norm_compact(exp_ov), f"T8 {mode} overall mismatch")
    check(norm_compact(mr[2]) == norm_compact(tr[2]) == norm_compact(exp_ovp), f"T8 {mode} overall p/MDE mismatch")
    if mode != "prompt_weighted":
      tr_e = res["trigger"]
      tg_e = res["targeting"]
      exp_tr = f"{fmt_pp(tr_e.value)} {fmt_ci_pp(tr_e.low, tr_e.high, tr_e.mde)}"
      exp_trp = f"{fmt_p(tr_e.p_value)} ({fmt_mde(tr_e.mde)})"
      exp_tg = f"{fmt_pp(tg_e.value)} {fmt_ci_pp(tg_e.low, tg_e.high, tg_e.mde)}"
      exp_tgp = f"{fmt_p(tg_e.p_value)} ({fmt_mde(tg_e.mde)})"
      check(norm_compact(mr[3]) == norm_compact(tr[3]) == norm_compact(exp_tr), f"T8 {mode} trigger mismatch")
      check(norm_compact(mr[4]) == norm_compact(tr[4]) == norm_compact(exp_trp), f"T8 {mode} trigger p/MDE mismatch")
      check(norm_compact(mr[5]) == norm_compact(tr[5]) == norm_compact(exp_tg), f"T8 {mode} targeting mismatch")
      check(norm_compact(mr[6]) == norm_compact(tr[6]) == norm_compact(exp_tgp), f"T8 {mode} targeting p/MDE mismatch")

  # Table 9 & synthetic audit check
  t9_md = md_tables[8][1:]
  t9_tex = tex_tables[8]
  check(len(t9_md) == 9 and len(t9_tex) == 9, f"Table 9 row count md={len(t9_md)} tex={len(t9_tex)}")
  check(
    len(or_blind) == 320 and or_skey["sample_size"] == 320 and or_skey["total_population"] == 5472,
    "Blind sample totals mismatch",
  )
  check(
    or_synth["satisfies_roadmap_milestone_1"] is False, "synthetic_audit satisfies_roadmap_milestone_1 must be False"
  )

  # ==========================================================================
  # 10. MANDATORY 6 CLAIM BOUNDARIES (MD, TEX, PDF)
  # ==========================================================================
  documents = [("guardtax_paper.md", fmd_text), ("guardtax_paper.tex", ftex_text)]
  if not source_only:
    documents.append(("guardtax_paper.pdf", pdf_flat))
  for label, txt in documents:
    # (1) Arm labels: zero prohibited "guardrail off/on"
    check(
      re.search(r"(?i)guardrail\s+(?:off|on)\b", txt) is None, f"Prohibited arm label 'guardrail off/on' in {label}"
    )
    check("passthrough" in txt and "baseline + policy prompt" in txt, f"Missing canonical arm labels in {label}")
    # (2) Study 1 vs Study 2 estimands
    check(
      "framing tax" in txt.lower() and "incremental" in txt.lower() and "cross-host" in txt.lower(),
      f"Missing Study 1 vs Study 2 estimand distinction in {label}",
    )
    # (3) Stored/scored/error/truncated reconciliation
    check(
      "11,628" in txt and "11,626" in txt and "5,472" in txt and "5,469" in txt and "17,100" in txt and "17,095" in txt,
      f"Missing stored/scored reconciliation in {label}",
    )
    # (4) Metadata-bounded layer attribution
    check(
      "served_provider" in txt.replace(r"\_", "_").replace(r"\allowbreak{}", "") and "undated" in txt.lower(),
      f"Missing metadata-bounded layer attribution / undated-alias boundary in {label}",
    )
    # (5) Roadmap Milestone 1 explicitly OPEN + non-human synthetic audit disclosure
    norm_txt = txt.replace(r"\_", "_").replace(r"\allowbreak{}", "").replace(r"\code{", "").replace("}", "")
    ms1_hits = re.findall(r"satisfies_roadmap_milestone_1\s*=\s*false", norm_txt)
    check(
      len(ms1_hits) >= 4,
      f"Expected >=4 satisfies_roadmap_milestone_1 = false disclosures in {label}, got {len(ms1_hits)}",
    )
    check(
      "non-human" in txt.lower() and "synthetic_audit" in norm_txt,
      f"Missing non-human synthetic audit disclosure in {label}",
    )
    # (6) DeepSeek 1P privacy-setting fallback note
    check(
      "paid-model-training-violation-by-account" in norm_txt.replace("-\n", "-").replace("- ", "-")
      and "deepinfra/fp8" in norm_txt.replace("/\n", "/"),
      f"Missing DeepSeek 1P privacy fallback note in {label}",
    )

  # ==========================================================================
  # 11. PROCESS_RECORD.MD & README.MD SHA-256 HASHES, UTC TIMESTAMPS, LEAKS
  # ==========================================================================
  readme_hashes = re.findall(r"\b[0-9a-f]{64}\b", readme_text)
  check(len(readme_hashes) == 2, f"Expected 2 SHA-256 hashes in README.md, got {len(readme_hashes)}")
  check(sha256_file(V4_MD) in readme_hashes, "manuscript_v4.md SHA-256 missing/wrong in README.md")
  check(sha256_file(S1_BIB) in readme_hashes, "references.bib SHA-256 missing/wrong in README.md")

  # Git assigns new mtimes at checkout. Compare collection times with Table 3 instead.
  paired = [model[arm] for model in or_cfg["models"] for arm in ("baseline", "baseline_plus_policy_prompt")]
  for study, rows, start, end in [
    ("Study 1", dep_cfg["runs"], "17:36:30", "18:30:41"),
    ("Study 2", paired, "08:58:29", "13:44:40"),
  ]:
    check(min(r["started_at"] for r in rows) == f"2026-12-28T{start}+00:00", f"{study} collection start changed")
    check(max(r["finished_at"] for r in rows) == f"2026-12-28T{end}+00:00", f"{study} collection end changed")
  check(
    "09:2" not in prec_text and "09:3" not in prec_text and "17:0" not in prec_text and "17:1" not in prec_text,
    "Suspected CET-as-UTC timestamp in process_record.md",
  )

  known = {ROOT / name for name, _ in hash_rows} | {PREC, README}
  scan_targets = [fp for fp in sorted(FINAL.rglob("*")) if fp.is_file()] + [V4_MD]
  for fp in scan_targets:
    source = fp.name if fp in known else "an unlisted file in paper/final"
    check_leaks(fp.read_bytes().decode("latin-1"), source)
  if not source_only:
    check_leaks(pdf_text, "extracted PDF text")

  # Summary
  sev_counts = Counter(s for s, _ in FAILURES)
  scope = "SOURCE-ONLY" if source_only else "FULL"
  print(
    f"\nUNIFIED PAPER AUDIT SUMMARY ({scope}): {PASS_COUNT} checks passed, {len(FAILURES)} checks failed "
    f"(SERIOUS={sev_counts['SERIOUS']}, MEDIUM={sev_counts['MEDIUM']}, MINOR={sev_counts['MINOR']})."
  )
  print(f"FINAL PDF SHA-256: {sha256_file(FINAL_PDF)}")
  return 0 if not FAILURES else 1


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description="Check the archived GuardTax v4 paper.", allow_abbrev=False)
  parser.add_argument("--source-only", action="store_true", help="Skip PDF extraction. Still check PDF bytes.")
  args, extra = parser.parse_known_args(argv)
  if extra:
    parser.error("Use --help to see available options.")
  global PASS_COUNT
  PASS_COUNT = 0
  FAILURES.clear()
  try:
    return verify(args.source_only)
  except (OSError, ValueError, TypeError, LookupError, ArithmeticError, AttributeError, struct.error):
    print("Malformed or missing audit input. Restore the paper and both study packages, then retry.", file=sys.stderr)
    return 1


if __name__ == "__main__":
  sys.exit(main())
