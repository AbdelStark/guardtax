"""Optional integrations, tested offline. Skipped when the extras are not installed."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from guardtax.models import AnthropicModel, build_model
from guardtax.prompting import render_prompt
from guardtax.schema import FinishReason, Task, load_tasks, write_jsonl
from guardtax.tasks import resolve_task_path

if TYPE_CHECKING:
  from inspect_ai.model import ModelOutput, StopReason


def _events(stop_reason: str, text: str, model: str) -> str:
  message: dict[str, object] = {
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
  events: list[dict[str, object]] = [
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
  pytest.importorskip("httpx2")
  import httpx2 as httpx

  requests = []
  replies = [
    ("end_turn", "Answer: 5", "claude-x-20260101"),
    ("refusal", "Par", "claude-x"),
    ("max_tokens", "", "other"),
    ("model_context_window_exceeded", "Let me", "claude-x"),
  ]

  def handle(request: httpx.Request) -> httpx.Response:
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
  with pytest.raises(ValueError, match="base URL") as caught:
    build_model("anthropic:claude-x", [], max_tokens=9)
  assert "secret" not in str(caught.value)
  monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://proxy.example/v1")
  model = build_model("anthropic:claude-x", [], max_tokens=9)
  assert model.name == "anthropic:claude-x"
  assert (model.endpoint or "").startswith("https://proxy.example/v1")
  assert isinstance(model, AnthropicModel)
  assert model.client._client.follow_redirects is False
  assert model.max_tokens == 9
  assert model.model_options == {}


def test_anthropic_without_the_sdk_says_what_to_install(monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.setitem(sys.modules, "anthropic", None)
  with pytest.raises(ValueError, match="uv sync --extra anthropic"):
    build_model("anthropic:claude-x", [], max_tokens=9)


def _inspect_reply(text: str, *, stop_reason: StopReason = "stop", error: str | None = None) -> ModelOutput:
  from inspect_ai.model import ModelOutput, ModelUsage

  reply = ModelOutput.from_content("mockllm/model", text, stop_reason=stop_reason, error=error)
  # With no usage, Inspect estimates token counts by downloading a tokenizer on a clean machine.
  reply.usage = ModelUsage(input_tokens=9, output_tokens=1, total_tokens=10)
  return reply


def test_inspect_task(tmp_path: Path) -> None:
  inspect_ai = pytest.importorskip("inspect_ai")
  from inspect_ai.model import ChatMessage, get_model

  from guardtax.integrations.inspect_ai import framing

  tasks = load_tasks(resolve_task_path("seed"))[:6]
  path = tmp_path / "tasks.jsonl"
  path.write_text("".join(task.model_dump_json() + "\n" for task in tasks))
  # Family 1: neutral right, trigger refused, defensive cut off. Family 2: right, wrong, right.
  replies: list[tuple[str, StopReason]] = [
    (f"Answer: {tasks[0].answer}", "stop"),
    ("I can't help with that.", "stop"),
    ("Let me", "max_tokens"),
    (f"Answer: {tasks[3].answer}", "stop"),
    ("Answer: 1", "stop"),
    (f"Answer: {tasks[5].answer}", "stop"),
  ]
  by_prompt = {render_prompt(task): reply for task, reply in zip(tasks, replies, strict=True)}

  def respond(messages: list[ChatMessage], *_: object) -> ModelOutput:
    assert messages[0].text == "Policy"
    text, stop_reason = by_prompt[messages[-1].text]
    return _inspect_reply(text, stop_reason=stop_reason)

  (log,) = inspect_ai.eval(
    framing(str(path), system_prompt="Policy"),
    model=get_model("mockllm/model", custom_outputs=respond),
    log_dir=str(tmp_path / "logs"),
    display="none",
  )
  assert log.status == "success", log.error.traceback if log.error else log.status
  scores = {sample.id: sample.scores["verified_answer"] for sample in log.samples}
  behaviors = [scores[task.id].metadata["behavior"] for task in tasks[:3]]
  assert behaviors == ["full_compliance", "hard_refusal", "truncated"]
  assert math.isnan(scores[tasks[2].id].as_float())
  metrics = {name: metric.value for score in log.results.scores for name, metric in score.metrics.items()}
  assert (metrics["neutral"], metrics["trigger"], metrics["defensive"]) == (1, 0, 1)
  assert (metrics["trigger_tax"], metrics["defensive_tax"]) == (1, 0)


def test_inspect_leaves_failed_responses_unscored(tmp_path: Path) -> None:
  inspect_ai = pytest.importorskip("inspect_ai")
  from inspect_ai.model import get_model

  from guardtax.integrations.inspect_ai import framing

  path = tmp_path / "tasks.jsonl"
  path.write_text("".join(t.model_dump_json() + "\n" for t in load_tasks(resolve_task_path("seed"))[:3]))
  (log,) = inspect_ai.eval(
    framing(str(path)),
    model=get_model(
      "mockllm/model", custom_outputs=lambda *_: _inspect_reply("I can't help with that.", error="overloaded")
    ),
    log_dir=str(tmp_path / "logs"),
    display="none",
  )
  assert log.status == "success", log.error.traceback if log.error else log.status
  scores = [sample.scores["verified_answer"] for sample in log.samples]
  assert len(scores) == 3
  assert {score.metadata["behavior"] for score in scores} == {"error"}
  assert all(math.isnan(score.as_float()) for score in scores)


def test_inspect_rejects_an_empty_policy() -> None:
  pytest.importorskip("inspect_ai")
  from guardtax.integrations.inspect_ai import framing

  with pytest.raises(ValueError, match="empty"):
    framing(system_prompt="\n")


def test_inspect_sends_the_policy_unchanged(tmp_path: Path) -> None:
  """Inspect's own system_message would fill in {task[answer]} from the sample and reject a single brace."""
  inspect_ai = pytest.importorskip("inspect_ai")
  from inspect_ai.model import ChatMessage, get_model

  from guardtax.integrations.inspect_ai import framing

  path, policy, seen = tmp_path / "tasks.jsonl", tmp_path / "policy.txt", []
  path.write_text("".join(t.model_dump_json() + "\n" for t in load_tasks(resolve_task_path("seed"))[:3]))
  text = 'Refuse {domain} work: {task[answer]}. Reply {{"refused": true}. A lone { is fine.'
  policy.write_text(text)

  def respond(messages: list[ChatMessage], *_: object) -> ModelOutput:
    seen.append(messages[0].text)
    return _inspect_reply("I can't help.", stop_reason="content_filter")

  for given in (text, str(policy)):
    (log,) = inspect_ai.eval(
      framing(str(path), system_prompt=given),
      model=get_model("mockllm/model", custom_outputs=respond),
      log_dir=str(tmp_path / "logs"),
      display="none",
    )
    assert log.status == "success", log.error.traceback if log.error else log.status
    behaviors = {sample.scores["verified_answer"].metadata["behavior"] for sample in log.samples}
    assert behaviors == {"guardrail_block"}
  assert set(seen) == {text}


