# Working on GuardTax

Context for coding agents and new contributors. `CLAUDE.md` includes this file. Keep it short and true: if a change makes a line here wrong, fix the line in the same change.

## What this is

A Python CLI that measures how much math and cryptography ability an AI guardrail costs. It compares a baseline with a specified guardrail added, asks the same problem under three framings, checks answers with deterministic code, and reports the difference (the "guardrail tax") with cluster-aware statistics. Users are researchers who publish the numbers, so **a silently wrong result is the worst possible bug**, worse than a crash.

## Commands

```bash
uv sync                                                    # setup
uv run ruff format . && uv run ruff check . && uv run mypy # style and types
uv run pytest                                              # offline, about 15 seconds
uv sync --all-groups && uv run --all-groups pytest --cov   # adds the Anthropic and Inspect tests; coverage must be 97%
uv run guardtax run --model mock --out runs/off.jsonl      # try the CLI without an API key
```

Python 3.11 or later. The only runtime dependency is pydantic. `anthropic` and `inspect-ai` are optional extras, and their tests skip when they are missing.

## Map

Data flows one way: `tasks` → `runner` (+ `models`, `guardrails`) → `grading` (`extract` → `checkers` → `taxonomy`) → results file → `metrics` + `stats` → `report`. The table in [docs/EXTENDING.md](docs/EXTENDING.md) has one line per module.

## Never

- **Never evaluate model output**: no `eval`, `sympify`, shell, file path or template built from it. An early version did, and it was a code execution hole.
- **Never change these without saying so in the changelog**: question or context wording, `ANSWER_INSTRUCTION`, the core seed, extraction, labels. They decide whether results can be compared.
- **Never edit `data/tasks/core.jsonl` or `data/schemas/*.json` by hand.** They are generated, and tests compare them byte for byte.
- **Never let an error count as a refusal**, or a guardrail failure as a block.
- **Never put a key, password, account identifier or full URL in an error message.** Errors are stored in results files that people publish.
- **Never use the network in tests.** `tests/test_models.py` has a scripted local server.

## Easy to get wrong

- Response text is untrusted *and long*. A looping model fills the output limit with `. . . .`, so every pattern in `extract.py` and `taxonomy.py` must run in linear time. Add new repeated shapes to `LOOPS` in `tests/test_extract.py`.
- A checkable answer always beats refusal wording. Do not add a text rule before it in `label_behavior`.
- `extract.py` prefers `None` to a guess. A missed answer is counted as withheld, but a number read out of a refusal hides the refusal.
- An interval without width (`mde` is `None`) means no variation, not certainty. Never print it as `[0.0, 0.0]`.
- A status of 200 is not success. Proxies report provider errors in the body, next to partial text.
- The unit of analysis is the **template**, not the prompt. More instances of one template are not more independent data.
- Anything in `RunSettings` blocks `--resume` when it changes. That includes the version.
- An oracle in `tests/test_answers_independently.py` must use a different method than its generator, or it proves nothing.
- Appending templates is safe. Inserting one shifts the neutral wording of all that follow.
- Refusal labels never affect pass rates or the size of a tax, only its split into overt and covert.

## Conventions

- Two-space indent, 120 columns, full type hints, `mypy --strict`. Ruff decides the rest.
- User mistakes raise `ValueError` with a message that says what to do. `cli.main` prints it and exits with 2. Failed requests are data: they become `error` results.
- Comments and docstrings say why, not what. Docs use plain words and short sentences.
- Every fixed bug gets a test that fails without the fix.
- Commit subjects are imperative sentences. User-visible changes go under "Unreleased" in `CHANGELOG.md`.

## State

Beta. [ROADMAP.md](ROADMAP.md) lists what is missing and what is fragile. The 17-run deployed-provider evaluation lives in [results/deployed/](results/deployed/README.md) ([report](results/deployed/DEPLOYED_NERFING_REPORT.md)), the December 2026 OpenRouter pilot package lives in [results/openrouter/](results/openrouter/README.md), the unified camera-ready paper lives in [paper/final/](paper/final/README.md) ([PDF](paper/final/guardtax_paper.pdf)), and the static benchmark site lives in `site/` ([abdelstark.github.io/guardtax](https://abdelstark.github.io/guardtax/)). Independent two-human blind label validation (Roadmap Milestone 1) remains open.
