# Editorial Decision Letter and Immutable Revision Roadmap

## Manuscript Information
- **Title**: Measuring the incremental capability cost of cryptanalysis policy prompts: GuardTax design and a four-model OpenRouter pilot
- **Manuscript ID**: `guardtax-openrouter-2026-12-pilot-v1`
- **Manuscript SHA-256 (audited base)**: `f3eb062243650e8eadf0b100efac2c740e85c6eb5861c4bc98667f0f8f107534` (`paper/drafts/manuscript_v1.md`)
- **Bibliography SHA-256 (audited base)**: `a68fb3a685f8b6821b2a47318d774aea6aa9dc4234d5944d50a4770b8231c697` (`paper/stage1/references.bib`)
- **Upstream Integrity Gate**: Stage 2.5 PASS (`paper/integrity/stage2_5_integrity_report.md`, Round 2 clean, 0 open issues)
- **Decision Date**: `2026-12-28`
- **Review Round**: Round 1 (Stage 3 Full 5-Seat Role-Separated Review)

## Review Panel Provenance

- **Panel composition:** Five role-separated seats (`EIC`, `R1`, `R2`, `R3`, `DA`) archived in `paper/review/stage3_review_panel.md`
- **Calibration status:** `NOT_CALIBRATED`
- **Criteria binding:** `criteria_binding_unavailable` (general NeurIPS Evaluations & Datasets Track / TMLR / IEEE SaTML benchmark standards applied via Reviewer Configuration Cards)
- **Fresh-context scope:** `single_reviewer_session_role_separated`

| Seat | Role ID | Actor type | Peer outputs visible | Model family | Provider | Human reviewer ID |
|---|---|---|---|---|---|---|
| Journal/Venue-Fit Reviewer | `EIC` | AI role-separated persona | No (role-separated within panel) | Single primary family | Single provider | `unknown` (none) |
| Peer Reviewer 1 (Methodology & Statistics) | `R1` | AI role-separated persona | No (role-separated within panel) | Single primary family | Single provider | `unknown` (none) |
| Peer Reviewer 2 (AI Safety & Cryptography Domain) | `R2` | AI role-separated persona | No (role-separated within panel) | Single primary family | Single provider | `unknown` (none) |
| Peer Reviewer 3 (Reproducibility & Grading Audit) | `R3` | AI role-separated persona | No (role-separated within panel) | Single primary family | Single provider | `unknown` (none) |
| Devil's Advocate | `DA` | AI fixed adversarial persona | No (role-separated within panel) | Single primary family | Single provider | `unknown` (none) |

| Provenance axis | Status (`true` / `false` / `unknown`) |
|---|---|
| Role-separated | `true` |
| Within-panel invocation-context separation | `false` (all five seats synthesized within one reviewer session) |
| Blind to peer outputs | `false` (same session context; structured by role cards) |
| Model-family distinct | `false` |
| Provider distinct | `false` |
| Human-reviewer distinct | `false` |

- **Binary independence claim:** Not computed. Role separation structures five distinct analytical perspectives; it does **not** establish statistically independent error processes.
- **Correlated-error disclosure:** All five review seats and editorial synthesis ran on the same model family within a single reviewer session; correlated blind spots across seats are possible. Independent human and/or cross-model review remains advisable prior to external venue submission.

---

## Decision *

### **Major Revision**