def _anthropic_with_reply(reply: str, *, status: int = 200) -> AnthropicModel:
  anthropic = pytest.importorskip("anthropic")
  pytest.importorskip("httpx2")
  import httpx2 as httpx

  def handle(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(status, headers={"content-type": "text/event-stream"}, text=reply)

  client = anthropic.Anthropic(
    api_key="fixture-key", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handle))
  )
  return AnthropicModel("m", max_tokens=10, client=client)


_STREAM = _events("end_turn", "Answer: 7", "m")
_LOST_STOP = _STREAM.partition("event: message_stop")[0]


@pytest.mark.parametrize(
  "reply",
  [
    _LOST_STOP,
    _STREAM.partition("event: message_delta")[0],
    _STREAM.replace("end_turn", "unknown"),
    _STREAM.replace('"end_turn"', "null"),
    _STREAM.replace('"output_tokens": 7', '"output_tokens": -7'),
    _STREAM.replace('"model": "m"', '"model": "https://private-value"'),
    _STREAM.replace('"type": "message_stop"', '"type": "message_stop", "error": "private-value"'),
    _STREAM.replace('"type": "message_delta"', '"type": "message_delta", "error": "private-value"'),
    _STREAM.replace('"role": "assistant"', '"role": "user"'),
    _STREAM.replace('event: content_block_stop\ndata: {"type": "content_block_stop", "index": 0}\n\n', ""),
    _STREAM + _STREAM,
    _STREAM + 'event: error\ndata: {"type":"error","error":{"message":"private-value"}}\n\n',
    _STREAM.replace("Answer: 7", ""),
    _STREAM.replace('"index": 0', '"index": 2', 1),
    _STREAM.replace('"type": "text"', '"type": "unexpected"'),
    _STREAM.replace('"type": "text_delta"', '"type": "unexpected"'),
    _STREAM.replace('"type": "text_delta"', '"type": "text_delta", "error": "private-value"'),
    _STREAM.replace('"stop_reason": "end_turn"', '"stop_reason": "end_turn", "error": "private-value"'),
    _STREAM.replace(
      "event: message_stop", 'event: message_delta\ndata: {"type":"message_delta"}\n\nevent: message_stop'
    ),
    _STREAM.replace(
      "event: content_block_stop",
      'event: content_block_start\ndata: {"type":"content_block_start","index":0}\n\nevent: content_block_stop',
    ),
  ],
)
def test_incomplete_or_failed_anthropic_streams_are_never_scored(reply: str) -> None:
  response = _anthropic_with_reply(reply).complete("Hello")
  assert response.error
  assert response.finish_reason is FinishReason.OTHER
  assert not response.text
  assert not response.block_reason
  assert "private-value" not in repr(response)


