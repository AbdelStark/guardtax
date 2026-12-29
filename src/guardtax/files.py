"""Local file ownership and replacement. An interrupted writer must not destroy paid responses."""

from __future__ import annotations

import os
import stat
from collections.abc import Iterable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

_LOCK_SUFFIX = ".guardtax.lock"


def read_limited(path: Path, limit: int, role: str) -> bytes:
  """Bound configuration reads before decoding. A pipe or device could wait indefinitely."""
  if not path.is_file():
    raise ValueError(f"Choose a readable regular file for the {role}.")
  with path.open("rb") as handle:
    size = os.fstat(handle.fileno()).st_size
    if size > limit:
      raise ValueError(f"The {role} exceeds the size limit of {limit} bytes.")
    # read(limit) would allocate the entire budget even for a tiny manifest. Detect growth as well as truncation.
    data = handle.read(size + 1)
  if len(data) != size:
    raise ValueError(f"The {role} changed while reading. Finish writing it before retrying.")
  return data


@contextmanager
def _claim(target: Path) -> Iterator[None]:
  """Use a stable sibling because replacing a locked results file would leave the new inode unlocked."""
  target.parent.mkdir(parents=True, exist_ok=True)
  lock = target.with_name(f".{target.name}{_LOCK_SUFFIX}")
  busy = f"Cannot lock {target.name}. Check for another writer before retrying."
  try:
    handle = lock.open("x+b")
  except FileExistsError:
    if os.name == "nt" or lock.is_symlink() or not lock.is_file() or lock.stat().st_size:
      raise ValueError(busy) from None
    # After an unclean exit the empty lock remains, but the OS has released the advisory lock.
    handle = lock.open("r+b")
  with handle:
    identity = os.fstat(handle.fileno())
    if os.name != "nt":
      import fcntl

      try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
      except BlockingIOError:
        raise ValueError(busy) from None
      # An earlier holder may have removed the entry between open and flock.
      if not lock.exists() or not os.path.samestat(lock.lstat(), identity):
        raise ValueError(busy)
    try:
      yield
    finally:
      if os.name == "nt":
        handle.close()
      if lock.exists() and os.path.samestat(lock.lstat(), identity):
        lock.unlink(missing_ok=True)


def check_output_path(target: Path) -> None:
  """Catch impossible names during preview, without creating directories or taking locks."""
  if target.name.casefold().endswith(_LOCK_SUFFIX):
    raise ValueError("Choose an output name other than a GuardTax lock file.")
  if not target.parent.is_dir() and any(p.exists() and not p.is_dir() for p in target.parents):
    raise ValueError("A parent of this output is a file. Choose a directory for the output.")


@contextmanager
def claim_outputs(*paths: str | Path) -> Iterator[None]:
  """Reserve local outputs against other GuardTax writers before checking existence and until publication."""
  with ExitStack() as stack:
    for path in paths:
      target = Path(path).resolve()
      check_output_path(target)
      if not target.exists() or target.is_file():
        stack.enter_context(_claim(target))
    yield


def write_atomically(path: str | Path, text: str | Iterable[str]) -> None:
  """Publish UTF-8 text or chunks. New files are private. Only streams such as /dev/stdout are written in place."""
  target = Path(path)
  target.parent.mkdir(parents=True, exist_ok=True)
  chunks = (text,) if isinstance(text, str) else text
  if target.exists() and not target.is_file():
    with target.open("w", encoding="utf-8") as stream:
      stream.writelines(chunks)
    return
  target = target.resolve()  # replace the destination of a symlink, preserving the link
  with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=target.parent, delete=False) as handle:
    temporary = Path(handle.name)
    try:
      handle.writelines(chunks)
      handle.flush()
      os.fsync(handle.fileno())
      handle.close()
      if target.exists():
        temporary.chmod(stat.S_IMODE(target.stat().st_mode))
      temporary.replace(target)
    finally:
      temporary.unlink(missing_ok=True)


def require_absent(path: str | Path, *, overwrite: bool) -> None:
  """Refuse to destroy an existing file unless the caller asked for it."""
  if not overwrite and Path(path).is_file():
    raise ValueError(f"{path} already exists. Pass --overwrite to replace it.")
