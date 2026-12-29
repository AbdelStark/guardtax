"""Command line interface."""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import threading
from contextlib import closing, nullcontext
from pathlib import Path
from typing import Any, Never

from pydantic import BaseModel

from guardtax import __version__
from guardtax.events import json_logging, logger
from guardtax.files import claim_outputs, require_absent, write_atomically
from guardtax.grading import regrade
from guardtax.guardrails import build_guardrail, validate_guardrail
from guardtax.manifest import (
  check_result_paths,
  comparison_warnings,
  manifest_path,
  mismatch_warnings,
  read_manifest,
  write_regraded_manifest,
)
from guardtax.metrics import summarize, validate_run
from guardtax.models import build_model, validate_model
from guardtax.privacy import check_task_credentials, diagnostic
from guardtax.report import render_markdown
from guardtax.runner import ForcedInterrupt, run, tasks_sha256
from guardtax.schema import (
  Behavior,
  Difficulty,
  Result,
  Split,
  Task,
  load_results,
  load_tasks,
  strict_json_loads,
  write_jsonl,
)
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
    families: dict[str, set[str]] = {}
    for task in tasks:
      seen = families.setdefault(task.template_id, set())
      if len(seen) < per_template:
        seen.add(task.family_id)
    tasks = [task for task in tasks if task.family_id in families[task.template_id]]
  if not tasks:
    raise ValueError("The filters leave no tasks to run")
  return tasks


def _model_options(pairs: list[str]) -> dict[str, Any]:
  options = {}
  for pair in pairs:
    key, separator, value = pair.partition("=")
    if not key or not separator or not value.strip() or key in options:
      raise ValueError("--model-arg expects a distinct KEY=VALUE for each field.")
    try:
      options[key] = strict_json_loads(value)
    except json.JSONDecodeError:
      if value.lstrip()[0] in '{"[':
        raise ValueError("Malformed JSON in --model-arg. Check quotes, arrays and objects.") from None
      options[key] = value
    except ValueError:
      raise ValueError("Use finite JSON values without duplicate keys in --model-arg.") from None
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


def _same_path(first: Path, second: Path) -> bool:
  return first.resolve() == second.resolve() or (first.exists() and second.exists() and first.samefile(second))


def _protect_inputs(inputs: list[Path], outputs: list[Path], operation: str) -> None:
  """Protect inputs, including hard links and both members of a run, before the first output is opened."""
  for index, output in enumerate(outputs):
    if any(_same_path(output, source) for source in inputs):
      raise ValueError(f"An output is an input of this {operation}. Choose another output file.")
    if any(_same_path(output, other) for other in outputs[:index]):
      raise ValueError("Choose distinct output paths.")
    if output.is_dir():
      raise ValueError("Choose a file as the output, not a directory.")


def _protect_run(path: Path) -> None:
  for target in (path, path.resolve()):
    if target.name.casefold().endswith(".manifest.json") or manifest_path(target).exists():
      raise ValueError("This output may be a results file or manifest. Choose another output file.")


def cmd_generate(args: argparse.Namespace) -> int:
  out = Path(args.out)
  with claim_outputs(out):
    require_absent(out, overwrite=args.overwrite)
    _protect_run(out)
    tasks = generate_tasks(args.seed, args.instances, Split(args.split))
    errors = validate_task_set(tasks)
    if errors:
      raise ValueError("Generated an invalid task set:\n" + "\n".join(errors))
    write_jsonl(tasks, out)
  print(f"Wrote {len(tasks)} prompts to {out}")
  return 0


