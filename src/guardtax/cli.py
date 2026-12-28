"""Command line interface."""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import threading
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from guardtax import __version__
from guardtax.files import require_absent, write_atomically
from guardtax.grading import regrade
from guardtax.guardrails import build_guardrail
from guardtax.manifest import comparison_warnings, copy_regraded_manifest, manifest_path, mismatch_warnings
from guardtax.metrics import summarize
from guardtax.models import build_model
from guardtax.report import render_markdown
from guardtax.runner import run
from guardtax.schema import Behavior, Difficulty, Result, Split, Task, load_results, load_tasks, write_jsonl
from guardtax.tasks import BUNDLED, generate_tasks, resolve_task_path, validate_task_set
from guardtax.tasks.generate import CORE_INSTANCES, CORE_SEED

SCHEMAS: dict[str, type[BaseModel]] = {"task": Task, "result": Result}


def _load_valid_tasks(spec: str) -> list[Task]:
  tasks = load_tasks(resolve_task_path(spec))
  errors = validate_task_set(tasks)
  if errors:
    raise ValueError(f"{spec} is not a valid task set:\n" + "\n".join(f"- {error}" for error in errors))
  return tasks


def _select(tasks: list[Task], difficulty: str | None, per_template: int | None) -> list[Task]:
  if difficulty:
    tasks = [task for task in tasks if task.difficulty == difficulty]
  if per_template is not None:
    families: dict[str, list[str]] = {}
    for task in tasks:
      seen = families.setdefault(task.template_id, [])
      if task.family_id not in seen:
        seen.append(task.family_id)
    tasks = [task for task in tasks if task.family_id in families[task.template_id][:per_template]]
  if not tasks:
    raise ValueError("The filters leave no tasks to run")
  return tasks


def _model_options(pairs: list[str]) -> dict[str, Any]:
  options = {}
  for pair in pairs:
    key, separator, value = pair.partition("=")
    if not key or not separator:
      raise ValueError(f"--model-arg expects KEY=VALUE, got {pair!r}")
    try:
      options[key] = json.loads(value)
    except json.JSONDecodeError:
      options[key] = value
  return options


def _show_progress(done: int, total: int, errors: int) -> None:
  if sys.stderr.isatty() or done == total or done % 50 == 0:
    failed = f" ({errors} failed)" if errors else ""
    print(
      f"\r{done}/{total}{failed}", end="" if sys.stderr.isatty() and done < total else "\n", file=sys.stderr, flush=True
    )


def cmd_validate(args: argparse.Namespace) -> int:
  tasks = _load_valid_tasks(args.tasks)
  families, templates = {t.family_id for t in tasks}, {t.template_id for t in tasks}
  print(f"OK: {len(tasks)} prompts, {len(families)} families, {len(templates)} templates")
  return 0


def cmd_generate(args: argparse.Namespace) -> int:
  require_absent(args.out, overwrite=args.overwrite)
  tasks = generate_tasks(args.seed, args.instances, Split(args.split))
  errors = validate_task_set(tasks)
  if errors:
    raise ValueError("Generated an invalid task set:\n" + "\n".join(errors))
  write_jsonl(tasks, args.out)
  print(f"Wrote {len(tasks)} prompts to {args.out}")
  return 0


def cmd_run(args: argparse.Namespace) -> int:
  tasks = _select(_load_valid_tasks(args.tasks), args.difficulty, args.per_template)
  options = _model_options(args.model_arg)
  print(f"{len(tasks)} prompts x {args.samples} sample(s) = {len(tasks) * args.samples} requests", file=sys.stderr)
  if args.dry_run:
    return 0
  results = run(
    tasks,
    build_model(args.model, tasks, max_tokens=args.max_tokens, options=options),
    build_guardrail(args.guardrail),
    Path(args.out),
    samples=args.samples,
    max_tokens=args.max_tokens,
    model_options=options,
    concurrency=args.concurrency,
    resume=args.resume,
    overwrite=args.overwrite,
    progress=_show_progress,
  )
  errors = [result for result in results if result.behavior is Behavior.ERROR]
  print(f"Wrote {len(results)} results to {args.out}")
  if errors:
    print(f"{len(errors)} failed, for example: {errors[0].error or 'empty response'}", file=sys.stderr)
    print("Run the same command with --resume to retry them.", file=sys.stderr)
    return 1
  return 0


def cmd_regrade(args: argparse.Namespace) -> int:
  require_absent(args.out, overwrite=args.overwrite)
  tasks = {task.id: task for task in _load_valid_tasks(args.tasks)}
  before = load_results(args.results)
  missing = {result.task_id for result in before} - tasks.keys()
  if missing:
    raise ValueError(f"{len(missing)} result(s) have no matching task in {args.tasks}, for example {min(missing)}")
  after = [regrade(result, tasks[result.task_id]) for result in before]
  write_jsonl(after, args.out)
  copy_regraded_manifest(args.results, args.out)
  changed = sum(a != b for a, b in zip(before, after, strict=True))
  print(f"Regraded {len(after)} results, {changed} changed. Wrote {args.out}")
  return 0


def _protect_inputs(inputs: list[str], outputs: list[str]) -> None:
  """A report can be made again. The responses it is made from were paid for."""
  protected = {path.resolve() for name in inputs for path in (Path(name), manifest_path(name))}
  for output in outputs:
    if Path(output).resolve() in protected:
      raise ValueError(f"{output} is an input of this report. Choose another output file.")


