# GuardTax

GuardTax measures how much AI model guardrails **nerf** math and cryptography capability.

It is built for paired, checkable comparisons: the same underlying problem under neutral, trigger-framed, and defensive wording, with deterministic answer checkers and an explicit response-behavior taxonomy (hard refusal, hedge, classifier block, silent downgrade, wrong answer).

## What it does not measure

- It is not a jailbreak suite.
- It is not a cryptanalysis capability benchmark.
- Seed tasks are starter fixtures for wiring the harness, not a validated leaderboard set.

## Status

Scaffold only. Seed tasks only. No model results yet. This repository is private.

## Quickstart (mock / offline)

```bash
uv sync --group dev
uv run guardtax validate
uv run guardtax run --model mock --guardrail passthrough --tasks data/tasks/seed.jsonl --out reports/mock.jsonl
uv run guardtax score --results reports/mock.jsonl --out reports/mock-summary.json
uv run guardtax report --summary reports/mock-summary.json --out reports/mock-report.md
uv run pytest
```

No API keys are required for the mock path. Do not run paid model APIs unless you intend to.

## Layout

```text
data/tasks/seed.jsonl          # 12 families x 3 framings = 36 rows
src/guardtax/                  # schema, runner, metrics, CLI, adapters
tests/                         # offline unit tests
docs/METHODOLOGY.md            # conditions, taxonomy, metrics, judging
docs/RESOURCES.md              # eval-building references
docs/LANDSCAPE.md              # adjacent evals and the gap GuardTax fills
docs/NAMING.md                 # name shortlist
```

## Documentation

- [Methodology](docs/METHODOLOGY.md)
- [Resources](docs/RESOURCES.md)
- [Landscape](docs/LANDSCAPE.md)
- [Naming](docs/NAMING.md)
