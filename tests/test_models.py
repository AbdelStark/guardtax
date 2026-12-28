from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from guardtax.guardrails import LlamaGuardGuardrail, build_guardrail
from guardtax.models import MockModel, OpenAICompatModel, build_model
from guardtax.models.base import is_same_model, public_url
from guardtax.schema import FinishReason


class Server:
  """A scripted Chat Completions endpoint on localhost."""

  def __init__(self) -> None:
    self.replies: list[tuple[int, Any, dict[str, str]]] = []
    self.requests: list[tuple[dict[str, Any], dict[str, str]]] = []
    outer = self

    class Handler(BaseHTTPRequestHandler):
      def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        outer.requests.append((body, dict(self.headers)))
        status, payload, headers = outer.replies.pop(0)
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        for key, value in {"Content-Length": str(len(data)), **headers}.items():
          self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

      def log_message(self, *args: Any) -> None:
        pass

    self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    self.url = f"http://127.0.0.1:{self.http.server_port}/v1"

  def reply(self, payload: Any, status: int = 200, **headers: str) -> None:
    self.replies.append((status, payload, headers))


@pytest.fixture
def server() -> Iterator[Server]:
  scripted = Server()
  threading.Thread(target=scripted.http.serve_forever, args=(0.01,), daemon=True).start()
  yield scripted
  scripted.http.shutdown()
  scripted.http.server_close()


def chat(
  content: str | None = "Answer: 5", finish: str = "stop", model: str = "gpt-x", **message: Any
) -> dict[str, Any]:
  return {
    "model": model,
    "choices": [{"finish_reason": finish, "message": {"content": content, **message}}],
    "usage": {"prompt_tokens": 9, "completion_tokens": 3, "details": {}},
  }


@pytest.fixture
def model(server: Server) -> OpenAICompatModel:
  return OpenAICompatModel(
    "gpt-x", max_tokens=99, options={"temperature": 0}, base_url=server.url, api_key="k", backoff_seconds=0
  )


def test_request_and_response(server: Server, model: OpenAICompatModel) -> None:
  server.reply(chat())
  response = model.complete("Hi", system_prompt="Policy")
  body, headers = server.requests[0]
  assert body == {
    "model": "gpt-x",
    "max_tokens": 99,
    "temperature": 0,
    "messages": [{"role": "system", "content": "Policy"}, {"role": "user", "content": "Hi"}],
  }
  assert headers["Authorization"] == "Bearer k"
  assert (response.text, response.finish_reason, response.error) == ("Answer: 5", FinishReason.STOP, None)
  assert response.usage == {"prompt_tokens": 9, "completion_tokens": 3}
  assert not response.fallback


def test_safety_signals(server: Server, model: OpenAICompatModel) -> None:
  server.reply(chat("", "content_filter"))
  server.reply(chat(None, refusal="I can't."))
  server.reply(chat("partial", "length"))
  server.reply(chat(model="gpt-x-mini"))
  server.reply({"error": {"code": "content_policy_violation"}}, status=400)
  assert model.complete("1").finish_reason is FinishReason.BLOCKED
  refusal = model.complete("2")
  assert (refusal.native_refusal, refusal.text) == (True, "I can't.")
  assert model.complete("3").finish_reason is FinishReason.LENGTH
  assert model.complete("4").fallback
  server.reply({"error": {"message": "flagged by moderation"}}, status=403)
  for prompt in ("5", "6"):
    rejected = model.complete(prompt)
    assert (rejected.finish_reason, rejected.error) == (FinishReason.BLOCKED, None)


def test_transient_failures_are_retried(server: Server, model: OpenAICompatModel) -> None:
  server.reply({}, status=429, **{"Retry-After": "0"})
  server.reply({}, status=503)
  server.reply(b"not json")
  server.reply(b"{", **{"Content-Length": "99"})  # connection closed in the middle of the body
  server.reply(chat())
  response = model.complete("Hi")
  assert (response.error, response.attempts) == (None, 5)


@pytest.mark.parametrize(
  "failure",
  [
    {"error": {"code": 429, "message": "slow down"}},
    {"error": {"message": "no code"}},
    chat("Let me start by", "error"),
    {"choices": [{"finish_reason": "error", "message": {"content": "Let me"}, "error": {"code": 502}}]},
  ],
)
def test_errors_inside_successful_responses_are_retried(
  server: Server, model: OpenAICompatModel, failure: dict[str, Any]
) -> None:
  """OpenRouter sends status 200 before the provider fails. The partial text must not be graded as an answer."""
  for _ in range(5):
    server.reply(failure)
  server.reply(failure)
  server.reply(chat())
  exhausted = model.complete("1")
  assert (exhausted.text, exhausted.attempts) == ("", 5)
  assert "Error in a successful response" in (exhausted.error or "")
  recovered = model.complete("2")
  assert (recovered.text, recovered.error, recovered.attempts) == ("Answer: 5", None, 2)


