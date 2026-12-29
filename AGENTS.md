# Working on GuardTax

`CLAUDE.md` includes this file. Keep it short and true. Update it when behavior changes.

GuardTax is a beta Python CLI for researchers measuring how much math and cryptography capability an added guardrail costs. A plausible wrong result is worse than a crash.

## Setup and checks

Use Python 3.11.5+ and uv (CI uses 0.14.0). Pydantic is the only direct runtime dependency. The optional adapters use Anthropic and Inspect. Hatchling builds distributions. Bash drives the optional launcher. The static site uses HTML, CSS and JavaScript. Python generates its data and markup. See [Contributing](CONTRIBUTING.md#checks) for Playwright, Node and the paper checks.

```bash
uv sync --locked
uv run --offline ruff format --check .
uv run --offline ruff check .
uv run --offline mypy
uv run --offline pytest
uv run --offline guardtax run --model mock --out runs/off.jsonl --dry-run
uv sync --locked --group integrations
uv run --offline --no-sync mypy src tests scripts/*.py paper/integrity/verify_unified_paper.py
uv run --offline --no-sync pytest --cov
uv build
```

Tests use pytest, Hypothesis and independent SymPy checks. The integration job enforces 97% combined line and branch coverage plus layer floors. Tests must run offline. Use the scripted loopback transport in `tests/test_models.py`. The uv offline flag alone does **not** prevent a live adapter from sending requests.

## Map and constraints

`cli` validates the plan. `tasks` → `runner` (+ `models`, `guardrails`) → `grading` (`extract` → `checkers` → `taxonomy`) → JSONL and `manifest` → `metrics` + `stats` → `report`. [Module map](docs/EXTENDING.md) and [operating guide](docs/OPERATIONS.md).

- Never evaluate model output or use it as a command, template or path. An earlier implementation allowed code execution. Keep scans linear. Add repeated shapes to `LOOPS` in `tests/test_extract.py`.
- Prefer `None` to a guessed answer. A checkable answer beats refusal wording. Refusal wording alone can move losses between overt and covert, never change pass rates or total tax.
- Errors are not refusals. A failed classifier is an error. Check for provider errors even on HTTP 200 and partial replies.
- Never put credentials, account identifiers or full URLs in diagnostics. Results may be published. Keep operator files, private tasks and seeds outside Git.
- Record every change to question or context wording, `ANSWER_INSTRUCTION`, core seed, extraction or labels in [Unreleased](CHANGELOG.md#unreleased). Never hand-edit `data/tasks/core.jsonl` or `data/schemas/*.json`. Use the [generators](docs/EXTENDING.md).
- Preserve order in the **combined** template tuple. Appending to the math tuple shifts later crypto contexts. Each oracle in `tests/test_answers_independently.py` must differ from its generator.
- The independent unit is the template. Missing contrasts are null. A null `mde` means no variation, never certainty. Do not display a zero-width interval.
- Every `RunSettings` change, including the version, blocks resume. Preserve the original tasks, responses and manifests. Never edit release inputs to make verification pass.
- Edit [site markup and data](scripts/build_site.py) or [browser assets](scripts/site/), then run `python3 scripts/build_site.py`. Commit the regenerated `site/` with the sources. Test with the [offline browser checks](CONTRIBUTING.md#verify-published-evidence-and-browser-behavior).

Use two spaces, 120 columns, full type hints, strict mypy and Ruff. Prefer verbs for functions and descriptive nouns for data. Explain the reason for non-obvious choices. Give operator mistakes an actionable `ValueError` (CLI exit 2). Store request failures as `error` rows (exit 1). Reproduce bugs in tests first. Use imperative commit subjects and record user-visible changes in the changelog.

## State

The [deployed](results/deployed/README.md) and [pilot](results/openrouter/README.md) archives support offline replay. See the [frozen paper](paper/final/README.md), [corrections](docs/ERRATA.md) and [site](site/). Independent two-human label validation is still open. See [Roadmap](ROADMAP.md).