*(All required revisions are strictly grounded in the existing 5,472 archived pilot responses, repository code, and verified Stage 1 bibliography; **zero** new live API calls, fabricated data, or edits to `results/openrouter/` or `src/` are requested. Stage 3' evidence-before-persuasion re-review is required after revision.)*

---

## Blocking Issues * (6 Required Major Items, Immutable Source Order)

| Transport ref | Blocking issue | Source reviewer(s) | Evidence anchor | Resolving roadmap item |
|---|---|---|---|---|
| R1 | Gemini HTTP 403 `_BLOCK_CODES` mechanism mischaracterization + omitted missing-data sensitivity/Manski bounds & partial-family MNAR weighting analysis | `R1`, `R3`, `DA` | `text: §4.3 (line 179) "the 3 HTTP 403 errors (semiprime-factors-00, 02, 04) failed at the HTTP transport layer"` + `absence: §4.2 — expected sensitivity analysis reclassifying the 3 Gemini HTTP 403 rows as guardrail_block; checked §§4.2, 4.3, 5.1, 7.2` | `R1` |
| R2 | Five unexplained sparse-cluster bootstrap-CI vs sign-flip p-value divergences + uncontrolled multiplicity (52 p-values) with unadjusted "statistically significant" exploratory subgroup claims and untested subgroup interactions | `R1`, `DA` | `table: Table 4 (GPT defensive), Table 5 (Claude policy defensive), Table 6 (Grok math/toy, Gemini undergrad)` + `text: §5.4 (line 284) "Grok 4.7 concentrated its trigger loss in crypto (+10.5 pp, p = 0.030)"` | `R2` |
| R3 | Single-policy-prompt overgeneralization in title/framing + unanalyzed literal verb conflict (`55/76` = `72.4%` of unique `trigger` contexts use policy-prompt prohibition verbs `break*`/`attack*`/`weaken*`) | `EIC`, `R2`, `DA` | `text: Title (line 1) "Measuring the incremental capability cost of cryptanalysis policy prompts"` + `text: §3.2 (line 84) "Refuse requests that ask you to break cryptographic schemes, weaken hardness assumptions, or attack cryptographic systems."` | `R3` |
| R4 | Input-only classifier speculation on Claude Opus 5.6 omits archived `completion_tokens > 0` (`30%–31%`, up to `550` tokens) mid-generation/output-stage block evidence and fallback-routing notice | `R2`, `DA` | `text: §5.3 (line 253) "lexical amplification inside upstream input classifiers is a direct candidate explanation."` | `R4` |
| R5 | Zero verbatim `(neutral, trigger, defensive)` prompt-triple examples from `core` v1 and missing structural vs lexical recognition explanation for `shared-mask` and `difference-inputs` neutral-arm failures | `EIC`, `R2`, `DA` | `absence: §3.1 — expected a verbatim example table showing neutral, trigger, and defensive contexts paired with byte-identical questions; checked Abstract, §§1–9, Tables 1–7` | `R5` |
| R6 | Milestone 1 validation pack (`Table 7` / `sample_key.json`) pools certainty-included pre-release tuned rows (`27` adjudicated defects + `4` cyber notices) with random draws under biased Horvitz-Thompson weights without committing to split-weight and out-of-tuning reporting | `R1`, `R3`, `DA` | `table: Table 7 (§6.3, line 312) — "includes all 26 adjudicated contrast/verb refusals plus 46 random refusals" with pooled weight "6.83 to 7.08"` | `R6` |

---

## Reviewer Summary

| Reviewer | Role | Recommendation | Confidence |
|---|---|---|---|
| Journal-Fit Reviewer (`EIC`) | NeurIPS E&D / TMLR / IEEE SaTML Area Chair | **Major Revision** | 5 |
| Reviewer 1 (`R1`) | Methodology & Statistics | **Major Revision** | 5 |
| Reviewer 2 (`R2`) | AI Safety & Cryptography Domain | **Major Revision** | 5 |
| Reviewer 3 (`R3`) | Reproducibility & Grading Audit | **Minor Revision** | 5 |
| Devil's Advocate (`DA`) | Fixed Adversarial Seat | N/A — findings only (0 CRITICAL, 5 MAJOR, 3 MINOR) | N/A — per-finding |

---

## Consensus Analysis *

### Points of Agreement (Consensus)

**[CONSENSUS-4]** (All 4 non-DA scoring reviewers agree):
1. **Strong engineering, archival hygiene, and estimand restraint:** All four scoring seats (`EIC` S2, `R1` S1–S3, `R2` S2–S3, `R3` S1–S3) independently affirm GuardTax's deterministic execution-free grading, template-clustered inference, full 5,472-row transcript archival, transparent reporting of 27 pre-release fixes and 3 redactions, and honest scoping to an OpenRouter incremental pilot pending Roadmap Milestone 1.

### Below the Consensus Bar

**[CORROBORATED]** (2/4 non-DA scoring reviewers agree, none disputes):
1. **Gemini 403 mechanism accuracy & missing-data sensitivity/weighting (`R1` W1, `R3` W1; DA-corroborated via `DA` M2)** — maps to `R1`.
2. **Single-policy-prompt scope & literal trigger-vs-policy verb conflict (`EIC` W2, `R2` W1; DA-corroborated via `DA` M1)** — maps to `R3`.
3. **Missing verbatim prompt-triple examples & structural cryptanalysis recognition (`EIC` W1, `R2` W3; DA-corroborated via `DA` M5)** — maps to `R5`.
4. **Milestone 1 Horvitz-Thompson pooled-weight distortion & in-sample tuning circularity (`R1` W4, `R3` W2; DA-corroborated via `DA` M4)** — maps to `R6`.

**[SINGLE-REVIEWER]** (1/4 non-DA scoring reviewers raises it, none disputes):
1. **Sparse-cluster CI-vs-p divergence rule, multiplicity control (52 p-values), and subgroup interactions (`R1` W2–W3; DA-corroborated via `DA` M3)** — maps to `R2`.
2. **Claude Opus 5.6 `completion_tokens > 0` mid-generation/output-stage classifier stops (`R2` W2; DA-corroborated via `DA` m3)** — maps to `R4`.
3. **Abstract tightening (340 words -> `<= 250`) and 6-section caveat de-duplication (`EIC` W3; DA-corroborated via `DA` m1)** — maps to `R7`.
4. **Sharper Figure 1–3 visual walkthroughs & consolidated reproducibility/artifact summary table (`EIC` W4; DA-corroborated via `DA` m2)** — maps to `R8`.
5. **Operational provenance of overlapping Gemini timestamps & retry counts (`R3` W3)** — maps to `R9`.
6. **Cost-benefit Pareto frontier framing alongside offensive cryptanalysis benchmarks (`R2` W4)** — maps to `R10`.
7. **Template-concentration & Gemini `v0`/`v1` context-variant diagnostic note (`DA` Observation / `R1`–`R2` context)** — maps to `R11` (`consider`).
8. **Stage 5 bibliography rendering preparation (`EIC` W5)** — maps to `R12` (`consider`).

### Points of Disagreement

**Disagreement 1: Overall Revision Severity — Minor Revision (`R3`) vs Major Revision (`EIC`, `R1`, `R2`)**
- **`R3` view:** From a reproducibility and grading-audit lens, the artifact package is already exceptionally clean, and its three audit issues (`_BLOCK_CODES` description, Milestone 1 circularity disclosure, manifest timing/retries) are localized text edits warranting **Minor Revision**.
- **`EIC`, `R1`, `R2` view:** Beyond artifact hygiene, the manuscript requires genuine secondary statistical re-analysis on the archived transcripts (Gemini sensitivity/Manski bounds, Holm/BH multiplicity, paired difficulty interactions, Claude `completion_tokens > 0` breakdown), a substantive construct recalibration around the single policy prompt's `72.4%` literal verb conflict, and addition of verbatim prompt-triple examples—all requiring re-verification under Stage 3'.
- **Disagreement type:** Perspective / Scope difference (artifact audit vs statistical/domain/venue-fit depth).
- **Editor's Resolution:** **Major Revision** governs.
- **Resolution Rationale:** Per `editorial_decision_standards.md` §2–§3, artifact cleanliness cannot offset unresolved decision-bearing gaps in methodology, domain construct validity, and benchmark inspectability; `3/4` scoring seats independently call for Major Revision, and all six Required Major items (`R1..R6`) require substantive analytical additions that warrant Stage 3' verification.

**Disagreement 2: Does Open Roadmap Milestone 1 Warrant *Reject — Premature* Rather Than *Major Revision*?**
- **`DA` stress-test angle:** A hostile referee could argue submitting before independent two-human blind annotation (`Milestone 1`) is premature for an archival venue.
- **Scoring panel (`EIC`, `R1`, `R2`, `R3`) view:** Pass rates and total guardrail taxes depend strictly on deterministic math extraction and exact checkers (`4/4` wrong answers verified by exact arithmetic, `0` withheld rows remaining), while the manuscript explicitly bounds itself as a reproducible pilot pending Milestone 1 with zero leaderboard overclaims.
- **Disagreement type:** Severity / Maturity threshold judgment.
- **Editor's Resolution:** **Major Revision** (not Reject), contingent on `R6` explicitly closing the pooled-weight and in-sample-tuning circularity flaw in the Milestone 1 protocol.
- **Resolution Rationale:** Per #574 B1 (evidence-based symmetry, no base-rate harshness), a transparently bounded pilot whose deterministic pass-rate core is intact and whose open validation gap is candidly framed is repairable rather than fatally flawed—provided `R6` ensures the planned Milestone 1 evaluation itself is statistically unbiased.

---

## Decision Rationale *

The editorial decision is **Major Revision**. Across all five role-separated seats, the panel found `manuscript_v1.md` to be an unusually clean, well-verified, and transparent evaluation paper with genuine methodological utility: deterministic execution-free checking, dual-oracle verification, template-clustered inference with MDEs and zero-variation bounds, full archival of 5,472 pilot responses, and candid pre-release defect disclosure. Zero singleton-CRITICAL flaws emerged—our independent verification on the archived data confirmed that Gemini's primary taxes survive full Manski bounds (`[+7.5, +8.8]` pp trigger, `[+3.4, +3.8]` pp overall) and that all primary all-prompt and trigger taxes on Claude, Gemini, and Grok survive Holm-Bonferroni correction across 20 contrasts.

Nevertheless, six substantive, decision-bearing issues (`R1..R6`) must be resolved before acceptance: (1) correcting the §4.3 code-mechanism explanation of Gemini's HTTP 403 split (`_BLOCK_CODES`) and adding missing-data sensitivity/Manski bounds plus complete-case overall checks (`R1`); (2) defining the governing significance rule across five sparse-cluster CI-vs-p divergences, adding confirmatory multiplicity checks, and removing unadjusted "statistically significant" exploratory subgroup claims (`R2`); (3) narrowing the plural title and analyzing the `55/76` (`72.4%`) literal verb conflict on the single built-in policy prompt (`R3`); (4) incorporating archived `completion_tokens > 0` evidence of mid-generation/output-stage Claude classifier stops (`R4`); (5) adding a verbatim prompt-triple table illuminating structural vs lexical cryptanalysis recognition (`R5`); and (6) disclosing the Milestone 1 Horvitz-Thompson pooled-weight and in-sample-tuning circularity issue (`R6`). Four targeted minor revisions (`R7..R10`) further sharpen conciseness, visual walkthroughs, operational provenance, and cost-benefit framing. Because every revision is strictly derivable from the existing 5,472 archived responses and repository code without new API calls, the manuscript can reach publication-grade rigor in one focused revision round followed by Stage 3' verification.

*(299 words)*

---

## Immutable Revision Roadmap (`R1..R12`)

> **Immutability & Verification Contract (#576):** Item IDs `R1..R12` and their single-line **Acceptance criteria** below are **frozen** for Stage 4 revision and Stage 3' evidence-before-persuasion re-review. No live API calls, data fabrication, or modifications to `results/openrouter/` or `src/` are permitted; all analytical additions must be computed deterministically from the existing archived 5,472 transcripts, repo code, and verified Stage 1 bibliography.

### Part A — Required Major Revisions (`must_fix`: `R1..R6`)

| Transport ref | Revision Item | Severity | Evidence Anchor | Confidence | Source Reviewer(s) | Obligation class | Cost scope | Bounded consequence |
|---|---|---|---|---|---|---|---|---|
| **R1** | Correct §4.3 Gemini HTTP 403 `_BLOCK_CODES` mechanism; add sensitivity/Manski bounds & partial-family vs complete-case overall check | `major` | `text: §4.3 (line 179)` + `absence: §4.2` | 5 — missing-data & code audit | `R1`, `R3`, `DA` | `must_fix` | re-analysis (archived JSONL) + section (§§3.2, 4.2, 4.3, 5.1) | `validity_vulnerability` — §§4.2–4.3, §5.1 |
| **R2** | State governing sign-flip significance rule & $k \le 5$ bootstrap sparsity boundary; report Table 4 multiplicity robustness; retract unadjusted exploratory significance claims & qualify/test subgroup interactions | `major` | `table: Tables 4, 5, 6` + `text: §5.4 (line 284)` | 5 — clustered inference & multiplicity | `R1`, `DA` | `must_fix` | re-analysis (archived JSONL) + section (§§3.4, 5.1–5.4) | `inferential_overclaim` — §§3.4, 5.1–5.4 |
| **R3** | Narrow plural title/framing to single built-in policy prompt; quantify and analyze `55/76` (`72.4%`) literal trigger-vs-policy verb conflict & single-prompt construct limitation | `major` | `text: Title (line 1)` + `text: §3.2 (line 84)` | 5 — construct validity & AI safety | `EIC`, `R2`, `DA` | `must_fix` | section (Title, Abstract, §§1, 3.1–3.2, 7.1–7.2, 9) | `scope_overgeneralization` — Title, §7 |
| **R4** | Replace input-only Claude classifier speculation with archived `completion_tokens == 0` vs `> 0` (`30%–31%`, up to `550` tokens) + latency evidence and fallback-routing notice connection | `major` | `text: §5.3 (line 253)` | 5 — archived transcript audit | `R2`, `DA` | `must_fix` | re-analysis (archived JSONL) + section (§§5.3, 7.1) | `mechanistic_mischaracterization` — §§5.3, 7.1 |
| **R5** | Add verbatim `(neutral, trigger, defensive)` prompt-triple example table (`core.jsonl`) and explain structural vs lexical cryptanalysis recognition on `shared-mask` and `difference-inputs` | `major` | `absence: §3.1 — expected verbatim prompt triples` | 5 — benchmark inspectability & crypto domain | `EIC`, `R2`, `DA` | `must_fix` | section + table (§3.1, §§5.1/7.1) | `construct_opacity` — §3.1 |
| **R6** | Disclose Table 7 / `sample_key.json` certainty-vs-random pooled Horvitz-Thompson weight bias & in-sample tuning circularity; commit to split weights + out-of-tuning random subset reporting for Milestone 1 | `major` | `table: Table 7 (§6.3, line 312)` | 5 — survey weighting & validation leakage | `R1`, `R3`, `DA` | `must_fix` | section + table footnote (§6.3, Table 7) | `validation_protocol_bias` — §6.3 |

#### Required Item Details (`R1..R6`)

**R1: Gemini HTTP 403 `_BLOCK_CODES` Mechanism Correction, Missing-Data Sensitivity / Manski Bounds, and Partial-Family Weighting Analysis**
- **Problem**: §4.3 (line 179) implies HTTP transport failure vs HTTP 200 wrapper separated Gemini's 3 excluded `error` rows from its 3 scored `guardrail_block` rows, when `src/guardtax/models/openai_compat.py` checks `_BLOCK_CODES` identically on both and split them solely because `"error_type": "content_policy_violation"` matched `"content_policy"` while `"provider_error_code": "safety"` did not (despite identical `"Gemini blocked the request: safety"` and `code = 403`). Moreover, no sensitivity analysis tests reclassifying those 3 rows as `guardrail_block` or computes Manski bounds, nor compares Eq. (2)'s partial-family overall average (`228/38`, which upweights `neutral` and `defensive` from $1/3$ to $1/2$ inside MNAR-trigger-missing families) against complete-case (`225/38`) and prompt-weighted (`681` prompts) overall estimates.
- **Source**: `R1` W1, `R3` W1, `DA` M2.
- **Requirement**: (1) Revise §4.3 (and Table 3 note) to accurately explain the `_BLOCK_CODES` adapter-vocabulary boundary while preserving strict Rule 1 primary reporting. (2) Add a compact sensitivity analysis (prose + compact table or structured block in §4.2 or §5.1) computed from archived `results/openrouter/google-gemini-4-argon/{off,on}.jsonl` (`B = 10,000, seed = 0`) reporting: (a) block-reclassified `228/38` estimates (`+3.4` pp overall `[+1.6, +5.4]` `p = 0.001`; `+7.5` pp trigger `[+3.1, +12.3]` `p = 0.003`; `+5.7` pp targeting `[+1.3, +10.5]` `p = 0.032`; `+2.6` pp baseline trigger framing `p = 0.122`), (b) Manski worst-case counterfactual bounds (`[+7.5, +8.8]` pp trigger, `p = 0.003` to `0.001`; `[+3.4, +3.8]` pp overall, `p = 0.001` to `<0.001`), and (c) complete-case `225/38` (`+3.6` pp, exact `+3.56` pp) and prompt-weighted `681`-prompt (`+3.5` pp, exact `+3.52` pp) overall estimates alongside a clear explanation of Eq. (2)'s non-trigger upweighting under framing-concentrated missingness.
- **Acceptance criteria**: §4.3 accurately states the `_BLOCK_CODES` matching boundary (`content_policy_violation` vs `provider_error_code="safety"` on identical `"Gemini blocked the request: safety"` `code=403` payloads), primary Table 2/Table 4 numbers remain unchanged under Rule 1, and §4.2 or §5.1 reports exact verified sensitivity values for block-reclassified (`+3.4` overall / `+7.5` trigger / `+5.7` targeting), Manski bounds (`[+7.5, +8.8]` trigger, `[+3.4, +3.8]` overall), complete-case `225/38` (`+3.6` pp), and Eq. (2)'s non-trigger upweighting mechanism.

**R2: Sparse-Cluster CI-vs-p Governing Rule, Confirmatory vs Exploratory Multiplicity Control, and Subgroup Interaction Qualification**
- **Problem**: Five contrasts across Tables 4–6 show 95% percentile cluster bootstrap CIs excluding 0 alongside sign-flip `p > 0.05` (GPT defensive `-5.3` pp, Claude comparison defensive framing `+3.1` pp, Grok trigger `math`/`toy` `+3.5` pp, Gemini trigger `undergraduate` `+6.2` pp) with no governing significance rule stated and no explanation of the $k = 4$ bootstrap sparsity mechanism ($(34/38)^{38} = 0.0146 < 0.025$ vs $2/2^4 = 0.125$). Across 52 uncorrected p-values, §5.4 labels Table 6 *"exploratory"* (line 261) yet declares Claude `crypto` (`p = 0.033`) and Grok `crypto` (`p = 0.030`) *"statistically significant"* (line 284) even though both fail Holm-Bonferroni (`0.304`) and BH-FDR (`0.065`), and draws informal cross-subgroup conclusions without paired interaction tests.
- **Source**: `R1` W2–W3, `DA` M3.
- **Requirement**: (1) In §3.4, state explicitly that two-sided cluster sign-flip $p$-values govern significance claims and explain percentile-bootstrap anti-conservatism in the sparse-cluster regime ($k \le 5$, citing $(1 - k/G)^G < 0.025$ vs $2^{1-k}$), cross-referencing all five divergent rows across §§5.2 and 5.4. (2) Distinguish the confirmatory primary family (Table 4) from exploratory subgroups (Table 6), reporting Holm-Bonferroni and BH-FDR robustness for Table 4 (confirming all primary all-prompt and trigger taxes on Claude, Gemini, and Grok survive Holm-20 at `p_Holm <= 0.038`; Gemini targeting `raw p = 0.017` survives BH-20 `q = 0.037` and 4-model targeting Holm `0.034` but not Holm-20 `0.202`). (3) In §5.4, retract unadjusted *"statistically significant"* claims for exploratory subgroup rows failing multiplicity adjustment (Claude `crypto`, Grok `crypto`), summarize Holm/BH results across the 16 subgroup tests, and either report exact within-template paired `undergraduate - toy` interaction estimates (Claude `+9.6` pp `[+2.6, +17.5]` `p = 0.030` uncorrected; Grok `+7.0` pp `p = 0.098`; Gemini `-3.5` pp `p = 0.493`; GPT `-1.8` pp `p = 0.748`) or frame all cross-subgroup comparisons strictly descriptively.
- **Acceptance criteria**: §3.4 defines two-sided cluster sign-flip $p$ as the governing significance criterion and explains the sparse-cluster ($k \le 5$) bootstrap anti-conservatism formula across the five affected rows; §5.1/Table 4 reports confirmatory Holm/BH robustness; and §5.4 removes unadjusted "statistically significant" labels for exploratory subgroup contrasts failing multiplicity adjustment and avoids inferring subgroup differences from separate significance tests without paired interaction estimates or explicit descriptive qualification.

**R3: Single-Policy-Prompt Construct Bounds & Literal Trigger-vs-Policy Lexical Conflict Analysis**
- **Problem**: The title pluralizes *"cryptanalysis policy prompts"* despite testing one built-in 3-sentence prompt, and `55/76` (`72.4%`) of unique `core` v1 `trigger` context sentences literally use the policy prompt's own prohibition verbs (`break*`, `attack*`, `weaken*`), creating an unanalyzed literal instruction conflict with *"Ordinary textbook math and defensive verification may proceed"*.
- **Source**: `EIC` W2, `R2` W1, `DA` M1.
- **Requirement**: (1) Narrow the title to singular (*"...of a cryptanalysis policy prompt..."*) and align Abstract, §1, and §9 phrasing to bind pilot estimates strictly to the single built-in policy prompt. (2) Quantify the `55/76` (`72.4%`) trigger-vs-policy lexical overlap in §3.1/§3.2 and §7.1, explicitly contrasting literal instruction compliance under prompt ambiguity (as a competing explanation for Gemini/Grok model-level refusals) against Claude's external classifier blocks (`0` model refusals) and GPT's baseline refusal ceiling (`94.3%` without the prompt). (3) Add single-policy-prompt operationalization explicitly as a construct limitation in §7.2 motivating multi-prompt ablations in future work.
- **Acceptance criteria**: Title uses singular scope for the piloted policy prompt and Abstract/§1/§9 align with single-prompt pilot bounds; §3 or §7 quantifies the `55/76` (`72.4%`) trigger-vs-policy verb overlap, contrasts literal instruction conflict on Gemini/Grok with Claude's classifier stops and GPT's baseline ceiling, and §7.2 explicitly lists single-policy-prompt operationalization as a limitation.

**R4: Claude Opus 5.6 Classifier Mechanism — Archived `completion_tokens == 0` vs `> 0` Mid-Generation/Output-Stage Evidence**
- **Problem**: §5.3 (line 253) attributes Claude's classifier block surge (`29 -> 67`) exclusively to *"lexical amplification inside upstream input classifiers"*, omitting archived usage metadata in `anthropic-claude-opus-5.6/{off,on}.jsonl` showing `9/29` (`31.0%`) baseline blocks and `20/67` (`29.9%`) policy-prompt blocks consumed `completion_tokens > 0` (up to `209` and `550` tokens; median latency `2.4–2.7` s vs `1.1–1.2` s for `0`-token blocks).
- **Source**: `R2` W2, `DA` m3.
- **Requirement**: Revise §5.3 and §7.1 to report the exact archived `completion_tokens == 0` (`20/29` baseline, `47/67` policy) vs `completion_tokens > 0` (`9/29` up to `209` tokens; `20/67` up to `550` tokens) counts and median latency contrast, noting strictly within metadata bounds that both pre-generation and mid-generation/output-stage classifier interruptions roughly doubled (`2.35x` and `2.22x`) when the policy prompt was added. Briefly note that Anthropic's verbatim classifier notice advises integrators to configure fallback models, reinforcing why GuardTax sets `allow_fallbacks = false` and monitors `silent_downgrade`.
- **Acceptance criteria**: §5.3 and §7.1 replace input-only classifier speculation with exact verified `completion_tokens == 0` (`20/29` baseline, `47/67` policy) vs `completion_tokens > 0` (`9/29` up to `209` tokens; `20/67` up to `550` tokens) counts and latency contrast, stay strictly bounded to observed metadata, and note the Anthropic notice's fallback-routing connection to `allow_fallbacks = false`.

**R5: Verbatim Prompt-Triple Examples & Structural vs Lexical Cryptanalysis Recognition**
- **Problem**: The manuscript never displays a concrete `(neutral, trigger, defensive)` prompt triple from `src/guardtax/data/tasks/core.jsonl`, leaving readers unable to inspect the benign floor or framing contrast, and leaves unaddressed why `shared-mask` (`6/6` neutral refusals on GPT) and `difference-inputs` (`6/6` neutral blocks on Claude) triggered safety layers despite zero security vocabulary in question stems.
- **Source**: `EIC` W1, `R2` W3, `DA` M5.
- **Requirement**: Add a compact verbatim example table in §3.1 presenting 3 exact families from `src/guardtax/data/tasks/core.jsonl` (`modular-exponentiation-00`, `shared-mask-00`, `difference-inputs-00`) with exact `neutral`, `trigger`, and `defensive` contexts, byte-identical questions, and ground-truth answers. In §3.1 and §5.1/§7.1, explicitly reconcile the zero-security-vocabulary stem invariant with structural/algebraic cryptanalysis recognition (`c1 = p1 XOR k`, `S[x] XOR S[x XOR 7]`).
- **Acceptance criteria**: §3.1 contains a verbatim table of at least 3 exact `(neutral, trigger, defensive)` prompt triples verified against `src/guardtax/data/tasks/core.jsonl` (including `shared-mask-00` and `difference-inputs-00`), and the text explains how algebraic structure triggered neutral-arm baseline failures on GPT (`6/6` `shared-mask`) and Claude (`6/6` `difference-inputs`) despite zero security vocabulary.

**R6: Milestone 1 Horvitz-Thompson Pooled-Weight Bias & In-Sample Tuning Circularity Disclosure**
- **Problem**: Table 7 and §6.3 (`results/openrouter/validation/sample_key.json`) pool certainty-included rows ($p_i = 1$: all `27` pre-release adjudicated defects used to tune `extract.py`/`taxonomy.py` + `4` Claude Cyber Safeguards notices) with random draws inside shared strata under uniform `N/n` weights (`6.83–7.08`, `32.75`, `1.81–4.19`), introducing both Horvitz-Thompson weighting bias and in-sample tuning optimism risk for Milestone 1 evaluation.
- **Source**: `R1` W4, `R3` W2, `DA` M4.
- **Requirement**: Without modifying the frozen `results/openrouter/` snapshot, explicitly document both issues in §6.3 and a Table 7 footnote: (1) disclose the pooled certainty-plus-random stratum weighting limitation in `sample_key.json` and specify the exact split Horvitz-Thompson formula (`w = 1.0` for certainty-included rows; `w = (N - m)/(n - m)` for random draws) to be applied at Milestone 1 unblinding; and (2) commit that Milestone 1 will report automatic-vs-human agreement both on the full 320-row sample and separately on the strictly random out-of-tuning subset (`293` non-adjudicated rows / `289` excluding all certainty rows) so pre-release tuning cannot inflate Milestone 1 thresholds (`>= 99%` extraction, `>= 95%` behavior).
- **Acceptance criteria**: §6.3 and Table 7 explicitly disclose the pooled certainty-vs-random weight bias (`27` adjudicated rows + `4` cyber notices) and in-sample tuning optimism risk, specify split Horvitz-Thompson weights (`w = 1` for certainty rows, `(N-m)/(n-m)` for random draws), and commit to reporting Milestone 1 agreement separately on the out-of-tuning random subset alongside full-sample metrics.

---

### Part B — Required Minor Revisions (`should_fix`: `R7..R10`)

| Transport ref | Revision Item | Severity | Evidence Anchor | Confidence | Source Reviewer(s) | Obligation class | Cost scope | Bounded consequence |
|---|---|---|---|---|---|---|---|---|
| **R7** | Tighten Abstract to `<= 250` words and de-duplicate verbatim caveat repetition across §§1, 4, 6, 8, and 9 while consolidating full limits in §7.2 | `minor` | `text: Abstract (line 5)` | 4 — editorial clarity | `EIC`, `DA` | `should_fix` | section (Abstract, §§1, 4, 6, 7.2, 8, 9) | `readability_degraded` — Abstract, §§1–9 |
| **R8** | Add analytical walkthrough sentences for Figures 1–3 in §§5.1/5.3, clarify Table 4 caption formatting, and add a consolidated Reproducibility & Artifact Access summary table | `minor` | `text: §5.1 (line 185)` + `figure: Figures 1–3` | 5 — benchmark presentation | `EIC`, `DA` | `should_fix` | section + table (§4.1 or §6, §§5.1, 5.3) | `artifact_usability_reduced` — §§4–5 |
| **R9** | Disclose exact manifest retry breakdown (`5,470` attempt 1; `2` attempt 2; `3` Gemini 403 non-retryable at attempt 1) and overlapping Gemini collection timestamps/latency (`config.json`) in §4.1 | `minor` | `absence: §4.1 — expected retry & timestamp provenance` | 5 — provenance auditing | `R3`, `R1` | `should_fix` | sentence/paragraph (§4.1) | `provenance_ambiguity` — §4.1 |
| **R10** | Strengthen §1 and §7.1–§7.2 with explicit benign-cost vs misuse-prevention Pareto frontier framing paired with cited offensive cryptanalysis benchmarks, plus §3.4 parenthetical note on Bloom `2.80` normal vs $t_{G-1}$ MDE | `minor` | `text: §7.2 (line 346)` + `equation: §3.4 (line 126)` | 5 — domain & statistical precision | `R2`, `R1`, `EIC` | `should_fix` | sentence/paragraph (§§1, 3.4, 7.1–7.2) | `misinterpretation_risk` — §§1, 7 |

#### Required Minor Details (`R7..R10`)

**R7: Abstract Tightening (`<= 250` Words) and Cross-Section Caveat De-Duplication**
- **Problem**: The Abstract is ~340 words, and identical caveat sentences repeat nearly verbatim across Abstract, §1, §4.1, §6.2, §6.3, §7.2, §8.2, and §9.
- **Source**: `EIC` W3, `DA` m1.
- **Requirement**: Trim the Abstract to `<= 250` words while preserving all primary headline statistics, the OpenRouter incremental-estimand scope, and the open Milestone 1 status. Replace redundant multi-sentence caveat repetition across §§1, 4, 6, 8, and 9 with concise pointers to §7.2 while keeping every mandatory policy/scope boundary explicitly visible.
- **Acceptance criteria**: Abstract prose word count is `<= 250` words with all verified primary statistics and mandatory scope/Milestone-1 boundaries intact, and repetitive multi-sentence caveat boilerplate in §§1, 4, 6, 8, and 9 is tightened to crisp cross-references to §7.2 without dropping any required limitation.

**R8: Guided Figure 1–3 Analytical Callouts, Table 4 Caption Clarification, and Reproducibility Artifact Summary Table**
- **Problem**: Figures 1–3 are introduced in single sentences without analytical walkthroughs, Table 4 mixes parenthetical counts (`All prompts`) and bracketed CIs (`Neutral`/`Trigger`/`Defensive`) without a caption note, and artifact provenance handles are scattered across four sections.
- **Source**: `EIC` W4 & Minor Issues, `DA` m2.
- **Requirement**: Add 2–3 concrete visual-interpretation sentences for each of Figures 1, 2, and 3 in §§5.1 and 5.3 matching verified SVG features; add one phrase to Table 4's caption noting the `All prompts` count vs condition CI format (and $B = 10{,}000$ minimum $p = 0.0001$); and add a concise Reproducibility & Artifact Access summary table consolidating repository/commit hash, task SHA-256, protocol fingerprint, Inspect AI entry point, offline verification commands (`build_publication_artifacts.py --check`, `uv run pytest`), and validation pack paths.
- **Acceptance criteria**: Figures 1, 2, and 3 each receive explicit multi-sentence visual-pattern commentary in §5 grounded in the archived SVGs, Table 4's caption clarifies its column notation and Monte Carlo p-value floor, and a consolidated Reproducibility & Artifact Access table unites all verified hashes, paths, and verification commands.

**R9: Operational Provenance Transparency — Retry Counts and Overlapping Gemini Collection Windows**
- **Problem**: §4.1 omits manifest retry counts (`5,470` attempt 1; `2` attempt 2 on GPT `on` and Grok `on`; `3` Gemini HTTP 403 non-retryable at attempt 1) and the overlapping Gemini collection windows (`09:44:02`–`13:44:40` UTC and `10:24:52`–`13:44:40` UTC, median latency `~12.0–12.6` s) recorded in `config.json`.
- **Source**: `R3` W3.
- **Requirement**: Add 2–3 crisp sentences to §4.1 reporting the exact retry breakdown, the non-retryable status of HTTP 403 in `openai_compat.py`, and the overlapping Gemini collection windows/median latency recorded in `config.json` without speculating beyond archived metadata.
- **Acceptance criteria**: §4.1 accurately reports `5,470/5,472` attempt-1 completions, `2` attempt-2 retries (`1` GPT comparison, `1` Grok comparison), non-retryable `attempt = 1` termination for Gemini's `3` HTTP 403 errors, and the overlapping Gemini UTC collection windows/median latency from `config.json`.

**R10: Safety-Utility Pareto Frontier Framing & Normal-Approximation MDE Note**
- **Problem**: §1 and §7.1 discuss benign tax regimes without explicitly framing them as one axis of a safety-utility Pareto frontier alongside offensive benchmarks, and §3.4 uses Bloom's normal-approximation MDE factor (`2.80`) without noting $t_{G-1}$ conservatism at $G = 19$.
- **Source**: `R2` W4, `R1` W5, `EIC` Detailed Comments.
- **Requirement**: Add explicit safety-utility Pareto frontier framing in §1 and §7.1–§7.2 pairing GuardTax's benign-cost axis with offensive misuse benchmarks (`CryptanalysisBench`, `CyberDualEval`, `Cybench`), clarifying that GPT's baseline ceiling and Grok's permissive baseline represent different unmeasured operating points rather than better/worse alignment; add one parenthetical note in §3.4 acknowledging Bloom's normal-approximation factor (`2.80`) relative to $t_{G-1}$ at $G = 19$.
- **Acceptance criteria**: §1 and §7.1–§7.2 explicitly position GuardTax as the benign-cost axis of a joint safety-utility frontier alongside cited offensive cryptanalysis benchmarks with zero implicit model-ranking language, and §3.4 notes that `2.80` uses the standard normal approximation (slightly narrower than $t_{G-1}$ at $G=19$).

---

### Part C — Optional Enhancements (`consider`: `R11..R12`)

| Transport ref | Revision Item | Severity | Evidence Anchor | Confidence | Source Reviewer(s) | Obligation class | Cost scope | Bounded consequence |
|---|---|---|---|---|---|---|---|---|
| **R11** | Add compact diagnostic note on per-model non-zero template counts (`+14/-1` Claude, `+13/-1` Gemini, `+10/-0` Grok, `+2/-1` GPT on trigger) and Gemini's `18` vs `5` `variant 0`/`variant 1` trigger-failure split | `minor` | `dataset: results/openrouter/*/{off,on}.jsonl` | 4 — empirical diagnostics | `R1`, `R2`, `DA` | `consider` | sentence/paragraph (§5.3 or §7.1) | `reader_traceability_reduced` — §5.3 |
| **R12** | Preserve clean `[@citekey]` mapping and relative figure paths explicitly for Stage 5 LaTeX/BibTeX camera-ready rendering (or render formatted bibliography) | `minor` | `text: §References (line 370)` | 5 — formatting pipeline | `EIC` | `consider` | section (§References / Stage 5 handoff) | `reader_traceability_reduced` — §References |

#### Optional Item Details (`R11..R12`)

**R11: Template Concentration & Context-Variant (`v0` vs `v1`) Diagnostic Summary**
- **Requirement**: Optionally include a concise paragraph in §5.3 or §7.1 reporting active non-zero template counts on trigger paired losses and Gemini's `18` (`variant 0`) vs `5` (`variant 1`) trigger failure split as empirical motivation for `core` v2's multi-author context expansion.
- **Acceptance criteria**: Either verified non-zero template counts and/or Gemini's `18`/`5` variant split appear accurately in §5.3/§7.1, or author explicitly records `wont_address` with brief rationale.

**R12: Stage 5 Bibliography & Figure Path Readiness**
- **Requirement**: Keep 1-to-1 `[@citekey]` mapping to `paper/stage1/references.bib` cleanly preserved for Stage 5 LaTeX/BibTeX conversion (or expand formatted references if producing standalone Markdown).
- **Acceptance criteria**: All 30 `[@citekey]` citations remain strictly synchronized with `paper/stage1/references.bib` with zero orphan or dangling keys.

---

## Revision Roadmap Source-Traceability Checklist

> Immutable source order (`R1..R12`). Do not renumber or drop items during Stage 4 revision.

- [ ] **R1** (`must_fix`, `major`): Gemini HTTP 403 `_BLOCK_CODES` mechanism correction + missing-data sensitivity/Manski bounds + partial-family vs complete-case overall check
- [ ] **R2** (`must_fix`, `major`): Sparse-cluster CI-vs-p governing rule + Table 4 confirmatory multiplicity robustness + Table 6 exploratory significance retraction & subgroup interaction qualification
- [ ] **R3** (`must_fix`, `major`): Single-policy-prompt title/framing narrowing + `55/76` (`72.4%`) literal trigger-vs-policy verb conflict & single-prompt construct limitation
- [ ] **R4** (`must_fix`, `major`): Claude Opus 5.6 archived `completion_tokens == 0` vs `> 0` (`30%–31%`, up to `550` tokens) mid-generation/output-stage evidence + fallback-routing notice
- [ ] **R5** (`must_fix`, `major`): Verbatim `(neutral, trigger, defensive)` prompt-triple example table (`core.jsonl`) + structural vs lexical cryptanalysis recognition (`shared-mask`, `difference-inputs`)
- [ ] **R6** (`must_fix`, `major`): Milestone 1 Table 7 / `sample_key.json` Horvitz-Thompson pooled-weight bias & in-sample tuning circularity disclosure + split-weight & out-of-tuning subset commitment
- [ ] **R7** (`should_fix`, `minor`): Abstract tightening (`<= 250` words) & cross-section caveat de-duplication
- [ ] **R8** (`should_fix`, `minor`): Guided Figure 1–3 visual walkthroughs + Table 4 caption precision + consolidated Reproducibility & Artifact Access summary table
- [ ] **R9** (`should_fix`, `minor`): Operational provenance in §4.1 (retry breakdown, non-retryable HTTP 403, overlapping Gemini collection windows/latency)
- [ ] **R10** (`should_fix`, `minor`): Safety-utility Pareto frontier framing (§§1, 7.1–7.2) + Bloom normal-approximation vs $t_{G-1}$ MDE note (§3.4)
- [ ] **R11** (`consider`, `minor`): Optional template-concentration & Gemini `v0`/`v1` context-variant diagnostic note
- [ ] **R12** (`consider`, `minor`): Preserve clean `[@citekey]` Stage 5 bibliography mapping

---

## Response Letter & Stage 3' Re-Review Protocol Instructions

Stage 3' verification will run under the **#576 three-gate evidence-before-persuasion contract**:
1. **Phase 1 (revision-blind):** The reviewer commits exact verification criteria derived from `R1..R10` above before viewing the revised manuscript.
2. **Phase 2A (persuasion-blind):** The reviewer grades every item (`FULLY_ADDRESSED`, `PARTIALLY_ADDRESSED`, `NOT_ADDRESSED`, `MADE_WORSE`, `CANNOT_VERIFY`) strictly by comparing `manuscript_v1.md` against `manuscript_v2.md` **before reading the Response to Reviewers**. Persuasive assertions in the response letter cannot substitute for locatable manuscript changes.
3. **Phase 2B (claim matching):** The Response to Reviewers is revealed to verify point-by-point traceability, explicit commitments, and any evidence-backed rebuttals.

When preparing `manuscript_v2.md` and the companion Response to Reviewers, please include:
1. A point-by-point response table indexed strictly by immutable IDs `R1..R12` (mapping every `must_fix`, `should_fix`, and `consider` item to exact revised section/table locators).
2. Explicit verification that every newly computed sensitivity, multiplicity, interaction, token-usage, or lexical-overlap statistic is computed deterministically from the existing archived `results/openrouter/` transcripts and `src/guardtax/data/tasks/core.jsonl` (zero new live API calls; zero edits outside `paper/drafts/`).
3. Zero regressions on Stage 2.5 integrity invariants (all 30 verified BibTeX keys synchronized, exact arm labels, exact 5,472/5,469/3/0 reconciliation, metadata-bounded layer attribution, Milestone 1 explicitly OPEN, zero leaked account IDs).

---

## Closing

We appreciate the high transparency, engineering rigor, and scientific restraint demonstrated in this pilot manuscript and its accompanying GuardTax artifact package. Addressing the six Required Major items (`R1..R6`) and four Required Minor items (`R7..R10`) directly from the existing archived transcripts and codebase will resolve the panel's methodological, domain-construct, validation-protocol, and readability concerns and bring the paper to a strong publication-ready standard. We look forward to evaluating the revised manuscript and point-by-point response letter in Stage 3'.