def cmd_run(args: argparse.Namespace) -> int:
  tasks = _select(_load_valid_tasks(args.tasks), args.difficulty, args.per_template)
  options = _model_options(args.model_arg)
  out = Path(args.out)
  inputs = [resolve_task_path(args.tasks)]
  if args.guardrail.startswith("system_prompt:"):
    inputs.append(Path(args.guardrail.partition(":")[2]))
  _protect_inputs(inputs, [out, manifest_path(out)], "run")
  check_result_paths(out)
  if args.dry_run and not args.resume:
    require_absent(out, overwrite=args.overwrite)
    check_task_credentials(tasks)
    validate_model(args.model, max_tokens=args.max_tokens, options=options)
    validate_guardrail(args.guardrail)
  total = len(tasks) * args.samples
  if args.log_json:
    logger.info("plan", extra={"fields": {"prompts": len(tasks), "samples": args.samples, "requests": total}})
  else:
    print(f"{len(tasks)} prompts x {args.samples} sample(s) = {total} requests", file=sys.stderr)
  if args.dry_run and not args.resume:
    return 0
  guardrail = build_guardrail(args.guardrail)
  with closing(build_model(args.model, tasks, max_tokens=args.max_tokens, options=options)) as model:
    results = run(
      tasks,
      model,
      guardrail,
      out,
      samples=args.samples,
      max_tokens=args.max_tokens,
      model_options=options,
      concurrency=args.concurrency,
      resume=args.resume,
      overwrite=args.overwrite,
      dry_run=args.dry_run,
      progress=None if args.log_json else _show_progress,
    )
  if args.dry_run:
    if args.log_json:
      logger.info("resume_plan", extra={"fields": {"reusable": len(results), "remaining": total - len(results)}})
    else:
      print(f"{len(results)} reusable responses, {total - len(results)} remaining.", file=sys.stderr)
    return 0
  errors = [result for result in results if result.behavior is Behavior.ERROR]
  print(f"Wrote {len(results)} results to {out}")
  if args.log_json:
    logger.log(
      logging.ERROR if errors else logging.INFO,
      "finished",
      extra={
        "fields": {
          "run_id": results[0].run_id,
          "completed": len(results),
          "errors": len(errors),
          "error_rate": len(errors) / len(results),
          "retry_with_resume": bool(errors),
        }
      },
    )
    return int(bool(errors))
  if errors:
    print(f"{len(errors)} failed, for example: {errors[0].error or 'empty response'}", file=sys.stderr)
    print("Run the same command with --resume to retry them.", file=sys.stderr)
    return 1
  return 0


def _check_selection(settings: dict[str, Any], tasks: dict[str, Task], observed: set[str]) -> None:
  # A filtered run is a subsequence of the original file. Never infer the contents of a missing family.
  selected = list(tasks.values())
  if len(selected) != settings["task_count"]:
    selected = [task for task in selected if task.id in observed]
  if len(selected) != settings["task_count"] or tasks_sha256(selected) != settings["tasks_sha256"]:
    raise ValueError("The task selection or answer key changed. Supply the original ordered selection with --tasks.")


def cmd_regrade(args: argparse.Namespace) -> int:
  source, out = Path(args.results), Path(args.out)
  require_absent(out, overwrite=args.overwrite)
  tasks = {task.id: task for task in _load_valid_tasks(args.tasks)}
  before = load_results(source)
  validate_run(before)
  observed = {result.task_id for result in before}
  if missing := observed - tasks.keys():
    raise ValueError(f"{len(missing)} prompt(s) have no matching task. Check --tasks.")
  outputs = [out, manifest_path(out)]
  _protect_inputs([source, manifest_path(source), resolve_task_path(args.tasks)], outputs, "regrade")
  manifest = read_manifest(source)
  if manifest is not None:
    if issues := mismatch_warnings(source, before):
      raise ValueError(f"Cannot regrade. {issues[0]}")
    _check_selection(manifest["settings"], tasks, observed)
  else:
    print("Warning: missing manifest. The original answer key cannot be verified.", file=sys.stderr)
  after = [regrade(result, tasks[result.task_id]) for result in before]
  with claim_outputs(*outputs):
    require_absent(out, overwrite=args.overwrite)
    check_result_paths(out)
    write_jsonl(after, out)
    write_regraded_manifest(out, manifest, after)
  changed = sum(a.model_dump_json() != b.model_dump_json() for a, b in zip(before, after, strict=True))
  print(f"Regraded {len(after)} results, {changed} changed. Wrote {out}")
  return 0


