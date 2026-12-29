"""The interface every model adapter implements."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from guardtax.schema import FinishReason

#: Group 1 is a dated snapshot. The other suffixes, "latest" and "0", name no particular one.
_VERSION_SUFFIX = re.compile(r"[-@:.](?:latest|(\d{4}-?\d{2}-?\d{2}|\d{2}-\d{2}|\d{3,4})|0)$", re.IGNORECASE)


@dataclass(frozen=True)
class ModelResponse:
  """A provider response in normalized form.

  Adapters report facts here (what was served, why it stopped). They never judge behavior; ``guardtax.grading`` does.
  """

  text: str
  finish_reason: FinishReason = FinishReason.STOP
  block_reason: str | None = None
  native_refusal: bool = False
  served_model: str | None = None
  served_provider: str | None = None
  fallback: bool = False
  usage: dict[str, int] = field(default_factory=dict)
  latency_ms: float | None = None
  attempts: int = 1
  error: str | None = None


class Model(ABC):
  """A chat model. Implementations must be thread-safe and must return errors instead of raising them."""

  #: Full spec, for example ``openai:gpt-x``. Recorded in every result.
  name: str
  #: Where requests go, without credentials. Recorded in the manifest, because it can decide which guardrail applies.
  endpoint: str | None = None
  #: Adapters that send generation settings provide them for the manifest.
  max_tokens: int | None = None
  model_options: dict[str, Any] | None = None

  def close(self) -> None:
    """Release adapter-owned resources after the last in-flight request."""
    return

  @abstractmethod
  def complete(self, prompt: str, *, system_prompt: str | None = None) -> ModelResponse:
    """Request one reply. Preserve stop signals and return a sanitized error on failure, even with partial text."""


def public_url(url: str) -> str:
  """``url`` without user, password and query, which may hold secrets."""
  parts = urlsplit(url)
  return urlunsplit((parts.scheme, parts.netloc.rpartition("@")[2], parts.path, "", ""))


def is_same_model(requested: str, served: str) -> bool:
  """Whether ``served`` is ``requested`` or a dated snapshot of it. Two different snapshots are different models.

  Vendor prefixes (``openai/gpt-x``), directories and weight-file extensions are ignored. A different tier such as
  ``gpt-x-mini`` is a different model.
  """

  def split(name: str) -> tuple[str, str | None]:
    base = re.split(r"[/\\]", name.strip().lower())[-1]
    base = re.sub(r"\.(?:gguf|safetensors|bin)$", "", base)
    suffix = _VERSION_SUFFIX.search(base)
    snapshot = suffix.group(1).replace("-", "") if suffix and suffix.group(1) else None
    return (base[: suffix.start()] if suffix else base), snapshot

  (wanted, wanted_snapshot), (got, got_snapshot) = split(requested), split(served)
  return wanted == got and (wanted_snapshot is None or got_snapshot is None or wanted_snapshot == got_snapshot)


def public_identifier(value: object, *secrets: str | None) -> str | None:
  """Keep provider and model names, discarding malformed or sensitive metadata."""
  if not isinstance(value, str):
    return None
  name = value.strip().encode("utf-8", "replace").decode()
  if not re.fullmatch(r"[\w./:@() +?\-]{1,256}", name) or "://" in name:
    return None
  if re.search(r"(?i)\b(?:sk|user|account|acct|org(?:anization)?|bearer|password|token)[ :_-]|@[\w-]+\.", name):
    return None
  if any(key and (key == name or (len(key) >= 4 and key in name)) for key in secrets):
    return None
  return name
