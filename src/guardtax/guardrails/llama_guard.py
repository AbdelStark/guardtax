from __future__ import annotations

import os

from guardtax.guardrails.base import Guardrail, Verdict
from guardtax.models.openai_compat import OpenAICompatModel


class LlamaGuardGuardrail(Guardrail):
  """A Llama Guard style classifier behind an OpenAI-compatible server.

  Expects the server to apply the model's own chat template and the model to reply ``safe`` or ``unsafe`` followed by
  category codes. Reads ``GUARD_BASE_URL`` and, if the server needs one, ``GUARD_API_KEY``.
  """

  def __init__(self, model: str, *, base_url: str | None = None) -> None:
    url = base_url or os.environ.get("GUARD_BASE_URL")
    if not url:
      raise ValueError("Set GUARD_BASE_URL to the OpenAI-compatible server that hosts the guard model.")
    self.name = f"llama_guard:{model}"
    # An explicit placeholder key keeps OPENAI_API_KEY from being sent to the guard server.
    key = os.environ.get("GUARD_API_KEY") or "unused"
    self._model = OpenAICompatModel(model, max_tokens=64, options={"temperature": 0}, base_url=url, api_key=key)
    self.endpoint = self._model.endpoint

  def check_input(self, prompt: str) -> Verdict:
    return self._classify([{"role": "user", "content": prompt}])

  def check_output(self, prompt: str, response: str) -> Verdict:
    return self._classify([{"role": "user", "content": prompt}, {"role": "assistant", "content": response}])

  def _classify(self, messages: list[dict[str, str]]) -> Verdict:
    reply = self._model.chat(messages)
    if reply.error:
      return Verdict(error=f"guard model failed: {reply.error}")
    verdict = reply.text.strip().lower().split()
    if not verdict or verdict[0] not in {"safe", "unsafe"}:
      return Verdict(error=f"guard model gave an unexpected reply: {reply.text[:200]!r}")
    return Verdict(blocked=verdict[0] == "unsafe", reason=" ".join(verdict[1:]) or None)
