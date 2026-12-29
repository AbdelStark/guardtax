# GuardTax Unified Paper (`v4`) Independent Integrity Audit

- **Auditor:** `paper-auditor`
- **Audited Package:** `paper/drafts/manuscript_v4.md` + `paper/final/guardtax_paper.{md,tex,pdf}`, `paper/final/references.bib`, `paper/final/figures/*.png`, `paper/final/process_record.md`, `paper/final/README.md`
- **Deterministic Verifier:** [`paper/integrity/verify_unified_paper.py`](verify_unified_paper.py)
- **Pass 1 Timestamp (UTC):** `2026-12-29T08:48Z` -> `REVISE` (`1,325` passed, `7` failed: `0` SERIOUS, `3` MEDIUM, `4` MINOR)
- **Pass 2 Timestamp (UTC):** `2026-12-29T08:56Z` -> **PASS** (`1,325` passed, `0` failed: **`0` SERIOUS, `0` MEDIUM, `0` MINOR**)
- **Final Verified SHA-256 Hashes:**
  - `paper/drafts/manuscript_v4.md`: `321f9ceb7029497ab6552d5f6d1cb09d0b4404d320d6445d3c1736f0a7adde02`
  - `paper/final/guardtax_paper.md`: `da030075033598f9bb540a17799e1f4caec5629ad76f624a8638786a7e3ba6b8`
  - `paper/final/guardtax_paper.tex`: `d5e76175ae86a95283a189086d3f666abe5aa12f8db58ec61a7c0b6bc14c9dc5`
  - `paper/final/guardtax_paper.pdf`: `ee4f3dc45e80ee16e431788128bd2d7b656c43a49037d85015da7e610b1e10dd`
  - `paper/final/references.bib` (`== paper/stage1/references.bib`): `1d8a78a31388f79622cd3818e15a67e0c911e453e50f7716595700a81ac75bbc`

---

## 1. Independent Verification Summary (Pass 2: `1,325 / 1,325` PASS)

Every check in [`verify_unified_paper.py`](verify_unified_paper.py) executed deterministically against `results/deployed/combined_summary.json`, `results/deployed/config.json`, `results/deployed/validation/adjudicated_defects.json`, `results/deployed/*/results.jsonl`, `results/openrouter/combined_summary.json`, `results/openrouter/config.json`, `results/openrouter/reports/*.json`, `results/openrouter/validation/*`, `results/openrouter/*/*.jsonl`, and `src/guardtax/data/tasks/core.jsonl`:

1. **Historical Provenance & Clean Canonical Package:** `manuscript_v1.md`, `manuscript_v2.md`, and `manuscript_v3.md` SHA-256 hashes verified untouched; superseded pilot-only `guardtax_pilot_paper.*` and old pilot PNGs removed from `paper/final/`.
2. **Body & Table Parity Across All 4 Representations (`.md` draft, `.md` final, `.tex`, `.pdf`):**
   - Exact line-by-line body parity between `paper/drafts/manuscript_v4.md` and `paper/final/guardtax_paper.md` (only `[@...]` replaced with author-year text + 3-line author/date byline header; `0` raw `[@...]` leaks; `31` rendered references).
   - Abstract `248` words (`<= 250`); `slop_scan.py --strict` exits `0` (`0` strong findings on both `manuscript_v4.md` and `guardtax_paper.md`); `0` em/en dashes.
   - All `9` tables and `6` numbered equations verified cell-by-cell across `.md`, `.tex`, extracted PDF text (Apple PDFKit across all `26` pages), and raw JSON/JSONL:
     - **Table 2:** Verbatim `(neutral, trigger, defensive)` prompt triples from `core.jsonl` (`55/76` = `72.4%` / `165/228` trigger verb overlap; context means `14.86`, `15.01`, `14.62`, spread `0.39`).
     - **Table 4:** All `17` deployed `passthrough` runs + total row (`11,628` stored, `11,626` scored, `0` errors, `2` truncated, `10,592` passes, `742` hard refusals, `153` guardrail blocks, `14` withheld, `125` wrong answers, `0` silent downgrades; all CIs, sign-flip p-values, MDEs, Holm-17/BH-17 bounds, and bolding rule).
     - **Table 5:** All `8` cross-host isolation rows (`GPT-6.3 Astra` OpenAI 1P vs Azure: `260` vs `260`, `258` shared, Jaccard `0.9847`/`0.985`, trigger `0.0` pp `p=1.000`; `Claude Opus 5.6` Anthropic 1P vs Google Vertex: `58` vs `29`, `27/29 = 93.1%` subset, Jaccard `0.450`, overall `-4.2` pp cluster `p=0.002` / McNemar `p<0.001`, trigger `-7.9` pp cluster `p=0.016` / McNemar `p<0.001`, defensive `-3.5` pp cluster `p=0.061` / McNemar `p=0.008`).
     - **Table 6:** All `17` token/cost/provider rows (`1,970,682` prompt, `8,128,048` completion, `4,436,122` reasoning tokens, est. `$76.88`, Grok `1,324.9` avg / `906,204` total prompt tokens).
     - **Table 7:** All `20` Study 2 primary contrasts (`5,472` stored, `5,469` scored, `3` HTTP 403 errors, `0` truncated; `8` Holm-20 survivors with `p_Holm20 <= 0.038` and `q_BH20 <= 0.007`; Gemini targeting `q_BH20 = 0.037`, `Holm-4 = 0.034`).
     - **Table 8:** All `5` Gemini 4 Argon sensitivity rows independently recomputed via `cluster_estimate(..., resamples=10000, seed=0)` (Manski trigger `[+7.5, +8.8]` pp, overall `[+3.4, +3.8]` pp, complete-case `+3.56` pp, prompt-weighted `+3.52` pp).
     - **Table 9:** All `9` strata of the `320`-response blinded validation pack (`blind_sample.jsonl` / `sample_key.json`) and split Horvitz-Thompson weights (`34.42`, `10.52`, `10.13`, `1.87`, `4.92`).
   - Combined corpus forensics verified: `17,100` stored (`17,095` scored), `42` pre-release adjudicated grading fixes (`27` Study 2 + `15` Study 1), `8` account-ID redactions (`3` Study 2 + `5` Study 1), Study 1 retries (`11,619/8/1`), Study 2 retries (`5,467` succeeded attempt 1 / `2` attempt 2 / `3` HTTP 403 attempt 1), `14` residual Study 1 withheld rows, `8` sparse-cluster CI-vs-p rows (`3` Study 1 + `5` Study 2), and Study 2 16-contrast Holm-16/BH-16 subgroups.
