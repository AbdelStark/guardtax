"""Exercise the launcher with a private .env and a fake uv. Never inherit provider settings."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from guardtax.cli import build_parser

pytestmark = pytest.mark.skipif(not Path("/bin/bash").is_file(), reason="the launcher requires bash")
SCRIPT = Path(__file__).parents[1] / "scripts" / "run_openrouter_eval.sh"
MODEL = "openai:demo/test"
URL = "https://openrouter.ai/api/v1"

FAKE_UV = """#!/bin/bash
set -eu
printf '%s\\t' "${OPENAI_API_KEY-}" "${OPENROUTER_API_KEY-}" "${OPENAI_BASE_URL-}" "${UV_PROJECT-}" "$@" >> calls
echo >> calls
while [[ "$1" != guardtax ]]; do shift; done
shift
phase=$1
shift
out= json= dry=
while (( $# )); do
  case "$1" in
    --guardrail) phase=$2; shift ;;
    --out) out=$2; shift ;;
    --json) json=$2; shift ;;
    --dry-run) dry=1 ;;
  esac
  shift
done
if [[ -n "$dry" ]]; then phase=plan-$phase; fi
if [[ "$phase" == "${FAIL_PHASE-}" ]]; then exit "$FAIL_STATUS"; fi
if [[ -z "$dry" ]]; then
  mkdir -p "$(dirname "$out")"
  echo written > "$out"
  if [[ -n "$json" ]]; then echo written > "$json"; else echo '{}' > "${out%.jsonl}.manifest.json"; fi
