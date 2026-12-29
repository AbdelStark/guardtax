"""Model adapters. ``build_model`` turns a CLI spec such as ``openai:gpt-x`` into an adapter."""

from __future__ import annotations

from typing import Any

from guardtax.models.anthropic import AnthropicModel
from guardtax.models.base import Model, ModelResponse
from guardtax.models.mock import MOCK_PROFILES, MockModel
from guardtax.models.openai_compat import OpenAICompatModel
from guardtax.models.settings import checked_options, validate_environment
from guardtax.schema import Task

__all__ = [
  "AnthropicModel",
  "MockModel",
  "Model",
  "ModelResponse",
  "OpenAICompatModel",
  "build_model",
  "validate_model",
]


def _spec(spec: str, max_tokens: int, options: dict[str, Any] | None) -> tuple[str, str]:
  provider, separator, model_id = spec.partition(":")
  if spec == "mock":
    model_id = "guarded"
  elif provider not in {"mock", "openai", "anthropic"}:
    profiles = ", ".join(f"mock:{name}" for name in MOCK_PROFILES)
    raise ValueError(f"Unknown model spec. Use openai:MODEL, anthropic:MODEL, or one of {profiles}.")
  elif not separator or not model_id:
    raise ValueError(f"The model spec needs a model name, for example {provider}:MODEL")
  if provider == "mock":
    checked_options(model_id, max_tokens, None)
    if options:
      raise ValueError("The mock model takes no --model-arg options")
    if model_id not in MOCK_PROFILES:
      raise ValueError(f"Unknown mock profile. Choose from {', '.join(MOCK_PROFILES)}.")
  return provider, model_id


def validate_model(spec: str, *, max_tokens: int, options: dict[str, Any] | None = None) -> None:
  """Check a request plan without requiring an API key, importing an SDK or building a client."""
  provider, model_id = _spec(spec, max_tokens, options)
  if provider != "mock":
    checked_options(model_id, max_tokens, options, anthropic=provider == "anthropic")
    validate_environment(provider)


def build_model(spec: str, tasks: list[Task], *, max_tokens: int, options: dict[str, Any] | None = None) -> Model:
  """Build an adapter from ``provider:model``. ``options`` are merged into every request body."""
  provider, model_id = _spec(spec, max_tokens, options)
  if provider == "mock":
    return MockModel(tasks, profile=model_id)
  if provider == "openai":
    return OpenAICompatModel(model_id, max_tokens=max_tokens, options=options)
  return AnthropicModel(model_id, max_tokens=max_tokens, options=options)
