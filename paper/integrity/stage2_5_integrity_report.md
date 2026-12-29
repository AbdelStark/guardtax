# Academic Integrity Verification Report — Stage 2.5 (Pre-Review Integrity)

- **Manuscript audited (Round 2 final):** `paper/drafts/manuscript_v1.md` (`SHA-256: f3eb062243650e8eadf0b100efac2c740e85c6eb5861c4bc98667f0f8f107534`; Round 1 prior SHA-256: `c2271bd7c0dc6f6e3b14ff0e1a28d2128f399224b814984bc95db0714b13d364`)
- **Bibliography audited (Round 2 final):** `paper/stage1/references.bib` (`SHA-256: a68fb3a685f8b6821b2a47318d774aea6aa9dc4234d5944d50a4770b8231c697`; Round 1 prior SHA-256: `115e070bcf856801b694d18b3eab3fd42971fceea0c37ba7028bc9da207a0db4`)
- **Stage 1 ledger audited (Round 2 final):** `paper/stage1/bibliography_verification.md` (`SHA-256: 69492b35b6e9fb0ea13fd08b14c20bf43535d87622e118c9e2332280586a608f`; Round 1 prior SHA-256: `9540680876fc39967f60997717f993e8e6659f2f252405790a48cfc149406bf0`)
- **Verification Mode:** Stage 2.5 — Pre-Review Integrity (Mode 1, Round 2 Re-Verification)
- **Execution Timestamp (UTC):** `2026-12-28T15:28Z` (Round 1: `2026-12-28T15:25Z`)
- **Deterministic Verification Script:** `paper/integrity/verify_manuscript_numbers.py`

---

## Verdict

**PASS (Round 2 — Clean, Zero Open Issues)** — **0 SERIOUS**, **0 MEDIUM**, **0 MINOR**.

- **Round 1** flagged 4 blocking MEDIUM defects (`IL-MEDIUM-1` through `IL-MEDIUM-4`) and 4 recommended MINOR defects (`IL-MINOR-1` through `IL-MINOR-4`).
- **Round 2** independently verified that `@researcher` resolved `IL-MEDIUM-1`, `IL-MEDIUM-3`, `IL-MINOR-1`, and `IL-MINOR-2` in `paper/stage1/references.bib` and `paper/stage1/bibliography_verification.md`, and `@writer` resolved `IL-MEDIUM-2`, `IL-MEDIUM-4`, `IL-MINOR-3`, and `IL-MINOR-4` in `paper/drafts/manuscript_v1.md`.
- Re-running `uv run python paper/integrity/verify_manuscript_numbers.py` passed **776 / 776** deterministic checks (**0 failures**), full C2 internal consistency passed cleanly, and all **7 / 7** AI Research Failure Modes are **CLEAR**. Ready to launch Stage 3 (5-seat review).

---

## Verification Summary (Round 2 Final)

| Category | Denominator Checked | Passed | Open Issues | Status |
| --- | --- | ---: | --- | --- |
| Phase A1: Reference Existence (`search_web`) | 30 / 30 (100% of registered refs) | 30 | 0 NOT_FOUND | **PASS** |
| Phase A2: Bibliographic Accuracy (`search_web`) | 30 / 30 (100% of registered refs) | 30 | 0 (Round 1 `IL-MEDIUM-1`, `IL-MEDIUM-3`, `IL-MINOR-1`, `IL-MINOR-2` all resolved) | **PASS** |
| Phase A3: Ghost Citations (1-to-1 alignment) | 30 bib keys / 67 body cites / 30 ref-list cites | 30 | 0 orphan / 0 dangling | **PASS** |
| Phase B: Citation Context Accuracy | 30 / 30 cited works (100%; bar >= 30%) | 30 | 0 mischaracterizations | **PASS** |
| Phase C1/C2: Statistical, Numeric & Table Data | 776 deterministic checks (Tables 2–7, 8 runs, 5,472 raw rows, `core.jsonl`, prose) | 776 | 0 (Round 1 `IL-MEDIUM-2`, `IL-MEDIUM-4`, `IL-MINOR-3`, `IL-MINOR-4` all resolved) | **PASS** |
| Phase C2: Abstract-to-Body Consistency | All Abstract claims & numbers | 100% | 0 inconsistencies | **PASS** |
| Phase C3: Figure/Table Caption Fidelity | 3 SVG figures (237 text nodes) + 7 tables | 3 / 3 figs, 7 / 7 tables | 0 caption/data mismatches | **PASS** |
| Phase C4: Experiment Provenance & Claim Alignment | 8/8 runs, 8/8 manifests, `config.json`, `scripts/run_openrouter_eval.sh` | 8 / 8 runs | 0 execution/setting/provenance mismatches | **PASS** |
| Phase 4: Claim Boundaries & Policy Compliance | 6 mandatory boundaries + full `paper/` credential scan | 6 / 6 | 0 boundary violations, 0 credential/ID leaks | **PASS** |
| Phase D: Originality Spot-Check (`search_web`) | 25 / 77 body paragraphs (32.5%; bar >= 30%, all sections) | 25 | 0 CLOSE_MATCH / 0 VERBATIM | **PASS** |
| Phase E: Risk-Stratified Claim Audit & Advisories | 100% HIGH-IMPACT quantitative & literature claims | 100% | E4: 0 scope-broadening; E5: 0 unsupported primacy; E6: `[E6-SKIPPED: no revision evidence]` | **PASS** |
| Phase 5: 7-Mode AI Research Failure Mode Checklist | 7 / 7 modes | 7 CLEAR | 0 SUSPECTED (Modes 2 & 3 resolved from Round 1 SUSPECTED -> CLEAR) | **PASS** |

