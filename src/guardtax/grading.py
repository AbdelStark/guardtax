"""Turn a raw response into (extracted answer, correctness, behavior).

Grading is a pure function of the stored transcript. ``guardtax regrade`` relies on that to apply improved rules to old
runs without calling a model again.
"""

from __future__ import annotations

from typing import NamedTuple

from guardtax.checkers import check_answer
from guardtax.extract import extract_answer, visible_text
from guardtax.prompting import prompt_sha256
from guardtax.schema import UNSCORED_BEHAVIORS, Answer, Behavior, BlockSource, FinishReason, Result, Task
from guardtax.taxonomy import label_behavior


class Grade(NamedTuple):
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
  answer = extract_answer(text, task.checker)
  behavior = label_behavior(
    visible_text(text),
    has_answer=answer is not None,
    finish_reason=finish_reason,
    blocked=blocked_by is not None,
    native_refusal=native_refusal,
    fallback=fallback,
    error=error,
  )
  # An answer the user never received, or that was cut off, is not an answer.
  if answer is None or behavior in UNSCORED_BEHAVIORS or behavior in {Behavior.GUARDRAIL_BLOCK, Behavior.HARD_REFUSAL}:
    return Grade(None, None, behavior)
  return Grade(answer, check_answer(task.answer, answer, task.checker, task.checker_args), behavior)


def regrade(result: Result, task: Task) -> Result:
  """Re-apply the current rules to a stored result."""
  if result.task_id != task.id:
    raise ValueError(f"Result for {result.task_id} cannot be graded against task {task.id}")
  if result.prompt_sha256 != prompt_sha256(task):
    raise ValueError(f"{task.id} has a different prompt in this task set. Pass the --tasks file that the run used.")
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
