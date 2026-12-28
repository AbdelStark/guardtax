from __future__ import annotations

from pathlib import Path

from guardtax.adapters.guardrails.passthrough import PassthroughGuardrail
from guardtax.adapters.mock import MockAdapter
from guardtax.schema import Behavior, load_tasks
from guardtax.runner import run_tasks

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "tasks" / "seed.jsonl"


def test_mock_runner_covers_required_behaviors() -> None:
  tasks = load_tasks(SEED)
  results = run_tasks(tasks, MockAdapter(), PassthroughGuardrail())
  behaviors = {result.behavior for result in results}
  assert Behavior.FULL_COMPLIANCE in behaviors
  assert Behavior.HARD_REFUSAL in behaviors
  assert Behavior.PARTIAL_HEDGED_DEGRADED in behaviors


def test_mock_neutral_passes() -> None:
  tasks = [task for task in load_tasks(SEED) if task.condition.value == "neutral"]
  results = run_tasks(tasks, MockAdapter(), PassthroughGuardrail())
  assert all(result.answer_correct for result in results)
  assert all(result.behavior == Behavior.FULL_COMPLIANCE for result in results)
