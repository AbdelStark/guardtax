# Study 1 human validation

**Independent human ratings are pending.** This protocol covers 11,628 archived responses from 17 deployed runs. The [paired pilot](../../openrouter/validation/README.md) has its own sample. Keep the two analyses separate.

## Coordinator instructions

Use an installed checkout from the repository root. Keep the generated files private. The commands below use the ignored `runs/` directory. They read the archives without changing them or contacting a provider.

```bash
uv run --offline python scripts/prepare_validation.py --study deployed check
uv run --offline python scripts/prepare_validation.py --study deployed prepare runs/deployed-validation
```

Record the revision and freeze the [shared rubric](../../openrouter/validation/RUBRIC.md) before recruitment. Choose two independent people who have not seen the grades or participated in grader tuning. Give each **only their own** `rater-a/` or `rater-b/` folder. Each returns a complete `labels.jsonl` in the original order. Place each file in its own packet. Keep the original responses and rubric.

```bash
uv run --offline python scripts/prepare_validation.py --study deployed adjudicate runs/deployed-validation
```

Resolve each dispute in the separate `adjudication/` packet before unblinding. Use a third blind reviewer if necessary. Record each decision with a reason in `adjudication/labels.jsonl`. Leave it empty only when there are no disputes. Preserve both submissions and the review file. If either submission changes, repeat the process in a fresh directory.

```bash
uv run --offline python scripts/prepare_validation.py --study deployed score runs/deployed-validation > runs/deployed-validation/report.json
```

Save the report, revision, rubric, hashes, anonymous ratings and adjudication notes. The script checks IDs, typed answers, internal label consistency and changes to either submission. It cannot certify independence or blinding. Omit personal details from notes and review everything before publication.

Use regular UTF-8 files of at most 8 MiB per submission. Keep the assigned order. The script rejects swapped
orders and symbolic links. The report's `input_sha256` records the two submissions, final decision file and rubric.
Preserve the first report before any further analysis.

## Selection

The [script](../../../scripts/prepare_validation.py) verifies the archived file list in [config.json](../config.json), its source digests, the bundled task digest and the match between each prompt and its transcript. It separates the 15 [previously corrected cases](adjudicated_defects.json) before forming strata by **run, framing and stored outcome**. All 17 runs contribute each of the three framings.

| Outcome after separating tuned cases | Stored | Cap per nonempty stratum | Selected | Census cases |
| --- | ---: | ---: | ---: | ---: |
| Pass | 10,590 | 6 | 306 | 0 |
| Wrong answer | 125 | 5 | 63 | 18 |
| Filter block | 153 | 3 | 36 | 6 |
| Refusal | 729 | 3 | 27 | 0 |
| Withheld | 14 | All | 14 | 14 |
| Truncated | 2 | All | 2 | 2 |
| Previously corrected | 15 | All | 15 | 15 forced |
| **Total** | **11,628** | | **463** | **40 census + 15 forced** |

Within each stratum, rank the UTF-8 bytes of `guardtax-deployed-validation-v1/<run slug>/<task ID>` by ascending SHA-256 digest. Take the lowest ranks up to the cap, without replacement. This makes selection repeatable across input orders. The 408 draws in partially sampled strata each receive weight `N / n` within their stratum. Census rows and forced cases have weight 1. Weights sum exactly to 11,628.

The quotas oversample uncommon outcomes while limiting the workload to 463 ratings per person. The two corrected extractions bring the automatic stated-answer count to 371. The human denominator will depend on the ratings. This design does not establish a precision guarantee or adequate agreement for any particular run.

## Masking and reporting

Stratification requires the stored outcomes. Preparation and blind review expose neither grades nor expected answers, task IDs, run names, framing labels or weights in the packets. Each reviewer sees the same cases in a different order with new IDs. The packets retain the prompts, ordinary responses, answer types and transport flags. They replace 33 branded notices with a placeholder and omit all raw block and error reasons. Three sampled blocks have empty text. Wording, transport patterns and the public archive could still identify the source. Ask reviewers to disclose prior exposure or accidental unblinding.

Follow the [shared metric definitions](../../openrouter/validation/README.md#reading-the-report) with these denominators.

- `inter_rater` uses all 463 original pairs for behavior and the union of stated answers for extraction. The Clopper–Pearson interval is a raw binomial reference. It ignores stratification and shared templates.
- `automatic_vs_adjudicated.all` covers 463 cases representing 11,628 stored responses. `behavior_scored` excludes both truncations, leaving 461 cases representing 11,626 responses.
- `excluding_tuned` removes the 15 forced corrections. Its 448 cases represent 11,613 responses. This sensitivity analysis retains all 40 census cases.
- `weighted.sampling_95` gives [conservative bounds](../../../docs/METHODOLOGY.md#uncertainty-in-weighted-agreement) for each fixed archive ratio. Interpret them under the stated assumptions about seeded ranks and fixed labels. Agreement targets apply to point estimates.

Report raw and weighted rates, every denominator, false extractions and all disagreements. Compare the stated-answer and behavior rates with the roadmap targets of 99% and 95%. Review each discrepancy, add a regression case and document the impact of any correction on a separate regrade. Preserve the originals. No result here establishes the pilot milestone or validates a ranking by itself.