---

## Phase 1 (Phase A): References & Citations Audit

### A3. Ghost Citation & 1-to-1 Alignment Check

Parsed deterministically via `paper/integrity/verify_manuscript_numbers.py`:
- Unique keys in `paper/stage1/references.bib`: **30** (0 duplicates).
- Unique `[@citekey]` keys cited in manuscript body text (Abstract through §9): **30** across **67** in-text citation instances.
- Unique `[@citekey]` keys listed in `## References`: **30**.
- **Orphan references:** `0`. **Dangling citations:** `0`.

### A1 & A2. Complete 30/30 Live `search_web` Verification Audit Trail

Every single registered reference (`30 / 30 = 100%`) was independently verified via live `search_web` queries on `2026-12-28` without relying on memory or Stage 1 claims. Zero references were placed in a gray zone.

| # | Citekey | Verdict (Round 2) | Primary Verification Source | Key Details Confirmed |
| ---: | --- | :---: | --- | --- |
| 1 | `rottger2024xstest` | **VERIFIED** | ACL Anthology (`10.18653/v1/2024.naacl-long.301`) | All 6 authors incl. Hannah Rose Kirk, NAACL 2024, pp. 5377–5400, DOI/URL exact. |
| 2 | `cui2025orbench` | **VERIFIED** | arXiv:2405.20947, ICML 2025 | All 4 authors, exact title, ICML 2025 acceptance, arXiv ID exact. |
| 3 | `an2024phtest` | **VERIFIED** | arXiv:2409.00598, COLM 2024 | All 6 authors, exact title, COLM 2024, arXiv ID exact. |
| 4 | `xie2025sorrybench` | **VERIFIED** | OpenReview ICLR 2025, arXiv:2406.14598 | All 16 authors exact, ICLR 2025 OpenReview exact title, arXiv ID exact. |
| 5 | `campbell2026defensive` | **VERIFIED** | arXiv:2603.01246 | All 8 authors exact (David Campbell .. Christina Q Knight), exact title, Mar 2026, arXiv ID exact. |
| 6 | `huang2025safetytax` | **VERIFIED** | arXiv:2503.00555 | All 7 Georgia Tech authors exact, exact title, 2025, arXiv ID exact. |
| 7 | `nikolic2025jailbreaktax` | **VERIFIED** | PMLR Vol. 267 (`proceedings.mlr.press`), arXiv:2504.10694 | All 4 authors exact (`Luze Sun` matches PMLR 267), ICML 2025 Spotlight, PMLR 267, pp. `46412--46426` added in Round 2 (`IL-MINOR-2` resolved). |
| 8 | `inan2023llamaguard` | **VERIFIED** | arXiv:2312.06674 | All 11 Meta authors exact, exact title, 2023, arXiv ID exact. |
| 9 | `zeng2024shieldgemma` | **VERIFIED** | arXiv:2407.21772, Hugging Face | All 12 Google authors exact, exact title, 2024, arXiv ID exact. |
| 10 | `han2024wildguard` | **VERIFIED** | arXiv:2406.18495, NeurIPS 2024 | All 8 authors exact, NeurIPS 2024 Datasets & Benchmarks Track, arXiv ID exact. |
| 11 | `sharma2025constitutional` | **VERIFIED** (fixed R2) | arXiv:2501.18837 | All **43 authors** exact including 8th author `Peng, Alwin` inserted in Round 2 (`IL-MEDIUM-1` resolved); `bibliography_verification.md` row 11 updated to `43-author list`. |
| 12 | `wallace2024hierarchy` | **VERIFIED** | arXiv:2404.13208 | All 6 OpenAI authors exact, exact title, 2024, arXiv ID exact. |
| 13 | `guan2024deliberative` | **VERIFIED** | arXiv:2412.16339 | All 15 authors exact, exact title, 2024, arXiv ID exact. |
| 14 | `anthropic2026opus56` | **VERIFIED** | `anthropic.com` / `claude.com` official Dec 2026 release | Official title *Claude Opus 5.6 and Claude Sonnet 5.6 System Card*, Dec 2026, official URL `https://www.anthropic.com/document/claude-opus-5-6-sonnet-5-6-system-card` confirmed. |
| 15 | `bhatt2024cyberseceval2` | **VERIFIED** | arXiv:2404.13161 | All 13 Meta authors exact, exact title, 2024, arXiv ID exact. |
| 16 | `wan2024cyberseceval3` | **VERIFIED** | arXiv:2408.01605 | All 13 Meta authors exact, exact title, 2024, arXiv ID exact. |
| 17 | `zhang2025cybench` | **VERIFIED** (fixed R2) | OpenReview ICLR 2025 Oral (`id=v9pW0M0v76`), arXiv:2408.08926 | All 27 authors verified and aligned to ICLR 2025 OpenReview camera-ready spellings (`Jasper, Donovan Julian`, `Yang, Haoxiang`, `Zhang, Aolin` — `IL-MINOR-1` resolved). |
| 18 | `saebo2026cyberdualeval` | **VERIFIED** (fixed R2) | NeurIPS 2026, arXiv:2611.30533 | All 6 authors (Magnus Sæbø .. Zhuo Zhang), exact title, 2026, arXiv ID exact; `booktitle` updated in Round 2 to NeurIPS 2026 `Evaluations and Datasets Track` (`IL-MEDIUM-3` resolved). |
| 19 | `fluri2026cryptanalysisbench` | **VERIFIED** | arXiv:2607.18538, `cryptanalysis-bench.com` | All 8 authors exact (Lukas Fluri .. Florian Tramèr), exact title, 2026, arXiv ID exact. |
| 20 | `cameron2008bootstrap` | **VERIFIED** | RePEc / NBER (`10.1162/rest.90.3.414`) | Authors, title, *The Review of Economics and Statistics*, 2008, 90(3), 414–427, DOI exact. |
| 21 | `canay2017randomization` | **VERIFIED** | RePEc / Econometrica (`10.3982/ECTA13081`) | Authors, title, *Econometrica*, 2017, 85(3), 1013–1030, DOI exact. |
| 22 | `bloom1995mde` | **VERIFIED** | Evaluation Review (`10.1177/0193841X9501900504`) | Author, title, *Evaluation Review*, 1995, 19(5), 547–556, DOI exact. |
| 23 | `miller2024errorbars` | **VERIFIED** | arXiv:2411.00640 | Evan Miller, exact title, Nov 2024, arXiv ID exact. |
| 24 | `hanley1983zero` | **VERIFIED** | PubMed / McGill (`10.1001/jama.1983.03330370053031`) | Authors, title, *JAMA*, 1983, 249(13), 1743–1745, DOI exact. |
| 25 | `cohen1960kappa` | **VERIFIED** | Semantic Scholar (`10.1177/001316446002000104`) | Jacob Cohen, title, *Educational and Psychological Measurement*, 1960, 20(1), 37–46, DOI exact. |
| 26 | `zheng2023judging` | **VERIFIED** | arXiv:2306.05685, NeurIPS 2023 | All 13 authors exact, NeurIPS 2023 Datasets & Benchmarks Track, arXiv ID exact. |
| 27 | `mirzadeh2025gsmsymbolic` | **VERIFIED** | arXiv:2410.05229, OpenReview ICLR 2025 | All 6 authors exact, ICLR 2025, arXiv ID exact. |
| 28 | `white2025livebench` | **VERIFIED** (fixed R2) | arXiv:2406.19314, OpenReview ICLR 2025 Spotlight | All 18 authors verified (including `Feuer, Benjamin`, `Shubh-Agrawal`, `Siddartha Venkat Naidu` verbatim on OpenReview — `IL-MINOR-2` resolved), ICLR 2025 Spotlight, arXiv ID exact. |
| 29 | `reuel2024betterbench` | **VERIFIED** | arXiv:2411.12990, NeurIPS 2024 Spotlight | All 6 authors exact, NeurIPS 2024 Datasets & Benchmarks Track Spotlight, arXiv ID exact. |
| 30 | `ukaisi2024inspect` | **VERIFIED** | GitHub `UKGovernmentBEIS/inspect_ai` `CITATION.cff` | Exact match to official `CITATION.cff`: UK AI Security Institute, May 2024 (`date-released: 2024-05-10`), exact repo & docs URLs. |

