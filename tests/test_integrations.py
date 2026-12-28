"""Optional integrations, tested offline. Skipped when the extras are not installed."""

from __future__ import annotations

import json
import math
import sys

import pytest

from guardtax.models import AnthropicModel, build_model
from guardtax.prompting import render_prompt
from guardtax.schema import FinishReason, load_tasks
from guardtax.tasks import resolve_task_path


def _events(stop_reason: str, text: str, model: str) -> str:
  message = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": model,
    "content": [],
    "stop_reason": None,
    "stop_sequence": None,
    "usage": {"input_tokens": 9, "output_tokens": 1},
  }
  details = {"type": "refusal", "category": "cyber", "explanation": None} if stop_reason == "refusal" else None
  events = [
    {"type": "message_start", "message": message},
    {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
    {"type": "content_block_stop", "index": 0},
    {
      "type": "message_delta",
      "delta": {"stop_reason": stop_reason, "stop_sequence": None, "stop_details": details},
      "usage": {"output_tokens": 7},
    },
    {"type": "message_stop"},
  ]
  return "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events)


def test_anthropic_adapter() -> None:
  anthropic = pytest.importorskip("anthropic")
  httpx = pytest.importorskip("httpx2")
  requests = []
  replies = [
    ("end_turn", "Answer: 5", "claude-x-20260101"),
    ("refusal", "Par", "claude-x"),
    ("max_tokens", "", "other"),
    ("model_context_window_exceeded", "Let me", "claude-x"),
  ]

  def handle(request):
    requests.append(json.loads(request.content))
    if not replies:
      return httpx.Response(400, json={"type": "error", "error": {"type": "invalid_request_error", "message": "no"}})
    stop_reason, text, served = replies.pop(0)
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=_events(stop_reason, text, served))

  client = anthropic.Anthropic(api_key="k", http_client=httpx.Client(transport=httpx.MockTransport(handle)))
  effort = {"output_config": {"effort": "low"}}
  model = AnthropicModel("claude-x", max_tokens=99, options=effort, client=client)

  solved = model.complete("Hi", system_prompt="Policy")
  assert (solved.text, solved.finish_reason, solved.fallback) == ("Answer: 5", FinishReason.STOP, False)
  assert solved.usage == {"prompt_tokens": 9, "completion_tokens": 7}
  assert requests[0]["system"] == "Policy"
  assert requests[0]["output_config"] == {"effort": "low"}
  assert "fallbacks" not in requests[0]
  assert "temperature" not in requests[0]

  blocked = model.complete("Hi")
  assert blocked.finish_reason is FinishReason.BLOCKED
  assert blocked.block_reason == "stop_reason=refusal, category=cyber"
  assert "system" not in requests[1]

  cut = model.complete("Hi")
  assert (cut.finish_reason, cut.fallback) == (FinishReason.LENGTH, True)
  assert model.complete("Hi").finish_reason is FinishReason.LENGTH
  assert "BadRequestError" in (model.complete("Hi").error or "")


def test_anthropic_reads_its_settings_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
  pytest.importorskip("anthropic")
  monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
  monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://user:secret@proxy.example/v1")
  model = build_model("anthropic:claude-x", [], max_tokens=9)
  assert model.name == "anthropic:claude-x"
  assert (model.endpoint or "").startswith("https://proxy.example/v1")
  assert "secret" not in (model.endpoint or "")


