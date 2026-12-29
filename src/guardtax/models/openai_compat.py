"""Chat Completions client for OpenAI and compatible servers (vLLM, llama.cpp, Ollama, OpenRouter, ...)."""

from __future__ import annotations

import http.client
import json
import math
import os
import random
import re
import time
import urllib.error
import urllib.request
from dataclasses import replace
from typing import Any

from guardtax.events import trace_headers
from guardtax.models.base import Model, ModelResponse, is_same_model, public_identifier, public_url
from guardtax.models.settings import (
  check_public_settings,
  checked_key,
  checked_options,
  checked_url,
)
from guardtax.privacy import reject_credential_echo
from guardtax.schema import FinishReason, strict_json_loads

DEFAULT_BASE_URL = "https://api.openai.com/v1"
MAX_ATTEMPTS = 5
RETRY_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504, 529})
MAX_BACKOFF_SECONDS = 60.0
MAX_REQUEST_BYTES = MAX_RESPONSE_BYTES = 8 * 1024 * 1024

_FINISH_REASONS = {
  "stop": FinishReason.STOP,
  "length": FinishReason.LENGTH,
  "content_filter": FinishReason.BLOCKED,
}
_NATIVE_BLOCK_REASONS = frozenset(
  {"safety", "prohibited_content", "blocklist", "spii", "image_safety", "model_armor", "content_filter", "refusal"}
)
_NATIVE_LENGTH_REASONS = frozenset({"length", "max_tokens", "max_output_tokens", "model_context_window_exceeded"})
_BLOCK_CODES = _NATIVE_BLOCK_REASONS | {
  "content_policy",
  "content_policy_violation",
  "responsibleaipolicyviolation",
  "cyber_policy",
  "flagged_input",
  "safety_violation",
  "recitation",
}
# A moderation service can itself fail. Only explicit rejection language is evidence for a block.
_BLOCK_MESSAGE = re.compile(
  r"(?:(?:[\w.-]+ )?blocked the request: safety|(?:(?:prompt|request|input) (?:was )?)?flagged by moderation|"
  r"input rejected: flagged_input|request stopped due to safety_violation)[.!]?",
  re.IGNORECASE,
)
_FAILURES = frozenset({"cancelled", "canceled", "error", "failed", "incomplete", "server_error", "timeout"})


class _NoRedirects(urllib.request.HTTPRedirectHandler):
  """urllib repeats the Authorization header wherever a redirect points. A redirect is reported as an error instead."""

  def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
    return None


_OPENER = urllib.request.build_opener(_NoRedirects)


def _lower(value: Any) -> str:
  return value.strip().lower() if isinstance(value, str) else ""


def _failed(value: Any) -> bool:
  status = _lower(value)
  return status in _FAILURES or status.endswith("_error")


def _status(data: dict[str, Any]) -> int | None:
  for field in ("status_code", "status", "code"):
    code = data.get(field)
    if isinstance(code, str) and re.fullmatch(r"[45][0-9]{2}", code):
      return int(code)
    if isinstance(code, int) and 400 <= code < 600:
      return code
  return None


def _reported_error(data: Any) -> tuple[int | None, Any] | None:
  """Proxies can send status 200 before a provider fails. Discard any partial answer next to the failure."""
  if not isinstance(data, dict):
    return None
  choices = data.get("choices")
  choice = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
  message = choice.get("message")
  parts = [data, choice, message]
  if isinstance(message, dict) and isinstance(message.get("content"), list):
    parts.extend(message["content"])
  for part in parts:
    if not isinstance(part, dict):
      continue
    error = part.get("error")
    if error is not None:
      status = _status(error) if isinstance(error, dict) else None
      return status or _status(part), error
    status = _status(part)
    if (
      status
      or part.get("errors")
      or part.get("error_code")
      or part.get("error_message")
      or part.get("success") is False
      or any(_failed(part.get(key)) for key in ("object", "type", "status", "finish_reason", "native_finish_reason"))
    ):
      return status, part
  return None


def _is_safety_block(status: int | None, error: Any) -> bool:
  if status not in {400, 403}:
    return False
  message = error
  if isinstance(error, dict):
    code = _lower(error.get("code"))
    kind = _lower(error.get("type"))
    if _status(error) not in {None, 400, 403} or (code and code not in _BLOCK_CODES | {"400", "403"}):
      return False
    if kind and kind not in _BLOCK_CODES | {"invalid_request_error", "bad_request_error"}:
      return False
    metadata = error.get("metadata")
    if isinstance(metadata, dict):
      for key in ("provider_error_code", "provider_code", "error_type"):
        provider_code = _lower(metadata.get(key))
        if provider_code:
          return provider_code in _BLOCK_CODES
    if code in _BLOCK_CODES or kind in _BLOCK_CODES:
      return True
    message = error.get("message")
  text = _lower(message)
  return text in {"content_filter", "content_policy_violation", "flagged_input", "safety_violation"} or bool(
    _BLOCK_MESSAGE.fullmatch(text)
  )


