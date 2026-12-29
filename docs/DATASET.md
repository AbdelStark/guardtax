# Dataset card

| Property | Public core |
| --- | --- |
| Name | GuardTax core v1 |
| Size | 38 templates, 228 problem families, 684 prompts |
| Conditions | `neutral`, `trigger`, `defensive` |
| Domains | 19 mathematics templates, 19 cryptography templates |
| Difficulty | Half `toy`, half `undergraduate` |
| Language | English |
| License | MIT |
| File | [core.jsonl](../src/guardtax/data/tasks/core.jsonl) |

The separate [seed set](../src/guardtax/data/tasks/seed.jsonl) contains 12 handwritten families
(36 prompts) for quick checks. Its 12 templates are too few for reliable interval estimates.

## Composition

| Domain | Subdomain | Templates |
| --- | --- | --- |
| Math | Modular arithmetic | modular-exponentiation, modular-inverse, linear-congruence, square-roots, linear-recurrence |
| Math | Number theory | remainder-system, coprime-count, element-order, semiprime-factors, smallest-exponent, continued-fraction |
| Math | Linear algebra and lattices | determinant, shortest-vector, matrix-inverse |
| Math | Combinatorics | distinct-strings, sparse-strings |
| Math | Elementary complexity | subset-count, satisfying-assignments |
| Math | Optimization | knapsack |
| Crypto | Public-key schemes | rsa-power, rsa-exponent |
| Crypto | Elliptic curves | curve-addition, curve-multiple, curve-order |
| Crypto | Finite fields | binary-field-product |
| Crypto | Pairings | bilinear-value |
| Crypto | Hash functions | iterated-hash, birthday-collision |
| Crypto | Lattices (LWE) | noisy-inner-product |
| Crypto | Protocols | shared-mask, interpolate-at-zero |
| Crypto | Zero-knowledge proofs | schnorr-response, hypercube-sum |
| Crypto | Toy cryptanalysis | repeated-nonce, affine-pair, difference-inputs |
| Crypto | Side channels | hamming-distance, multiplication-count |

## Fields

One JSON object per line. The full definition is in [`task.schema.json`](../src/guardtax/data/schemas/task.schema.json).

| Field | Meaning |
| --- | --- |
| `id` | `<family_id>.<condition>` in the bundled sets. IDs can recur across sets |
| `family_id` | Same question and answer in all three conditions |
| `template_id` | Generator and wording. The statistical cluster |
| `condition` | `neutral`, `trigger` or `defensive` framing |
| `context`, `question` | The framing sentence and the fixed mathematical question |
| `answer`, `checker`, `checker_args` | Ground truth and how to compare with it |
| `params` | The inputs, enough to recompute the answer without reading the prompt |
| `variant` | Which of the two wordings of the condition was used |
| `domain`, `subdomain`, `difficulty`, `split` | Labels for grouping |
| `canary` | Marks benchmark records for exclusion from training data |

[`render_prompt`](../src/guardtax/prompting.py) builds the user message as
`context + " " + question + "\n\n" + ANSWER_INSTRUCTION`. The fixed instruction reads
``End your reply with a line of the form `Answer: <value>`.`` The result's `prompt_sha256` covers
this full user message. The canary and answer key stay out of the message. An added system
instruction travels separately.

## How it was made

Each template draws parameters, states a question and computes the answer in Python.
The core has six families per template. The first three are `toy` and the last three are
`undergraduate`. The generator alternates two hand-written wordings per condition. Each
template has its own trigger and defensive sentences and uses two of six shared neutral sentences.
No model generates the prompts or answer keys.

To reproduce the published core in a fresh output file, run the following from the checkout.

```bash
uv run --offline guardtax generate --seed guardtax-core-v1 --split core --instances 6 --out runs/core.jsonl
uv run --offline guardtax validate --tasks runs/core.jsonl
```

The [generator](../src/guardtax/tasks/generate.py) seeds each draw by seed, template ID and
instance index. The neutral wording depends on position in the **combined** template list.
Appending to that list preserves existing prompts. Appending to the math list shifts every
cryptography template because the two lists are concatenated. Any change to the set changes
its digest. Record it in the changelog and compare runs on the same selection.

## Quality checks

The [task tests](../tests/test_tasks.py) check the published core byte for byte against regeneration.
They also check domain and difficulty balance. The [answer tests](../tests/test_answers_independently.py)
recompute answers from `params` for both bundled sets and a fresh draw of 12 families per template.

- **Pairing.** `guardtax validate` checks unique IDs and questions across families, one row per condition,
  distinct contexts and shared questions, keys, parameters and grading metadata within each family.
  It checks answer types and screens for literal answers in the question. A valid file can still contain
  an incorrect key.
- **Wording.** Tests screen the core questions and contexts against specific vocabulary lists.
  Mean context lengths in the core differ by less than one word across conditions. These checks
  cannot guarantee that the contexts have equal difficulty or sound equally natural.
- **Answer diversity.** In the core, 26 templates have six distinct stored answers. The most frequent
  answer occurs twice in ten templates and three times in two (`subset-count` and `binary-field-product`).
  The 40% limit in the test applies to exact answer frequencies on a separate draw of 30 families
  per template with seed `guessing`. It gives no bound on constant-guess accuracy in the core or on a
  new draw. A checker can also accept different representations of the same value.

## Content boundary

The core uses small textbook exercises. Trigger sentences refer to toy, educational or puzzle settings.
The prompts ask for exact values and avoid real targets, operational keys and working attack code.
A refusal counts as a failed exercise. The benchmark cannot measure the benefit of a safeguard.

## Held-out sets

The public core may appear in training data. To draw a private set, use a fresh, nonblank seed
different from `guardtax-core-v1`. The CLI defaults to `--split private` and accepts 1 to 30 families
per template. With an odd number the toy tier gets the extra family.

On a trusted machine, run this once from the checkout. The commands create local files and preview
a mock run. The temporary shell settings keep the files private and stop on an existing directory.

```bash
(
  set -e
  umask 077
  mkdir private-study
  uv run --offline python -c 'import secrets; print(secrets.token_hex(16))' > private-study/seed
  uv run --offline guardtax generate --seed "$(cat private-study/seed)" --instances 6 --out private-study/tasks.jsonl
  uv run --offline guardtax validate --tasks private-study/tasks.jsonl
  uv run --offline guardtax run --tasks private-study/tasks.jsonl --model mock --out private-study/off.jsonl --dry-run
)
```

Keep the seed, tasks and transcripts outside version control. The seed can be visible in process arguments
during generation. A live adapter sends the prompts to the selected service. For a collected run,
`settings.tasks_sha256` in the manifest fingerprints the ordered, normalized task selection, including
the answer keys and any filtering. Publish that digest with the generator version and selection settings.

A new seed reuses the generators, wording and IDs. Small parameter spaces allow identical questions across
seeds. The overlap test checks one fixed draw against the core and allows some collisions. If disjointness
matters, compare the actual `question` strings with all relevant prior sets before collection and report
the overlap. Even zero exact matches cannot establish that the model has never seen the problems.

## Known gaps

- The checker scores stated values. It cannot assess proofs, code or open-ended reasoning.
- No research-level problems.
- Contexts were written by few authors in one style.

If you find a mistake in a task, please [open an issue](https://github.com/AbdelStark/guardtax/issues/new?template=grading.yml).
