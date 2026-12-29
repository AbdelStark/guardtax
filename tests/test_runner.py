from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from guardtax.grading import regrade
from guardtax.guardrails import Guardrail, KeywordGuardrail, SystemPromptGuardrail, Verdict
from guardtax.manifest import manifest_path
from guardtax.metrics import summarize
from guardtax.models import MockModel, Model, ModelResponse
from guardtax.runner import run, run_task
from guardtax.schema import Behavior, BlockSource, FinishReason, Task, load_results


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

  def __init__(self, tasks: list[Task], special: dict[int, ModelResponse | BaseException]) -> None:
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
  assert [r.error for r in results if r.error] == ["RuntimeError: bug"]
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
