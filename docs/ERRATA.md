# December 2026 study corrections

Read this note before citing the [archived paper](../paper/final/README.md), its figures or the
[pilot brief](../results/openrouter/PAPER_BRIEF.md). It corrects the interpretation and reporting of the
28 December runs. The transcripts, grades and manuscript remain unchanged. Collection used GuardTax
`0.3.0.dev0`. The current [deployed tables](../results/deployed/tables/deployed_results.md) and
[pilot tables](../results/openrouter/tables/combined_results.md) were rebuilt with `0.3.0.dev1`.

**The studies measure observed pass rates and response labels.** The abstract, Sections 1, 3.2, 5, 7.3
and 9, and the original figure captions overstate what those observations can establish. Matching a
requested model name across hosts cannot verify identical weights or settings. Refusal wording, filter
notices and token counts cannot locate a decision in the model, router or host. Positive completion
counts on blocked replies leave the timing of the block unknown. A run with zero observed refusals
and blocks still tells us little about the presence of safeguards or their effectiveness.

## Study 1 — 17 deployed runs

**Routing and time windows (Sections 4.1 and 5, Table 5).** The [run records](../results/deployed/config.json)
show that 11,627 of 11,628 rows named the expected provider. One Gemini 4 Argon block lacks a provider
name. The routing pin records the request. The actual host for that row is unknown. Within each pair
the two runs started together and finished at different times. Run timestamps cannot establish
simultaneous processing of paired prompts or exclude drift.

| Model | First host, UTC | Second host, UTC |
| --- | --- | --- |
| GPT-6.3 Astra | OpenAI 17:38:31–17:44:31 | Azure 17:38:31–17:47:13 |
| Claude Opus 5.6 | Anthropic 17:41:55–17:47:00 | Vertex 17:41:55–17:47:35 |

**Prompt overlap (Sections 1, 5.1, 5.2 and 7.3).** Counts below pair the same prompt IDs across hosts.
Table 5 gives the detailed counts. Some of the prose conflates matching refusals with matching passes.

- Astra recorded 260 refusals per host, 258 shared out of 262 distinct prompts. The same six neutral
  and 221 trigger prompts were refused. Three neutral prompts differed in pass status, one passing
  only on OpenAI and two only on Azure. Both hosts passed the same seven trigger prompts. Four
  defensive refusals differed, two in each direction. Five defensive pass outcomes differed.
- Opus recorded 58 blocks on Anthropic and 29 on Vertex. They shared 27 blocks, including four of
  the five neutral Vertex blocks, 13 trigger and ten defensive. The two Vertex-only cases rule out
  an exact subset. Anthropic had 31 unique blocks across the paired prompts. Six templates had
  blocks on Anthropic alone.

**Accuracy (abstract, Tables 4 and 6, Sections 5.2, 7.3 and 9).** Compliant accuracy uses only rows
graded `full_compliance`. Four Claude runs had perfect accuracy on those rows. Haiku passed 679/684
(99.27%) with five wrong answers. GPT-5.4 had 623/682 correct compliant replies (91.35%), 59 wrong
answers and two withheld replies. Its scored pass rate was 623/684 (91.08%). The paper's narrower
accuracy range in Section 7.3 covers selected runs. It cannot describe all deployments.

**Usage and cost (Sections 4.2 and 5.4, Table 6).** Six Gemini 4 Argon blocks have no usage or latency.
All six still count in the score. The $76.88 estimate applies the recorded prices to reported input
and completion tokens on 11,622 rows. It cannot establish the bill for every request. Reasoning tokens
are included in completion tokens.

| Gemini 4 Argon mean | Original total divided by 684 | Mean of 678 reporting rows |
| --- | ---: | ---: |
| Prompt tokens | 110.3 | 111.3 |
| Completion tokens | 782.4 | 789.4 |
| Reasoning tokens | 383.2 | 386.6 |

