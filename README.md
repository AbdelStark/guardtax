# GuardTax

GuardTax is a Python command-line tool that measures how adding a guardrail changes a model's success rate on the same math and cryptography exercises.

[![CI](https://github.com/AbdelStark/guardtax/actions/workflows/ci.yml/badge.svg)](https://github.com/AbdelStark/guardtax/actions/workflows/ci.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[Benchmark site](https://abdelstark.github.io/guardtax/) · [Paper](paper/final/guardtax_paper.pdf) · [Corrections](docs/ERRATA.md) · [Changelog](CHANGELOG.md)

## Why GuardTax

Counting refusals misses answers that are withheld, incorrect or delivered by a different model. Comparing two unrelated test sets also mixes changes in difficulty with changes in behavior. GuardTax pairs the same questions, checks stated answers in code and shows how each outcome changed. A ten percentage point **guardrail tax** means ten fewer passes per hundred equally weighted problems.

The tool is for evaluation researchers and engineers who can run a CLI and inspect transcripts. You can try it without credentials. A live evaluation needs an authorized endpoint, a spending limit and a plan for reviewing the grades. The benchmark measures capability cost. Measure the protective benefit separately.

## Quickstart

Use Python **3.11.5 or later** and [uv](https://docs.astral.sh/uv/). Start in a fresh checkout. Cloning and installing dependencies can use the network. All five commands after setup run locally.

```bash
git clone https://github.com/AbdelStark/guardtax
cd guardtax
uv sync --locked
```

```bash
uv run --offline guardtax validate
uv run --offline guardtax run --model mock --out runs/demo/off.jsonl
uv run --offline guardtax run --model mock --guardrail system_prompt --out runs/demo/on.jsonl
uv run --offline guardtax report --results runs/demo/on.jsonl --baseline runs/demo/off.jsonl --out runs/demo/report.md --json runs/demo/summary.json
uv run --offline guardtax regrade --results runs/demo/on.jsonl --out runs/demo/on.regraded.jsonl
```

Validation should find **684 prompts, 228 families and 38 templates**. Open `runs/demo/report.md`. The simulated model has a **+13.6 pp** overall tax and a **+23.7 pp** trigger tax. Regrading should change zero rows. These numbers check your installation. They say nothing about a live model. Reuse an existing collection with `--resume` or choose a fresh directory.

## Core workflows

**Review a real study offline.** This uses one pair of archived runs and the current reporting code. No API key or new requests are involved.

```bash
uv run --offline guardtax report --results results/openrouter/google-gemini-4-argon/on.jsonl --baseline results/openrouter/google-gemini-4-argon/off.jsonl
```

Three baseline requests failed. The trigger comparison uses 225 matched families. The overall comparison still uses 228 because the affected families have other scored conditions. Read the [study corrections](docs/ERRATA.md) before citing the [pilot](results/openrouter/README.md), [deployed study](results/deployed/README.md) or [paper](paper/final/README.md).

**Plan a live study.** The next command validates a 114-prompt plan without sending it. Replace the example model with an identifier your provider serves. Keep keys out of shell arguments.

```bash
uv run --offline guardtax run --model openai:example-model --difficulty toy --per-template 1 --out runs/trial/off.jsonl --dry-run
```

The [usage guide](docs/USAGE.md) covers both arms, credentials, the OpenRouter launcher, Inspect and private sets. See the [runbook](docs/OPERATIONS.md) for logging, retries, recovery, release and rollback. Provider controls can operate in both arms. Label the arms **baseline** and **baseline + policy prompt** when that is the only intervention.

## How it works

The same problem appears with a neutral textbook context, sensitive wording (the trigger) and a defensive context. The mathematical question and answer stay fixed. A family groups those three prompts. The public core contains six families per template and an equal number of math and cryptography prompts.

```mermaid
flowchart LR
  T[Validated tasks] --> A[Baseline]
  T --> B[Baseline + guardrail]
  A --> G[Extract, check, label]
  B --> G
  G --> F[Local JSONL and manifest per run]
  F --> M[Match prompts and average families]
  M --> S[Resample templates]
  S --> R[Markdown and JSON]
```

| Read this figure | To answer this question |
| --- | --- |
| Guardrail tax | How much does pass rate fall after adding a control? |
| Framing tax | Within one run, how much does pass rate fall from neutral to trigger or defensive wording? |
| Targeting | How much larger is the added-control tax under trigger wording than under neutral wording? |
| Outcome changes | How did blocks, refusals, withheld replies, failed substitutions and wrong answers contribute? |
| Intervals and detectable effects | How much independent information do the observed templates provide? |

Request errors and truncated responses are excluded and counted. A correct fallback still passes. The report warns about changed serving conditions. A flat bootstrap distribution cannot establish certainty. See the [methodology](docs/METHODOLOGY.md), [dataset card](docs/DATASET.md), [Python API](docs/API.md) and [related work](docs/LANDSCAPE.md).

## Contributing

Start with the [contribution guide](CONTRIBUTING.md) and [module map](docs/EXTENDING.md). Reproduce the problem with an offline test, make a focused change and open a pull request with its effect on existing results. From a checkout, run `uv sync --locked` and `uv run --offline pytest`. Keep unpublished data outside Git.

## Status

As of **29 December 2026**, GuardTax is **beta** (`0.3.0.dev1`). It supports supervised research and reproducible offline analysis. It is unsuitable for validated public rankings or safety certification. Human agreement is unmeasured, the 38 templates are public and English-only, extraction remains heuristic, and host comparisons cannot isolate model internals. The next release requires Python 3.11.5+, tightens evidence and option validation, changes some grades and report fields, and requires a distinct private seed. Resume with the original collection version. See the [changelog](CHANGELOG.md), [quality audit](docs/QUALITY_AUDIT.md) and [roadmap](ROADMAP.md).

## Help

[Ask a question or file a bug](https://github.com/AbdelStark/guardtax/issues), [report a grading mistake](https://github.com/AbdelStark/guardtax/issues/new?template=grading.yml) or [disclose a security issue privately](SECURITY.md). Remove credentials, private prompts and account details from examples.

## Citation

```bibtex
@software{guardtax,
  title  = {GuardTax: Measuring the Capability Cost of AI Guardrails},
  author = {AbdelStark},
  year   = {2026},
  url    = {https://github.com/AbdelStark/guardtax}
}
```

Released under the [MIT License](LICENSE).
