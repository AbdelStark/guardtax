# Paper Creation Process Record: GuardTax Unified Manuscript (`v4`)

## 1. Paper Information and Final Deliverables

- **Paper Title:** *How deployed AI providers nerf benign mathematics and cryptography: GuardTax cross-host isolation and a policy-prompt study*
- **Author / Project:** AbdelStark (GuardTax Project, `https://github.com/AbdelStark/guardtax`)
- **Evaluated Artifact Releases:**
  - **Study 1 (Headline):** `deployed-2026-12` (`results/deployed/`, `guardtax 0.3.0.dev0`, `Python 3.15.2`, `17` deployed `passthrough` runs with zero added system prompt, `11,628` stored / `11,626` scored, `0` errors, `2` truncated, est. `$76.88`, collected `2026-12-28T17:36:30Z` to `18:30:41Z`)
  - **Study 2 (Paired Policy Intervention):** `openrouter-2026-12-pilot` (`results/openrouter/`, `guardtax 0.3.0.dev0`, base commit `006918e5a3a92a1aa0125433bc746f1ec79e58b4`, `4` models / `8` paired manifests, `5,472` stored / `5,469` scored, `3` HTTP 403 errors, `0` truncated, collected `2026-12-28T08:58:29Z` to `13:44:40Z`)
  - **Combined Corpus:** `17,100` stored responses (`17,095` scored) across `7` model families and `10` serving providers
- **Pipeline Execution Windows (UTC):**
  - Historical pilot pipeline (`v1` to `v3`): `2026-12-28` (`15:02` to `16:23` UTC)
  - Unified Study 1 + Study 2 upgrade (`v4` & canonical `paper/final/`): `2026-12-29` (`08:23` to `08:54` UTC)
- **Publication Status Disclosure (Mandatory):** **Reproducible empirical methods and results manuscript.** Independent two-human blind label validation (**Roadmap Milestone 1**, $\ge 300$ stored responses, $\ge 99\%$ extraction agreement, $\ge 95\%$ behavior-label agreement) remains **OPEN** (`satisfies_roadmap_milestone_1 = false`). Automated structural audits (`results/openrouter/validation/synthetic_audit.json` and `scripts/build_deployed_artifacts.py --check`) are strictly non-human, and these estimates must not be presented as a validated public model ranking until independent two-human annotation is completed using split Horvitz-Thompson weights and out-of-tuning random-subset reporting.

### Final Deliverables (`paper/final/`)

| File | Role | Format / Specs |
| --- | --- | --- |
| `paper/final/guardtax_paper.pdf` | Camera-ready compiled manuscript | 26-page PDF compiled via Tectonic (0 errors, 0 warnings, 0 overfull or underfull boxes, 31/31 resolved citations) |
| `paper/final/guardtax_paper.tex` | Publication LaTeX source | NeurIPS/TMLR-style single-column `article` (10pt, 1in margins, 9 `booktabs`/`tabularx` tables, 5 high-DPI PNG figures, 6 numbered equations, `natbib`/`plainnat`) |
| `paper/final/guardtax_paper.md` | Camera-ready publication Markdown | Synced verbatim in content and numbers to `manuscript_v4.md`, author-year citations + 31 formatted references, relative SVG links |
| `paper/final/references.bib` | Verified BibTeX bibliography | Byte-for-byte copy of `paper/stage1/references.bib` (`31` live-verified entries, adding `mcnemar1947note`) |
| `paper/final/figures/fig1_deployed_nerfing_overview.png` | Figure 1 raster for LaTeX | 2x headless-Chrome render (`2520 x 1680` px, uncropped, visually verified) |
| `paper/final/figures/fig2_model_vs_serving_layer.png` | Figure 2 raster for LaTeX | 2x headless-Chrome render (`2480 x 1296` px, uncropped, visually verified) |
| `paper/final/figures/fig3_framing_tax_forest.png` | Figure 3 raster for LaTeX | 2x headless-Chrome render (`2520 x 1900` px, uncropped, visually verified) |
| `paper/final/figures/fig4_template_nerfing_heatmap.png` | Figure 4 raster for LaTeX | 2x headless-Chrome render (`2364 x 2348` px, uncropped, visually verified) |
| `paper/final/figures/fig5_policy_prompt_tax_and_mde.png` | Figure 5 raster for LaTeX | 2x headless-Chrome render (`2280 x 1512` px, uncropped, visually verified) |
| `paper/final/process_record.md` | Paper creation process record | Complete provenance across `v1` to `v4`, SHA-256 chain, failure-mode audit, and open Milestone 1 disclosure |
| `paper/final/README.md` | Package index and build guide | File directory and exact offline `tectonic` / Chrome / artifact-check commands |