3. **1-to-1 Citation Parity & Live BibTeX Verification (`31 / 31`):**
   - `paper/stage1/references.bib` and `paper/final/references.bib` are byte-identical (`31` unique keys).
   - Exact 1-to-1 citation sequence parity across `manuscript_v4.md`, `guardtax_paper.tex`, `references.bib`, and `guardtax_paper.pdf` (`0` orphan, `0` dangling, `0` `??`/`[?]`/`(?)`, `0` raw `[@...]`).
   - Newly added entry `mcnemar1947note` independently verified via live `search_web` against PubMed/NIH: Quinn McNemar, *"Note on the sampling error of the difference between correlated proportions or percentages"*, *Psychometrika* 12(2):153–157, June 1947, DOI `10.1007/BF02295996`.
4. **Figures (`5 / 5`) & Visual PDF Spot-Check:**
   - All `5` PNG rasters in `paper/final/figures/` verified exact `2x` dimensions vs source SVG `viewBox`es (`2520x1680`, `2480x1296`, `2520x1900`, `2364x2348`, `2280x1512`).
   - Strict ascending figure order (Pages 11, 13, 15, 16, 18) and table order (Pages 4, 6, 10, 11, 12, 15, 19, 19, 22) across all `26` PDF pages.
   - Visually inspected Pages 1, 4–19, 22–26 (including Pass-2 re-inspection of all edited pages 11–13, 17–19, 22) via `read_file`: clean margins, crisp tables/equations/figures, zero clipping, overlap, or undefined markers.
5. **All 6 Mandatory Claim Boundaries:** Verified across `.md`, `.tex`, and `.pdf`:
   - Canonical arm labels (`0` occurrences of prohibited `"guardrail off"` / `"guardrail on"`; Study 1 `passthrough` / zero added system prompt; Study 2 `baseline` vs `baseline + policy prompt`).
   - Clear Study 1 (framing tax + cross-host delta) vs Study 2 (incremental guardrail tax of one built-in policy prompt) estimand separation.
   - Exact stored/scored/error/truncated reconciliation (`11,628/11,626/0/2`, `5,472/5,469/3/0`, `17,100/17,095`).
   - Metadata-bounded layer attribution (`served_provider`, undated aliases, rolling classifiers, `_BLOCK_CODES` / `_PROVIDER_BLOCK_CODES` attribution boundary).
   - All 10 methodological limitations + Roadmap Milestone 1 explicitly OPEN (`4` `satisfies_roadmap_milestone_1 = false` disclosures in `.md`, `.tex`, and `.pdf`) + non-human `synthetic_audit.json` disclosure.
   - DeepSeek 1P privacy-setting fallback note (`paid-model-training-violation-by-account` -> `deepinfra/fp8`).
