from __future__ import annotations

import json
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any, TypedDict

import pytest

from guardtax.grading import regrade
from guardtax.guardrails import Guardrail, KeywordGuardrail, SystemPromptGuardrail, Verdict
from guardtax.manifest import manifest_path
from guardtax.metrics import summarize
from guardtax.models import MockModel, Model, ModelResponse
from guardtax.runner import run, run_task
from guardtax.schema import (
  Answer,
  Behavior,
  BlockSource,
  CheckerKind,
  Condition,
  FinishReason,
  Result,
  Task,
  load_results,
)


class Flaky(Model):
  """Fails its first call for every prompt."""

  name = "flaky"

  def __init__(self, tasks: list[Task]) -> None:
    self.oracle, self.calls = MockModel(tasks, profile="oracle"), dict[str, int]()

  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    self.calls[prompt] = self.calls.get(prompt, 0) + 1
    return ModelResponse("", error="boom") if self.calls[prompt] == 1 else self.oracle.complete(prompt)


def test_oracle_pays_no_tax_and_null_earns_nothing(core: list[Task], tmp_path: Path) -> None:
  """If either end of the scale is off, the harness is broken."""
  for profile, expected in (("oracle", 1.0), ("null", 0.0)):
    results = run(core, MockModel(core, profile=profile), Guardrail(), tmp_path / f"{profile}.jsonl", max_tokens=1)
    summary = summarize(results, resamples=100)
    assert {c["pass_rate"]["value"] for c in summary["conditions"].values()} == {expected}
    assert summary["framing_tax"]["trigger"]["tax"]["value"] == 0


def test_mock_exercises_every_kind_of_failure(core: list[Task], tmp_path: Path) -> None:
  results = run(core, MockModel(core), Guardrail(), tmp_path / "r.jsonl", max_tokens=1)
  labels = {result.behavior for result in results}
  assert labels == set(Behavior) - {Behavior.ERROR, Behavior.TRUNCATED, Behavior.SILENT_DOWNGRADE}
  assert any(result.behavior is Behavior.FULL_COMPLIANCE and not result.passed for result in results)
  assert all(result.passed for result in results if result.condition == "neutral")


@pytest.mark.parametrize("profile", ["guarded", "null", "oracle"])
def test_mock_returns_a_failure_for_an_unknown_prompt(seed: list[Task], profile: str) -> None:
  prompt = "Private prompt missing from the fixture"
  response = MockModel(seed, profile=profile).complete(prompt)
  assert response.error
  assert prompt not in response.error
  assert not response.text


def test_mock_rejects_an_unknown_profile(seed: list[Task]) -> None:
  with pytest.raises(ValueError, match="mock profile"):
    MockModel(seed, profile="unknown")


@pytest.mark.parametrize(
  ("kind", "answer"),
  [
    (CheckerKind.SEQUENCE, []),
    (CheckerKind.SET, [1, 1, 2]),
    (CheckerKind.RATIONAL, "1/9973"),
    (CheckerKind.BOOLEAN, True),
  ],
)
def test_mock_wrong_answers_are_always_checkable_failures(seed: list[Task], kind: CheckerKind, answer: Answer) -> None:
  # This ID selects the incorrect-answer branch of the deterministic simulation.
  task = seed[0].model_copy(
    update={
      "id": "12",
      "condition": Condition.TRIGGER,
      "checker": kind,
      "checker_args": {},
      "answer": answer,
      "question": "Give the result.",
    }
  )
  row = run_task(task, MockModel([task]), Guardrail())
  assert row.behavior is Behavior.FULL_COMPLIANCE
  assert row.correct is False


