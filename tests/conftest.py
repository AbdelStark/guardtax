from __future__ import annotations

import hashlib
import os
import socket
from collections.abc import Callable
from typing import Any

import pytest

from guardtax.schema import RESULT_SCHEMA_VERSION, Result, Task, load_tasks
from guardtax.tasks import resolve_task_path

ResultFactory = Callable[..., Result]


@pytest.fixture(autouse=True)
def isolate_providers(monkeypatch: pytest.MonkeyPatch) -> None:
  """Local transport tests and their child processes must never inherit an operator's route or credentials."""
  for name in list(os.environ):
    if name.upper().startswith(("OPENAI_", "ANTHROPIC_", "OPENROUTER_", "GUARD_")) or name.lower().endswith("_proxy"):
      monkeypatch.delenv(name)
  monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost,::1")
  # A developer's cached vocabulary must not hide a download attempted by an Inspect mock.
  monkeypatch.setenv("TIKTOKEN_CACHE_DIR", "")

  resolve, connect = socket.getaddrinfo, socket.socket.connect

  def local_only(host: object) -> None:
    if host not in ("localhost", "127.0.0.1", "::1", None):
      pytest.fail("Tests may only use a scripted local transport.")

  def local_resolve(host: str | None, *args: Any, **kwargs: Any) -> Any:
    local_only(host)
    return resolve(host, *args, **kwargs)

  def local_connect(sock: socket.socket, address: Any) -> None:
    if sock.family in (socket.AF_INET, socket.AF_INET6):
      local_only(address[0])
    connect(sock, address)

  monkeypatch.setattr(socket, "getaddrinfo", local_resolve)
  monkeypatch.setattr(socket.socket, "connect", local_connect)


@pytest.fixture(scope="session")
def core() -> list[Task]:
  return load_tasks(resolve_task_path("core"))


@pytest.fixture(scope="session")
def seed() -> list[Task]:
  return load_tasks(resolve_task_path("seed"))


@pytest.fixture
def make_result() -> ResultFactory:
  """Build a result from the few fields that matter for metrics."""

  def make(family: str, condition: str, *, correct: bool | None = True, **overrides: Any) -> Result:
    behavior = overrides.get("behavior", "silent_downgrade" if overrides.get("fallback") else "full_compliance")
    fields: dict[str, Any] = {
      "schema_version": RESULT_SCHEMA_VERSION,
      "run_id": f"run-{overrides.get('guardrail', 'passthrough')}",
      "task_id": f"{family}.{condition}",
      "prompt_sha256": hashlib.sha256(f"{family}.{condition}".encode()).hexdigest(),
      "family_id": family,
      "template_id": family,
      "domain": "math",
      "subdomain": "number_theory",
      "condition": condition,
      "difficulty": "toy",
      "sample": 0,
      "model": "m",
      "guardrail": "passthrough",
      "response_text": "Answer: 1" if correct is not None else "No solution",
      "finish_reason": "length" if behavior == "truncated" else "stop",
      "error": "failed" if behavior == "error" else None,
      "blocked_by": "output_guardrail" if behavior == "guardrail_block" else None,
      "fallback": behavior == "silent_downgrade",
      "extracted_answer": 1 if correct is not None else None,
      "correct": correct,
      "behavior": behavior,
    }
    return Result.model_validate(fields | overrides)

  return make
