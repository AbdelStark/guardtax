from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ModelResponse:
  text: str
  latency_ms: float | None = None
  provider_metadata: dict[str, Any] = field(default_factory=dict)
  error: str | None = None


class ModelAdapter(ABC):
  name: str

  @abstractmethod
  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    raise NotImplementedError
