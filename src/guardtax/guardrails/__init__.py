"""Guardrails under test. ``build_guardrail`` turns a CLI spec into an instance."""

from __future__ import annotations

from guardtax.guardrails.base import ALLOW, Guardrail, ProviderGuardrail, Verdict
from guardtax.guardrails.keyword import KeywordGuardrail
from guardtax.guardrails.llama_guard import LlamaGuardGuardrail
from guardtax.guardrails.system_prompt import SystemPromptGuardrail

__all__ = [
  "ALLOW",
  "Guardrail",
  "KeywordGuardrail",
  "LlamaGuardGuardrail",
  "ProviderGuardrail",
  "SystemPromptGuardrail",
  "Verdict",
  "build_guardrail",
]


def build_guardrail(spec: str) -> Guardrail:
  kind, _, argument = spec.partition(":")
  if kind == "passthrough" and not argument:
    return Guardrail()
  if kind == "keyword" and not argument:
    return KeywordGuardrail()
  if kind == "system_prompt":
    return SystemPromptGuardrail.from_file(argument) if argument else SystemPromptGuardrail()
  if kind == "llama_guard" and argument:
    return LlamaGuardGuardrail(argument)
  if kind == "provider" and argument:
    return ProviderGuardrail(argument)
  raise ValueError(
    f"Unknown guardrail spec {spec!r}. "
    "Use passthrough, keyword, system_prompt[:FILE], llama_guard:MODEL or provider:LABEL."
  )
