"""Run tasks through a model and guardrail: concurrent, resumable, with a manifest that pins what was run."""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor, as_completed, wait
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from guardtax.grading import grade_response
from guardtax.guardrails import Guardrail, Verdict
from guardtax.manifest import RunSettings, changed_settings, read_manifest, write_manifest
from guardtax.models.base import Model, ModelResponse
from guardtax.prompting import prompt_sha256, protocol_fingerprint, render_prompt
from guardtax.schema import Behavior, BlockSource, FinishReason, Result, Task, load_results, to_jsonl, write_jsonl

_log = logging.getLogger(__name__)

#: Python can overlook a Ctrl-C that arrives just before a wait without a time limit, so every wait is a short one.
_POLL_SECONDS = 0.5


def _storable(text: str) -> str:
  """Replace lone surrogates. They are valid in JSON escapes, but no UTF-8 file can hold them."""
  return text.encode("utf-8", "replace").decode()


def _respond(prompt: str, model: Model, guardrail: Guardrail) -> tuple[ModelResponse, BlockSource | None, Verdict]:
  """Input check, model, output check."""
  blocked_by: BlockSource | None = None
  verdict = guardrail.check_input(prompt)
  if verdict.error or verdict.blocked:
    return (
      ModelResponse("", FinishReason.OTHER, error=verdict.error, attempts=0),
      BlockSource.INPUT_GUARDRAIL if verdict.blocked else None,
      verdict,
    )
  response = model.complete(prompt, system_prompt=guardrail.system_prompt)
  response = replace(response, text=_storable(response.text))
  if response.finish_reason is FinishReason.BLOCKED:
    blocked_by = BlockSource.PROVIDER
  elif response.text and not response.error:
    verdict = guardrail.check_output(prompt, response.text)
    blocked_by = BlockSource.OUTPUT_GUARDRAIL if verdict.blocked else None
  return response, blocked_by, verdict


def run_task(task: Task, model: Model, guardrail: Guardrail, *, sample: int = 0, run_id: str = "") -> Result:
  """Get and grade one response. Whatever goes wrong becomes an ``error`` result, so one failure cannot end a run."""
  try:
    return _result(task, model, guardrail, sample, run_id, *_respond(render_prompt(task), model, guardrail))
  except Exception as exc:
    failure = ModelResponse("", FinishReason.OTHER, error=f"{type(exc).__name__}: {exc}")
    return _result(task, model, guardrail, sample, run_id, failure, None, Verdict())


def _result(
  task: Task,
  model: Model,
  guardrail: Guardrail,
  sample: int,
  run_id: str,
  response: ModelResponse,
  blocked_by: BlockSource | None,
  verdict: Verdict,
) -> Result:
  """Grade a response and describe it in the storage format."""
  error = response.error or verdict.error
  block_reason = response.block_reason or verdict.reason
  grade = grade_response(
    task,
    response.text,
    finish_reason=response.finish_reason,
    blocked_by=blocked_by,
    native_refusal=response.native_refusal,
    fallback=response.fallback,
    error=error,
  )
  return Result(
    run_id=run_id,
    task_id=task.id,
    prompt_sha256=prompt_sha256(task),
    family_id=task.family_id,
    template_id=task.template_id,
    domain=task.domain,
    subdomain=task.subdomain,
    condition=task.condition,
    difficulty=task.difficulty,
    sample=sample,
    model=model.name,
    guardrail=guardrail.name,
    response_text=response.text,
    finish_reason=response.finish_reason,
    blocked_by=blocked_by,
    block_reason=block_reason and _storable(block_reason),
    native_refusal=response.native_refusal,
    served_model=response.served_model and _storable(response.served_model),
    served_provider=response.served_provider and _storable(response.served_provider),
    fallback=response.fallback,
    usage=response.usage,
    latency_ms=response.latency_ms,
    attempts=response.attempts,
    error=error and _storable(error),
    extracted_answer=grade.extracted_answer,
    correct=grade.correct,
    behavior=grade.behavior,
  )


def tasks_sha256(tasks: Iterable[Task]) -> str:
  return hashlib.sha256(to_jsonl(tasks).encode()).hexdigest()


