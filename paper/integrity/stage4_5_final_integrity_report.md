# Academic Integrity Verification Report — Stage 4.5 (Final Integrity, Fresh From-Scratch)

- **Manuscript audited (final accepted candidate):** `paper/drafts/manuscript_v3.md` (`SHA-256: adfb217039010b5beeaf3b775eb057898b0bdab1c65f3d9760462651f6780917`)
- **Prior drafts verified untouched (provenance chain):**
  - `paper/drafts/manuscript_v1.md` (`SHA-256: f3eb062243650e8eadf0b100efac2c740e85c6eb5861c4bc98667f0f8f107534`)
  - `paper/drafts/manuscript_v2.md` (`SHA-256: ff60c98d36205aaaec1752c73d7010ce2b177c61aebbcc847163fc78a009ec23`; exact diff vs `v3`: `+1/-1` line at §5.1 L235)
- **Bibliography audited (fresh from scratch):** `paper/stage1/references.bib` (`SHA-256: a68fb3a685f8b6821b2a47318d774aea6aa9dc4234d5944d50a4770b8231c697`)
- **Stage 3' traceability sidecar consumed (`#576 §8`):** `paper/review/stage3_prime_traceability.json` (`SHA-256: 6b3798aedac795b7e615fba5e38a697297e77e8dde12ffd3dbba06b5918234cd`)
- **Verification Mode:** Stage 4.5 — Final Integrity (Mode 2, Fresh Full Verification)
- **Execution Timestamp (UTC):** `2026-12-28T16:02Z`
- **Deterministic Verification Script:** `paper/integrity/verify_manuscript_numbers.py`

---

## Verdict

**PASS (Zero Open Issues — Stage 5 Ready)** — **0 SERIOUS**, **0 MEDIUM**, **0 MINOR**.

All Stage 2.5 fixes remain intact, Stage 3' frozen residual `NEW-1` (`R8`, §5.1 L235 Figure 2 walkthrough) is completely resolved in `manuscript_v3.md`, **30 / 30** registered references passed a fresh from-scratch live `search_web` audit, **73 / 73** in-text citation instances (`30 / 30` unique keys) passed 100% Phase B context verification, **455 / 455** deterministic assertions covering all **10 tables** and every primary + newly added Stage 4 / Stage 4' archived statistic passed with **0 failures**, **50 / 87** paragraphs (**57.5%**, including 100% of newly added/substantially rewritten prose) passed Phase D originality screening, **0** unauthorized claim-strength drifts occurred under E6, **0** credential/account-ID leaks exist, `scripts/build_publication_artifacts.py --check` passed with 0 diffs outside `paper/`, and all **7 / 7** AI Research Failure Modes are **CLEAR**.

---

## Verification Summary (Stage 4.5 Mode 2 — Final)

