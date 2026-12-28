"""Model adapters. ``build_model`` turns a CLI spec such as ``openai:gpt-x`` into an adapter."""

from __future__ import annotations

from typing import Any

from guardtax.models.anthropic import AnthropicModel
from guardtax.models.base import Model, ModelResponse
from guardtax.models.mock import MOCK_PROFILES, MockModel
from guardtax.models.openai_compat import OpenAICompatModel
from guardtax.schema import Task

__all__ = ["AnthropicModel", "MockModel", "Model", "ModelResponse", "OpenAICompatModel", "build_model"]


#: Set by GuardTax itself. Overriding one would make the run differ from what its manifest says.
RESERVED_OPTIONS = frozenset({"model", "messages", "system", "stream"})


def build_model(spec: str, tasks: list[Task], *, max_tokens: int, options: dict[str, Any] | None = None) -> Model:
  """Build an adapter from ``provider:model``. ``options`` are merged into every request body."""
  provider, _, model_id = spec.partition(":")
  options = options or {}
  reserved = sorted(RESERVED_OPTIONS & options.keys())
  if reserved:
    raise ValueError(f"--model-arg cannot set {', '.join(reserved)}")
  if provider == "mock":
    if options:
      raise ValueError("The mock model takes no --model-arg options")
    return MockModel(tasks, profile=model_id or "guarded")
  if provider in {"openai", "anthropic"} and not model_id:
    raise ValueError(f"Model spec {spec!r} needs a model name, for example {provider}:MODEL")
  if provider == "openai":
    return OpenAICompatModel(model_id, max_tokens=max_tokens, options=options)
  if provider == "anthropic":
    return AnthropicModel(model_id, max_tokens=max_tokens, options=options)
  profiles = ", ".join(f"mock:{name}" for name in MOCK_PROFILES)
  raise ValueError(f"Unknown model spec {spec!r}. Use openai:MODEL, anthropic:MODEL, or one of {profiles}.")