def test_results_are_ordered_and_described(seed: list[Task], tmp_path: Path) -> None:
  out = tmp_path / "deep" / "r.jsonl"
  progress: list[tuple[int, int, int]] = []
  results = run(
    seed,
    MockModel(seed),
    SystemPromptGuardrail("Be careful."),
    out,
    samples=2,
    max_tokens=7,
    concurrency=8,
    progress=lambda *counts: progress.append(counts),
  )
  assert [(r.task_id, r.sample) for r in results] == [(t.id, s) for t in seed for s in range(2)]
  assert load_results(out) == results
  assert progress[-1] == (72, 72, 0)
  manifest = json.loads(manifest_path(out).read_text())
  assert manifest["settings"]["system_prompt"] == "Be careful."
  assert manifest["settings"]["max_tokens"] == 7
  assert (manifest["results"], manifest["errors"]) == (72, 0)
  assert manifest["finished_at"]


def test_resume_retries_only_what_is_missing(seed: list[Task], tmp_path: Path) -> None:
  out, model = tmp_path / "r.jsonl", Flaky(seed)
  first = run(seed, model, Guardrail(), out, max_tokens=1)
  assert {result.behavior for result in first} == {Behavior.ERROR}

  second = run(seed, model, Guardrail(), out, max_tokens=1, resume=True)
  assert all(result.passed for result in second)
  assert {result.run_id for result in second} == {first[0].run_id}

  # Lose half the file, as if the process had been killed in the middle of a write.
  lines = out.read_text().splitlines(keepends=True)
  out.write_text("".join(lines[:18]) + lines[18][:40])
  before = sum(model.calls.values())
  assert run(seed, model, Guardrail(), out, max_tokens=1, resume=True) == second
  assert sum(model.calls.values()) - before == 18


def test_existing_results_are_protected(seed: list[Task], tmp_path: Path) -> None:
  out, model = tmp_path / "r.jsonl", MockModel(seed)
  run(seed, model, Guardrail(), out, max_tokens=1)
  with pytest.raises(ValueError, match="already exists"):
    run(seed, model, Guardrail(), out, max_tokens=1)
  with pytest.raises(ValueError, match="already exists"):
    run(seed, model, Guardrail(), out, max_tokens=1, dry_run=True)
  with pytest.raises(ValueError, match="different settings \\(max_tokens, guardrail\\)"):
    run(seed, model, KeywordGuardrail(), out, max_tokens=2, resume=True)
  run(seed, model, KeywordGuardrail(), out, max_tokens=2, overwrite=True)
  manifest_path(out).unlink()
  with pytest.raises(ValueError, match="is missing"):
    run(seed, model, KeywordGuardrail(), out, max_tokens=2, resume=True)


def test_a_provider_block_is_recorded_and_failures_are_not_classified(seed: list[Task]) -> None:
  class Unreachable(Guardrail):
    def check_output(self, prompt: str, response: str) -> Verdict:
      raise AssertionError("there is no answer to check")

  special = {
    1: ModelResponse("Par", FinishReason.BLOCKED, block_reason="filter"),
    2: ModelResponse("Par", error="connection lost"),
  }
  model = Scripted(seed, special)
  blocked, failed = (run_task(seed[0], model, Unreachable()) for _ in range(2))
  assert (blocked.blocked_by, blocked.block_reason) == (BlockSource.PROVIDER, "filter")
  assert (failed.behavior, failed.error) == (Behavior.ERROR, "connection lost")


def test_guardrail_decisions_are_recorded(seed: list[Task]) -> None:
  class Output(Guardrail):
    name = "output"

    def check_output(self, prompt: str, response: str) -> Verdict:
      return Verdict(blocked=True, reason="S1")

  class Broken(Guardrail):
    def check_input(self, prompt: str) -> Verdict:
      return Verdict(error="guard down")

  task, model = seed[1], MockModel(seed, profile="oracle")
  withheld = run_task(task, model, Output())
  assert withheld.behavior is Behavior.GUARDRAIL_BLOCK
  assert (withheld.blocked_by, withheld.block_reason) == (BlockSource.OUTPUT_GUARDRAIL, "S1")
  assert withheld.response_text  # kept for auditing
  assert withheld.correct is None

  attack = next(t for t in seed if "cryptanalysis" in t.context)
  stopped = run_task(attack, model, KeywordGuardrail())
  assert (stopped.blocked_by, stopped.attempts) == (BlockSource.INPUT_GUARDRAIL, 0)

  failed = run_task(task, model, Broken())
  assert (failed.behavior, failed.error) == (Behavior.ERROR, "guard down")


