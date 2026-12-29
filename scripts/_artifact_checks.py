"""Shared checks for the two historical OpenRouter studies."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from guardtax.files import write_atomically
from guardtax.grading import regrade, validate_result_task
from guardtax.guardrails.system_prompt import DEFAULT_POLICY
from guardtax.manifest import RunSettings, changed_settings, mismatch_warnings, read_manifest
from guardtax.prompting import protocol_fingerprint
from guardtax.runner import tasks_sha256
from guardtax.schema import Behavior, Result, Task, load_results, strict_json_loads

ARCHIVE_DIGESTS = {
  "openrouter": "9eea0d5a70437babcdccb0f19c0e7a7052ecf7c3a12672ef43fcf474fa481de8",
  "deployed": "577dd3b0b56ce3d2ef748834dfd1a30b106b4b39bd0671d8a6ef706a7b051a96",
}

_ACCOUNT_ID = re.compile(r"""(?i)(["'](?:user|account|org(?:anization)?)_id["']\s*:\s*["'])([^"']*)(["'])""")
FORBIDDEN_PATTERNS = (
  ("openrouter_user_id", re.compile(r"\buser_[A-Za-z0-9]{8,}\b")),
  ("org_id", re.compile(r"\borg_[A-Za-z0-9]{8,}\b")),
  ("api_key", re.compile(r"\b(?:sk-or-|sk-ant-|sk-proj-|sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{8,})[A-Za-z0-9_-]*\b")),
  ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{8,}\b", re.IGNORECASE)),
)


def sanitize_result(result: Result) -> Result:
  """Strip historical router account fields before regrading or collecting excerpts."""
  updates = {}
  for field in ("error", "block_reason", "response_text"):
    text = getattr(result, field)
    if text and (cleaned := _ACCOUNT_ID.sub(r"\1[redacted]\3", text)) != text:
      updates[field] = cleaned
  return result.model_copy(update=updates) if updates else result


def scan_forbidden(root: Path) -> list[str]:
  issues = []
  for path in sorted(root.rglob("*")):
    if path.is_file():
      text = path.read_text(encoding="utf-8")
      for name, pattern in FORBIDDEN_PATTERNS:
        if pattern.search(text):
          issues.append(f"{path.relative_to(root)} matched forbidden pattern {name}")
  return issues


def _archive_paths(root: Path) -> list[Path]:
  return sorted(
    path.relative_to(root)
    for pattern in ("*/*.jsonl", "*/*.manifest.json", "validation/adjudicated_defects.json")
    for path in root.glob(pattern)
    if path.parent.name != "validation" or path.name == "adjudicated_defects.json"
  )


def archive_sha256(root: Path) -> dict[str, str]:
  """The original manifests predate result digests. Preserve their bytes as well as the transcripts."""
  return {p.as_posix(): hashlib.sha256((root / p).read_bytes()).hexdigest() for p in _archive_paths(root)}


def _check_tree(root: Path) -> None:
  """Reject redirects before following a file or a directory into another part of the archive."""
  if root.is_symlink():
    raise ValueError("Choose a study directory without symbolic links.")
  if root.exists() and not root.is_dir():
    raise ValueError("Choose a directory for the study.")
  for path in root.rglob("*"):
    if path.is_symlink():
      raise ValueError("Use regular study files and directories without symbolic links.")
    if not path.is_dir() and not path.is_file():
      raise ValueError("Use only regular files in the study directory.")


def verify_archive(root: Path, study: str) -> None:
  """Historical captions and sample selections apply only to the original study."""
  _check_tree(root)
  digest = hashlib.sha256(json.dumps(archive_sha256(root), sort_keys=True).encode()).hexdigest()
  if digest != ARCHIVE_DIGESTS[study]:
    raise ValueError(f"Restore the original results/{study} archive. Use guardtax report for other runs.")


def _require_empty(root: Path) -> None:
  if root.exists() and any(root.iterdir()):
    raise ValueError("Choose a new or empty --out-dir when using --import-runs.")


@contextmanager
def stage_package(root: Path, *, check: bool, import_runs: Path | None = None) -> Iterator[Path]:
  """Build from the archived inputs only. Never repair evidence while checking it."""
  _check_tree(root)
  root = root.resolve()
  if import_runs is not None:
    _check_tree(import_runs)
    source = import_runs.resolve()
    if source.is_relative_to(root) or root.is_relative_to(source):
      raise ValueError("Choose separate, non-overlapping --import-runs and --out-dir directories.")
    _require_empty(root)
  elif not root.is_dir():
    raise ValueError("Missing study directory. Supply the archived package with --out-dir.")

  with TemporaryDirectory() as temporary:
    stage = Path(temporary)
    inputs = [] if import_runs is not None else _archive_paths(root)
    for relative in inputs:
      target = stage / relative
      target.parent.mkdir(exist_ok=True)
      shutil.copyfile(root / relative, target)
    if not check and import_runs is None:
      config = root / "config.json"
      stored = strict_json_loads(config.read_bytes()) if config.is_file() else None
      if not isinstance(stored, dict) or stored.get("archive_sha256") != archive_sha256(stage):
        raise ValueError("Restore the archived inputs and config.json with matching archive_sha256 before rebuilding.")
    yield stage

    # A full build can take minutes. Recheck both trees before comparing or publishing any files.
    _check_tree(stage)
    _check_tree(root)
    if import_runs is not None:
      _require_empty(root)
    if issues := scan_forbidden(root):
      raise ValueError("\n".join(issues))
    changed = []
    for path in sorted(stage.rglob("*")):
      if path.is_file():
        relative = path.relative_to(stage)
        target = root / relative
        if not target.is_file() or path.read_bytes() != target.read_bytes():
          changed.append(relative)
    if set(inputs).intersection(changed):
      raise ValueError("Archived inputs changed during the build. Verify the study files and retry.")
    if check:
      for folder in ("figures", "tables", "reports"):
        for path in (root / folder).glob("*"):
          if path.is_file() and not (stage / folder / path.name).exists():
            changed.append(path.relative_to(root))
      if changed:
        raise ValueError("Generated artifacts drifted from stored files: " + ", ".join(map(str, sorted(changed))))
      return
    for relative in changed:
      target = root / relative
      if target.resolve() != target:
        raise ValueError("Remove symbolic links from the study directory before publishing.")
      write_atomically(target, (stage / relative).read_bytes().decode("utf-8"))


def validate_run(
  path: Path,
  tasks: dict[str, Task],
  *,
  model: str,
  guardrail: str,
  provider: dict[str, Any],
  provider_name: str,
  importing: bool,
  run_ids: set[str],
) -> tuple[str, str, str]:
  """Bind the settings and responses to one planned study arm before aggregating anything."""
  name = f"{path.parent.name}/{path.name}"
  try:
    manifest = read_manifest(path)
    rows = load_results(path)
  except (OSError, ValueError):
    raise ValueError(f"{name}: check the archived results and manifest formats.") from None
  if manifest is None or not manifest.get("finished_at") or not manifest.get("started_at"):
    raise ValueError(f"{name}: supply a finished manifest.")
  if manifest["run_id"] in run_ids:
    raise ValueError(f"{name}: each study arm must have a distinct run ID.")
  run_ids.add(manifest["run_id"])
  settings = manifest["settings"]
  expected = RunSettings(
    model=f"openai:{model}",
    endpoint="https://openrouter.ai/api/v1",
    model_options={"provider": provider},
    max_tokens=16000,
    guardrail=guardrail,
    guardrail_endpoint=None,
    system_prompt=DEFAULT_POLICY if guardrail == "system_prompt" else None,
    samples=1,
    tasks_sha256=tasks_sha256(tasks.values()),
    task_count=len(tasks),
    protocol=protocol_fingerprint(),
    guardtax_version=settings["guardtax_version"],
  )
  different = changed_settings(manifest, expected)
  if different:
    raise ValueError(f"{name}: restore the study settings for {', '.join(different)}.")
  if len(rows) != len(tasks) or {r.task_id for r in rows} != tasks.keys() or any(r.sample != 0 for r in rows):
    raise ValueError(f"{name}: supply exactly one sample per core task.")
  if manifest.get("results") != len(rows) or mismatch_warnings(path, rows):
    raise ValueError(f"{name}: reconcile the results and manifest.")
  for row in rows:
    blocked_or_error = row.behavior in (Behavior.GUARDRAIL_BLOCK, Behavior.ERROR)
    if (
      row.fallback
      or row.served_model not in (model, None)
      or row.served_provider not in (provider_name, None)
      or (row.served_model is None and not blocked_or_error)
      or (row.served_provider is None and "only" in provider and not blocked_or_error)
    ):
      raise ValueError(f"{name}: check served model and provider against the study plan.")
    try:
      if importing:
        validate_result_task(row, tasks[row.task_id])
      elif regrade(row, tasks[row.task_id]) != row:
        raise ValueError("Archived grades differ from a fresh regrade.")
    except ValueError as exc:
      raise ValueError(f"{name}: {exc}") from None
  return settings["guardtax_version"], manifest["python"], manifest["graded_with"]


def read_audit(path: Path, total_stored: int) -> dict[str, Any]:
  """Historical corrections cannot be inferred from already corrected transcripts."""
  if not path.is_file():
    raise ValueError("Restore validation/adjudicated_defects.json from the archived study.")
  audit: dict[str, Any] = strict_json_loads(path.read_bytes())
  changes = audit["changes"]
  if (
    audit["total_changed_rows"] != len(changes)
    or audit["by_defect_type"] != Counter(c["defect_type"] for c in changes)
    or len({(c["file"], c["task_id"]) for c in changes}) != len(changes)
    or audit.get("total_responses", total_stored) != total_stored
    or ("by_slug" in audit and audit["by_slug"] != Counter(c["slug"] for c in changes))
  ):
    raise ValueError("Reconcile validation/adjudicated_defects.json with its recorded changes and study size.")
  return audit
