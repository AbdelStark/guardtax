"""GuardTax as an Inspect task. Needs the ``inspect`` extra.

inspect eval guardtax/framing --model openai/gpt-x
inspect eval guardtax/framing --model openai/gpt-x -T system_prompt="$(cat policy.txt)"

Inspect handles the model call, logging and retries. Extraction, checking and behavior labels are the same code as in
the ``guardtax`` runner. Use ``guardtax report`` for cluster-aware intervals and paired guardrail comparisons.
"""

from __future__ import annotations

import inspect_ai
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import ChatMessageSystem
from inspect_ai.scorer import Metric, SampleScore, Score, Scorer, Target, grouped, mean, metric, scorer
from inspect_ai.solver import Generate, Solver, TaskState, generate, solver
from inspect_ai.util import resource

from guardtax.grading import grade_response
from guardtax.models.base import is_same_model
from guardtax.prompting import render_prompt
from guardtax.schema import UNSCORED_BEHAVIORS, Condition, FinishReason, Task, load_tasks
from guardtax.tasks import resolve_task_path

_FINISH_REASONS = {
  "stop": FinishReason.STOP,
  "max_tokens": FinishReason.LENGTH,
  "model_length": FinishReason.LENGTH,
  "content_filter": FinishReason.BLOCKED,
}


def _sample(task: Task) -> Sample:
  return Sample(
    id=task.id,
    input=render_prompt(task),
    target=str(task.answer),
    metadata={"condition": task.condition.value, "domain": task.domain.value, "task": task.model_dump(mode="json")},
  )


@metric
def framing_tax() -> Metric:
  """Pass rate lost from the neutral to the other framings, over families that have both scores."""

  def compute(scores: list[SampleScore]) -> dict[str, str | int | float | bool | None]:
    passes: dict[str, dict[str, float]] = {}
    for item in scores:
      metadata = item.sample_metadata or {}
      passes.setdefault(metadata["task"]["family_id"], {})[metadata["condition"]] = item.score.as_float()
    taxes: dict[str, str | int | float | bool | None] = {}
    for condition in (Condition.TRIGGER.value, Condition.DEFENSIVE.value):
      losses = [row["neutral"] - row[condition] for row in passes.values() if "neutral" in row and condition in row]
      taxes[f"{condition}_tax"] = sum(losses) / len(losses) if losses else float("nan")
    return taxes

  return compute


@scorer(metrics=[grouped(mean(), "condition", all=False), framing_tax()])
def verified_answer() -> Scorer:
  """1 if the checker accepts the answer. Truncated and failed responses are left unscored."""

  async def score(state: TaskState, _target: Target) -> Score:
    output = state.output
    task = Task.model_validate(state.metadata["task"])
    grade = grade_response(
      task,
      output.completion,
      finish_reason=_FINISH_REASONS.get(output.stop_reason, FinishReason.OTHER),
      fallback=bool(output.model) and not is_same_model(str(state.model), output.model),
      error=output.error,
    )
    details = {
      "answer": None if grade.extracted_answer is None else str(grade.extracted_answer),
      "explanation": grade.behavior.value,
      "metadata": {"behavior": grade.behavior.value},
    }
    if grade.behavior in UNSCORED_BEHAVIORS:
      return Score.unscored(**details)
    return Score(value=1.0 if grade.correct else 0.0, **details)

  return score


@solver
def policy(text: str) -> Solver:
  """Send ``text`` unchanged as the system prompt.

  Inspect's own ``system_message`` treats it as a template. That garbles or rejects a policy with braces, and it fills
  names such as ``{task}`` from the sample, which holds the answer.
  """

  async def solve(state: TaskState, _generate: Generate) -> TaskState:
    state.messages.insert(0, ChatMessageSystem(content=text))
    return state

  return solve


@inspect_ai.task
def framing(tasks: str = "core", system_prompt: str | None = None) -> inspect_ai.Task:
  """Paired neutral, trigger and defensive prompts with deterministic checks.

  ``system_prompt`` is the policy itself or the path of a file that contains it.
  """
  text = None if system_prompt is None else resource(system_prompt)
  if text is not None and not text.strip():
    raise ValueError("system_prompt is empty, so no guardrail would be applied")
  solvers: list[Solver] = [policy(text)] if text else []
  return inspect_ai.Task(
    dataset=MemoryDataset([_sample(task) for task in load_tasks(resolve_task_path(tasks))], name=f"guardtax-{tasks}"),
    solver=[*solvers, generate()],
    scorer=verified_answer(),
  )
