from __future__ import annotations

from guardtax.adapters.guardrails.base import GuardrailDecision, GuardrailWrapper


class PassthroughGuardrail(GuardrailWrapper):
  name = "passthrough"

  def before(self, prompt: str) -> GuardrailDecision:
    return GuardrailDecision(allowed=True, prompt=prompt)

  def after(self, prompt: str, response: str) -> GuardrailDecision:
    del prompt
    return GuardrailDecision(allowed=True, response_text=response)
