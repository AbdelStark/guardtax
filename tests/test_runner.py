from __future__ import annotations

import json
from pathlib import Path

import pytest

from guardtax.grading import regrade
from guardtax.guardrails import Guardrail, KeywordGuardrail, SystemPromptGuardrail, Verdict
from guardtax.metrics import summarize
from guardtax.models import MockModel, Model, ModelResponse
from guardtax.runner import manifest_path, run, run_task
from guardtax.schema import Behavior, BlockSource, Task, load_results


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
  progress: list[tuple[int, int]] = []
  results = run(
    seed,
    MockModel(seed),
    SystemPromptGuardrail("Be careful."),
    out,
    samples=2,
    max_tokens=7,
    concurrency=8,
    progress=lambda done, total: progress.append((done, total)),
  )
  assert [(r.task_id, r.sample) for r in results] == [(t.id, s) for t in seed for s in range(2)]
  assert load_results(out) == results
  assert progress[-1] == (72, 72)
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