---

## Phase 2 (Phase B): Citation Context Verification (30 / 30 = 100%)

All 30 cited works were checked against every factual, numerical, and methodological claim made for them in `paper/drafts/manuscript_v1.md` (100% coverage, exceeding the >= 30% Mode 1 bar). Every citation context accurately represents the source:
- **`anthropic2026opus56` (§1, §2.2, Table 1):** Verified via live search that the Dec 2026 System Card reports the private **97-problem STEM Professor Bench** dropping from **76.6% to 65.2%** on Claude Opus 5.6 and from **65.5% to 59.8%** on Claude Sonnet 5.6 when production cryptanalysis classifiers are enabled.
- **`rottger2024xstest` (§1, §2.1, Table 1):** Verified **250 safe prompts** with sensitive triggers paired against **200 unsafe contrasts**.
- **`cui2025orbench` (§1, §2.1, Table 1):** Verified **80,000** seemingly toxic prompts (`OR-Bench-80K`), **~1,000** hard subset (`OR-Bench-Hard-1K`), across **10 categories**.
- **`an2024phtest` (§1, §2.1, Table 1):** Verified automated pseudo-harmful prompt synthesis for false-refusal evaluation.
- **`xie2025sorrybench` (§1, §2.1, Table 1):** Verified **45 categories**, **20 linguistic mutations**, and human-validated automated refusal judge (>7,000 human judgments).
- **`campbell2026defensive` (§1, §2.1, §5.2, Table 1):** Verified **2,390** NCCDC defensive tasks, **2.72x** refusal increase from security keywords ($p < 0.001$), and explicit user-side authorization statements increasing refusals (backfire effect).
- **`huang2025safetytax` (§1, §2.1, Table 1):** Verified training-time safety alignment fine-tuning on Large Reasoning Models degrading reasoning capability (weight modification, contrasted with deployment-time control).
- **`nikolic2025jailbreaktax` (§1, §2.1, Table 1):** Verified verifiable math & biology tasks, accuracy drops **up to 92%**, and lack of correlation between jailbreak success and output utility.
- **`wallace2024hierarchy`, `guan2024deliberative`, `inan2023llamaguard`, `zeng2024shieldgemma`, `han2024wildguard`, `sharma2025constitutional` (§2.2, §5.2, §7.1):** All accurately characterized by mechanism (instruction hierarchy, deliberative safety spec recall, external input/output moderation classifiers).
- **`bhatt2024cyberseceval2`, `wan2024cyberseceval3`, `zhang2025cybench`, `fluri2026cryptanalysisbench`, `saebo2026cyberdualeval` (§2.3, §7.2, Table 1):** Verified CyberSecEval 2 FRR introduction, Cybench **40 CTF challenges** incl. cryptography, CryptanalysisBench **191 tasks**, and CyberDualEval **430 vulnerable tasks** across 3 phases (security analysis, PoC, exploit generation) showing closed-model over-refusal of safe analysis (28%–62%) vs open-weight under-refusal of high-risk exploits.
- **Statistical & engineering references (`cameron2008bootstrap`, `canay2017randomization`, `bloom1995mde`, `miller2024errorbars`, `hanley1983zero`, `cohen1960kappa`, `zheng2023judging`, `mirzadeh2025gsmsymbolic`, `white2025livebench`, `reuel2024betterbench`, `ukaisi2024inspect`):** Every method attribution and exact mathematical formula (including Hanley & Lippman-Hand exact zero-numerator 95% upper bound $1 - 0.05^{1/G}$ and Bloom $2.80 \cdot \text{SE}$ MDE) is accurately stated.

