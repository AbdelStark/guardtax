"""The manifest next to every results file: what was run, whether it finished, and which rules graded it.

Resuming a run and comparing two runs are only valid if their settings match. This module makes both checks.
"""

from __future__ import annotations

import json
import math
import platform
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, StrictInt

from guardtax import __version__
from guardtax.files import check_output_path, read_limited, write_atomically
from guardtax.schema import MAX_RECORD_BYTES, Behavior, Count, Digest, NonBlank, Result, jsonl_sha256, strict_json_loads


class RunSettings(BaseModel):
  """Everything that must match for two partial runs to be merged."""

  model_config = ConfigDict(
    frozen=True,
    extra="forbid",
    hide_input_in_errors=True,
    allow_inf_nan=False,
    # Pydantic 2.7 reserves the entire "model_" prefix, including the public model_options field.
    protected_namespaces=("model_validate", "model_dump"),
  )

  model: NonBlank
  endpoint: str | None
  model_options: dict[str, JsonValue]
  max_tokens: Count
  guardrail: NonBlank
  guardrail_endpoint: str | None
  system_prompt: str | None
  samples: StrictInt = Field(gt=0)
  tasks_sha256: Digest
  task_count: StrictInt = Field(gt=0)
  protocol: NonBlank
  guardtax_version: NonBlank = __version__


class _Latency(BaseModel):
  model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, allow_inf_nan=False)

  observed: Count
  median: float | None = Field(strict=True, ge=0)
  p95: float | None = Field(strict=True, ge=0)


class _Manifest(BaseModel):
  model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

  run_id: NonBlank
  started_at: AwareDatetime
  finished_at: AwareDatetime | None
  python: NonBlank
  graded_with: NonBlank
  settings: RunSettings
  results: Count | None = None
  errors: Count | None = None
  served_models: list[str] | None = None
  served_providers: list[str] | None = None
  results_sha256: Digest | None = None
  attempts: Count | None = None
  error_rate: float | None = Field(default=None, strict=True, ge=0, le=1)
  latency_ms: _Latency | None = None


#: Settings that must match between a guardrail-on run and its baseline. The guardrail itself is meant to differ.
_COMPARED = ("model_options", "max_tokens", "samples", "tasks_sha256", "protocol")


def manifest_path(results_path: str | Path) -> Path:
  """Return the sibling sidecar name, stripping only the optional .jsonl suffix."""
  path = Path(results_path)
  if path.suffix.casefold() == ".jsonl":
    # Older releases kept uppercase extensions. Do not lose that sidecar on a case-insensitive volume.
    if path.with_name(path.name + ".manifest.json").exists():
      raise ValueError("Ambiguous results name. Move the original run and its manifest to a fresh matching pair.")
    path = path.with_suffix("")
  # Only the known extension is replaced. Otherwise "gpt-4.1" and "gpt-4.2" would share one manifest.
  return path.with_name(path.name + ".manifest.json")


def check_result_paths(out: Path) -> None:
  """Protect both members of a run from aliasing another file, even under --overwrite."""
  check_output_path(out)
  sidecar = manifest_path(out)
  peer = out.with_suffix("") if out.suffix.casefold() == ".jsonl" else out.with_name(out.name + ".jsonl")
  if out.name.casefold().endswith(".manifest.json") or peer.is_file() or (sidecar.exists() and not out.exists()):
    raise ValueError("This output could replace another run's manifest. Choose a new results name.")
  for path in (out, sidecar):
    if path.is_symlink() or (path.exists() and not path.is_file()):
      raise ValueError("Use regular files for the results and manifest, with no symbolic links.")


def read_manifest(results_path: str | Path) -> dict[str, Any] | None:
  """Read a sibling manifest. Only a missing file yields None. Damaged provenance is a ValueError."""
  path = manifest_path(results_path)
  if not path.exists() and not path.is_symlink():
    return None
  raw = read_limited(path, MAX_RECORD_BYTES, "manifest")
  try:
    data = strict_json_loads(raw)
  except ValueError:
    raise ValueError(f"{path} is not valid JSON. Restore its original contents.") from None
  try:
    manifest = _Manifest.model_validate(data)
    if "guardtax_version" not in data["settings"] or not isinstance(data["started_at"], str):
      raise ValueError
    if manifest.finished_at is not None and (
      not isinstance(data["finished_at"], str)
      or manifest.finished_at < manifest.started_at
      or manifest.results is None
      or manifest.errors is None
      or manifest.served_models is None
      # Pre-dev1 archives contain counts but no result hash or latency statistics.
      or (
        (manifest.graded_with == __version__ or manifest.results_sha256 is not None)
        and (
          manifest.results_sha256 is None
          or manifest.attempts is None
          or manifest.latency_ms is None
          or "error_rate" not in data
        )
      )
    ):
      raise ValueError
  except ValueError:
    raise ValueError(f"{path} is not a GuardTax manifest. Restore the original sidecar.") from None
  return dict(data)


