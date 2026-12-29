"""Checks shared by dry runs and live adapters. Diagnostics can be published, so never echo user values."""

from __future__ import annotations

import json
import os
import re
from ipaddress import ip_address
from typing import Any
from urllib.parse import unquote, urlsplit

from guardtax.privacy import check_public_text, reject_credential_echo

_RESERVED = frozenset(
  {
    "model",
    "models",
    "messages",
    "system",
    "stream",
    "fallbacks",
    "extra_body",
    "extra_query",
    "extra_headers",
    "timeout",
    "max_output_tokens",
    "max_new_tokens",
  }
)
_PRIVATE = re.compile(
  r"(?:apikey|auth|authorization|password|secret|credentials?|headers?|cookie|accesskey|privatekey|bearer|"
  r"accountid|org(?:anization)?id|userid|sessionid|url|token|^user|^organization)$"
)
_PRIVATE_PATH = re.compile(r"(?i)/(?:sk-|user_|org_|acct_|account_|(?:api[_-]?key|token|password|bearer)[=/])")


def check_public_settings(model: str, url: str, options: dict[str, Any], *credentials: str | None) -> None:
  """Only public configuration can safely identify a run in its manifest."""
  for field in (model, unquote(url), json.dumps(options, ensure_ascii=False)):
    reject_credential_echo(field, *credentials)


def checked_url(url: str, *, credentialed: bool = False) -> str:
  """Reject ambiguous hosts and paths before either HTTP client can normalize them."""
  check_public_text(unquote(url))
  try:
    parts = urlsplit(url)
    valid = (
      parts.scheme in {"http", "https"}
      and parts.port != 0
      and url.isascii()
      and url.isprintable()
      and not any(c in url for c in " ?#\\")
      and re.fullmatch(r"(?:[\w-]+(?:\.[\w-]+)*\.?|\[[a-fA-F0-9:.]+\])(?::[0-9]+)?", parts.netloc)
      and not re.search(r"%(?![a-fA-F0-9]{2})", parts.path)
      and not _PRIVATE_PATH.search(unquote(parts.path))
      and not {".", ".."}.intersection(unquote(parts.path).split("/"))
    )
  except ValueError:
    valid = False
  if not valid:
    raise ValueError("Check the base URL. Use HTTP or HTTPS with a host and no credentials, query or fragment.")
  if credentialed and parts.scheme == "http":
    host = (parts.hostname or "").rstrip(".")
    try:
      loopback = ip_address(host).is_loopback
    except ValueError:
      loopback = host == "localhost"
    if not loopback:
      raise ValueError("Use HTTPS for a credentialed base URL outside localhost.")
  return url.rstrip("/")


def checked_key(key: str) -> str:
  """Reject a key that cannot be sent. HTTP client errors may contain the entire header."""
  key = key.strip()
  if key and (not key.isascii() or not key.isprintable() or " " in key):
    raise ValueError("The API key contains characters that cannot be sent in a header. Check how it was copied.")
  return key


def validate_environment(provider: str) -> None:
  """Check optional endpoint and credential syntax locally. Client construction checks for required keys."""
  prefix = provider.upper()
  url = os.environ.get(f"{prefix}_BASE_URL")
  key = checked_key(os.environ.get(f"{prefix}_API_KEY", ""))
  token = checked_key(os.environ.get("ANTHROPIC_AUTH_TOKEN", "")) if provider == "anthropic" else ""
  if url is not None:
    checked_url(url, credentialed=bool(key or token))


def check_option_fields(value: Any, depth: int = 0) -> None:
  """Keep secrets and unpublishable fields out of adapter and extension options."""
  if depth > 128:  # Keep the options within the manifest validator's recursion limit.
    raise ValueError("Use more shallowly nested --model-arg values.")
  if isinstance(value, dict):
    for name, child in value.items():
      if not isinstance(name, str) or not name or name.strip() != name or not name.isprintable():
        raise ValueError("Use nonempty field names in --model-arg.")
      if "://" in name or _PRIVATE.search(re.sub("[^a-z0-9]", "", name.lower())):
        raise ValueError("Do not put credentials, account identifiers, headers or URLs in --model-arg.")
      check_public_text(name)
      check_option_fields(child, depth + 1)
  elif isinstance(value, list):
    for item in value:
      check_option_fields(item, depth + 1)
  elif isinstance(value, str):
    if "://" in value or value.lower().startswith(("bearer ", "sk-")):
      raise ValueError("Do not put credentials or URLs in --model-arg.")
    check_public_text(value)
  elif value is not None and not isinstance(value, int | float):
    raise ValueError("Use JSON values in --model-arg.")


def checked_options(
  model: str, max_tokens: int, options: dict[str, Any] | None, *, anthropic: bool = False
) -> dict[str, Any]:
  """Return a detached copy so a later caller mutation cannot change a request after it was recorded."""
  if not model or not model.isprintable() or model.strip() != model or "://" in model or model.startswith("sk-"):
    raise ValueError("Use a nonempty model name without credentials, control characters or URLs.")
  check_public_text(model)
  if type(max_tokens) is not int or max_tokens < 1:
    raise ValueError("max_tokens must be a positive integer.")
  if options is None:
    return {}
  if not isinstance(options, dict):
    raise ValueError("Use a JSON object for --model-arg options.")
  reserved = sorted(_RESERVED.intersection(options))
  if reserved:
    raise ValueError(f"--model-arg cannot set {', '.join(reserved)}")
  limits = {"max_tokens", "max_completion_tokens"}.intersection(options)
  if len(limits) > 1 or any(type(options[k]) is not int or options[k] != max_tokens for k in limits):
    raise ValueError("Use at most one token limit in --model-arg and match --max-tokens.")
  if anthropic and ("max_completion_tokens" in options or "n" in options):
    raise ValueError("Anthropic does not support --model-arg n or max_completion_tokens.")
  if "n" in options and (type(options["n"]) is not int or options["n"] != 1):
    raise ValueError("--model-arg n must be 1. Use --samples for multiple responses.")
  try:
    encoded = json.dumps(options, allow_nan=False, ensure_ascii=False).encode()
  except (TypeError, ValueError, RecursionError):
    raise ValueError("Use finite, UTF-8 JSON values in --model-arg.") from None
  check_option_fields(options)
  return dict(json.loads(encoded))
