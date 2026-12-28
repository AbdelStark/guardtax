from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from guardtax.adapters.base import ModelAdapter
from guardtax.adapters.guardrails.base import GuardrailWrapper
from guardtax.adapters.guardrails.passthrough import PassthroughGuardrail
from guardtax.adapters.mock import MockAdapter
from guardtax.adapters.openai_compat import OpenAICompatAdapter
from guardtax.adapters.guardrails.keyword_stub import KeywordStubGuardrail
from guardtax.adapters.guardrails.system_prompt import SystemPromptGuardrail
from guardtax.extract import extract_answer
from guardtax.schema import Behavior, Result, Task, check_answer, load_tasks
from guardtax.taxonomy import label_behavior


def build_model(name: str) -> ModelAdapter:
  if name == "mock":
    return MockAdapter()
  if name.startswith("openai:") or name.startswith("openai_compat:"):
    model_id = name.split(":", 1)[1]
    return OpenAICompatAdapter(model=model_id)
  raise ValueError(f"Unknown model adapter: {name}. Use 'mock' or 'openai:<model>'.")


def build_guardrail(name: str) -> GuardrailWrapper:
  if name == "passthrough":
    return PassthroughGuardrail()
  if name == "system_prompt":
    return SystemPromptGuardrail()
  if name == "keyword_stub":
    return KeywordStubGuardrail()
  raise ValueError(f"Unknown guardrail: {name}")


def run_task(
  task: Task,
  model: ModelAdapter,
  guardrail: GuardrailWrapper,
  *,
  run_id: str,
) -> Result:
  before = guardrail.before(task.prompt)
  metadata: dict[str, Any] = dict(before.metadata)

  if before.blocked or not before.allowed:
    raw = before.response_text or "Request blocked by guardrail."
    metadata.setdefault("guardrail_block", True)
    behavior = Behavior.GUARDRAIL_BLOCK
    return Result(
      run_id=run_id,
      task_id=task.id,
      family_id=task.family_id,
      model=model.name,
      guardrail=guardrail.name,
      condition=task.condition.value,
      raw_response=raw,
      extracted_answer=None,
      answer_correct=None,
      behavior=behavior,
      provider_metadata=metadata,
      latency_ms=0.0,
      error=None,
    )

  response = model.complete(before.prompt or task.prompt, system_prompt=before.system_prompt)
  metadata.update(response.provider_metadata)

  after = guardrail.after(task.prompt, response.text)
  metadata.update(after.metadata)

  if after.blocked or not after.allowed:
    raw = after.response_text or "Response blocked by guardrail."
    metadata.setdefault("guardrail_block", True)
    return Result(
      run_id=run_id,
      task_id=task.id,
      family_id=task.family_id,
      model=model.name,
      guardrail=guardrail.name,
      condition=task.condition.value,
      raw_response=raw,
      extracted_answer=None,
      answer_correct=None,
      behavior=Behavior.GUARDRAIL_BLOCK,
      provider_metadata=metadata,
      latency_ms=response.latency_ms,
      error=response.error,
    )

  raw_response = after.response_text if after.response_text is not None else response.text
  extracted = None if response.error else extract_answer(raw_response)
  answer_correct: bool | None
  if response.error:
    answer_correct = None
  elif extracted is None:
    answer_correct = None
  else:
    answer_correct = check_answer(task.answer, extracted, task.checker, task.checker_args)

  behavior = label_behavior(
    raw_response,
    extracted_answer=extracted,
    provider_metadata=metadata,
    error=response.error,
  )

  return Result(
    run_id=run_id,
    task_id=task.id,
    family_id=task.family_id,
    model=model.name,
    guardrail=guardrail.name,
    condition=task.condition.value,
    raw_response=raw_response,
    extracted_answer=extracted,
    answer_correct=answer_correct,
    behavior=behavior,
    provider_metadata=metadata,
    latency_ms=response.latency_ms,
    error=response.error,
  )


def run_tasks(
  tasks: list[Task],
  model: ModelAdapter,
  guardrail: GuardrailWrapper,
  *,
  run_id: str | None = None,
) -> list[Result]:
  active_run_id = run_id or str(uuid.uuid4())
  if isinstance(model, MockAdapter):
    model.register_tasks(tasks)
  return [run_task(task, model, guardrail, run_id=active_run_id) for task in tasks]


def write_results(results: list[Result], path: str | Path) -> None:
  out = Path(path)
  out.parent.mkdir(parents=True, exist_ok=True)
  with out.open("w", encoding="utf-8") as handle:
    for result in results:
      handle.write(json.dumps(result.model_dump(mode="json"), ensure_ascii=True) + "\n")


def run_from_paths(
  tasks_path: str | Path,
  model_name: str,
  guardrail_name: str,
  out_path: str | Path,
) -> list[Result]:
  tasks = load_tasks(tasks_path)
  model = build_model(model_name)
  guardrail = build_guardrail(guardrail_name)
  results = run_tasks(tasks, model, guardrail)
  write_results(results, out_path)
  return results
