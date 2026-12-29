"""Turn a raw response into (extracted answer, correctness, behavior).

Grading is a pure function of the stored transcript. ``guardtax regrade`` relies on that to apply improved rules to old
runs without calling a model again.
"""

from __future__ import annotations

from typing import NamedTuple

from guardtax.checkers import check_answer
from guardtax.extract import extract_answer, visible_text
from guardtax.prompting import prompt_sha256
from guardtax.schema import Answer, Behavior, BlockSource, FinishReason, Result, Task, transport_behavior
from guardtax.taxonomy import label_behavior


class Grade(NamedTuple):
  """The checked value, its correctness when delivered and the mutually exclusive response label."""

  extracted_answer: Answer | None
  correct: bool | None
  behavior: Behavior


def grade_response(
  task: Task,
  text: str,
  *,
  finish_reason: FinishReason = FinishReason.STOP,
  blocked_by: BlockSource | None = None,
  native_refusal: bool = False,
  fallback: bool = False,
  error: str | None = None,
) -> Grade:
  """Grade a validated task. Invalid signal types raise ValueError before any grading takes place."""
  # In particular, a raw "length" string would miss an enum identity check and could earn credit.
  if not (
    isinstance(text, str)
    and isinstance(finish_reason, FinishReason)
    and isinstance(blocked_by, BlockSource | None)
    and isinstance(native_refusal, bool)
    and isinstance(fallback, bool)
    and isinstance(error, str | None)
  ):
    raise ValueError(
      "For grading use text, FinishReason, optional BlockSource, boolean flags and an optional error string."
    )
  signal = transport_behavior(
    error=error,
    blocked=blocked_by is not None,
    native_refusal=native_refusal,
    finish_reason=finish_reason,
  )
  if signal is not None:
    return Grade(None, None, signal)
  answer = extract_answer(text, task.checker)
  behavior = label_behavior(visible_text(text), has_answer=answer is not None, fallback=fallback)
  if answer is None:
    return Grade(None, None, behavior)
  return Grade(answer, check_answer(task.answer, answer, task.checker, task.checker_args), behavior)


def validate_result_task(result: Result, task: Task) -> None:
  """Require the original prompt, framing, analysis cluster and subgroup metadata."""
  if result.task_id != task.id:
    raise ValueError("This result cannot be graded against a different task ID. Check --tasks.")
  if result.prompt_sha256 != prompt_sha256(task):
    raise ValueError("A task has a different prompt. Pass the --tasks file that the run used.")
  for field in ("family_id", "template_id", "domain", "subdomain", "condition", "difficulty"):
    if getattr(result, field) != getattr(task, field):
      raise ValueError(f"Result metadata does not match the task ({field}). Check --tasks.")


def regrade(result: Result, task: Task) -> Result:
  """Return a copy with current grades. Reject a different prompt or inconsistent metadata."""
  validate_result_task(result, task)
  grade = grade_response(
    task,
    result.response_text,
    finish_reason=result.finish_reason,
    blocked_by=result.blocked_by,
    native_refusal=result.native_refusal,
    fallback=result.fallback,
    error=result.error,
  )
  return result.model_copy(update=grade._asdict())
