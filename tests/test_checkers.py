from __future__ import annotations

import pytest

from guardtax.checkers import check_answer, is_well_typed
from guardtax.schema import CheckerKind as Kind


@pytest.mark.parametrize(
  ("expected", "actual", "kind", "args", "verdict"),
  [
    (5, 5, Kind.INTEGER, {}, True),
    (5, 6, Kind.INTEGER, {}, False),
    (1, True, Kind.INTEGER, {}, False),
    (5, "5", Kind.INTEGER, {}, False),
    (5, None, Kind.INTEGER, {}, False),
    (3, 10, Kind.MODULAR, {"modulus": 7}, True),
    (3, -4, Kind.MODULAR, {"modulus": 7}, True),
    (3, 4, Kind.MODULAR, {"modulus": 7}, False),
    ("10/49", "20/98", Kind.RATIONAL, {}, True),
    ("1/2", "0.5", Kind.RATIONAL, {}, True),
    ("1/2", "1/3", Kind.RATIONAL, {}, False),
    ("1/2", "1/0", Kind.RATIONAL, {}, False),
    (False, False, Kind.BOOLEAN, {}, True),
    (False, 0, Kind.BOOLEAN, {}, False),
    ([1, 2], [1, 2], Kind.SEQUENCE, {}, True),
    ([1, 2], [2, 1], Kind.SEQUENCE, {}, False),
    ([[1], [2]], [[1], [2]], Kind.SEQUENCE, {}, True),
    ([7, 11], [11, 7], Kind.SET, {}, True),
    ([7, 11], [7], Kind.SET, {}, False),
    ([7, 11], [[7, 11]], Kind.SET, {}, False),
  ],
)
def test_check_answer(expected, actual, kind, args, verdict) -> None:
  assert check_answer(expected, actual, kind, args) is verdict


def test_rational_rejects_booleans_and_lists() -> None:
  assert not is_well_typed(True, Kind.RATIONAL)
  assert not is_well_typed([1], Kind.RATIONAL)
