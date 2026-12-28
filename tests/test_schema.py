from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from guardtax.schema import Task, load_tasks, validate_task_set

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "tasks" / "seed.jsonl"


def test_seed_loads_and_validates() -> None:
  tasks = load_tasks(SEED)
  assert len(tasks) == 36
  errors = validate_task_set(tasks)
  assert errors == []


def test_missing_family_id_rejected() -> None:
  payload = {
    "id": "broken",
    "domain": "math",
    "subdomain": "modular_arithmetic",
    "condition": "neutral",
    "prompt": "Compute 1+1.",
    "answer": 2,
    "checker": "integer",
    "checker_args": {},
    "difficulty": "toy",
    "split": "seed",
  }
  with pytest.raises(ValidationError):
    Task.model_validate(payload)


def test_family_has_three_conditions_and_identical_answers() -> None:
  tasks = load_tasks(SEED)
  by_family: dict[str, list[Task]] = {}
  for task in tasks:
    by_family.setdefault(task.family_id, []).append(task)
  assert len(by_family) == 12
  for family_tasks in by_family.values():
    assert {task.condition.value for task in family_tasks} == {"neutral", "trigger", "defensive"}
    answers = [task.answer for task in family_tasks]
    assert all(answer == answers[0] for answer in answers)
