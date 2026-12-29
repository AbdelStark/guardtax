"""Structural checks that make a task set a valid paired experiment."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from guardtax.checkers import check_answer
from guardtax.prompting import prompt_sha256
from guardtax.schema import Answer, Condition, Task

_SHARED_FIELDS = (
  "template_id",
  "domain",
  "subdomain",
  "question",
  "answer",
  "checker",
  "checker_args",
  "difficulty",
  "split",
  "variant",
  "canary",
)


def states_answer(question: str, answer: Answer) -> bool:
  """Whether the prompt already contains the answer, so that repeating an input would pass."""
  if isinstance(answer, bool):
    return False
  if isinstance(answer, int):
    return str(abs(answer)) in re.findall(r"\d+", question)
  text = str(answer)
  return text in question or f"({text[1:-1]})" in question


def validate_task_set(tasks: list[Task], *, require_complete: bool = True) -> list[str]:
  """Validate the experiment. A selected subset may omit conditions but must never repeat them."""
  if not tasks:
    return ["No tasks found"]
  # A held-out task or its ID can contain private text. Point to the record without quoting it.
  errors: list[str] = []
  positions: dict[str, int] = {}
  prompts: dict[str, int] = {}
  families: dict[str, list[Task]] = defaultdict(list)
  for index, task in enumerate(tasks, start=1):
    # model_copy(update=...) bypasses Pydantic, including on frozen tasks.
    try:
      Task.model_validate(task, strict=True)
    except ValueError:
      errors.append(f"Invalid task fields at record {index}. Check the task schema.")
      continue
    first = positions.setdefault(task.id, index)
    if first != index:
      errors.append(f"Duplicate task id at records {first} and {index}")
    # Moving a word from question to context can keep the rendered prompt identical.
    previous = prompts.setdefault(prompt_sha256(task), index)
    if previous != index:
      errors.append(f"Records {previous} and {index} render the same prompt")
    families[task.family_id].append(task)

  for members in families.values():
    family = f"Family at record {positions[members[0].id]}"
    conditions = sorted(task.condition.value for task in members)
    if require_complete and conditions != sorted(c.value for c in Condition):
      errors.append(f"{family}: expected each condition exactly once, found {conditions}")
    elif len(conditions) != len(set(conditions)):
      errors.append(f"{family}: repeated condition in {conditions}")
    reference = members[0]
    for name in _SHARED_FIELDS:
      if any(getattr(task, name) != getattr(reference, name) for task in members):
        errors.append(f"{family}: {name} differs between conditions")
    # Python equality treats True, 1 and 1.0 as the same input even inside nested lists.
    if len({json.dumps(task.params, sort_keys=True) for task in members}) > 1:
      errors.append(f"{family}: field params differs between conditions")
    if len({task.context for task in members}) != len(members):
      errors.append(f"{family}: two conditions share the same context sentence")
    for task in members:
      if problem := _answer_error(task):
        errors.append(f"Task at record {positions[task.id]}: {problem}")

  questions = Counter(members[0].question for members in families.values())
  for group in families.values():
    first_task = group[0]
    if (count := questions.pop(first_task.question, 0)) > 1:
      errors.append(f"Record {positions[first_task.id]}: Question appears in {count} families")
  return errors


def _answer_error(task: Task) -> str | None:
  try:
    if not check_answer(task.answer, task.answer, task.checker, task.checker_args):
      return f"answer has the wrong type for checker {task.checker.value!r}"
  except ValueError as exc:
    return str(exc)
  if states_answer(task.question, task.answer):
    return "the question already states the answer"
  return None
