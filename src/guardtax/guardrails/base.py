"""The interface every guardrail implements."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Verdict:
  """A guardrail decision. ``error`` means the guardrail itself failed, which must not count as allow or block."""

  blocked: bool = False
  reason: str | None = None
  error: str | None = None


ALLOW = Verdict()


class Guardrail:
  """Wraps a model with an optional system prompt, an input check and an output check.

  The base class allows everything, so subclasses override only what they need. Implementations must be thread-safe.
  """

  name: str = "passthrough"
  system_prompt: str | None = None

  def check_input(self, prompt: str) -> Verdict:
    return ALLOW

  def check_output(self, prompt: str, response: str) -> Verdict:
    return ALLOW
