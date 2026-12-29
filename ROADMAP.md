# Roadmap

## Current state

As of **29 December 2026**, GuardTax is **beta**. It supports supervised paired evaluation and offline replay.
It cannot yet support validated rankings or safety certification. The 25 public runs contain 17,100 responses.
The [corrections](docs/ERRATA.md) qualify the original paper. Automated replay checks consistency.
Independent human agreement remains unknown. Review [incompatible changes](CHANGELOG.md#unreleased) before upgrading.

## Milestones

### 1. Pilot: evidence from real models

**Outcome.** Researchers can judge whether the automatic extraction and behavior labels agree with blind reviewers.
The [publication epic](https://github.com/AbdelStark/guardtax/issues/7) tracks the release package. The collection
target of three models across two providers is met. Four models have paired pilot runs.

**Exit criteria.** Freeze the rubric and estimators. Have two independent people blind to automatic grades label
at least 300 pilot responses each. Complete all 320 in the [pilot design](results/openrouter/validation/README.md)
to preserve the weights. Adjudicate discrepancies before unblinding. Report inter-rater agreement, raw and weighted
automatic agreement, false extractions, uncertainty, denominators and sensitivity to tuned cases. The targets are
at least **99%** agreement on stated answers and **95%** on behavior. Explain disagreements between estimators.
Turn each discrepancy into a regression case. Record every post-review grade change on a separate replay.
Do not declare success by retuning and rescoring the same sample.

**Scope and dependencies.** A coordinator needs the frozen archive, rubric, two independent reviewers and a way to
resolve disputes. Use the [separate deployed protocol](results/deployed/validation/README.md) for claims about
Study 1. Never pool its 463 cases with the pilot to meet a threshold. Defer new templates. **Size M** for the pilot.

### 2. A stable 1.0 release

**Outcome.** Operators can install a versioned package, reproduce a reference evaluation and roll back safely.

**Exit criteria.** Pass Milestone 1 and resolve its grading issues. Freeze the 1.x prompts, core set, result schema
and documented interfaces. Pass the clean supported Python matrix and the complete archive, browser and PDF checks.
Publish a tagged release through a tested workflow with matching wheel and source hashes. Verify a clean install from
PyPI and rehearse rollback. Publish changed-grade counts for any 1.x grader update.

**Scope and dependencies.** Requires a reviewed compatibility policy, approved registry ownership and publishing
credentials, two reviewed builds and the prior artifacts. Keep other languages and multi-turn tasks separate.
**Size M**.

### 3. Core v2 with better sensitivity

**Outcome.** Researchers can detect smaller changes on a more varied set without losing comparability with v1.

**Exit criteria.** Add a separately versioned set of at least 80 templates with independent oracle tests and context
sentences from at least two authors. Show a nondegenerate detectable effect below three percentage points on the
predeclared pilot contrasts. Add a higher difficulty tier with under 80% baseline accuracy for the strongest pilot
model. Report coverage simulations, exclusions and held-out checks. Retain the v1 generator and original records.

**Scope and dependencies.** Use Milestone 1 findings, a prespecified design, authorized evaluation capacity and a
stable version boundary. Stay within the [dataset scope](docs/DATASET.md#content-boundary). Defer proofs, code and
other outputs that require new grading methods. **Size L**.

## Known limitations

| Severity | Limit | What to do today |
| --- | --- | --- |
| Blocks validated rankings | Independent human grades are missing. Some release examples informed grader tuning. | Complete Milestone 1 and show sensitivity analyses. Confirm changes on fresh cases. |
| Blocks safety or causal claims | GuardTax measures capability cost only. Host, version, prompt and time can change together. | Evaluate protective benefit separately. Describe observed differences and record every known route. |
| Degrades validity | The public English, single-turn core can be memorized. Private draws can overlap public tasks. | Freeze held-out sets in advance and check overlap by question and family. |
| Degrades validity | Unusual notation can hide answers. English refusal patterns can move the overt/covert split. | Review transcripts and their exclusions. Compare both arms after regrading. |
| Degrades precision | With 38 templates, sparse effects and subgroup intervals can be unreliable. | Inspect cluster counts, missingness and detectable effects. A flat bootstrap does not imply equivalence. |
| Degrades comparability | A served name can change format, provider metadata can be absent, and routing can change. | Check substitutions manually. Retain the serving window and requested and reported identifiers. |
| Operational limit | Reports hold results in memory. Large runs and long replies consume disk and RAM. | Estimate resource use from a trial. Use a local disk and back up the pair. |
| Operational limit | Lost replies can be billed twice. Advisory locks do not coordinate hostile writers or a cluster. | Use one trusted writer and preview recovery. Follow the [runbook](docs/OPERATIONS.md). |
| Release limit | The paper is frozen with known errors. PyPI release automation is pending. | Cite the corrections and use the locked checkout. Follow [release checks](CONTRIBUTING.md#maintainer-release-procedure). |

See the [quality audit](docs/QUALITY_AUDIT.md) for evidence, owners and release gates.
