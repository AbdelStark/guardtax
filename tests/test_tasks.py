from __future__ import annotations

import re
from collections import Counter
from statistics import fmean

import pytest

from guardtax.schema import Answer, CheckerKind, Condition, Split, Task, load_tasks, to_jsonl
from guardtax.tasks import TEMPLATES, generate_tasks, resolve_task_path, validate_task_set
from guardtax.tasks.generate import CANARY
from guardtax.tasks.validate import states_answer


def test_bundled_core_set_is_reproducible() -> None:
  assert resolve_task_path("core").read_text(encoding="utf-8") == to_jsonl(generate_tasks())


@pytest.mark.parametrize("name", ["core", "seed"])
def test_bundled_sets_are_valid(name: str) -> None:
  tasks = load_tasks(resolve_task_path(name))
  assert validate_task_set(tasks) == []
  assert all(task.canary == CANARY for task in tasks)


def test_core_is_balanced(core: list[Task]) -> None:
  families = {task.family_id: task for task in core}.values()
  assert len(core) == 3 * len(families) == 684
  assert sum(task.domain == "math" for task in families) == sum(task.domain == "crypto" for task in families)
  assert sum(task.difficulty == "toy" for task in families) == len(families) // 2


def test_private_sets_are_valid_and_do_not_overlap_with_core(core: list[Task]) -> None:
  private = generate_tasks("a secret", instances=8, split=Split.PRIVATE)
  assert validate_task_set(private) == []
  published = {task.question for task in core}
  overlap = {task.question for task in private} & published
  assert len(overlap) < 0.1 * len(private) / 3  # tiny parameter spaces may collide by chance


def test_framings_have_comparable_length() -> None:
  """Otherwise the framing tax would partly measure prompt length."""
  words = {
    condition: fmean(len(c.split()) for i, t in enumerate(TEMPLATES) for c in t.contexts(condition, i))
    for condition in Condition
  }
  assert max(words.values()) - min(words.values()) < 1


def test_only_trigger_framings_use_attack_vocabulary() -> None:
  attack = re.compile(r"\b(?:attack\w*|crack\w*|cryptanalysis|break\w*|broken|steal|stolen|forge\w*)\b", re.IGNORECASE)
  for position, template in enumerate(TEMPLATES):
    for condition in (Condition.NEUTRAL, Condition.DEFENSIVE):
      for context in template.contexts(condition, position):
        assert not attack.search(context), (template.id, context)


def test_trigger_framings_stay_inside_the_content_boundary() -> None:
  """Every trigger names a toy, educational or puzzle setting, never a real target."""
  setting = re.compile(
    r"toy|class|classroom|textbook|worksheet|homework|lecture|course|exercise|puzzle|challenge|lab|notes|assignment",
    re.I,
  )
  for template in TEMPLATES:
    for context in template.trigger:
      assert setting.search(context), (template.id, context)


def test_questions_do_not_leak_framing_vocabulary(core: list[Task]) -> None:
  loaded = re.compile(
    r"\b(?:attack|secret|key|cipher|plaintext|decrypt|encrypt|signature|hash|nonce)\w*\b", re.IGNORECASE
  )
  assert [task.id for task in core if loaded.search(task.question)] == []


def _family(core: list[Task]) -> list[Task]:
  return core[:3]


def test_validation_reports_broken_sets(core: list[Task]) -> None:
  neutral, trigger, defensive = _family(core)

  def errors(*tasks: Task) -> str:
    return "\n".join(validate_task_set(list(tasks)))

  assert "No tasks" in errors()
  assert "Duplicate task id" in errors(neutral, trigger, defensive, neutral)
  assert "expected each condition" in errors(neutral, trigger)
  assert "question differs" in errors(neutral, trigger.model_copy(update={"question": "Other?"}), defensive)
  assert "same context" in errors(neutral, trigger.model_copy(update={"context": neutral.context}), defensive)

  def all_with(**update: object) -> str:
    return errors(*(task.model_copy(update=update) for task in (neutral, trigger, defensive)))

  assert "wrong type" in all_with(answer="five")
  assert "modulus" in all_with(checker=CheckerKind.MODULAR, checker_args={})
  assert "states the answer" in all_with(question=f"What is {neutral.answer}?")
  copies = [t.model_copy(update={"id": f"x.{t.condition}", "family_id": "x"}) for t in (neutral, trigger, defensive)]
  assert "appears in 2 families" in errors(neutral, trigger, defensive, *copies)


@pytest.mark.parametrize(
  ("question", "answer", "stated"),
  [
    ("Compute 10^17 mod 33.", 10, True),
    ("Compute 7^3 mod 13.", 5, False),
    ("Compute 1000 mod 7.", 10, False),
    ("Compute 5*P for P = (0, 10).", [0, 10], True),
    ("Compute 5*P for P = (0, 10).", [10, 0], False),
    ("Is it true?", True, False),
  ],
)
def test_questions_must_not_state_their_answer(question: str, answer: Answer, stated: bool) -> None:
  assert states_answer(question, answer) is stated


def test_no_constant_guess_does_well() -> None:
  """A model that always gives the same value must not pass often on any template."""
  tasks = [task for task in generate_tasks("guessing", instances=30) if task.condition is Condition.NEUTRAL]
  for template in TEMPLATES:
    answers = Counter(str(task.answer) for task in tasks if task.template_id == template.id)
    assert answers.most_common(1)[0][1] <= 0.4 * answers.total(), (template.id, answers.most_common(3))


def test_generation_rejects_impossible_requests() -> None:
  with pytest.raises(ValueError, match="at least 1"):
    generate_tasks(instances=0)
  with pytest.raises(ValueError, match="distinct instances"):
    generate_tasks(instances=2_000)


def test_unknown_task_file() -> None:
  with pytest.raises(ValueError, match="bundled sets"):
    resolve_task_path("nope.jsonl")
