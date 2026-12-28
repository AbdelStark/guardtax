# Roadmap

## Current state

As of 28 December 2026, GuardTax is **beta**. It is suitable for comparing one model with a guardrail off and on, if you read a sample of the graded responses yourself. It is not yet suitable for public rankings, because its labels have not been validated on a large sample of real responses. The next release changes grading and the behavior of `generate` and `regrade`; see the [changelog](CHANGELOG.md).

## Milestones

### 1. Pilot: evidence from real models

The harness is tested on simulated models and handwritten responses. This milestone shows that it also works on real ones.

- **Done when:** results and manifests for at least three models from two providers, guardrail off and on, are published. Two people have labeled at least 300 stored responses without seeing the automatic label. Extraction agrees with them on at least 99% of stated answers, and labels on at least 95%. Every disagreement is a test case.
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

- No results from real models.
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
