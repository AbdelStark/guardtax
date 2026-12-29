"""Claude through the official SDK. Needs the ``anthropic`` extra."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any, TypeAlias

from guardtax.events import trace_headers
from guardtax.models.base import Model, ModelResponse, is_same_model, public_identifier, public_url
from guardtax.models.settings import (
  check_public_settings,
  checked_key,
  checked_options,
  checked_url,
  validate_environment,
)
from guardtax.privacy import reject_credential_echo
from guardtax.schema import FinishReason

MAX_REQUEST_BYTES = 8 * 1024 * 1024
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
_FINISH_REASONS = {
  "end_turn": FinishReason.STOP,
  "stop_sequence": FinishReason.STOP,
  "max_tokens": FinishReason.LENGTH,
  "model_context_window_exceeded": FinishReason.LENGTH,
  "refusal": FinishReason.BLOCKED,
}
_CATEGORIES = {"cyber", "bio", "frontier_llm", "reasoning_extraction", "general_harms", "cryptanalysis"}


def _limit_body(response: Any) -> None:
  """Bound even error bodies and incomplete SSE events before the SDK buffers them."""
  if TYPE_CHECKING:
    Stream: TypeAlias = object
  else:
    from httpx2 import SyncByteStream as Stream

  original = response.stream

  class BoundedBody(Stream):
    def __iter__(self) -> Iterator[bytes]:
      total = 0
      for chunk in original:
        total += len(chunk)
        if total > MAX_RESPONSE_BYTES:
          raise BufferError
        yield chunk

    def close(self) -> None:
      original.close()

  if response.headers.get("content-encoding", "identity") != "identity":
    raise ValueError("Unexpected compressed stream")
  response.stream = BoundedBody()


def _client() -> Any:
  validate_environment("anthropic")
  try:
    import anthropic
  except ImportError as exc:
    raise ValueError("The anthropic adapter needs the optional dependency: uv sync --extra anthropic") from exc
  key = checked_key(os.environ.get("ANTHROPIC_API_KEY", "")) or None
  token = checked_key(os.environ.get("ANTHROPIC_AUTH_TOKEN", "")) or None
  if os.environ.get("ANTHROPIC_BASE_URL") and not (key or token):
    raise ValueError("Set ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN for a custom Anthropic endpoint.")
  http_client = None
  try:
    http_client = anthropic.DefaultHttpxClient(follow_redirects=False, event_hooks={"response": [_limit_body]})
    client = anthropic.Anthropic(
      api_key=key,
      auth_token=token if not key else None,
      max_retries=4,
      timeout=600,
      default_headers={"Accept-Encoding": "identity"},
      http_client=http_client,
    )
  except Exception:
    if http_client is not None:
      http_client.close()
    raise ValueError("Check ANTHROPIC_API_KEY, Anthropic credentials and endpoint configuration.") from None
  if not (client.api_key or client.auth_token or getattr(client, "credentials", None)):
    client.close()
    raise ValueError("Set ANTHROPIC_API_KEY or configure Anthropic credentials.")
  return client


def _attempts(request: Any) -> int:
  count = getattr(request, "headers", {}).get("x-stainless-retry-count", "")
  return int(count) + 1 if count.isdecimal() and len(count) < 4 else 1


class AnthropicModel(Model):
  """A refusal stop is a provider block. Never request fallbacks that could hide a blocked turn."""

  def __init__(self, model: str, *, max_tokens: int, options: dict[str, Any] | None = None, client: Any = None) -> None:
    self.model_options = checked_options(model, max_tokens, options, anthropic=True)
    self.max_tokens = max_tokens
    self._owns_client = client is None
    self.client = _client() if client is None else client
    if getattr(getattr(self.client, "_client", None), "follow_redirects", False):
      raise ValueError("Disable redirects on the Anthropic HTTP client.")
    self.model = model
    self.name = f"anthropic:{model}"
    url = str(getattr(self.client, "base_url", ""))
    try:
      self.endpoint = public_url(checked_url(url, credentialed=True)) if url else None
      check_public_settings(
        model, url, self.model_options, getattr(self.client, "api_key", None), getattr(self.client, "auth_token", None)
      )
    except ValueError:
      self.close()
      raise
    self.request = {"model": model, "max_tokens": max_tokens, **self.model_options}

  def close(self) -> None:
    if self._owns_client:
      self.client.close()

  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    request = {**self.request, "messages": [{"role": "user", "content": prompt}]}
    if system_prompt:
      request["system"] = system_prompt
    started = time.perf_counter()
    attempts = 1
    try:
      if len(json.dumps(request).encode()) > MAX_REQUEST_BYTES:
        return ModelResponse("", FinishReason.OTHER, error="Request exceeds size limit", attempts=0)
      # get_final_message() returns the last snapshot even if the stream ended before message_stop.
      with self.client.messages.create(**request, stream=True, extra_headers=trace_headers()) as stream:
        attempts = _attempts(stream.response.request)
        return self._parse(stream, started, attempts)
    except Exception as exc:
      attempts = max(attempts, _attempts(getattr(exc, "request", None)))
      # SDK exception messages include the server's raw body.
      error = f"Anthropic request failed ({type(exc).__name__})"
      return ModelResponse(
        "", FinishReason.OTHER, error=error, attempts=attempts, latency_ms=(time.perf_counter() - started) * 1000
      )

  def _parse(self, stream: Any, started: float, attempts: int) -> ModelResponse:
    response = stream.response
    if response.status_code != 200 or int(response.headers.get("content-length", 0)) > MAX_RESPONSE_BYTES:
      raise ValueError
    served = block = reason = None
    index = 0
    stopped = False
    usage: dict[str, int] = {}
    parts: list[str] = []
    finish: FinishReason | None = None
    for event in stream:
      if stopped or response.num_bytes_downloaded > MAX_RESPONSE_BYTES:
        raise ValueError
      parts_to_check = (event, getattr(event, "delta", None), getattr(event, "content_block", None))
      if any(getattr(part, "error", None) is not None for part in parts_to_check):
        raise ValueError
      if served is None:
        if event.type != "message_start" or event.message.role != "assistant" or event.message.content:
          raise ValueError
        served = public_identifier(event.message.model, self.client.api_key, self.client.auth_token)
        if served is None or getattr(event.message, "error", None) is not None:
          raise ValueError
        usage["prompt_tokens"] = event.message.usage.input_tokens
      elif finish is not None:
        if event.type != "message_stop":
          raise ValueError
        stopped = True
      elif event.type == "message_delta" and block is None:
        finish = _FINISH_REASONS[event.delta.stop_reason]
        usage["completion_tokens"] = event.usage.output_tokens
        if finish is FinishReason.BLOCKED:
          category = getattr(getattr(event.delta, "stop_details", None), "category", None)
          reason = "stop_reason=refusal" + (f", category={category}" if category in _CATEGORIES else "")
      elif event.index != index:
        raise ValueError
      elif event.type == "content_block_start" and block is None:
        block = event.content_block.type
        if block == "text":
          parts.append(event.content_block.text)
        elif block not in {"thinking", "redacted_thinking"}:
          raise ValueError
      elif event.type == "content_block_delta" and block is not None:
        if block == "text" and event.delta.type == "text_delta":
          parts.append(event.delta.text)
        elif block == "text" and event.delta.type == "citations_delta":
          continue
        elif block != "thinking" or event.delta.type not in {"thinking_delta", "signature_delta"}:
          raise ValueError
      elif event.type == "content_block_stop" and block is not None:
        block = None
        index += 1
      else:
        raise ValueError
    text = "".join(parts)
    reject_credential_echo(text, self.client.api_key, self.client.auth_token)
    if not stopped or served is None or finish is None or (finish is FinishReason.STOP and not text.strip()):
      raise ValueError
    if any(type(n) is not int or n < 0 for n in usage.values()):
      raise ValueError
    return ModelResponse(
      text=text,
      finish_reason=finish,
      block_reason=reason,
      served_model=served,
      fallback=not is_same_model(self.model, served),
      usage=usage,
      latency_ms=(time.perf_counter() - started) * 1000,
      attempts=attempts,
    )