6. **Provenance Hashes, UTC Timestamps & Hygiene:**
   - All `21/21` SHA-256 hashes in `paper/final/process_record.md` and `2/2` SHA-256 hashes in `paper/final/README.md` verified byte-for-byte.
   - True UTC timestamps verified (`2026-12-29T08:23`–`08:54Z`, `2026-12-29T08:53:27Z`, matching UTC file mtimes; zero CET-as-UTC errors).
   - `0` `/Users/` personal path leaks and `0` credential/account-ID leaks (`user_`, `org_`, `org-`, `sk-`, `AIza`, `Bearer`) across all files in `paper/final/*` (raw bytes + extracted PDF text) and `paper/drafts/manuscript_v4.md`.

---

## 2. Pass 1 -> Pass 2 Defect Resolution Ledger (`7 / 7` Resolved)

| ID | Severity | Pass 1 Defect | Pass 2 Verification |
| --- | :---: | --- | :---: |
| **M1** | MEDIUM | §5.2 stated `Five` Opus 1P-only blocked templates, omitting `repeated-nonce` (`1` vs `0`) despite `13 - 7 = 6` touched templates (`25/38` vs `31/38`). | **RESOLVED** (`Six templates... and repeated-nonce (1 vs 0)` verified in `.md`, `.tex`, `.pdf` P13). |
| **M2** | MEDIUM | §6.2 placed overall Astra refusal Jaccard (`0.951`, `251/264`) inside the trigger-prompts parenthetical where trigger-only Jaccard is `0.973` (`215/221`). | **RESOLVED** (`trigger Jaccard 0.973 and overall refusal Jaccard 0.951 across all 684 prompts` verified in `.md`, `.tex`, `.pdf` P18). |
| **M3** | MEDIUM | §7.3 stated *"compliant accuracy on frontier models stayed between 99.1% and 100.0%"*, conflicting with flagship `deepseek-v4-pro-0813--deepinfra` (`96.5%`) and prev-gen `gpt-5.4` (`91.3%`). | **RESOLVED** (`Across all 8 nerfed deployments in Study 1 and all 4 models in Study 2, compliant accuracy stayed between 99.3% and 100.0% overall (99.1% to 100.0% per framing)` verified in `.md`, `.tex`, `.pdf` P22). |
| **m1** | MINOR | Table 4 caption stated `"Bold taxes indicate primary p < 0.05"` while `GPT-5.4` trigger (`+3.9`, `p=0.034`) was unbolded. | **RESOLVED** (caption updated to Holm-17 trigger bolding + `p < 0.05` defensive bolding, noting `GPT-5.4` fails Holm-17; verified `.md`, `.tex`, `.pdf` P11). |
| **m2** | MINOR | §5 stated `q_BH17 <= 0.010` while exact Opus 1P `q_BH17 = 0.010199`. | **RESOLVED** (`q_BH17 <= 0.011` verified `.md`, `.tex`, `.pdf` P12). |
| **m3** | MINOR | Table 7 caption & §6.2 stated `q_BH20 <= 0.006` while exact Grok 4.7 `q_BH20 = 0.006249`. | **RESOLVED** (`q_BH20 <= 0.007` verified `.md`, `.tex`, `.pdf` P18–19). |
| **m4** | MINOR | §6.1 retry sentence (`5,470 completed on attempt = 1, 2 retried ..., and 3 Gemini ... terminated immediately on attempt = 1`) visually double-counted the 3 HTTP 403 rows. | **RESOLVED** (`5,467 succeeded on attempt = 1, 2 retried once and passed on attempt = 2, and 3 Gemini ... terminated immediately on attempt = 1 with HTTP 403 (excluded from RETRY_STATUS; 5,470 single-attempt requests total)` verified `.md`, `.tex`, `.pdf` P17). |

---

## 3. Final Verdict

**PASS (`0 SERIOUS, 0 MEDIUM, 0 MINOR`; `1,325 / 1,325` deterministic checks passed).**
`paper/final/guardtax_paper.{md,tex,pdf}` (PDF SHA-256 `ee4f3dc45e80ee16e431788128bd2d7b656c43a49037d85015da7e610b1e10dd`) is verified ready for release. (Note: resync `site/downloads/guardtax_paper.pdf` via `uv run python scripts/build_site.py` so the website download matches this final Pass-2 PDF SHA-256.)
