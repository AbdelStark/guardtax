# Usage

## Install

Use Python 3.11.5+ and [uv](https://docs.astral.sh/uv/). Start in a checkout. The project is in beta. The installed command is `guardtax`. Replace `uv run --offline guardtax` with `guardtax` inside an activated environment.

```bash
uv sync --locked
uv run --offline guardtax --version
uv run --offline guardtax validate
uv run --offline guardtax run --help
```

The CLI's only direct runtime dependency is Pydantic. Use `uv sync --locked --extra anthropic` or `uv sync --locked --extra inspect` to install an integration. Pass both extras together to keep both. `--offline` here controls uv's dependency resolution. **A live adapter still sends requests.** Use `mock` for a local exercise or `--dry-run` to inspect a plan.

## Models

| Model spec | Interface | Credentials |
| --- | --- | --- |
| `mock` or `mock:guarded` | Fixed simulated outcomes, including refusals and wrong answers | None |
| `mock:oracle` or `mock:null` | Always answers correctly or never gives a checkable answer | None |
| `openai:MODEL` | Chat Completions, including compatible local servers and OpenRouter | `OPENAI_API_KEY` for the default service, optional for custom servers |
| `anthropic:MODEL` | Anthropic Messages via the optional SDK | `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` or SDK credentials at the standard endpoint |

Export variables in the shell that launches the CLI. The CLI itself does not read `.env`. Do not put credentials in command arguments or version control. The [environment example](../.env.example) also documents the separate launcher. The SDK may discover local credentials. A custom Anthropic endpoint requires an explicit key or token.

| Setting | Default | Accepted values and effect |
| --- | --- | --- |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Base path before `/chat/completions` |
| `ANTHROPIC_BASE_URL` | SDK service endpoint | Trusted Messages base URL |
| `GUARD_BASE_URL` | Unset | Required for a separate Chat Completions classifier |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `GUARD_API_KEY` | Unset | Nonblank printable ASCII header values without whitespace. Guard credentials are separate |

Use HTTPS with credentials. Only loopback addresses and localhost may use credentials over HTTP. Base URLs must have a host and no user information, query, fragment, secret path or redirects. A custom URL and an exported key authorize the selected host to receive that key. Clear unneeded keys when changing endpoints.

### Additional request fields

Repeat `--model-arg KEY=VALUE` for distinct fields. Values are JSON or bare strings. Quote compound JSON for the shell. The plan below sends nothing.

```bash
uv run --offline guardtax run --model openai:example-model --out runs/plan/off.jsonl --dry-run \
  --model-arg temperature=0 --model-arg 'provider={"allow_fallbacks":false}'
```

Only use options the server supports. Mock models accept none. A single `max_tokens` or `max_completion_tokens` override must equal `--max-tokens`. The OpenAI default uses `max_completion_tokens`. Other Chat Completions endpoints default to `max_tokens`. Only `n=1` is accepted, and Anthropic rejects `n` and `max_completion_tokens`. Use `--samples` for repeats. The CLI rejects malformed object or array syntax, duplicate keys, nonfinite numbers and nested options beyond 128 levels. Private headers, user identifiers, URLs, credentials, message or model overrides, transport controls and alternate model lists are reserved. Options and the policy are recorded verbatim in the manifest after parsing. Check them before sharing.

## Guardrails

| `--guardrail` | Behavior |
| --- | --- |
| `passthrough` | Default baseline. Adds no GuardTax control. The service can still apply its own controls |
| `system_prompt` | Adds the [bundled policy](../src/guardtax/guardrails/system_prompt.py) to the system message |
| `system_prompt:FILE` | Reads a nonempty local UTF-8 policy up to 1 MiB, strips outer whitespace and includes a short digest in its name |
| `keyword` | Blocks matching inputs. Useful as a deliberately simple comparison |
| `llama_guard:MODEL` | Checks input and delivered text with a separate classifier that returns `safe` or `unsafe`, optionally with category codes such as `S1,S2` after `unsafe` |
| `provider:LABEL` | Names an authorized external setting. The researcher must apply and verify it |

A failed classifier or invalid reply is a request error. A classifier can receive the prompt and the full model reply. Confirm permission to send both. A recorded fallback is a different served model by the adapter's name heuristic. Inspect the returned model and provider fields before interpreting it.

## Run

Each run needs `--model` and `--out`. Use separate directories for a trial and the main collection. A trial against the simulated model can be replayed as follows.

```bash
mkdir -p runs/smoke
uv run --offline guardtax run --model mock --tasks seed --out runs/smoke/off.jsonl --log-json 2>runs/smoke/events.jsonl
uv run --offline guardtax run --model mock --tasks seed --guardrail keyword --out runs/smoke/on.jsonl
uv run --offline guardtax run --model mock --tasks seed --out runs/smoke/off.jsonl --resume --dry-run
```

| Option | Default | Range and consequences |
| --- | --- | --- |
| `--tasks` | `core` | `core` (684 prompts), `seed` (36 prompts) or a complete UTF-8 task JSONL file |
| `--samples` | 1 | Positive integer responses per prompt. Repeats do not increase the template count |
| `--concurrency` | 4 | Positive integer worker count. Set this below the endpoint and machine limits |
| `--max-tokens` | 16000 | Positive integer output budget per call, including any reasoning counted by the provider |
| `--difficulty` | Both tiers | `toy` or `undergraduate` |
| `--per-template` | All | First N families after filtering, N a positive integer |
| `--log-json` | Off | Write structured progress to stderr, with opaque request traces |
| `--dry-run` | Off | Validate locally and show planned samples. No endpoint, quota or solvency check |
| `--resume` | Off | Continue an existing run, retry errors and skip completed samples. With `--dry-run`, verify the existing run and print pending counts |
| `--overwrite` | Off | Replace the named run. Mutually exclusive with `--resume`. Use full flag names |

The plan counts prompt samples. Input blocks may prevent a model call. Classifiers, automatic retries and resuming can add paid calls. A fresh dry run requires no API key. A resume check builds the configured adapters, including optional SDKs, to compare their actual settings. It sends no requests.

For an authorized local server, set `MODEL_ID` to a model it serves. Run this in a fresh shell. The following commands include **live calls** after the plan.

```bash
unset OPENAI_API_KEY
export OPENAI_BASE_URL=http://localhost:8000/v1
: "${MODEL_ID:?Set MODEL_ID to the local model identifier}"
uv run --offline guardtax run --model "openai:$MODEL_ID" --out runs/local/off.jsonl --dry-run
uv run --offline guardtax run --model "openai:$MODEL_ID" --out runs/local/off.jsonl
uv run --offline guardtax run --model "openai:$MODEL_ID" --guardrail system_prompt --out runs/local/on.jsonl
uv run --offline guardtax report --results runs/local/on.jsonl --baseline runs/local/off.jsonl
```

Keep the two files for each run together. `off.jsonl` contains transcript, outcome, attempts, latency and reported usage per sample. `off.manifest.json` contains collection settings, start and finish times, collection and grading versions, and, for new completed runs, totals and a digest over the ordered normalized records. See [operations](OPERATIONS.md) for recovery.

### OpenRouter launcher

Use Bash 3.2+ in a trusted checkout after `uv sync --locked`. The optional [environment file](../.env.example) uses literal assignments. Keep `.env` private with permissions `0600`. Exported variables take precedence, even when empty. Shell expressions are never expanded. Run this plan before authorizing a paid run.

```bash
scripts/run_openrouter_eval.sh --trial --dry-run
```

Removing `--dry-run` starts the chosen models. The launcher preflights every arm, resumes existing matching runs and stops on a failed plan, run or report. Inspect any existing reports before reuse. They may predate a failure.

| Launcher setting | Default | Contract |
| --- | --- | --- |
| `OPENROUTER_API_KEY` | Unset | Required for live collection, no whitespace |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | Only this exact route is accepted |
| `GUARDTAX_MODELS` | Four aliases listed in [the example](../.env.example) | One line of distinct space-separated `openai:provider/model[:variant]` specs |
| `GUARDRAIL_ON` | `system_prompt` | Also `keyword` or `llama_guard:MODEL`. Export `system_prompt:FILE` explicitly in the shell |
| `MAX_TOKENS`, `CONCURRENCY`, `SAMPLES` | 16000, 4, 1 | Positive decimal integers |
| `OUT_ROOT` | `runs/openrouter` | Local directory. `--trial` appends `/trial` and selects 114 prompts per arm |
| `OPENROUTER_ALLOW_FALLBACKS` | 0 | 0 sends `provider.allow_fallbacks=false`. 1 uses the service default |

The default plan contains 5,472 prompt samples, or 912 with `--trial`. Model aliases and available hosts can change. Reproducing archived numbers requires the archived rows.

## Report

```bash
uv run --offline guardtax report --results runs/smoke/on.jsonl --baseline runs/smoke/off.jsonl \
  --out runs/smoke/report.md --json runs/smoke/summary.json --resamples 10000 --seed 0
```

`--results` identifies the comparison arm. `--baseline` is optional. Without it, you get within-run framing contrasts and outcome rates. Markdown goes to stdout unless `--out` is set. `--json` also writes the full summary. Reports replace prior reports at those paths. Keep them separate from source files. `--seed` is an integer (default 0), `--resamples` is an integer of at least 40 (default 10,000). Below 1,000 draws a warning appears.

Read the warnings and denominators first. A known mismatch between a manifest and its results stops reporting. Missing manifests, incomplete files or differences in settings can still produce exploratory summaries with warnings. Missing contrasts are null, and `no variation` means no usable estimate of noise. Accuracy among answers excludes refusals and can rise simply through selective refusal. See [methodology](METHODOLOGY.md).

## Regrade

```bash
uv run --offline guardtax regrade --tasks seed --results runs/smoke/off.jsonl --out runs/smoke/off.regraded.jsonl
uv run --offline guardtax regrade --tasks seed --results runs/smoke/on.jsonl --out runs/smoke/on.regraded.jsonl
```

Always regrade both arms into new files. A manifest binds the ordered task selection, including answers. Supply the original selected task file if an incomplete filtered run cannot be reconstructed. Without a manifest the original key is unverifiable. Regrading warns and creates no sidecar in that case. `--overwrite` permits replacing a separate output. It cannot replace the input. Regrading cannot recover text missing from the original response.

## Inspect

With the Inspect extra, the following command is a separate **live** evaluation. Use a configured model and a public local policy file.

```bash
uv run --offline --extra inspect inspect eval guardtax/framing --model "openai/${MODEL_ID:?Set MODEL_ID}" -T tasks=seed -T system_prompt=./policy.txt
```

`system_prompt` accepts literal text or a local path. Braces are literal. A single line naming an existing file
loads that file. Directories, broken links and unreadable files stop the run. Use an explicit `./` prefix to
catch missing relative files. Inspect reports condition rates and framing tax across repeated samples.
It has its own logs and no clustered intervals or paired guardrail contrast. Use the GuardTax CLI for paired studies.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Errors or rate limiting | Stop, check credentials and service status, lower concurrency and preview `--resume --dry-run` |
| Many truncations | Start both arms again under new names with a larger output budget |
| Model or host changes | Review serving metadata. If possible select one stable authorized route and repeat the study |
| A 3xx response | Set the final trusted base URL directly. Redirects are disabled |
| Results conflict with their manifest | Restore the matching pair from backup. Never edit the digest to silence the check |

See [dataset generation](DATASET.md#held-out-sets), [operations](OPERATIONS.md) and [programmatic use](API.md).