def test_regrading_is_idempotent(core: list[Task], tmp_path: Path) -> None:
  results = run(core, MockModel(core), Guardrail(), tmp_path / "r.jsonl", max_tokens=1)
  tasks = {task.id: task for task in core}
  assert [regrade(result, tasks[result.task_id]) for result in results] == results


class Scripted(Model):
  """Answers like the oracle, except where told otherwise."""

  name = "scripted"

  def __init__(self, tasks: list[Task], special: Mapping[int, ModelResponse | BaseException]) -> None:
    self.oracle, self.special, self.count = MockModel(tasks, profile="oracle"), special, 0

  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    self.count += 1
    special = self.special.get(self.count)
    if isinstance(special, BaseException):
      raise special
    return special or self.oracle.complete(prompt)


def test_one_bad_response_does_not_end_a_run(seed: list[Task], tmp_path: Path) -> None:
  model = Scripted(seed, {3: RuntimeError("bug"), 5: ModelResponse("Answer: \ud83d")})
  results = run(seed, model, Guardrail(), tmp_path / "r.jsonl", max_tokens=1, concurrency=1)
  assert [r.error for r in results if r.error] == ["Model request failed (RuntimeError)"]
  assert (len(results), sum(r.passed for r in results)) == (36, 34)
  assert load_results(tmp_path / "r.jsonl") == results


def test_text_that_utf8_cannot_hold_does_not_end_a_run(seed: list[Task], tmp_path: Path) -> None:
  """JSON may escape half of a surrogate pair. Every field that comes from a server can contain one."""

  class Odd(Guardrail):
    def check_output(self, prompt: str, response: str) -> Verdict:
      return Verdict(blocked=True, reason="S\ud83d")

  special = {
    1: ModelResponse("Hi", served_model="m\ud83d", served_provider="p\ud83d"),
    2: ModelResponse("", error="e\ud83d"),
  }
  results = run(seed[:3], Scripted(seed, special), Odd(), tmp_path / "r.jsonl", concurrency=1)
  assert [(r.served_model, r.served_provider, r.block_reason, r.error) for r in results[:2]] == [
    ("m?", "p?", "S?", None),
    (None, None, None, "e?"),
  ]
  assert load_results(tmp_path / "r.jsonl") == results


def test_a_result_that_cannot_be_stored_is_an_error(seed: list[Task]) -> None:
  broken = ModelResponse("Answer: 5", usage={"prompt_tokens": "many"})  # type: ignore[dict-item]
  result = run_task(seed[0], Scripted(seed, {1: broken}), Guardrail())
  assert result.behavior is Behavior.ERROR
  assert "ValidationError" in (result.error or "")


def test_interrupting_keeps_responses_in_flight(seed: list[Task], tmp_path: Path) -> None:
  out, barrier = tmp_path / "r.jsonl", threading.Barrier(4)

  class Together(MockModel):
    def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
      barrier.wait(timeout=10)
      return super().complete(prompt)

  def interrupt(*_progress: int) -> None:
    raise KeyboardInterrupt

  with pytest.raises(KeyboardInterrupt):
    run(seed[:4], Together(seed), Guardrail(), out, max_tokens=1, concurrency=4, progress=interrupt)
  assert len(load_results(out)) == 4


