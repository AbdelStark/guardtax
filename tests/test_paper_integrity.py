"""The v4 audit must work from a fresh checkout without changing the historical paper."""

from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "paper/integrity"
pytestmark = pytest.mark.skipif(not SCRIPTS.is_dir(), reason="source distribution omits the paper")


@pytest.fixture
def audit(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
  monkeypatch.syspath_prepend(str(SCRIPTS))
  return importlib.import_module("verify_unified_paper")


def test_source_only_ignores_checkout_time(
  audit: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  readme = tmp_path / "README.md"
  readme.write_bytes(audit.README.read_bytes())
  os.utime(readme, (0, 0))
  monkeypatch.setattr(audit, "README", readme)
  monkeypatch.setenv("PATH", "")
  assert audit.main(["--source-only"]) == 0
  output = capsys.readouterr().out
  assert "SKIPPED" in output
  assert "PDF" in output
  assert "FINAL PDF SHA-256" in output


def test_source_only_rejects_replaced_provenance(
  audit: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  record = tmp_path / "process_record.md"
  record.write_bytes(audit.PREC.read_bytes().replace(b"08:53:27Z", b"09:53:27Z"))
  monkeypatch.setattr(audit, "PREC", record)
  assert audit.main(["--source-only"]) == 1
  assert "process_record.md" in capsys.readouterr().out


@pytest.fixture
def pilot(audit: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
  copy = shutil.copytree(audit.OR, tmp_path / "pilot")
  monkeypatch.setattr(audit, "OR", copy)
  return copy


def test_source_only_rejects_transcript_drift(
  audit: ModuleType, pilot: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  with (pilot / "x-ai-grok-4.7/on.jsonl").open("ab") as output:
    output.write(b"\n")
  assert audit.main(["--source-only"]) == 1
  assert "archive" in capsys.readouterr().out


def test_version_at_collection_is_distinct_from_regeneration(
  audit: ModuleType, pilot: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  path = pilot / "config.json"
  cfg = json.loads(path.read_bytes())
  cfg["guardtax_version_at_collection"] = cfg["guardtax_version"]
  path.write_text(json.dumps(cfg), encoding="utf-8")
  assert audit.main(["--source-only"]) == 1
  assert "collection version" in capsys.readouterr().out


def test_check_pass_rates_even_when_the_tax_is_unchanged(
  audit: ModuleType, pilot: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  path = pilot / "combined_summary.json"
  summary = json.loads(path.read_bytes())
  summary["models"][0]["baseline_conditions"]["trigger"]["pass_rate"]["value"] = 0.9
  path.write_text(json.dumps(summary), encoding="utf-8")
  assert audit.main(["--source-only"]) == 1
  assert "T7" in capsys.readouterr().out


@pytest.fixture
def deployed(audit: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
  copy = shutil.copytree(audit.DEP, tmp_path / "deployed")
  monkeypatch.setattr(audit, "DEP", copy)
  return copy


def test_table_six_rejects_reuse_of_frozen_means_in_current_reports(
  audit: ModuleType, deployed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  path = deployed / "combined_summary.json"
  summary = json.loads(path.read_bytes())
  usage = summary["runs"][10]["usage"]
  for field, frozen in zip(
    ("prompt_tokens", "completion_tokens", "reasoning_tokens"), (110.3, 782.4, 383.2), strict=True
  ):
    usage[field + "_mean"] = frozen
    usage[field + "_observed"] = 684
  # The old table rounds share to whole percent and cost to cents. Check the report's full precision too.
  summary["runs"][0]["usage"]["reasoning_share_of_completion"] += 0.0001
  summary["runs"][1]["usage"]["estimated_cost_usd"] += 0.0001
  summary["runs"][4]["usage"]["completion_tokens"] += 1
  summary["totals"]["completion_tokens_observed"] += 6
  path.write_text(json.dumps(summary), encoding="utf-8")
  assert audit.main(["--source-only"]) == 1
  output = capsys.readouterr().out
  for field in ("prompt_tokens", "completion_tokens", "reasoning_tokens"):
    assert f"{field}_mean" in output
    assert f"{field}_observed" in output
  assert "reasoning_share_of_completion" in output
  assert "estimated_cost_usd" in output
  assert "completion_tokens mismatch" in output
  assert "total completion_tokens_observed" in output


def test_table_six_still_checks_the_frozen_denominator_in_both_sources(
  audit: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  # Change both views after hashing to test the numeric comparison independently of provenance checks.
  parse_md = audit.parse_md_tables
  parse_tex = audit.extract_tex_tables
  monkeypatch.setattr(audit, "parse_md_tables", lambda text: parse_md(text.replace("110.3", "111.3")))
  monkeypatch.setattr(audit, "extract_tex_tables", lambda text: parse_tex(text.replace("110.3", "111.3")))
  assert audit.main(["--source-only"]) == 1
  assert "T6 row 10 frozen column 3 mismatch" in capsys.readouterr().out


def test_bad_table_data_stays_out_of_diagnostics(
  audit: ModuleType, deployed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  path = deployed / "combined_summary.json"
  summary = json.loads(path.read_bytes())
  token = "private" + "0" * 24
  summary["runs"][0]["coverage"]["hard_refusal"] = "Bearer " + token
  path.write_text(json.dumps(summary), encoding="utf-8")
  assert audit.main(["--source-only"]) == 1
  output = capsys.readouterr().out
  assert "T4" in output
  assert token[:8] not in output
  assert token[:8] not in str(audit.FAILURES)


def test_no_silent_fallback_or_local_path_in_errors(tmp_path: Path) -> None:
  result = subprocess.run(
    [sys.executable, str(SCRIPTS / "verify_unified_paper.py")],
    cwd=tmp_path,
    env={**os.environ, "PATH": ""},
    capture_output=True,
    text=True,
    timeout=30,
  )
  assert result.returncode != 0
  assert "--source-only" in result.stderr
  assert "Traceback" not in result.stderr
  assert str(SCRIPTS) not in result.stderr


@pytest.mark.parametrize("reader", ["pdftotext", "swift"])
def test_pdf_reader_uses_literal_path_and_timeout(
  audit: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reader: str
) -> None:
  path = tmp_path / 'a "quoted" path.pdf'
  monkeypatch.setattr(sys, "platform", "darwin" if reader == "swift" else "linux")
  monkeypatch.setattr("shutil.which", lambda name: name if name == reader else None)

  def read(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
    assert command[0] == reader
    assert command.count(str(path)) == 1
    assert sum(str(path) in arg for arg in command) == 1
    assert kwargs["timeout"]
    assert kwargs["check"]
    assert kwargs["capture_output"]
    output = '["one", "", "three"]' if reader == "swift" else "one\f\fthree\f"
    return subprocess.CompletedProcess(command, 0, stdout=output)

  monkeypatch.setattr(subprocess, "run", read)
  assert audit.extract_pdf_pages(path) == ["one", "", "three"]


def test_credential_failure_does_not_repeat_the_match(audit: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
  token = "private" + "0" * 24
  audit.check_leaks("Bearer " + token, "PDF")
  output = capsys.readouterr().out
  assert "Bearer" in output
  assert token[:8] not in output
  assert token[:8] not in str(audit.FAILURES)


@pytest.mark.parametrize("name", ["verify_final_parity.py", "verify_manuscript_numbers.py"])
def test_superseded_pilot_verifiers_direct_readers_to_v4(name: str, tmp_path: Path) -> None:
  result = subprocess.run(
    [sys.executable, str(SCRIPTS / name)], cwd=tmp_path, capture_output=True, text=True, timeout=30
  )
  assert result.returncode != 0
  assert "historical" in result.stderr.lower()
  assert "verify_unified_paper.py" in result.stderr
  assert "Traceback" not in result.stderr
  assert str(SCRIPTS) not in result.stderr
