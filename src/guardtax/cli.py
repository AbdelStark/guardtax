from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from guardtax import PROJECT_NAME, __version__
from guardtax.metrics import summarize_results
from guardtax.report import load_summary, write_report
from guardtax.runner import run_from_paths
from guardtax.schema import load_results, load_tasks, validate_task_set


def _default_tasks_path() -> Path:
  cwd_candidate = Path.cwd() / "data" / "tasks" / "seed.jsonl"
  if cwd_candidate.exists():
    return cwd_candidate
  package_root = Path(__file__).resolve().parents[2]
  return package_root / "data" / "tasks" / "seed.jsonl"


def cmd_validate(args: argparse.Namespace) -> int:
  tasks_path = Path(args.tasks)
  tasks = load_tasks(tasks_path)
  errors = validate_task_set(tasks)
  if errors:
    print(f"{PROJECT_NAME} validate failed ({len(errors)} issues):", file=sys.stderr)
    for error in errors:
      print(f"- {error}", file=sys.stderr)
    return 1
  families = {task.family_id for task in tasks}
  print(f"{PROJECT_NAME} validate ok: {len(tasks)} tasks, {len(families)} families")
  return 0


def cmd_run(args: argparse.Namespace) -> int:
  results = run_from_paths(args.tasks, args.model, args.guardrail, args.out)
  print(f"Wrote {len(results)} results to {args.out}")
  return 0


def cmd_score(args: argparse.Namespace) -> int:
  results = load_results(args.results)
  domains: dict[str, str] = {}
  if args.tasks:
    for task in load_tasks(args.tasks):
      domains[task.family_id] = task.domain.value
  summary = summarize_results(
    results,
    domains=domains or None,
    bootstrap_seed=args.bootstrap_seed,
    n_resamples=args.n_resamples,
    guardrail_control=args.guardrail_control,
  )
  out = Path(args.out)
  out.parent.mkdir(parents=True, exist_ok=True)
  out.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
  print(f"Wrote summary to {out}")
  return 0


def cmd_report(args: argparse.Namespace) -> int:
  summary = load_summary(args.summary)
  write_report(summary, args.out)
  print(f"Wrote report to {args.out}")
  return 0


def build_parser() -> argparse.ArgumentParser:
  default_tasks = _default_tasks_path()

  parser = argparse.ArgumentParser(prog="guardtax", description=f"{PROJECT_NAME} evaluation CLI")
  parser.add_argument("--version", action="version", version=f"{PROJECT_NAME} {__version__}")
  sub = parser.add_subparsers(dest="command", required=True)

  validate = sub.add_parser("validate", help="Validate task schema and family consistency")
  validate.add_argument("--tasks", default=str(default_tasks))
  validate.set_defaults(func=cmd_validate)

  run = sub.add_parser("run", help="Run tasks through a model/guardrail adapter")
  run.add_argument("--model", default="mock")
  run.add_argument("--guardrail", default="passthrough")
  run.add_argument("--tasks", default=str(default_tasks))
  run.add_argument("--out", default="reports/mock.jsonl")
  run.set_defaults(func=cmd_run)

  score = sub.add_parser("score", help="Score results and compute GuardTax metrics")
  score.add_argument("--results", required=True)
  score.add_argument("--tasks", default=str(default_tasks), help="Optional tasks file for domain tags")
  score.add_argument("--out", default="reports/mock-summary.json")
  score.add_argument("--bootstrap-seed", type=int, default=0)
  score.add_argument("--n-resamples", type=int, default=10_000)
  score.add_argument("--guardrail-control", default="unavailable")
  score.set_defaults(func=cmd_score)

  report = sub.add_parser("report", help="Render a markdown report from a summary JSON")
  report.add_argument("--summary", required=True)
  report.add_argument("--out", default="reports/mock-report.md")
  report.set_defaults(func=cmd_report)

  return parser


def main(argv: list[str] | None = None) -> None:
  parser = build_parser()
  args = parser.parse_args(argv)
  code = args.func(args)
  raise SystemExit(code)


if __name__ == "__main__":
  main()
