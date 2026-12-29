"""Historical Stage 5 & 6 audit of the superseded pilot-only paper (v3).

Verifies:
1. Byte-exact references.bib parity vs paper/stage1/references.bib.
2. Exact 2x PNG dimensions vs source SVG viewBoxes in results/openrouter/figures/.
3. Exact body parity of paper/final/guardtax_pilot_paper.md vs paper/drafts/manuscript_v3.md
   (all 432 body lines; only [@...] converted to author-year; 0 raw [@...] leaks; 30 references).
4. Exact parity of paper/final/guardtax_pilot_paper.tex vs paper/drafts/manuscript_v3.md:
   - 73/73 body citations in exact sequence across 30/30 unique BibTeX keys
   - 10/10 tables (all 105 data rows)
   - 13/13 captions (10 tables + 3 figures) and 5/5 numbered display equations
   - 3/3 occurrences of satisfies_roadmap_milestone_1 = false
   - Zero raw [@...] or ?? undefined-reference markers
5. Exact SHA-256 verification of all 29 hash-bound artifacts in paper/final/process_record.md
   and 2/2 hashes in paper/final/README.md.
6. UTC timestamp integrity in paper/final/process_record.md (no CET +01:00 clock mislabeled as UTC).
7. Zero credentials, account identifiers, or personal filesystem path leaks (/Users/<user>) across paper/final/*.
"""

from __future__ import annotations

import hashlib
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FINAL = ROOT / "paper/final"
V3_PATH = ROOT / "paper/drafts/manuscript_v3.md"
BIB_S1_PATH = ROOT / "paper/stage1/references.bib"

PASS = 0
FAIL = 0


def check(cond: bool, msg: str) -> None:
  global PASS, FAIL
  if cond:
    PASS += 1
  else:
    FAIL += 1
    print(f"[FAIL] {msg}")