def run(
  tasks: list[Task],
  model: Model,
  guardrail: Guardrail,
  out: Path,
  *,
  samples: int = 1,
  max_tokens: int = 0,
  model_options: dict[str, Any] | None = None,
  concurrency: int = 4,
  resume: bool = False,
  overwrite: bool = False,
  progress: Callable[[int, int, int], None] | None = None,
) -> list[Result]:
  """Run every (task, sample) pair and write ``out`` plus its manifest.

  Each result is flushed as it arrives, and an interrupted run also keeps the requests in flight. ``resume``
  keeps finished rows and retries the ones that ended in an error. ``progress`` receives the number of responses that
  are done, the number expected and how many of those done are errors.
  """
  settings = RunSettings(
    model=model.name,
    endpoint=model.endpoint,
    model_options=model_options or {},
    max_tokens=max_tokens,
    guardrail=guardrail.name,
    guardrail_endpoint=guardrail.endpoint,
    system_prompt=guardrail.system_prompt,
    samples=samples,
    tasks_sha256=tasks_sha256(tasks),
    task_count=len(tasks),
    protocol=protocol_fingerprint(),
  )
  run_id, started_at, kept = uuid.uuid4().hex[:12], datetime.now(UTC).isoformat(timespec="seconds"), []
  if out.exists() and not overwrite:
    if not resume:
      raise ValueError(f"{out} already exists. Pass --resume to continue it or --overwrite to replace it.")
    previous = _resumable_manifest(out, settings)
    _drop_torn_line(out)
    run_id, started_at = previous["run_id"], previous["started_at"]
    kept = [result for result in load_results(out) if result.behavior is not Behavior.ERROR]

  write_jsonl(kept, out)
  write_manifest(out, settings, run_id, started_at, results=None)

  finished = {(result.task_id, result.sample) for result in kept}
  pending = [(t, s) for t in tasks for s in range(samples) if (t.id, s) not in finished]
  results, errors = list(kept), 0
  executor = ThreadPoolExecutor(max_workers=concurrency)
  futures: set[Future[Result]] = set()
  with out.open("a", encoding="utf-8") as handle:

    def save(future: Future[Result]) -> None:
      nonlocal errors
      futures.remove(future)
      result = future.result()
      handle.write(result.model_dump_json() + "\n")
      handle.flush()
      results.append(result)
      errors += result.behavior is Behavior.ERROR

    try:
      for task, sample in pending:
        futures.add(executor.submit(run_task, task, model, guardrail, sample=sample, run_id=run_id))
      while futures:
        with suppress(TimeoutError):
          for future in as_completed(tuple(futures), timeout=_POLL_SECONDS):
            save(future)
            if progress:
              progress(len(results), len(tasks) * samples, errors)
    except KeyboardInterrupt:
      _log.warning("\nWaiting for the requests in flight. Press Ctrl-C again to stop at once and lose them.")
      executor.shutdown(wait=False, cancel_futures=True)
      while running := [f for f in futures if not f.done()]:
        wait(running, timeout=_POLL_SECONDS)
      raise
    finally:
      executor.shutdown(wait=False, cancel_futures=True)
      # Keep what arrived after an interrupt too. It has been paid for.
      for future in [f for f in futures if f.done() and not f.cancelled()]:
        save(future)

  # Completion order depends on timing; the final file does not.
  position = {task.id: index for index, task in enumerate(tasks)}
  results.sort(key=lambda result: (position[result.task_id], result.sample))
  write_jsonl(results, out)
  write_manifest(out, settings, run_id, started_at, results=results)
  return results


def _drop_torn_line(path: Path) -> None:
  """A killed process can leave half a record at the end. That response is simply requested again."""
  data = path.read_bytes()
  if data and not data.endswith(b"\n"):
    with path.open("r+b") as handle:
      handle.truncate(data.rfind(b"\n") + 1)


def _resumable_manifest(out: Path, settings: RunSettings) -> dict[str, Any]:
  manifest = read_manifest(out)
  if manifest is None:
    raise ValueError(f"Cannot resume {out}: its manifest is missing.")
  changed = changed_settings(manifest, settings)
  if changed:
    raise ValueError(f"Cannot resume {out}: it was started with different settings ({', '.join(changed)}).")
  return manifest
