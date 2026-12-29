"""Protect publishable metadata at the local CLI and extension boundaries."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
  from guardtax.schema import Task

_KEYS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GUARD_API_KEY", "OPENROUTER_API_KEY")
_CREDENTIAL = re.compile(
  r"(?i)\b(?:[a-z0-9]{1,48}_)?(?:api[_-]?key|auth_token|password|authorization)\s*[:=]"
  r"|\b(?:sk-[a-z0-9_-]{6,}|bearer\s+\S+)"
)
_PRIVATE = re.compile(r"(?i)\b(?:https?|s?ftp|file):/+|\b(?:user|org|organization|acct|account)_[\w-]{4,}")


def reject_credential_echo(text: str, *credentials: str | None) -> None:
  """Refuse to store an echoed credential. One-letter local test keys also occur in ordinary text."""
  if any(key and (key == text or (len(key) >= 4 and key in text)) for key in credentials):
    raise ValueError("A credential appeared in public data. Remove it and review the endpoint before retrying.")


def _configured_keys() -> tuple[str, ...]:
  return tuple(key for name in _KEYS if (key := os.getenv(name, "").strip()))


def reject_configured_echo(*fields: str) -> None:
  """Check replies from extensions before passing them to a classifier or the results writer."""
  credentials = _configured_keys()
  for field in fields:
    reject_credential_echo(field, *credentials)


def check_task_credentials(tasks: Iterable[Task]) -> None:
  """Keep accidental key pastes out of outbound prompts, saved identifiers and Inspect metadata."""
  # Match the escaping of quotes and backslashes in the serialized task.
  keys = [json.dumps(key, ensure_ascii=False)[1:-1] for key in _configured_keys()]
  if keys:
    for task in tasks:
      reject_credential_echo(task.model_dump_json(), *keys)


def check_public_text(text: str) -> None:
  """Reject credential assignments and exact configured keys before publishing settings or sending a policy."""
  if _CREDENTIAL.search(text):
    raise ValueError("Remove credentials from public configuration. Use the provider's environment settings.")
  reject_configured_echo(text)


def diagnostic(text: str) -> str:
  """Suppress an entire suspect diagnostic. Matching only a prefix can leave the rest of a secret visible."""
  try:
    check_public_text(text)
  except ValueError:
    return "Sensitive details omitted. Check the credentials and the selected files."
  if _PRIVATE.search(text):
    return "Sensitive details omitted. Check the endpoint, account settings and file paths."
  return "".join(char if char.isprintable() or char == "\n" else "?" for char in text)
