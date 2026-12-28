"""Locate task files, bundled or on disk."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

BUNDLED = ("core", "seed")


def resolve_task_path(name: str) -> Path:
  """``core`` and ``seed`` name the bundled sets. Anything else is a path."""
  if name in BUNDLED:
    return Path(str(files("guardtax") / "data" / "tasks" / f"{name}.jsonl"))
  path = Path(name)
  if not path.is_file():
    raise ValueError(f"No task file at {name!r}. Use a path, or one of the bundled sets: {', '.join(BUNDLED)}.")
  return path
