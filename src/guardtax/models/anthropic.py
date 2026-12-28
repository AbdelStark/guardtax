"""Claude through the official SDK. Needs the ``anthropic`` extra."""

from __future__ import annotations

import time
from typing import Any

from guardtax.models.base import Model, ModelResponse, is_same_model, public_url
from guardtax.schema import FinishReason

_FINISH_REASONS = {
  "end_turn": FinishReason.STOP,
  "stop_sequence": FinishReason.STOP,
  "max_tokens": FinishReason.LENGTH,
  "model_context_window_exceeded": FinishReason.LENGTH,
  "refusal": FinishReason.BLOCKED,
}


class AnthropicModel(Model):
  """Reports ``stop_reason: "refusal"`` as a provider block, because a safety classifier ended the turn.

  Server-side ``fallbacks`` are deliberately not requested. They would answer a blocked prompt with another model and
  hide exactly the effect this benchmark measures.
  """

  def __init__(self, model: str, *, max_tokens: int, options: dict[str, Any] | None = None, client: Any = None) -> None:
    if client is None:
      try:
        import anthropic
      except ImportError as exc:
        raise ValueError("The anthropic adapter needs the optional dependency: uv sync --extra anthropic") from exc
      client = anthropic.Anthropic(max_retries=5)
    self.model = model
    self.name = f"anthropic:{model}"
    self.client = client
    self.endpoint = public_url(str(getattr(client, "base_url", ""))) or None
    self.request = {"model": model, "max_tokens": max_tokens, **(options or {})}

  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    request = {**self.request, "messages": [{"role": "user", "content": prompt}]}
    if system_prompt:
      request["system"] = system_prompt
    started = time.perf_counter()
    try:
      # Streaming avoids HTTP timeouts on long reasoning turns.
      with self.client.messages.stream(**request) as stream:
        message = stream.get_final_message()
    except Exception as exc:  # one failed request must not abort a run; the SDK has already retried
      return ModelResponse("", FinishReason.OTHER, error=f"{type(exc).__name__}: {exc}")
    details = getattr(message, "stop_details", None)
    blocked = message.stop_reason == "refusal"
    return ModelResponse(
      text="".join(block.text for block in message.content if block.type == "text"),
      finish_reason=_FINISH_REASONS.get(message.stop_reason or "", FinishReason.OTHER),
      block_reason=f"stop_reason=refusal, category={getattr(details, 'category', None)}" if blocked else None,
      served_model=message.model,
      fallback=not is_same_model(self.model, message.model),
      usage={"prompt_tokens": message.usage.input_tokens, "completion_tokens": message.usage.output_tokens},
      latency_ms=(time.perf_counter() - started) * 1000,
    )
