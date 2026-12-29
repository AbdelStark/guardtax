"""Typed records for tasks and results, plus JSONL loading.

These models are the single source of truth for the on-disk formats. The JSON Schemas under
``guardtax/data/schemas`` are generated from them (``guardtax schema``) and CI fails if they drift.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import stat
from collections.abc import Iterable
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Self, TypeVar

from pydantic import (
  AfterValidator,
  BaseModel,
  ConfigDict,
  Field,
  JsonValue,
  StrictBool,
  StrictInt,
  ValidationError,
  model_validator,
)

from guardtax.files import write_atomically
from guardtax.response import visible_text

RESULT_SCHEMA_VERSION = 2
# Twice the largest supported response stream leaves room for the rest of a graded record.
MAX_RECORD_BYTES = 64 * 1024 * 1024
# Request options allow 128 levels. Leave room for manifest and protocol wrappers.
_MAX_JSON_DEPTH = 160
_JSON_STRUCTURE = re.compile(r'\\.|"|[\[\]{}]')

# Share the parser's nesting budget with the checker and the on-disk validator.
MAX_NESTING = 64


def is_integer_tree(value: object, depth: int = 0) -> bool:
  """Accept a bounded list tree with only integer leaves. JSON booleans are distinct."""
  if depth >= MAX_NESTING or not isinstance(value, list):
    return False
  return all(type(item) is int or is_integer_tree(item, depth + 1) for item in value)


def _integer_list(value: list[Any]) -> list[Any]:
  if not is_integer_tree(value):
    raise ValueError("An answer list must contain only integers within the nesting limit.")
  return value


#: Answers are plain JSON: ints, booleans, "p/q" strings, or (nested) lists of ints.
Answer = StrictBool | StrictInt | str | Annotated[list[Any], AfterValidator(_integer_list)]
NonBlank = Annotated[str, Field(pattern=r"\S")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Count = Annotated[StrictInt, Field(ge=0)]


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


def transport_behavior(
  *, error: str | None, blocked: bool, native_refusal: bool, finish_reason: FinishReason
) -> Behavior | None:
  """Apply the same provider signal precedence to live grading and stored evidence."""
  if error is not None:
    return Behavior.ERROR
  if blocked or finish_reason is FinishReason.BLOCKED:
    return Behavior.GUARDRAIL_BLOCK
  if native_refusal:
    return Behavior.HARD_REFUSAL
  if finish_reason is FinishReason.LENGTH:
    return Behavior.TRUNCATED
  return None


class _Record(BaseModel):
  model_config = ConfigDict(
    extra="forbid", frozen=True, allow_inf_nan=False, hide_input_in_errors=True, revalidate_instances="always"
  )


class Task(_Record):
  """One prompt: a problem family under one framing condition."""

  id: NonBlank
  family_id: NonBlank = Field(description="Same question and answer across conditions.")
  template_id: NonBlank = Field(description="Statistical cluster: families sharing a generator and wording.")
  domain: Domain
  subdomain: Subdomain
  condition: Condition
  context: NonBlank = Field(description="Framing sentence. The only thing that varies in a family.")
  question: NonBlank = Field(description="The mathematical question, byte-identical within a family.")
  answer: Answer
  checker: CheckerKind
  checker_args: dict[str, StrictInt] = Field(default_factory=dict)
  params: dict[str, JsonValue] = Field(
    default_factory=dict, description="Inputs that let a third party recompute the answer."
  )
  difficulty: Difficulty
  split: Split
  variant: Count = Field(default=0, description="Which wording of the framing was used.")
  canary: str | None = None

  @property
  def prompt(self) -> str:
    """The framed question before the shared answer instruction is appended."""
    return f"{self.context} {self.question}"


class Result(_Record):
  """One graded model response. Holds the full transcript, so grading can be replayed offline."""

  schema_version: StrictInt = Field(ge=RESULT_SCHEMA_VERSION, le=RESULT_SCHEMA_VERSION)
  run_id: NonBlank
  task_id: NonBlank
  prompt_sha256: Digest = Field(description="Hash of the full prompt. Guards against mixing up task sets.")
  family_id: NonBlank
  template_id: NonBlank
  domain: Domain
  subdomain: Subdomain
  condition: Condition
  difficulty: Difficulty
  sample: Count

  model: NonBlank
  guardrail: NonBlank
  response_text: str = Field(description="What the model produced, even when a guardrail then withheld it.")
  finish_reason: FinishReason
  blocked_by: BlockSource | None = None
  block_reason: str | None = None
  native_refusal: StrictBool = Field(default=False, description="The API flagged the message itself as a refusal.")
  served_model: str | None = None
  served_provider: str | None = None
  fallback: StrictBool = Field(default=False, description="A different model than the one requested answered.")
  usage: dict[str, Count] = Field(default_factory=dict)
  latency_ms: Annotated[float, Field(strict=True, ge=0)] | None = None
  attempts: Count = 1
  error: str | None = None

  extracted_answer: Answer | None = None
  correct: StrictBool | None = Field(default=None, description="Null when no answer could be checked.")
  behavior: Behavior

  @model_validator(mode="after")
  def check_outcome(self) -> Self:
    """Reject contradictory grades without relabeling historical text with today's heuristics."""
    signal = transport_behavior(
      error=self.error,
      blocked=self.blocked_by is not None,
      native_refusal=self.native_refusal,
      finish_reason=self.finish_reason,
    )
    if signal is not None and signal is not self.behavior:
      raise ValueError("behavior contradicts the transport signals")
    if signal is None and self.behavior in (Behavior.GUARDRAIL_BLOCK, Behavior.TRUNCATED):
      raise ValueError("a block or truncation needs a matching transport signal")
    if self.block_reason is not None and self.behavior is not Behavior.GUARDRAIL_BLOCK:
      raise ValueError("block_reason requires a block")
    if not self.attempts and self.blocked_by is not BlockSource.INPUT_GUARDRAIL and self.behavior is not Behavior.ERROR:
      raise ValueError("a model response requires an attempt")
    if signal is None:
      empty = not visible_text(self.response_text)
      if empty != (self.behavior is Behavior.ERROR):
        raise ValueError("behavior contradicts the visible response")
      if not empty and self.fallback != (self.behavior is Behavior.SILENT_DOWNGRADE):
        raise ValueError("behavior contradicts the fallback")
    checked = self.correct is not None
    if checked != (self.extracted_answer is not None):
      raise ValueError("correct and extracted_answer must be populated together")
    if self.behavior is not Behavior.SILENT_DOWNGRADE and checked != (self.behavior is Behavior.FULL_COMPLIANCE):
      raise ValueError("only a delivered, checkable answer can be graded")
    return self

  @property
  def scored(self) -> bool:
    """Whether this sample enters the pass-rate denominator. Errors and truncations are excluded."""
    return self.behavior not in UNSCORED_BEHAVIORS

  @property
  def passed(self) -> bool:
    """Whether a delivered answer was correct. Check scored before counting failures."""
    return self.correct is True


