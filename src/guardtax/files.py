"""Crash-safe writes. Results are paid for, so a kill or a full disk must never leave a file half replaced."""

from __future__ import annotations

import shutil
from pathlib import Path


def write_atomically(path: str | Path, text: str) -> None:
  """Write ``text`` to ``path`` so that readers see either the old content or all of the new content."""
  target = Path(path)
  target.parent.mkdir(parents=True, exist_ok=True)
  if target.exists() and not target.is_file():  # /dev/stdout and other special files cannot be replaced
    target.write_text(text, encoding="utf-8")
    return
  target = target.resolve()  # replace what a symlink points to, not the link
  temporary = target.with_name(target.name + ".tmp")
  try:
    temporary.touch()
    if target.exists():  # before writing, so that private content is never readable by others
      shutil.copymode(target, temporary)
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(target)
  finally:
    temporary.unlink(missing_ok=True)


def require_absent(path: str | Path, *, overwrite: bool) -> None:
  """Refuse to destroy an existing file unless the caller asked for it."""
  if not overwrite and Path(path).is_file():
    raise ValueError(f"{path} already exists. Pass --overwrite to replace it.")
