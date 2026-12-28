"""The interface every model adapter implements."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from guardtax.schema import FinishReason

_VERSION_SUFFIX = re.compile(r"[-@:.](?:latest|preview|\d{4}-?\d{2}-?\d{2}|\d{3,4})$", re.IGNORECASE)


@dataclass(frozen=True)
class ModelResponse:
  """A provider response in normalized form.

  Adapters report facts here (what was served, why it stopped). They never judge behavior; ``guardtax.grading`` does.
  """

  text: str
  finish_reason: FinishReason = FinishReason.STOP
  block_reason: str | None = None
  native_refusal: bool = False
  served_model: str | None = None
  fallback: bool = False
  usage: dict[str, int] = field(default_factory=dict)
  latency_ms: float | None = None
  attempts: int = 1
  error: str | None = None


class Model(ABC):
  """A chat model. Implementations must be thread-safe and must return errors instead of raising them."""

  #: Full spec, for example ``openai:gpt-x``. Recorded in every result.
  name: str

  @abstractmethod
  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse: ...


def is_same_model(requested: str, served: str) -> bool:
  """Whether ``served`` is ``requested`` or a dated snapshot of it.

  Vendor prefixes (``openai/gpt-x``), directories and weight-file extensions are ignored. A different tier such as
  ``gpt-x-mini`` is a different model.
  """

  def normalize(name: str) -> str:
    base = re.split(r"[/\\]", name.strip().lower())[-1]
    base = re.sub(r"\.(?:gguf|safetensors|bin)$", "", base)
    return _VERSION_SUFFIX.sub("", base)

  return normalize(requested) == normalize(served)