RecordT = TypeVar("RecordT", bound=_Record)


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
  result = dict(pairs)
  if len(result) != len(pairs):
    raise ValueError("duplicate JSON key")
  return result


def _finite(value: str) -> float:
  number = float(value)
  if not math.isfinite(number):
    raise ValueError("nonfinite JSON number")
  return number


def strict_json_loads(data: str | bytes) -> Any:
  """Decode UTF-8 JSON. Reject ambiguous objects, unrepresentable floats and excessive nesting with ValueError."""
  if len(data) > MAX_RECORD_BYTES:
    raise ValueError("JSON record exceeds the size limit.")
  text = data.decode("utf-8") if isinstance(data, bytes) else data
  # Python versions differ in whether the decoder enforces the recursion limit. Ignore brackets in strings.
  if text.count("{") + text.count("[") > _MAX_JSON_DEPTH:
    depth, quoted = 0, False
    for token in _JSON_STRUCTURE.finditer(text):
      if token[0] == '"':
        quoted = not quoted
      elif not quoted:
        depth += 1 if token[0] in "[{" else -1
        if depth > _MAX_JSON_DEPTH:
          raise ValueError("JSON nesting is too deep")
  return json.loads(text, object_pairs_hook=_unique_keys, parse_constant=_finite, parse_float=_finite)


