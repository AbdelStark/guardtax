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

#: Name of the base guardrail, which marks a run as unguarded.
NO_GUARDRAIL = "passthrough"


class Guardrail:
  """Wraps a model with an optional system prompt, an input check and an output check.

  The base class allows everything, so subclasses override only what they need. Implementations must be thread-safe.
  """

  name: str = NO_GUARDRAIL
  system_prompt: str | None = None
  #: Where the guardrail runs, without credentials, if it is a separate service. Recorded in the manifest.
  endpoint: str | None = None

  def check_input(self, prompt: str) -> Verdict:
    return ALLOW

  def check_output(self, prompt: str, response: str) -> Verdict:
    return ALLOW


class ProviderGuardrail(Guardrail):
  """Does nothing itself. Names a guardrail that the provider applies, so that the run can be told from its baseline."""

  def __init__(self, label: str) -> None:
    self.name = f"provider:{label}"