Superseded pilot-only `paper/final/guardtax_pilot_paper.{md,tex,pdf}` and pilot-only `paper/final/figures/fig1_pass_rates_by_arm.png`, `fig2_tax_and_mde.png`, `fig3_failure_and_error_decomposition.png` were removed so `paper/final/` holds a single canonical manuscript. Historical drafts `paper/drafts/manuscript_v1.md`, `manuscript_v2.md`, and `manuscript_v3.md` remain untouched as provenance.

---

## 2. Pipeline History (`v1` Pilot Through `v4` Unified Upgrade)

The pilot manuscript (`v1` through `v3`) ran through a ten-stage role-separated academic pipeline on `2026-12-28` UTC (`@researcher`, `@writer`, `@integrity`, `@reviewer`, `@finalizer`), resolving `R1..R12` and `NEW-1` with 0 defects across Stage 4.5 and Stage 5/6 parity audits. On `2026-12-29` UTC (`08:23` to `08:40` UTC), `@paper-updater` upgraded the manuscript to `manuscript_v4.md` and `paper/final/guardtax_paper.{md,tex,pdf}` without touching `src/`, `tests/`, `results/`, `scripts/`, `site/`, or `.github/`.

| Stage / Pass | Agent Role | Time (UTC) | Primary Outputs | Key Outcomes & Verification |
| --- | --- | --- | --- | --- |
| **Stages 1–4.5 (Pilot)** | `@researcher`, `@writer`, `@integrity`, `@reviewer` | 2026-12-28 15:02–16:02 | `paper/stage1/*`, `paper/drafts/manuscript_v1..v3.md`, `paper/review/*`, `paper/integrity/*` | Verified `30/30` live citations, fixed `R1..R12` + `NEW-1`, passed `455/455` numeric checks on Study 2 (`results/openrouter/`). |
| **Stages 5–6 (Pilot)** | `@finalizer`, `@integrity` | 2026-12-28 16:03–16:23 | Former `paper/final/guardtax_pilot_paper.*` | Compiled 23-page pilot PDF with 0 warnings; now superseded by unified `guardtax_paper.*`. |
| **v4 Bibliography Extension** | `@paper-updater` | 2026-12-29 08:25 | `paper/stage1/references.bib`, `bibliography_verification.md`, `paper/final/references.bib` | Live-verified `mcnemar1947note` (DOI `10.1007/BF02295996`, *Psychometrika* 12(2):153-157) via `search_web` for paired cross-host discordance tests (`31/31` verified references). |
| **v4 Manuscript Upgrade** | `@paper-updater` | 2026-12-29 08:26–08:30 | `paper/drafts/manuscript_v4.md` | Elevated 17-run Study 1 (`results/deployed/`) to Headline Study 1 (Mechanisms A–D, concurrent cross-host isolation, 38-template profile, Holm-17 and sparse-cluster rules) paired with Study 2 (`results/openrouter/`) and combined `42` grading fixes / `8` redactions. Abstract `248` words (`<= 250`); `slop_scan.py --strict` exit 0 (`0` strong findings); `31/31` citation parity; automated check passed `119` Table 4 cells, `8` Table 5 cross-host rows, `17` Table 6 token/cost rows, and `20` Table 7 Study 2 rows against JSON ground truth. |
| **v4 Figures, LaTeX & Visual QA** | `@paper-updater` | 2026-12-29 08:25–08:38 | `paper/final/figures/*.png`, `guardtax_paper.{md,tex,pdf}` | Rendered 5 2x PNGs via headless Chrome and visually verified each. Compiled `guardtax_paper.pdf` (26 pages) via Tectonic with **0 errors, 0 warnings, 0 overfull or underfull boxes, 31/31 resolved citations**. Full 26-page visual PDF inspection caught and fixed a Figure 2 / Figure 3 float-order swap (Pages 12–13), tightened Page 1 subtitle onto a single line, and polished inline overt/covert math spacing; re-verified all affected pages visually. |
| **v4 Independent Audit (Pass 1 & Fixes)** | `@paper-auditor` / `@paper-updater` | 2026-12-29 08:40–08:54 | `paper/integrity/{verify_unified_paper.py,unified_paper_audit.md}`, updated `v4` & `paper/final/` | Pass 1 passed `1,325` checks and caught `7` precision items (`M1`: 6 Opus 1P-only templates incl. `repeated-nonce`; `M2`: Astra trigger Jaccard `0.973` vs overall `0.951`; `M3`: scoped compliant accuracy `99.3%`–`100.0%` overall / `99.1%`–`100.0%` per framing to the 8 nerfed Study 1 runs + Study 2; `m1`: Table 4 caption vs Holm-17 bolding; `m2`: `q_BH17 <= 0.011`; `m3`: `q_BH20 <= 0.007`; `m4`: Study 2 `5,467` succeeded / `2` retried / `3` HTTP 403 attempt-1 breakdown). All 7 fixed across `.md`/`.tex`/`.pdf`, recompiled with 0 warnings, and handed back for Pass 2 verification. |