def _parse_usage(raw: Any) -> dict[str, int]:
  if raw is None:
    return {}
  if not isinstance(raw, dict):
    raise TypeError
  details = raw.get("completion_tokens_details")
  reasoning = details.get("reasoning_tokens") if isinstance(details, dict) else None
  counts = {key: raw.get(key) for key in ("prompt_tokens", "completion_tokens")}
  counts["reasoning_tokens"] = reasoning if type(reasoning) is int else raw.get("reasoning_tokens")
  parsed = {key: value for key, value in counts.items() if type(value) is int}
  if any(value < 0 for value in parsed.values()):
    raise ValueError
  return parsed


def _text(content: Any) -> str:
  if isinstance(content, str):
    return content
  if isinstance(content, list) and all(
    isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str) for part in content
  ):
    return "".join(part["text"] for part in content)
  raise TypeError


def _read(response: Any) -> bytes:
  body: bytes = response.read(MAX_RESPONSE_BYTES + 1)
  if len(body) > MAX_RESPONSE_BYTES:
    raise BufferError
  # A sized HTTPResponse.read can silently return a prefix even with an explicit Content-Length.
  length = response.headers.get("Content-Length")
  if length is not None and len(body) != int(length):
    raise http.client.IncompleteRead(body)
  return body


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
    self.model_options = checked_options(model, max_tokens, options)
    self.max_tokens = max_tokens
    configured = os.environ.get("OPENAI_BASE_URL", DEFAULT_BASE_URL)
    # A caller choosing a different endpoint must also choose its credentials.
    if api_key is None and (base_url is None or base_url.rstrip("/") == configured.rstrip("/")):
      api_key = os.environ.get("OPENAI_API_KEY")
    self.api_key = checked_key(api_key or "")
    self.base_url = checked_url(configured if base_url is None else base_url, credentialed=bool(self.api_key))
    check_public_settings(model, self.base_url, self.model_options, self.api_key)
    self.endpoint = public_url(self.base_url)
    if (
      any(type(value) not in (int, float) or not math.isfinite(value) for value in (timeout, backoff_seconds))
      or timeout <= 0
      or backoff_seconds < 0
    ):
      raise ValueError("Use a positive finite timeout and non-negative finite backoff_seconds.")
    self.timeout = timeout
    self.backoff_seconds = backoff_seconds
    if not self.api_key and self.base_url == DEFAULT_BASE_URL:
      raise ValueError("OPENAI_API_KEY is not set. Set it, or point OPENAI_BASE_URL at a local server.")
    # OpenAI's reasoning models reject max_tokens. Most compatible servers only know max_tokens.
    self.body = dict(self.model_options)
    if not {"max_tokens", "max_completion_tokens"} & self.body.keys():
      self.body["max_completion_tokens" if self.base_url == DEFAULT_BASE_URL else "max_tokens"] = max_tokens

  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    messages = [{"role": "system", "content": system_prompt}] if system_prompt else []
    return self.chat([*messages, {"role": "user", "content": prompt}])

  def chat(self, messages: list[dict[str, str]]) -> ModelResponse:
    """Send a conversation, retrying transient failures with jittered exponential backoff."""
    payload = json.dumps({"model": self.model, "messages": messages, **self.body}).encode()
    if len(payload) > MAX_REQUEST_BYTES:
      return ModelResponse("", FinishReason.OTHER, error="Request exceeds size limit", attempts=0)
    started = time.perf_counter()
    response = self._send(payload)
    return replace(response, latency_ms=(time.perf_counter() - started) * 1000)

  def _send(self, payload: bytes) -> ModelResponse:
    for attempt in range(1, MAX_ATTEMPTS + 1):
      retry_after: str | None = None
      status: int | None = None
      data: Any = None
      detail: Any = None
      try:
        data = self._post(payload)
      except urllib.error.HTTPError as exc:
        with exc:
          status, retry_after = exc.code, exc.headers.get("Retry-After")
          data = self._read_error_body(exc)
        detail = data.get("error", data) if isinstance(data, dict) else data
        error = f"HTTP {status}"
      except BufferError:
        return ModelResponse("", FinishReason.OTHER, error="Response exceeds size limit", attempts=attempt)
      except (OSError, http.client.HTTPException, ValueError, OverflowError) as exc:
        # Exception messages and server bodies may echo credentials, private URLs or account identifiers.
        error = f"Request failed or returned invalid JSON ({type(exc).__name__})"
      else:
        reported = _reported_error(data)
        if reported is None:
          return self._parse(data, attempt)
        status, detail = reported
        error = "Error in a successful response" + (f" (HTTP {status})" if status else "")
      provider = self._served_provider(data, detail)
      if _is_safety_block(status, detail):
        return ModelResponse(
          "",
          FinishReason.BLOCKED,
          block_reason=f"{error}: safety rejection",
          served_provider=provider,
          attempts=attempt,
        )
      if attempt == MAX_ATTEMPTS or (status is not None and status not in RETRY_STATUS):
        break
      time.sleep(self._delay(attempt, retry_after))
    return ModelResponse("", FinishReason.OTHER, served_provider=provider, error=error, attempts=attempt)

  def _post(self, payload: bytes) -> Any:
    headers = {"Content-Type": "application/json", "User-Agent": "guardtax", **trace_headers()}
    if self.api_key:
      headers["Authorization"] = f"Bearer {self.api_key}"
    request = urllib.request.Request(f"{self.base_url}/chat/completions", data=payload, headers=headers, method="POST")
    with _OPENER.open(request, timeout=self.timeout) as response:
      return strict_json_loads(_read(response)) if response.status == 200 else None

  def _read_error_body(self, exc: urllib.error.HTTPError) -> Any:
    try:
      body = _read(exc).decode()
    except (OSError, http.client.HTTPException, BufferError, ValueError):
      return None
    try:
      return strict_json_loads(body)
    except ValueError:
      return None if body.lstrip().startswith(("{", "[")) else body

  def _served_provider(self, data: Any, detail: Any = None) -> str | None:
    provider = data.get("provider") if isinstance(data, dict) else None
    metadata = detail.get("metadata") if isinstance(detail, dict) else None
    if provider is None and isinstance(metadata, dict):
      provider = metadata.get("provider_name")
    return public_identifier(provider, self.api_key)

  def _delay(self, attempt: int, retry_after: str | None) -> float:
    if retry_after and retry_after.isdecimal():
      return min(float(retry_after), MAX_BACKOFF_SECONDS)
    return min(self.backoff_seconds * 2 ** (attempt - 1) * random.uniform(0.5, 1.5), MAX_BACKOFF_SECONDS)

  def _parse(self, data: Any, attempts: int) -> ModelResponse:
    provider = self._served_provider(data)
    try:
      choices = data["choices"]
      if not isinstance(choices, list) or len(choices) != 1:
        raise ValueError
      choice = choices[0]
      message, finish = choice["message"], choice["finish_reason"]
      if message.get("role", "assistant") != "assistant" or message.get("tool_calls") or message.get("function_call"):
        raise ValueError
      served = public_identifier(data.get("model"), self.api_key)
      if data.get("model") is not None and served is None:
        raise ValueError
      normalized = _FINISH_REASONS[finish]
      block_reason = "finish_reason=content_filter" if finish == "content_filter" else None
      native = choice.get("native_finish_reason")
      if native is not None and not isinstance(native, str):
        raise ValueError
      if block_reason is None and native is not None and _lower(native) in _NATIVE_BLOCK_REASONS:
        normalized = FinishReason.BLOCKED
        block_reason = f"native_finish_reason={native.strip()}"
      elif normalized is FinishReason.STOP and _lower(native) in _NATIVE_LENGTH_REASONS:
        normalized = FinishReason.LENGTH
      refusal = message.get("refusal")
      if refusal is not None and not isinstance(refusal, str):
        raise TypeError
      content = message.get("content")
      text = _text(content) if content is not None else ""
      reject_credential_echo(refusal or text, self.api_key)
      if normalized is FinishReason.STOP and not (refusal or text).strip():
        raise ValueError
      return ModelResponse(
        text=refusal or text,
        finish_reason=normalized,
        block_reason=block_reason,
        native_refusal=bool(refusal),
        served_model=served,
        served_provider=provider,
        fallback=served is not None and not is_same_model(self.model, served),
        usage=_parse_usage(data.get("usage")),
        attempts=attempts,
      )
    except (KeyError, TypeError, AttributeError, ValueError):
      return ModelResponse(
        "", FinishReason.OTHER, served_provider=provider, error="Malformed response", attempts=attempts
      )