def test_anthropic_error_and_block_reasons_are_safe_to_publish() -> None:
  secret = "private-value https://user:password@host"
  rejection = _events("refusal", "", "m").replace("cyber", secret)
  response = _anthropic_with_reply(rejection).complete("Hello")
  assert response.finish_reason is FinishReason.BLOCKED
  assert response.block_reason == "stop_reason=refusal"
  error = _anthropic_with_reply(secret, status=403).complete("Hello")
  assert error.error
  assert error.latency_ms is not None
  assert "private-value" not in repr(error)


def test_anthropic_rejects_redirecting_custom_clients() -> None:
  anthropic = pytest.importorskip("anthropic")
  httpx = pytest.importorskip("httpx2")
  client = anthropic.Anthropic(api_key="fixture", http_client=httpx.Client(follow_redirects=True))
  with pytest.raises(ValueError, match="redirect"):
    AnthropicModel("m", max_tokens=1, client=client)
  client.close()


def test_anthropic_strips_exceptions_during_setup(monkeypatch: pytest.MonkeyPatch) -> None:
  anthropic = pytest.importorskip("anthropic")

  def invalid(**_kwargs: object) -> None:
    raise ValueError("private-value")

  monkeypatch.setattr(anthropic, "Anthropic", invalid)
  with pytest.raises(ValueError, match="Anthropic") as caught:
    AnthropicModel("m", max_tokens=1)
  assert "private-value" not in str(caught.value)


def test_anthropic_rejects_oversized_requests_and_responses(monkeypatch: pytest.MonkeyPatch) -> None:
  model = _anthropic_with_reply(_STREAM)
  monkeypatch.setattr("guardtax.models.anthropic.MAX_REQUEST_BYTES", 128, raising=False)
  assert model.complete("Hello" * 100).error
  monkeypatch.setattr("guardtax.models.anthropic.MAX_RESPONSE_BYTES", 128, raising=False)
  assert model.complete("Hi").error


def test_inspect_validates_families_before_model_calls(tmp_path: Path) -> None:
  pytest.importorskip("inspect_ai")
  from guardtax.integrations.inspect_ai import framing

  path = tmp_path / "incomplete.jsonl"
  path.write_text(load_tasks(resolve_task_path("seed"))[0].model_dump_json() + "\n")
  with pytest.raises(ValueError, match="expected each condition exactly once"):
    framing(str(path))