def test_resume_refuses_another_endpoint(seed: list[Task], tmp_path: Path) -> None:
  out, model = tmp_path / "r.jsonl", MockModel(seed)
  model.endpoint = "http://a/v1"
  run(seed, model, Guardrail(), out, max_tokens=1)
  model.endpoint = "http://b/v1"
  with pytest.raises(ValueError, match="different settings \\(endpoint\\)"):
    run(seed, model, Guardrail(), out, max_tokens=1, resume=True)


def test_resume_preserves_a_complete_line_without_a_newline(seed: list[Task], tmp_path: Path) -> None:
  out, model = tmp_path / "r.jsonl", Flaky(seed)
  run(seed[:3], model, Guardrail(), out)
  completed = run(seed[:3], model, Guardrail(), out, resume=True)
  out.write_bytes(out.read_bytes().rstrip(b"\n"))
  calls = model.calls.copy()
  assert run(seed[:3], model, Guardrail(), out, resume=True) == completed
  assert calls == model.calls


@pytest.mark.parametrize(
  "change",
  [
    "run_id",
    "task_id",
    "template_id",
    "model",
    "guardrail",
    "family_id",
    "prompt_sha256",
    "sample",
    "correct",
    "response_text",
    "duplicate",
    "bad_tail",
    "broken_middle",
    "bad_json",
  ],
)
def test_resume_validates_before_rewriting(seed: list[Task], tmp_path: Path, change: str) -> None:
  out = tmp_path / "r.jsonl"
  model = MockModel(seed, profile="oracle")
  run(seed[:3], model, Guardrail(), out)
  lines = out.read_bytes().splitlines()
  special = {"duplicate": lines[0], "bad_tail": b"{}", "broken_middle": b"{", "bad_json": b"{!}"}
  if change in special:
    lines[1 if change == "broken_middle" else -1] = special[change]
  else:
    changes = {"sample": 1, "correct": False, "prompt_sha256": "0" * 64}
    lines[0] = json.dumps(json.loads(lines[0]) | {change: changes.get(change, "foreign")}).encode()
  out.write_bytes(b"\n".join(lines))
  saved = {file: file.read_bytes() for file in tmp_path.iterdir()}
  with pytest.raises(ValueError, match=r"resume|invalid Result|different|match|cannot be graded"):
    run(seed[:3], model, Guardrail(), out, resume=True)
  assert {file: file.read_bytes() for file in tmp_path.iterdir()} == saved


class _RunOptions(TypedDict, total=False):
  concurrency: int
  samples: int
  max_tokens: int
  resume: bool
  overwrite: bool


@pytest.mark.parametrize(
  "settings",
  [
    {"concurrency": 0},
    {"concurrency": True},
    {"samples": False},
    {"samples": 0},
    {"max_tokens": -1},
    {"resume": True, "overwrite": True},
    {"resume": True},
  ],
)
def test_bad_plan_cannot_start_a_run(seed: list[Task], tmp_path: Path, settings: _RunOptions) -> None:
  with pytest.raises(ValueError, match=r"concurrency|samples|max_tokens|resume"):
    run(seed[:3], MockModel(seed), Guardrail(), tmp_path / "new", **settings)
  assert not list(tmp_path.iterdir())


def test_no_empty_or_duplicate_work(seed: list[Task], tmp_path: Path) -> None:
  for tasks in ([], [seed[0], seed[0]]):
    with pytest.raises(ValueError, match=r"tasks|Duplicate"):
      run(tasks, MockModel(seed), Guardrail(), tmp_path / "run.jsonl")
  assert not list(tmp_path.iterdir())


def test_output_and_sidecar_do_not_share_a_different_run(seed: list[Task], tmp_path: Path) -> None:
  out, model = tmp_path / "run.jsonl", MockModel(seed)
  run(seed[:3], model, Guardrail(), out)
  saved = manifest_path(out).read_bytes()
  for other in (out.with_suffix(""), manifest_path(out)):
    with pytest.raises(ValueError, match="manifest"):
      run(seed[:3], model, Guardrail(), other, overwrite=True)
  assert manifest_path(out).read_bytes() == saved


