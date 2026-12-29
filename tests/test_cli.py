from __future__ import annotations

import json
import os
import shlex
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
from guardtax.models import ModelResponse
from guardtax.schema import Task, load_results, write_jsonl


def run_mock(out: Path, *extra: str) -> int:
  return main(["run", "--model", "mock", "--out", str(out), *extra])


def test_quickstart(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
  readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
  demo = readme.split("## Quickstart")[1].split("## Core workflows")[0]
  monkeypatch.chdir(tmp_path)
  commands = [shlex.split(line)[4:] for line in demo.splitlines() if line.startswith("uv run --offline guardtax ")]
  assert [args[0] for args in commands] == ["validate", "run", "run", "report", "regrade"]
  for args in commands:
    if args[0] == "run":
      assert args[1:3] == ["--model", "mock"]
      assert args.count("--model") == 1
      assert not any(arg.startswith(("--model=", "--guardrail=llama_guard", "llama_guard:")) for arg in args)
    assert main(args) == 0
  run = tmp_path / "runs" / "demo"
  report = (run / "report.md").read_text()
  summary = json.loads((run / "summary.json").read_text())["guardrail_tax"]
  assert "Guardrail tax, trigger" in report
  for key in ("overall", "trigger"):
    value = f"{100 * summary[key]['tax']['value']:+.1f}"
    assert f"{value} pp" in demo
    assert f"**{value}**" in report
  stdout = capsys.readouterr().out
  assert "OK: 684 prompts, 228 families, 38 templates" in stdout
  assert "Regraded 684 results, 0 changed" in stdout
  off = run / "off.jsonl"
  assert main(["report", "--results", str(off), "--resamples", "50"]) == 0
  assert "# GuardTax report" in capsys.readouterr().out


def test_filters_and_dry_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  out = tmp_path / "r.jsonl"
  assert run_mock(out, "--difficulty", "toy", "--per-template", "1", "--samples", "2", "--dry-run") == 0
  assert "114 prompts x 2 sample(s) = 228 requests" in capsys.readouterr().err
  assert not out.exists()


def test_empty_selection_fails_before_a_run(
  tmp_path: Path, seed: list[Task], capsys: pytest.CaptureFixture[str]
) -> None:
  tasks, out = tmp_path / "toy.jsonl", tmp_path / "out.jsonl"
  write_jsonl([task for task in seed if task.difficulty == "toy"], tasks)
  assert run_mock(out, "--tasks", str(tasks), "--difficulty", "undergraduate") == 2
  assert "filters leave no tasks" in capsys.readouterr().err
  assert not out.exists()


def test_directory_is_not_an_output_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  assert run_mock(tmp_path, "--dry-run") == 2
  assert "directory" in capsys.readouterr().err
  assert not list(tmp_path.iterdir())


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
  assert main(["report", "--results", str(on), "--baseline", str(off), "--resamples", "50"]) == 2
  assert "Baseline: the manifest next to off.jsonl belongs to another run" in capsys.readouterr().err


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
  assert main(["generate", "--seed", "fixture", "--instances", "1", "--out", str(out), "--overwrite"]) == 0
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
  def failed(*_args: object, **_kwargs: object) -> ModelResponse:
    return ModelResponse("", error="scripted failure")

  monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1/v1")
  monkeypatch.setattr("guardtax.models.OpenAICompatModel.complete", failed)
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


@pytest.mark.parametrize(
  "pairs",
  [
    ["temperature=1", "temperature=2"],
    ["n=2"],
    ["x="],
    ["key"],
    ["x=1e400"],
    ["x=NaN"],
    ["x={" + '"a":0,"a":1' + "}"],
    ["x=[bad"],
    ["api_key=never-display"],
  ],
)
def test_bad_options_are_rejected_even_on_dry_runs(
  tmp_path: Path, capsys: pytest.CaptureFixture[str], pairs: list[str]
) -> None:
  options = [item for pair in pairs for item in ("--model-arg", pair)]
  assert (
    main(["run", "--model", "openai:model", "--tasks", "seed", "--out", str(tmp_path / "out"), "--dry-run", *options])
    == 2
  )
  assert "never-display" not in capsys.readouterr().err
  assert not list(tmp_path.iterdir())


def test_dry_runs_validate_the_plan_without_credentials(tmp_path: Path) -> None:
  args = ["run", "--tasks", "seed", "--out", str(tmp_path / "trial"), "--dry-run", "--model"]
  assert main([*args, "openai:demo"]) == 0
  assert main([*args, "unknown"]) == 2
  assert main([*args, "openai:demo", "--guardrail", "invalid"]) == 2
  assert not list(tmp_path.iterdir())


def test_malformed_argument_is_not_echoed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  assert run_mock(tmp_path / "test", "--model-arg", "never-display") == 2
  assert "never-display" not in capsys.readouterr().err


def test_private_generation_needs_an_unpublished_seed(tmp_path: Path) -> None:
  args = ["generate", "--instances", "1", "--out", str(tmp_path / "test")]
  assert main(args) == 2
  assert not list(tmp_path.iterdir())
  assert main([*args, "--split", "core"]) == 0


def test_regrade_binds_the_answer_key_even_when_the_prompt_is_identical(tmp_path: Path, seed: list[Task]) -> None:
  source, new, tasks = (tmp_path / name for name in ("in.jsonl", "out.jsonl", "custom.jsonl"))
  assert run_mock(source, "--tasks", "seed") == 0
  write_jsonl([t.model_copy(update={"answer": 4}) if t.family_id == seed[0].family_id else t for t in seed], tasks)
  assert main(["validate", "--tasks", str(tasks)]) == 0
  assert main(["regrade", "--results", str(source), "--tasks", str(tasks), "--out", str(new)]) == 2
  assert not new.exists()


def test_regrade_verifies_the_ordered_subset_and_refreshes_the_digest(tmp_path: Path) -> None:
  source, new = tmp_path / "in.jsonl", tmp_path / "out.jsonl"
  assert run_mock(source, "--per-template", "1", "--difficulty", "toy") == 0
  assert main(["regrade", "--results", str(source), "--out", str(new)]) == 0
  from guardtax.manifest import mismatch_warnings

  assert mismatch_warnings(new, load_results(new)) == []


def test_regrade_rejects_an_invalid_manifest_before_replacing_existing_output(tmp_path: Path) -> None:
  source, new = tmp_path / "in.jsonl", tmp_path / "out.jsonl"
  assert run_mock(source, "--tasks", "seed") == 0
  new.write_text("paid")
  (tmp_path / "in.manifest.json").write_text("{}")
  assert main(["regrade", "--results", str(source), "--tasks", "seed", "--out", str(new), "--overwrite"]) == 2
  assert new.read_text() == "paid"


def test_regrade_protects_the_source_and_both_sidecars(tmp_path: Path) -> None:
  source = tmp_path / "in.jsonl"
  assert run_mock(source, "--tasks", "seed") == 0
  before = {path: path.read_bytes() for path in tmp_path.iterdir()}
  for target in (*before, source.with_suffix("")):
    assert main(["regrade", "--results", str(source), "--tasks", "seed", "--out", str(target), "--overwrite"]) == 2
    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_reports_cannot_silently_replace_a_second_output_or_a_paid_run(tmp_path: Path) -> None:
  source, other = tmp_path / "in.jsonl", tmp_path / "other.jsonl"
  assert run_mock(source, "--tasks", "seed") == 0
  assert run_mock(other, "--tasks", "seed") == 0
  args = ["report", "--results", str(source), "--resamples", "50"]
  before = {path: path.read_bytes() for path in tmp_path.iterdir()}
  for target in (other, tmp_path / "other.manifest.json"):
    assert main([*args, "--out", str(target)]) == 2
    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before
  output = str(tmp_path / "both")
  assert main([*args, "--out", output, "--json", output]) == 2
  assert not Path(output).exists()


@pytest.mark.parametrize("filename", ["paid.MANIFEST.JSON", "only.JSONL", ".paid.guardtax.LOCK"])
def test_report_reserves_evidence_names_even_on_case_insensitive_volumes(tmp_path: Path, filename: str) -> None:
  source = tmp_path / "in.jsonl"
  assert run_mock(source, "--tasks", "seed") == 0
  target = tmp_path / filename
  target.write_bytes(b"paid")
  assert main(["report", "--results", str(source), "--resamples", "50", "--out", str(target)]) == 2
  assert target.read_bytes() == b"paid"


def test_mixed_case_result_names_never_strand_an_existing_sidecar(tmp_path: Path) -> None:
  out = tmp_path / "paid.JsOnL"
  assert run_mock(out, "--tasks", "seed") == 0
  manifest = tmp_path / "paid.manifest.json"
  assert manifest.is_file()
  assert run_mock(manifest.with_name("another.MANIFEST.JSON"), "--tasks", "seed") == 2
  legacy = tmp_path / "paid.JsOnL.manifest.json"
  manifest.rename(legacy)
  before = {path: path.read_bytes() for path in tmp_path.iterdir()}
  assert run_mock(out, "--tasks", "seed", "--overwrite") == 2
  assert main(["report", "--results", str(out), "--resamples", "50"]) == 2
  assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_preview_rejects_reserved_or_unusable_paths_without_writing(tmp_path: Path) -> None:
  existing = tmp_path / "existing"
  existing.write_text("data")
  for out in (tmp_path / "out" / ".run.guardtax.LOCK", existing / "nested" / "run.jsonl"):
    assert run_mock(out, "--tasks", "seed", "--dry-run") == 2
  assert list(tmp_path.iterdir()) == [existing]
  assert existing.read_text() == "data"


@pytest.mark.parametrize("filename", ["run.jsonl", "run.manifest.json"])
def test_overwrite_never_follows_a_symlink_in_a_run_pair(tmp_path: Path, filename: str) -> None:
  out = tmp_path / "run.jsonl"
  out.write_text("previous")
  victim = tmp_path / "private"
  victim.write_text("paid")
  link = tmp_path / filename
  link.unlink(missing_ok=True)
  link.symlink_to(victim)
  assert run_mock(out, "--tasks", "seed", "--overwrite") == 2
  assert link.is_symlink()
  assert victim.read_text() == "paid"
  if link != out:
    assert out.read_text() == "previous"


def test_run_never_replaces_the_task_or_policy_input(tmp_path: Path) -> None:
  from guardtax.tasks import resolve_task_path

  tasks, policy = tmp_path / "tasks.jsonl", tmp_path / "policy"
  tasks.write_bytes(resolve_task_path("seed").read_bytes())
  policy.write_text("Be careful")
  before = {path: path.read_bytes() for path in tmp_path.iterdir()}
  for target in (tasks, policy):
    assert run_mock(target, "--tasks", str(tasks), "--guardrail", f"system_prompt:{policy}", "--overwrite") == 2
    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_resume_preflight_rejects_mismatches_without_work_or_writes(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  out = tmp_path / "prior.jsonl"
  assert run_mock(out, "--tasks", "seed") == 0
  args = ("--tasks", "seed", "--resume", "--dry-run")
  before = {path: path.read_bytes() for path in tmp_path.iterdir()}
  assert run_mock(out, *args, "--samples", "2") == 2
  assert run_mock(out, *args) == 0
  assert "0 remaining" in capsys.readouterr().err
  assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_regrade_without_a_sidecar_warns_and_discards_stale_provenance(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  source, dest = tmp_path / "source.jsonl", tmp_path / "graded.jsonl"
  assert run_mock(source, "--tasks", "seed") == 0
  assert run_mock(dest, "--tasks", "seed") == 0
  (tmp_path / "source.manifest.json").unlink()
  assert main(["regrade", "--results", str(source), "--out", str(dest), "--tasks", "seed", "--overwrite"]) == 0
  assert "answer key cannot be verified" in capsys.readouterr().err
  assert not (tmp_path / "graded.manifest.json").exists()


def test_a_mismatched_sidecar_cannot_ride_along_with_a_regrade(tmp_path: Path) -> None:
  source = tmp_path / "source.jsonl"
  assert run_mock(source, "--tasks", "seed") == 0
  data = source.read_text().replace("Working through", "Stepping through")
  source.write_text(data)
  assert main(["regrade", "--results", str(source), "--out", str(tmp_path / "new"), "--tasks", "seed"]) == 2
  assert not (tmp_path / "new").exists()


def test_a_known_mismatch_cannot_publish_new_numbers(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  source, out = tmp_path / "r.jsonl", tmp_path / "report.md"
  assert run_mock(source, "--tasks", "seed") == 0
  lines = source.read_bytes().splitlines()
  changed = json.loads(lines[0]) | {"response_text": "changed after collection"}
  source.write_bytes(b"\n".join([json.dumps(changed).encode(), *lines[1:]]))
  out.write_text("previous")
  assert main(["report", "--results", str(source), "--out", str(out), "--resamples", "50"]) == 2
  assert "digest" in capsys.readouterr().err
  assert out.read_text() == "previous"


def test_a_report_cannot_overwrite_an_unaccompanied_jsonl_file(tmp_path: Path) -> None:
  source, other = tmp_path / "run.jsonl", tmp_path / "paid.jsonl"
  assert run_mock(source, "--tasks", "seed") == 0
  other.write_text("only copy")
  assert main(["report", "--results", str(source), "--json", str(other), "--resamples", "50"]) == 2
  assert other.read_text() == "only copy"


def test_a_dry_run_flags_an_output_that_would_fail_when_live(tmp_path: Path) -> None:
  source = tmp_path / "run.jsonl"
  assert run_mock(source, "--tasks", "seed") == 0
  before = source.read_bytes()
  assert run_mock(source, "--tasks", "seed", "--dry-run") == 2
  assert run_mock(source, "--tasks", "seed", "--overwrite", "--dry-run") == 0
  assert source.read_bytes() == before


def test_json_events_identify_saved_rows_and_restore_normal_logging(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  from datetime import UTC, datetime

  out = tmp_path / "demo.jsonl"
  assert run_mock(out, "--tasks", "seed", "--log-json", "--samples", "2") == 0
  raw = capsys.readouterr().err
  events = [json.loads(line) for line in raw.splitlines()]
  rows = load_results(out)
  assert len(events) >= len(rows)
  assert all(datetime.fromisoformat(event["timestamp"]).tzinfo is UTC for event in events)
  assert events[0]["event"] == "plan"
  assert events[-1]["event"] == "finished"
  assert events[-1]["errors"] == 0
  assert events[-1]["completed"] == 72
  assert events[-1]["run_id"] == rows[0].run_id
  stored = [event for event in events if event["event"] == "response_saved"]
  assert len({event["trace_id"] for event in stored}) == 72
  assert all(event["level"] == "INFO" and event["trace_id"] for event in events)
  assert {event["trace_id"] for event in stored} == {e["trace_id"] for e in events if e["event"] == "request_started"}
  assert {(e["trace_id"], e["prompt_sha256"], e["sample"]) for e in events if e["event"] == "request_started"} == {
    (e["trace_id"], e["prompt_sha256"], e["sample"]) for e in stored
  }
  assert {e["completed"] for e in stored} == set(range(1, 73))
  assert {(e["prompt_sha256"], e["sample"], e["latency_ms"]) for e in stored} == {
    (row.prompt_sha256, row.sample, row.latency_ms) for row in rows
  }
  assert "response_text" not in raw
  assert "Answer:" not in raw
  assert run_mock(out, "--tasks", "seed", "--resume", "--dry-run", "--log-json", "--samples", "2") == 0
  preview = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
  assert [event["event"] for event in preview] == ["plan", "resume_plan"]
  assert (preview[-1]["reusable"], preview[-1]["remaining"]) == (72, 0)
  assert run_mock(out, "--tasks", "seed", "--resume", "--dry-run", "--samples", "2") == 0
  assert "72 reusable responses" in capsys.readouterr().err


@pytest.mark.parametrize("field", ["model", "guardrail", "options", "endpoint", "embedded"])
def test_dry_runs_detect_configured_keys_in_public_settings(
  tmp_path: Path, field: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  credential = "local-field-fixture"
  monkeypatch.setenv("OPENAI_API_KEY", credential)
  spec = "openai:" + (credential if field == "model" else "model")
  args = ["run", "--model", spec, "--out", str(tmp_path / "test"), "--dry-run"]
  if field == "endpoint":
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.invalid/local%2Dfield-fixture")
  if field == "guardrail":
    args.extend(["--guardrail", "provider:" + credential])
  if field == "options":
    args.extend(["--model-arg", "stop=" + credential])
  if field == "embedded":
    args.extend(["--model-arg", "stop=password=local-placeholder"])
  assert main(args) == 2
  assert credential not in capsys.readouterr().err
  assert not list(tmp_path.iterdir())


def test_json_events_do_not_log_raw_errors(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  def failed(*_args: object, **_kwargs: object) -> ModelResponse:
    return ModelResponse("", error="sensitive reason")

  monkeypatch.setattr("guardtax.models.MockModel.complete", failed)
  out = tmp_path / "demo.jsonl"
  assert run_mock(out, "--tasks", "seed", "--log-json") == 1
  raw = capsys.readouterr().err
  assert "sensitive reason" not in raw
  events = [json.loads(line) for line in raw.splitlines()]
  assert events[-1]["level"] == "ERROR"
  assert events[-1]["errors"] == 36
  assert events[-1]["error_rate"] == 1
  assert all(e["level"] == "ERROR" for e in events if e["event"] == "response_saved")
  assert run_mock(out, "--tasks", "seed", "--dry-run", "--log-json") == 2
  assert json.loads(capsys.readouterr().err)["event"] == "invalid_plan"
  assert run_mock(tmp_path / "new", "--tasks", "seed", "--dry-run", "--log-json") == 0
  assert json.loads(capsys.readouterr().err)["requests"] == 36


@pytest.mark.parametrize("as_json", [True, False])
def test_bad_locations_cannot_expose_user_information(capsys: pytest.CaptureFixture[str], as_json: bool) -> None:
  args = ["run", "--model", "mock", "--tasks", "https://sensitive-location.invalid/profile", "--out", "unused"]
  if as_json:
    args.append("--log-json")
  assert main(args) == 2
  message = capsys.readouterr().err
  assert "sensitive-location" not in message
  if as_json:
    assert json.loads(message)["event"] == "invalid_plan"


def test_invalid_arguments_never_repeat_an_unknown_credential(capsys: pytest.CaptureFixture[str]) -> None:
  with pytest.raises(SystemExit):
    main(["run", "--model", "mock", "--out", "unused", "--api-key", "private-argument"])
  assert "private-argument" not in capsys.readouterr().err


def test_private_task_errors_do_not_quote_the_problem_or_identity(
  tmp_path: Path, seed: list[Task], capsys: pytest.CaptureFixture[str]
) -> None:
  path = tmp_path / "input"
  one = seed[0].model_copy(update={"id": "private-tag", "question": "private-problem", "family_id": "private-family"})
  two = one.model_copy(update={"family_id": "other"})
  write_jsonl([one, two], path)
  assert main(["validate", "--tasks", str(path)]) == 2
  error = capsys.readouterr().err
  assert "private-" not in error
  assert "appears in 2 families" in error


def test_environment_file_cannot_be_used_as_policy(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  policy, out = tmp_path / "policy.txt", tmp_path / "result"
  monkeypatch.setenv("OPENAI_API_KEY", "local-placeholder-credential")
  for text in ("OPENROUTER_API_KEY=local-only", "Do not repeat local-placeholder-credential"):
    policy.write_text(text)
    assert run_mock(out, "--tasks", "seed", "--guardrail", f"system_prompt:{policy}") == 2
    assert "local-" not in capsys.readouterr().err
    assert not out.exists()


def test_destructive_flags_require_full_spelling(tmp_path: Path) -> None:
  out = tmp_path / "collected.jsonl"
  out.write_text("only copy")
  with pytest.raises(SystemExit) as caught:
    run_mock(out, "--tasks", "seed", "--over")
  assert caught.value.code == 2
  assert out.read_text() == "only copy"


def test_first_interrupt_never_kills_an_embedding_application(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  def interrupted(*_args: object, **_kwargs: object) -> None:
    raise KeyboardInterrupt

  monkeypatch.setattr(cli, "run", interrupted)
  monkeypatch.setattr(os, "_exit", lambda _code: pytest.fail("unrelated worker caused a forced process exit"))
  stop = threading.Event()
  unrelated = threading.Thread(target=stop.wait)
  unrelated.start()
  try:
    assert run_mock(tmp_path / "test", "--tasks", "seed", "--log-json") == 130
    assert json.loads(capsys.readouterr().err.splitlines()[-1])["event"] == "interrupted"
  finally:
    stop.set()
    unrelated.join(timeout=10)


@pytest.mark.parametrize("token", ["local-evaluation-placeholder", 'local-evaluation-"quoted"'])
def test_a_known_key_in_the_prompt_invalidates_a_preview(
  seed: list[Task], tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, token: str
) -> None:
  path = tmp_path / "input.jsonl"
  monkeypatch.setenv("GUARD_API_KEY", token)
  tasks = [seed[0].model_copy(update={"context": "copied " + token}), *seed[1:]]
  write_jsonl(tasks, path)
  assert run_mock(tmp_path / "out.jsonl", "--tasks", str(path), "--dry-run") == 2
  message = capsys.readouterr().err
  assert "credential" in message
  assert token not in message
  assert list(tmp_path.iterdir()) == [path]