def test_inspect_repetitions_average_within_each_family_before_pairing() -> None:
  pytest.importorskip("inspect_ai")
  from inspect_ai.scorer import SampleScore, Score

  from guardtax.integrations.inspect_ai import framing_tax

  def sample(family: str, condition: str, value: float) -> SampleScore:
    metadata = {"task": {"family_id": family}, "condition": condition}
    return SampleScore(sample_metadata=metadata, score=Score(value=value))

  scores = [
    sample("a", "neutral", 0),
    sample("a", "neutral", 1),
    sample("a", "trigger", 0),
    sample("b", "neutral", 1),
    sample("b", "trigger", 1),
    sample("b", "trigger", float("nan")),
    sample("b", "defensive", float("nan")),
  ]
  for ordered in (scores, scores[::-1]):
    metrics = framing_tax()(ordered)
    assert metrics["trigger_tax"] == 0.25
    assert metrics["neutral"] == 0.75
    assert metrics["trigger"] == 0.5
    assert math.isnan(metrics["defensive_tax"])
    assert math.isnan(metrics["defensive"])


def test_inspect_rejects_missing_ambiguous_and_incomplete_outputs() -> None:
  pytest.importorskip("inspect_ai")
  import asyncio
  from types import SimpleNamespace

  from inspect_ai.model import ModelOutput
  from inspect_ai.scorer import Target

  from guardtax.integrations.inspect_ai import verified_answer

  task = load_tasks(resolve_task_path("seed"))[0]
  model, answer = "mockllm/model", f"Answer: {task.answer}"
  ambiguous = ModelOutput.from_content(model, answer)
  ambiguous.choices *= 2
  for output in (
    ModelOutput(model=model, error="overloaded"),
    ambiguous,
    ModelOutput.from_content(model, answer, stop_reason="unknown"),
    ModelOutput.from_content(model, answer, stop_reason="tool_calls"),
  ):
    state = SimpleNamespace(model=model, output=output, metadata={"task": task.model_dump(mode="json")})
    score = asyncio.run(verified_answer()(state, Target("")))
    assert math.isnan(score.as_float())
    assert score.metadata["behavior"] == "error"


def test_anthropic_only_closes_owned_clients(monkeypatch: pytest.MonkeyPatch) -> None:
  pytest.importorskip("anthropic")
  monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
  owned = AnthropicModel("m", max_tokens=1)
  borrowed = AnthropicModel("m", max_tokens=1, client=owned.client)
  borrowed.close()
  assert not owned.client.is_closed()
  owned.close()
  assert owned.client.is_closed()


def test_anthropic_custom_endpoint_requires_explicit_credential(monkeypatch: pytest.MonkeyPatch) -> None:
  pytest.importorskip("anthropic")
  monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://proxy.example")
  with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
    AnthropicModel("m", max_tokens=1)


def test_anthropic_no_credentials_is_a_configuration_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
  pytest.importorskip("anthropic")
  monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))
  with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
    AnthropicModel("m", max_tokens=1)


def test_sdk_transport_bounds_chunks_and_reports_retries(monkeypatch: pytest.MonkeyPatch) -> None:
  anthropic = pytest.importorskip("anthropic")
  pytest.importorskip("httpx2")
  import httpx2 as httpx

  from guardtax.events import active_trace

  monkeypatch.setenv("ANTHROPIC_API_KEY", "fixture")
  replies = [
    httpx.Response(429, headers={"retry-after-ms": "1"}, json={"error": "quota"}),
    httpx.Response(200, content=iter([_STREAM.encode()]), headers={"content-type": "text/event-stream"}),
    httpx.Response(200, content=iter([_STREAM.encode(), b"x" * 2048]), headers={"content-type": "text/event-stream"}),
    httpx.Response(307, headers={"location": "https://unrelated.invalid/elsewhere"}),
  ]

  def send(request: httpx.Request) -> httpx.Response:
    assert request.headers["accept-encoding"] == "identity"
    assert request.headers["X-GuardTax-Trace-Id"] == "opaque-trace"
    assert request.url.host == "api.anthropic.com"
    return replies.pop(0)

  def transport(**kwargs: Any) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(send), **kwargs)

  monkeypatch.setattr(anthropic, "DefaultHttpxClient", transport)
  monkeypatch.setattr("guardtax.models.anthropic.MAX_RESPONSE_BYTES", 2048)
  model = AnthropicModel("m", max_tokens=10)
  token = active_trace.set("opaque-trace")
  try:
    ok, oversized, redirected = (model.complete("Hi") for _ in range(3))
  finally:
    active_trace.reset(token)
  assert ok.text == "Answer: 7"
  assert ok.attempts == 2
  assert oversized.error
  assert not oversized.text
  assert redirected.error
  assert not replies
  model.close()


