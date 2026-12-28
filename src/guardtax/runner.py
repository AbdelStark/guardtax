"""Run tasks through a model and guardrail: concurrent, resumable, with a manifest that pins what was run."""

from __future__ import annotations

import hashlib
import json
import platform
import uuid
from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from guardtax import __version__
from guardtax.grading import grade_response
from guardtax.guardrails import Guardrail, Verdict
from guardtax.models.base import Model, ModelResponse
from guardtax.prompting import prompt_sha256, protocol_fingerprint, render_prompt
from guardtax.schema import Behavior, BlockSource, FinishReason, Result, Task, load_results, to_jsonl, write_jsonl


@dataclass(frozen=True)
class RunSettings:
  """Everything that must match for two partial runs to be merged."""

  model: str
  endpoint: str | None
  model_options: dict[str, Any]
  max_tokens: int
  guardrail: str
  guardrail_endpoint: str | None
  system_prompt: str | None
  samples: int
  tasks_sha256: str
  task_count: int
  protocol: str
  guardtax_version: str = __version__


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
  # Lone surrogates are valid in JSON escapes but cannot be written to a UTF-8 file.
  response = replace(response, text=response.text.encode("utf-8", "replace").decode())
  if response.finish_reason is FinishReason.BLOCKED:
    blocked_by = BlockSource.PROVIDER
  elif response.text and not response.error:
    verdict = guardrail.check_output(prompt, response.text)
    blocked_by = BlockSource.OUTPUT_GUARDRAIL if verdict.blocked else None
  return response, blocked_by, verdict


def run_task(task: Task, model: Model, guardrail: Guardrail, *, sample: int = 0, run_id: str = "") -> Result:
  """Get and grade one response. Whatever goes wrong becomes an ``error`` result, so one failure cannot end a run."""
  try:
    response, blocked_by, verdict = _respond(render_prompt(task), model, guardrail)
  except Exception as exc:
    response = ModelResponse("", FinishReason.OTHER, error=f"{type(exc).__name__}: {exc}")
    blocked_by, verdict = None, Verdict()

  error = response.error or verdict.error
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
    block_reason=response.block_reason or verdict.reason,
    native_refusal=response.native_refusal,
    served_model=response.served_model,
    fallback=response.fallback,
    usage=response.usage,
    latency_ms=response.latency_ms,
    attempts=response.attempts,
    error=error,
    extracted_answer=grade.extracted_answer,
    correct=grade.correct,
    behavior=grade.behavior,
  )


def manifest_path(results_path: Path) -> Path:
  return results_path.with_suffix(".manifest.json")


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
  progress: Callable[[int, int], None] | None = None,
) -> list[Result]:
  """Run every (task, sample) pair and write ``out`` plus its manifest.

  Each result is flushed as it arrives, and an interrupted run also keeps the requests in flight. ``resume``
  keeps finished rows and retries the ones that ended in an error.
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
    previous = _load_manifest(out, settings)
    _drop_torn_line(out)
    run_id, started_at = previous["run_id"], previous["started_at"]
    kept = [result for result in load_results(out) if result.behavior is not Behavior.ERROR]

  write_jsonl(kept, out)
  _write_manifest(out, settings, run_id, started_at, results=None)

  finished = {(result.task_id, result.sample) for result in kept}
  pending = [(t, s) for t in tasks for s in range(samples) if (t.id, s) not in finished]
  results = list(kept)
  executor = ThreadPoolExecutor(max_workers=concurrency)
  futures = {executor.submit(run_task, t, model, guardrail, sample=s, run_id=run_id) for t, s in pending}
  with out.open("a", encoding="utf-8") as handle:

    def save(future: Future[Result]) -> None:
      futures.remove(future)
      result = future.result()
      handle.write(result.model_dump_json() + "\n")
      handle.flush()
      results.append(result)

    try:
      for future in as_completed(tuple(futures)):
        save(future)
        if progress:
          progress(len(results), len(tasks) * samples)
    finally:
      # On Ctrl-C, wait for the requests in flight and keep them too. They have been paid for.
      executor.shutdown(wait=True, cancel_futures=True)
      for future in [f for f in futures if not f.cancelled()]:
        save(future)

  # Completion order depends on timing; the final file does not.
  position = {task.id: index for index, task in enumerate(tasks)}
  results.sort(key=lambda result: (position[result.task_id], result.sample))
  temporary = out.with_suffix(".tmp")
  write_jsonl(results, temporary)
  temporary.replace(out)
  _write_manifest(out, settings, run_id, started_at, results=results)
  return results


def _drop_torn_line(path: Path) -> None:
  """A killed process can leave half a record at the end. That response is simply requested again."""
  data = path.read_bytes()
  if data and not data.endswith(b"\n"):
    path.write_bytes(data[: data.rfind(b"\n") + 1])


def _load_manifest(out: Path, settings: RunSettings) -> dict[str, Any]:
  path = manifest_path(out)
  if not path.exists():
    raise ValueError(f"Cannot resume {out}: {path.name} is missing.")
  manifest: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
  current = json.loads(json.dumps(asdict(settings)))
  changed = [key for key, value in current.items() if manifest["settings"].get(key) != value]
  if changed:
    raise ValueError(f"Cannot resume {out}: it was started with different settings ({', '.join(changed)}).")
  return manifest


def _write_manifest(
  out: Path, settings: RunSettings, run_id: str, started_at: str, *, results: list[Result] | None
) -> None:
  manifest: dict[str, Any] = {
    "run_id": run_id,
    "started_at": started_at,
    "finished_at": datetime.now(UTC).isoformat(timespec="seconds") if results is not None else None,
    "python": platform.python_version(),
    "settings": asdict(settings),
  }
  if results is not None:
    manifest["results"] = len(results)
    manifest["errors"] = sum(result.behavior is Behavior.ERROR for result in results)
    manifest["served_models"] = sorted({result.served_model for result in results if result.served_model})
  manifest_path(out).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