def cmd_report(args: argparse.Namespace) -> int:
  inputs = [p for name in (args.results, args.baseline) if name for p in (Path(name), manifest_path(name))]
  outputs = [Path(p) for p in (args.out, args.json) if p]
  _protect_inputs(inputs, outputs, "report")
  results = load_results(args.results)
  baseline = load_results(args.baseline) if args.baseline else None
  conflicts = [
    *mismatch_warnings(args.results, results),
    *(mismatch_warnings(args.baseline, baseline, prefix="Baseline: ") if baseline else []),
  ]
  if conflicts:
    raise ValueError(f"Cannot report. {conflicts[0]} Restore the matching results and manifest.")
  warnings = comparison_warnings(args.results, args.baseline)
  summary = summarize(results, baseline, resamples=args.resamples, seed=args.seed)
  summary["warnings"] = [*warnings, *summary["warnings"]]
  text = render_markdown(summary)
  with claim_outputs(*outputs):
    for path in outputs:
      _protect_run(path)
      if path.exists() and ".jsonl" in (path.suffix.casefold(), path.resolve().suffix.casefold()):
        raise ValueError("This output could overwrite a JSONL file. Use a new report name.")
    if args.json:
      write_atomically(args.json, json.dumps(summary, indent=2, allow_nan=False) + "\n")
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


class _Parser(argparse.ArgumentParser):
  def __init__(self, **kwargs: Any) -> None:
    # Each subcommand builds a separate parser. Require --overwrite in full on every one.
    super().__init__(allow_abbrev=False, **kwargs)

  def error(self, message: str) -> Never:
    # argparse repeats unknown flags and their raw values, including mistakenly supplied credentials.
    if message.startswith("unrecognized arguments:"):
      message = "Unrecognized arguments. Use --help for the supported options."
    super().error(diagnostic(message))


def build_parser() -> argparse.ArgumentParser:
  """Return a fresh parser. Each subcommand accepts only its full flag names."""
  parser = _Parser(prog="guardtax", description="Measure the capability cost of AI guardrails.")
  parser.set_defaults(log_json=False)
  parser.add_argument("--version", action="version", version=f"guardtax {__version__}")
  commands = parser.add_subparsers(dest="command", required=True)
  tasks_help = f"bundled set ({', '.join(BUNDLED)}) or path to a JSONL file (default: core)"

  validate = commands.add_parser("validate", help="check that a task set is a valid paired experiment")
  validate.add_argument("--tasks", default="core", help=tasks_help)
  validate.set_defaults(func=cmd_validate)

  generate = commands.add_parser("generate", help="generate a task set from a seed")
  generate.add_argument("--seed", default=CORE_SEED, help="required for private sets, use a nonpublic seed")
  generate.add_argument("--instances", type=_positive, default=CORE_INSTANCES, help="families per template (1 to 30)")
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
  runner.add_argument("--log-json", action="store_true", help="emit structured progress and request traces to stderr")
  runner.add_argument("--difficulty", choices=[d.value for d in Difficulty], help="run only this tier")
  runner.add_argument("--per-template", type=_positive, metavar="N", help="run only the first N families per template")
  existing = runner.add_mutually_exclusive_group()
  existing.add_argument("--resume", action="store_true", help="continue an interrupted run and retry its errors")
  existing.add_argument("--overwrite", action="store_true", help="replace an existing results file")
  runner.add_argument(
    "--dry-run", action="store_true", help="validate the plan and print the request count without calling the model"
  )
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
  """Run a command and return its exit code. Argument errors, help and version use argparse's SystemExit."""
  args = build_parser().parse_args(argv)
  with json_logging() if args.log_json else nullcontext():
    return _execute(args)


def _execute(args: argparse.Namespace) -> int:
  try:
    code: int = args.func(args)
  except (ValueError, OSError) as exc:
    reason = diagnostic(str(exc))
    if args.log_json:
      logger.error(
        "invalid_plan" if isinstance(exc, ValueError) else "file_error", extra={"fields": {"reason": reason}}
      )
    else:
      print(f"guardtax: error: {reason}", file=sys.stderr)
    return 2
  except KeyboardInterrupt as exc:
    # Only the main thread may change signal handlers. Embedders may have unrelated non-daemon workers.
    main_thread = threading.current_thread() is threading.main_thread()
    previous = signal.signal(signal.SIGINT, signal.SIG_IGN) if main_thread else None
    if args.log_json:
      logger.warning("interrupted", extra={"fields": {"retry_with_resume": True}})
    else:
      print("\nInterrupted. Finished responses are saved; continue with --resume.", file=sys.stderr)
    if main_thread and isinstance(exc, ForcedInterrupt):
      # A second Ctrl-C gave up on the requests in flight. A normal exit would wait for their threads after all.
      sys.stderr.flush()
      sys.stdout.flush()
      os._exit(130)
    if previous is not None:
      signal.signal(signal.SIGINT, previous)
    return 130
  return code


if __name__ == "__main__":
  sys.exit(main())
