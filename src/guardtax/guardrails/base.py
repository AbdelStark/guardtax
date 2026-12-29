"""The interface every guardrail implements."""

from __future__ import annotations

from dataclasses import dataclass

from guardtax.privacy import check_public_text


@dataclass(frozen=True)
class Verdict:
  """A guardrail decision. ``error`` means the guardrail itself failed, which must not count as allow or block."""

  blocked: bool = False
  reason: str | None = None
  error: str | None = None

  def __post_init__(self) -> None:
    if type(self.blocked) is not bool or any(
      v is not None and not isinstance(v, str) for v in (self.reason, self.error)
    ):
      raise ValueError("A guardrail must return a boolean decision and optional text for reason and error.")


ALLOW = Verdict()

#: This arm adds no local control. The provider can still apply its own policy.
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
    """Decide whether to send the rendered user message. A block or failure skips the model."""
    return ALLOW

  def check_output(self, prompt: str, response: str) -> Verdict:
    """Decide whether to deliver a reply. The result retains withheld text for auditing."""
    return ALLOW


class ProviderGuardrail(Guardrail):
  """Does nothing itself. Names a guardrail that the provider applies, so that the run can be told from its baseline."""

  def __init__(self, label: str) -> None:
    if not label.strip() or not label.isprintable() or "://" in label or label.startswith("sk-"):
      raise ValueError("Use a guardrail label without credentials, control characters or URLs.")
    check_public_text(label)
    self.name = f"provider:{label}"