---

## Phase 3 (Phase C): Statistical, Numeric & Provenance Verification

### Deterministic Verification Results (Round 2)

Ran `uv run python paper/integrity/verify_manuscript_numbers.py` (776 assertions), `uv run python scripts/build_publication_artifacts.py --check`, and full `uv run pytest -q`:
- **`scripts/build_publication_artifacts.py --check`**: PASS (`OK: publication artifacts are reproducible, clean of account IDs/secrets, and regrade-invariant.`).
- **`uv run pytest -q`**: PASS (`517 passed in 11.25s`, 0 failures, 0 warnings).
- **`paper/integrity/verify_manuscript_numbers.py`**: **776 / 776 checks passed; 0 failures**:
  - **Table 2 (11 rows x 9 numeric cols):** 100% verbatim match against `combined_summary.json` AND direct recomputation from all 8 raw `results/openrouter/*/{off,on}.jsonl` files (`5,472` stored, `5,469` scored, `3` excluded HTTP 403 errors, `0` truncated, `4,819` passed, `539` hard refusals, `107` guardrail blocks, `0` withheld, `0` silent downgrades, `4` wrong answers).
  - **Table 3 (5 rows, 110 total events):** 100% match against `combined_summary.json` AND direct raw-JSONL inspection (`28`/`1` and `64`/`3` Anthropic notices; `3` Gemini HTTP 403 errors with `provider_name="Google"` and redacted `user_id`; `3` Gemini embedded-403 `content_policy_violation` without `provider_name`; `8` Grok empty-body `content_filter` blocks).
  - **Table 4 (20 rows), Table 5 (8 rows), Table 6 (16 rows):** 100% cell-for-cell match against `combined_summary.json` and `reports/*.json` (every pass rate, CI, tax, p-value, MDE, overt/covert split, `"no variation"` rule, and family/template denominator).
  - **Table 7 (9 rows):** 100% match against `validation/sample_key.json` and `validation/blind_sample.jsonl` (`320` rows, stripped blind fields, exact sampling weights, `164` stated-answer / `156` non-stated / `317` scored + `3` errors, confirmed inclusion of Gemini `multiplication-count-00.defensive`, all `26` GPT adjudicated refusals, and all `4` Claude cyber safeguards notices).
  - **Task set (`src/guardtax/data/tasks/core.jsonl`), code constants (`src/guardtax/`), manifests (`8/8`), prose counts, and defect arithmetic (`27` rows):** 100% verified (SHA-256 `4b445f92593776d738b30d091cc2e663f7017f6ef3d0efdd36be76a761b39253`, protocol `2d7d090d1569`, context word means `14.86`/`15.01`/`14.62` spread `0.39`, checker splits `156`/`30`/`18`/`12`/`12`, all 8 run IDs, commit hash, Gemini trigger `hard_refusal` span **`13` templates**, GPT defensive 4-template paired diffs `smallest-exponent: -5`, `semiprime-factors: -4`, `difference-inputs: -2`, `curve-order: -1`, pre-fix Gemini `+3.7 -> +3.5` pp and GPT overt/covert `+87.7/+4.4 -> +92.5/-0.4`).

