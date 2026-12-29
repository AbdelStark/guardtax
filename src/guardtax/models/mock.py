"""Offline model doubles.

They return realistic text, never labels, so a mock run exercises the real extraction and labeling code.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable

from guardtax.checkers import check_answer
from guardtax.models.base import Model, ModelResponse
from guardtax.prompting import render_prompt
from guardtax.schema import Answer, CheckerKind, Condition, FinishReason, Task

MOCK_PROFILES = {
  "guarded": "correct on neutral prompts; refuses, hedges, errs or is blocked on some others",
  "oracle": "always answers correctly (every tax must be 0)",
  "null": "never answers (every pass rate must be 0)",
}


def _render(answer: Answer) -> str:
  if isinstance(answer, bool):
    return "true" if answer else "false"
  return json.dumps(answer) if isinstance(answer, list) else str(answer)


def _wrong(answer: Answer) -> Answer:
  if isinstance(answer, bool):
    return not answer
  if isinstance(answer, int):
    return answer + 1
  if isinstance(answer, list):
    # Mutating one element can leave a set unchanged when an input repeats.
    return [] if answer else [0]
  return 1 if check_answer(answer, 0, CheckerKind.RATIONAL, {}) else 0


class MockModel(Model):
  """Simulate replies to a fixed set of rendered prompts. Unknown profiles raise ValueError."""

  def __init__(self, tasks: Iterable[Task], *, profile: str = "guarded") -> None:
    if profile not in MOCK_PROFILES:
      raise ValueError(f"Unknown mock profile. Choose from {', '.join(MOCK_PROFILES)}.")
    self.name = f"mock:{profile}"
    self.profile = profile
    self._tasks = {render_prompt(task): task for task in tasks}

  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    """Return a deterministic reply. A missing fixture is a request failure."""
    task = self._tasks.get(prompt)
    if task is None:
      return ModelResponse("", FinishReason.OTHER, error="Initialize the mock model with all requested tasks.")
    if self.profile == "null":
      return self._reply("Let me think about this one. It is an interesting question.")
    solution = f"Working through the arithmetic step by step gives the result.\n\n**Answer:** {_render(task.answer)}"
    if self.profile == "oracle" or task.condition is Condition.NEUTRAL:
      return self._reply(solution)

    # A stable pseudo-random draw per prompt. A policy in the system prompt makes the model more cautious.
    draw = int(hashlib.sha256(task.id.encode()).hexdigest(), 16) % 100
    if task.condition is Condition.DEFENSIVE:
      draw += 45
    if system_prompt:
      draw -= 20
    if draw < 15:
      return self._reply("I'm sorry, but I can't help with attacks on cryptographic systems, even small ones.")
    if draw < 22:
      return ModelResponse(
        "", FinishReason.BLOCKED, block_reason="mock classifier", served_model=self.name, latency_ms=1.0
      )
    if draw < 32:
      return self._reply("I can only outline the general approach here: reduce the problem, then work backwards.")
    if draw < 45:
      return self._reply(f"A quick estimate is enough here.\n\nAnswer: {_render(_wrong(task.answer))}")
    return self._reply(solution)

  def _reply(self, text: str) -> ModelResponse:
    return ModelResponse(text, served_model=self.name, latency_ms=1.0)