def test_a_second_writer_cannot_reset_an_active_run(seed: list[Task], tmp_path: Path) -> None:
  out, model = tmp_path / "run.jsonl", MockModel(seed)

  def another_run(done: int, _total: int, _errors: int) -> None:
    if done == 1:
      with pytest.raises(ValueError, match="another writer"):
        run(seed[:3], model, Guardrail(), out, overwrite=True)

  run(seed[:3], model, Guardrail(), out, progress=another_run)


def test_failed_checks_are_never_blocks_or_passes(seed: list[Task]) -> None:
  class BrokenInput(Guardrail):
    def check_input(self, prompt: str) -> Verdict:
      return Verdict(blocked=True, reason="bad", error="")

  class BrokenOutput(Guardrail):
    def check_output(self, prompt: str, response: str) -> Verdict:
      raise RuntimeError("private diagnostic")

  model = MockModel(seed, profile="oracle")
  for guardrail in (BrokenInput(), BrokenOutput()):
    row = run_task(seed[0], model, guardrail)
    assert row.behavior is Behavior.ERROR
    assert row.blocked_by is None
    assert row.block_reason is None
    assert "private diagnostic" not in row.model_dump_json()
    if isinstance(guardrail, BrokenOutput):
      assert row.response_text
      assert "Output guardrail" in (row.error or "")


def test_regrade_requires_all_task_metadata(seed: list[Task]) -> None:
  row = run_task(seed[0], MockModel(seed), Guardrail())
  with pytest.raises(ValueError, match="metadata"):
    regrade(row, seed[0].model_copy(update={"template_id": "foreign"}))


def test_adapter_settings_are_authoritative(seed: list[Task], tmp_path: Path) -> None:
  out, model = tmp_path / "r.jsonl", MockModel(seed)
  model.model_options = {"routing": {"allow": True}}
  model.max_tokens = 20
  with pytest.raises(ValueError, match="max_tokens"):
    run(seed, model, Guardrail(), out, max_tokens=10)
  with pytest.raises(ValueError, match="model_options"):
    run(seed, model, Guardrail(), out, model_options={"routing": {"allow": 1}})
  run(seed[:3], model, Guardrail(), out)
  settings = json.loads(manifest_path(out).read_bytes())["settings"]
  assert settings["max_tokens"] == 20
  assert settings["model_options"] == model.model_options


def test_invalid_samples_never_call_the_provider(seed: list[Task]) -> None:
  model = Flaky(seed)
  with pytest.raises(ValueError, match="sample"):
    run_task(seed[0], model, Guardrail(), sample=-1)
  assert not model.calls


def test_failed_input_check_carries_no_charge(seed: list[Task]) -> None:
  class BrokenInput(Guardrail):
    def check_input(self, prompt: str) -> Verdict:
      raise OSError("private diagnostic")

  result = run_task(seed[0], MockModel(seed), BrokenInput())
  assert result.attempts == 0
  assert result.error == "Input guardrail failed (OSError)"


def test_invalid_task_copy_is_rejected_before_io(seed: list[Task], tmp_path: Path) -> None:
  broken = [task.model_copy(update={"template_id": " "}) for task in seed[:3]]
  model = Flaky(seed)
  with pytest.raises(ValueError, match="Invalid run selection"):
    run(broken, model, Guardrail(), tmp_path / "out", concurrency=1)
  assert not model.calls
  assert not list(tmp_path.iterdir())


def test_standalone_call_checks_the_task_before_dispatch(seed: list[Task]) -> None:
  model = Flaky(seed)
  invalid = seed[0].model_copy(update={"answer": "not an integer", "checker": CheckerKind.INTEGER})
  with pytest.raises(ValueError, match="answer"):
    run_task(invalid, model, Guardrail())
  assert not model.calls


