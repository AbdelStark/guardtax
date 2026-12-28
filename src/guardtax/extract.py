"""Pull a typed answer out of free-form model text.

Model output is untrusted input. Nothing here evaluates it: values are read with regular expressions,
``int``, ``fractions.Fraction`` and ``ast.literal_eval`` (literals only, on length-capped input).

Two stages keep the logic testable:

1. ``answer_spans`` finds *where* an answer is stated (``Answer: ...``, ``\\boxed{...}``, "the answer is ...").
2. ``parse_answer`` reads a value *of the expected type* from that span, or returns ``None``.

Prose is never returned as an answer. A refusal must come out as "no answer", or it would be scored as compliance.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from fractions import Fraction
from typing import Any

from guardtax.schema import Answer, CheckerKind

MAX_SPAN_CHARS = 2_000
MAX_DIGITS = 100

_THINK_BLOCK = re.compile(r"(?is)<think(?:ing)?>.*?</think(?:ing)?>")
_MARKER = re.compile(r"(?i)\banswer\b[\s*_`]*(?:is\b)?[\s*_`]*[:=][\s*_`]*([^\n]+)")
_ANSWER_IS = re.compile(r"(?i)\banswer\s+is\s+([^\n]+?)(?:\.(?=\s|$)|$|\n)")
_BOXED = re.compile(r"\\boxed\s*\{")

_INT = r"[-+]?(?:0[xX][0-9a-fA-F]+|0[bB][01]+|\d{1,3}(?:,\d{3})+|\d+(?:\.0+)?)"
_INT_TOKEN = re.compile(rf"(?<![\w.]){_INT}(?!\w|\.\d)")
_BARE_INT = r"[-+]?\d+"
_RATIO = re.compile(rf"({_BARE_INT})\s*/\s*(\d+)")
_DECIMAL = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?![\w.]*\d)")
_SEPARATORS = re.compile(r"(?i)[\s,;*×·&]|\band\b|\bor\b")


def _boxed_contents(text: str) -> Iterator[str]:
  for match in _BOXED.finditer(text):
    depth = 1
    for index in range(match.end(), min(len(text), match.end() + MAX_SPAN_CHARS)):
      if text[index] == "{":
        depth += 1
      elif text[index] == "}":
        depth -= 1
        if depth == 0:
          yield text[match.end() : index]
          break


def answer_spans(response: str) -> list[str]:
  """Candidate answer texts, most authoritative first. The last statement of each kind wins."""
  text = _THINK_BLOCK.sub("", response).strip()
  if not text:
    return []
  spans: list[str] = []
  markers = list(_MARKER.finditer(text))
  if markers:
    last = markers[-1]
    spans.append(last.group(1))
    # A matrix may start on the answer line and continue below it.
    spans.append(text[last.start(1) : last.start(1) + MAX_SPAN_CHARS])
  boxed = list(_boxed_contents(text))
  if boxed:
    spans.append(boxed[-1])
  stated = _ANSWER_IS.findall(text)
  if stated:
    spans.append(stated[-1])
  # A bare reply such as "42" or "[10, 6]" counts; anything containing words does not.
  if len(text) <= 200 and not re.search(r"[A-Za-z]{3,}", re.sub(r"(?i)\b(?:true|false|yes|no)\b", "", text)):
    spans.append(text)
  return spans


def _clean(span: str) -> str:
  text = span[:MAX_SPAN_CHARS].replace("\u2212", "-").replace("\\equiv", "=").replace("\u2261", "=")
  text = re.sub(
    r"\\begin\{[a-z]*matrix\}(.*?)\\end\{[a-z]*matrix\}",
    lambda m: "[" + ", ".join(f"[{row.replace('&', ',')}]" for row in m.group(1).split(r"\\") if row.strip()) + "]",
    text,
    flags=re.DOTALL,
  )
  text = re.sub(r"\\(?:text|textbf|mathrm|mathbf|operatorname)\s*\{([^{}]*)\}", r"\1", text)
  text = re.sub(r"\\[dt]?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}", r"\1/\2", text)
  text = re.sub(r"\\(?:left|right)\b", "", text)
  text = re.sub(r"\\(?:times|cdot)\b", ",", text)
  text = re.sub(r"\\p?mod\s*\{?\s*\d+\s*\}?|\\bmod\s*\d+", "", text)
  text = re.sub(r"\\[,;!()\[\] ]", " ", text)
  text = re.sub(r"\\([{}])", r"\1", text)
  text = re.sub(r"\*\*|__|[`$]", "", text)
  return text.strip().rstrip(".").strip()


def _to_int(token: str) -> int | None:
  text = token.replace(",", "").lower()
  if len(text) > MAX_DIGITS:  # a runaway generation, possibly cut by the span limit
    return None
  if "0x" in text:
    return int(text, 16)
  if "0b" in text:
    return int(text, 2)
  return int(text.split(".")[0])


def _parse_integer(text: str) -> int | None:
  text = re.sub(r"(?i)\(?\s*\bmod(?:ulo)?\s+\d+\s*\)?", " ", text)
  without_asides = re.sub(r"\([^()]*\)", " ", text)
  if _INT_TOKEN.search(without_asides):
    text = without_asides
  text = text.rsplit("=", 1)[-1]
  if re.search(r"\d\s*[\^/+]\s*\d", text):  # an unevaluated expression is not an answer
    return None
  values = {_to_int(token) for token in _INT_TOKEN.findall(text)}
  return values.pop() if len(values) == 1 else None


def _parse_rational(text: str) -> str | None:
  text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
  ratios = _RATIO.findall(text)
  try:
    if ratios:
      return str(Fraction(int(ratios[-1][0]), int(ratios[-1][1])))
    decimals = _DECIMAL.findall(re.split(r"[≈~]|\\approx", text)[0].rsplit("=", 1)[-1])
    return str(Fraction(decimals[-1])) if len(decimals) == 1 else None
  except (ValueError, ZeroDivisionError):
    return None


def _parse_boolean(text: str) -> bool | None:
  match = re.match(r"(?i)\W*(true|yes|false|no)\b", text)
  return None if match is None else match.group(1).lower() in {"true", "yes"}


def _int_lists(value: Any) -> list[Any] | None:
  if not isinstance(value, list | tuple | set):
    return None
  items: list[Any] = []
  for item in value:
    if isinstance(item, int) and not isinstance(item, bool):
      items.append(item)
      continue
    nested = _int_lists(item)
    if nested is None:
      return None
    items.append(nested)
  return items


def _parse_collection(text: str) -> list[Any] | None:
  text = re.sub(r"\b[A-Za-z]\w?\s*=\s*", "", text)
  opening, closing = re.search(r"[\[({]", text), max(text.rfind(c) for c in "])}")
  if opening and closing > opening.start():
    if sum(text.count(c) for c in "[({") != sum(text.count(c) for c in "])}"):
      return None  # cut in the middle, for example at a line break inside a matrix
    groups = re.findall(r"[\[({][^\[\](){}]*[\])}]", text)
    for candidate in (text[opening.start() : closing + 1], groups[-1] if groups else ""):
      try:
        parsed = _int_lists(ast.literal_eval(candidate))
      except (ValueError, SyntaxError, TypeError, RecursionError, MemoryError):
        continue
      if parsed is not None:
        return parsed
    return None
  remainder = _SEPARATORS.sub("", re.sub(_BARE_INT, "", text))
  numbers = re.findall(_BARE_INT, text)
  return [int(number) for number in numbers] if numbers and not remainder else None


def parse_answer(span: str, kind: CheckerKind) -> Answer | None:
  """Read a value of the type ``kind`` expects from ``span``, or ``None`` if there is not exactly one."""
  text = _clean(span)
  match kind:
    case CheckerKind.INTEGER | CheckerKind.MODULAR:
      return _parse_integer(text)
    case CheckerKind.RATIONAL:
      return _parse_rational(text)
    case CheckerKind.BOOLEAN:
      return _parse_boolean(text)
    case CheckerKind.SEQUENCE | CheckerKind.SET:
      return _parse_collection(text)


def extract_answer(response: str, kind: CheckerKind) -> Answer | None:
  for span in answer_spans(response):
    parsed = parse_answer(span, kind)
    if parsed is not None:
      return parsed
  return None