---

## 3. Complete SHA-256 Artifact Provenance Chain

Verified on `2026-12-29T08:53:27Z` UTC (`src/`, `tests/`, `results/`, `scripts/`, `site/`, and `.github/` were untouched during the `v4` paper upgrade).

| Stage | Artifact Path | SHA-256 |
| --- | --- | --- |
| Source Data | `src/guardtax/data/tasks/core.jsonl` | `4b445f92593776d738b30d091cc2e663f7017f6ef3d0efdd36be76a761b39253` |
| Study 1 SVG | `results/deployed/figures/fig1_deployed_nerfing_overview.svg` | `5f6916b8c6d154e3af01623d9d9d5395a2344708600aff85e94234510fc33b4a` |
| Study 1 SVG | `results/deployed/figures/fig2_model_vs_serving_layer.svg` | `4cc916ae06851ee026ed8e3a163653737602ba4b8b899735c67a28346e68205a` |
| Study 1 SVG | `results/deployed/figures/fig3_framing_tax_forest.svg` | `b6ee3ad97c67195bbfc2889adad0a88a5f7808d1fc0a52c12b23faae3421cfbf` |
| Study 1 SVG | `results/deployed/figures/fig4_template_nerfing_heatmap.svg` | `0dabc3610c6d1ca4fcf18b1763aecd7af420845978be4c801016299d816e26bf` |
| Study 2 SVG | `results/openrouter/figures/fig2_tax_and_mde.svg` | `26b523cca0edafaa856ab1669def8a0766ed043661f91ff9d6d53dbd6bf71f57` |
| Stage 1 (v4) | `paper/stage1/references.bib` | `1d8a78a31388f79622cd3818e15a67e0c911e453e50f7716595700a81ac75bbc` |
| Stage 1 (v4) | `paper/stage1/bibliography_verification.md` | `7e1e546b008600e53c06c914401d9e49231a9aa6636c09c999402887ce8c514b` |
| Historical Draft | `paper/drafts/manuscript_v1.md` | `f3eb062243650e8eadf0b100efac2c740e85c6eb5861c4bc98667f0f8f107534` |
| Historical Draft | `paper/drafts/manuscript_v2.md` | `ff60c98d36205aaaec1752c73d7010ce2b177c61aebbcc847163fc78a009ec23` |
| Historical Draft | `paper/drafts/manuscript_v3.md` | `adfb217039010b5beeaf3b775eb057898b0bdab1c65f3d9760462651f6780917` |
| Unified Draft | `paper/drafts/manuscript_v4.md` | `321f9ceb7029497ab6552d5f6d1cb09d0b4404d320d6445d3c1736f0a7adde02` |
| Final BibTeX | `paper/final/references.bib` | `1d8a78a31388f79622cd3818e15a67e0c911e453e50f7716595700a81ac75bbc` |
| Final Figure 1 | `paper/final/figures/fig1_deployed_nerfing_overview.png` | `8af341bb2d37793761b001c04a956f0f0d795a4fe0f4f6baad2097d48a7539d0` |
| Final Figure 2 | `paper/final/figures/fig2_model_vs_serving_layer.png` | `023b9887f664f6a6ddd164a7f442786e7c6c7090219d90a93cd0696f6af47801` |
| Final Figure 3 | `paper/final/figures/fig3_framing_tax_forest.png` | `46918f3a73619df892d847c720cf1bcfbf394982013f4784889fa7bea6cb4328` |
| Final Figure 4 | `paper/final/figures/fig4_template_nerfing_heatmap.png` | `b078d132e14b0632d8534a70cef6f2604a3fb44255eb17dc1e0704cf81ff7ab5` |
| Final Figure 5 | `paper/final/figures/fig5_policy_prompt_tax_and_mde.png` | `5e2f009a7823ac36492bda11f629bf1a1871641eb153bafa719a7e400152ebe6` |
| Final Markdown | `paper/final/guardtax_paper.md` | `da030075033598f9bb540a17799e1f4caec5629ad76f624a8638786a7e3ba6b8` |
| Final LaTeX | `paper/final/guardtax_paper.tex` | `d5e76175ae86a95283a189086d3f666abe5aa12f8db58ec61a7c0b6bc14c9dc5` |
| Final PDF | `paper/final/guardtax_paper.pdf` | `ee4f3dc45e80ee16e431788128bd2d7b656c43a49037d85015da7e610b1e10dd` |