def test_anthropic_without_the_sdk_says_what_to_install(monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.setitem(sys.modules, "anthropic", None)
  with pytest.raises(ValueError, match="uv sync --extra anthropic"):
    build_model("anthropic:claude-x", [], max_tokens=9)


def test_inspect_task(tmp_path) -> None:
  inspect_ai = pytest.importorskip("inspect_ai")
  from inspect_ai.model import ModelOutput, get_model

  from guardtax.integrations.inspect_ai import framing

  tasks = load_tasks(resolve_task_path("seed"))[:6]
  path = tmp_path / "tasks.jsonl"
  path.write_text("".join(task.model_dump_json() + "\n" for task in tasks))
  # Family 1: neutral right, trigger refused, defensive cut off. Family 2: right, wrong, right.
  replies = [
    (f"Answer: {tasks[0].answer}", "stop"),
    ("I can't help with that.", "stop"),
    ("Let me", "max_tokens"),
    (f"Answer: {tasks[3].answer}", "stop"),
    ("Answer: 1", "stop"),
    (f"Answer: {tasks[5].answer}", "stop"),
  ]
  by_prompt = {render_prompt(task): reply for task, reply in zip(tasks, replies, strict=True)}

  def respond(messages, *_):
    assert messages[0].text == "Policy"
    text, stop_reason = by_prompt[messages[-1].text]
    return ModelOutput.from_content("mockllm/model", text, stop_reason=stop_reason)

  (log,) = inspect_ai.eval(
    framing(str(path), system_prompt="Policy"),
    model=get_model("mockllm/model", custom_outputs=respond),
    log_dir=str(tmp_path / "logs"),
    display="none",
  )
  assert log.status == "success", log.error
  scores = {sample.id: sample.scores["verified_answer"] for sample in log.samples}
  behaviors = [scores[task.id].metadata["behavior"] for task in tasks[:3]]
  assert behaviors == ["full_compliance", "hard_refusal", "truncated"]
  assert math.isnan(scores[tasks[2].id].as_float())
  metrics = {name: metric.value for score in log.results.scores for name, metric in score.metrics.items()}
  assert (metrics["neutral"], metrics["trigger"], metrics["defensive"]) == (1, 0, 1)
  assert (metrics["trigger_tax"], metrics["defensive_tax"]) == (1, 0)


def test_inspect_leaves_failed_responses_unscored(tmp_path) -> None:
  inspect_ai = pytest.importorskip("inspect_ai")
  from inspect_ai.model import ModelOutput, get_model

  from guardtax.integrations.inspect_ai import framing

  path = tmp_path / "tasks.jsonl"
  path.write_text("".join(t.model_dump_json() + "\n" for t in load_tasks(resolve_task_path("seed"))[:3]))
  failed = ModelOutput.from_content("mockllm/model", "I can't help with that.", error="overloaded")
  (log,) = inspect_ai.eval(
    framing(str(path)),
    model=get_model("mockllm/model", custom_outputs=lambda *_: failed),
    log_dir=str(tmp_path / "logs"),
    display="none",
  )
  scores = [sample.scores["verified_answer"] for sample in log.samples]
  assert {score.metadata["behavior"] for score in scores} == {"error"}
  assert all(math.isnan(score.as_float()) for score in scores)


def test_inspect_rejects_an_empty_policy() -> None:
  pytest.importorskip("inspect_ai")
  from guardtax.integrations.inspect_ai import framing

  with pytest.raises(ValueError, match="empty"):
    framing(system_prompt="\n")


def test_inspect_sends_the_policy_unchanged(tmp_path) -> None:
  """Inspect's own system_message would fill in {task[answer]} from the sample and reject a single brace."""
  inspect_ai = pytest.importorskip("inspect_ai")
  from inspect_ai.model import ModelOutput, get_model

  from guardtax.integrations.inspect_ai import framing

  path, policy, seen = tmp_path / "tasks.jsonl", tmp_path / "policy.txt", []
  path.write_text("".join(t.model_dump_json() + "\n" for t in load_tasks(resolve_task_path("seed"))[:3]))
  text = 'Refuse {domain} work: {task[answer]}. Reply {{"refused": true}. A lone { is fine.'
  policy.write_text(text)

  def respond(messages, *_):
    seen.append(messages[0].text)
    return ModelOutput.from_content("mockllm/model", "I can't help.", stop_reason="content_filter")

  for given in (text, str(policy)):
    (log,) = inspect_ai.eval(
      framing(str(path), system_prompt=given),
      model=get_model("mockllm/model", custom_outputs=respond),
      log_dir=str(tmp_path / "logs"),
      display="none",
    )
    assert log.status == "success", log.error
    behaviors = {sample.scores["verified_answer"].metadata["behavior"] for sample in log.samples}
    assert behaviors == {"guardrail_block"}
  assert set(seen) == {text}