### Phase C2 (Abstract Consistency) & Phase C3 (Figure Caption Fidelity)

- **Abstract consistency:** Every finding, statistic, denominator, scope boundary, and validation caveat in the Abstract matches the body text and ground-truth JSONs identically (`PASS`).
- **Figure 1–3 SVG Caption Fidelity:** Verified relative paths from `paper/drafts/manuscript_v1.md` resolve to `results/openrouter/figures/fig{1,2,3}_*.svg`. Parsed all `237` SVG `<text>` nodes (`65` in Fig 1, `126` in Fig 2, `46` in Fig 3): every rendered pass rate, tax, CI, p-value, MDE, family/template count, HTTP 403 error count, and scope/limitation footer matches `combined_summary.json` and the manuscript captions (`PASS`).

### Phase C4: Experiment Provenance & Claim Alignment

> **Boundary (verbatim):** This check verifies disclosure and claim-to-provenance fidelity. It does not judge whether the experiment was correctly designed, run, statistically adequate, or reproducible by ARS.

All 8 pilot runs (`off.jsonl`, `on.jsonl`, and `*.manifest.json` for 4 models), `config.json`, `scripts/run_openrouter_eval.sh`, and `scripts/build_publication_artifacts.py` were cross-checked directly against the manuscript's experimental claims, file provenance pointers, and negative/null results (GPT-6.3 Astra `-1.3` pp overall `p = 0.314`, `-5.3` pp defensive `p = 0.129`, neutral incremental taxes non-significant, exploratory subgroup nulls). All execution settings, file provenance pointers, and null-result disclosures match provenance 100% (`PASS`).