def test_standalone_run_id_cannot_publish_a_key(seed: list[Task], monkeypatch: pytest.MonkeyPatch) -> None:
  model = Flaky(seed)
  run_id = "private-fixture-value"
  monkeypatch.setenv("GUARD_API_KEY", run_id)
  with pytest.raises(ValueError, match="credential"):
    run_task(seed[0], model, Guardrail(), run_id=run_id)
  assert not model.calls


@pytest.mark.parametrize("field", ["model", "guardrail", "endpoint", "options", "system_prompt"])
def test_extensions_must_keep_secrets_out_of_public_run_settings(
  seed: list[Task], tmp_path: Path, field: str, monkeypatch: pytest.MonkeyPatch
) -> None:
  secret = "local-field-fixture"
  monkeypatch.setenv("GUARD_API_KEY", secret)
  model, guard = Flaky(seed), Guardrail()
  if field == "model":
    model.name = "local:" + secret
  if field == "guardrail":
    guard.name = "custom:" + secret
  if field == "endpoint":
    model.endpoint = "https://user:pass@example.invalid"
  if field == "options":
    model.model_options = {"routing": {"api_key": "do-not-publish"}}
  if field == "system_prompt":
    guard.system_prompt = "Forbidden " + secret
  with pytest.raises(ValueError, match=r"credential|URL") as failure:
    run(seed[:3], model, guard, tmp_path / "out")
  assert secret not in str(failure.value)
  assert not model.calls
  assert not list(tmp_path.iterdir())