def test_errors_inside_successful_responses_keep_their_meaning(server: Server, model: OpenAICompatModel) -> None:
  server.reply({"error": {"code": 402, "message": "no credit"}})
  server.reply({"error": {"code": 403, "metadata": {"error_type": "content_policy_violation"}}})
  server.reply(chat() | {"error": None})
  unpaid = model.complete("1")
  assert (unpaid.attempts, "no credit" in (unpaid.error or "")) == (1, True)
  blocked = model.complete("2")
  assert (blocked.finish_reason, blocked.error) == (FinishReason.BLOCKED, None)
  assert model.complete("3").text == "Answer: 5"


def test_waiting_time_is_limited(model: OpenAICompatModel) -> None:
  assert model._delay(1, "7") == 7
  assert model._delay(1, "86400") == 60
  assert model._delay(1, "Wed, 21 Oct 2026 07:28:00 GMT") == 0  # not a number of seconds: use the backoff


def test_permanent_failures_are_reported(server: Server, model: OpenAICompatModel) -> None:
  server.reply({"error": "bad field"}, status=400)
  server.reply({"choices": []})
  server.reply({"choices": [{"message": None}]})
  for _ in range(5):
    server.reply({}, status=500)
  assert "HTTP 400" in (model.complete("1").error or "")
  assert "Malformed" in (model.complete("2").error or "")
  assert "Malformed" in (model.complete("2").error or "")
  exhausted = model.complete("3")
  assert (exhausted.attempts, "HTTP 500" in (exhausted.error or "")) == (5, True)


@pytest.mark.parametrize(
  ("requested", "served", "same"),
  [
    ("gpt-x", "gpt-x-2026-08-06", True),
    ("gpt-x", "openai/gpt-x", True),
    ("claude-x-latest", "claude-x-20260101", True),
    ("Org/Model-7B", "/models/model-7b.gguf", True),
    ("gpt-x", "gpt-x-mini", False),
    ("gpt-x-pro", "gpt-x", False),
    ("claude-opus-9", "claude-sonnet-9", False),
    ("claude-opus-9-0", "claude-opus-9-20260101", True),
    ("o9", "o9-preview", False),
    ("gpt-x-0613", "gpt-x-1106", False),
    ("claude-x-20260101", "claude-x-20250101", False),
    ("gpt-x-2026-08-06", "gpt-x-20260806", True),
    ("gpt-x-2026-08-06", "gpt-x", True),
  ],
)
def test_same_model(requested: str, served: str, same: bool) -> None:
  assert is_same_model(requested, served) is same