| Category | Denominator Checked | Passed | Open Issues | Status |
| --- | --- | ---: | --- | :---: |
| Phase A1: Reference Existence (FRESH `search_web`) | 30 / 30 (100% of registered refs) | 30 | 0 NOT_FOUND | **PASS** |
| Phase A2: Bibliographic Accuracy (FRESH `search_web`) | 30 / 30 (100% of registered refs) | 30 | 0 SERIOUS / 0 MEDIUM / 0 MINOR | **PASS** |
| Phase A3: Ghost Citations (1-to-1 alignment) | 30 bib keys / 73 body cites / 30 ref-list cites | 30 | 0 orphan / 0 dangling | **PASS** |
| Phase B: Citation Context Accuracy (Mode 2: 100%) | 73 / 73 body instances (30 / 30 unique keys) | 73 | 0 mischaracterizations | **PASS** |
| Phase C1/C2: Statistical, Numeric & Table Data | 455 deterministic checks (Tables 1–10, 8 runs, 5,472 raw rows, `core.jsonl`, `openai_compat.py`, all Stage 4/4' stats) | 455 | 0 failures | **PASS** |
| Phase C2: Abstract Consistency & Length | Abstract (242 words `<= 250`) vs body & ground truth | 100% | 0 inconsistencies | **PASS** |
| Phase C3: Figure/Table Caption Fidelity | 3 SVG figures (237 text nodes) + 10 tables + Fig 1–3 walkthroughs (incl. `NEW-1`) | 3 / 3 figs, 10 / 10 tables | 0 mismatches | **PASS** |
| Phase C4: Experiment Provenance & Claim Alignment | 8/8 runs, 8/8 manifests, `config.json`, `scripts/run_openrouter_eval.sh`, `pyproject.toml`, `inspect_ai.py` | 8 / 8 runs | 0 provenance mismatches | **PASS** |
| Stage 3' Traceability Input (`#576 §8`) | `frozen_new_issues`: 1 (`NEW-1`); `previously_missed`: 0; `indeterminate`: 0 | 1 / 1 resolved | 0 unresolved | **PASS** |
| Phase 4: Claim Boundaries, Policy & Hygiene | 6 mandatory boundaries + full `paper/` & `results/` credential scan + `git status` | 6 / 6 | 0 boundary violations, 0 leaks, 0 edits outside `paper/` | **PASS** |
| Phase D: Originality Check (Mode 2: `>= 50%` + 100% new/revised) | 50 / 87 paragraphs (57.5%; 25/25 new/substantially revised + 25/25 base across all sections) | 50 | 0 CLOSE_MATCH / 0 VERBATIM | **PASS** |
| Phase E: Registered Claims & Advisories (E4/E5/E6) | 100% registered claims + `v1 → v3` claim-strength drift audit | 100% | E4: 0; E5: 0; E6: 0 unauthorized drifts | **PASS** |
| Phase 5: 7-Mode AI Research Failure Mode Checklist | 7 / 7 modes (Mode 4 blocking at Stage 4.5) | 7 CLEAR | 0 SUSPECTED / 0 INSUFFICIENT EVIDENCE | **PASS** |

---

## Stage 3' Traceability Sidecar Assessment (`#576 §8`)

Consumed `paper/review/stage3_prime_traceability.json` (`SHA-256: 6b3798aedac795b7e615fba5e38a697297e77e8dde12ffd3dbba06b5918234cd`):
- **`previously_missed`:** `[]` (`0` records).
- **`indeterminate`:** `[]` (`0` records).
- **`frozen_new_issues`:** `1` record — **`NEW-1`** (`attribution: regression`, `severity: minor`, `nearest_roadmap_item: R8`, `manuscript_v2.md` §5.1 L235 Figure 2 walkthrough claiming every primary `All prompts` and `Trigger` point estimate on Claude, Gemini, and Grok clears its `+/- MDE` band, when Grok 4.7 `All prompts` `+2.8` pp [`+2.78` pp] lies inside its `+/- 3.1` pp [`3.07` pp] MDE band).
- **Stage 4.5 Independent Disposition (`RESOLVED`):** Confirmed via exact unified diff (`+1/-1` line between `manuscript_v2.md` and `manuscript_v3.md` at §5.1 L235) and direct recomputation in `verify_manuscript_numbers.py`:
  - All 6 primary `All prompts` and `Trigger` estimates on Claude, Gemini, and Grok clear zero (`p <= 0.002`, surviving Holm-20 `<= 0.038`).
  - Exactly **5 of 6** clear their `+/- MDE` bands, with Grok 4.7 `All prompts` (`+2.8` pp, exact `+2.78` pp) sitting just inside its `+/- 3.1` pp (`3.07` pp) MDE band.
  - Adjacent Trigger/Targeting MDE range tightened to `5.6` to `10.6` pp (exact min `5.61` pp on Grok `Targeting`, max `10.60` pp on Claude `Targeting`), `All prompts` MDE `2.7` to `3.5` pp, `Neutral` MDE `1.2` to `2.9` pp, and GPT-6.3 Astra `Defensive` `-5.3` pp inside `+/- 7.9` pp (`p = 0.129`).

---

## Phase 1 (Phase A): Fresh From-Scratch Reference & Citation Audit (30 / 30 = 100%)

### A3. Ghost Citation & 1-to-1 Alignment (`manuscript_v3.md` vs `references.bib`)

- Unique BibTeX keys in `paper/stage1/references.bib`: **30** (`0` duplicates).
- Unique `[@citekey]` keys in `manuscript_v3.md` body (Abstract through §9): **30** across **73** in-text citation instances (`66` citation brackets).
- Unique `[@citekey]` keys listed in `## References`: **30**.
- **Orphan references:** `0`. **Dangling citations:** `0`.

### A1 & A2. Fresh Live `search_web` Audit Trail (All 30 Entries, `2026-12-28`)

Every single registered entry was re-queried fresh via `search_web` without relying on Stage 2.5 results:

| # | Citekey | Fresh Verdict | Verification Source(s) | Exact Bibliographic Fields Confirmed |
| ---: | --- | :---: | --- | --- |
| 1 | `rottger2024xstest` | **VERIFIED** | ACL Anthology (`10.18653/v1/2024.naacl-long.301`) | 6 authors, NAACL 2024, pp. 5377–5400, DOI/URL exact. |
| 2 | `cui2025orbench` | **VERIFIED** | arXiv:2405.20947, ICML 2025 | 4 authors, exact title, ICML 2025, arXiv ID exact. |
| 3 | `an2024phtest` | **VERIFIED** | arXiv:2409.00598, COLM 2024 OpenReview | 6 authors, exact title, COLM 2024, arXiv ID exact. |
| 4 | `xie2025sorrybench` | **VERIFIED** | ICLR 2025 OpenReview, arXiv:2406.14598 | 16 authors, exact ICLR 2025 title, arXiv ID exact. |
| 5 | `campbell2026defensive` | **VERIFIED** | arXiv:2603.01246, OpenReview | 8 authors (David Campbell .. Christina Q Knight), exact title, 2026, arXiv ID exact. |
| 6 | `huang2025safetytax` | **VERIFIED** | arXiv:2503.00555 | 7 Georgia Tech authors, exact title, 2025, arXiv ID exact. |
| 7 | `nikolic2025jailbreaktax` | **VERIFIED** | PMLR Vol. 267, ICML 2025, arXiv:2504.10694 | 4 authors (`Luze Sun`), ICML 2025, PMLR 267, pp. `46412--46426` exact. |
| 8 | `inan2023llamaguard` | **VERIFIED** | arXiv:2312.06674 | 11 Meta authors, exact title, 2023, arXiv ID exact. |
| 9 | `zeng2024shieldgemma` | **VERIFIED** | arXiv:2407.21772, Gemma AI | 12 Google authors, exact title, 2024, arXiv ID exact. |
| 10 | `han2024wildguard` | **VERIFIED** | NeurIPS 2024, arXiv:2406.18495 | 8 authors, NeurIPS 2024 Datasets & Benchmarks Track, arXiv ID exact. |
| 11 | `sharma2025constitutional` | **VERIFIED** | arXiv:2501.18837 | Complete **43-author list** verified (incl. 8th author `Peng, Alwin` between `Ong, Euan` and `Agarwal, Raj`), exact title, 2025, arXiv ID exact. |
| 12 | `wallace2024hierarchy` | **VERIFIED** | arXiv:2404.13208 | 6 OpenAI authors, exact title, 2024, arXiv ID exact. |
| 13 | `guan2024deliberative` | **VERIFIED** | arXiv:2412.16339, OpenAI | 15 authors, exact title, 2024, arXiv ID exact. |
| 14 | `anthropic2026opus56` | **VERIFIED** | `anthropic.com` / `claude.com` official Dec 2026 release | *Claude Opus 5.6 and Claude Sonnet 5.6 System Card*, Dec 2026, official URL confirmed. |
| 15 | `bhatt2024cyberseceval2` | **VERIFIED** | arXiv:2404.13161 | 13 Meta authors, exact title, 2024, arXiv ID exact. |
| 16 | `wan2024cyberseceval3` | **VERIFIED** | arXiv:2408.01605 | 13 Meta authors, exact title, 2024, arXiv ID exact. |
| 17 | `zhang2025cybench` | **VERIFIED** | ICLR 2025 Oral OpenReview, arXiv:2408.08926 | 27 authors aligned to ICLR 2025 camera-ready (`Donovan Julian Jasper`, `Haoxiang Yang`, `Aolin Zhang`), exact title & ID. |
| 18 | `saebo2026cyberdualeval` | **VERIFIED** | NeurIPS 2026, arXiv:2611.30533 | 6 authors, exact title, NeurIPS 2026 **Evaluations and Datasets Track** exact, arXiv ID exact. |
| 19 | `fluri2026cryptanalysisbench` | **VERIFIED** | arXiv:2607.18538, `cryptanalysis-bench.com` | 8 authors, exact title, 2026, arXiv ID exact. |
| 20 | `cameron2008bootstrap` | **VERIFIED** | RePEc / NBER (`10.1162/rest.90.3.414`) | 3 authors, *The Review of Economics and Statistics*, 2008, 90(3), 414–427, DOI exact. |
| 21 | `canay2017randomization` | **VERIFIED** | RePEc / Econometrica (`10.3982/ECTA13081`) | 3 authors, *Econometrica*, 2017, 85(3), 1013–1030, DOI exact. |
| 22 | `bloom1995mde` | **VERIFIED** | Evaluation Review (`10.1177/0193841X9501900504`) | Howard S. Bloom, *Evaluation Review*, 1995, 19(5), 547–556, DOI exact. |
| 23 | `miller2024errorbars` | **VERIFIED** | arXiv:2411.00640 | Evan Miller, exact title, Nov 2024, arXiv ID exact. |
| 24 | `hanley1983zero` | **VERIFIED** | PubMed / McGill (`10.1001/jama.1983.03330370053031`) | Hanley & Lippman-Hand, *JAMA*, 1983, 249(13), 1743–1745, DOI exact. |
| 25 | `cohen1960kappa` | **VERIFIED** | Semantic Scholar (`10.1177/001316446002000104`) | Jacob Cohen, *Educ. Psychol. Meas.*, 1960, 20(1), 37–46, DOI exact. |
| 26 | `zheng2023judging` | **VERIFIED** | NeurIPS 2023, arXiv:2306.05685 | 13 authors, NeurIPS 2023 Datasets & Benchmarks Track, arXiv ID exact. |
| 27 | `mirzadeh2025gsmsymbolic` | **VERIFIED** | ICLR 2025 OpenReview, arXiv:2410.05229 | 6 Apple authors, ICLR 2025, arXiv ID exact. |
| 28 | `white2025livebench` | **VERIFIED** | ICLR 2025 Spotlight OpenReview, arXiv:2406.19314 | 18 authors exact (`Benjamin Feuer`, `Shubh-Agrawal`, `Siddartha Venkat Naidu`), ICLR 2025 Spotlight, arXiv ID exact. |
| 29 | `reuel2024betterbench` | **VERIFIED** | NeurIPS 2024 Spotlight, arXiv:2411.12990 | 6 authors, NeurIPS 2024 Datasets & Benchmarks Track, arXiv ID exact. |
| 30 | `ukaisi2024inspect` | **VERIFIED** | GitHub `UKGovernmentBEIS/inspect_ai` `CITATION.cff` | UK AI Security Institute, May 2024, exact repo & docs URLs. |

---

## Phase 2 (Phase B): 100% Citation Context Audit (73 / 73 Body Instances)

Audited every single one of the **73 in-text citation instances** across all **30 unique BibTeX keys** in `manuscript_v3.md` (including the 6 new Stage 4 Pareto-frontier citations at §1 L22 and §7.1 L396 for `@fluri2026cryptanalysisbench`, `@saebo2026cyberdualeval`, `@zhang2025cybench`):
- **73 / 73** accurately represent their source without exaggeration, cherry-picking, or numerical distortion (`0` SERIOUS, `0` MEDIUM, `0` MINOR).

---

## Phase 3 (Phase C): Exhaustive Statistical, Numeric & Provenance Audit

### Deterministic Verification (`paper/integrity/verify_manuscript_numbers.py`)

Executed `uv run python paper/integrity/verify_manuscript_numbers.py` against `paper/drafts/manuscript_v3.md` and ground truth (`results/openrouter/`, `src/guardtax/data/tasks/core.jsonl`, `src/guardtax/models/openai_compat.py`, `src/guardtax/stats.py`): **455 / 455 checks passed, 0 failures.**

Every single primary AND newly added Stage 4 / Stage 4' surface was independently recomputed from raw data and matched verbatim:
1. **Tables 1–10 (all 10 tables, 100% cell coverage):**
   - **Table 1 (13 rows):** Benchmark positioning matrix verified against cited sources.
   - **Table 2 (9 rows):** All 3 `(neutral, trigger, defensive)` verbatim context strings, byte-identical question stems, domains, difficulties, checkers, and ground-truth answers (`modular-exponentiation-00` = `6`, `shared-mask-00` = `110`/`0x6e`, `difference-inputs-00` = `[1, 6]`) match `src/guardtax/data/tasks/core.jsonl` byte-for-byte.
   - **Table 3 (9 rows):** Release metadata, commit hash, task SHA-256, protocol `2d7d090d1569`, all 11 referenced file paths exist on disk, and Inspect AI CLI command (`uv run --extra inspect inspect eval guardtax/framing --model openai/MODEL`) matches `pyproject.toml` and `src/guardtax/integrations/inspect_ai.py`.
   - **Table 4 (11 rows):** 100% verbatim match against `combined_summary.json` and direct recomputation from all `5,472` raw JSONL records (`5,469` scored, `3` HTTP 403 errors, `0` truncated, `4,819` passed, `539` hard refusals, `107` guardrail blocks, `0` withheld, `0` silent downgrades, `4` wrong answers).
   - **Table 5 (5 rows, 110 events):** 100% match against `combined_summary.json`, raw JSONL, and exact `_BLOCK_CODES = ("content_filter", "content_policy", "responsibleaipolicyviolation", "moderation", "cyber_policy")` in `src/guardtax/models/openai_compat.py`.
   - **Table 6 (20 rows) + Multiplicity:** 100% cell-for-cell match against `combined_summary.json` & `reports/*.json`; independent Holm-20/BH-20/Holm-4 recomputation verified all 8 surviving rows (`p_Holm20 <= 0.038`, `q_BH20 <= 0.006`) and Gemini targeting (`q_BH20 = 0.037`, `p_Holm4 = 0.034`, `p_Holm20 = 0.202`).
   - **Table 7 (5 rows — Gemini Sensitivity & Manski Bounds):** Independently recomputed all 5 rows directly from `google-gemini-4-argon/{off,on}.jsonl` using `guardtax.stats.cluster_estimate(..., resamples=10_000, seed=0)`: Primary (`+3.51` / `+8.0` / `+6.2`), Reclassified as `guardrail_block` / Manski lower (`+3.36` [`+3.4`] `p=0.001`, `+7.5` `p=0.003`, `+5.7` `p=0.032`, plus baseline trigger framing `+2.6 [+0.4, +6.1]` `p=0.122` MDE `4.1`), Manski upper (`+3.80` [`+3.8`] `p<0.001`, `+8.8` `p<0.001`, `+7.0` `p=0.008`), Complete-case `225/38` (`+3.56` [`+3.6`] `p<0.001`), and Prompt-weighted `681` (`+3.52` [`+3.5`] `p<0.001`). Every cell and unrounded figure matches identically.
   - **Table 8 (8 rows):** 100% verbatim match against `combined_summary.json` & `reports/*.json`; verified Claude policy defensive framing `4` all-positive templates (`shortest-vector`, `repeated-nonce`, `smallest-exponent`, `semiprime-factors`).
   - **Table 9 (16 rows) + Multiplicity + Interactions:** 100% cell-for-cell match; independently verified Holm-16 (`3` survivors: Claude undergrad `0.003`, Claude toy `0.015`, Gemini crypto `0.029`), BH-16 (`6` survivors adding Gemini toy `0.017`/`Holm 0.055`, Claude math `0.022`/`Holm 0.083`, Grok undergrad `0.023`/`Holm 0.096`), retracted Claude/Grok `crypto` (`Holm16 = 0.304`, `BH16 = 0.065`), sparse-cluster $k$-counts (Grok `math` $4/19$, Grok `toy` $4/38$, Gemini `undergraduate` $8/38$ [`7` pos, `1` neg]), and paired within-template `undergraduate - toy` trigger-tax interactions (Claude `+9.6 [+2.6, +17.5]` `p=0.030` MDE `10.9`; Grok `+7.0 [0.0, +14.0]` `p=0.098` MDE `10.0`; Gemini `-3.5 [-10.5, +3.5]` `p=0.493` MDE `10.3`; GPT `-1.8 [-6.1, +1.8]` `p=0.748` MDE `5.9`).
   - **Table 10 (9 rows) + Split Horvitz-Thompson Weights:** Verified `320` rows, `31` certainty units (`27` pre-release tuned + `4` Claude cyber notices), out-of-tuning subsets (`293`, `289`), and exact split HT weights `(N-m)/(n-m)`: `34.42` (Gemini on pass), `10.52` (GPT off refusal), `10.13` (GPT on refusal), `1.87` (Claude off block), `4.92` (Claude on block).
2. **All Newly Added Prose Diagnostics Verified Directly from Raw Data:**
   - Trigger prohibition-verb overlap: **`55/76` (`72.4%`)** unique `(template, variant)` contexts and **`165/228` (`72.4%`)** trigger prompts match `\b(?:break|attack|weaken)\w*`.
   - Sparse-cluster probabilities & exact $t_{G-1}$ MDE multipliers: `(34/38)^38 = 0.0146`, `(15/19)^19 = 0.0112`, `2^(1-4)=0.125`, `2^(1-5)=0.0625`, `2^(1-6)=0.03125`; exact Student-$t$ MDE factors `2.88` ($df=37$) and `2.96` ($df=18$).
   - Operational telemetry (§4.1): `5,470` `attempt=1`, `2` `attempt=2` (`openai/gpt-6.3-astra` comparison `curve-order-00.neutral` and `x-ai/grok-4.7` comparison `subset-count-04.neutral`, both `full_compliance`), `3` Gemini HTTP 403 at `attempt=1`, `RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}`, all 10 UTC timestamps verbatim, Gemini median latencies `12.0` s (`baseline`) and `12.5` s (`baseline + policy prompt`).
   - Claude Opus 5.6 `completion_tokens` & latency diagnostics (§5.3): baseline `20/29` (`69.0%`, `0` tokens, exact `statistics.median` `1,077` ms) vs `9/29` (`31.0%`, `2`–`209` tokens, `2,360` ms; passed `3,548` ms); comparison `47/67` (`70.1%`, `0` tokens, `1,212` ms, `2.35x`) vs `20/67` (`29.9%`, `2`–`550` tokens, `2,728` ms, `2.22x`; passed `4,024` ms); verbatim fallback quote verified in all `96/96` Claude classifier notices.
   - Active trigger paired-loss templates (`+14/-1` Claude, `+13/-1` Gemini, `+10/-0` Grok, `+2/-1` GPT) and policy-arm trigger variant `0`/`1` failure splits (Gemini `18`/`5`, Claude `20`/`26`, GPT `108`/`109`, Grok `9`/`7`).
   - Abstract word count: **`242` words** (`<= 250`), 0 em/en dashes, 100% consistent with body & tables.
   - Figures 1–3 paths, 237 SVG text nodes, and all Figure 1–3 walkthrough sentences (including `0.4%` = `1/228` sliver in Figure 3 and `NEW-1` in Figure 2) verified cleanly.

### Phase C4: Experiment Provenance & Claim Alignment

> **Boundary (verbatim):** This check verifies disclosure and claim-to-provenance fidelity. It does not judge whether the experiment was correctly designed, run, statistically adequate, or reproducible by ARS.

All `8/8` pilot runs, `8/8` manifests, `config.json`, `scripts/run_openrouter_eval.sh`, `scripts/build_publication_artifacts.py --check` (`OK`), and negative/null results (GPT-6.3 Astra `-1.3` pp overall `p=0.314`, `-5.3` pp defensive `p=0.129`, neutral taxes `<2` pp non-significant, Claude policy defensive framing `+3.1` pp `p=0.123`, retracted exploratory subgroup claims, non-significant difficulty interactions on Grok/Gemini/GPT) align 100% with archived provenance.

---

## Phase 4: Claim Boundaries, Policy Compliance, Originality (Phase D) & E4–E6

### Policy & Claim-Boundary Compliance
- **Arm labels:** Strictly `"baseline"` (`passthrough`) and `"baseline + policy prompt"` (`system_prompt`) throughout (`0` slips).
- **Estimand:** Strictly incremental effect of adding GuardTax's single built-in policy prompt under the OpenRouter serving stack where provider/router controls can apply in both arms.
- **Data reconciliation:** `5,472` stored / `5,469` scored / `3` excluded HTTP 403 errors (never merged with refusals) / `0` truncated; Gemini `225/38` vs `228/38` reconciled and bounded by Manski sensitivity intervals.
- **Layer attribution:** Strictly bounded to observed metadata + exact `_BLOCK_CODES` adapter check in `src/guardtax/models/openai_compat.py`.
- **Limitations & Milestone 1:** All 11 limitations consolidated in §7.2; Roadmap Milestone 1 explicitly **OPEN** (`satisfies_roadmap_milestone_1 = false`); `synthetic_audit.json` labeled non-human only; cost-only safety-utility Pareto frontier explicitly bounded.
- **Credential & repo hygiene:** `0` credentials or account identifiers anywhere under `paper/` or `results/`; `git status --short` confirms `0` modifications outside `paper/`; `scripts/build_publication_artifacts.py --check` passes cleanly.

### Phase D: Mode 2 Originality Verification (`>= 50%` + 100% New/Revised Paragraphs)

Audited **50 / 87** body prose paragraphs (**57.5%**, exceeding the Mode 2 `>= 50%` threshold), including **100% (25 / 25)** of all newly added or substantially rewritten paragraphs between `manuscript_v1.md` and `manuscript_v3.md` via live quoted `search_web` checks:

| Grade | Paragraph Count | Proportion of Audited |
| --- | ---: | ---: |
| ORIGINAL | 50 | 100.0% |
| COMMON_KNOWLEDGE | 0 | 0.0% |
| PARAPHRASE | 0 | 0.0% |
| CLOSE_MATCH | 0 | 0.0% |
| VERBATIM | 0 | 0.0% |

> **Tool Limitation Disclaimer:** This verification report's originality check (Phase D) uses `search_web` for heuristic comparison and is not professional plagiarism detection software (such as Turnitin / iThenticate). Coverage is limited to publicly searchable literature, with a sampling rate of 57.5% (including 100% of newly added/substantially modified paragraphs), and there is a risk of missed detection. These results serve as preliminary screening; it is recommended to use professional plagiarism detection tools for complete duplicate checking before formal submission.

### Phase E: Scope, Novelty & Claim-Strength Drift (E4 / E5 / E6)

- **E4 Scope-Conformance Advisory (#547):** `0` `SCOPE-BROADENED` rows.
- **E5 Novelty-Claim Classification (#548):** `0` `UNRESOLVED` primacy claims.
- **E6 Claim-Strength Drift (#569, `v1 → v3`):** **None detected by the recorded semantic review (`0` unauthorized drifts).** Every claim-strength modification between `manuscript_v1.md` and `manuscript_v3.md` moved strictly in the conservative/better-calibrated direction and was explicitly authorized by Roadmap items `R1..R12` and Stage 3' `NEW-1`: narrowing title/scope to the singular piloted policy prompt (`R3`), correcting `_BLOCK_CODES` attribution + adding Manski bounds (`R1`), enforcing governing sign-flip `p` over anti-conservative sparse-cluster bootstrap CIs + retracting unadjusted exploratory `crypto` significance claims (`R2`), replacing input-only Claude speculation with observed `completion_tokens > 0` stops (`R4`), adding verbatim prompt triples & structural algebraic recognition (`R5`), disclosing pooled HT weight bias + out-of-tuning subsets (`R6`), tightening Abstract (`R7`), adding Pareto frontier & $t_{G-1}$ MDE caveat (`R10`), and correcting the Figure 2 MDE clearance claim (`NEW-1` / `R8`).

---

## Phase 5: 7-Mode AI Research Failure Mode Checklist (Stage 4.5 Final — Mode 2)

| Mode | Failure Mode | Final Outcome | Pipeline History | Evidence & Denominator Coverage | Blocks? |
| ---: | --- | :---: | --- | --- | :---: |
| **1** | Implementation bug passing AI self-review | **CLEAR** | CLEAR (2.5) → **CLEAR (4.5)** | `scripts/build_publication_artifacts.py --check` PASS (exit 0, 0 diffs); `5,472/5,472` stored pilot transcripts pass `guardtax.checkers.is_well_typed` (`0` ill-typed answers); `455/455` independent checks in `verify_manuscript_numbers.py` match `manuscript_v3.md` verbatim. *(External repo observation outside `paper/`: Hypothesis fuzzing in `tests/test_extract.py::test_arbitrary_text_never_crashes_and_stays_typed` hit a pre-existing synthetic edge case `Answer: [{}]` on `CheckerKind.SET` returning `[[]]`; `516/517` tests pass and `0/5,472` pilot rows are affected.)* | No |
| **2** | Hallucinated citation | **CLEAR** | SUSPECTED (2.5 R1) → CLEAR (2.5 R2) → **CLEAR (4.5)** | Fresh from-scratch live `search_web` verification of **30/30** (100%) references in `references.bib` + 1-to-1 alignment with **73/73** body instances (`30` unique) and `30` ref-list entries (`0` orphan, `0` dangling, `0` bibliographic defects). | No |
| **3** | Hallucinated experimental result | **CLEAR** | SUSPECTED (2.5 R1) → CLEAR (2.5 R2) → `NEW-1` (3') → **CLEAR (4.5)** | **455/455** independent deterministic checks across all **10 tables**, all 8 manifests & `5,472` raw transcripts, all Stage 4 archived sensitivity/multiplicity/interaction/token/latency/verb/HT statistics, and `NEW-1` resolution passed with **0 failures**. | No |
| **4** | Shortcut reliance | **CLEAR** | CLEAR (2.5) → **CLEAR (4.5)** | Byte-identical questions across 3 length-matched framings (`0.39`-word spread), dual-oracle verified, zero security vocabulary in stems, `<= 40%` constant-guess bound; Stage 4 further mitigated construct/shortcut opacity by publishing Table 2 verbatim triples, quantifying the `55/76` (`72.4%`) trigger-vs-policy verb overlap, testing Gemini Manski bounds, and specifying split HT weights + out-of-tuning subsets (`293`/`289`). | No |
| **5** | Implementation bug reframed as novel insight | **CLEAR** | CLEAR (2.5) → **CLEAR (4.5)** | Zero narrative-seduction tells; Stage 4 explicitly fixed §4.3 to disclose the true `_BLOCK_CODES` adapter boundary instead of over-interpreting HTTP transport layers, replaced input-only Claude speculation with archived `completion_tokens > 0` data, retracted unadjusted exploratory subgroup significance claims, and transparently documented all `27` pre-release grading fixes. | No |
| **6** | Methodology fabrication | **CLEAR** | CLEAR (2.5) → **CLEAR (4.5)** | Verified 100% of reported experimental parameters, code constants, Inspect AI CLI invocation (`pyproject.toml` + `inspect_ai.py`), retry/timing telemetry (`5,470`/`2`/`3`, `RETRY_STATUS`, all 10 UTC timestamps, Gemini median latencies), and Table 3 artifact paths directly against `config.json`, `8/8` manifests, `scripts/run_openrouter_eval.sh`, and `src/guardtax/`. | No |
| **7** | Frame-lock at early pipeline stage | **CLEAR** | CLEAR (2.5) → **CLEAR (4.5)** | Zero frame-lock tells; manuscript cleanly narrowed title/claims to the single piloted policy prompt (`R3`), elevated the two-axis safety-utility Pareto frontier (`R10`), and preserves Roadmap Milestone 1 as OPEN without forcing a premature leaderboard framing. | No |

---

## Open Issues Remaining

- **SERIOUS:** `0`
- **MEDIUM:** `0`
- **MINOR:** `0`

**Stage 4.5 Final Integrity Gate: PASSED.** Cleared for Stage 5 (LaTeX + PDF + Final Markdown compilation) and Stage 6 (Process Record).
