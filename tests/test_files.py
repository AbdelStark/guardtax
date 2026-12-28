from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from guardtax.files import write_atomically


def test_a_failed_write_keeps_the_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  target = tmp_path / "results.jsonl"
  target.write_text("paid for")

  def disk_full(_self: Path, _target: Path) -> None:
    raise OSError("No space left on device")

  monkeypatch.setattr(Path, "replace", disk_full)
  with pytest.raises(OSError, match="No space"):
    write_atomically(target, "new")
  assert target.read_text() == "paid for"
  assert list(tmp_path.iterdir()) == [target]


def test_permissions_and_links_survive(tmp_path: Path) -> None:
  """A private task set must not become readable to others because it was regenerated."""
  target, link = tmp_path / "private.jsonl", tmp_path / "link.jsonl"
  target.write_text("old")
  target.chmod(0o600)
  link.symlink_to(target)
  write_atomically(link, "new")
  assert link.is_symlink()
  assert (target.read_text(), target.stat().st_mode & 0o777) == ("new", 0o600)


def test_special_files_are_written_in_place(tmp_path: Path) -> None:
  """``--out /dev/stdout`` in a pipeline must write to the pipe, not try to replace it."""
  pipe = tmp_path / "pipe"
  os.mkfifo(pipe)
  with ThreadPoolExecutor(1) as executor:
    reader = executor.submit(pipe.read_text)
    write_atomically(pipe, "text")
    assert reader.result(timeout=10) == "text"
  assert pipe.is_fifo()