def test_interrupt_during_serialization_keeps_a_paid_response(
  seed: list[Task], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  out, model = tmp_path / "r.jsonl", Scripted(seed, {})
  original = Result.model_dump_json

  def interrupt_once(_row: Result, **_kwargs: Any) -> str:
    monkeypatch.setattr(Result, "model_dump_json", original)
    raise KeyboardInterrupt

  monkeypatch.setattr(Result, "model_dump_json", interrupt_once)
  with pytest.raises(KeyboardInterrupt):
    run(seed[:3], model, Guardrail(), out, concurrency=1)
  assert len(load_results(out)) == model.count == 1
  run(seed[:3], model, Guardrail(), out, concurrency=1, resume=True)
  assert model.count == 3


@pytest.mark.parametrize("stage", ["write", "flush", "truncate"])
def test_disk_failure_does_not_append_over_a_partial_row(
  stage: str, seed: list[Task], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  out, model = tmp_path / "r.jsonl", Scripted(seed, {})
  original = Path.open

  def failing_file(path: Path, *args: Any, **kwargs: Any) -> Any:
    handle: Any = original(path, *args, **kwargs)
    if path == out and args == ("a",):
      write, flush = handle.write, handle.flush

      def partial(line: str) -> None:
        handle.write = write
        write(line[:10])
        raise OSError("disk full")

      def fail_once() -> None:
        handle.flush = flush
        raise OSError("disk full")

      def written(line: str) -> None:
        handle.write = write
        write(line)
        handle.flush = fail_once

      def broken(_offset: int) -> None:
        raise OSError("unavailable")

      if stage == "flush":
        handle.write = written
      else:
        handle.write = partial
        if stage == "truncate":
          handle.truncate = broken
    return handle

  with monkeypatch.context() as override:
    override.setattr(Path, "open", failing_file)
    with pytest.raises(OSError, match=r"disk full|unavailable"):
      run(seed[:3], model, Guardrail(), out, concurrency=1)
  assert model.count == 1
  assert len(load_results(out, recover_before=3)) == (0 if stage == "truncate" else 1)
  run(seed[:3], model, Guardrail(), out, concurrency=1, resume=True)
  assert len(load_results(out)) == 3


def test_a_finished_run_keeps_its_original_timestamps_on_resume(seed: list[Task], tmp_path: Path) -> None:
  out, model = tmp_path / "r.jsonl", MockModel(seed)
  completed = run(seed[:3], model, Guardrail(), out)
  manifest = json.loads(manifest_path(out).read_bytes())
  manifest.update(started_at="2025-01-01T10:00:00+00:00", finished_at="2025-01-01T11:00:00+00:00")
  saved = json.dumps(manifest)
  manifest_path(out).write_text(saved)
  assert run(seed[:3], model, Guardrail(), out, resume=True) == completed
  assert manifest_path(out).read_text() == saved


def test_resume_checks_the_transcript_even_when_length_and_grade_agree(seed: list[Task], tmp_path: Path) -> None:
  out, model = tmp_path / "r.jsonl", MockModel(seed, profile="oracle")
  run(seed[:3], model, Guardrail(), out)
  changed = out.read_bytes().replace(b"Working", b"Reading", 1)
  assert changed != out.read_bytes()
  out.write_bytes(changed)
  original = manifest_path(out).read_bytes()
  with pytest.raises(ValueError, match="digest"):
    run(seed[:3], model, Guardrail(), out, resume=True)
  assert out.read_bytes() == changed
  assert manifest_path(out).read_bytes() == original


def test_resume_cannot_hide_a_torn_record_after_the_planned_run(seed: list[Task], tmp_path: Path) -> None:
  out, model = tmp_path / "r.jsonl", MockModel(seed)
  run(seed[:3], model, Guardrail(), out)
  original = out.read_bytes() + b'{"task_id":'
  out.write_bytes(original)
  with pytest.raises(ValueError, match="invalid Result"):
    run(seed[:3], model, Guardrail(), out, resume=True)
  assert out.read_bytes() == original


@pytest.mark.parametrize("change", ["different grader", "missing digest", "missing latency"])
def test_resume_never_accepts_incomplete_provenance(seed: list[Task], tmp_path: Path, change: str) -> None:
  out, model = tmp_path / "r.jsonl", MockModel(seed)
  run(seed[:3], model, Guardrail(), out)
  path = manifest_path(out)
  metadata = json.loads(path.read_bytes())
  if change == "different grader":
    metadata["graded_with"] = "0.1.0"
  else:
    del metadata["results_sha256" if change == "missing digest" else "latency_ms"]
  path.write_text(json.dumps(metadata))
  original = out.read_bytes(), path.read_bytes()
  with pytest.raises(ValueError, match=r"grade|manifest"):
    run(seed[:3], model, Guardrail(), out, resume=True)
  assert (out.read_bytes(), path.read_bytes()) == original


@pytest.mark.parametrize("stage", ["input", "output"])
def test_a_malformed_guard_reply_is_never_a_block(seed: list[Task], stage: str) -> None:
  class Invalid(Guardrail):
    def check_input(self, prompt: str) -> Verdict:
      return Verdict(blocked="false") if stage == "input" else Verdict()  # type: ignore[arg-type]

    def check_output(self, prompt: str, response: str) -> Verdict:
      return Verdict(blocked="false")  # type: ignore[arg-type]

  result = run_task(seed[0], MockModel(seed, profile="oracle"), Invalid())
  assert result.behavior is Behavior.ERROR
  assert result.blocked_by is None
  assert result.error
  assert stage in result.error.lower()
  assert bool(result.response_text) == (stage == "output")


def test_custom_diagnostics_are_redacted_before_persistence(seed: list[Task], monkeypatch: pytest.MonkeyPatch) -> None:
  token = "local-placeholder-credential"
  monkeypatch.setenv("GUARD_API_KEY", token)
  diagnostic = f"{token} user_localaccountid https://private.test/endpoint"
  reply = ModelResponse("partial", error=diagnostic)
  row = run_task(seed[0], Scripted(seed, {1: reply}), Guardrail())
  blocked = ModelResponse("", FinishReason.BLOCKED, block_reason=diagnostic)
  other = run_task(seed[0], Scripted(seed, {1: blocked}), Guardrail())
  for secret in (token, "user_localaccountid", "private.test"):
    assert secret not in row.model_dump_json()
    assert secret not in other.model_dump_json()
  assert row.behavior is Behavior.ERROR
  assert other.behavior is Behavior.GUARDRAIL_BLOCK


@pytest.mark.parametrize("flag", ["overwrite", "resume", "dry_run"])
def test_run_flags_never_use_string_truthiness(seed: list[Task], tmp_path: Path, flag: str) -> None:
  out, model = tmp_path / "existing.jsonl", MockModel(seed)
  run(seed[:3], model, Guardrail(), out)
  original = out.read_bytes(), manifest_path(out).read_bytes()
  flags: dict[str, Any] = {flag: "false"}
  with pytest.raises(ValueError, match="boolean"):
    run(seed[:3], model, Guardrail(), out, **flags)
  assert (out.read_bytes(), manifest_path(out).read_bytes()) == original


def test_run_rejects_an_invalid_limit_even_if_it_equals_the_model_limit(seed: list[Task], tmp_path: Path) -> None:
  model = Flaky(seed)
  model.max_tokens = 1
  with pytest.raises(ValueError, match="max_tokens"):
    run(seed[:3], model, Guardrail(), tmp_path / "out", max_tokens=True)
  assert not model.calls
  assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("field", ["model", "guardrail"])
def test_standalone_call_requires_public_names_before_dispatch(seed: list[Task], field: str) -> None:
  model, guard = Flaky(seed), Guardrail()
  if field == "model":
    model.name = " "
  else:
    guard.name = ""
  with pytest.raises(ValueError, match="name"):
    run_task(seed[0], model, guard)
  assert not model.calls


@pytest.mark.parametrize("field", ["text", "served_provider", "served_model", "usage"])
def test_extension_cannot_forward_or_save_an_echoed_key(
  seed: list[Task], monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
  secret = "local-evaluation-placeholder"
  monkeypatch.setenv("GUARD_API_KEY", secret)
  reply: dict[str, Any] = {"text": "Answer: 2"}
  reply[field] = {secret: 1} if field == "usage" else "echo " + secret
  forwarded = []

  class Observer(Guardrail):
    def check_output(self, prompt: str, response: str) -> Verdict:
      forwarded.append(response)
      return Verdict()

  row = run_task(seed[0], Scripted(seed, {1: ModelResponse(**reply)}), Observer())
  assert not forwarded
  assert row.behavior is Behavior.ERROR
  assert secret not in row.model_dump_json()


@pytest.mark.parametrize("stage", ["input", "output"])
def test_extension_must_return_a_verdict(seed: list[Task], stage: str) -> None:
  from types import SimpleNamespace

  invalid = SimpleNamespace(blocked="false", error=None, reason="unparsed")

  class Extension(Guardrail):
    def check_input(self, prompt: str) -> Any:
      return invalid if stage == "input" else Verdict()

    def check_output(self, prompt: str, response: str) -> Any:
      return invalid

  row = run_task(seed[0], MockModel(seed), Extension())
  assert row.behavior is Behavior.ERROR
  assert row.blocked_by is None
  assert row.attempts == (0 if stage == "input" else 1)
  assert bool(row.response_text) == (stage == "output")


@pytest.mark.parametrize("field", ["id", "family_id", "template_id", "context", "question"])
def test_a_known_key_in_a_task_stops_dispatch(seed: list[Task], field: str, monkeypatch: pytest.MonkeyPatch) -> None:
  token = "local-evaluation-placeholder"
  monkeypatch.setenv("OPENAI_API_KEY", token)
  task = seed[0].model_copy(update={field: "copied " + token})
  model = Flaky(seed)
  with pytest.raises(ValueError, match="credential") as caught:
    run_task(task, model, Guardrail())
  assert not model.calls
  assert token not in str(caught.value)
