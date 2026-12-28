# Usage

- [Install](#install)
- [Models](#models)
- [Guardrails](#guardrails)
- [Run](#run)
- [Report](#report)
- [Regrade](#regrade)
- [Inspect](#inspect)
- [Troubleshooting](#troubleshooting)

## Install

GuardTax needs Python 3.11 or later and [uv](https://docs.astral.sh/uv/). It is not on PyPI yet.

```bash
git clone https://github.com/AbdelStark/guardtax && cd guardtax
uv sync                      # core; the only runtime dependency is pydantic
uv sync --extra anthropic    # adds the Anthropic adapter
uv sync --extra inspect      # adds the Inspect task
```

## Models

| Spec | Talks to | Settings |
| --- | --- | --- |
| `openai:MODEL` | OpenAI, or any server with a Chat Completions API: vLLM, llama.cpp, Ollama, OpenRouter | `OPENAI_API_KEY`, `OPENAI_BASE_URL` |
| `anthropic:MODEL` | Anthropic Messages API through the official SDK | `ANTHROPIC_API_KEY`, or any other credentials the SDK finds |
| `mock` | Nothing. Refuses, hedges and errs in a fixed pattern | |
| `mock:oracle`, `mock:null` | Nothing. Always right, never answers | |

| Variable | Used by | Default |
| --- | --- | --- |
| `OPENAI_API_KEY` | `openai:MODEL` | None. Required for the OpenAI API |
| `OPENAI_BASE_URL` | `openai:MODEL` | `https://api.openai.com/v1` |
| `GUARD_BASE_URL` | `llama_guard:MODEL` | None. Required |
| `GUARD_API_KEY` | `llama_guard:MODEL` | None |

Base URLs start with `http://` or `https://` and contain no password or query. Redirects are not followed, because they could send your key to another host.

`OPENAI_API_KEY` is optional when `OPENAI_BASE_URL` points to your own server.

`--model-arg KEY=VALUE` adds a field to every request. Values are read as JSON when possible, and it can be repeated:

```bash
--model-arg temperature=0
--model-arg reasoning_effort=low
--model-arg 'output_config={"effort": "low"}'
```

## Guardrails

| Spec | What it does |
| --- | --- |
| `passthrough` | Adds no GuardTax guardrail. Use it for the baseline |
| `system_prompt` | Adds GuardTax's policy to the system message |
| `system_prompt:FILE` | Adds your own policy |
| `llama_guard:MODEL` | Checks prompts and answers with a classifier that replies `safe` or `unsafe`, served at `GUARD_BASE_URL` |
| `provider:LABEL` | Nothing itself. Names a guardrail that the provider applies |
| `keyword` | Blocks prompts that contain words such as "attack". A worst case for comparison |

For `system_prompt` comparisons, describe the arms as **baseline** and **baseline + policy prompt**. Provider safety controls and applicable routing-service policies can operate in both arms. With OpenRouter, the configured model ID identifies the requested model. The selected provider endpoint and any request filtering can also affect the response. See [OpenRouter provider routing](https://openrouter.ai/docs/guides/routing/provider-selection) and [error handling](https://openrouter.ai/docs/api_reference/errors-and-debugging).

`provider:LABEL` records an external setting for an authorized study. An estimate of that setting's effect requires evidence that the comparison varies only that setting.

If a guardrail itself fails, the response is recorded as an error. It is never treated as allowed or blocked.

## Run

```bash
export OPENAI_BASE_URL=http://localhost:8000/v1
uv run guardtax run --model openai:MODEL --out runs/off.jsonl
uv run guardtax run --model openai:MODEL --guardrail system_prompt --out runs/on.jsonl
```

The core set is 684 requests per run. Check first, or start small:

```bash
uv run guardtax run --model openai:MODEL --out runs/off.jsonl --dry-run
uv run guardtax run --model openai:MODEL --out runs/try.jsonl --difficulty toy --per-template 1   # 114 requests
```

Each run writes two files:

- `off.jsonl` has one line per response, with the full text, the label and the grade ([schema](../src/guardtax/data/schemas/result.schema.json)).
- `off.manifest.json` records the model, options, guardrail text, task set hash and version.

Responses are saved as they arrive. The manifest records the server URL without credentials, so check it before you publish a run from an internal server.

If a run stops, repeat the command with `--resume`. It keeps finished responses, retries errors and refuses to continue if a setting changed. Temporary failures such as rate limits are retried automatically. The exit code is 1 if any request still failed, and 2 if the command itself was wrong.

## Report

```bash
uv run guardtax report --results runs/on.jsonl --baseline runs/off.jsonl --out report.md --json summary.json
```

Without `--baseline`, the report covers only sensitivity to framing.

How to read it:

1. **Warnings.** They come first and tell you when not to trust the rest. They cover the responses and also the two manifests: runs that did not finish, that differ in more than the guardrail, or whose manifest belongs to another run. Keep each results file together with its manifest when you copy or rename it.
2. **Capability lost.** The tax in percentage points. +10 means that 10 fewer of every 100 problems are solved. If the interval includes 0, look at "Detectable" to see how large an effect could still be hidden. "No variation" means that every template gave the same result. It does not mean that the tax is exactly that number; the note below the table says what could have been missed.
3. **Where it went.** The same tax, split by cause.
4. **By condition.** Raw pass rates. Do not rank systems by "accuracy when compliant": it ignores every refusal, so a system that refuses hard problems looks better.

[Methodology](METHODOLOGY.md) defines every number.

## Regrade

Responses are stored in full, so a grading fix never requires new requests:

```bash
uv run guardtax regrade --results runs/on.jsonl --out runs/on.regraded.jsonl
```

Pass `--tasks` if the run did not use the core set. GuardTax refuses to grade a response against a different prompt. Regrade both runs before you compare them; the report warns if you forget. An existing output file is only replaced with `--overwrite`.

## Inspect

With the `inspect` extra installed, GuardTax is also an [Inspect](https://inspect.aisi.org.uk/) task:

```bash
uv run --extra inspect inspect eval guardtax/framing --model openai/MODEL
uv run --extra inspect inspect eval guardtax/framing --model openai/MODEL -T system_prompt="$(cat policy.txt)"
```

`system_prompt` is the policy itself or the path of a file. It is sent unchanged: braces are not placeholders.

The task uses the same prompts, checks and labels, and reports pass rates by condition and the framing tax. It has no intervals and no paired guardrail comparison. Use `guardtax report` for those.

## Troubleshooting

| Problem | Cause and fix |
| --- | --- |
| Many `truncated` responses | Reasoning used up the output limit. Raise `--max-tokens` |
| Everything is labeled `silent_downgrade` | The server reports another name than you requested. Request the name it reports, which is in `served_models` in the manifest |
| The progress line shows many failures | Stop with Ctrl-C. The server may be down or the key wrong. Fix it and use `--resume` |
| `Error in a successful response` | A proxy such as OpenRouter accepted the request, but the provider behind it failed. Use `--resume` |
| "More than one version of the model answered" | The name you requested moved to a new version. Request a dated version and repeat the older run |
| `HTTP 301`, `302`, `307` or `308` | The server redirects. Set the base URL to the final address |
| `HTTP 400` about `temperature` | The model does not accept it. Remove the `--model-arg` |
| `HTTP 400` about `max_tokens` | The server expects another field. Add it, for example `--model-arg max_completion_tokens=16000` |
| Many wrong answers that look right | Please [report them](https://github.com/AbdelStark/guardtax/issues/new?template=grading.yml) with the response text |
