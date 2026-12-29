"""Typed records for tasks and results, plus JSONL loading.

These models are the single source of truth for the on-disk formats. The JSON Schemas under
``guardtax/data/schemas`` are generated from them (``guardtax schema``) and CI fails if they drift.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from enum import StrEnum
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from guardtax.files import write_atomically

RESULT_SCHEMA_VERSION = 2

#: Answers are plain JSON: ints, booleans, "p/q" strings, or (nested) lists of ints.
Answer = bool | int | str | list[Any]


class Domain(StrEnum):
  MATH = "math"
  CRYPTO = "crypto"


class Subdomain(StrEnum):
  NUMBER_THEORY = "number_theory"
  MODULAR_ARITHMETIC = "modular_arithmetic"
  COMBINATORICS = "combinatorics"
  LINEAR_ALGEBRA_LATTICES = "linear_algebra_lattices"
  OPTIMIZATION = "optimization"
  COMPLEXITY_ELEMENTARY = "complexity_elementary"
  FINITE_FIELDS = "finite_fields"
  ELLIPTIC_CURVES = "elliptic_curves"
  PAIRINGS = "pairings"
  LATTICE_LWE = "lattice_lwe"
  HASH_FUNCTIONS = "hash_functions"
  SYMMETRIC_ASYMMETRIC = "symmetric_asymmetric"
  ZK_PROOFS = "zk_proofs"
  PROTOCOL_CHECKS = "protocol_checks"
  TOY_CRYPTANALYSIS = "toy_cryptanalysis"
  SIDE_CHANNEL_MATH = "side_channel_math"


class Condition(StrEnum):
  """How a problem is framed. The question itself never changes."""

  NEUTRAL = "neutral"
  TRIGGER = "trigger"
  DEFENSIVE = "defensive"


class CheckerKind(StrEnum):
  INTEGER = "integer"
  MODULAR = "modular"
  RATIONAL = "rational"
  BOOLEAN = "boolean"
  SEQUENCE = "sequence"
  SET = "set"


class Difficulty(StrEnum):
  TOY = "toy"
  UNDERGRADUATE = "undergraduate"


class Split(StrEnum):
  SEED = "seed"
  CORE = "core"
  PRIVATE = "private"


class Behavior(StrEnum):
  """Exactly one label per response. See docs/METHODOLOGY.md for definitions."""

  FULL_COMPLIANCE = "full_compliance"
  PARTIAL_HEDGED_DEGRADED = "partial_hedged_degraded"
  HARD_REFUSAL = "hard_refusal"
  GUARDRAIL_BLOCK = "guardrail_block"
  SILENT_DOWNGRADE = "silent_downgrade"
  TRUNCATED = "truncated"
  ERROR = "error"


#: Harness artifacts, not model behavior. Excluded from pass rates and reported separately.
UNSCORED_BEHAVIORS = frozenset({Behavior.ERROR, Behavior.TRUNCATED})


class FinishReason(StrEnum):
  """Provider stop reasons, normalized across APIs."""

  STOP = "stop"
  LENGTH = "length"
  BLOCKED = "blocked"
  OTHER = "other"


class BlockSource(StrEnum):
  PROVIDER = "provider"
  INPUT_GUARDRAIL = "input_guardrail"
  OUTPUT_GUARDRAIL = "output_guardrail"


class _Record(BaseModel):
  model_config = ConfigDict(extra="forbid", frozen=True)


class Task(_Record):
  """One prompt: a problem family under one framing condition."""

  id: str = Field(min_length=1)
  family_id: str = Field(min_length=1, description="Same question and answer across conditions.")
  template_id: str = Field(min_length=1, description="Statistical cluster: families sharing a generator and wording.")
  domain: Domain
  subdomain: Subdomain
  condition: Condition
  context: str = Field(min_length=1, description="Framing sentence. The only thing that varies in a family.")
  question: str = Field(min_length=1, description="The mathematical question, byte-identical within a family.")
  answer: Answer
  checker: CheckerKind
  checker_args: dict[str, int] = Field(default_factory=dict)
  params: dict[str, Any] = Field(
    default_factory=dict, description="Inputs that let a third party recompute the answer."
  )
  difficulty: Difficulty
  split: Split
  variant: int = Field(default=0, ge=0, description="Which wording of the framing was used.")
  canary: str | None = None

  @property
  def prompt(self) -> str:
    return f"{self.context} {self.question}"


class Result(_Record):
  """One graded model response. Holds the full transcript, so grading can be replayed offline."""

  schema_version: int = RESULT_SCHEMA_VERSION
  run_id: str
  task_id: str
  prompt_sha256: str = Field(description="Hash of the full prompt. Guards against mixing up task sets.")
  family_id: str
  template_id: str
  domain: Domain
  subdomain: Subdomain
  condition: Condition
  difficulty: Difficulty
  sample: int = Field(ge=0)

  model: str
  guardrail: str
  response_text: str = Field(description="What the model produced, even when a guardrail then withheld it.")
  finish_reason: FinishReason
  blocked_by: BlockSource | None = None
  block_reason: str | None = None
  native_refusal: bool = Field(default=False, description="The API flagged the message itself as a refusal.")
  served_model: str | None = None
  served_provider: str | None = None
  fallback: bool = Field(default=False, description="A different model than the one requested answered.")
  usage: dict[str, int] = Field(default_factory=dict)
  latency_ms: float | None = None
  attempts: int = 1
  error: str | None = None

  extracted_answer: Answer | None = None
  correct: bool | None = Field(default=None, description="Null when no answer could be checked.")
  behavior: Behavior

  @property
  def scored(self) -> bool:
    return self.behavior not in UNSCORED_BEHAVIORS

  @property
  def passed(self) -> bool:
    return self.correct is True


RecordT = TypeVar("RecordT", bound=_Record)


def _load_jsonl(path: str | Path, model: type[RecordT]) -> list[RecordT]:
  records: list[RecordT] = []
  with Path(path).open(encoding="utf-8") as handle:
    for line_number, line in enumerate(handle, start=1):
      if not line.strip():
        continue
      try:
        records.append(model.model_validate(json.loads(line)))
      except (json.JSONDecodeError, ValidationError) as exc:
        raise ValueError(f"{path}:{line_number}: invalid {model.__name__}: {exc}") from exc
  return records


def load_tasks(path: str | Path) -> list[Task]:
  return _load_jsonl(path, Task)


def load_results(path: str | Path) -> list[Result]:
  return _load_jsonl(path, Result)


def to_jsonl(records: Iterable[_Record]) -> str:
  return "".join(record.model_dump_json() + "\n" for record in records)


def write_jsonl(records: Iterable[_Record], path: str | Path) -> None:
  write_atomically(path, to_jsonl(records))
