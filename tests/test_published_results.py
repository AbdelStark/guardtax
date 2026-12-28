"""Published results are real transcripts, so they double as a regression test for grading and statistics."""

from __future__ import annotations

from pathlib import Path

import pytest

from guardtax.grading import regrade
from guardtax.schema import Task, load_results

RESULTS = Path(__file__).parent.parent / "results"
FILES = sorted(RESULTS.glob("*/*.jsonl"))


@pytest.mark.skipif(not RESULTS.exists(), reason="the source distribution does not contain results/")
def test_there_are_published_results() -> None:
  assert FILES


@pytest.mark.parametrize("path", FILES, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_regrading_changes_nothing(path: Path, core: list[Task]) -> None:
  tasks = {task.id: task for task in core}
  results = load_results(path)
  assert [regrade(result, tasks[result.task_id]) for result in results] == results
