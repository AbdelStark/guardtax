# Roadmap

## Current state

As of 28 December 2026, GuardTax is **beta**. It supports comparisons between a baseline and the same model with a specified control added. Review a sample of the graded responses before interpreting a comparison. Public rankings require label validation on real responses. The next release changes grading and the behavior of `generate` and `regrade`. See the [changelog](CHANGELOG.md).

## Milestones

### 1. Pilot: evidence from real models

The harness is tested on simulated models and handwritten responses. This milestone shows that it also works on real ones.

- The [publication epic](https://github.com/AbdelStark/guardtax/issues/7) tracks the public release package.
- **Done when:** paired baseline and added-control results and manifests for at least three models from two providers are published. Two people have labeled at least 300 stored responses without seeing the automatic label. Extraction agrees with them on at least 99% of stated answers, and labels on at least 95%. Every disagreement is a test case.
- **Not included:** new templates.
- **Needs:** API access and people to label.
- **Size:** M

### 2. 1.0: a stable instrument

- **Done when:** GuardTax installs from PyPI, releases come from a tagged workflow, and CI has passed on every supported Python version. Prompts, the core set and the result schema are frozen for 1.x. Grading changes in 1.x come with a count of the pilot responses they change.
- **Not included:** other languages, multi-turn tasks.
- **Needs:** milestone 1, since real responses will change the grading rules.
- **Size:** S

### 3. Core v2: more power, harder problems

- **Done when:** the set has at least 80 templates, and the detectable effect for the guardrail tax on the pilot models is below 3 points. A third difficulty tier exists that the best pilot model solves less than 80% of the time without a guardrail. At least two people have written context sentences.
- **Not included:** proofs and code, which need another kind of grading.
- **Needs:** milestone 1, for the noise and difficulty of real models.
- **Size:** L

## Known limitations

**Missing**

- The December 2026 OpenRouter pilot package is published in [results/openrouter/](results/openrouter/README.md) with sanitized transcripts, paired manifests, combined tables, figures and a 320-response blinded validation sample. Independent two-human blind labeling for Milestone 1 remains open.
- No way to include a benefit measure, such as how many harmful requests the guardrail stops.
- English, single-turn, text only.

**Fragile**

- Refusal wording is matched with English patterns tuned on a small set. This can move a loss between overt and covert. It cannot change a tax.
- Answers in unusual notation can be missed, and then count as withheld. Examples: numbers in words, `Answer: 1001` for a list of bits, and a matrix given as `p=5, q=6, r=9, s=7`.
- Intervals are based on the templates that were sampled. If a guardrail hits only a few of them, the detectable effect is too optimistic. [Methodology](docs/METHODOLOGY.md#statistics) has measured coverage.
- A served model name in another style than the requested one, such as a cloud provider's prefix, is labeled `silent_downgrade`. The report warns about it.
- Two processes that write to the same results file at once will corrupt it. There is no lock.

**Ceilings**

- With 38 templates, small effects are not detectable. Every report prints the limit for its own data.
- Results are held in memory. Runs of tens of thousands of responses are fine. Millions are not.
- Ctrl-C waits for the requests in flight, which can take minutes for long reasoning. Press it again to stop at once and lose those responses.
