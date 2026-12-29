# Operating GuardTax

GuardTax runs as a local batch job. The operator owns the workspace, credentials, spending limit and release decision.
Use a trusted checkout on a local disk with one owner. A run consists of a results file and its sibling manifest.
Keep both, the ordered tasks, revision, Python version and `uv.lock`. See the [architecture](EXTENDING.md#how-the-code-fits-together)
and [command reference](USAGE.md).

## Preflight

After `uv sync --locked`, run this local health check from a checkout. Choose a new directory each time.

```bash
set -eu
umask 077
mkdir -p runs
check_dir=$(mktemp -d runs/check.XXXXXX)
uv run --offline guardtax --version
uv run --offline guardtax validate
uv run --offline guardtax run --model mock:oracle --tasks seed --out "$check_dir/check.jsonl" --log-json 2>"$check_dir/events.jsonl"
uv run --offline guardtax run --model mock:oracle --tasks seed --out "$check_dir/check.jsonl" --resume --dry-run
uv run --offline guardtax report --results "$check_dir/check.jsonl" --out "$check_dir/report.md" --json "$check_dir/summary.json"
```

Expect 36 completed, 36 reusable, zero remaining and 100% pass in each framing. This exercises the installation,
output permissions, grading, pair verification and reporting. It does not check remote availability. For live work,
verify the final host, rate limits and balance with the operator of the authorized service. Run `--dry-run` on
**both** arms. Use a separate small live trial on the same route if authorized. It can incur charges.

- Keep enough memory to hold both arms plus their summaries. Reserve disk for the transcripts, a full replacement,
  a backup and logs. A small trial measures actual space per response. Bound concurrency to the service quota.
- Use one writer per artifact. A local advisory lock excludes cooperating GuardTax commands. Avoid network filesystems,
  shared writable directories and aliases. Readers should wait for writers to exit.
- Protect transcripts and logs as research data. The policy and request options are stored in the manifest. A classifier
  can receive the prompt and the output. Review the [security boundary](../SECURITY.md) before first use.

## Monitoring

For a supervised run, pass `--log-json` and redirect stderr to a **different, fresh file per invocation**. Capture the
process exit code. Argument parser errors, SDK diagnostics and process termination can produce other text. Verify the
manifest after exit even when the last event is missing. There is no daemon or external alert service.

| Signal | Action |
| --- | --- |
| `plan` | Confirm `prompts × samples` and the expected budget before a live run. `requests` counts planned samples, not billed requests. |
| `request_started` and `response_saved` | Pair events by `trace_id`. Look for increasing `completed` counts. Stalled requests may be waiting for retries. |
| `response_saved` with `ERROR` or rising `attempts` | Inspect the stored error category. Stop and fix persistent credentials, throttling or service errors before resuming. |
| `finished` and process status | Check `completed`, `errors` and `error_rate` against the sidecar. A run can finish with unscored errors. |
| `invalid_plan`, `file_error` or `interrupted` | Resolve the named local problem and verify the saved pair before trying again. |

Each event has a UTC timestamp, level and trace ID. The plan and completion use an invocation ID. Sample events use a
stable ID derived from `run_id`, `prompt_sha256` and `sample`. The same ID travels in `X-GuardTax-Trace-Id` to built-in
HTTP model and guard requests, including retries. The header carries no prompt text. A resume reuses sample IDs.
Use `run_id` to find the sidecar and the saved prompt digest and sample to find a result. A no-op resume emits no
new sample events. SDK or service logs are outside this contract.

Inspect the completed manifest locally after the health check.

```bash
uv run --offline python - "$check_dir/check.manifest.json" <<'PY'
import json
import sys
from pathlib import Path

m = json.loads(Path(sys.argv[1]).read_bytes())
assert m["finished_at"] and m["results"] == m["settings"]["task_count"] * m["settings"]["samples"]
print({key: m[key] for key in ("run_id", "results", "errors", "error_rate", "attempts", "latency_ms")})
PY
```

`error_rate` is the proportion of saved responses labeled error, including failures before generation. `attempts`
sums recorded model attempts, excluding separate classifier requests. Latency counts available model timings,
including adapter retries and waits. The median uses both middle values for even counts. The p95 is the nearest-rank
observation. Null means unavailable. These metrics describe the latest saved rows, not accumulated charges or full
wall time. A resume replaces error rows. Keep earlier logs for cumulative investigation.

Stop publication on mismatched provenance, uncertain routes or unexplained differences in settings. Investigate any
errors and truncations, even below the report warning threshold of 2% lost in one framing. Check missingness by
arm, condition and template. Compare p95 with the same model's trial. A materially slower service can exhaust the
time or cost budget. A wrapper can alert on a nonzero exit, missing completion or a stalled log. Never pipe a raw
transcript or full error to an alert.

## Failures and recovery

| Exit | Meaning | Next step |
| --- | --- | --- |
| 0 | Completed, or valid preview | Check warnings, truncations, coverage and grade samples |
| 1 | Collection saved request errors | Diagnose the service, then retry with `--resume` |
| 2 | Arguments, configuration, file or evidence failed validation | Fix the local issue. Do not retry blindly |
| 130 | Interrupted | Wait until the writer exits, then preview recovery |

The OpenAI-compatible client limits requests and responses to 8 MiB each. It retries transient transport failures
and HTTP 408, 409, 429, 500, 502, 503, 504 and 529 up to five total attempts. Backoff with jitter or a numeric
`Retry-After` is capped at 60 seconds. A separate classifier uses the same client. The built-in Anthropic client
allows 8 MiB requests, bounds the stream at 32 MiB and configures four SDK retries. Both clients use a 600-second
I/O timeout. This is **not a job deadline**. Repeated reads, retries, classifier calls and queues can take longer.
A lost reply can still be billed. Neither a trace nor a local lock guarantees exactly-once billing.

1. Press Ctrl-C once to stop dispatch. Allow in-flight requests to finish. A second interrupt while waiting can lose
   those replies. A crash or power loss can also lose data. Rows are flushed as they arrive. Final files use separate
   atomic replacements. No transaction spans the pair.
2. Back up the results and manifest together. For a disk failure, restore free space or move the pair to a healthy
   volume. Restore the original tasks, code and environment. Inspect the final record and check for a stale writer.
   Empty abandoned POSIX locks are reclaimed automatically. On Windows, after confirming the old process has stopped,
   remove only its empty `.FILENAME.guardtax.lock` siblings. Investigate nonempty files and links.
3. Preview recovery using the original command with `--resume --dry-run` and no `--overwrite`. Verify the remaining
   count and cost. An incomplete final byte sequence before the planned count can be retried. A complete row without
   its newline is kept. Malformed complete rows, duplicate IDs, changed grades and mismatches stop recovery.
4. For a completed run missing rows, prefer a known-good backup. A partial file cannot prove the original digest.
   If a repeat is necessary, record the gap and new collection times. If settings changed or integrity is uncertain,
   keep the evidence and start a fresh run in another directory.
5. Drop only `--dry-run` from the preview to continue. Concurrency may change. The original task selection, model,
   budget, policy, protocol and version must match. Truncations are retained. For more tokens, restart both arms
   with matching settings. Verify the completed pair and regenerate reports. Existing reports may be stale.

If provenance is missing, never invent a sidecar or patch a checksum. A report without one is exploratory.
A conflicting sidecar must be reconciled with the original copy. Preserve the originals and regrade **both** arms
into new files when changing graders.

## Upgrade and rollback

1. Save the original checkout revision, lockfile, built wheel, Python version and study directory. Check
   [breaking changes](../CHANGELOG.md#unreleased). Use a separate checkout and environment for the candidate.
2. Follow the [build and verification steps](../CONTRIBUTING.md#checks). Run the health check, then report and
   regrade copies of prior data. Compare matching prompts, exclusions, grades and contrasts. Disclose every changed
   grade before adopting a new grader. Keep the candidate's results separate.
3. To roll back, stop the candidate, preserve its outputs and restore the old checkout and matching lockfile.
   Run `uv sync --locked` with the former extras and Python version, or restore the original isolated environment.
   Verify `guardtax --version`. Test on a **copy** of the old run first. Older releases may lack resume preview.
   Resume old studies only with the original collector. Keep any candidate data for diagnosis.
4. For a bad site release, restore the last reviewed source and generated site in a new change. Require the Pages
   verification job before redeploying. Never regenerate the frozen study inputs as a rollback.

The [quality audit](QUALITY_AUDIT.md) records the local upgrade and rollback rehearsal. The
[study corrections](ERRATA.md) describe what can change when reanalyzing the public evidence.