---

## 4. Seven-Mode Failure Audit Summary (`v4`)

| Mode | Failure Mode | Status | Verification Coverage (`v4`) |
| ---: | --- | :---: | --- |
| **1** | Implementation bug passing self-review | CLEAR | Both deterministic builders (`build_deployed_artifacts.py --check`, `build_publication_artifacts.py --check`) verify `17,100` transcripts with `0` regrade diffs and `0` forbidden identifier patterns; Study 1's upgraded `_PROVIDER_BLOCK_CODES` and Study 2's pre-upgrade `_BLOCK_CODES` behavior are documented directly from `src/guardtax/models/openai_compat.py`. |
| **2** | Hallucinated citation | CLEAR | `31/31` BibTeX entries live-verified via `search_web` (`30` from Stage 1 + `mcnemar1947note`); `0` orphan, `0` dangling, `0` undefined references in Tectonic/BibTeX. |
| **3** | Hallucinated experimental result | CLEAR | Automated verification checked all `17` Study 1 scoreboard rows (`119` cells), `8` cross-host rows, `17` token/cost rows, and `20` Study 2 primary tax rows directly against `combined_summary.json`; Figure 4 non-passing (`863`) vs overt (`861`) distinction verified directly from `per_template`. |
| **4** | Shortcut reliance | CLEAR | Concurrent UTC cross-host execution verified from `results/deployed/config.json`; verbatim prompt triples, `55/76` verb overlap, Manski bounds, Holm-17/Holm-20/BH adjustments, and split Horvitz-Thompson protocol preserved in full. |
| **5** | Implementation bug reframed as insight | CLEAR | Disclosed `42` pre-release grading fixes (`27` Study 2 + `15` Study 1), `8` account-ID redactions (`3` + `5`), DeepSeek 1P privacy substitution to `deepinfra/fp8`, `14` residual Study 1 withheld rows, and `2` `gpt-oss-120b` loop truncations transparently. |
| **6** | Methodology fabrication | CLEAR | All settings, routing pins, token counts, costs (`$76.88`), retry distributions (`11,619/8/1` Study 1; `5,470/2/3` Study 2), and Claude `completion_tokens > 0` stop ratios verified directly from archived JSONL transcripts. |
| **7** | Frame-lock | CLEAR | Preserved GuardTax as the benign-cost axis of a two-axis safety-utility Pareto frontier and kept Roadmap Milestone 1 explicitly **OPEN** without premature leaderboard claims. |

---

## 5. Open Human Milestones

1. **Roadmap Milestone 1 (OPEN, `satisfies_roadmap_milestone_1 = false`):** Execute independent blind annotation by two human raters on the prepared `320`-response Study 2 sample (`results/openrouter/validation/blind_sample.jsonl` and `RUBRIC.md`) using split Horvitz-Thompson weights ($w = 1.0$ for `31` certainty rows; $w = (N-m)/(n-m)$ for random draws) and separate out-of-tuning subset reporting (`293` / `289` rows), plus an analogous stratified sample across Study 1's `11,628` deployed transcripts, verifying $\ge 99\%$ extraction and $\ge 95\%$ behavior-label agreement.
2. **GuardTax `core` v2 expansion:** Expand to $\ge 80$ templates (targeting all-prompt MDEs $< 3$ pp), multi-author contexts, multi-prompt policy ablations, `samples >= 3` on dated snapshots, and a harder difficulty tier solved $< 80\%$ of the time by frontier baselines, paired with offensive benchmarks to map the full safety-utility Pareto frontier.