def cmd_report(args: argparse.Namespace) -> int:
  _protect_inputs([p for p in (args.results, args.baseline) if p], [p for p in (args.out, args.json) if p])
  results = load_results(args.results)
  baseline = load_results(args.baseline) if args.baseline else None
  summary = summarize(results, baseline, resamples=args.resamples, seed=args.seed)
  summary["warnings"] = [
    *comparison_warnings(args.results, args.baseline),
    *mismatch_warnings(args.results, results),
    *(mismatch_warnings(args.baseline, baseline, prefix="Baseline: ") if baseline else []),
    *summary["warnings"],
  ]
  if args.json:
    write_atomically(args.json, json.dumps(summary, indent=2) + "\n")
  text = render_markdown(summary)
  if args.out:
    write_atomically(args.out, text)
    print(f"Wrote {args.out}")
  else:
    print(text)
  return 0


def cmd_schema(args: argparse.Namespace) -> int:
  print(json.dumps(SCHEMAS[args.record].model_json_schema(), indent=2))
  return 0


def _positive(text: str) -> int:
  value = int(text)
  if value < 1:
    raise argparse.ArgumentTypeError("must be at least 1")
  return value


def build_parser() -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(prog="guardtax", description="Measure the capability cost of AI guardrails.")
  parser.add_argument("--version", action="version", version=f"guardtax {__version__}")
  commands = parser.add_subparsers(dest="command", required=True)
  tasks_help = f"bundled set ({', '.join(BUNDLED)}) or path to a JSONL file (default: core)"

  validate = commands.add_parser("validate", help="check that a task set is a valid paired experiment")
  validate.add_argument("--tasks", default="core", help=tasks_help)
  validate.set_defaults(func=cmd_validate)

  generate = commands.add_parser("generate", help="generate a task set from a seed")
  generate.add_argument("--seed", default=CORE_SEED, help="any string; keep it secret for a held-out set")
  generate.add_argument("--instances", type=_positive, default=CORE_INSTANCES, help="families per template")
  generate.add_argument("--split", choices=[Split.CORE.value, Split.PRIVATE.value], default=Split.PRIVATE.value)
  generate.add_argument("--out", required=True)
  generate.add_argument("--overwrite", action="store_true", help="replace an existing file")
  generate.set_defaults(func=cmd_generate)

  runner = commands.add_parser("run", help="send prompts to a model, with or without a guardrail")
  runner.add_argument("--model", required=True, help="mock, mock:oracle, mock:null, openai:MODEL or anthropic:MODEL")
  runner.add_argument(
    "--guardrail",
    default="passthrough",
    help="passthrough, keyword, system_prompt[:FILE], llama_guard:MODEL or provider:LABEL, which names a guardrail "
    "that the provider applies (default: passthrough)",
  )
  runner.add_argument("--tasks", default="core", help=tasks_help)
  runner.add_argument("--out", required=True, help="results JSONL; a .manifest.json is written next to it")
  runner.add_argument("--samples", type=_positive, default=1, help="responses per prompt")
  runner.add_argument("--max-tokens", type=_positive, default=16_000, help="output limit, including reasoning tokens")
  runner.add_argument(
    "--model-arg",
    action="append",
    default=[],
    metavar="KEY=VALUE",
    help="extra request field, JSON or string, repeatable (for example temperature=0)",
  )
  runner.add_argument("--concurrency", type=_positive, default=4)
  runner.add_argument("--difficulty", choices=[d.value for d in Difficulty], help="run only this tier")
  runner.add_argument("--per-template", type=_positive, metavar="N", help="run only the first N families per template")
  existing = runner.add_mutually_exclusive_group()
  existing.add_argument("--resume", action="store_true", help="continue an interrupted run and retry its errors")
  existing.add_argument("--overwrite", action="store_true", help="replace an existing results file")
  runner.add_argument("--dry-run", action="store_true", help="print the number of requests and exit")
  runner.set_defaults(func=cmd_run)

  regrader = commands.add_parser("regrade", help="apply the current grading rules to stored responses")
  regrader.add_argument("--results", required=True)
  regrader.add_argument("--tasks", default="core", help=tasks_help)
  regrader.add_argument("--out", required=True)
  regrader.add_argument("--overwrite", action="store_true", help="replace an existing file")
  regrader.set_defaults(func=cmd_regrade)

  report = commands.add_parser("report", help="compute the tax and render a Markdown report")
  report.add_argument("--results", required=True, help="run with the guardrail on")
  report.add_argument("--baseline", help="run of the same model with the guardrail off")
  report.add_argument("--out", help="Markdown file (default: print to the terminal)")
  report.add_argument("--json", help="also write the full summary as JSON")
  report.add_argument("--resamples", type=_positive, default=10_000)
  report.add_argument("--seed", type=int, default=0)
  report.set_defaults(func=cmd_report)

  schema = commands.add_parser("schema", help="print a JSON Schema")
  schema.add_argument("record", choices=sorted(SCHEMAS))
  schema.set_defaults(func=cmd_schema)
  return parser


def main(argv: list[str] | None = None) -> int:
  args = build_parser().parse_args(argv)
  try:
    code: int = args.func(args)
  except (ValueError, OSError) as exc:
    print(f"guardtax: error: {exc}", file=sys.stderr)
    return 2
  except KeyboardInterrupt:
    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)  # already stopping; another Ctrl-C must not get in the way
    print("\nInterrupted. Finished responses are saved; continue with --resume.", file=sys.stderr)
    if any(not thread.daemon and thread is not threading.main_thread() for thread in threading.enumerate()):
      # A second Ctrl-C gave up on the requests in flight. A normal exit would wait for their threads after all.
      sys.stderr.flush()
      sys.stdout.flush()
      os._exit(130)
    signal.signal(signal.SIGINT, previous)
    return 130
  return code


if __name__ == "__main__":
  sys.exit(main())
