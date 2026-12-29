"""Deterministic answer checkers.

Checkers compare already-typed values (see ``guardtax.extract``). They never evaluate strings from a model.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from fractions import Fraction
from typing import Any

from guardtax.schema import Answer, CheckerKind, is_integer_tree


def _is_int(value: Any) -> bool:
  return isinstance(value, int) and not isinstance(value, bool)


def _fraction(value: Any) -> Fraction:
  if isinstance(value, bool) or not isinstance(value, int | str):
    raise ValueError("A rational must be an integer or a numeric string")
  # Fraction constructs a power of ten from the exponent, even on a very short input.
  if isinstance(value, str) and (len(value) > 1_000 or re.search(r"[eE][+-]?\d{4}", value.replace("_", ""))):
    raise ValueError("Rational values are limited to 1,000 characters and three exponent digits")
  return Fraction(value)


def is_well_typed(answer: Answer, kind: CheckerKind) -> bool:
  """Whether ``answer`` has the JSON type that ``kind`` compares."""
  match kind:
    case CheckerKind.INTEGER | CheckerKind.MODULAR:
      return _is_int(answer)
    case CheckerKind.BOOLEAN:
      return isinstance(answer, bool)
    case CheckerKind.SEQUENCE:
      return is_integer_tree(answer)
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
  if kind is CheckerKind.MODULAR:
    modulus = args.get("modulus", 0)
    if len(args) != 1 or not _is_int(modulus) or modulus < 2:
      raise ValueError("The modular checker needs only an integer modulus of at least 2 in checker_args")
  elif args:
    raise ValueError("Only the modular checker accepts checker_args")
  if actual is None or not is_well_typed(actual, kind) or not is_well_typed(expected, kind):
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
