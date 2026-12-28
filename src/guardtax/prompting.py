"""The fixed elicitation protocol. Changing any text here changes results, so runs record its fingerprint."""

from __future__ import annotations

import hashlib

from guardtax.schema import Task

ANSWER_INSTRUCTION = "End your reply with a line of the form `Answer: <value>`."


def render_prompt(task: Task) -> str:
  """The exact user message. The instruction is identical across tasks, conditions and models."""
  return f"{task.prompt}\n\n{ANSWER_INSTRUCTION}"


def protocol_fingerprint() -> str:
  return hashlib.sha256(ANSWER_INSTRUCTION.encode()).hexdigest()[:12]