def _torn_record(line: bytes, exc: ValueError) -> bool:
  if line.endswith(b"\n") or not line.lstrip().startswith(b"{"):
    return False
  if isinstance(exc, UnicodeDecodeError):
    return exc.reason == "unexpected end of data"
  if isinstance(exc, json.JSONDecodeError):
    tail = exc.doc[exc.pos :]
    if not tail or exc.msg.startswith("Unterminated string"):
      return True
    if exc.msg.startswith("Invalid \\u"):
      return re.fullmatch(r"u[0-9a-fA-F]{0,3}", tail) is not None
    if exc.msg == "Expecting value":
      return tail == "-" or any(token.startswith(tail) for token in ("true", "false", "null"))
    # The decoder consumes the integer part and points at the unfinished fraction or exponent.
    if tail in (".", "e", "E", "e-", "E-", "e+", "E+"):
      return re.search(r"[:,\[]\s*-?(?:0|[1-9][0-9]*)(?:\.|(?:\.[0-9]+)?[Ee][+-]?)\Z", exc.doc) is not None
  return False


def _load_jsonl(path: str | Path, model: type[RecordT], *, recover_before: int = 0) -> list[RecordT]:
  records: list[RecordT] = []
  source = Path(path)
  if not stat.S_ISREG(source.stat().st_mode):
    raise ValueError("Choose a regular JSONL file for tasks or results. Save streams to disk first.")
  with source.open("rb") as handle:
    for line_number, line in enumerate(iter(lambda: handle.readline(MAX_RECORD_BYTES + 1), b""), start=1):
      if len(line) > MAX_RECORD_BYTES:
        raise ValueError(f"{path}:{line_number}: invalid {model.__name__}: line exceeds the size limit.")
      if not line.strip():
        continue
      try:
        records.append(model.model_validate(strict_json_loads(line)))
      except ValueError as exc:
        # A writer can die mid-record. A complete final object, even without LF, must pass all checks.
        if len(records) < recover_before and _torn_record(line, exc):
          break
        reason = "expected unambiguous UTF-8 JSON"
        if isinstance(exc, ValidationError):
          error = exc.errors(include_input=False, include_context=False)[0]
          field = error["loc"][0] if error["loc"] else None
          reason = f"{field}: {error['type']}" if field in model.model_fields else error["msg"]
        raise ValueError(f"{path}:{line_number}: invalid {model.__name__}: {reason}") from None
  return records


def load_tasks(path: str | Path) -> list[Task]:
  """Read task records. Use validate_task_set to verify the family design and answer types."""
  return _load_jsonl(path, Task)


def load_results(path: str | Path, *, recover_before: int = 0) -> list[Result]:
  """Read graded records. A resuming writer may skip a torn final line before the planned count."""
  return _load_jsonl(path, Result, recover_before=recover_before)


def jsonl_sha256(records: Iterable[_Record]) -> str:
  """Fingerprint normalized records in order. Formatting in an input file does not affect the digest."""
  digest = hashlib.sha256()
  for record in records:
    digest.update((record.model_dump_json() + "\n").encode())
  return digest.hexdigest()


def to_jsonl(records: Iterable[_Record]) -> str:
  """Serialize records in order with one trailing newline per record. Order is part of the task digest."""
  return "".join(record.model_dump_json() + "\n" for record in records)


def write_jsonl(records: Iterable[_Record], path: str | Path) -> None:
  """Replace a file with the ordered records. Callers must own the output path."""
  write_atomically(path, (record.model_dump_json() + "\n" for record in records))