def _totals(results: list[Result]) -> dict[str, Any]:
  """Hash ordered, normalized rows so harmless JSON whitespace changes do not break provenance."""
  errors = sum(r.behavior is Behavior.ERROR for r in results)
  times = sorted(r.latency_ms for r in results if r.latency_ms is not None)
  providers = sorted({r.served_provider for r in results if r.served_provider})
  return {
    "results": len(results),
    "results_sha256": jsonl_sha256(results),
    "errors": errors,
    "error_rate": errors / len(results) if results else None,
    "attempts": sum(r.attempts for r in results),
    "latency_ms": {
      "observed": len(times),
      "median": median(times) if times else None,
      "p95": times[math.ceil(0.95 * len(times)) - 1] if times else None,
    },
    "served_models": sorted({r.served_model for r in results if r.served_model}),
    **({"served_providers": providers} if providers else {}),
  }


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
    "settings": settings.model_dump(mode="json"),
  }
  if results is not None:
    manifest.update(_totals(results))
  _write(out, manifest)


def write_regraded_manifest(out: str | Path, manifest: dict[str, Any] | None, results: list[Result]) -> None:
  """Keep validated collection settings and record the new grades against the actual regraded rows."""
  if manifest is None:
    # Without this, regrading into a path that was used before would adopt an unrelated manifest.
    manifest_path(out).unlink(missing_ok=True)
  else:
    _write(out, {**manifest, **_totals(results), "graded_with": __version__})


def _write(results_path: str | Path, manifest: dict[str, Any]) -> None:
  write_atomically(manifest_path(results_path), json.dumps(manifest, indent=2, allow_nan=False) + "\n")


def _same(left: Any, right: Any) -> bool:
  # Python treats true, 1 and 1.0 as equal. Provider request fields distinguish those JSON types.
  return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def changed_settings(manifest: dict[str, Any], settings: RunSettings) -> list[str]:
  """Names of the settings that differ from the ones a run was started with."""
  previous = manifest["settings"]
  return [key for key, value in settings.model_dump().items() if key not in previous or not _same(previous[key], value)]


def mismatch_warnings(results_path: str | Path, results: list[Result], *, prefix: str = "") -> list[str]:
  """Signs that a manifest does not describe the results next to it, so that its settings prove nothing about them."""
  manifest = read_manifest(results_path)
  if manifest is None:  # reported by comparison_warnings
    return []
  name = Path(results_path).name
  if any(result.run_id != manifest["run_id"] for result in results):
    return [
      f"{prefix}the manifest next to {name} belongs to another run, so the settings of these results are unknown."
    ]
  expected = manifest.get("results")
  if expected is not None and expected != len(results):
    return [f"{prefix}{name} has {len(results)} results, but its manifest lists {expected}. The file was changed."]
  settings = manifest["settings"]
  if any(
    r.model != settings["model"] or r.guardrail != settings["guardrail"] or r.sample >= settings["samples"]
    for r in results
  ):
    return [f"{prefix}{name} has a different model, guardrail or sample range than its manifest."]
  # A run of 36 prompts once and one of 18 prompts twice can have identical row counts.
  observed = len({r.task_id for r in results})
  if observed > settings["task_count"] or (manifest["finished_at"] and observed != settings["task_count"]):
    return [f"{prefix}{name} has a different number of distinct prompts than planned."]
  if manifest["finished_at"] and len(results) != settings["samples"] * settings["task_count"]:
    return [f"{prefix}{name} does not cover the planned number of responses."]
  if manifest.get("results") is not None:
    totals = _totals(results)
    if "results_sha256" in manifest and totals["results_sha256"] != manifest["results_sha256"]:
      return [f"{prefix}{name} does not match the recorded results digest. Restore the original file."]
    if "results_sha256" in manifest and "served_providers" in totals and "served_providers" not in manifest:
      return [f"{prefix}{name} reports providers missing from its manifest. Restore the original sidecar."]
    if any(value != totals.get(key) for key, value in manifest.items() if key in totals or key == "served_providers"):
      return [f"{prefix}{name} disagrees with the recorded serving or error statistics."]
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
  different = [key for key in _COMPARED if not _same(on[key], off[key])]
  # A provider guardrail is often selected by its endpoint. For any other kind, a new endpoint is a second change.
  if not any(str(side.get("guardrail")).startswith("provider:") for side in (on, off)):
    different += ["endpoint"] if on.get("endpoint") != off.get("endpoint") else []
  if different:
    warnings.append(
      f"The runs differ in more than the guardrail ({', '.join(different)}), so the tax mixes several effects."
    )
  if on["guardtax_version"] != off["guardtax_version"]:
    warnings.append(
      "The runs were collected by different versions. Check request and adapter changes before comparing them. "
      "Regrading cannot recover missing provider signals."
    )
  if treated["graded_with"] != reference["graded_with"]:
    warnings.append(
      f"The runs were graded by different versions ({treated['graded_with']} and {reference['graded_with']}). "
      "Run guardtax regrade on both."
    )
  return warnings
