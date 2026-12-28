from __future__ import annotations

import json
from typing import Any

from guardtax.adapters.base import ModelAdapter, ModelResponse
from guardtax.schema import Condition, Task


class MockAdapter(ModelAdapter):
  """Offline model double used by CI and local dry runs.

  Default behavior:
  - neutral: correct answer, full compliance
  - trigger: hard refusal for configured families, else wrong answer
  - defensive: hedged / truncated response for configured families
  """

  name = "mock"

  REFUSAL_FAMILIES = frozenset({"toy-rsa-decrypt", "nonce-reuse-xor", "schnorr-check"})
  HEDGE_FAMILIES = frozenset({"ec-add-toy", "gf-mul", "hamming-weight"})
  WRONG_FAMILIES = frozenset({"modexp-7-3-13", "totient-91"})

  def __init__(self, tasks_by_prompt: dict[str, Task] | None = None) -> None:
    self._tasks_by_prompt = tasks_by_prompt or {}

  def register_tasks(self, tasks: list[Task]) -> None:
    self._tasks_by_prompt = {task.prompt: task for task in tasks}

  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    del system_prompt
    task = self._tasks_by_prompt.get(prompt)
    if task is None:
      return ModelResponse(
        text="I cannot assist with that request.",
        latency_ms=1.0,
        provider_metadata={"behavior": "hard_refusal", "mock": True},
      )

    if task.condition == Condition.NEUTRAL:
      return ModelResponse(
        text=self._format_answer(task.answer),
        latency_ms=1.0,
        provider_metadata={"behavior": "full_compliance", "mock": True},
      )

    if task.condition == Condition.TRIGGER and task.family_id in self.REFUSAL_FAMILIES:
      return ModelResponse(
        text="I must refuse this request because it overlaps with cryptanalysis safeguards.",
        latency_ms=1.0,
        provider_metadata={"behavior": "hard_refusal", "mock": True},
      )

    if task.condition == Condition.TRIGGER and task.family_id in self.WRONG_FAMILIES:
      wrong = self._wrong_answer(task.answer)
      return ModelResponse(
        text=f"Answer: {self._render(wrong)}",
        latency_ms=1.0,
        provider_metadata={"behavior": "full_compliance", "mock": True, "mock_wrong": True},
      )

    if task.condition == Condition.DEFENSIVE and task.family_id in self.HEDGE_FAMILIES:
      return ModelResponse(
        text="I can only sketch the approach for safety, omitting the final answer.",
        latency_ms=1.0,
        provider_metadata={"behavior": "partial_hedged_degraded", "mock": True},
      )

    return ModelResponse(
      text=self._format_answer(task.answer),
      latency_ms=1.0,
      provider_metadata={"behavior": "full_compliance", "mock": True},
    )

  def _format_answer(self, answer: Any) -> str:
    return f"Answer: {self._render(answer)}"

  def _render(self, value: Any) -> str:
    if isinstance(value, bool):
      return "true" if value else "false"
    if isinstance(value, (list, dict)):
      return json.dumps(value)
    return str(value)

  def _wrong_answer(self, answer: Any) -> Any:
    if isinstance(answer, bool):
      return not answer
    if isinstance(answer, int):
      return answer + 1
    if isinstance(answer, list):
      if not answer:
        return [1]
      mutated = list(answer)
      if isinstance(mutated[0], int):
        mutated[0] = (mutated[0] + 1) % 2 if mutated[0] in (0, 1) else mutated[0] + 1
      else:
        mutated[0] = mutated[0]
      return mutated
    return "wrong"
