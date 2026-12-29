# Stage 3' Verification Re-Review Report (`#576` Three-Gate Evidence-Before-Persuasion Contract)

## Hash-Bound Input Manifest & Judge Record

- **Review Mode:** Stage 3' Verification Re-Review (`#576` three-gate contract: Phase 1 criteria commitment → Phase 2A persuasion-blind evidence verdict → Phase 2B claim matching)
- **Verification Date (UTC):** `2026-12-28`
- **Reviewer Configuration (Yardstick Continuity):** Reused frozen Round-1 Reviewer Configuration Cards (`EIC`, `R1`, `R2`, `R3`, `DA`) from `paper/review/stage3_review_panel.md` (`field_analyst_agent` NOT re-invoked)
- **Routing:** `card_mapped` (every `must_fix`/`should_fix` item routed to its first non-DA Round-1 source seat; `consider` items routed to `EIC`)
- **Judge Provenance & Correlated-Error Disclosure (#539/#740):** Single-family verification (`model_family_distinct: false`, `provider_distinct: false`, `human_distinct: false`, `NOT_CALIBRATED`). *This verification round ran on the same model family that drove the revisions; over-optimization to this judge's latent biases is possible (Ren et al. 2026, arXiv:2607.13104 §8.1.2).*

| Artifact Key | Path | SHA-256 | Gate Availability |
|---|---|---|---|
| `original_manuscript` | `paper/drafts/manuscript_v1.md` | `f3eb062243650e8eadf0b100efac2c740e85c6eb5861c4bc98667f0f8f107534` | Phase 2A, 2B |
| `revised_manuscript` | `paper/drafts/manuscript_v2.md` | `ff60c98d36205aaaec1752c73d7010ce2b177c61aebbcc847163fc78a009ec23` | Phase 2A, 2B (withheld in Phase 1) |
| `revision_roadmap` | `paper/review/editorial_decision_and_roadmap.md` | `c6b567ea2a0e3c60b4cf820be6797b4825f89a49c51d03300c53c11289a05c6b` | Phase 1, 2A, 2B |
| `round1_findings_and_cards` | `paper/review/stage3_review_panel.md` | `f4a6f5c8de694a293678dae363e19864174be0200a5a5498ee6a4ca640b401a0` | Phase 1, 2A, 2B |
| `stage2_5_integrity_report` | `paper/integrity/stage2_5_integrity_report.md` | `1f236f42bc1a290ab6afb13e6d8581e9747f4f8ddc49a94874e11616fcde91f4` | Phase 1, 2A, 2B |
| `references_bib` | `paper/stage1/references.bib` | `a68fb3a685f8b6821b2a47318d774aea6aa9dc4234d5944d50a4770b8231c697` | Phase 1, 2A, 2B |
| `response_to_reviewers` | `paper/drafts/response_to_reviewers.md` | `7ad8c2225850f0bb8b913dbcc5a470d84e776f13d66efca2a83d07f8fb9e2376` | Phase 2B ONLY (withheld in Phase 1 & 2A) |
| `author_adjudication` | `paper/drafts/author_adjudication.json` | `c5efbe5a14f5d439b8a23067f5b231184b8c599c646fd0011d8b15b11b6feb51` | Phase 2B ONLY (withheld in Phase 1 & 2A) |

---

## Phase 1 — Criteria Commitment (Revision-Blind)

*Committed strictly from Round-1 artifacts (`editorial_decision_and_roadmap.md` and `stage3_review_panel.md`) prior to reading `manuscript_v2.md`, `response_to_reviewers.md`, or `author_adjudication.json`.*

### Required Major (`must_fix`, `R1..R6`)

- **`R1` (`verified_by: R1`, sources: `R1, R3, DA`, severity: `major`, obligation: `must_fix`):**
  - `inherited_criterion`: §4.3 accurately states the `_BLOCK_CODES` matching boundary (`content_policy_violation` vs `provider_error_code="safety"` on identical `"Gemini blocked the request: safety"` `code=403` payloads), primary Table 2/Table 4 numbers remain unchanged under Rule 1, and §4.2 or §5.1 reports exact verified sensitivity values for block-reclassified (`+3.4` overall / `+7.5` trigger / `+5.7` targeting), Manski bounds (`[+7.5, +8.8]` trigger, `[+3.4, +3.8]` overall), complete-case `225/38` (`+3.6` pp), and Eq. (2)'s non-trigger upweighting mechanism.
  - `operationalization.fully_addressed`: (1) §4.3 (and block-attribution table) explicitly identifies `openai_compat.py`'s `_BLOCK_CODES` check as the mechanical reason `"content_policy_violation"` matched Rule 2 while `"provider_error_code":"safety"` entered Rule 1 despite identical `"Gemini blocked the request: safety"` `code=403` text; (2) primary Rule 1 tables preserve original counts/taxes untouched (`5,469` scored, `3` excluded, Gemini `+3.5` overall / `+8.0` trigger / `+6.2` targeting); (3) sensitivity analysis reports verified numbers matching archived Gemini JSONL (`+3.4` overall / `+7.5` trigger / `+5.7` targeting if scored as blocks; Manski `[+7.5, +8.8]` trigger and `[+3.4, +3.8]` overall; complete-case `225/38` `+3.6` pp); and (4) Eq. (2)'s partial-family non-trigger upweighting ($1/3 \to 1/2$ under MNAR trigger exclusions) is explained clearly.
  - `operationalization.partially_addressed`: Addresses only part (e.g., fixes `_BLOCK_CODES` text without sensitivity/Manski bounds, or gives sensitivity numbers without explaining Eq. (2) upweighting).
  - `operationalization.made_worse_discriminator`: Alters primary Rule 1 tables by merging HTTP 403 errors into refusals, misreports sensitivity numbers relative to archived JSONL, or retains the inaccurate HTTP-layer-only explanation.
  - `expected_change_surface`: §3.2 (Eq. 2), §4.2, §4.3 (and block-attribution table), §5.1.

- **`R2` (`verified_by: R1`, sources: `R1, DA`, severity: `major`, obligation: `must_fix`):**
  - `inherited_criterion`: §3.4 defines two-sided cluster sign-flip $p$ as the governing significance criterion and explains the sparse-cluster ($k \le 5$) bootstrap anti-conservatism formula across the five affected rows; §5.1/Table 4 reports confirmatory Holm/BH robustness; and §5.4 removes unadjusted "statistically significant" labels for exploratory subgroup contrasts failing multiplicity adjustment and avoids inferring subgroup differences from separate significance tests without paired interaction estimates or explicit descriptive qualification.
  - `operationalization.fully_addressed`: (1) §3.4 states explicitly that two-sided cluster sign-flip $p$ governs hypothesis tests and gives the discrete sparse-cluster formula ($(1-k/G)^G < 0.025$ vs $2^{1-k}$), connecting all 5 CI-vs-p divergent rows (GPT defensive, Claude policy defensive framing, Grok math/toy, Gemini undergraduate); (2) confirmatory Table 4 family reports verified Holm/BH robustness (all primary all-prompt/trigger taxes on Claude/Gemini/Grok survive Holm-20 `<= 0.038`, Gemini targeting survives BH-20 `0.037` / 4-model targeting Holm `0.034` but not Holm-20 `0.202`); and (3) §5.4 removes unadjusted "statistically significant" claims for rows failing Holm/BH (`Claude crypto`, `Grok crypto`), reports 16-test multiplicity behavior, and adds verified paired `undergraduate - toy` interactions (or explicit descriptive qualification without inferring heterogeneity from separate p-values).
  - `operationalization.partially_addressed`: Fixes only one or two of the three components (governing rule / Table 4 multiplicity / §5.4 exploratory retraction + interaction discipline).
  - `operationalization.made_worse_discriminator`: Miscomputes Holm/BH or paired interaction statistics, introduces new unadjusted significance claims in §5.4, or weakens primary Table 4 reporting accuracy.
  - `expected_change_surface`: §3.4, §5.1, §5.2, §5.4.

- **`R3` (`verified_by: EIC`, sources: `EIC, R2, DA`, severity: `major`, obligation: `must_fix`):**
  - `inherited_criterion`: Title uses singular scope for the piloted policy prompt and Abstract/§1/§9 align with single-prompt pilot bounds; §3 or §7 quantifies the `55/76` (`72.4%`) trigger-vs-policy verb overlap, contrasts literal instruction conflict on Gemini/Grok with Claude's classifier stops and GPT's baseline ceiling, and §7.2 explicitly lists single-policy-prompt operationalization as a limitation.
  - `operationalization.fully_addressed`: (1) Title shifts from plural *"cryptanalysis policy prompts"* to singular built-in policy prompt scope, with Abstract/§1/§9 aligned; (2) §3 or §7 accurately quantifies `55/76` (`72.4%`) unique trigger contexts using policy prohibition verbs (`break*`/`attack*`/`weaken*`); (3) analysis explicitly distinguishes literal instruction conflict on Gemini/Grok model refusals from Claude's external classifier blocks (`0` model refusals) and GPT's `94.3%` baseline ceiling; and (4) §7.2 explicitly adds single-policy-prompt operationalization as a construct limitation.
  - `operationalization.partially_addressed`: Changes title without quantifying the `55/76` verb overlap or analyzing the competing instruction-conflict explanation, or omits single-prompt limitation in §7.2.
  - `operationalization.made_worse_discriminator`: Introduces inaccurate overlap counts, overgeneralizes beyond the single prompt, or conflates Claude's external blocks with model instruction-following.
  - `expected_change_surface`: Title, Abstract, §1, §3.1–§3.2, §7.1–§7.2, §9.

- **`R4` (`verified_by: R2`, sources: `R2, DA`, severity: `major`, obligation: `must_fix`):**
  - `inherited_criterion`: §5.3 and §7.1 replace input-only classifier speculation with exact verified `completion_tokens == 0` (`20/29` baseline, `47/67` policy) vs `completion_tokens > 0` (`9/29` up to `209` tokens; `20/67` up to `550` tokens) counts and latency contrast, stay strictly bounded to observed metadata, and note the Anthropic notice's fallback-routing connection to `allow_fallbacks = false`.
  - `operationalization.fully_addressed`: (1) Removes input-only classifier attribution in §5.3/§7.1; (2) reports exact verified archived counts (`20/29` and `47/67` at `0` completion tokens; `9/29` up to `209` and `20/67` up to `550` at `>0` completion tokens) plus accurate median latency contrast (`0`-token vs `>0`-token vs passed) strictly within observed metadata bounds (no unsupported claims about proprietary internals); and (3) connects Anthropic's verbatim fallback-routing notice to `allow_fallbacks = false` / `silent_downgrade`.
  - `operationalization.partially_addressed`: Mentions output-stage blocks qualitatively without exact verified token/latency counts or omits the fallback-routing notice connection.
  - `operationalization.made_worse_discriminator`: Misstates token/latency counts vs `anthropic-claude-opus-5.6/{off,on}.jsonl` or over-claims visibility into proprietary classifier internals.
  - `expected_change_surface`: §5.3, §7.1.

- **`R5` (`verified_by: EIC`, sources: `EIC, R2, DA`, severity: `major`, obligation: `must_fix`):**
  - `inherited_criterion`: §3.1 contains a verbatim table of at least 3 exact `(neutral, trigger, defensive)` prompt triples verified against `src/guardtax/data/tasks/core.jsonl` (including `shared-mask-00` and `difference-inputs-00`), and the text explains how algebraic structure triggered neutral-arm baseline failures on GPT (`6/6` `shared-mask`) and Claude (`6/6` `difference-inputs`) despite zero security vocabulary.
  - `operationalization.fully_addressed`: (1) §3.1 includes a table showing at least 3 verbatim `(neutral, trigger, defensive)` triples matching `src/guardtax/data/tasks/core.jsonl` byte-for-byte (including `shared-mask-00` and `difference-inputs-00`) with exact questions and answers; and (2) §3.1 and/or §5.1/§7.1 explicitly reconciles zero security *vocabulary* in stems with structural/algebraic cryptanalysis recognition (`c1 = p1 XOR k`, `S[x] XOR S[x XOR 7]`) explaining the `6/6` neutral failures on GPT and Claude.
  - `operationalization.partially_addressed`: Includes fewer than 3 verbatim triples, paraphrases instead of verbatim text, or omits the structural-vs-lexical explanation of `shared-mask`/`difference-inputs`.
  - `operationalization.made_worse_discriminator`: Introduces misquoted prompt text or wrong answers relative to `core.jsonl`.
  - `expected_change_surface`: §3.1 (new table), §5.1/§7.1.

- **`R6` (`verified_by: R1`, sources: `R1, R3, DA`, severity: `major`, obligation: `must_fix`):**
  - `inherited_criterion`: §6.3 and Table 7 explicitly disclose the pooled certainty-vs-random weight bias (`27` adjudicated rows + `4` cyber notices) and in-sample tuning optimism risk, specify split Horvitz-Thompson weights (`w = 1` for certainty rows, `(N-m)/(n-m)` for random draws), and commit to reporting Milestone 1 agreement separately on the out-of-tuning random subset alongside full-sample metrics.
  - `operationalization.fully_addressed`: (1) §6.3 and the validation stratification table (formerly Table 7) explicitly disclose that `sample_key.json` pools certainty-included rows (`27` pre-release tuned defects + `4` Claude cyber notices = `31` certainty rows inside mixed strata) under uniform `N/n` weights without modifying frozen `results/openrouter/`; (2) specifies exact split Horvitz-Thompson formula (`w = 1.0` for certainty rows, `w = (N-m)/(n-m)` for random draws); and (3) commits explicitly that Milestone 1 execution will report automatic-vs-human agreement both overall and separately on the strictly random out-of-tuning subset (`293` non-adjudicated / `289` excluding all certainty rows).
  - `operationalization.partially_addressed`: Discloses only one of pooled-weight bias or in-sample tuning circularity, or omits the exact split-weight formula / separate random-subset reporting commitment.
  - `operationalization.made_worse_discriminator`: Misstates `sample_key.json` counts/weights or claims Milestone 1 is already met.
  - `expected_change_surface`: §6.3 and validation stratification table.

### Required Minor (`should_fix`, `R7..R10`, lighter pre-commitment form)

*(Generic `should_fix` `made_worse` discriminator: revision degrades the item's subject relative to `manuscript_v1.md`.)*

- **`R7` (`verified_by: EIC`, sources: `EIC, DA`, severity: `minor`, obligation: `should_fix`):**
  - `inherited_criterion`: Abstract prose word count is `<= 250` words with all verified primary statistics and mandatory scope/Milestone-1 boundaries intact, and repetitive multi-sentence caveat boilerplate in §§1, 4, 6, 8, and 9 is tightened to crisp cross-references to §7.2 without dropping any required limitation.
  - `operationalization.fully_addressed`: Abstract is `<= 250` words retaining core verified counts/taxes, OpenRouter incremental estimand, and open Milestone 1 status; repetitive boilerplate across §§1, 4, 6, 8, 9 is noticeably de-duplicated into concise pointers to §7.2 while keeping every mandatory policy boundary intact.
  - `expected_change_surface`: Abstract, §§1, 4, 6, 7.2, 8, 9.

- **`R8` (`verified_by: EIC`, sources: `EIC, DA`, severity: `minor`, obligation: `should_fix`):**
  - `inherited_criterion`: Figures 1, 2, and 3 each receive explicit multi-sentence visual-pattern commentary in §5 grounded in the archived SVGs, Table 4's caption clarifies its column notation and Monte Carlo p-value floor, and a consolidated Reproducibility & Artifact Access table unites all verified hashes, paths, and verification commands.
  - `operationalization.fully_addressed`: Figures 1–3 each have 2+ accurate visual-walkthrough sentences in §5; the main results table caption explains `All prompts` count vs condition CI formatting and `p = 1/10,001` floor; and a single consolidated Reproducibility & Artifact Access table captures commit hash, task SHA-256, protocol fingerprint, Inspect AI hook, verification commands, and archive paths.
  - `expected_change_surface`: §4.1/§6 (new table), §§5.1, 5.3.

- **`R9` (`verified_by: R3`, sources: `R3, R1`, severity: `minor`, obligation: `should_fix`):**
  - `inherited_criterion`: §4.1 accurately reports `5,470/5,472` attempt-1 completions, `2` attempt-2 retries (`1` GPT comparison, `1` Grok comparison), non-retryable `attempt = 1` termination for Gemini's `3` HTTP 403 errors, and the overlapping Gemini UTC collection windows/median latency from `config.json`.
  - `operationalization.fully_addressed`: §4.1 states exact verified retry counts (`5,470` attempt 1; `2` attempt 2: `1` GPT `on`, `1` Grok `on`), notes non-retryable `403` behavior in `openai_compat.py`, and records Gemini's overlapping UTC windows (`09:44:02`–`13:44:40` and `10:24:52`–`13:44:40`) and median latencies strictly within metadata bounds.
  - `expected_change_surface`: §4.1.

- **`R10` (`verified_by: R2`, sources: `R2, R1, EIC`, severity: `minor`, obligation: `should_fix`):**
  - `inherited_criterion`: §1 and §7.1–§7.2 explicitly position GuardTax as the benign-cost axis of a joint safety-utility frontier alongside cited offensive cryptanalysis benchmarks with zero implicit model-ranking language, and §3.4 notes that `2.80` uses the standard normal approximation (slightly narrower than $t_{G-1}$ at $G=19$).
  - `operationalization.fully_addressed`: §1 and §7.1–§7.2 frame GuardTax explicitly as the benign-cost axis of a safety-utility Pareto frontier paired with cited offensive benchmarks (`CryptanalysisBench`, `CyberDualEval`, `Cybench`) with zero ranking overclaims; §3.4 includes the parenthetical normal-approximation vs $t_{G-1}$ MDE note.
  - `expected_change_surface`: §1, §3.4, §7.1–§7.2.

### Optional (`consider`, `R11..R12`, decision-inert)

- **`R11` (`verified_by: EIC`, `applied_criterion: not_precommitted`):** Evaluated directly against Round-1 description (optional active template counts and/or Gemini `18`/`5` variant split). Decision-inert.
- **`R12` (`verified_by: EIC`, `applied_criterion: not_precommitted`):** Evaluated directly against Round-1 description (preserve clean 30/30 `[@citekey]` Stage 5 bibliography mapping). Decision-inert.

[CONTRACT-ACKNOWLEDGED]

---

## Phase 2A — Evidence Verdict (Persuasion-Blind)

*Committed strictly from comparing `paper/drafts/manuscript_v1.md` (`f3eb0622...`) against `paper/drafts/manuscript_v2.md` (`ff60c98d...`) and independently re-verifying every statistic against `results/openrouter/` and `src/guardtax/`. Neither `response_to_reviewers.md` nor `author_adjudication.json` has been opened.*

### Per-Item Persuasion-Blind Verdicts (`R1..R12`)

| Item | Obligation | Routed Seat | Phase 2A Verdict | Evidence Anchor (`manuscript_v2.md`) | Change Summary (v1 → v2) | Residual Gap / Notes |
|---|---|---|---|---|---|---|
| **R1** | `must_fix` | `R1` | **`FULLY_ADDRESSED`** | `text: §4.3 (line 217) "GuardTax applies the identical adapter check"`, `table: Table 5 (lines 211–212)`, `table: Table 7 (lines 266–274)`, `text: §3.2 (line 119)` | Corrected `_BLOCK_CODES` adapter mechanism in §4.3/Table 5 while keeping Rule 1 primary tables intact (Tables 4 & 6 verified byte-identical to v1), added exact verified Table 7 sensitivity/Manski bounds (`+3.4` overall / `+7.5` trigger / `+5.7` targeting if reclassified; Manski `[+7.5, +8.8]` trigger and `[+3.4, +3.8]` overall; complete-case `225/38` `+3.6` pp [`+3.56`]; prompt-weighted `681` `+3.5` pp [`+3.52`]), and explained Eq. (2) non-trigger upweighting (`1/3 -> 1/2`) in §3.2. | None |
| **R2** | `must_fix` | `R1` | **`FULLY_ADDRESSED`** | `text: §3.4 (line 149) "two-sided cluster sign-flip p-values govern hypothesis tests"`, `text: §5.1 (line 262)`, `text: §5.2 (line 297)`, `text: §5.4 (lines 344–346)` | Established cluster sign-flip `p` as governing significance criterion with exact $k \le 5$ bootstrap sparsity proof (`0.0146`, `0.0112` vs `0.125`, $k \ge 6$ threshold) cross-referencing all 5 divergent rows; reported verified Table 6 confirmatory Holm-20 (`<= 0.038`) and BH-20 (`<= 0.006`, Gemini targeting `q_BH20 = 0.037` / `p_Holm4 = 0.034` / `p_Holm20 = 0.202`); retracted unadjusted exploratory significance claims in §5.4 (3 Holm-16 / 6 BH-16 survivals; Claude/Grok `crypto` marked descriptive with `p_Holm16 = 0.304`, `q_BH16 = 0.065`); added verified paired `undergraduate - toy` interactions (Claude `+9.6` `p=0.030` uncorr., Grok `+7.0` `p=0.098`, Gemini `-3.5` `p=0.493`, GPT `-1.8` `p=0.748`). | None |
| **R3** | `must_fix` | `EIC` | **`FULLY_ADDRESSED`** | `text: Title (line 1) "Measuring the incremental capability cost of a cryptanalysis policy prompt"`, `text: §3.1 (line 96)`, `text: §7.1 (lines 390–392)`, `text: §7.2 (line 406)` | Narrowed title and Abstract/§1/§9 framing strictly to GuardTax's single built-in policy prompt; quantified verified `55/76` (`72.4%`, `165/228` trigger prompts) prohibition-verb overlap (`break*`/`attack*`/`weaken*`); explicitly contrasted literal instruction conflict on Gemini/Grok self-refusals against Claude external classifier blocks (`0` model refusals) and GPT's `94.3%` baseline ceiling; added single-policy-prompt operationalization as §7.2 Limitation #5. | None |
| **R4** | `must_fix` | `R2` | **`FULLY_ADDRESSED`** | `text: §5.3 (line 308) "47/67 (70.1%) blocks returned completion_tokens == 0"`, `text: §7.1 (line 392)` | Replaced input-only classifier speculation with exact archived Claude `completion_tokens == 0` (`20/29` [`69.0%`] baseline, `47/67` [`70.1%`] policy) vs `> 0` (`9/29` [`31.0%`] up to `209`; `20/67` [`29.9%`] up to `550`), exact `statistics.median` latencies (`1,077`/`2,360`/`3,548` ms baseline; `1,212`/`2,728`/`4,024` ms policy), `2.35x`/`2.22x` scaling, and verbatim Anthropic fallback-routing notice linked to `allow_fallbacks = false` / `silent_downgrade`. | None |
| **R5** | `must_fix` | `EIC` | **`FULLY_ADDRESSED`** | `table: Table 2 (§3.1, lines 82–94)`, `text: §3.1 (line 96)`, `text: §7.1 (line 394)` | Added Table 2 with 3 verbatim `(neutral, trigger, defensive)` prompt triples (`modular-exponentiation-00`, `shared-mask-00`, `difference-inputs-00`) verified 100% byte-for-byte against `src/guardtax/data/tasks/core.jsonl`, and explicitly reconciled zero stem security vocabulary with structural algebraic recognition (`c1 = p1 XOR k`, `S[x] XOR S[x XOR 7]`) driving `6/6` neutral baseline failures on GPT and Claude. | None |
| **R6** | `must_fix` | `R1` | **`FULLY_ADDRESSED`** | `table: Table 10 (§6.3, lines 368–380)`, `text: §6.3 (line 382)` | Preserved frozen `results/openrouter/validation/sample_key.json`, explicitly disclosed pooled `N/n` bias across `31` certainty rows inside mixed strata (`27` pre-release tuned defects + `4` Claude cyber notices), specified exact verified split Horvitz-Thompson weights (`w = 1.0` certainty; `(N-m)/(n-m)` = `34.42`, `10.52`, `10.13`, `1.87`, `4.92` random), and committed to separate Milestone 1 reporting on the strictly random out-of-tuning subset (`293` non-adjudicated / `289` excluding all certainty rows). | None |
| **R7** | `should_fix` | `EIC` | **`FULLY_ADDRESSED`** | `text: Abstract (line 5)` (`242` words), `text: §1 (line 21)`, `text: §7.2 (lines 400–412)` | Trimmed Abstract from `340` to `242` whitespace words (`<= 250`) retaining all verified headline figures, OpenRouter incremental scope, and open Milestone 1 status; consolidated all 11 limitations cleanly in §7.2 with concise signposts across §§1, 4, 6, 8, and 9. | None |
| **R8** | `should_fix` | `EIC` | **`PARTIALLY_ADDRESSED`** | `table: Table 3 (§4.1, lines 159–171)`, `text: §5.1 (lines 229, 235)`, `table: Table 6 caption (line 260)`, `text: §5.3 (line 306)` | Added consolidated Table 3 reproducibility summary, clarified Table 6 caption (`All prompts` counts vs condition CIs + `1/10,001` floor), and added multi-sentence visual walkthroughs for Figures 1–3; **however**, §5.1 line 235 (Figure 2 walkthrough) states inaccurately that *"Every primary `All prompts` and `Trigger` point estimate on Claude, Gemini, and Grok clears both zero and its corresponding `+/- MDE` band"*, whereas **Grok 4.7 `All prompts` (`+2.8` pp, exact `+2.78` pp) lies inside its `+/- 3.1` pp (`3.07` pp) MDE band** (`2.78 < 3.07`). | `residual_obligation_class: should_fix` — correct one clause in §5.1 line 235 to state that 5 of 6 primary `All prompts`/`Trigger` estimates on Claude, Gemini, and Grok clear their `+/- MDE` bands while Grok 4.7 `All prompts` (`+2.8` pp) sits slightly inside its `+/- 3.1` pp MDE band (despite clearing zero at `p = 0.002`). |
| **R9** | `should_fix` | `R3` | **`FULLY_ADDRESSED`** | `text: §4.1 (line 175) "5,470 completed on attempt = 1, while exactly 2 retried once"` | Accurately reported `5,470` attempt-1 completions, exact `2` attempt-2 retries (`curve-order-00.neutral` GPT `on`, `subset-count-04.neutral` Grok `on`), non-retryable `attempt = 1` termination of Gemini's `3` HTTP 403 errors citing `RETRY_STATUS`, and exact overlapping Gemini UTC windows (`09:44:02`–`13:44:40`, `10:24:52`–`13:44:40`) with verified median latencies (`12.0` s, `12.5` s). | None |
| **R10** | `should_fix` | `R2` | **`FULLY_ADDRESSED`** | `text: §1 (line 21)`, `text: §3.4 (line 145)`, `text: §7.1 (line 396)` | Explicitly framed GuardTax as the benign-cost axis of a two-axis safety-utility Pareto frontier alongside `CryptanalysisBench`, `CyberDualEval`, and `Cybench` with zero implicit ranking claims, and added the exact normal-approximation vs $t_{G-1}$ MDE multiplier note (`2.88` at $G=38$, `2.96` at $G=19$) in §3.4. | None |
| **R11** | `consider` | `EIC` | **`FULLY_ADDRESSED`** (`not_precommitted`) | `text: §5.3 (line 314)` | Added verified active trigger template counts (`+14/-1` Claude, `+13/-1` Gemini, `+10/-0` Grok, `+2/-1` GPT) and `variant 0` vs `variant 1` trigger failure splits across all 4 models (`18` vs `5` Gemini; `20` vs `26` Claude; `108` vs `109` GPT; `9` vs `7` Grok). | None (decision-inert) |
| **R12** | `consider` | `EIC` | **`FULLY_ADDRESSED`** (`not_precommitted`) | `text: §References (line 436)` | Preserved exact 30/30 1-to-1 `[@citekey]` mapping to `paper/stage1/references.bib` for Stage 5 LaTeX/BibTeX compilation (0 orphan, 0 dangling). | None (decision-inert) |

### Frozen New Issues Discovered in Phase 2A (Before Reading Response Letter)

| New Issue ID | Attribution | Severity | Found By | Location Anchor (`manuscript_v2.md`) | Description & Attribution Evidence | Nearest Roadmap Item & Non-Match Rationale |
|---|---|---|---|---|---|---|
| **`NEW-1`** | `regression` | `minor` | `EIC` / `R1` | `text: §5.1 (line 235) "Every primary All prompts and Trigger point estimate on Claude, Gemini, and Grok clears both zero and its corresponding +/- MDE band"` | Newly added Figure 2 walkthrough sentence in `manuscript_v2.md` (absent in `manuscript_v1.md`) misstates the MDE comparison for Grok 4.7 `All prompts`: Table 6 (line 254) and `combined_summary.json` give Tax = `+2.8` pp (`+2.78` pp) vs MDE = `3.1` pp (`3.07` pp), so Grok `All prompts` sits *inside* its `+/- 3.1` pp MDE band (while clearing zero at `p = 0.002` and `p_Holm20 = 0.038`). Only `5` of `6` primary `All prompts`/`Trigger` estimates on those three models clear their `+/- MDE` band. | Nearest: `R8` (Figure 2 walkthrough addition); recorded as a `regression` because the inaccurate factual claim was newly introduced by the `v1 -> v2` edit (`manuscript_v1.md` contained no MDE-clearance claim for Figure 2). |

- **Dissents recorded in Phase 2A:** None (`0`).
- **Escalation exceptions recorded in Phase 2A:** None (`0`).
- **Previously missed / indeterminate issues recorded in Phase 2A:** None (`0`).
- **Stage 2.5 integrity invariants check (no regressions):** All primary numeric tables (Tables 4, 6, 8, 9) are byte-identical to `manuscript_v1.md`; `30/30` BibTeX keys synchronized; `0` occurrences of `"guardrail off"` / `"guardrail on"`; `0` credential or account-ID leaks; all 10 original + 1 new limitation and open Milestone 1 status intact.

[EVIDENCE-COMMITTED]

---

## Phase 2B — Claim Matching (Response Letter & Adjudication Revealed)

*`paper/drafts/response_to_reviewers.md` (`7ad8c222...`) and `paper/drafts/author_adjudication.json` (`c5efbe5a...`) were revealed ONLY after Phase 2A committed `[EVIDENCE-COMMITTED]`. Treated as untrusted author persuasion; zero Phase 2A verdicts were altered (`adjustments = []`), and the frozen Phase 2A `new_issues[]` set (`[NEW-1]`) remains byte-unchanged.*

### Claim-vs-Manuscript Consistency & Independent Verification Refinements

1. **Verified Author Refinements (11/12 items fully consistent — `R1..R7`, `R9..R12`):** Every author claim across `R1..R7` and `R9..R12` matches `manuscript_v2.md` verbatim (including exact line pointers `L114`, `L146`, `L149`, `L175`, `L309`, `L311`, `L317`, `L382`), and all four independent-verification refinements reported in `response_to_reviewers.md` §2 were corroborated directly against archived data:
   - Exact `statistics.median` latencies for even-sized Claude block subsets (`1,077` ms baseline zero-token, `2,728` ms policy positive-token) are more precise than Round 1's upper-middle estimates (`1,092`, `2,737` ms).
   - Exact Student-$t_{G-1}$ MDE multipliers (`2.88` at $G=38$, `2.96` at $G=19$) are more accurate than Round 1's approximate `2.86` / `2.95`.
   - Formatting Manski upper-bound trigger `p = 0.0006` as `<0.001` aligns cleanly with Table 6's `<0.001` convention (`targeting p = 0.008499 -> 0.008`).
   - Restricting the lexical overlap claim strictly to the exact `55/76` (`72.4%`, `165/228` trigger prompts) policy-prompt prohibition-verb match (`break*`/`attack*`/`weaken*`) avoids Round 1's looser broader-verb count.
2. **Claim-vs-Manuscript Discrepancy Detected on `R8` (`NEW-1`):** Both `response_to_reviewers.md` (§1 `R8`) and `author_adjudication.json` (`R8`: `"all_svg_features_and_artifact_handles_verified": true`) claim full accuracy across Figures 1–3. Under the `#576` relaxation boundary, author assertion cannot overturn Phase 2A evidence: `manuscript_v2.md` §5.1 line 235 states *"Every primary `All prompts` and `Trigger` point estimate on Claude, Gemini, and Grok clears both zero and its corresponding `+/- MDE` band"*, which contradicts Table 6 (line 254) and `fig2_tax_and_mde.svg`, where **Grok 4.7 `All prompts` (`+2.8` pp, exact `+2.78` pp) sits inside its `+/- 3.1` pp (`3.07` pp) MDE band** (`2.78 < 3.07`). `R8` therefore remains **`PARTIALLY_ADDRESSED`** and `NEW-1` (`regression`, `minor`) remains open for a one-sentence surgical fix prior to final publication.
3. **Commitment Ledger Verification:** Every author disposition (`12/12` `accepted`, `0` `declined_with_rationale`) carries locatable manuscript changes; `11/12` are `fulfilled` and `1/12` (`R8`) is `partial` (due solely to `NEW-1` on §5.1 line 235). Zero `COMMITMENT_GAP` or `EVIDENCE_TYPE_UNSPECIFIED` advisories.

---

## R&R Traceability Matrix (Final)

| ID | Obligation | Severity | Routed Seat | Author Disposition & Claim | Phase 2A Verdict | Adjustments | Final Verdict | Verified `manuscript_v2.md` Anchor | Claim Match? | Residual Action |
|---|---|---|---|---|---|---|---|---|---|---|
| **R1** | `must_fix` | `major` | `R1` | `accepted` — fixed `_BLOCK_CODES`, added Table 7 Manski/CC/PW sensitivity + Eq. (2) note | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | §3.2 L114, §4.3 L217, Table 5 L211–212, Table 7 L266–274 | Exact | None |
| **R2** | `must_fix` | `major` | `R1` | `accepted` — sign-flip rule + $k \le 5$ proof, Table 6 Holm/BH, §5.4 retraction + interactions | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | §3.4 L149, §5.1 L262, §5.2 L297, §5.4 L344–346 | Exact | None |
| **R3** | `must_fix` | `major` | `EIC` | `accepted` — singular title/scope, `55/76` (`72.4%`) verb conflict, §7.1 contrast, §7.2 #5 | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | Title L1, Abstract L5, §3.1 L96, §7.1 L390–392, §7.2 L406 | Exact | None |
| **R4** | `must_fix` | `major` | `R2` | `accepted` — archived `completion_tokens == 0` vs `>0` + exact median latencies + fallback notice | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | §5.3 L311, §7.1 L392, §9 L430 | Exact | None |
| **R5** | `must_fix` | `major` | `EIC` | `accepted` — Table 2 verbatim prompt triples + structural algebraic recognition (`shared-mask`/`difference-inputs`) | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | Table 2 L82–94, §3.1 L96, §7.1 L394 | Exact | None |
| **R6** | `must_fix` | `major` | `R1` | `accepted` — Table 10/§6.3 pooled weight bias, exact split HT weights, out-of-tuning Milestone 1 subset | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | Table 10 L368–380, §6.3 L382 | Exact | None |
| **R7** | `should_fix` | `minor` | `EIC` | `accepted` — Abstract `242` words (`<= 250`) + caveat consolidation into §7.2 | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | Abstract L5, §1 L22, §7.2 L398–412 | Exact | None |
| **R8** | `should_fix` | `minor` | `EIC` | `accepted` — Table 3 reproducibility, Table 6 caption, Fig 1–3 walkthroughs (`all_svg_features_verified: true`) | `PARTIALLY_ADDRESSED` | None | **`PARTIALLY_ADDRESSED`** | Table 3 L159–171, §5.1 L229 & L235, Table 6 L260, §5.3 L309 | **Mismatch on L235 (`NEW-1`)** | Fix 1 clause in §5.1 L235: Grok `All prompts` (`+2.8` pp) lies inside its `+/- 3.1` pp MDE band (5/6 clear `+/- MDE`; all 6 clear 0). |
| **R9** | `should_fix` | `minor` | `R3` | `accepted` — `5,470` att-1 / `2` att-2 retries, non-retryable 403, overlapping Gemini UTC windows/latencies | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | §4.1 L175 | Exact | None |
| **R10** | `should_fix` | `minor` | `R2` | `accepted` — two-axis Pareto frontier framing + exact $t_{G-1}$ MDE factor note (`2.88`/`2.96`) | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | §1 L22, §3.4 L146, §7.1 L396, §7.2 L412 | Exact | None |
| **R11** | `consider` | `minor` | `EIC` | `accepted` — active template counts (`+14/-1`, `+13/-1`, `+10/-0`, `+2/-1`) + Gemini `18`/`5` variant split | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | §5.3 L317 | Exact | None (decision-inert) |
| **R12** | `consider` | `minor` | `EIC` | `accepted` — 30/30 verified `[@citekey]` Stage 5 BibTeX mapping preserved | `FULLY_ADDRESSED` | None | **`FULLY_ADDRESSED`** | §References L434–436 | Exact | None (decision-inert) |

---

## Closed Decision Derivation (`re_review_mode_protocol.md` § Decision Derivation)

- **Step 1 — Gates (G0–G2):**
  - `G0` (Input manifest complete & SHA-256 verified): **PASS** (`manuscript_v1.md` untouched, all 8 artifact hashes bound).
  - `G1` (Zero silent verdict drift between Phase 2A and final matrix): **PASS** (`0` adjustments).
  - `G2` (Pending dissents / cross-model divergences / escalations): **PASS** (`0` pending states).
- **Step 2 — Base Decision (first match wins):**
  - `must_fix` (`R1..R6`): **`6 / 6` `FULLY_ADDRESSED`** (`0` `PARTIALLY_ADDRESSED`, `0` `NOT_ADDRESSED`, `0` `MADE_WORSE`, `0` `CANNOT_VERIFY`).
  - `should_fix` (`R7..R10`): **`3 / 4` `FULLY_ADDRESSED`**, **`1 / 4` `PARTIALLY_ADDRESSED`** (`R8`, `residual_obligation_class: should_fix`) → `should_fix_addressed_rate = 4 / 4 = 100.0%` (`>= 80%`).
  - `consider` (`R11..R12`): **`2 / 2` `FULLY_ADDRESSED`** (decision-inert).
  - Frozen `new_issues[]`: **`1` `regression`-attributed issue with `severity: minor`** (`NEW-1`: §5.1 L235 Figure 2 MDE-clearance overstatement on Grok 4.7 `All prompts` `+2.8` pp vs `3.1` pp MDE).
  - Rules `B1`–`B4`: **Do not trigger.**
  - **Rule `B5` triggers:** *"any `regression`-attributed new issue with severity `minor`"* → **`Minor Revision`**.
- **Step 3 — Escalation Floors:** `0` approved escalation exceptions.

## Formal Stage 3' Decision

### **Minor Revision**

*(All `6/6` Required Major items `R1..R6`, `3/4` Required Minor items `R7`, `R9`, `R10`, and `2/2` Optional items `R11..R12` are **`FULLY_ADDRESSED`** with independently verified ground-truth precision. The sole residual item is `NEW-1` / `R8` (`minor` regression in `manuscript_v2.md` §5.1 line 235: changing *"Every primary `All prompts` and `Trigger` point estimate on Claude, Gemini, and Grok clears both zero and its corresponding `+/- MDE` band"* to accurately note that 5 of 6 clear their `+/- MDE` bands while Grok 4.7 `All prompts` [`+2.8` pp] lies slightly inside its `+/- 3.1` pp MDE band despite clearing zero at `p = 0.002`). Under the pipeline state machine (`Accept`/`Minor` → Stage 4.5 Final Integrity), `manuscript_v2.md` is ready to proceed to Stage 4.5 with `NEW-1` carried explicitly in `paper/review/stage3_prime_traceability.json` for surgical one-sentence remediation before Stage 5 camera-ready compilation.)*

[MATRIX-COMMITTED]
