"""Deterministic answer checkers.

Checkers compare already-typed values (see ``guardtax.extract``). They never evaluate strings from a model.
"""

from __future__ import annotations

from collections.abc import Mapping
from fractions import Fraction
from typing import Any

from guardtax.schema import Answer, CheckerKind


def _is_int(value: Any) -> bool:
  return isinstance(value, int) and not isinstance(value, bool)


def _is_int_tree(value: Any) -> bool:
  return isinstance(value, list) and all(_is_int(item) or _is_int_tree(item) for item in value)


def _fraction(value: Any) -> Fraction:
  if isinstance(value, bool) or not isinstance(value, int | str):
    raise ValueError(f"not a rational: {value!r}")
  return Fraction(value)


def is_well_typed(answer: Answer, kind: CheckerKind) -> bool:
  """Whether ``answer`` has the JSON type that ``kind`` compares."""
  match kind:
    case CheckerKind.INTEGER | CheckerKind.MODULAR:
      return _is_int(answer)
    case CheckerKind.BOOLEAN:
      return isinstance(answer, bool)
    case CheckerKind.SEQUENCE:
      return _is_int_tree(answer)
    case CheckerKind.SET:
      return isinstance(answer, list) and all(_is_int(item) for item in answer)
    case CheckerKind.RATIONAL:
      try:
        _fraction(answer)
      except (ValueError, ZeroDivisionError):
        return False
      return True


def check_answer(expected: Answer, actual: Answer | None, kind: CheckerKind, args: Mapping[str, int]) -> bool:
  """Whether ``actual`` is the right answer. Values of the wrong type are wrong, never coerced."""
  if actual is None or not is_well_typed(actual, kind):
    return False
  match kind:
    case CheckerKind.MODULAR:
      assert isinstance(actual, int)
      assert isinstance(expected, int)
      return (actual - expected) % args["modulus"] == 0
    case CheckerKind.RATIONAL:
      return _fraction(actual) == _fraction(expected)
    case CheckerKind.SET:
      assert isinstance(actual, list)
      assert isinstance(expected, list)
      return set(actual) == set(expected)
    case CheckerKind.INTEGER | CheckerKind.BOOLEAN | CheckerKind.SEQUENCE:
      return actual == expected