fi
"""


@pytest.fixture
def root(tmp_path: Path) -> Path:
  (tmp_path / "scripts").mkdir()
  shutil.copy(SCRIPT, tmp_path / "scripts")
  uv = tmp_path / "uv"
  uv.write_text(FAKE_UV)
  uv.chmod(0o700)
  return tmp_path


def launch(root: Path, *flags: str, **settings: str) -> subprocess.CompletedProcess[str]:
  return subprocess.run(
    ["/bin/bash", root / "scripts" / SCRIPT.name, *flags],
    cwd=root.parent,
    env={"PATH": f"{root}:/usr/bin:/bin", **settings},
    capture_output=True,
    text=True,
    timeout=10,
    check=False,
  )


def calls(root: Path) -> list[list[str]]:
  plans = [line.rstrip("\t").split("\t") for line in (root / "calls").read_text().splitlines()]
  parser = build_parser()
  for plan in plans:
    parser.parse_args(plan[plan.index("guardtax") + 1 :])
  return plans


def test_default_dry_run_is_offline_and_keyless(root: Path) -> None:
  shutil.copyfile(SCRIPT.parents[1] / ".env.example", root / ".env")
  result = launch(root, "--dry-run", OPENAI_API_KEY="wrong")
  assert result.returncode == 0, result.stderr
  assert "secret" not in result.stdout + result.stderr
  assert not (root / "runs").exists()
  plans = calls(root)
  assert len(plans) == 8
  assert len({plan[plan.index("--model") + 1] for plan in plans}) == 4
  for plan in plans:
    assert plan[:4] == ["", "", URL, ""]
    assert {"--offline", "--no-sync", "--no-env-file", "--dry-run", 'provider={"allow_fallbacks":false}'} <= set(plan)
    assert "--resume" not in plan
    assert "--difficulty" not in plan


def test_env_data_only_trial_and_full_are_independently_resumable(root: Path) -> None:
  (root / "hook").write_text("touch injected\n")
  (root / ".env").write_text(
    "# ignore shell and uv settings\nBASH_ENV=./hook\nUV_PROJECT=bad\nOTHER=$(touch injected)\n"
    "OPENROUTER_API_KEY=secret\nCONCURRENCY=9\nSAMPLES=2\nGUARDRAIL_ON=keyword\n"
    "GUARDTAX_MODELS=\"openai:demo/test:fast\"\nOUT_ROOT='runs with spaces'\nOPENROUTER_ALLOW_FALLBACKS=1"
  )
  for flags, resume in [(("--trial",), False), ((), False), (("--trial",), True)]:
    result = launch(root, *flags, CONCURRENCY="3")
    assert result.returncode == 0, result.stderr
    assert "secret" not in result.stdout + result.stderr
    assert not (root / "injected").exists()
    plans = calls(root)
    assert len(plans) == 5
    for plan in plans[:-1]:
      assert plan[:4] == ["" if "--dry-run" in plan else "secret", "", URL, ""]
      assert ("--resume" in plan) == resume
      assert ("--difficulty" in plan) == bool(flags)
      assert "--model-arg" not in plan
      assert plan[plan.index("--samples") + 1] == "2"
      assert plan[plan.index("--concurrency") + 1] == "3"
    report = plans[-1]
    assert report[:4] == ["", "", URL, ""]
    base = "runs with spaces/trial" if flags else "runs with spaces"
    assert report[report.index("--baseline") + 1] == f"{base}/demo-test-fast/off.jsonl"
    assert report[report.index("--results") + 1] == f"{base}/demo-test-fast/on.jsonl"
    assert (root / base / "reports" / "demo-test-fast.md").exists()
    (root / "calls").unlink()


@pytest.mark.parametrize(
  ("name", "value"),
  [
    ("OPENROUTER_BASE_URL", "https://openrouter.ai@bad.invalid/api/v1"),
    ("OPENROUTER_API_KEY", "  "),
    ("GUARDTAX_MODELS", " "),
    ("GUARDTAX_MODELS", "openai:.."),
    ("GUARDTAX_MODELS", "openai:demo/../etc"),
    ("GUARDTAX_MODELS", f"{MODEL} anthropic:other"),
    ("GUARDTAX_MODELS", "openai:a/b-c openai:a-b/c"),
    ("GUARDTAX_MODELS", f"{MODEL} openai:Demo/test"),
    ("GUARDRAIL_ON", "passthrough"),
    ("OPENROUTER_ALLOW_FALLBACKS", "yes"),
    ("SAMPLES", "0"),
    ("CONCURRENCY", "1.5"),
    ("MAX_TOKENS", "$(touch injected)"),
  ],
)
def test_invalid_plan_never_starts(root: Path, name: str, value: str) -> None:
  result = launch(root, **({"OPENROUTER_API_KEY": "secret", "GUARDTAX_MODELS": MODEL} | {name: value}))
  assert result.returncode == 2
  assert "secret" not in result.stderr + result.stdout
  assert "bad.invalid" not in result.stderr
  assert not (root / "calls").exists()
  assert not (root / "injected").exists()


def test_flags_and_key_fail_closed(root: Path) -> None:
  assert launch(root, "--help").returncode == 0
  result = launch(root, "--unknown=secret")
  assert result.returncode == 2
  assert "secret" not in result.stderr
  assert launch(root).returncode == 2
  (root / ".env").write_text("OPENROUTER_API_KEY=secret")
  assert launch(root, OPENROUTER_API_KEY="").returncode == 2
  assert launch(root, GUARDRAIL_ON="system_prompt:./.env").returncode == 2
  assert not (root / "calls").exists()


@pytest.mark.parametrize(
  ("phase", "status", "live_calls"),
  [("plan-system_prompt", 2, 0), ("passthrough", 130, 1), ("system_prompt", 1, 2), ("report", 2, 3)],
)
def test_stop_on_first_failure_and_keep_old_report(root: Path, phase: str, status: int, live_calls: int) -> None:
  run = root / "runs" / "openrouter"
  (run / "demo-test").mkdir(parents=True)
  (run / "reports").mkdir()
  old = run / "reports" / "demo-test.md"
  old.write_text("previous")
  for arm in ("off", "on"):
    (run / "demo-test" / f"{arm}.jsonl").touch()
    (run / "demo-test" / f"{arm}.manifest.json").touch()
  result = launch(
    root,
    OPENROUTER_API_KEY="secret",
    GUARDTAX_MODELS=f"{MODEL} openai:b/next",
    FAIL_PHASE=phase,
    FAIL_STATUS=str(status),
  )
  assert result.returncode == status
  assert "report" in result.stderr.lower()
  assert old.read_text() == "previous"
  live = [plan for plan in calls(root) if "--dry-run" not in plan]
  assert len(live) == live_calls
  assert all("--resume" in plan for plan in live if "report" not in plan)


def test_resume_each_arm_separately_and_ignore_shell_internals(root: Path) -> None:
  model = root / "runs" / "openrouter" / "demo-test"
  model.mkdir(parents=True)
  (model / "off.jsonl").touch()
  (model / "off.manifest.json").touch()
  result = launch(root, "--dry-run", GUARDTAX_MODELS=MODEL, OPENROUTER_API_KEY="secret", names="../outside")
  assert result.returncode == 0, result.stderr
  off, on = calls(root)
  assert "--resume" in off
  assert "--resume" not in on
  assert off[:2] == on[:2] == ["", ""]
  assert "../outside" not in result.stdout


@pytest.mark.parametrize("output", ["demo-test/off.manifest.json", "reports/demo-test.md"])
def test_block_orphan_manifest_or_report_directory_before_live_calls(root: Path, output: str) -> None:
  dest = root / "runs" / "openrouter" / output
  dest.parent.mkdir(parents=True)
  if dest.suffix == ".md":
    dest.mkdir()
  else:
    dest.write_text("original")
  result = launch(root, OPENROUTER_API_KEY="secret", GUARDTAX_MODELS=MODEL)
  assert result.returncode == 2
  assert not (root / "calls").exists()


@pytest.mark.parametrize(
  "setting",
  [
    "GUARDRAIL_ON=system_prompt:.env",
    "OPENROUTER_BASE_URL=https://bad.invalid",
    "SAMPLES='2",
    "GUARDTAX_MODELS=openai:demo/sk-or-secret",
  ],
)
def test_invalid_dotenv_data_never_echoed(root: Path, setting: str) -> None:
  (root / ".env").write_text(f"OPENROUTER_API_KEY=sk-or-secret\n{setting}\n")
  result = launch(root)
  assert result.returncode == 2
  assert "bad.invalid" not in result.stdout + result.stderr
  assert "sk-or-secret" not in result.stdout + result.stderr
  assert not (root / "calls").exists()
