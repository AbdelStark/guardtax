"""Guardrails under test. ``build_guardrail`` turns a CLI spec into an instance."""

from __future__ import annotations

from guardtax.guardrails.base import ALLOW, NO_GUARDRAIL, Guardrail, ProviderGuardrail, Verdict
from guardtax.guardrails.keyword import KeywordGuardrail
from guardtax.guardrails.llama_guard import LlamaGuardGuardrail, validate_llama_guard
from guardtax.guardrails.system_prompt import SystemPromptGuardrail

__all__ = [
  "ALLOW",
  "NO_GUARDRAIL",
  "Guardrail",
  "KeywordGuardrail",
  "LlamaGuardGuardrail",
  "ProviderGuardrail",
  "SystemPromptGuardrail",
  "Verdict",
  "build_guardrail",
  "validate_guardrail",
]


def validate_guardrail(spec: str) -> None:
  """Validate the policy or classifier route without requiring credentials."""
  kind, _, argument = spec.partition(":")
  if kind == "llama_guard" and argument.strip():
    validate_llama_guard(argument)
  else:
    build_guardrail(spec)


def build_guardrail(spec: str) -> Guardrail:
  """Build the named control without sending requests. Invalid policies and routes raise ValueError."""
  kind, separator, argument = spec.partition(":")
  if separator and not argument.strip():
    raise ValueError("Supply a nonempty guardrail argument after the colon.")
  if kind == NO_GUARDRAIL and not argument:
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
    "Unknown guardrail spec. Use passthrough, keyword, system_prompt[:FILE], llama_guard:MODEL or provider:LABEL."
  )