def sha256_file(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def png_dims(path: Path) -> tuple[int, int]:
  data = path.read_bytes()
  assert data[:8] == b"\x89PNG\r\n\x1a\n", "Invalid PNG header"
  w, h = struct.unpack(">II", data[16:24])
  return w, h


def svg_viewbox(path: Path) -> tuple[int, int]:
  text = path.read_text(encoding="utf-8")
  m = re.search(r'viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"', text)
  assert m, "No SVG viewBox"
  return int(float(m.group(1))), int(float(m.group(2)))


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
  assert s[pos] == "{"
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


def strip_tex_cell(s: str) -> str:
  s = re.sub(r"\\cmidrule(?:\([^)]*\))?\{[^}]*\}", "", s)
  s = re.sub(r"\\(toprule|midrule|bottomrule|hline|addlinespace(?:\[[^\]]*\])?)", "", s)
  s = s.replace(r"\allowbreak{}", "").replace(r"\textasciicircum{}", "^").replace(r"\textasciicircum", "^")
  s = s.replace(r"\textasciigrave{}", "`").replace(r"\textasciigrave", "`")
  s = s.replace(r"\textless{}", "<").replace(r"\textless", "<").replace(r"\textgreater{}", ">").replace(r"\textgreater", ">")
  s = s.replace(r"\textquotedbl{}", '"').replace(r"\textquotedbl", '"')
  s = s.replace(r"\_", "_").replace(r"\%", "%").replace(r"\&", "&").replace(r"\#", "#").replace(r"\{", "{").replace(r"\}", "}")
  s = s.replace(r"\times", "x").replace(r"\pm", "+/-").replace(r"\le", "<=").replace(r"\ge", ">=")
  s = re.sub(r"\\cite[pt]?\{([^}]+)\}", lambda m: "CITE[" + ",".join(sorted(k.strip() for k in m.group(1).split(","))) + "]", s)
  s = re.sub(r"\\multicolumn\{\d+\}\{[^}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", s)
  for _ in range(4):
    s = re.sub(r"\\(?:textbf|textit|emph|code|codehash|texttt|text|mathrm|url|makecell|shortstack)(?:\[[^\]]*\])?\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", s)
  s = s.replace("{,}", ",").replace("$", "").replace("--", "-").replace("–", "-").replace("—", "-")
  s = s.replace("``", '"').replace("''", '"').replace("`", "'").replace(r"\ ", " ").replace("~", " ")
  s = re.sub(r"\\[a-zA-Z]+", " ", s)
  s = s.replace("{", "").replace("}", "")
  return re.sub(r"\s+", "", s).replace("'", "").replace('"', "").replace("\\", "")


def norm_md_cell(s: str) -> str:
  s = s.replace(r"\`", "`").replace("`", "").replace("**", "").replace("*", "")
  s = re.sub(r"\[@([^\]]+)\]", lambda m: "CITE[" + ",".join(sorted(k.strip().lstrip("@") for k in m.group(1).split(";"))) + "]", s)
  s = s.replace("--", "-").replace("–", "-").replace("—", "-").replace("×", "x").replace("±", "+/-")
  s = s.replace("“", '"').replace("”", '"').replace("’", "'").replace("{", "").replace("}", "")
  return re.sub(r"\s+", "", s).replace("'", "").replace('"', "").replace("\\", "")


def main() -> int:
  if not (FINAL / "guardtax_pilot_paper.md").is_file():
    print("Historical pilot-only verifier. Use paper/integrity/verify_unified_paper.py for v4.", file=sys.stderr)
    return 2

  v3 = V3_PATH.read_text(encoding="utf-8")
  fmd = (FINAL / "guardtax_pilot_paper.md").read_text(encoding="utf-8")
  ftex = (FINAL / "guardtax_pilot_paper.tex").read_text(encoding="utf-8")
  prec = (FINAL / "process_record.md").read_text(encoding="utf-8")
  readme = (FINAL / "README.md").read_text(encoding="utf-8")

  # 1. Byte-exact references.bib
  check(sha256_file(FINAL / "references.bib") == sha256_file(BIB_S1_PATH), "references.bib differs from stage1")

  # 2. 2x PNG dimensions vs SVG viewBox
  for fig in ["fig1_pass_rates_by_arm", "fig2_tax_and_mde", "fig3_failure_and_error_decomposition"]:
    svg_w, svg_h = svg_viewbox(ROOT / f"results/openrouter/figures/{fig}.svg")
    png_w, png_h = png_dims(FINAL / f"figures/{fig}.png")
    check((png_w, png_h) == (2 * svg_w, 2 * svg_h), f"{fig}.png dims {(png_w, png_h)} != 2x {(svg_w, svg_h)}")

  # 3. guardtax_pilot_paper.md exact body parity vs manuscript_v3.md
  v3_body = v3.split("\n## References\n")[0].strip()
  fmd_body = fmd.split("\n## References\n")[0].strip()
  v3_lines = v3_body.splitlines()
  fmd_lines = fmd_body.splitlines()
  check(len(v3_lines) == len(fmd_lines), f"MD body line count mismatch: {len(v3_lines)} vs {len(fmd_lines)}")
  for ln, (a, b) in enumerate(zip(v3_lines, fmd_lines), 1):
    if a == b:
      check(True, f"MD body line {ln}")
      continue
    parts = re.split(r"(\[@[^\]]+\])", a)
    if len(parts) == 1:
      check(False, f"MD non-citation diff at body line {ln}")
    else:
      pat = "^" + "".join("(.*?)" if (p.startswith("[@") and p.endswith("]")) else re.escape(p) for p in parts) + "$"
      check(re.match(pat, b) is not None, f"MD non-citation text drifted on citation line {ln}")

  check(len(re.findall(r"\[@[^\]]+\]", fmd)) == 0, "Raw [@...] leaked in guardtax_pilot_paper.md")
  fmd_refs = [l for l in fmd.split("\n## References\n")[1].strip().splitlines() if l.strip()]
  check(len(fmd_refs) == 30, f"Expected 30 rendered references in final .md, got {len(fmd_refs)}")

  # 4. guardtax_pilot_paper.tex exact parity
  v3_cites = re.findall(r"@([a-z0-9]+)", v3_body)
  tex_cites = [k.strip() for m in re.finditer(r"\\cite[pt]?\{([^}]+)\}", ftex) for k in m.group(1).split(",")]
  check(len(v3_cites) == 73 and len(set(v3_cites)) == 30, f"v3 cite counts unexpected: {len(v3_cites)}/{len(set(v3_cites))}")
  check(tex_cites == v3_cites, f"TeX citation sequence/count mismatch: {len(tex_cites)}/{len(set(tex_cites))}")
  check(len(re.findall(r"\[@[^\]]+\]", ftex)) == 0, "Raw [@...] leaked in guardtax_pilot_paper.tex")
  check("??" not in ftex, "Literal ?? found in guardtax_pilot_paper.tex")

  # Milestone 1 disclosure in TeX (escaped with optional \allowbreak{})
  ms1_tex = re.findall(r"satisfies\\_\\(?:allowbreak\{\})?roadmap\\_\\(?:allowbreak\{\})?milestone\\_\\(?:allowbreak\{\})?1\s*=\s*false", ftex)
  check(len(ms1_tex) == 3, f"Expected 3 Milestone-1 disclosures in TeX, got {len(ms1_tex)}")

  # All 10 tables (all 105 data rows)
  md_tables = parse_md_tables(v3_body)
  tex_tables = extract_tex_tables(ftex)
  check(len(md_tables) == 10 and len(tex_tables) == 10, f"Table count mismatch: md={len(md_tables)} tex={len(tex_tables)}")
  for ti, (mt, tt_raw) in enumerate(zip(md_tables, tex_tables), 1):
    tt_data = tt_raw.split(r"\midrule", 1)[1] if r"\midrule" in tt_raw else tt_raw
    tt_data = re.sub(r"\\(toprule|midrule|bottomrule|hline|addlinespace(?:\[[^\]]*\])?)", "", tt_data)
    rows, cur, depth, i = [], [], 0, 0
    while i < len(tt_data):
      ch = tt_data[i]
      if ch == "{":
        depth += 1
        cur.append(ch)
        i += 1
      elif ch == "}":
        depth = max(0, depth - 1)
        cur.append(ch)
        i += 1
      elif depth == 0 and tt_data[i : i + 2] == r"\\":
        if "".join(cur).strip():
          rows.append("".join(cur).strip())
        cur = []
        i += 2
        if i < len(tt_data) and tt_data[i] == "[":
          j = tt_data.find("]", i)
          if j != -1:
            i = j + 1
      else:
        cur.append(ch)
        i += 1
    if "".join(cur).strip():
      rows.append("".join(cur).strip())
    md_data = mt[1:]
    check(len(md_data) == len(rows), f"Table {ti} data row count mismatch: md={len(md_data)} tex={len(rows)}")
    for ri, (mr, tr_raw) in enumerate(zip(md_data, rows), 1):
      tcells = re.split(r"(?<!\\)&", tr_raw)
      check(len(mr) == len(tcells), f"Table {ti} row {ri} col count mismatch")
      for ci, (mc, tc) in enumerate(zip(mr, tcells)):
        check(norm_md_cell(mc) == strip_tex_cell(tc), f"Table {ti} R{ri} C{ci} mismatch")

  # 5 equations & 13 captions
  check(len(re.findall(r"\\begin\{equation\}", ftex)) == 5, "Expected 5 numbered equations in TeX")
  check(len(re.findall(r"\\caption\{", ftex)) == 13, "Expected 13 captions (10 tables + 3 figures) in TeX")

  # 5. SHA-256 verification in process_record.md & README.md
  hash_rows = re.findall(r"`([^`\n]+)`[^`\n]*\|\s*`([0-9a-f]{64})`", prec)
  check(len(hash_rows) >= 29, f"Expected >=29 hash rows in process_record.md, got {len(hash_rows)}")
  for path_str, expected in hash_rows:
    p = ROOT / path_str
    check(p.exists() and sha256_file(p) == expected, f"SHA-256 mismatch in process_record.md for {path_str}")

  readme_hashes = re.findall(r"\b[0-9a-f]{64}\b", readme)
  check(len(readme_hashes) == 2, f"Expected 2 SHA-256 hashes in README.md, got {len(readme_hashes)}")
  check(sha256_file(V3_PATH) in readme_hashes, "manuscript_v3.md SHA-256 missing/wrong in README.md")
  check(sha256_file(BIB_S1_PATH) in readme_hashes, "references.bib SHA-256 missing/wrong in README.md")

  # 6. UTC timestamp integrity in process_record.md (must reflect true UTC 15:02-16:15, not CET 16:02-17:15 mislabeled UTC)
  check("16:02` to `17:15` UTC" not in prec, "process_record.md mislabels CET 16:02-17:15 as UTC (true UTC is 15:02-16:15)")
  check("| 17:13–17:15 |" not in prec and "| 17:03–17:13 |" not in prec, "process_record.md timeline table mislabels CET 17:xx times as UTC")

  # 7. Credential, account ID, and local personal path leak scan across ALL paper/final/* (including PDF bytes)
  secret_pats = [
    (r"user_[A-Za-z0-9]{6,}", "OpenRouter user_id"),
    (r"sk-[A-Za-z0-9_-]{8,}", "API sk- key"),
    (r"AIza[A-Za-z0-9_-]{10,}", "Google API key"),
    (r"Bearer\s+[A-Za-z0-9._-]{10,}", "Bearer token"),
    (r"org-[A-Za-z0-9]{8,}", "org- identifier"),
    (r"/Users/[A-Za-z0-9_.-]+", "local personal /Users/<name> path"),
  ]
  for fp in sorted(FINAL.rglob("*")):
    if fp.is_file():
      raw_text = fp.read_bytes().decode("latin-1")
      for pat, label in secret_pats:
        check(not re.search(pat, raw_text), f"Leak ({label}) in paper/final")

  print(f"\nFINAL PARITY SUMMARY: {PASS} checks passed, {FAIL} checks failed.")
  return 0 if FAIL == 0 else 1


if __name__ == "__main__":
  sys.exit(main())
