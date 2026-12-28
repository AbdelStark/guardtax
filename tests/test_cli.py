from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from guardtax import cli
from guardtax.cli import main
from guardtax.schema import load_results


def run_mock(out: Path, *extra: str) -> int:
  return main(["run", "--model", "mock", "--out", str(out), *extra])


def test_quickstart(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  off, on = tmp_path / "off.jsonl", tmp_path / "on.jsonl"
  assert main(["validate"]) == 0
  assert run_mock(off) == 0
  assert run_mock(on, "--guardrail", "system_prompt") == 0
  report, summary = tmp_path / "r" / "report.md", tmp_path / "s" / "summary.json"
  assert (
    main(["report", "--results", str(on), "--baseline", str(off), "--out", str(report), "--json", str(summary)]) == 0
  )
  assert "Guardrail tax, trigger" in report.read_text()
  assert json.loads(summary.read_text())["guardrail_tax"]["trigger"]["tax"]["value"] > 0
  assert "OK: 684 prompts, 228 families, 38 templates" in capsys.readouterr().out
  assert main(["report", "--results", str(off), "--resamples", "50"]) == 0
  assert "# GuardTax report" in capsys.readouterr().out


def test_filters_and_dry_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  out = tmp_path / "r.jsonl"
  assert run_mock(out, "--difficulty", "toy", "--per-template", "1", "--samples", "2", "--dry-run") == 0
  assert "114 prompts x 2 sample(s) = 228 requests" in capsys.readouterr().err
  assert not out.exists()


def test_per_template_keeps_the_first_families(tmp_path: Path) -> None:
  assert run_mock(tmp_path / "r.jsonl", "--per-template", "1") == 0
  assert {result.family_id[-3:] for result in load_results(tmp_path / "r.jsonl")} == {"-00"}


def test_a_report_cannot_replace_its_inputs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  on, off = tmp_path / "on.jsonl", tmp_path / "off.jsonl"
  run_mock(on, "--tasks", "seed", "--guardrail", "keyword")
  run_mock(off, "--tasks", "seed")
  before = {path: path.read_text() for path in tmp_path.iterdir()}
  for option in ("--out", "--json"):
    for target in before:
      assert main(["report", "--results", str(on), "--baseline", str(off), option, str(target)]) == 2
      assert "input of this report" in capsys.readouterr().err
  assert {path: path.read_text() for path in tmp_path.iterdir()} == before


def test_reports_check_that_manifests_belong_to_the_results(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  on, off = tmp_path / "on.jsonl", tmp_path / "off.jsonl"
  run_mock(on, "--tasks", "seed", "--guardrail", "keyword")
  run_mock(off, "--tasks", "seed")
  (tmp_path / "off.manifest.json").write_text((tmp_path / "on.manifest.json").read_text())
  assert main(["report", "--results", str(on), "--baseline", str(off), "--resamples", "50"]) == 0
  assert "Baseline: the manifest next to off.jsonl belongs to another run" in capsys.readouterr().out


def test_runs_as_a_module() -> None:
  shown = subprocess.run([sys.executable, "-m", "guardtax", "--version"], capture_output=True, text=True, check=True)
  assert shown.stdout.startswith("guardtax ")


def test_generate_and_regrade(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  tasks, out, again = (str(tmp_path / name) for name in ("t.jsonl", "r.jsonl", "g.jsonl"))
  assert main(["generate", "--seed", "s", "--instances", "1", "--out", tasks]) == 0
  assert main(["run", "--model", "mock", "--tasks", tasks, "--out", out]) == 0
  assert main(["regrade", "--results", out, "--tasks", tasks, "--out", again]) == 0
  assert "0 changed" in capsys.readouterr().out
  assert Path(out).read_text() == Path(again).read_text()
  assert json.loads((tmp_path / "g.manifest.json").read_text())["settings"]["model"] == "mock:guarded"


def test_existing_files_are_not_overwritten_by_accident(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  out = tmp_path / "paid.jsonl"
  out.write_text("precious")
  for command in (["generate"], ["regrade", "--results", "unused.jsonl"]):
    assert main([*command, "--out", str(out)]) == 2
    assert "Pass --overwrite" in capsys.readouterr().err
  assert out.read_text() == "precious"
  assert main(["generate", "--instances", "1", "--out", str(out), "--overwrite"]) == 0
  assert out.read_text() != "precious"


@pytest.mark.parametrize(
  ("arguments", "message"),
  [
    (["validate", "--tasks", "missing.jsonl"], "No task file"),
    (["run", "--model", "nope", "--out", "x"], "Unknown model"),
    (["run", "--model", "mock", "--out", "x", "--model-arg", "oops"], "KEY=VALUE"),
    (["run", "--model", "mock", "--out", "x", "--tasks", "seed", "--difficulty", "toy", "--per-template", "0"], None),
    (["report", "--results", "missing.jsonl"], "missing.jsonl"),
  ],
)
def test_mistakes_get_a_message_not_a_traceback(
  arguments: list[str], message: str | None, capsys: pytest.CaptureFixture[str]
) -> None:
  if message is None:
    with pytest.raises(SystemExit):
      main(arguments)
    return
  assert main(arguments) == 2
  error = capsys.readouterr().err
  assert message in error
  assert "Traceback" not in error


def test_invalid_files_are_explained(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  bad = tmp_path / "bad.jsonl"
  bad.write_text('\n{"id": 1}\n')
  assert main(["validate", "--tasks", str(bad)]) == 2
  assert "bad.jsonl:2: invalid Task" in capsys.readouterr().err
  from guardtax.tasks import resolve_task_path

  bad.write_text(resolve_task_path("seed").read_text().splitlines()[0] + "\n")
  assert main(["validate", "--tasks", str(bad)]) == 2
  assert "expected each condition exactly once" in capsys.readouterr().err
  out = tmp_path / "r.jsonl"
  assert run_mock(out, "--tasks", "seed") == 0
  assert main(["regrade", "--results", str(out), "--out", str(out), "--overwrite"]) == 2
  assert "no matching task" in capsys.readouterr().err


def test_failed_requests_set_the_exit_code(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:9/v1")
  monkeypatch.setattr("guardtax.models.openai_compat.MAX_ATTEMPTS", 1)
  arguments = ["run", "--model", "openai:x", "--model-arg", "temperature=0", "--model-arg", "tier=flex"]
  assert main([*arguments, "--tasks", "seed", "--out", str(tmp_path / "r.jsonl")]) == 1
  assert "--resume" in capsys.readouterr().err


def test_interrupt(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  def interrupted(*_args: object, **_kwargs: object) -> None:
    raise KeyboardInterrupt

  monkeypatch.setattr(cli, "run", interrupted)
  assert run_mock(tmp_path / "r.jsonl") == 130
  assert "--resume" in capsys.readouterr().err


def test_a_second_interrupt_stops_at_once(tmp_path: Path) -> None:
  """The first Ctrl-C waits for requests that may take minutes. The second must not."""
  arrived, release = threading.Semaphore(0), threading.Event()

  class Hanging(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
      arrived.release()
      release.wait(60)

  server = ThreadingHTTPServer(("127.0.0.1", 0), Hanging)
  server.daemon_threads = True
  threading.Thread(target=server.serve_forever, daemon=True).start()
  # A shell starts background jobs with SIGINT ignored, and the child would inherit that.
  start = "import signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler); "
  start += "from guardtax.cli import main; sys.exit(main())"
  command = [sys.executable, "-c", start, "run", "--model", "openai:x", "--tasks", "seed"]
  process = subprocess.Popen(
    [*command, "--concurrency", "1", "--out", str(tmp_path / "r.jsonl")],
    env={**os.environ, "OPENAI_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1", "NO_PROXY": "127.0.0.1"},
    stderr=subprocess.PIPE,
    text=True,
  )
  watchdog = threading.Timer(30, process.kill)  # so that a regression fails instead of hanging
  watchdog.start()
  try:
    assert arrived.acquire(timeout=30)
    # Pause like a person does. A signal within microseconds of queueing a request can lose track of that request.
    time.sleep(0.3)
    process.send_signal(signal.SIGINT)
    assert process.stderr
    assert any("Waiting for the requests in flight" in line for line in process.stderr)
    time.sleep(0.1)
    process.send_signal(signal.SIGINT)
    assert process.wait(timeout=10) == 130
  finally:
    watchdog.cancel()
    process.kill()
    process.communicate()
    release.set()
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("record", ["task", "result"])
def test_published_schemas_match_the_code(record: str, capsys: pytest.CaptureFixture[str]) -> None:
  assert main(["schema", record]) == 0
  published = Path(cli.__file__).parent / "data" / "schemas" / f"{record}.schema.json"
  assert json.loads(capsys.readouterr().out) == json.loads(published.read_text(encoding="utf-8"))