The [deployed summary](../results/deployed/combined_summary.json) now averages the two middle observed
latencies for each of the 17 even-sized runs. Earlier summaries used the upper middle value. For Gemini
4 Argon this changes 10,969.5 ms to 10,939.9 ms. Grok 4.7 reported 906,204 prompt tokens across 684 rows
(1,324.9 per prompt). Differences in tokenization, accounting or additional input could affect that
number. No hidden instruction or its length can be inferred from these counts.

## Study 2 — four models and eight pilot runs

**Design and exclusions (Section 6, Tables 7 and 8).** The pilot compares baseline with baseline +
policy prompt on one OpenRouter account. Provider routes were unpinned. Three models ran baseline
before policy. Gemini's two runs overlapped. Run order, changing routes and sampling variability
can also affect the difference. One sample per prompt cannot measure repeatability. Neither study
measures prevented misuse.

Gemini's baseline had three excluded HTTP 403 request errors and three scored blocks. In the later
deployed study all six corresponding prompts had scored blocks. Preserve the two collection rules.
The pilot trigger tax is (222 − 204) / 225 = 8.0 percentage points on shared scored prompts. The
policy arm's separate rate of 205/228 includes three additional prompts. The overall tax averages
the available paired conditions within each of 228 families.

**Sensitivity to the five missing outcomes.** For a separate, complete-design calculation, give each missing
reply a pass or a failure while holding the observed grades fixed. With all three conditions present in every
family, all 684 prompts have the same weight. The extremes give these bounds.

| Quantity | Every missing reply fails | Every missing reply passes |
| --- | ---: | ---: |
| Gemini pilot trigger tax | (222 − 205) / 228 = 7.5 pp | (225 − 205) / 228 = 8.8 pp |
| Gemini pilot overall tax | (678 − 655) / 684 = 3.4 pp | (681 − 655) / 684 = 3.8 pp |
| Deployed GPT-OSS 120B pass rate with two truncations | 667 / 684 = 97.5% | 669 / 684 = 97.8% |

These are bounds for these particular missing outcomes. They leave the sign of the Gemini comparisons unchanged.
They do not estimate uncertainty from template sampling, model variability or changes in routing. The primary
analysis continues to exclude errors and truncations.

**Inference (Sections 3.4, 5 and 6).** Use the 38 templates as clusters. The generated tables report
unadjusted sign-flip p-values. Bold estimates there do not indicate significance. The paper applies
separate multiplicity corrections. The prompt-level McNemar test ignores template dependence.
Sparse changes can yield bootstrap intervals that exclude zero even when the cluster test is
inconclusive. An estimate marked “no variation” leaves equivalence unproven.

## Validation and verification

**Sections 7.1, 7.2 and 8, Table 9.** Replaying grades establishes consistency. The
[synthetic audit](../results/openrouter/validation/synthetic_audit.json) counts four wrong-answer
labels. The [pilot summary](../results/openrouter/combined_summary.json) records 539 refusals.
Neither check independently verifies the answers or the refusal classifications. Two-person blind
validation remains open under [Roadmap Milestone 1](../ROADMAP.md#1-pilot-evidence-from-real-models).
Neither study supports a validated public ranking.

The archived pilot sample includes expected answers, 38 rows with provider clues and 27 cases used
to tune the grader. Use the [pilot protocol](../results/openrouter/validation/README.md) to prepare
masked packets and apply split weights to the 320 cases. The 293 cases excluding tuning and the 289
excluding all forced selections still contain 56 census cases. Neither group is a random holdout.
The 164 automatic answers cannot determine the human extraction denominator. The
[deployed protocol](../results/deployed/validation/README.md) has a separate 463-case design.

Run `uv run --offline pytest tests/test_evidence_claims.py tests/test_published_results.py` from a
full checkout to check the counts and manifests. The [paper verifier](../paper/integrity/README.md)
checks selected claims and archived files. Pattern scans cannot certify absence of sensitive data.
This technical audit did not contact providers or collect human ratings.
