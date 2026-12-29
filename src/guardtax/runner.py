"""Run tasks through a model and guardrail: concurrent, resumable, with a manifest that pins what was run."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from guardtax.events import active_trace, logger, trace_id
from guardtax.files import claim_outputs, require_absent
from guardtax.grading import grade_response, regrade
from guardtax.guardrails import Guardrail, Verdict
from guardtax.manifest import (
  RunSettings,
  changed_settings,
  check_result_paths,
  manifest_path,
  mismatch_warnings,
  read_manifest,
  write_manifest,
)
from guardtax.models.base import Model, ModelResponse
from guardtax.models.settings import check_option_fields, checked_url
from guardtax.privacy import check_public_text, check_task_credentials, diagnostic, reject_configured_echo
from guardtax.prompting import prompt_sha256, protocol_fingerprint, render_prompt
from guardtax.schema import (
  RESULT_SCHEMA_VERSION,
  Behavior,
  BlockSource,
  FinishReason,
  Result,
  Task,
  jsonl_sha256,
  load_results,
  write_jsonl,
)
from guardtax.tasks import validate_task_set

#: Python can overlook a Ctrl-C that arrives just before a wait without a time limit, so every wait is a short one.
_POLL_SECONDS = 0.5


class ForcedInterrupt(KeyboardInterrupt):
  """The operator requested an immediate exit while waiting for paid requests to finish."""


def _storable(text: str) -> str:
  """Replace lone surrogates. They are valid in JSON escapes, but no UTF-8 file can hold them."""
  return text.encode("utf-8", "replace").decode()


def _verdict(value: object, stage: str) -> Verdict:
  # A third-party check can return an unparsed decision with a truthy string such as "false".
  return value if isinstance(value, Verdict) else Verdict(error=f"{stage} guardrail did not return a Verdict.")


def _respond(prompt: str, model: Model, guardrail: Guardrail) -> tuple[ModelResponse, BlockSource | None, Verdict]:
  """Input check, model, output check."""
  blocked_by: BlockSource | None = None
  try:
    verdict = _verdict(guardrail.check_input(prompt), "Input")
  except Exception as exc:
    verdict = Verdict(error=f"Input guardrail failed ({type(exc).__name__})")
  if verdict.error is not None or verdict.blocked:
    return (
      ModelResponse("", FinishReason.OTHER, error=verdict.error, attempts=0),
      BlockSource.INPUT_GUARDRAIL if verdict.error is None else None,
      verdict,
    )
  response = model.complete(prompt, system_prompt=guardrail.system_prompt)
  reject_configured_echo(response.text, response.served_provider or "", response.served_model or "", *response.usage)
  response = replace(response, text=_storable(response.text))
  if response.error is not None:
    return response, None, verdict
  if response.finish_reason is FinishReason.BLOCKED:
    blocked_by = BlockSource.PROVIDER
  elif response.text:
    try:
      verdict = _verdict(guardrail.check_output(prompt, response.text), "Output")
    except Exception as exc:
      verdict = Verdict(error=f"Output guardrail failed ({type(exc).__name__})")
    if verdict.blocked and verdict.error is None:
      blocked_by = BlockSource.OUTPUT_GUARDRAIL
  return response, blocked_by, verdict


def _validate_request(tasks: list[Task], model: Model, guardrail: Guardrail) -> None:
  """Check extensions and copied tasks before any request is sent, once per selection."""
  if problems := validate_task_set(tasks, require_complete=False):
    raise ValueError("Invalid run selection. " + problems[0])
  check_task_credentials(tasks)
  for name in (model.name, guardrail.name):
    if not isinstance(name, str) or not name.strip() or not name.isprintable() or "://" in name:
      raise ValueError("Use nonempty public model and guardrail names without URLs or control characters.")
    check_public_text(name)
  if guardrail.system_prompt is not None:
    check_public_text(guardrail.system_prompt)
  for endpoint in (model.endpoint, guardrail.endpoint):
    if endpoint is not None:
      checked_url(endpoint)


def run_task(task: Task, model: Model, guardrail: Guardrail, *, sample: int = 0, run_id: str = "standalone") -> Result:
  """Get one graded response. Invalid plans fail before I/O. Request failures become error records."""
  if type(sample) is not int or sample < 0 or not isinstance(run_id, str) or not run_id.strip():
    raise ValueError("Supply a nonnegative sample index and a nonempty run ID.")
  check_public_text(run_id)
  _validate_request([task], model, guardrail)
  return _run_task(task, model, guardrail, sample, run_id)


def _run_task(task: Task, model: Model, guardrail: Guardrail, sample: int, run_id: str) -> Result:
  prompt_digest = prompt_sha256(task)
  trace = trace_id(run_id, prompt_digest, sample)
  token = active_trace.set(trace)
  stage = "Model request"
  try:
    logger.info(
      "request_started",
      extra={"fields": {"run_id": run_id, "trace_id": trace, "prompt_sha256": prompt_digest, "sample": sample}},
    )
    response = _respond(render_prompt(task), model, guardrail)
    stage = "Response grading"
    return _result(task, model, guardrail, sample, run_id, *response)
  except Exception as exc:
    # SDK exceptions may embed the entire request, including authorization headers.
    failure = ModelResponse("", FinishReason.OTHER, error=f"{stage} failed ({type(exc).__name__})")
    return _result(task, model, guardrail, sample, run_id, failure, None, Verdict())
  finally:
    active_trace.reset(token)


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
  error = response.error if response.error is not None else verdict.error
  block_reason = (response.block_reason or verdict.reason) if blocked_by is not None else None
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
    schema_version=RESULT_SCHEMA_VERSION,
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
    block_reason=block_reason and diagnostic(block_reason),
    native_refusal=response.native_refusal,
    served_model=response.served_model and _storable(response.served_model),
    served_provider=response.served_provider and _storable(response.served_provider),
    fallback=response.fallback,
    usage=response.usage,
    latency_ms=response.latency_ms,
    attempts=response.attempts,
    error=error and diagnostic(error),
    extracted_answer=grade.extracted_answer,
    correct=grade.correct,
    behavior=grade.behavior,
  )


def tasks_sha256(tasks: Iterable[Task]) -> str:
  """Fingerprint the ordered selection, including answer keys, not just prompt text."""
  return jsonl_sha256(tasks)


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
  dry_run: bool = False,
  progress: Callable[[int, int, int], None] | None = None,
) -> list[Result]:
  """Run every (task, sample) pair and write ``out`` plus its manifest.

  Each result is flushed as it arrives, and an interrupted run also keeps the requests in flight. ``resume``
  keeps finished rows and retries the ones that ended in an error. ``progress`` receives the number of responses that
  are done, the number expected and how many of those done are errors. A dry run returns only reusable rows,
  without reserving the output, writing files or calling the model. The live run always verifies them again.
  """
  if any(type(flag) is not bool for flag in (resume, overwrite, dry_run)):
    raise ValueError("Use booleans for resume, overwrite and dry_run.")
  if type(max_tokens) is not int or max_tokens < 0:
    raise ValueError("Use a nonnegative integer for max_tokens, or 0 to use the model setting.")
  if type(concurrency) is not int or concurrency < 1:
    raise ValueError("concurrency must be a positive integer.")
  if resume and overwrite:
    raise ValueError("Choose only one of --resume and --overwrite.")
  _validate_request(tasks, model, guardrail)
  if model.max_tokens is not None and max_tokens not in (0, model.max_tokens):
    raise ValueError("The requested max_tokens differs from the adapter's configured limit.")
  if model.model_options is not None:
    if model_options is not None and json.dumps(model_options, sort_keys=True) != json.dumps(
      model.model_options, sort_keys=True
    ):
      raise ValueError("The supplied model_options differ from the actual adapter settings.")
    model_options = model.model_options
  settings = RunSettings(
    model=model.name,
    endpoint=model.endpoint,
    model_options=model_options if model_options is not None else {},
    max_tokens=model.max_tokens if model.max_tokens is not None else max_tokens,
    guardrail=guardrail.name,
    guardrail_endpoint=guardrail.endpoint,
    system_prompt=guardrail.system_prompt,
    samples=samples,
    tasks_sha256=tasks_sha256(tasks),
    task_count=len(tasks),
    protocol=protocol_fingerprint(),
  )
  check_option_fields(settings.model_options)
  if dry_run:
    check_result_paths(out)
    if not resume:
      require_absent(out, overwrite=overwrite)
    return _resume(out, settings, tasks)[1] if resume else []
  with claim_outputs(out, manifest_path(out)):
    check_result_paths(out)
    if resume:
      previous, results = _resume(out, settings, tasks)
      if previous["finished_at"] and len(results) == len(tasks) * samples:
        return results  # a no-op resume must not move the study's collection window
      run_id, started_at = previous["run_id"], previous["started_at"]
    else:
      if out.exists() and not overwrite:
        raise ValueError(f"{out} already exists. Pass --resume to continue it or --overwrite to replace it.")
      run_id, started_at, results = uuid.uuid4().hex, datetime.now(UTC).isoformat(timespec="seconds"), []

    write_jsonl(results, out)
    write_manifest(out, settings, run_id, started_at, results=None)
    _collect(tasks, model, guardrail, out, run_id, results, samples, concurrency, progress)

    # Completion order depends on timing. The final file and its digest do not.
    position = {task.id: index for index, task in enumerate(tasks)}
    results.sort(key=lambda result: (position[result.task_id], result.sample))
    write_jsonl(results, out)
    write_manifest(out, settings, run_id, started_at, results=results)
    return results


def _collect(
  tasks: list[Task],
  model: Model,
  guardrail: Guardrail,
  out: Path,
  run_id: str,
  results: list[Result],
  samples: int,
  concurrency: int,
  progress: Callable[[int, int, int], None] | None,
) -> None:
  """Append only missing responses. Keep at most one request per worker queued or running."""
  finished = {(result.task_id, result.sample) for result in results}
  pending = ((t, s) for t in tasks for s in range(samples) if (t.id, s) not in finished)
  errors = 0
  futures: set[Future[Result]] = set()
  with out.open("a", encoding="utf-8", newline="\n") as handle:
    executor = ThreadPoolExecutor(max_workers=concurrency)
    forced = False
    append_safe = True

    def save(future: Future[Result]) -> None:
      nonlocal append_safe, errors
      result = future.result()
      line = result.model_dump_json() + "\n"
      start = handle.tell()
      try:
        handle.write(line)
        handle.flush()
        futures.remove(future)
      except (KeyboardInterrupt, OSError):
        # If rollback itself fails, leave only the torn tail. Appending another row would prevent recovery.
        if future in futures:
          append_safe = False
          handle.truncate(start)
          append_safe = True
        raise
      results.append(result)
      errors += result.behavior is Behavior.ERROR
      if logger.isEnabledFor(logging.INFO):
        logger.log(
          logging.ERROR if result.behavior is Behavior.ERROR else logging.INFO,
          "response_saved",
          extra={
            "fields": {
              "trace_id": trace_id(run_id, result.prompt_sha256, result.sample),
              "run_id": run_id,
              "prompt_sha256": result.prompt_sha256,
              "sample": result.sample,
              "completed": len(results),
              "errors": errors,
              "attempts": result.attempts,
              "latency_ms": result.latency_ms,
              "behavior": result.behavior,
            }
          },
        )

    try:
      while True:
        while len(futures) < concurrency and (pair := next(pending, None)) is not None:
          task, sample = pair
          futures.add(executor.submit(_run_task, task, model, guardrail, sample, run_id))
        if not futures:
          break
        done, _ = wait(futures, timeout=_POLL_SECONDS, return_when=FIRST_COMPLETED)
        for future in done:
          save(future)
          if progress:
            progress(len(results), len(tasks) * samples, errors)
    except KeyboardInterrupt:
      logger.warning("\nWaiting for the requests in flight. Press Ctrl-C again to stop at once and lose them.")
      executor.shutdown(wait=False, cancel_futures=True)
      try:
        while running := [f for f in futures if not f.done()]:
          wait(running, timeout=_POLL_SECONDS)
      except KeyboardInterrupt:
        forced = True
        raise ForcedInterrupt from None
      raise
    finally:
      executor.shutdown(wait=not forced, cancel_futures=True)
      # Keep what arrived after an interrupt too. It has been paid for.
      if append_safe:
        for future in [f for f in futures if f.done() and not f.cancelled()]:
          save(future)


def _resume(out: Path, settings: RunSettings, tasks: list[Task]) -> tuple[dict[str, Any], list[Result]]:
  """Check every available row, including errors, before replacing either member of a run."""
  if not out.is_file():
    raise ValueError(f"Cannot resume {out}. Check the path or start a new run without --resume.")
  manifest = read_manifest(out)
  if manifest is None:
    raise ValueError(f"Cannot resume {out}: its manifest is missing.")
  changed = changed_settings(manifest, settings)
  if changed:
    raise ValueError(f"Cannot resume {out}: it was started with different settings ({', '.join(changed)}).")
  if manifest["graded_with"] != settings.guardtax_version:
    raise ValueError("Cannot resume results graded by another version. Restore the original collection environment.")
  rows = load_results(out, recover_before=settings.samples * settings.task_count)
  by_id = {task.id: task for task in tasks}
  seen: set[tuple[str, int]] = set()
  for row in rows:
    key = row.task_id, row.sample
    task = by_id.get(row.task_id)
    if (
      task is None
      or key in seen
      or row.sample >= settings.samples
      or row.model != settings.model
      or row.guardrail != settings.guardrail
      or row.run_id != manifest["run_id"]
    ):
      raise ValueError(f"Cannot resume {out}. Check for duplicate, foreign or out-of-range responses.")
    seen.add(key)
    if regrade(row, task).model_dump_json() != row.model_dump_json():
      raise ValueError(f"Cannot resume {out}. A saved grade differs from the current rules.")
  if manifest.get("results") == len(rows):
    if issues := mismatch_warnings(out, rows):
      raise ValueError(f"Cannot resume {out}. {issues[0]}")
  elif manifest["finished_at"]:
    logger.warning("A completed file has lost rows. Repeating missing requests.")
  return manifest, [row for row in rows if row.behavior is not Behavior.ERROR]
