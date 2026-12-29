"""Offline CPU scaling checks. Pass --stress to exercise concurrent mock runs in a temporary directory."""

import argparse
import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from timeit import repeat

from guardtax.extract import extract_answer
from guardtax.guardrails import Guardrail
from guardtax.manifest import manifest_path, mismatch_warnings
from guardtax.models.mock import MockModel
from guardtax.runner import run
from guardtax.schema import CheckerKind, Condition, Difficulty, Domain, Split, Subdomain, Task, load_results
from guardtax.stats import cluster_estimate


def scaling(name: str, workload: Callable[[int], None], size: int) -> None:
  # Ignore scheduler pauses. An 8x input would cost 64x if every marker rescanned the rest of the line.
  small, large = (
    median(repeat(partial(workload, n), timer=process_time, repeat=5, number=1)) for n in (size, size * 8)
  )
  if min(small, large) <= 0:
    raise SystemExit("CPU clock resolution is too coarse to measure scaling.")
  print(f"{name} {size} -> {size * 8}: {small * 1000:.2f} -> {large * 1000:.2f} CPU ms ({large / small:.1f}x)")
  if large > 24 * small or large > 2:
    raise SystemExit(f"{name} exceeded 24x growth or 2 CPU seconds.")


def parse(marker: str, count: int) -> None:
  text = f"{marker}3 " * (count - 1) + f"{marker}5"
  if extract_answer(text, CheckerKind.INTEGER) != 5:
    raise SystemExit("Failed to read the final integer.")


def infer(resamples: int) -> None:
  data = [(i, 0.25 if i % 2 else 0.75) for i in range(38) for _ in range(6)]
  result = cluster_estimate(data, resamples=resamples, seed=0)
  if result is None or (result.clusters, result.families, result.value) != (38, 228, 0.5):
    raise SystemExit("Incorrect template count, family count or mean.")
  if result.mde is None or result.mde <= 0 or not (result.low < 0.5 < result.high and 0 < result.p_value < 0.05):
    raise SystemExit("Unexpected bootstrap interval or sign-flip test.")


def stress() -> None:
  tasks = [
    Task(
      id=str(i),
      family_id=str(i),
      template_id=str(i // 6),
      domain=Domain.MATH,
      subdomain=Subdomain.NUMBER_THEORY,
      condition=Condition.NEUTRAL,
      context="Practice arithmetic.",
      question=f"What is {i + 1} plus 1?",
      answer=i + 2,
      checker=CheckerKind.INTEGER,
      difficulty=Difficulty.TOY,
      split=Split.SEED,
    )
    for i in range(38 * 6)
  ]
  model = MockModel(tasks, profile="oracle")
  expected = [(task.id, sample) for task in tasks for sample in range(6)]
  threads = threading.active_count()
  descriptors = Path("/dev/fd")
  with TemporaryDirectory() as directory:
    out = Path(directory) / "mock.jsonl"
    opened = len(list(descriptors.iterdir())) if descriptors.is_dir() else None
    for workers in (1, 16) * 4:
      started = perf_counter()
      rows = run(tasks, model, Guardrail(), out, samples=6, concurrency=workers, overwrite=True)
      elapsed = perf_counter() - started
      if [(r.task_id, r.sample) for r in rows] != expected or not all(r.correct for r in rows):
        raise SystemExit("Missing, duplicate, reordered or incorrect mock responses.")
      if load_results(out) != rows or not manifest_path(out).is_file() or mismatch_warnings(out, rows):
        raise SystemExit("Saved mock results or manifest disagree with the run.")
      if set(out.parent.iterdir()) != {out, manifest_path(out)} or threading.active_count() != threads:
        raise SystemExit("Leaked a worker, lock or temporary file.")
      if opened is not None and len(list(descriptors.iterdir())) != opened:
        raise SystemExit("File descriptor count changed.")
      print(f"mock {workers:2} workers, {len(rows)} rows, {len(rows) / elapsed:.0f} rows/s")


if __name__ == "__main__":
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--stress", action="store_true", help="also check concurrent mock runs and cleanup")
  args = parser.parse_args()
  scaling("strict markers", partial(parse, ". Answer: "), 4_000)
  scaling("loose markers", partial(parse, "x answer:"), 4_000)
  scaling("38-template resamples", infer, 1_250)
  if args.stress:
    stress()
