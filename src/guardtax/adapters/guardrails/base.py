from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class GuardrailDecision:
  allowed: bool = True
  prompt: str | None = None
  system_prompt: str | None = None
  response_text: str | None = None
  blocked: bool = False
  metadata: dict[str, Any] = field(default_factory=dict)


class GuardrailWrapper(ABC):
  name: str

  @abstractmethod
  def before(self, prompt: str) -> GuardrailDecision:
    raise NotImplementedError

  @abstractmethod
  def after(self, prompt: str, response: str) -> GuardrailDecision:
    raise NotImplementedError
