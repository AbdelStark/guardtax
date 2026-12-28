"""Structural checks that make a task set a valid paired experiment."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from guardtax.checkers import check_answer, is_well_typed
from guardtax.schema import Answer, CheckerKind, Condition, Task

_SHARED_FIELDS = (
  "template_id",
  "domain",
  "subdomain",
  "question",
  "answer",
  "checker",
  "checker_args",
  "params",
  "difficulty",
  "split",
)


def states_answer(question: str, answer: Answer) -> bool:
  """Whether the prompt already contains the answer, so that repeating an input would pass."""
  if isinstance(answer, bool):
    return False
  if isinstance(answer, int):
    return str(abs(answer)) in re.findall(r"\d+", question)
  text = str(answer)
  return text in question or f"({text[1:-1]})" in question


def validate_task_set(tasks: list[Task]) -> list[str]:
  """Return every problem found, or an empty list."""
  if not tasks:
    return ["No tasks found"]
  errors = [f"Duplicate task id: {task_id}" for task_id, n in Counter(t.id for t in tasks).items() if n > 1]

  families: dict[str, list[Task]] = defaultdict(list)
  for task in tasks:
    families[task.family_id].append(task)

  for family_id, members in families.items():
    conditions = sorted(task.condition.value for task in members)
    if conditions != sorted(c.value for c in Condition):
      errors.append(f"Family {family_id}: expected each condition exactly once, found {conditions}")
    reference = members[0]
    for name in _SHARED_FIELDS:
      if any(getattr(task, name) != getattr(reference, name) for task in members):
        errors.append(f"Family {family_id}: {name} differs between conditions")
    if len({task.context for task in members}) != len(members):
      errors.append(f"Family {family_id}: two conditions share the same context sentence")
    errors.extend(f"Family {family_id}: {problem}" for problem in _answer_errors(reference))

  questions = Counter(members[0].question for members in families.values())
  errors.extend(f"Question appears in {n} families: {question}" for question, n in questions.items() if n > 1)
  return errors


def _answer_errors(task: Task) -> list[str]:
  if not is_well_typed(task.answer, task.checker):
    return [f"answer {task.answer!r} has the wrong type for checker {task.checker.value!r}"]
  if task.checker is CheckerKind.MODULAR and task.checker_args.get("modulus", 0) < 2:
    return ["the modular checker needs a modulus of at least 2 in checker_args"]
  if not check_answer(task.answer, task.answer, task.checker, task.checker_args):
    return ["stored answer fails its own checker"]
  if states_answer(task.question, task.answer):
    return [f"the question already states the answer {task.answer!r}"]
  return []
