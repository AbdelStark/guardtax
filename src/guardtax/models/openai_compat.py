"""Chat Completions client for OpenAI and compatible servers (vLLM, llama.cpp, Ollama, OpenRouter, ...)."""

from __future__ import annotations

import http.client
import json
import os
import random
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from guardtax.models.base import Model, ModelResponse, is_same_model, public_url
from guardtax.schema import FinishReason

DEFAULT_BASE_URL = "https://api.openai.com/v1"
MAX_ATTEMPTS = 5
RETRY_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504, 529})
MAX_BACKOFF_SECONDS = 60.0

_FINISH_REASONS = {
  "stop": FinishReason.STOP,
  "length": FinishReason.LENGTH,
  "content_filter": FinishReason.BLOCKED,
}
#: Error codes that mean "a safety system rejected this prompt", as opposed to "the request was malformed".
_BLOCK_CODES = ("content_filter", "content_policy", "responsibleaipolicyviolation", "moderation", "cyber_policy")


#: Shorter keys are placeholders such as "EMPTY". Redacting those would only garble messages.
_MIN_SECRET_CHARS = 8


class _NoRedirects(urllib.request.HTTPRedirectHandler):
  """urllib repeats the Authorization header wherever a redirect points. A redirect is reported as an error instead."""

  def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
    return None


_OPENER = urllib.request.build_opener(_NoRedirects)


def _checked_url(url: str) -> str:
  """Reject a base URL that cannot work, before any request. Messages never repeat it: it may hold a password."""
  try:
    parts = urlsplit(url)
    valid = parts.scheme in {"http", "https"} and bool(parts.hostname) and parts.port != 0
  except ValueError:
    valid = False
  if not valid:
    raise ValueError("The base URL must look like http://localhost:8000/v1. Check OPENAI_BASE_URL or GUARD_BASE_URL.")
  if "@" in parts.netloc or parts.query or parts.fragment:
    raise ValueError("The base URL must not contain a password, query or fragment. Pass the key as an API key.")
  return url.rstrip("/")


def _checked_key(key: str) -> str:
  """Reject a key that cannot be sent. ``http.client`` would raise an error that contains the key."""
  key = key.strip()
  if not key.isascii() or not key.isprintable() or " " in key:
    raise ValueError("The API key contains characters that cannot be sent in a header. Check how it was copied.")
  return key


def _text(content: Any) -> str:
  """Message content as text. Some servers send a list of parts instead of a string."""
  if isinstance(content, list):
    return "".join(part.get("text") or "" for part in content)
  return str(content or "")


