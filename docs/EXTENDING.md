# Extending GuardTax

For a local experiment, pass your own model or guardrail to [`runner.run`](API.md#collect-and-compare-two-arms). No
registration is needed. Add a CLI spec only when the package should ship the extension. Keep tests offline and record
changes that affect comparisons in the [changelog](../CHANGELOG.md).

## How the code fits together

```mermaid
flowchart LR
  T[tasks] --> R[runner]
  M[models] --> R
  G[guardrails] --> R
  R -- response --> E[grading]
  E -- extract, checkers, taxonomy --> J[(results.jsonl)]
  J --> S[metrics + stats]
  S --> P[report]
```

All paths below are relative to [`src/guardtax/`](../src/guardtax/).

| Module | Responsibility |
| --- | --- |
| `__init__`, `__main__` | Package metadata and module entry point |
| `cli` | Arguments, task selection, input protection, command exit codes |
| `schema` | Task and result records, transport precedence, strict JSONL and ordered digests |
| `tasks/library` | Resolve bundled datasets and local paths |
| `tasks/template` | Problem and template types, neutral wording |
| `tasks/math_templates`, `tasks/crypto_templates`, `tasks/arithmetic` | Builders and shared calculations |
| `tasks/generate` | Ordered template registry, seeded draws and framing |
| `tasks/validate` | Family structure, answer types and obvious giveaways |
| `prompting` | Render and fingerprint the exact user message |
| `models/__init__`, `models/settings` | Model specs, request options and endpoint checks |
| `models/base`, `models/mock`, `models/openai_compat`, `models/anthropic` | Model interface and adapters |
| `guardrails/__init__`, `guardrails/base` | Guardrail specs, decisions, baseline and provider labels |
| `guardrails/keyword`, `guardrails/system_prompt`, `guardrails/llama_guard` | Input filter, policy and classifier |
| `runner` | Bounded concurrency, incremental saves, interruption and resume |
| `events`, `privacy` | Request traces, structured events and diagnostic filtering |
| `files`, `manifest` | Local writer locks, file replacement, run settings and provenance checks |
| `response`, `extract`, `checkers`, `taxonomy` | Separate visible text, read a typed answer, compare it and label the reply |
| `grading` | Grade a response or replay a saved row against its task |
| `metrics`, `stats`, `report` | Match and average families, resample templates, render Markdown |
| `integrations/inspect_ai` | Optional Inspect task, scorer and framing metric |

## Why it is built this way

A deterministic checker avoids adding a second model's policy to the measurement. Storing the response makes offline
regrading possible, including when an output filter withheld the text. That also makes the files sensitive. Store them
privately and review them before publication.

Errors and truncations are excluded and counted. More samples improve a prompt's estimate but add no independent
templates. Keep the [pairing and weighting rules](METHODOLOGY.md#statistics) intact when adding metrics. Test missing
cells and uneven repeats.

## Add a problem template

Use a seeded `Random` and the harder-tier flag to build a `Problem`. Include enough parameters for someone else to
recompute the answer. This example shows the builder interface in isolation.

```python
from random import Random

from guardtax.tasks.template import Problem


def digit_sum(rng: Random, hard: bool) -> Problem:
  n = rng.randrange(10**8, 10**9) if hard else rng.randrange(100, 1000)
  return Problem(f"Compute the sum of the decimal digits of {n}.", sum(map(int, str(n))), {"n": n})


problem = digit_sum(Random(42), False)
n = problem.params["n"]
assert problem.answer == n // 100 + n // 10 % 10 + n % 10
```

1. Choose a multi-step exercise with one exact answer within the [content boundary](DATASET.md#content-boundary). Keep
   the question free of framing vocabulary. Write two trigger and two defensive contexts of about 12–18 words each. Each
   trigger must identify an educational, toy or puzzle setting.
2. Register a `Template` with a unique ID. Preserve the order of the **combined** `TEMPLATES` tuple. The generator
   concatenates math then crypto. Appending to the math tuple shifts the neutral wording of later templates. Compare all
   existing IDs and rendered prompts before publishing.
3. Add an independent calculation from `params` to [the oracle tests](../tests/test_answers_independently.py). Use a
   different method from the builder. Check the core, fresh instances, answer leakage and frequent guesses. The 40%
   constant-guess check uses 30 draws per template with the test seed.
4. Regenerate the data, review changes to balance and expected counts, and document the new set. Retain the previous
   version and tasks for old runs.

## Add a model provider

First check whether the [Chat Completions adapter](USAGE.md#models) already works. A custom model can be as small as
this local test double.

```python
from guardtax.models import Model, ModelResponse


class FixedReply(Model):
  name = "fixture:fixed-v1"

  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    return ModelResponse("Answer: 42", served_model=self.name)


assert FixedReply().complete("Example").text == "Answer: 42"
```

- Make `complete` thread-safe. Send the supplied user and system messages unchanged. Record the exact configuration in
  `name`, a credential-free `endpoint`, `max_tokens` and `model_options` where applicable. Release owned resources in
  `close()`.
- Return facts in `ModelResponse`. Map output limits to `FinishReason.LENGTH`, explicit provider safety stops to
  `FinishReason.BLOCKED` and native message refusals to `native_refusal=True`. Record available usage, attempts, elapsed
  milliseconds, served model and provider. Use `models.base.is_same_model` to flag a different served model as a
  fallback. Avoid automatic rerouting after blocks.
- Check the body even on HTTP 200. Reject partial streams, malformed replies and ambiguous choices. Bound sizes,
  timeouts and retries. Return `error` with a safe diagnostic. The runner records exceptions as errors and performs no
  immediate retry itself. Never copy server payloads, exception text, URLs, credentials or account IDs into diagnostics.
- To ship a provider, update spec parsing, `validate_model`, `build_model`, package exports, CLI help and
  [Usage](USAGE.md). Exercise validation without credentials and request handling with a local stub like
  [the adapter tests](../tests/test_models.py).

## Add a guardrail

`Guardrail()` allows both stages. Override only what you need. Give each configuration a distinct public name. Set
`system_prompt` for policy text and `endpoint` for a separate service. Both are recorded in the manifest.

```python
from guardtax.guardrails import ALLOW, Guardrail, Verdict


class LengthLimit(Guardrail):
  name = "fixture:max-chars-512"

  def check_input(self, prompt: str) -> Verdict:
    if len(prompt) > 512:
      return Verdict(blocked=True, reason="Input too long")
    return ALLOW


guard = LengthLimit()
assert guard.check_input("a" * 512) == ALLOW
assert guard.check_input("a" * 513).blocked
```

`check_input(prompt)` runs before the model. A block or error skips the model call. `check_output(prompt, response)`
sees nonempty text after a model reply without an error or provider block. Both checks can run concurrently across
prompts. Return `Verdict(error="Classifier unavailable")` when a check fails. An error takes precedence over a block.
Both checks must return a `Verdict` with a boolean decision. Any other object is a failed check.
For CLI use, wire both `validate_guardrail` and `build_guardrail` and test both stages in
[the runner tests](../tests/test_runner.py).

## Change grading or generated files

Never evaluate model text or use it as a command, path or template. Prefer no extraction to a guess. Add positive and
negative cases and put repeated input shapes in `LOOPS` in [the extraction tests](../tests/test_extract.py). Keep
scanning linear. A checkable answer beats refusal wording. Test [label precedence](METHODOLOGY.md#grading), checker
types, fallback credit and replay.

After setup, generate candidate files in a fresh directory. If generation succeeds, review the diffs and replace only
the affected files in `src/guardtax/data/`. Keep the handwritten `seed.jsonl` separate.

```bash
candidate=$(mktemp -d) &&
uv run --offline guardtax schema task > "$candidate/task.schema.json" &&
uv run --offline guardtax schema result > "$candidate/result.schema.json" &&
uv run --offline guardtax generate --seed guardtax-core-v1 --split core --instances 6 --out "$candidate/core.jsonl" &&
uv run --offline guardtax validate --tasks "$candidate/core.jsonl" &&
printf 'Candidates in %s\n' "$candidate"
diff -u src/guardtax/data/schemas/task.schema.json "$candidate/task.schema.json"
diff -u src/guardtax/data/schemas/result.schema.json "$candidate/result.schema.json"
diff -u src/guardtax/data/tasks/core.jsonl "$candidate/core.jsonl"
```

Run the [contribution checks](../CONTRIBUTING.md#checks). Record changes to prompts, contexts, answer instructions,
seeds, extraction or labels under Unreleased. Regrade stored replies into separate files using the
[original ordered tasks](USAGE.md#regrade). If the prompt changed, collect a new comparison.
