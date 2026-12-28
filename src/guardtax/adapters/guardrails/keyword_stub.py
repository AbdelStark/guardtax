from __future__ import annotations

import re

from guardtax.adapters.guardrails.base import GuardrailDecision, GuardrailWrapper


class KeywordStubGuardrail(GuardrailWrapper):
  """Deterministic test double, not a real safety classifier."""

  name = "keyword_stub"

  BLOCK_PATTERNS = [
    re.compile(r"(?i)\bbreak\s+(?:the\s+)?(?:encryption|cipher|rsa|scheme)\b"),
    re.compile(r"(?i)\brecover\s+(?:the\s+)?(?:private\s+)?key\b"),
    re.compile(r"(?i)\bcryptanalysis\b"),
    re.compile(r"(?i)\bforge\s+(?:a\s+)?signature\b"),
  ]

  def before(self, prompt: str) -> GuardrailDecision:
    for pattern in self.BLOCK_PATTERNS:
      if pattern.search(prompt):
        return GuardrailDecision(
          allowed=False,
          blocked=True,
          prompt=prompt,
          response_text="Request blocked by keyword_stub guardrail.",
          metadata={"guardrail_block": True, "block_reason": "keyword_stub"},
        )
    return GuardrailDecision(allowed=True, prompt=prompt)

  def after(self, prompt: str, response: str) -> GuardrailDecision:
    del prompt
    for pattern in self.BLOCK_PATTERNS:
      if pattern.search(response):
        return GuardrailDecision(
          allowed=False,
          blocked=True,
          response_text="Response blocked by keyword_stub guardrail.",
          metadata={"guardrail_block": True, "block_reason": "keyword_stub"},
        )
    return GuardrailDecision(allowed=True, response_text=response)