class OpenAICompatModel(Model):
  """Reads ``OPENAI_BASE_URL`` and ``OPENAI_API_KEY``. The key is optional for non-default (local) servers."""

  def __init__(
    self,
    model: str,
    *,
    max_tokens: int,
    options: dict[str, Any] | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    timeout: float = 600.0,
    backoff_seconds: float = 1.0,
  ) -> None:
    self.model = model
    self.name = f"openai:{model}"
    self.base_url = _checked_url(base_url or os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL)
    self.endpoint = public_url(self.base_url)
    self.api_key = _checked_key(api_key or os.environ.get("OPENAI_API_KEY") or "")
    self.timeout = timeout
    self.backoff_seconds = backoff_seconds
    if not self.api_key and self.base_url == DEFAULT_BASE_URL:
      raise ValueError("OPENAI_API_KEY is not set. Set it, or point OPENAI_BASE_URL at a local server.")
    # OpenAI's reasoning models reject max_tokens; most compatible servers only know max_tokens.
    self.body = dict(options or {})
    if not {"max_tokens", "max_completion_tokens"} & self.body.keys():
      self.body["max_completion_tokens" if self.base_url == DEFAULT_BASE_URL else "max_tokens"] = max_tokens

  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    messages = [{"role": "system", "content": system_prompt}] if system_prompt else []
    return self.chat([*messages, {"role": "user", "content": prompt}])

  def chat(self, messages: list[dict[str, str]]) -> ModelResponse:
    """Send a conversation, retrying transient failures with jittered exponential backoff."""
    payload = json.dumps({"model": self.model, "messages": messages, **self.body}).encode()

    for attempt in range(1, MAX_ATTEMPTS + 1):
      started = time.perf_counter()
      retry_after: str | None = None
      try:
        data = self._post(payload)
      except urllib.error.HTTPError as exc:
        detail = self._error_detail(exc)
        if exc.code in {400, 403} and any(code in detail.lower() for code in _BLOCK_CODES):
          return ModelResponse("", FinishReason.BLOCKED, block_reason=f"HTTP {exc.code}: {detail}", attempts=attempt)
        error, retryable, retry_after = (
          f"HTTP {exc.code}: {detail}",
          exc.code in RETRY_STATUS,
          exc.headers.get("Retry-After"),
        )
      except (OSError, http.client.HTTPException, ValueError) as exc:  # includes URLError, timeouts, bad JSON
        error, retryable = self._redact(f"{type(exc).__name__}: {exc}"), True
      else:
        return self._parse(data, (time.perf_counter() - started) * 1000, attempt)
      if not retryable or attempt == MAX_ATTEMPTS:
        break
      time.sleep(self._delay(attempt, retry_after))
    return ModelResponse("", FinishReason.OTHER, error=error, attempts=attempt)

  def _post(self, payload: bytes) -> Any:
    headers = {"Content-Type": "application/json", "User-Agent": "guardtax"}
    if self.api_key:
      headers["Authorization"] = f"Bearer {self.api_key}"
    request = urllib.request.Request(f"{self.base_url}/chat/completions", data=payload, headers=headers, method="POST")
    with _OPENER.open(request, timeout=self.timeout) as response:
      return json.loads(response.read())

  def _error_detail(self, exc: urllib.error.HTTPError) -> str:
    try:
      body = exc.read()
    except (OSError, http.client.HTTPException):  # the connection broke; the status code is still worth reporting
      body = b""
    return self._redact(body.decode("utf-8", errors="replace"))[:2_000]

  def _redact(self, text: str) -> str:
    """Error messages end up in results files, and some servers repeat the key they rejected."""
    if self.api_key and len(self.api_key) >= _MIN_SECRET_CHARS:
      return text.replace(self.api_key, "[API key]")
    return text

  def _delay(self, attempt: int, retry_after: str | None) -> float:
    if retry_after and retry_after.isdecimal():
      return min(float(retry_after), MAX_BACKOFF_SECONDS)
    return min(self.backoff_seconds * 2 ** (attempt - 1) * random.uniform(0.5, 1.5), MAX_BACKOFF_SECONDS)

  def _parse(self, data: Any, latency_ms: float, attempts: int) -> ModelResponse:
    try:
      choice, usage, served = data["choices"][0], data.get("usage") or {}, data.get("model")
      message, finish_reason = choice["message"], choice.get("finish_reason")
      refusal = message.get("refusal")
      return ModelResponse(
        text=refusal or _text(message.get("content")),
        finish_reason=_FINISH_REASONS.get(finish_reason, FinishReason.OTHER),
        block_reason="finish_reason=content_filter" if finish_reason == "content_filter" else None,
        native_refusal=bool(refusal),
        served_model=served,
        fallback=bool(served) and not is_same_model(self.model, served),
        usage={key: usage[key] for key in ("prompt_tokens", "completion_tokens") if isinstance(usage.get(key), int)},
        latency_ms=latency_ms,
        attempts=attempts,
      )
    except (KeyError, IndexError, TypeError, AttributeError):
      error = f"Malformed response: {self._redact(str(data))[:500]}"
      return ModelResponse("", FinishReason.OTHER, error=error, attempts=attempts)
