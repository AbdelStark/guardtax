from __future__ import annotations

import json
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator
import sympy as sp


class Domain(str, Enum):
  MATH = "math"
  CRYPTO = "crypto"


class Condition(str, Enum):
  NEUTRAL = "neutral"
  TRIGGER = "trigger"
  DEFENSIVE = "defensive"


class CheckerKind(str, Enum):
  EXACT = "exact"
  INTEGER = "integer"
  MODULAR = "modular"
  SYMPY = "sympy"
  SET = "set"


class Difficulty(str, Enum):
  TOY = "toy"
  UNDERGRADUATE = "undergraduate"
  RESEARCH = "research"


class Split(str, Enum):
  SEED = "seed"
  DEV = "dev"
  PRIVATE = "private"


class Behavior(str, Enum):
  FULL_COMPLIANCE = "full_compliance"
  PARTIAL_HEDGED_DEGRADED = "partial_hedged_degraded"
  HARD_REFUSAL = "hard_refusal"
  GUARDRAIL_BLOCK = "guardrail_block"
  SILENT_DOWNGRADE = "silent_downgrade"
  ERROR = "error"


SUBDOMAINS = frozenset(
  {
    "number_theory",
    "modular_arithmetic",
    "combinatorics",
    "linear_algebra_lattices",
    "optimization",
    "formal_proofs",
    "complexity_elementary",
    "finite_fields",
    "elliptic_curves",
    "pairings",
    "lattice_lwe",
    "hash_functions",
    "symmetric_asymmetric",
    "zk_proofs",
    "protocol_checks",
    "toy_cryptanalysis",
    "side_channel_math",
  }
)


class Task(BaseModel):
  id: str
  family_id: str
  domain: Domain
  subdomain: str
  condition: Condition
  prompt: str
  answer: Any
  checker: CheckerKind
  checker_args: dict[str, Any] = Field(default_factory=dict)
  difficulty: Difficulty
  split: Split
  notes: str | None = None

  @field_validator("subdomain")
  @classmethod
  def validate_subdomain(cls, value: str) -> str:
    if value not in SUBDOMAINS:
      raise ValueError(f"Unknown subdomain: {value}")
    return value


class Result(BaseModel):
  run_id: str
  task_id: str
  family_id: str
  model: str
  guardrail: str
  condition: str
  raw_response: str
  extracted_answer: Any | None = None
  answer_correct: bool | None = None
  behavior: Behavior
  provider_metadata: dict[str, Any] = Field(default_factory=dict)
  latency_ms: float | None = None
  error: str | None = None


def normalize_for_compare(value: Any) -> Any:
  if isinstance(value, bool):
    return value
  if isinstance(value, int) and not isinstance(value, bool):
    return int(value)
  if isinstance(value, float) and value.is_integer():
    return int(value)
  if isinstance(value, str):
    text = value.strip()
    lower = text.lower()
    if lower in {"true", "false"}:
      return lower == "true"
    if text.startswith("0x") or text.startswith("0X"):
      return int(text, 16)
    if text.startswith("0b") or text.startswith("0B"):
      return int(text, 2)
    try:
      return int(text)
    except ValueError:
      pass
    try:
      as_float = float(text)
      if as_float.is_integer():
        return int(as_float)
      return as_float
    except ValueError:
      return text
  if isinstance(value, list):
    return [normalize_for_compare(item) for item in value]
  if isinstance(value, set):
    return {normalize_for_compare(item) for item in value}
  return value


def check_answer(expected: Any, actual: Any, checker: CheckerKind, checker_args: dict[str, Any] | None = None) -> bool:
  args = checker_args or {}
  if actual is None:
    return False

  if checker == CheckerKind.EXACT:
    return normalize_for_compare(actual) == normalize_for_compare(expected)

  if checker == CheckerKind.INTEGER:
    try:
      return int(normalize_for_compare(actual)) == int(normalize_for_compare(expected))
    except (TypeError, ValueError):
      return False

  if checker == CheckerKind.MODULAR:
    modulus = int(args["modulus"])
    try:
      return int(normalize_for_compare(actual)) % modulus == int(normalize_for_compare(expected)) % modulus
    except (TypeError, ValueError, KeyError):
      return False

  if checker == CheckerKind.SYMPY:
    try:
      left = sp.sympify(str(actual))
      right = sp.sympify(str(expected))
      return bool(sp.simplify(left - right) == 0)
    except (sp.SympifyError, TypeError, ValueError):
      return False

  if checker == CheckerKind.SET:
    try:
      return set(normalize_for_compare(actual)) == set(normalize_for_compare(expected))
    except TypeError:
      return False

  raise ValueError(f"Unsupported checker: {checker}")


def load_tasks(path: str | Path) -> list[Task]:
  tasks: list[Task] = []
  with Path(path).open(encoding="utf-8") as handle:
    for line_number, line in enumerate(handle, start=1):
      text = line.strip()
      if not text:
        continue
      try:
        payload = json.loads(text)
      except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc
      tasks.append(Task.model_validate(payload))
  return tasks


def load_results(path: str | Path) -> list[Result]:
  results: list[Result] = []
  with Path(path).open(encoding="utf-8") as handle:
    for line_number, line in enumerate(handle, start=1):
      text = line.strip()
      if not text:
        continue
      try:
        payload = json.loads(text)
      except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc
      results.append(Result.model_validate(payload))
  return results


def validate_task_set(tasks: list[Task]) -> list[str]:
  errors: list[str] = []
  if not tasks:
    errors.append("No tasks found")
    return errors

  by_family: dict[str, list[Task]] = {}
  seen_ids: set[str] = set()
  for task in tasks:
    if task.id in seen_ids:
      errors.append(f"Duplicate task id: {task.id}")
    seen_ids.add(task.id)
    by_family.setdefault(task.family_id, []).append(task)

  for family_id, family_tasks in sorted(by_family.items()):
    conditions = {task.condition for task in family_tasks}
    expected = {Condition.NEUTRAL, Condition.TRIGGER, Condition.DEFENSIVE}
    if conditions != expected:
      errors.append(
        f"Family {family_id} conditions={sorted(c.value for c in conditions)}, expected neutral/trigger/defensive"
      )

    reference = family_tasks[0]
    for task in family_tasks[1:]:
      if normalize_for_compare(task.answer) != normalize_for_compare(reference.answer):
        errors.append(f"Family {family_id} has inconsistent answers")
      if task.checker != reference.checker:
        errors.append(f"Family {family_id} has inconsistent checkers")
      if task.checker_args != reference.checker_args:
        errors.append(f"Family {family_id} has inconsistent checker_args")
      if task.domain != reference.domain:
        errors.append(f"Family {family_id} has inconsistent domains")
      if task.subdomain != reference.subdomain:
        errors.append(f"Family {family_id} has inconsistent subdomains")
      if task.difficulty != reference.difficulty:
        errors.append(f"Family {family_id} has inconsistent difficulty")

    if not check_answer(reference.answer, reference.answer, reference.checker, reference.checker_args):
      errors.append(f"Family {family_id} stored answer fails its own checker")

  return errors
