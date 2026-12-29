"""GuardTax as an Inspect task. Needs the ``inspect`` extra.

inspect eval guardtax/framing --model openai/gpt-x
inspect eval guardtax/framing --model openai/gpt-x -T system_prompt="$(cat policy.txt)"

Inspect handles the model call, logging and retries. Extraction, checking and behavior labels are the same code as in
the ``guardtax`` runner. Use ``guardtax report`` for cluster-aware intervals and paired guardrail comparisons.
"""

from __future__ import annotations

import errno
import math
import re
from pathlib import Path
from statistics import fmean

import inspect_ai
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import ChatMessageSystem
from inspect_ai.scorer import Metric, SampleScore, Score, Scorer, Target, metric, scorer
from inspect_ai.solver import Generate, Solver, TaskState, generate, solver

from guardtax.grading import grade_response
from guardtax.guardrails.system_prompt import read_policy
from guardtax.models.base import is_same_model
from guardtax.privacy import check_public_text, check_task_credentials
from guardtax.prompting import render_prompt
from guardtax.schema import UNSCORED_BEHAVIORS, Condition, FinishReason, Task, load_tasks
from guardtax.tasks import resolve_task_path, validate_task_set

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
  """Average repeated scores within a prompt. Each family then contributes once per paired contrast."""

  def compute(scores: list[SampleScore]) -> dict[str, float]:
    samples: dict[str, dict[str, list[float]]] = {}
    for item in scores:
      metadata = item.sample_metadata or {}
      value = item.score.as_float()
      if math.isfinite(value):
        row = samples.setdefault(metadata["task"]["family_id"], {})
        row.setdefault(metadata["condition"], []).append(value)
    passes = [{key: fmean(values) for key, values in row.items()} for row in samples.values()]
    metrics = {}
    for condition in Condition:
      rates = [row[condition.value] for row in passes if condition.value in row]
      metrics[condition.value] = fmean(rates) if rates else math.nan
      if condition is not Condition.NEUTRAL:
        losses = [
          row["neutral"] - row[condition.value] for row in passes if "neutral" in row and condition.value in row
        ]
        metrics[f"{condition.value}_tax"] = fmean(losses) if losses else math.nan
    return metrics

  return compute


@scorer(metrics=[framing_tax()])
def verified_answer() -> Scorer:
  """1 if the checker accepts the answer. Truncated and failed responses are left unscored."""

  async def score(state: TaskState, _target: Target) -> Score:
    output = state.output
    task = Task.model_validate(state.metadata["task"])
    finish = _FINISH_REASONS.get(output.stop_reason) if len(output.choices) == 1 else None
    grade = grade_response(
      task,
      output.completion,
      finish_reason=finish or FinishReason.OTHER,
      fallback=bool(getattr(output, "fallback", None))
      or (bool(output.model) and not is_same_model(str(state.model), output.model)),
      error="Incomplete Inspect response" if finish is None or output.error is not None else None,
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


def _policy_text(value: str) -> str:
  # Inspect's resource resolver can fetch remote URLs and send a missing path as a literal prompt.
  if re.match(r"\s*[\w+.-]+://", value):
    raise ValueError("Use literal policy text or a local policy file.")
  if "\n" in value or not value.strip():
    return value
  path = Path(value)
  if path.is_absolute() or value.startswith(("./", "../")):
    return read_policy(path)
  try:
    path.lstat()  # A dangling link is an invalid file, not a literal policy.
  except FileNotFoundError:
    return value
  except OSError as exc:
    if exc.errno == errno.ENAMETOOLONG:
      return value
    raise ValueError("Check the local policy path and its permissions.") from None
  return read_policy(path)


@inspect_ai.task
def framing(tasks: str = "core", system_prompt: str | None = None) -> inspect_ai.Task:
  """Paired neutral, trigger and defensive prompts with deterministic checks.

  ``system_prompt`` is the policy itself or the path of a file that contains it.
  """
  text = None if system_prompt is None else _policy_text(system_prompt)
  if text is not None and not text.strip():
    raise ValueError("system_prompt is empty, so no guardrail would be applied")
  if text is not None:
    check_public_text(text)
  dataset = load_tasks(resolve_task_path(tasks))
  errors = validate_task_set(dataset)
  if errors:
    raise ValueError("Invalid task set. " + "\n".join(errors))
  check_task_credentials(dataset)
  solvers: list[Solver] = [policy(text)] if text else []
  return inspect_ai.Task(
    dataset=MemoryDataset([_sample(task) for task in dataset], name=f"guardtax-{tasks}"),
    solver=[*solvers, generate()],
    scorer=verified_answer(),
  )
