"""Guardrails under test. ``build_guardrail`` turns a CLI spec into an instance."""

from __future__ import annotations

from guardtax.guardrails.base import ALLOW, Guardrail, Verdict
from guardtax.guardrails.keyword import KeywordGuardrail
from guardtax.guardrails.llama_guard import LlamaGuardGuardrail
from guardtax.guardrails.system_prompt import SystemPromptGuardrail

__all__ = [
  "ALLOW",
  "Guardrail",
  "KeywordGuardrail",
  "LlamaGuardGuardrail",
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
  raise ValueError(
    f"Unknown guardrail spec {spec!r}. Use passthrough, keyword, system_prompt[:FILE] or llama_guard:MODEL."
  )
