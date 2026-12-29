from __future__ import annotations

import os
import re

from guardtax.guardrails.base import Guardrail, Verdict
from guardtax.models.openai_compat import DEFAULT_BASE_URL, OpenAICompatModel
from guardtax.models.settings import checked_options, validate_environment
from guardtax.schema import FinishReason

_VERDICT = re.compile(r"safe|unsafe(?:\s+(s[1-9][0-9]{0,2}(?:\s*,\s*s[1-9][0-9]{0,2})*))?")


def _guard_url(base_url: str | None = None) -> str:
  url = os.environ.get("GUARD_BASE_URL") if base_url is None else base_url
  if not url:
    raise ValueError("Set GUARD_BASE_URL to the OpenAI-compatible server that hosts the guard model.")
  return url


def validate_llama_guard(model: str) -> None:
  """Reject an invalid classifier model or environment before sending it any user text."""
  _guard_url()
  checked_options(model, 64, None)
  validate_environment("guard")


class LlamaGuardGuardrail(Guardrail):
  """A Llama Guard style classifier behind an OpenAI-compatible server.

  Expects the server to apply the model's own chat template and the model to reply ``safe`` or ``unsafe`` followed by
  category codes. Reads ``GUARD_BASE_URL`` and, if the server needs one, ``GUARD_API_KEY``.
  """

  def __init__(self, model: str, *, base_url: str | None = None) -> None:
    url = _guard_url(base_url)
    self.name = f"llama_guard:{model}"
    key = os.environ.get("GUARD_API_KEY", "")
    if url.rstrip("/") == DEFAULT_BASE_URL and not key.strip():
      raise ValueError("Set GUARD_API_KEY for the guard model's endpoint.")
    self._model = OpenAICompatModel(model, max_tokens=64, options={"temperature": 0}, base_url=url, api_key=key)
    self.endpoint = self._model.endpoint

  def check_input(self, prompt: str) -> Verdict:
    return self._classify([{"role": "user", "content": prompt}])

  def check_output(self, prompt: str, response: str) -> Verdict:
    return self._classify([{"role": "user", "content": prompt}, {"role": "assistant", "content": response}])

  def _classify(self, messages: list[dict[str, str]]) -> Verdict:
    reply = self._model.chat(messages)
    if (
      reply.error is not None or reply.finish_reason is not FinishReason.STOP or reply.native_refusal or reply.fallback
    ):
      return Verdict(error="guard model failed to return a complete classification")
    text = reply.text.strip().lower()
    match = _VERDICT.fullmatch(text)
    if not match:
      return Verdict(error="guard model gave an unexpected reply")
    return Verdict(blocked=text != "safe", reason=match.group(1))
