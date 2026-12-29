"""Local run telemetry. Only opaque trace IDs cross the provider boundary."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime

# A worker may serve another sample immediately afterwards. Never attach a trace to the shared client.
active_trace: ContextVar[str | None] = ContextVar("guardtax_trace", default=None)
logger = logging.getLogger("guardtax.run")


def trace_id(run_id: str, prompt_sha256: str, sample: int) -> str:
  """Join a logged request to a result, including after a retry, without exposing its prompt or operator path."""
  return hashlib.sha256(f"{run_id}:{prompt_sha256}:{sample}".encode()).hexdigest()[:32]


def trace_headers() -> dict[str, str]:
  """Propagate the enclosing evaluation trace to each model and guard request."""
  trace = active_trace.get()
  return {"X-GuardTax-Trace-Id": trace} if trace else {}


class _JsonFormatter(logging.Formatter):
  def __init__(self) -> None:
    super().__init__()
    self.command_id = uuid.uuid4().hex

  def format(self, record: logging.LogRecord) -> str:
    fields = {
      "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
      "level": record.levelname,
      "trace_id": self.command_id,
      "event": record.getMessage().strip(),
      **getattr(record, "fields", {}),
    }
    return json.dumps(fields, allow_nan=False)


@contextmanager
def json_logging() -> Iterator[None]:
  """Use stderr for the duration of a CLI invocation without altering the application's root logger."""
  handler = logging.StreamHandler()
  handler.setFormatter(_JsonFormatter())
  level, propagate = logger.level, logger.propagate
  logger.setLevel(logging.INFO)
  logger.propagate = False
  logger.addHandler(handler)
  try:
    yield
  finally:
    logger.removeHandler(handler)
    handler.close()
    logger.setLevel(level)
    logger.propagate = propagate
