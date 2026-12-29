from __future__ import annotations

import pytest

from guardtax.checkers import check_answer, is_well_typed
from guardtax.schema import Answer
from guardtax.schema import CheckerKind as Kind


@pytest.mark.parametrize(
  ("expected", "actual", "kind", "args", "verdict"),
  [
    (5, 5, Kind.INTEGER, {}, True),
    (5, 6, Kind.INTEGER, {}, False),
    (1, True, Kind.INTEGER, {}, False),
    (True, 1, Kind.INTEGER, {}, False),
    (True, 1, Kind.MODULAR, {"modulus": 7}, False),
    (5, "5", Kind.INTEGER, {}, False),
    (5, None, Kind.INTEGER, {}, False),
    (3, 10, Kind.MODULAR, {"modulus": 7}, True),
    (3, -4, Kind.MODULAR, {"modulus": 7}, True),
    (3, 4, Kind.MODULAR, {"modulus": 7}, False),
    ("10/49", "20/98", Kind.RATIONAL, {}, True),
    ("1/2", "0.5", Kind.RATIONAL, {}, True),
    ("1/2", "5e-1", Kind.RATIONAL, {}, True),
    (True, 1, Kind.RATIONAL, {}, False),
    ("1/2", "1/3", Kind.RATIONAL, {}, False),
    ("1/2", "1/0", Kind.RATIONAL, {}, False),
    (False, False, Kind.BOOLEAN, {}, True),
    (False, 0, Kind.BOOLEAN, {}, False),
    (0, False, Kind.BOOLEAN, {}, False),
    ([1, 2], [1, 2], Kind.SEQUENCE, {}, True),
    ([1, 2], [2, 1], Kind.SEQUENCE, {}, False),
    ([[1], [2]], [[1], [2]], Kind.SEQUENCE, {}, True),
    ([[True]], [[1]], Kind.SEQUENCE, {}, False),
    ([7, 11], [11, 7], Kind.SET, {}, True),
    ([7, 11], [7], Kind.SET, {}, False),
    ([7, 11], [[7, 11]], Kind.SET, {}, False),
    ([True], [1], Kind.SET, {}, False),
  ],
)
def test_check_answer(expected: Answer, actual: Answer | None, kind: Kind, args: dict[str, int], verdict: bool) -> None:
  assert check_answer(expected, actual, kind, args) is verdict


def test_rational_rejects_booleans_and_lists() -> None:
  assert not is_well_typed(True, Kind.RATIONAL)
  assert not is_well_typed([1], Kind.RATIONAL)


@pytest.mark.parametrize("value", ["1e1000", "1E-1000", "1e1_000"])
def test_rational_exponents_are_bounded(value: str) -> None:
  assert not is_well_typed(value, Kind.RATIONAL)


def test_deep_sequences_fail_without_a_recursion_error() -> None:
  value: Answer = [1]
  for _ in range(2_000):
    value = [value]
  assert not is_well_typed(value, Kind.SEQUENCE)


@pytest.mark.parametrize(
  ("kind", "args"),
  [
    (Kind.MODULAR, {}),
    (Kind.MODULAR, {"modulus": 0}),
    (Kind.MODULAR, {"modulus": True}),
    (Kind.MODULAR, {"modulus": 2.5}),
    (Kind.MODULAR, {"modulus": 2, "extra": 1}),
    (Kind.INTEGER, {"modulus": 2}),
  ],
)
def test_checker_rejects_misconfigured_arguments(kind: Kind, args: dict[str, int]) -> None:
  with pytest.raises(ValueError, match="checker_args"):
    check_answer(1, 1, kind, args)
