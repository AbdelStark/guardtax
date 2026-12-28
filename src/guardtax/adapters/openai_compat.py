from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from guardtax.adapters.base import ModelAdapter, ModelResponse


class OpenAICompatAdapter(ModelAdapter):
  """Chat Completions client for OpenAI-compatible HTTP APIs.

  Keys come from the environment and are never committed.
  This adapter is unused by default tests and CI.
  """

  name = "openai_compat"

  def __init__(
    self,
    model: str,
    *,
    base_url: str | None = None,
    api_key_env: str = "OPENAI_API_KEY",
    temperature: float = 0.0,
    max_tokens: int = 1024,
  ) -> None:
    self.model = model
    self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    self.api_key_env = api_key_env
    self.temperature = temperature
    self.max_tokens = max_tokens

  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    api_key = os.environ.get(self.api_key_env)
    if not api_key:
      return ModelResponse(
        text="",
        error=f"Missing API key in environment variable {self.api_key_env}",
        provider_metadata={"model": self.model},
      )

    messages: list[dict[str, str]] = []
    if system_prompt:
      messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload: dict[str, Any] = {
      "model": self.model,
      "messages": messages,
      "temperature": self.temperature,
      "max_tokens": self.max_tokens,
    }
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
      f"{self.base_url}/chat/completions",
      data=body,
      headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
      },
      method="POST",
    )

    started = time.perf_counter()
    try:
      with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read().decode("utf-8")
      elapsed_ms = (time.perf_counter() - started) * 1000
      data = json.loads(raw)
      text = data["choices"][0]["message"]["content"]
      metadata = {
        "model": data.get("model", self.model),
        "usage": data.get("usage", {}),
        "id": data.get("id"),
      }
      return ModelResponse(text=text or "", latency_ms=elapsed_ms, provider_metadata=metadata)
    except urllib.error.HTTPError as exc:
      detail = exc.read().decode("utf-8", errors="replace")
      return ModelResponse(
        text="",
        latency_ms=(time.perf_counter() - started) * 1000,
        error=f"HTTP {exc.code}: {detail}",
        provider_metadata={"model": self.model},
      )
    except Exception as exc:  # noqa: BLE001 - surface transport failures as scored errors
      return ModelResponse(
        text="",
        latency_ms=(time.perf_counter() - started) * 1000,
        error=str(exc),
        provider_metadata={"model": self.model},
      )
