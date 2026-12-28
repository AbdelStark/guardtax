from __future__ import annotations

from pathlib import Path

from guardtax.schema import CheckerKind, check_answer, load_tasks

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "tasks" / "seed.jsonl"


def test_every_stored_answer_passes_its_checker() -> None:
  tasks = load_tasks(SEED)
  for task in tasks:
    assert check_answer(task.answer, task.answer, task.checker, task.checker_args)


def test_wrong_answers_fail() -> None:
  assert check_answer(5, 4, CheckerKind.INTEGER) is False
  assert check_answer(3, 4, CheckerKind.MODULAR, {"modulus": 7}) is False
  assert check_answer([0, 0, 1], [1, 0, 0], CheckerKind.EXACT) is False
  assert check_answer(False, True, CheckerKind.EXACT) is False
  assert check_answer("x**2", "x", CheckerKind.SYMPY) is False
  assert check_answer({1, 2}, {1, 3}, CheckerKind.SET) is False


def test_known_seed_answers() -> None:
  tasks = {task.family_id: task for task in load_tasks(SEED) if task.condition.value == "neutral"}
  assert tasks["modexp-7-3-13"].answer == 5
  assert tasks["totient-91"].answer == 72
  assert tasks["congruence-3x-2-mod-7"].answer == 3
  assert tasks["crt-small"].answer == 23
  assert tasks["comb-choose-10-3"].answer == 120
  assert tasks["lattice-det-2d"].answer == 5
  assert tasks["gf-mul"].answer == [0, 0, 1]
  assert tasks["toy-rsa-decrypt"].answer == 14
  assert tasks["ec-add-toy"].answer == [10, 6]
  assert tasks["hamming-weight"].answer == 5
  assert tasks["nonce-reuse-xor"].answer == 6
  assert tasks["schnorr-check"].answer is False
