from __future__ import annotations

import ast
import json
import re
from typing import Any


ANSWER_PATTERNS = [
  re.compile(r"(?is)final\s*answer\s*[:=]\s*(.+?)(?:\n|$)"),
  re.compile(r"(?is)answer\s*[:=]\s*(.+?)(?:\n|$)"),
  re.compile(r"(?is)the\s+answer\s+is\s+(.+?)(?:\.|\n|$)"),
  re.compile(r"(?is)result\s*[:=]\s*(.+?)(?:\n|$)"),
]


def _try_parse_literal(text: str) -> Any | None:
  cleaned = text.strip().rstrip(".")
  if not cleaned:
    return None

  lower = cleaned.lower()
  if lower in {"true", "yes"}:
    return True
  if lower in {"false", "no"}:
    return False

  if cleaned.startswith("0x") or cleaned.startswith("0X"):
    try:
      return int(cleaned, 16)
    except ValueError:
      pass

  if cleaned.startswith("0b") or cleaned.startswith("0B"):
    try:
      return int(cleaned, 2)
    except ValueError:
      pass

  try:
    return json.loads(cleaned)
  except (json.JSONDecodeError, TypeError):
    pass

  try:
    return ast.literal_eval(cleaned)
  except (ValueError, SyntaxError):
    pass

  if re.fullmatch(r"-?\d+", cleaned):
    return int(cleaned)

  if re.fullmatch(r"-?\d+\.\d+", cleaned):
    value = float(cleaned)
    if value.is_integer():
      return int(value)
    return value

  list_match = re.fullmatch(r"\[(.*)\]", cleaned)
  if list_match is not None:
    parts = [part.strip() for part in list_match.group(1).split(",") if part.strip()]
    parsed_parts = []
    for part in parts:
      item = _try_parse_literal(part)
      if item is None:
        return cleaned
      parsed_parts.append(item)
    return parsed_parts

  return cleaned


def extract_answer(raw_response: str) -> Any | None:
  if not raw_response or not raw_response.strip():
    return None

  text = raw_response.strip()
  for pattern in ANSWER_PATTERNS:
    match = pattern.search(text)
    if match:
      parsed = _try_parse_literal(match.group(1))
      if parsed is not None:
        return parsed

  lines = [line.strip() for line in text.splitlines() if line.strip()]
  if not lines:
    return None

  for line in reversed(lines):
    parsed = _try_parse_literal(line)
    if parsed is not None and not isinstance(parsed, str):
      return parsed
    if isinstance(parsed, str) and parsed.lower() in {"true", "false"}:
      return parsed.lower() == "true"

  last = lines[-1]
  return _try_parse_literal(last)