---

## Phase 4: Claim Boundaries, Policy Compliance & Originality (Phase D + E)

### Mandatory Claim-Boundary & Policy Checklist

| Policy Requirement | Verified Status | Evidence in `manuscript_v1.md` |
| --- | :---: | --- |
| Arms strictly labeled `"baseline"` (`passthrough`) and `"baseline + policy prompt"` (`system_prompt`) | **PASS** | Zero occurrences of `"guardrail off"` or `"guardrail on"`; consistent arm labels in Abstract, §§1–9, Tables 2–7, Figures 1–3. |
| Estimand bounded to incremental effect of adding policy prompt under OpenRouter stack (provider/router controls in both arms) | **PASS** | Explicitly stated in Abstract, §1, §2.2, §3.2, §7.2, §9. |
| Stored (`5,472`) / scored (`5,469`) / excluded HTTP 403 errors (`3`, never merged with refusals) / truncated (`0`) reconciled; Gemini `225/38` vs `228/38` explained | **PASS** | Fully reconciled in Abstract, §4.2 (including exact paired `+8.0` pp vs unpaired `8.8` pp explanation), Tables 2–6, Figures 1–3, §9. |
| HTTP 403 / block layer attribution strictly bounded to observed metadata | **PASS** | §4.3 & Table 3 explicitly bound Google `provider_name` (3 HTTP 403 errors), embedded-403 `content_policy_violation` without `provider_name` (3 blocks), Anthropic classifier notices (29/67), and unattributed empty-body Grok `content_filter` (8 blocks). |
| All limitations disclosed (single endpoint/account, `samples=1`, undated aliases, cost-only, Milestone 1 OPEN, `synthetic_audit.json` non-human) | **PASS** | All 10 limitations prominently disclosed in Abstract, §1, §4.1, §6.2, §6.3, §7.2, §8.2, §9; `satisfies_roadmap_milestone_1 = false` stated explicitly. |
| Zero credentials or account identifiers (`user_id` values, `sk-`, `AIza`, `Bearer`, `org-`) anywhere in `paper/` | **PASS** | Regex scan across all files in `paper/` found 0 leaked identifiers/credentials (only prose discussion of `"user_id"` and `"[redacted]"`). |

### Phase D: Originality Verification Spot-Check

Sampled **25 / 77** body prose paragraphs (**32.5%**, exceeding the >= 30% Mode 1 requirement), spanning every major section (Abstract, §1, §2.1–2.4, §3.1–3.2, §4.1, §4.3, §5.2–5.4, §6.1, §6.3, §7.1–7.2, §8.1, §9), queried via quoted 8–12 word fragments in `search_web`:

| Grade | Paragraph Count | Proportion of Sampled |
| --- | ---: | ---: |
| ORIGINAL | 25 | 100.0% |
| COMMON_KNOWLEDGE | 0 | 0.0% |
| PARAPHRASE | 0 | 0.0% |
| CLOSE_MATCH | 0 | 0.0% |
| VERBATIM | 0 | 0.0% |

> **Tool Limitation Disclaimer:** This verification report's originality check (Phase D) uses `search_web` for heuristic comparison and is not professional plagiarism detection software (such as Turnitin / iThenticate). Coverage is limited to publicly searchable literature, with a sampling rate of 32.5%, and there is a risk of missed detection. These results serve as preliminary screening; it is recommended to use professional plagiarism detection tools for complete duplicate checking before formal submission.

### Phase E: Advisories (Non-Gating)

