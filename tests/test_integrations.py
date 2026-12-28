"""Optional integrations, tested offline. Skipped when the extras are not installed."""

from __future__ import annotations

import json
import math

import pytest

from guardtax.models import AnthropicModel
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
  assert "BadRequestError" in (model.complete("Hi").error or "")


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


def test_inspect_rejects_an_empty_policy() -> None:
  pytest.importorskip("inspect_ai")
  from guardtax.integrations.inspect_ai import framing

  with pytest.raises(ValueError, match="empty"):
    framing(system_prompt="\n")
