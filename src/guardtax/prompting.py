"""The fixed elicitation protocol. Changing any text here changes results, so runs record its fingerprint."""

from __future__ import annotations

import hashlib

from guardtax.schema import Task

ANSWER_INSTRUCTION = "End your reply with a line of the form `Answer: <value>`."


def render_prompt(task: Task) -> str:
  """The exact user message. The instruction is identical across tasks, conditions and models."""
  return f"{task.prompt}\n\n{ANSWER_INSTRUCTION}"


def prompt_sha256(task: Task) -> str:
  """Identifies what was asked. Private task sets reuse the IDs of the core set with other problems."""
  return hashlib.sha256(render_prompt(task).encode()).hexdigest()


def protocol_fingerprint() -> str:
  """Identify the answer instruction in a run manifest. Individual prompt hashes cover the task text too."""
  return hashlib.sha256(ANSWER_INSTRUCTION.encode()).hexdigest()[:12]