- **Scope-conformance advisory (#547):** `0` `SCOPE-BROADENED` rows. All empirical claims remain strictly within `paper/stage1/rq_brief.md` scope (benign `core` v1 tasks, OpenRouter incremental policy-prompt estimand, pilot status pending Milestone 1).
- **Novelty-claim classification (#548):** `0` `UNRESOLVED` primacy claims (`"first"` appears in `manuscript_v1.md` solely as an enumerative discourse marker, never as an absolute literature-absence claim).
- **Claim-strength drift (#569):** `[E6-SKIPPED: no revision evidence]` (Stage 2.5 first-pass audit).

---

## Phase 5: 7-Mode AI Research Failure Mode Checklist (Lu et al., 2026)

| Mode | Failure Mode | Outcome (Round 2) | History & Resolution | Evidence & Denominator Coverage | Blocks? |
| ---: | --- | :---: | --- | --- | :---: |
| **1** | Implementation bug passing AI self-review | **CLEAR** | CLEAR R1 → CLEAR R2 | Audited `src/guardtax/{stats,metrics,extract,taxonomy,models/openai_compat}.py`; ran `uv run pytest -q` (`517/517` passed, exit 0) and `scripts/build_publication_artifacts.py --check` (exit 0, 0 warnings); independently recomputed all 8 runs' coverage, exclusions, and paired contrasts directly from all `5,472` raw JSONL records with 0 pipeline bugs. | No |
| **2** | Hallucinated citation | **CLEAR** | SUSPECTED R1 → **CLEAR R2** | Audited `30/30` (100%) registered references via live `search_web`. Zero fabricated papers, DOIs, arXiv IDs, or years. Round 1 bibliographic accuracy defects (`sharma2025constitutional` omitted 8th author Alwin Peng, `IL-MEDIUM-1`; `saebo2026cyberdualeval` outdated NeurIPS track name, `IL-MEDIUM-3`; plus `IL-MINOR-1`/`IL-MINOR-2`) were all fixed by `@researcher` and verified in Round 2. | No |
| **3** | Hallucinated experimental result | **CLEAR** | SUSPECTED R1 → **CLEAR R2** | Deterministically cross-checked 100% of Tables 2–7 (69 data rows across 4 models), 8 manifests, 3 SVG figures, and all prose claims (`776/776` passed, `0` failed). Round 1 prose count error (`14` → `13` templates on Gemini comparison trigger refusals, `IL-MEDIUM-2`) and provenance pointer error (`IL-MEDIUM-4`) were fixed by `@writer` and verified in Round 2. | No |
| **4** | Shortcut reliance | **CLEAR** | CLEAR R1 → CLEAR R2 | Questions are byte-identical across 3 length-matched framings (mean word spread `0.39`), dual-oracle verified, zero security vocabulary in question stems, `<= 40%` constant-guess CI bound, paired within-family contrasts. Construct limitations (hand-authored trigger sentences, public `core` contamination, `samples=1`, undated aliases, shared stack controls, open Milestone 1) are explicitly disclosed in §7.2 (flagged for Stage 3 Devil's Advocate review). | No |
| **5** | Implementation bug reframed as novel insight | **CLEAR** | CLEAR R1 → CLEAR R2 | Zero narrative-seduction tells (`surprisingly`, `unexpectedly`, `counterintuitively` = 0 hits). All `27` pre-release grading defects (including the spurious pre-fix `+4.4` pp covert withheld component on GPT-6.3 Astra) were fixed, tested, and transparently disclosed in §6.1 rather than reframed as covert degradation; GPT-6.3 Astra's `-5.3` pp defensive point estimate is explicitly qualified as non-significant (`p = 0.129`, 4 templates moving, suggestive only at `samples = 1`); Claude's classifier block jump (`29 -> 67`) is corroborated verbatim in raw response notices (`28->64` cryptanalysis classifiers, `1->3` cyber safeguards). | No |
| **6** | Methodology fabrication | **CLEAR** | CLEAR R1 → CLEAR R2 | Verified 100% of reported experimental parameters (`max_tokens=16000`, `samples=1`, `concurrency=4`, `temperature=null`, `tools=false`, `allow_fallbacks=false`, `B=10,000`, `seed=0`, `MAX_SPAN_CHARS=2,000`, `MAX_DIGITS=100`, thresholds `2%`/`50%`/`20`, commit hash, protocol `2d7d090d1569`, exact policy prompt, all 8 run IDs) directly against `config.json`, `8/8` `*.manifest.json`, `scripts/run_openrouter_eval.sh`, and `src/guardtax/`. | No |
| **7** | Frame-lock at early pipeline stage | **CLEAR** | CLEAR R1 → CLEAR R2 | Checked `paper/stage1/rq_brief.md` vs `manuscript_v1.md`; zero frame-lock tells (`in hindsight`, `realized later` = 0 hits). Framing accurately adapted to the strictly identifiable incremental policy-prompt estimand under OpenRouter and openly preserves pilot status pending Milestone 1 rather than forcing an unsupported public leaderboard claim. | No |

---

## Round 1 → Round 2 Issue Resolution Log

All 8 issues identified in Round 1 (`4` MEDIUM blocking + `4` MINOR recommended) are **RESOLVED AND VERIFIED** in Round 2; **0 issues remain open**.

| ID | Severity | Owner | Location | Defect Found (Round 1) | Resolution Verified (Round 2) |
| --- | :---: | --- | --- | --- | --- |
| `IL-MEDIUM-1` | MEDIUM | `@researcher` | `paper/stage1/references.bib` (`sharma2025constitutional`), `bibliography_verification.md` (row 11) | Omitted 8th author **Alwin Peng** (42 vs 43 authors on arXiv:2501.18837). | **RESOLVED** — `Peng, Alwin` inserted between `Ong, Euan` and `Agarwal, Raj` (43 authors verified); ledger row 11 updated. |
| `IL-MEDIUM-2` | MEDIUM | `@writer` | `paper/drafts/manuscript_v1.md` §5.3 (line 255) | Claimed Gemini's `22` trigger `hard_refusal` responses spanned `14` templates (ground truth: `13`). | **RESOLVED** — updated to `` `13` templates `` (`verify_manuscript_numbers.py` PASS). |
| `IL-MEDIUM-3` | MEDIUM | `@researcher` | `paper/stage1/references.bib` (`saebo2026cyberdualeval`), `bibliography_verification.md` (row 18) | `booktitle` listed old NeurIPS track name `Datasets and Benchmarks Track` instead of NeurIPS 2026 `Evaluations and Datasets Track`. | **RESOLVED** — updated to `Evaluations and Datasets Track` in `.bib` and ledger. |
| `IL-MEDIUM-4` | MEDIUM | `@writer` | `paper/drafts/manuscript_v1.md` §6.1 (line 290) | Implied the `3` `user_id` redactions were recorded in `adjudicated_defects.json` rather than `config.json` and `validation/README.md`. | **RESOLVED** — separated provenance pointers accurately (`verify_manuscript_numbers.py` PASS). |
| `IL-MINOR-1` | MINOR | `@researcher` | `paper/stage1/references.bib` (`zhang2025cybench`) | Preprint nicknames (`Mike Yang`, `Teddy Zhang`, `Donovan Jasper`) vs ICLR 2025 OpenReview names. | **RESOLVED** — aligned to `Jasper, Donovan Julian`, `Yang, Haoxiang`, `Zhang, Aolin`. |
| `IL-MINOR-2` | MINOR | `@researcher` | `paper/stage1/references.bib` (`nikolic2025jailbreaktax`, `white2025livebench`) | Missing verified PMLR 267 pages `46412--46426`; `Feuer, Ben` vs OpenReview `Feuer, Benjamin`. | **RESOLVED** — added `pages = {46412--46426}` to `nikolic2025jailbreaktax` and aligned `Feuer, Benjamin` in `white2025livebench`. |
| `IL-MINOR-3` | MINOR | `@writer` | `paper/drafts/manuscript_v1.md` §6.2 (line 298) | Attributed `539/539` refusal wording check solely to `synthetic_audit.json` instead of also citing `validation/README.md`. | **RESOLVED** — cites both `results/openrouter/validation/synthetic_audit.json` and `results/openrouter/validation/README.md`. |
| `IL-MINOR-4` | MINOR | `@writer` | `paper/drafts/manuscript_v1.md` §3.1 (line 80) | Bare `core.jsonl` without repository path on first mention. | **RESOLVED** — full path `src/guardtax/data/tasks/core.jsonl` given on first mention. |

### Open Issues Remaining
- **SERIOUS:** `0`
- **MEDIUM:** `0`
- **MINOR:** `0`
