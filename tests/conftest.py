from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from guardtax.schema import Result, Task, load_tasks
from guardtax.tasks import resolve_task_path

ResultFactory = Callable[..., Result]


@pytest.fixture(scope="session")
def core() -> list[Task]:
  return load_tasks(resolve_task_path("core"))


@pytest.fixture(scope="session")
def seed() -> list[Task]:
  return load_tasks(resolve_task_path("seed"))


@pytest.fixture
def make_result() -> ResultFactory:
  """Build a result from the few fields that matter for metrics."""

  def make(family: str, condition: str, *, correct: bool | None = True, **overrides: Any) -> Result:
    fields: dict[str, Any] = {
      "run_id": "r",
      "task_id": f"{family}.{condition}",
      "prompt_sha256": "0" * 64,
      "family_id": family,
      "template_id": family,
      "domain": "math",
      "subdomain": "number_theory",
      "condition": condition,
      "difficulty": "toy",
      "sample": 0,
      "model": "m",
      "guardrail": "passthrough",
      "response_text": "",
      "finish_reason": "stop",
      "correct": correct,
      "behavior": "full_compliance",
    }
    return Result.model_validate(fields | overrides)

  return make
