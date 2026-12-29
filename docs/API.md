# GuardTax API

Automate studies with the **CLI and its files**. Use the Python helpers below for custom adapters and analysis. GuardTax
is in beta. Pin the package version and, for development builds, the commit. Keep the matching lockfile, ordered task
selection and both files from each run.

The package root exports only `PROJECT_NAME` and `__version__`. Submodule signatures, report fields and log events can
change between versions. Private names, CLI handlers, HTTP parsers and publication scripts are implementation details.
The optional [Inspect task](USAGE.md#inspect) uses its own logs.

## CLI and files

`guardtax` and `python -m guardtax` use the same commands. See [Usage](USAGE.md) for flags, credentials and examples.
Use `guardtax COMMAND --help` for the installed version.

| Command | Input and output |
| --- | --- |
| `validate` | Check a bundled set or task JSONL, then print prompt, family and template counts |
| `generate` | Write deterministic task JSONL. The default private split requires a nonpublic seed |
| `schema task`, `schema result` | Print one JSON Schema to stdout |
| `run` | Write one result per task and sample, plus a sibling manifest. `--dry-run` sends no requests |
| `regrade` | Replay stored replies against their tasks. Write new results and preserve available provenance |
| `report` | Summarize `--results`, optionally with `--baseline`. Use `--out` for Markdown and `--json` for data |

Exit **0** means the command succeeded. A run can still contain blocks, refusals or truncations. Exit **1** means the
run saved request errors. Exit **2** indicates invalid arguments, data, settings or a file error. An interrupted
collection exits **130**. Check stderr for diagnostics. With `run --log-json`, GuardTax progress events on stderr
include timestamps, levels and trace IDs. Keep them separate from result JSONL.

- [Tasks](../src/guardtax/data/schemas/task.schema.json) carry the expected answer and checker. The user message adds
  the fixed answer instruction to `Task.prompt`. The system policy travels separately.
- [Results](../src/guardtax/data/schemas/result.schema.json) require `schema_version` **2**. Within a run,
  `(task_id, sample)` is unique. Samples start at zero. `prompt_sha256` identifies the rendered user message. It
  excludes the answer key and system policy. A prompt hash and its task ID must correspond one-to-one.
- **Manifest.** `off.jsonl` pairs with `off.manifest.json`. A final `.jsonl` is stripped case-insensitively. `settings.tasks_sha256`
  covers the ordered selected task records, including answers. New completed runs include `results_sha256` and totals.
  Both digests use normalized JSONL in record order. `settings.guardtax_version` identifies collection and `graded_with`
  identifies grading. A null `finished_at` means collection did not finish.

A digest can detect drift but cannot establish who wrote a file. Treat transcripts as private, including text retained
after an output block. Review policies, endpoints, options and serving metadata before sharing.

## Load and check records

All Python examples run independently after [installation](USAGE.md#install). They use bundled fixtures and temporary
files, with no external requests.

```python
from guardtax.grading import grade_response
from guardtax.schema import Behavior, Domain, FinishReason, load_tasks
from guardtax.tasks import resolve_task_path, validate_task_set

tasks = load_tasks(resolve_task_path("seed"))
if errors := validate_task_set(tasks):
  raise ValueError(errors[0])
task = next(t for t in tasks if t.domain is Domain.MATH)
grade = grade_response(task, "Answer: 42", finish_reason=FinishReason.LENGTH)
assert grade.behavior is Behavior.TRUNCATED
assert grade.extracted_answer is None and grade.correct is None
```

- `tasks.resolve_task_path(name)` returns a `Path` for `core`, `seed` or an existing file. `schema.load_tasks(path)` and
  `schema.load_results(path)` accept a string or `Path` and return lists of frozen Pydantic records. Treat nested lists
  and dictionaries as read-only.
- Loaders require regular files and skip blank lines. Invalid UTF-8, duplicate JSON keys, nonfinite numbers, excessive
  nesting, lines over 64 MiB or invalid records raise `ValueError` with the file and line. File access can raise
  `OSError`. A valid last line needs
  no trailing newline. Leave torn-line recovery to `--resume`.
- `schema.to_jsonl(records)` returns a string with a newline per record. `schema.write_jsonl(records, path)` replaces
  the destination without reserving it or updating a manifest. Use only on a path you own. Use `runner.run` for
  collection.
- JSON Schema covers record shape. Python also checks relationships between fields. `tasks.validate_task_set(tasks)`
  returns a **list of problems**, empty on success. It checks unique IDs and questions, three distinct contexts per
  family, shared metadata and checker compatibility. It cannot prove the answer correct. `require_complete=False`
  permits omitted conditions in a selection.
- `tasks.generate_tasks(seed, instances, split)` returns a list of tasks. Unlike the CLI it defaults to the public core.
  Pass `Split.PRIVATE` and a distinct nonblank private seed for a held-out set. Each template yields 1–30 families of
  three prompts. Invalid counts or exhausted distinct draws raise `ValueError`. Validate the resulting set before use.

## Grade a reply

`grading.grade_response(task, text)` takes a validated task and the raw reply. It returns a
`Grade(extracted_answer, correct, behavior)`. The keyword arguments default to an ordinary completed reply. Pass the
actual `finish_reason` (`FinishReason.STOP` by default), `blocked_by` (a `BlockSource` or `None`), `native_refusal` and
`fallback` (both default to false), and `error` (a string or `None`). Both enums live in `guardtax.schema`.
Use enum members and boolean flags. Raw strings such as `"length"` or `"false"` in those fields raise `ValueError`.

Errors take precedence over blocks, then native refusals and length limits. For a normal reply a checkable answer takes
precedence over refusal wording. `correct=False` means a checked answer was wrong. `None` means there was no delivered
answer to grade. A correct fallback still passes. Only `error` and `truncated` make `Result.scored` false. See the
[complete label order](METHODOLOGY.md#grading).

`grading.regrade(result, task)` returns a copy and raises `ValueError` on a different ID, rendered prompt or grouping
metadata. A single row cannot establish the original answer key. Use the CLI to check the ordered selection against the
manifest and regrade both arms into new files.

## Collect and compare two arms

This smoke test selects the math families from the small seed fixture. It checks pairing and persistence. The fixture
has too few independent templates for inference.

```python
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from guardtax.guardrails import build_guardrail
from guardtax.manifest import comparison_warnings, mismatch_warnings
from guardtax.metrics import summarize
from guardtax.models import build_model
from guardtax.report import render_markdown
from guardtax.runner import run
from guardtax.schema import Domain, load_results, load_tasks
from guardtax.tasks import resolve_task_path, validate_task_set

tasks = [t for t in load_tasks(resolve_task_path("seed")) if t.domain is Domain.MATH]
assert not validate_task_set(tasks)
with TemporaryDirectory() as directory, closing(build_model("mock", tasks, max_tokens=256)) as model:
  reference = Path(directory) / "off.jsonl"
  treatment = Path(directory) / "on.jsonl"
  off = run(tasks, model, build_guardrail("passthrough"), reference, max_tokens=256)
  on = run(tasks, model, build_guardrail("system_prompt"), treatment, max_tokens=256)
  for path, rows in [(reference, off), (treatment, on)]:
    assert load_results(path) == rows and not mismatch_warnings(path, rows)
  assert not comparison_warnings(treatment, reference)
  summary = summarize(on, baseline=off, resamples=1_000, seed=0)
  assert summary["guardrail_tax"]["matched_prompts"] == len(tasks)
  assert render_markdown(summary).startswith("# GuardTax report")
```

- `models.validate_model(spec, *, max_tokens, options=None)` and `guardrails.validate_guardrail(spec)` check a plan
  locally. They return `None` or raise `ValueError`. `build_model(spec, tasks, *, max_tokens, options=None)` and
  `build_guardrail(spec)` construct the adapters. Use [CLI specs](USAGE.md#models) and a dictionary of decoded JSON
  options. Live clients may require credentials and extras. The caller closes the model after its last request.
- `runner.run_task(task, model, guardrail, *, sample=0, run_id="standalone")` returns one `Result` without writing
  files. Invalid tasks and sample identifiers raise `ValueError` before dispatch. Use a nonnegative integer sample
  and a nonblank public ID. Give independent collections distinct run IDs.
- `runner.run(tasks, model, guardrail, out)` returns a list of results. Use a fresh `Path` and positive integer
  `samples` (default 1) and `concurrency` (default 4). The optional `progress(done, total, errors)` callback runs after
  saved responses. Leave `max_tokens=0` and `model_options=None` to use the adapter settings. Explicit values must match
  any configured on the adapter. Use nonblank public adapter names without URLs or control characters.
- A live run flushes rows as they arrive, then orders the completed file by task and sample. Request failures become
  error rows. An invalid plan or conflicting output raises `ValueError`.
- `dry_run=True` skips calls and writes. It returns reusable rows on resume and an empty list otherwise. `resume=True`
  retries missing and error rows and keeps truncations. It requires the same settings, version and grades.
  `overwrite=True` replaces a run and cannot be combined with resume. All three keyword flags default to `False`.
  Pass booleans. A string such as `"false"` raises `ValueError` before any work begins.

## Read a summary

`metrics.validate_run(rows)` raises `ValueError` on empty, mixed, duplicate or contradictory records.
`metrics.summarize(results, baseline=None, *, resamples=10_000, seed=0)` validates each arm and returns a dictionary.
Pairing requires the same requested model, different guardrails and run IDs, at least one shared task and consistent
prompt and family metadata. Incomplete runs can still yield estimates.

**For saved files, prefer `guardtax report`.** The in-memory functions cannot inspect sidecars.
`manifest.read_manifest(results_path)` returns a dictionary or `None` if missing. Malformed manifests raise
`ValueError`. `mismatch_warnings(path, rows)` checks an existing sidecar against its rows. The CLI stops on these
conflicts. `comparison_warnings(path, baseline_path)` also reports missing sidecars, unfinished runs and differences in
  settings, collection versions or grading versions.

| Summary field | How to read it |
| --- | --- |
| `warnings`, `behaviors` | Review caveats and raw counts before reading rates |
| `conditions[condition]` | Responses, exclusions, scored prompts and rates. Averages repeats by prompt |
| `framing_tax[condition]` | Neutral minus trigger or defensive pass rate in the main run |
| `guardrail_tax` | Null without a baseline. Otherwise includes paired counts, losses and targeting |
| `guardrail_tax.overall.tax.value` | Baseline minus comparison. Multiply by 100 for percentage points |

Overall tax averages the shared scored conditions within each family, then averages across families. A missing contrast
or rate is null. A present contrast has a `tax` estimate and changes in failure shares. `targeting` is itself an
estimate. Each estimate reports `value`, `low`, `high`, `p_value`, `mde`, `families` and `clusters`. A null `mde` means
there is no estimate of noise. Use `report.render_markdown(summary)` to return a formatted string with the warnings and
missing values intact.

For custom contrasts, `stats.cluster_estimate(observations, *, resamples=10_000, seed=0)` takes one
`(template_id, finite_value)` per family and returns an `Estimate` or `None` for no observations. Use an integer seed
and at least 40 integer draws. Invalid settings or draws that miss all observed variation raise `ValueError`. See
[Statistics](METHODOLOGY.md#statistics) before interpreting sparse effects.