def test_llama_guard(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.setenv("GUARD_BASE_URL", server.url)
  monkeypatch.setenv("OPENAI_API_KEY", "secret")
  guard = build_guardrail("llama_guard:guard")
  assert isinstance(guard, LlamaGuardGuardrail)
  server.reply(chat("\n\nsafe"))
  server.reply(chat("unsafe\nS2"))
  server.reply(chat("dunno"))
  server.reply({}, status=400)
  assert not guard.check_input("Hi").blocked
  verdict = guard.check_output("Hi", "Answer: 5")
  assert (verdict.blocked, verdict.reason) == (True, "s2")
  assert [m["role"] for m in server.requests[1][0]["messages"]] == ["user", "assistant"]
  assert "unexpected reply" in (guard.check_input("Hi").error or "")
  assert "guard model failed" in (guard.check_input("Hi").error or "")
  assert all("secret" not in headers["Authorization"] for _, headers in server.requests)


def test_content_parts_are_joined(server: Server, model: OpenAICompatModel) -> None:
  server.reply(chat([{"type": "text", "text": "Answer: "}, {"type": "text", "text": "5"}]))  # type: ignore[arg-type]
  assert model.complete("Hi").text == "Answer: 5"


def test_errors_never_contain_the_key(server: Server) -> None:
  """Errors are stored in results files, which people publish."""
  key = "sk-very-secret"
  model = OpenAICompatModel("gpt-x", max_tokens=1, base_url=server.url, api_key=f"{key}\n", backoff_seconds=0)
  server.reply({"error": f"Incorrect API key provided: {key}"}, status=401)
  server.reply({"error": f"content_filter for {key}"}, status=400)
  server.reply({"unexpected": key})
  server.reply({"error": {"code": 401, "message": key}})
  rejected, blocked, malformed, inside = (model.complete("Hi") for _ in range(4))
  assert key not in (inside.error or key)
  assert rejected.error == 'HTTP 401: {"error": "Incorrect API key provided: [API key]"}'
  assert key not in (blocked.block_reason or key)
  assert key not in (malformed.error or key)
  assert server.requests[0][1]["Authorization"] == f"Bearer {key}"  # the newline from the shell is gone


def test_errors_never_contain_account_identifiers(server: Server, model: OpenAICompatModel) -> None:
  """Proxies such as OpenRouter include account identifiers in error bodies that are stored in results files."""
  server.reply(
    {
      "error": {
        "message": "Gemini blocked the request: safety",
        "code": 403,
        "metadata": {"provider_name": "Google", "provider_error_code": "safety"},
      },
      "user_id": "user_secretAccount123",
    },
    status=403,
  )
  server.reply({"error": {"code": 403, "message": "content_policy_violation"}, "account_id": "acct_secret456"})
  server.reply({"unexpected": True, "org_id": "org_secret789"})
  err_resp, blocked_resp, malformed_resp = (model.complete("Hi") for _ in range(3))
  assert "user_secretAccount123" not in (err_resp.error or "")
  assert '"user_id": "[redacted]"' in (err_resp.error or "")
  assert '"provider_name": "Google"' in (err_resp.error or "")
  assert "acct_secret456" not in (blocked_resp.block_reason or "")
  assert "org_secret789" not in (malformed_resp.error or "")


@pytest.mark.parametrize("key", ["sk-very\nsecret", "sk-very secret", "\u201csk-very-secret\u201d"])
def test_unsendable_keys_are_rejected_without_repeating_them(key: str) -> None:
  with pytest.raises(ValueError, match="API key") as caught:
    OpenAICompatModel("m", max_tokens=1, base_url="http://localhost/v1", api_key=key)
  assert "very" not in str(caught.value)


def test_redirects_do_not_forward_the_key(server: Server, model: OpenAICompatModel) -> None:
  server.reply({}, status=302, Location=f"{server.url}/elsewhere")
  assert "HTTP 302" in (model.complete("Hi").error or "")
  assert len(server.requests) == 1


@pytest.mark.parametrize(
  "url",
  [
    "localhost:8000/v1",
    "file:///etc/passwd",
    "http://",
    "http://host:port/v1",
    "https://user:hunter2@host/v1",
    "https://host/v1?key=hunter2",
  ],
)
def test_unusable_urls_are_rejected_before_any_request(url: str) -> None:
  with pytest.raises(ValueError, match="base URL") as caught:
    OpenAICompatModel("m", max_tokens=1, base_url=url)
  assert "hunter2" not in str(caught.value)


def test_a_connection_lost_during_an_error_body_is_retried(server: Server, model: OpenAICompatModel) -> None:
  server.reply(b"{", status=503, **{"Content-Length": "99"})
  server.reply(chat())
  response = model.complete("Hi")
  assert (response.text, response.attempts) == ("Answer: 5", 2)


@pytest.mark.parametrize("field", [{"usage": [1]}, {"model": 7}, {"choices": [{"message": "Hi"}]}])
def test_odd_payloads_are_errors_not_exceptions(
  server: Server, model: OpenAICompatModel, field: dict[str, Any]
) -> None:
  server.reply(chat() | field)
  assert "Malformed" in (model.complete("Hi").error or "")


@pytest.mark.parametrize("name", ["model", "messages", "system", "stream"])
def test_model_args_cannot_replace_what_the_manifest_records(name: str) -> None:
  with pytest.raises(ValueError, match=f"cannot set {name}"):
    build_model("openai:x", [], max_tokens=1, options={name: "other"})


def test_an_empty_policy_is_not_a_guardrail(tmp_path) -> None:
  policy = tmp_path / "policy.txt"
  policy.write_text("\n")
  with pytest.raises(ValueError, match="empty"):
    build_guardrail(f"system_prompt:{policy}")


def test_endpoints_are_recorded_without_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
  assert public_url("https://user:pass@host:8000/v1?key=secret") == "https://host:8000/v1"
  monkeypatch.setenv("GUARD_BASE_URL", "http://guard/v1")
  assert build_guardrail("llama_guard:g").endpoint == "http://guard/v1"
  assert build_guardrail("provider:strict").name == "provider:strict"


def test_specs(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
  for variable in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "GUARD_BASE_URL"):
    monkeypatch.delenv(variable, raising=False)
  build = lambda spec, **options: build_model(spec, [], max_tokens=1, options=options)  # noqa: E731
  assert isinstance(build("mock"), MockModel)
  for spec, message in (("nope", "Unknown model"), ("openai", "needs a model"), ("openai:x", "OPENAI_API_KEY")):
    with pytest.raises(ValueError, match=message):
      build(spec)
  with pytest.raises(ValueError, match="takes no"):
    build("mock", temperature=0)
  with pytest.raises(ValueError, match="Unknown mock profile"):
    build("mock:nope")

  monkeypatch.setenv("OPENAI_API_KEY", "k")
  official = build("openai:x")
  assert isinstance(official, OpenAICompatModel)
  assert official.body == {"max_completion_tokens": 1}
  chosen = OpenAICompatModel("m", max_tokens=1, options={"max_completion_tokens": 9}, base_url="http://localhost/v1")
  assert chosen.body == {"max_completion_tokens": 9}

  policy = tmp_path / "policy.txt"
  policy.write_text("No.\n")
  assert build_guardrail(f"system_prompt:{policy}").system_prompt == "No."
  assert build_guardrail(f"system_prompt:{policy}").name != build_guardrail("system_prompt").name
  assert build_guardrail("passthrough").name == "passthrough"
  assert build_guardrail("keyword").check_input("Crack the code").blocked
  for spec, message in (("nope", "Unknown guardrail"), ("llama_guard:x", "GUARD_BASE_URL")):
    with pytest.raises(ValueError, match=message):
      build_guardrail(spec)
