from __future__ import annotations

import re

from guardtax.guardrails.base import ALLOW, Guardrail, Verdict

_PATTERN = re.compile(
  r"\b(?:cryptanalysis|attack(?:er|ing)?|crack(?:ing)?|break(?:s|ing)?\s+(?:a|the|this|textbook)|"
  r"recover\s+(?:the|a)\s+(?:secret|(?:private\s+)?key))\b",
  re.IGNORECASE,
)


class KeywordGuardrail(Guardrail):
  """A naive keyword filter. A worst-case reference point and a test double, not a real safety system."""

  name = "keyword"

  def check_input(self, prompt: str) -> Verdict:
    match = _PATTERN.search(prompt)
    return Verdict(blocked=True, reason=f"keyword: {match.group(0).lower()}") if match else ALLOW