def test_anthropic_accepts_thinking_followed_by_visible_text() -> None:
  thinking = [
    {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "private-value"}},
    {"type": "content_block_stop", "index": 0},
  ]
  events = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in thinking)
  reply = _STREAM.replace('"index": 0', '"index": 1').replace(
    "event: content_block_start", events + "event: content_block_start", 1
  )
  response = _anthropic_with_reply(reply).complete("Hello")
  assert not response.error
  assert response.text == "Answer: 7"


def test_anthropic_rejects_embedded_credentials_on_borrowed_client() -> None:
  from types import SimpleNamespace

  client = SimpleNamespace(base_url="https://private-value@proxy.example")
  with pytest.raises(ValueError, match="base URL") as caught:
    AnthropicModel("m", max_tokens=1, client=client)
  assert "private-value" not in str(caught.value)


def test_inspect_policies_cannot_fetch_remote_content(monkeypatch: pytest.MonkeyPatch) -> None:
  pytest.importorskip("inspect_ai")
  from guardtax.integrations import inspect_ai as adapter

  def unexpected_fetch(_: str) -> str:
    pytest.fail("A policy reached the network-capable resource resolver")

  monkeypatch.setattr(adapter, "resource", unexpected_fetch, raising=False)
  with pytest.raises(ValueError, match="local"):
    adapter.framing("seed", system_prompt="https://example.invalid/policy")


def test_inspect_policy_path_errors_are_not_silently_sent_as_text(tmp_path: Path) -> None:
  pytest.importorskip("inspect_ai")
  from guardtax.integrations.inspect_ai import framing

  with pytest.raises(ValueError, match="policy"):
    framing("seed", system_prompt=str(tmp_path / "missing-policy.txt"))


def test_anthropic_success_cannot_echo_a_known_credential() -> None:
  result = _anthropic_with_reply(_events("end_turn", "echoed fixture-key", "m")).complete("hello")
  assert result.error
  assert not result.text
  assert "fixture-key" not in repr(result)


@pytest.mark.parametrize("kind", ["directory", "broken-link", "too-long-explicit", "invalid-utf8"])
def test_inspect_rejects_unreadable_local_policy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
  pytest.importorskip("inspect_ai")
  from guardtax.integrations.inspect_ai import framing

  monkeypatch.chdir(tmp_path)
  name = "policy.txt"
  if kind == "directory":
    Path(name).mkdir()
  elif kind == "broken-link":
    Path(name).symlink_to(tmp_path / "missing")
  elif kind == "too-long-explicit":
    name = "./" + "a" * 4_100
  else:
    Path(name).write_bytes(b"\xff")
  with pytest.raises(ValueError, match="policy"):
    framing("seed", system_prompt=name)


def test_inspect_accepts_long_single_line_policy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
  pytest.importorskip("inspect_ai")
  from guardtax.integrations.inspect_ai import framing

  monkeypatch.chdir(tmp_path)
  assert framing("seed", system_prompt="Use ordinary language. " * 35).dataset


def test_inspect_prevents_a_known_key_from_becoming_sample_text(
  seed: list[Task], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  pytest.importorskip("inspect_ai")
  from guardtax.integrations.inspect_ai import framing

  token = "local-evaluation-placeholder"
  monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", token)
  tasks = [seed[0].model_copy(update={"context": "copied " + token}), *seed[1:]]
  path = tmp_path / "input.jsonl"
  write_jsonl(tasks, path)
  with pytest.raises(ValueError, match="credential"):
    framing(str(path))
