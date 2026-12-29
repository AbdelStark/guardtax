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


def test_a_write_never_touches_a_predictable_temporary_name(tmp_path: Path) -> None:
  victim = tmp_path / "other"
  victim.write_text("unrelated")
  target = tmp_path / "results"
  trap = tmp_path / "results.tmp"
  trap.symlink_to(victim)
  write_atomically(target, "new")
  assert victim.read_text() == "unrelated"
  assert trap.is_symlink()
  assert target.read_text() == "new"


def test_new_files_are_private(tmp_path: Path) -> None:
  target = tmp_path / "private"
  write_atomically(target, "held out")
  assert target.stat().st_mode & 0o777 == 0o600


def test_overlapping_writers_cannot_claim_the_same_destination(tmp_path: Path) -> None:
  from guardtax.files import claim_outputs

  target, other, alias = (tmp_path / name for name in ("target", "other", "alias"))
  alias.symlink_to(target)
  with (
    claim_outputs(target),
    claim_outputs(other),
    pytest.raises(ValueError, match="another writer"),
    claim_outputs(alias),
  ):
    pytest.fail("another writer started")
  with claim_outputs(target):
    write_atomically(target, "complete")
  assert list(tmp_path.glob(".*.guardtax.lock")) == []


def test_lock_does_not_replace_an_existing_file(tmp_path: Path) -> None:
  from guardtax.files import claim_outputs

  existing = tmp_path / ".x.guardtax.lock"
  existing.write_text("other")
  with pytest.raises(ValueError, match="lock"), claim_outputs(tmp_path / "x"):
    pytest.fail("an unrelated file was used")
  assert existing.read_text() == "other"


@pytest.mark.skipif(os.name == "nt", reason="POSIX advisory locks")
def test_separate_writer_after_abrupt_exit(tmp_path: Path) -> None:
  """OS release must make a dead worker's lock recoverable without deleting a live writer's lock."""
  import subprocess
  import sys

  from guardtax.files import claim_outputs

  target = tmp_path / "paid"
  script = """
import os, sys
from guardtax.files import claim_outputs
with claim_outputs(sys.argv[1]):
  os._exit(23)
"""
  with claim_outputs(target):
    busy = subprocess.run([sys.executable, "-c", script, str(target)], capture_output=True, timeout=15)
    assert busy.returncode == 1
    assert b"another writer" in busy.stderr
  crash = subprocess.run([sys.executable, "-c", script, str(target)], timeout=15)
  assert crash.returncode == 23
  with claim_outputs(target):
    write_atomically(target, "recovered")
  assert target.read_text() == "recovered"
  assert list(tmp_path.iterdir()) == [target]


def test_an_interrupted_generator_does_not_publish_a_prefix(tmp_path: Path) -> None:
  from collections.abc import Iterator

  def interrupted() -> Iterator[str]:
    yield "only a prefix"
    raise KeyboardInterrupt

  target = tmp_path / "test"
  target.write_text("complete")
  with pytest.raises(KeyboardInterrupt):
    write_atomically(target, interrupted())
  assert target.read_text() == "complete"
  assert list(tmp_path.iterdir()) == [target]


def test_configuration_files_are_bounded_before_parsing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  from guardtax import manifest
  from guardtax.guardrails import system_prompt

  target = tmp_path / "run"
  sidecar = manifest.manifest_path(target)
  sidecar.write_bytes(b" " * 2048)
  monkeypatch.setattr(manifest, "MAX_RECORD_BYTES", 1024, raising=False)
  monkeypatch.setattr(system_prompt, "MAX_POLICY_BYTES", 1024, raising=False)
  with pytest.raises(ValueError, match="size limit"):
    manifest.read_manifest(target)
  with pytest.raises(ValueError, match="size limit"):
    system_prompt.read_policy(sidecar)


def test_a_tiny_manifest_does_not_reserve_the_maximum_record(tmp_path: Path) -> None:
  import subprocess
  import sys

  path = tmp_path / "manifest"
  path.write_bytes(b"a" * 1024)
  # Isolate tracemalloc from the suite and compare orders of magnitude, not timings or allocator internals.
  script = """
import sys, tracemalloc
from pathlib import Path
from guardtax.files import read_limited
from guardtax.schema import MAX_RECORD_BYTES
tracemalloc.start()
data = read_limited(Path(sys.argv[1]), MAX_RECORD_BYTES, "manifest")
print(len(data), tracemalloc.get_traced_memory()[1])
"""
  probe = subprocess.run([sys.executable, "-c", script, str(path)], capture_output=True, check=True, timeout=15)
  length, peak_bytes = map(int, probe.stdout.split())
  assert length == 1024
  assert peak_bytes < 4 * 1024 * 1024
