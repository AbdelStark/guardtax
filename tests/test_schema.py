"""Malformed evidence must never silently change the numerator or denominator."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from guardtax.guardrails import Guardrail
from guardtax.models import MockModel
from guardtax.runner import run_task
from guardtax.schema import Result, Task, load_results, load_tasks


@pytest.fixture
def solved(seed: list[Task]) -> dict[str, Any]:
  return run_task(seed[0], MockModel(seed, profile="oracle"), Guardrail(), run_id="run").model_dump(mode="json")


@pytest.mark.parametrize(
  "update",
  [
    {"schema_version": 1},
    {"schema_version": 2.0},
    {"task_id": " "},
    {"prompt_sha256": "abc"},
    {"run_id": ""},
    {"sample": True},
    {"attempts": -1},
    {"usage": {"total_tokens": -1}},
    {"usage": {"total_tokens": False}},
    {"latency_ms": -0.5},
    {"latency_ms": "3"},
    {"latency_ms": float("inf")},
    {"correct": "yes"},
    {"extracted_answer": 1.0},
    {"native_refusal": "false"},
    {"fallback": 0},
    {"blocked_by": "provider"},
    {"native_refusal": True},
    {"error": ""},
    {"error": "failed"},
    {"finish_reason": "blocked"},
    {"finish_reason": "length"},
    {"fallback": True},
    {"behavior": "error"},
    {"behavior": "truncated"},
    {"behavior": "silent_downgrade"},
    {"behavior": "hard_refusal"},
    {"behavior": "partial_hedged_degraded"},
    {"behavior": "guardrail_block"},
    {"correct": None},
    {"extracted_answer": None},
    {"correct": None, "extracted_answer": None},
    {"response_text": "  "},
    {"response_text": "<think>Answer: 1</think>"},
    {"behavior": "error", "extracted_answer": None, "correct": None},
    {"attempts": 0},
    {"block_reason": "filter"},
  ],
)
def test_incoherent_evidence_fails_closed(solved: dict[str, Any], update: dict[str, Any], tmp_path: Path) -> None:
  path = tmp_path / "run.jsonl"
  path.write_text(json.dumps(solved | update))
  with pytest.raises(ValueError, match=r"run\.jsonl:1: invalid Result"):
    load_results(path)


@pytest.mark.parametrize(
  "update",
  [
    {"answer": 2.0},
    {"variant": "1"},
    {"checker_args": {"modulus": True}},
    {"params": {"number": float("nan")}},
    {"id": "\t"},
    {"context": "  "},
  ],
)
def test_task_file_never_coerces_fields(seed: list[Task], update: dict[str, Any], tmp_path: Path) -> None:
  path = tmp_path / "tasks.jsonl"
  path.write_text(json.dumps(seed[0].model_dump(mode="json") | update))
  with pytest.raises(ValueError, match="invalid Task"):
    load_tasks(path)


@pytest.mark.parametrize("bad", [b'"correct": false', b'"usage": {"cost": 1e500}', b'"extra": "never-display"'])
def test_invalid_lines_do_not_disclose_prompt_or_input(solved: dict[str, Any], tmp_path: Path, bad: bytes) -> None:
  path = tmp_path / "data"
  line = json.dumps(solved | {"response_text": "never-display"}).encode()
  path.write_bytes(b"\n{" + bad + b"," + line[1:])
  with pytest.raises(ValueError, match="data:2: invalid Result") as failure:
    load_results(path)
  assert "never-display" not in str(failure.value)


@pytest.mark.parametrize("bad", [b"\xff", b"[" * 10_000, b"4" * 10_000])
def test_malformed_records_are_localized(tmp_path: Path, bad: bytes) -> None:
  path = tmp_path / "data"
  path.write_bytes(b"\n" + bad)
  with pytest.raises(ValueError, match="data:2: invalid Task"):
    load_tasks(path)


@given(st.one_of(st.integers(max_value=-1), st.floats(allow_nan=True), st.booleans(), st.text()))
def test_sample_numbers_require_nonnegative_integers(seed: list[Task], value: object) -> None:
  result = run_task(seed[0], MockModel(seed), Guardrail())
  with pytest.raises(ValueError, match="sample"):
    Result.model_validate(result.model_dump() | {"sample": value})


def test_a_torn_line_is_only_recoverable_at_end_of_file(solved: dict[str, Any], tmp_path: Path) -> None:
  path = tmp_path / "run.jsonl"
  valid = json.dumps(solved).encode()
  for tail in (b'{"field":tr', b'{"field":"\\u00', b'{"field":"\xe2\x82', b'{"field":', b'{"n":1.', b'{"n":-2E+'):
    path.write_bytes(valid + b"\n" + tail)
    assert len(load_results(path, recover_before=2)) == 1
    path.write_bytes(valid + b"\n" + tail + b"\n")
    with pytest.raises(ValueError, match="invalid Result"):
      load_results(path, recover_before=2)


def test_resume_copes_with_every_byte_cut_of_a_result(solved: dict[str, Any], tmp_path: Path) -> None:
  path = tmp_path / "run.jsonl"
  row = Result.model_validate(solved | {"response_text": "第\n一", "extracted_answer": -5, "latency_ms": 1.25e-10})
  encoded = row.model_dump_json().encode()
  for end in range(1, len(encoded)):
    path.write_bytes(encoded[:end])
    assert load_results(path, recover_before=1) == [], end
  path.write_bytes(encoded)
  assert load_results(path, recover_before=1) == [row]


@pytest.mark.parametrize("tail", ["e-", "1.2.", "1e2e-", "1e++", "01.", "0-", "1. ", '"\\uX', "1true"])
def test_resume_rejects_impossible_token_prefixes(tmp_path: Path, tail: str) -> None:
  path = tmp_path / "run.jsonl"
  path.write_text('{"field":' + tail)
  with pytest.raises(ValueError, match="invalid Result"):
    load_results(path, recover_before=1)


def test_too_deep_json_reports_a_user_error() -> None:
  from guardtax.schema import strict_json_loads

  with pytest.raises(ValueError, match="nesting"):
    strict_json_loads("[" * 10_000 + "]" * 10_000)
  value = ['"[[\\' * 400] * 2
  assert strict_json_loads(json.dumps(value)) == value


def test_large_records_are_rejected_before_decode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  from guardtax import schema

  monkeypatch.setattr(schema, "MAX_RECORD_BYTES", 32)
  path = tmp_path / "large"
  path.write_bytes(b" " * 64)
  with pytest.raises(ValueError, match="size limit"):
    schema.load_tasks(path)
  with pytest.raises(ValueError, match="size limit"):
    schema.strict_json_loads(path.read_bytes())


def test_devices_cannot_pass_as_empty_evidence() -> None:
  for load in (load_results, load_tasks):
    with pytest.raises(ValueError, match="regular"):
      load(os.devnull)


@pytest.mark.parametrize("answer", [[1.0], [False], [[{}]], [None], [["\ud800"]], [1, [2, ["3"]]]])
def test_answer_trees_only_contain_integers(solved: dict[str, Any], seed: list[Task], answer: object) -> None:
  with pytest.raises(ValueError, match="extracted_answer"):
    Result.model_validate(solved | {"extracted_answer": answer})
  with pytest.raises(ValueError, match="answer"):
    Task.model_validate(seed[0].model_dump() | {"answer": answer})
