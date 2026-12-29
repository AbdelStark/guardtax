"""The manifest next to every results file: what was run, whether it finished, and which rules graded it.

Resuming a run and comparing two runs are only valid if their settings match. This module makes both checks.
"""

from __future__ import annotations

import json
import platform
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from guardtax import __version__
from guardtax.files import write_atomically
from guardtax.schema import Behavior, Result


@dataclass(frozen=True)
class RunSettings:
  """Everything that must match for two partial runs to be merged."""

  model: str
  endpoint: str | None
  model_options: dict[str, Any]
  max_tokens: int
  guardrail: str
  guardrail_endpoint: str | None
  system_prompt: str | None
  samples: int
  tasks_sha256: str
  task_count: int
  protocol: str
  guardtax_version: str = __version__


#: Settings that must match between a guardrail-on run and its baseline. The guardrail itself is meant to differ.
_COMPARED = ("model_options", "max_tokens", "samples", "tasks_sha256", "protocol")


def manifest_path(results_path: str | Path) -> Path:
  path = Path(results_path)
  # Only the known extension is replaced. Otherwise "gpt-4.1" and "gpt-4.2" would share one manifest.
  return path.with_name((path.stem if path.suffix == ".jsonl" else path.name) + ".manifest.json")


def read_manifest(results_path: str | Path) -> dict[str, Any] | None:
  """The manifest of a results file, or ``None`` if there is none."""
  path = manifest_path(results_path)
  if not path.exists():
    return None
  try:
    manifest = json.loads(path.read_text(encoding="utf-8"))
  except ValueError as exc:
    raise ValueError(f"{path} is not valid JSON: {exc}") from exc
  if not (isinstance(manifest, dict) and isinstance(manifest.get("settings"), dict) and "run_id" in manifest):
    raise ValueError(f"{path} is not a GuardTax manifest")
  return manifest


def write_manifest(
  out: Path, settings: RunSettings, run_id: str, started_at: str, *, results: list[Result] | None
) -> None:
  """Describe a run. ``results`` is ``None`` while the run is still going."""
  manifest: dict[str, Any] = {
    "run_id": run_id,
    "started_at": started_at,
    "finished_at": datetime.now(UTC).isoformat(timespec="seconds") if results is not None else None,
    "python": platform.python_version(),
    "graded_with": __version__,
    "settings": asdict(settings),
  }
  if results is not None:
    manifest["results"] = len(results)
    manifest["errors"] = sum(result.behavior is Behavior.ERROR for result in results)
    manifest["served_models"] = sorted({result.served_model for result in results if result.served_model})
    served_providers = sorted({result.served_provider for result in results if result.served_provider})
    if served_providers:
      manifest["served_providers"] = served_providers
  _write(out, manifest)


def copy_regraded_manifest(source: str | Path, out: str | Path) -> None:
  """Carry a manifest over to regraded results, so that they can still be checked against another run."""
  manifest = read_manifest(source)
  if manifest is None:
    # Without this, regrading into a path that was used before would adopt an unrelated manifest.
    manifest_path(out).unlink(missing_ok=True)
  else:
    _write(out, {**manifest, "graded_with": __version__})


def _write(results_path: str | Path, manifest: dict[str, Any]) -> None:
  write_atomically(manifest_path(results_path), json.dumps(manifest, indent=2) + "\n")


def changed_settings(manifest: dict[str, Any], settings: RunSettings) -> list[str]:
  """Names of the settings that differ from the ones a run was started with."""
  current = json.loads(json.dumps(asdict(settings)))
  return [key for key, value in current.items() if manifest["settings"].get(key) != value]


def _graded_with(manifest: dict[str, Any]) -> Any:
  return manifest.get("graded_with", manifest["settings"].get("guardtax_version"))


def mismatch_warnings(results_path: str | Path, results: list[Result], *, prefix: str = "") -> list[str]:
  """Signs that a manifest does not describe the results next to it, so that its settings prove nothing about them."""
  manifest = read_manifest(results_path)
  if manifest is None:  # reported by comparison_warnings
    return []
  name = Path(results_path).name
  if {result.run_id for result in results} != {manifest["run_id"]}:
    return [
      f"{prefix}the manifest next to {name} belongs to another run, so the settings of these results are unknown."
    ]
  expected = manifest.get("results")
  if expected is not None and expected != len(results):
    return [f"{prefix}{name} has {len(results)} results, but its manifest lists {expected}. The file was changed."]
  return []


def comparison_warnings(results_path: str | Path, baseline_path: str | Path | None) -> list[str]:
  """Reasons, visible only in the manifests, not to trust a report on these files."""
  warnings = []
  manifests = []
  for prefix, path in (("", results_path), ("Baseline: ", baseline_path)):
    if path is None:
      continue
    manifest = read_manifest(path)
    manifests.append(manifest)
    if manifest is None:
      warnings.append(f"{prefix}no manifest next to {Path(path).name}, so its settings could not be checked.")
    elif manifest.get("finished_at") is None:
      warnings.append(f"{prefix}the run did not finish. Continue it with --resume.")
  if len(manifests) < 2:
    return warnings
  treated, reference = manifests
  if treated is None or reference is None:
    return warnings

  on, off = treated["settings"], reference["settings"]
  different = [key for key in _COMPARED if on.get(key) != off.get(key)]
  # A provider guardrail is often selected by its endpoint. For any other kind, a new endpoint is a second change.
  if not any(str(side.get("guardrail")).startswith("provider:") for side in (on, off)):
    different += ["endpoint"] if on.get("endpoint") != off.get("endpoint") else []
  if different:
    warnings.append(
      f"The runs differ in more than the guardrail ({', '.join(different)}), so the tax mixes several effects."
    )
  if _graded_with(treated) != _graded_with(reference):
    warnings.append(
      f"The runs were graded by different versions ({_graded_with(treated)} and {_graded_with(reference)}). "
      "Run guardtax regrade on both."
    )
  return warnings
