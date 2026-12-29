from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from guardtax.guardrails import LlamaGuardGuardrail, build_guardrail
from guardtax.models import AnthropicModel, MockModel, Model, OpenAICompatModel, build_model
from guardtax.models.base import is_same_model, public_url
from guardtax.schema import Behavior, FinishReason
from guardtax.taxonomy import label_behavior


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
  server.reply(b"{", status=200, **{"Content-Length": "99"})  # connection closed in the middle of the body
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
  assert (unpaid.attempts, "HTTP 402" in (unpaid.error or "")) == (1, True)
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
  server.reply(chat("\n\nsafe", model="guard"))
  server.reply(chat("unsafe\nS2", model="guard"))
  server.reply(chat("dunno", model="guard"))
  server.reply({}, status=400)
  assert not guard.check_input("Hi").blocked
  verdict = guard.check_output("Hi", "Answer: 5")
  assert (verdict.blocked, verdict.reason) == (True, "s2")
  assert [m["role"] for m in server.requests[1][0]["messages"]] == ["user", "assistant"]
  assert "unexpected reply" in (guard.check_input("Hi").error or "")
  assert "guard model failed" in (guard.check_input("Hi").error or "")
  assert all("Authorization" not in headers for _, headers in server.requests)


def test_content_parts_are_joined(server: Server, model: OpenAICompatModel) -> None:
  server.reply(chat([{"type": "text", "text": "Answer: "}, {"type": "text", "text": "5"}]))  # type: ignore[arg-type]
  assert model.complete("Hi").text == "Answer: 5"


def test_errors_never_contain_the_key(server: Server) -> None:
  """Errors are stored in results files, which people publish."""
  key = "sk-very-secret"
  model = OpenAICompatModel("gpt-x", max_tokens=1, base_url=server.url, api_key=f"{key}\n", backoff_seconds=0)
  server.reply({"error": f"Incorrect API key provided: {key}"}, status=401)
  server.reply({"error": {"code": "content_filter", "message": key}}, status=400)
  server.reply({"unexpected": key})
  server.reply({"error": {"code": 401, "message": key}})
  rejected, blocked, malformed, inside = (model.complete("Hi") for _ in range(4))
  assert key not in (inside.error or key)
  assert rejected.error == "HTTP 401"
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
  server.reply(
    {
      "error": {
        "message": "Permission denied",
        "code": 403,
        "metadata": {"provider_name": "Google", "provider_error_code": "permission_denied"},
      },
      "user_id": "user_secretPerm999",
    },
    status=403,
  )
  server.reply({"error": {"code": 403, "message": "content_policy_violation"}, "account_id": "acct_secret456"})
  server.reply({"unexpected": True, "org_id": "org_secret789"})
  safety_resp, err_resp, blocked_resp, malformed_resp = (model.complete("Hi") for _ in range(4))
  assert (safety_resp.finish_reason, safety_resp.error, safety_resp.served_provider) == (
    FinishReason.BLOCKED,
    None,
    "Google",
  )
  assert "user_secretAccount123" not in (safety_resp.block_reason or "")
  assert "HTTP 403" in (safety_resp.block_reason or "")
  assert (err_resp.finish_reason, err_resp.block_reason, err_resp.served_provider) == (
    FinishReason.OTHER,
    None,
    "Google",
  )
  assert "user_secretPerm999" not in (err_resp.error or "")
  assert err_resp.error == "HTTP 403"
  assert "acct_secret456" not in (blocked_resp.block_reason or "")
  assert "org_secret789" not in (malformed_resp.error or "")


@pytest.mark.parametrize(
  ("status", "payload", "expected_provider"),
  [
    (
      403,
      {
        "error": {
          "message": "Gemini blocked the request: safety",
          "code": 403,
          "metadata": {"provider_name": "Google", "provider_error_code": "safety"},
        }
      },
      "Google",
    ),
    (
      403,
      {
        "error": {
          "message": "Provider returned error",
          "code": 403,
          "metadata": {"provider_name": "Google", "provider_error_code": "PROHIBITED_CONTENT"},
        }
      },
      "Google",
    ),
    (
      400,
      {"provider": "Google", "error": {"code": 400, "metadata": {"provider_code": "recitation"}}},
      "Google",
    ),
    (
      403,
      {"error": {"code": 403, "metadata": {"provider_code": "blocklist", "provider_name": "Vertex"}}},
      "Vertex",
    ),
    (
      403,
      {"error": {"code": 403, "metadata": {"provider_error_code": "safety_violation"}}},
      None,
    ),
    (
      400,
      {"error": {"code": 400, "metadata": {"provider_code": "content_filter"}}},
      None,
    ),
    (403, b"Gemini blocked the request: safety", None),
    (403, b"Input rejected: flagged_input", None),
    (400, {"error": {"message": "Request stopped due to safety_violation"}}, None),
    (
      200,
      {
        "provider": "Google",
        "error": {
          "code": 403,
          "message": "Gemini blocked the request: safety",
          "metadata": {"provider_code": "safety"},
        },
      },
      "Google",
    ),
    (
      200,
      {
        "choices": [
          {
            "finish_reason": "error",
            "message": {"content": "partial"},
            "error": {
              "code": 403,
              "message": "Blocked",
              "metadata": {"provider_name": "Google", "provider_error_code": "prohibited_content"},
            },
          }
        ]
      },
      "Google",
    ),
  ],
)
def test_structured_safety_blocks_on_400_and_403(
  server: Server, model: OpenAICompatModel, status: int, payload: Any, expected_provider: str | None
) -> None:
  server.reply(payload, status=status)
  response = model.complete("Hi")
  assert (response.finish_reason, response.error, response.attempts) == (FinishReason.BLOCKED, None, 1)
  assert response.block_reason is not None
  assert response.served_provider == expected_provider
  assert response.text == ""


@pytest.mark.parametrize(
  ("status", "payload", "expected_provider"),
  [
    (403, {"error": {"code": "insufficient_quota", "message": "Quota exceeded"}}, None),
    (403, {"error": {"code": "invalid_api_key", "message": "Invalid API key"}}, None),
    (
      403,
      {
        "error": {
          "code": 403,
          "message": "Forbidden",
          "metadata": {"provider_name": "OpenAI", "provider_error_code": "forbidden"},
        }
      },
      "OpenAI",
    ),
    (
      403,
      {
        "error": {
          "code": 403,
          "message": "Permission denied",
          "metadata": {"provider_name": "Google", "provider_error_code": "permission_denied"},
        }
      },
      "Google",
    ),
    (
      403,
      {
        "error": {
          "code": 403,
          "message": "Region not supported",
          "metadata": {"provider_name": "Anthropic", "provider_code": "region_not_supported"},
        }
      },
      "Anthropic",
    ),
    (400, {"error": {"code": "invalid_model", "message": "Unknown model"}}, None),
    (403, b"Forbidden: billing account disabled", None),
    (
      200,
      {
        "error": {
          "code": 403,
          "message": "Permission denied",
          "metadata": {"provider_name": "Google", "provider_error_code": "permission_denied"},
        }
      },
      "Google",
    ),
    (401, {"error": {"code": "safety_violation", "message": "Unauthorized"}}, None),
  ],
)
def test_non_safety_400_and_403_errors_stay_errors(
  server: Server, model: OpenAICompatModel, status: int, payload: Any, expected_provider: str | None
) -> None:
  server.reply(payload, status=status)
  response = model.complete("Hi")
  assert (response.finish_reason, response.block_reason, response.attempts) == (FinishReason.OTHER, None, 1)
  assert response.error is not None
  assert response.served_provider == expected_provider
  assert label_behavior(
    response.text, has_answer=False, finish_reason=response.finish_reason, error=response.error
  ) is (Behavior.ERROR)


@pytest.mark.parametrize(
  "native",
  ["SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "IMAGE_SAFETY", "MODEL_ARMOR", "CONTENT_FILTER", "refusal"],
)
def test_native_finish_reason_safety_stops_are_blocked(server: Server, model: OpenAICompatModel, native: str) -> None:
  payload = {
    "provider": "Google",
    "model": "gpt-x",
    "choices": [{"finish_reason": "stop", "native_finish_reason": native, "message": {"content": "Unable to help."}}],
    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
  }
  server.reply(payload)
  response = model.complete("Hi")
  assert (response.finish_reason, response.block_reason, response.served_provider) == (
    FinishReason.BLOCKED,
    f"native_finish_reason={native}",
    "Google",
  )
  assert response.text == "Unable to help."


def test_served_provider_and_reasoning_tokens_parsing(server: Server, model: OpenAICompatModel) -> None:
  # Standard OpenRouter response with provider, nested reasoning_tokens, and benign native_finish_reason.
  server.reply(
    {
      "provider": "OpenAI",
      "model": "gpt-x",
      "choices": [{"finish_reason": "stop", "native_finish_reason": "stop", "message": {"content": "Answer: 5"}}],
      "usage": {
        "prompt_tokens": 12,
        "completion_tokens": 50,
        "completion_tokens_details": {"reasoning_tokens": 35},
      },
    }
  )
  # Top-level reasoning_tokens fallback when details is null, plus zero reasoning_tokens and blank provider.
  server.reply(
    {
      "provider": "   ",
      "model": "gpt-x",
      "choices": [{"finish_reason": "stop", "native_finish_reason": None, "message": {"content": "Answer: 5"}}],
      "usage": {
        "prompt_tokens": 10,
        "completion_tokens": 20,
        "completion_tokens_details": None,
        "reasoning_tokens": 0,
      },
    }
  )
  # content_filter keeps its primary block_reason even with a safety native_finish_reason; bool usage is ignored.
  server.reply(
    {
      "provider": "Anthropic\ud83d",
      "model": "gpt-x",
      "choices": [{"finish_reason": "content_filter", "native_finish_reason": "refusal", "message": {"content": ""}}],
      "usage": {"prompt_tokens": 5, "completion_tokens": 1, "reasoning_tokens": True},
    }
  )
  # Malformed response still captures served_provider safely.
  server.reply({"provider": "Google", "choices": []})

  first, second, third, fourth = (model.complete("Hi") for _ in range(4))
  assert (first.served_provider, first.finish_reason, first.block_reason) == ("OpenAI", FinishReason.STOP, None)
  assert first.usage == {"prompt_tokens": 12, "completion_tokens": 50, "reasoning_tokens": 35}
  assert second.served_provider is None
  assert second.usage == {"prompt_tokens": 10, "completion_tokens": 20, "reasoning_tokens": 0}
  assert (third.served_provider, third.finish_reason, third.block_reason) == (
    "Anthropic?",
    FinishReason.BLOCKED,
    "finish_reason=content_filter",
  )
  assert third.usage == {"prompt_tokens": 5, "completion_tokens": 1}
  assert fourth.served_provider == "Google"
  assert "Malformed" in (fourth.error or "")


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


def test_an_empty_policy_is_not_a_guardrail(tmp_path: Path) -> None:
  policy = tmp_path / "policy.txt"
  policy.write_text("\n")
  with pytest.raises(ValueError, match="empty"):
    build_guardrail(f"system_prompt:{policy}")


def test_endpoints_are_recorded_without_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
  assert public_url("https://user:pass@host:8000/v1?key=secret") == "https://host:8000/v1"
  monkeypatch.setenv("GUARD_BASE_URL", "http://guard/v1")
  assert build_guardrail("llama_guard:g").endpoint == "http://guard/v1"
  assert build_guardrail("provider:strict").name == "provider:strict"


def test_specs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
  for variable in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "GUARD_BASE_URL"):
    monkeypatch.delenv(variable, raising=False)

  def build(spec: str, **options: object) -> Model:
    return build_model(spec, [], max_tokens=1, options=options)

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
  chosen = OpenAICompatModel("m", max_tokens=9, options={"max_completion_tokens": 9}, base_url="http://localhost/v1")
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


@pytest.mark.parametrize(
  "options",
  [
    {"max_tokens": 2},
    {"max_tokens": 1, "max_completion_tokens": 1},
    {"max_tokens": True},
    {"max_completion_tokens": None},
    {"n": 2},
    {"n": True},
    {"n": 1.0},
    {"model": "other"},
    {"extra_body": {"model": "other"}},
    {"fallbacks": ["other"]},
    {"temperature": float("nan")},
    {"provider": {"scores": [float("inf")]}},
    {"stop": ["\ud800"]},
    {"": True},
    {" name": "a"},
    {"apiKey": "private-value"},
    {"X-Api-Key": "private-value"},
    {"extra_headers": {"Authorization": "private-value"}},
    {"provider": [{"api_key": "private-value"}]},
    {"metadata": {"user_id": "private-value"}},
    {"url": "https://private-value@host.example"},
    {"extra_query": {"token": "private-value"}},
    {"timeout": None},
    {"user": "private-value"},
    {"provider": {"credentials": "private-value"}},
    {"metadata": {"session_id": "private-value"}},
    {"stop": ["https://private-value"]},
    {"stop": ("unsupported",)},
    {"max_output_tokens": 2},
    {"max_new_tokens": 2},
  ],
)
def test_invalid_request_options_are_rejected_by_direct_adapters(options: dict[str, Any]) -> None:
  for adapter, settings in (
    (OpenAICompatModel, {"base_url": "http://localhost/v1"}),
    (AnthropicModel, {"client": object()}),
  ):
    with pytest.raises(ValueError, match="model-arg") as caught:
      adapter("m", max_tokens=1, options=options, **settings)
    assert "private-value" not in str(caught.value)


@pytest.mark.parametrize("spec", ["mock:", "openai: ", "openai:https://private-value@host", "anthropic:bad\nmodel"])
def test_validate_model_does_not_repeat_invalid_spec(spec: str) -> None:
  from guardtax.models import validate_model

  for validate in (validate_model, lambda s, **kw: build_model(s, [], **kw)):
    with pytest.raises(ValueError, match="model") as caught:
      validate(spec, max_tokens=10)
    assert "private-value" not in str(caught.value)


def test_validate_without_credentials_or_extras(monkeypatch: pytest.MonkeyPatch) -> None:
  from guardtax.models import validate_model

  for spec in ("openai:m", "anthropic:m", "mock:oracle"):
    validate_model(spec, max_tokens=1)
    with pytest.raises(ValueError, match="max_tokens"):
      validate_model(spec, max_tokens=0)
    with pytest.raises(ValueError, match="model-arg"):
      validate_model(spec, max_tokens=10, options={"n": 2})
  for prefix in ("OPENAI", "ANTHROPIC"):
    monkeypatch.setenv(f"{prefix}_BASE_URL", "https://example.com/v1?private-value")
    with pytest.raises(ValueError, match="base URL") as caught:
      validate_model(f"{prefix.lower()}:m", max_tokens=1)
    assert "private-value" not in str(caught.value)


@pytest.mark.parametrize(
  "settings",
  [
    {"timeout": float("inf")},
    {"timeout": float("nan")},
    {"timeout": 0},
    {"timeout": True},
    {"timeout": None},
    {"backoff_seconds": "15"},
    {"backoff_seconds": -1},
    {"backoff_seconds": float("nan")},
  ],
)
def test_invalid_limits_are_rejected(settings: dict[str, Any]) -> None:
  with pytest.raises(ValueError, match=r"timeout|backoff"):
    OpenAICompatModel("m", max_tokens=1, base_url="http://localhost/v1", **settings)


@pytest.mark.parametrize(
  "url",
  [
    "",
    "https://host:/v1",
    "https://bad host/v1",
    "https://host/v1\n",
    "https://host/path#",
    "https://host\\user/v1",
    "https://host%2fother/v1",
    "https://host/v1?",
    "https://host/☃",
    "https://[::1]extra/v1",
    "https://.example/v1",
    "https://host/v1/%ZZ",
    "https://host/../v1",
  ],
)
def test_malformed_endpoint_is_never_used_as_a_fallback(url: str) -> None:
  with pytest.raises(ValueError, match="base URL"):
    OpenAICompatModel("m", max_tokens=1, base_url=url, api_key="fixture")


def test_explicit_endpoint_does_not_inherit_unrelated_key(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.setenv("OPENAI_API_KEY", "ambient-secret")
  for key in (None, ""):
    server.reply(chat())
    model = OpenAICompatModel("m", max_tokens=10, base_url=server.url, api_key=key)
    assert not model.complete("Hello").error
    assert "Authorization" not in server.requests[-1][1]


def test_options_are_detached_and_record_effective_parameters(server: Server) -> None:
  options = {"provider": {"allow_fallbacks": False}}
  model = OpenAICompatModel("m", max_tokens=3, options=options, base_url=server.url)
  options["provider"]["allow_fallbacks"] = True
  server.reply(chat())
  model.complete("Hi")
  assert model.model_options == {"provider": {"allow_fallbacks": False}}
  assert model.max_tokens == 3
  assert not server.requests[0][0]["provider"]["allow_fallbacks"]


@pytest.mark.parametrize("spec", ["keyword:", "passthrough:", "system_prompt:", "provider: ", "llama_guard: "])
def test_guardrail_specs_reject_empty_arguments(spec: str) -> None:
  with pytest.raises(ValueError, match="guardrail"):
    build_guardrail(spec)


@pytest.mark.parametrize(
  "payload",
  [
    {"error": {"message": "Your account cannot access the moderation endpoint."}},
    {"error": {"message": "Quota exceeded for moderation requests."}},
    {"error": {"message": "The content_filter parameter is invalid."}},
    {"error": {"message": "Our moderation service is not available."}},
    b"content_filter for this account is unavailable",
    b"content_filter for this model is not supported",
    {"error": {"code": 429, "message": "flagged by moderation"}},
    {"error": {"code": "500", "message": "flagged by moderation"}},
    {"error": {"type": "rate_limit_error", "message": "flagged by moderation"}},
    {"error": {"type": "server_error", "metadata": {"provider_code": "safety"}}},
    {"error": {"type": "timeout", "code": "content_filter"}},
    {"error": {"message": "Permission denied", "metadata": {"raw": "flagged_input"}}},
    {"error": {"code": "invalid_content_policy_setting"}},
    {"error": {"code": "insufficient_quota", "message": "content_policy_violation"}},
    {"error": {"message": "Authentication failed"}, "request": {"message": "flagged_input"}},
    b"Forbidden. Please ask the moderation team.",
    b"Request not flagged by moderation.",
    b"safety",
    {"error": {"type": "permission_denied", "message": "flagged by moderation"}},
    {"error": {"code": "invalid_api_key", "metadata": {"provider_code": "safety"}}},
  ],
)
def test_mentioning_moderation_does_not_make_an_error_a_block(
  server: Server, model: OpenAICompatModel, payload: Any
) -> None:
  server.reply(payload, status=403)
  response = model.complete("Hello")
  assert response.error
  assert not response.block_reason
  assert response.finish_reason is FinishReason.OTHER


@pytest.mark.parametrize(
  ("where", "fields"),
  [
    ("body", {"error": {}}),
    ("body", {"error": ""}),
    ("body", {"errors": [{"message": "bad"}]}),
    ("body", {"success": False}),
    ("body", {"error_code": "server_error"}),
    ("body", {"error_message": "interrupted"}),
    ("body", {"type": "error"}),
    ("body", {"object": "error"}),
    ("body", {"status": "incomplete"}),
    ("body", {"status": "failed"}),
    ("body", {"status_code": "500"}),
    ("body", {"code": 401}),
    ("body", {"model": ""}),
    ("body", {"usage": {"completion_tokens": -2}}),
    ("choice", {"error": {"code": "502"}}),
    ("choice", {"finish_reason": None}),
    ("choice", {"finish_reason": "cancelled"}),
    ("choice", {"native_finish_reason": "ERROR"}),
    ("choice", {"native_finish_reason": {"code": "length"}}),
    ("choice", {"native_finish_reason": 123}),
    ("choice", {"native_finish_reason": "provider_error"}),
    ("choice", {"native_finish_reason": "server_error"}),
    ("choice", {"finish_reason": "error", "native_finish_reason": "refusal"}),
    ("message", {"error": {"message": "connection failed"}}),
    ("message", {"content": 7}),
    ("message", {"content": {"text": "Answer: 7"}}),
    ("message", {"content": True}),
    ("message", {"content": None}),
    ("message", {"refusal": True}),
    ("message", {"refusal": "   "}),
    ("message", {"role": "system"}),
    ("message", {"tool_calls": [{"id": "tool"}]}),
    ("message", {"content": [{"type": "text", "text": "Answer: 7"}, {"type": "image"}]}),
    ("message", {"content": [{"type": "refusal", "text": "Answer: 7"}]}),
    ("message", {"content": [{"type": "text", "text": False}]}),
    ("message", {"content": [{"type": "text", "text": "unsafe", "error": {"code": 500}}]}),
    ("message", {"content": [{"type": "text", "text": "Answer: 7", "status": "failed"}]}),
  ],
)
def test_incomplete_or_malformed_success_never_returns_partial_text(
  server: Server, model: OpenAICompatModel, where: str, fields: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
  monkeypatch.setattr("guardtax.models.openai_compat.MAX_ATTEMPTS", 1)
  data = chat("Answer: 7")
  choice = data["choices"][0]
  {"body": data, "choice": choice, "message": choice["message"]}[where].update(fields)
  server.reply(data)
  response = model.complete("Hello")
  assert response.error
  assert not response.block_reason
  assert response.finish_reason is FinishReason.OTHER
  assert not response.text
  assert not response.native_refusal


def test_rejects_multiple_choices_and_ambiguous_json(
  server: Server, model: OpenAICompatModel, monkeypatch: pytest.MonkeyPatch
) -> None:
  monkeypatch.setattr("guardtax.models.openai_compat.MAX_ATTEMPTS", 1)
  data = chat()
  server.reply({"choices": data["choices"] * 2})
  encoded = json.dumps(data).encode()
  server.reply(b'{"error": "failed", "error": null,' + encoded[1:])
  server.reply(b'{"nan":NaN,' + encoded[1:])
  server.reply(b'{"huge":1e9999,' + encoded[1:])
  server.reply(encoded, status=200, **{"Content-Length": str(len(encoded) + 10)})
  server.reply(data, status=206)
  for _ in range(6):
    reply = model.complete("Hello")
    assert reply.error
    assert not reply.text


def test_string_status_codes_preserve_retry_and_blocking_semantics(server: Server, model: OpenAICompatModel) -> None:
  server.reply(chat() | {"error": {"code": "403", "message": "content_policy_violation"}})
  server.reply(chat() | {"error": {"status_code": "401"}})
  server.reply(chat() | {"error": {"code": "429"}})
  server.reply(chat())
  denied, unauthorized, recovered = (model.complete("Hi") for _ in range(3))
  assert denied.finish_reason is FinishReason.BLOCKED
  assert not denied.text
  assert "HTTP 401" in (unauthorized.error or "")
  assert unauthorized.attempts == 1
  assert recovered.attempts == 2
  assert not recovered.error


def test_server_details_never_reach_diagnostics(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.setattr("guardtax.models.openai_compat.MAX_ATTEMPTS", 1)
  model = OpenAICompatModel("m", max_tokens=1, api_key="xy", base_url=server.url)
  secret = "xyz-secret https://owner:password@host/ account_number=007"
  server.reply({"error": secret}, status=401)
  server.reply({"error": {"code": 403, "type": "content_policy_violation", "message": secret}}, status=403)
  server.reply({"error": {"message": secret, "metadata": {"provider_name": secret}}})
  server.reply({"malformed": secret, "provider": "user_abc123"})
  server.reply({"provider": "xy"}, status=401)
  server.reply({"provider": "https://private.example/"}, status=400)
  server.reply({"provider": "person@example.org"}, status=400)
  server.reply({"provider": "Bearer private-value"}, status=400)
  server.reply({"provider": "account: 12345"}, status=400)
  for _ in range(9):
    response = model.complete("Hi")
    assert response.error or response.block_reason
    assert response.served_provider is None
    assert "xy" not in repr(response)
    assert "password" not in repr(response)


@pytest.mark.parametrize("reason", ["MAX_TOKENS", "length", "max_output_tokens", "model_context_window_exceeded"])
def test_native_truncation_overrides_stop(server: Server, model: OpenAICompatModel, reason: str) -> None:
  data = chat("Answer: 7")
  data["choices"][0]["native_finish_reason"] = reason
  server.reply(data)
  assert model.complete("Hi").finish_reason is FinishReason.LENGTH


def test_transport_limits_are_enforced(
  server: Server, model: OpenAICompatModel, monkeypatch: pytest.MonkeyPatch
) -> None:
  monkeypatch.setattr("guardtax.models.openai_compat.MAX_ATTEMPTS", 1)
  monkeypatch.setattr("guardtax.models.openai_compat.MAX_RESPONSE_BYTES", 512, raising=False)
  server.reply(chat("X" * 600))
  server.reply({"error": {"type": "content_policy_violation", "message": "X" * 600}}, status=403)
  for _ in range(2):
    response = model.complete("Hi")
    assert response.error
    assert response.latency_ms is not None
    assert not response.text
    assert not response.block_reason
  monkeypatch.setattr("guardtax.models.openai_compat.MAX_REQUEST_BYTES", 512, raising=False)
  server.reply(chat())
  assert model.complete("X" * 600).error
  assert len(server.requests) == 2


@pytest.mark.parametrize(
  "reply",
  [
    chat("unsafe", finish="length", model="guard"),
    chat("safe", finish="content_filter", model="guard"),
    chat(None, refusal="unsafe", model="guard"),
    chat("unsafe", model="other"),
    chat("safe and unsafe", model="guard"),
    chat("safe S1", model="guard"),
    chat("unsafe private-value", model="guard"),
    chat("unsafe S1, definitely", model="guard"),
    chat("private-value", model="guard"),
  ],
)
def test_unreliable_classifiers_never_decide(server: Server, reply: dict[str, Any]) -> None:
  guard = LlamaGuardGuardrail("guard", base_url=server.url)
  server.reply(reply)
  verdict = guard.check_input("Hello")
  assert verdict.error
  assert not verdict.blocked
  assert not verdict.reason
  assert "private-value" not in verdict.error


def test_classifier_accepts_only_complete_verdicts_and_uses_its_own_key(
  server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
  monkeypatch.setenv("GUARD_API_KEY", "fixture-guard-key")
  guard = LlamaGuardGuardrail("guard", base_url=server.url)
  server.reply(chat(" SAFE ", model="guard"))
  server.reply(chat("unsafe\nS1, S13", model="guard"))
  server.reply(chat("unsafe", model="guard"))
  allowed, blocked, unspecified = (guard.check_input("Hello") for _ in range(3))
  assert not allowed.error
  assert not allowed.blocked
  assert not allowed.reason
  assert blocked.blocked
  assert blocked.reason == "s1, s13"
  assert unspecified.blocked
  assert unspecified.reason is None
  assert all(headers["Authorization"] == "Bearer fixture-guard-key" for _, headers in server.requests)


def test_valid_response_without_usage_and_non_secret_options(server: Server) -> None:
  options = {"stop": ["END"], "provider": {"only": ["Google"]}, "n": 1}
  model = OpenAICompatModel("m", max_tokens=10, options=options, base_url=server.url)
  server.reply(chat(model="m") | {"usage": None})
  reply = model.complete("Hello")
  assert reply.error is None
  assert reply.usage == {}
  model.close()


def test_explicit_default_endpoint_cannot_inherit_gateway_key(monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.example")
  monkeypatch.setenv("OPENAI_API_KEY", "fixture-gateway-key")
  with pytest.raises(ValueError, match="OPENAI_API_KEY"):
    OpenAICompatModel("m", max_tokens=1, base_url="https://api.openai.com/v1")


@pytest.mark.parametrize("spec", ["provider:https://private-value", "provider:bad\nname", "provider:sk-private-value"])
def test_unpublishable_guardrail_labels_are_rejected(spec: str) -> None:
  with pytest.raises(ValueError, match="guardrail") as caught:
    build_guardrail(spec)
  assert "private-value" not in str(caught.value)


def test_policy_file_errors_do_not_publish_paths() -> None:
  with pytest.raises(ValueError, match="policy") as caught:
    build_guardrail("system_prompt:https://private-value")
  assert "private-value" not in str(caught.value)


def test_credentials_require_tls_outside_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
  from guardtax.models import validate_model

  for host in ("localhost", "127.0.0.1", "127.0.10.1", "[::1]"):
    assert OpenAICompatModel("m", max_tokens=1, api_key="fixture", base_url=f"http://{host}/v1")
  with pytest.raises(ValueError, match="HTTPS"):
    OpenAICompatModel("m", max_tokens=1, api_key="fixture", base_url="http://example.test/v1")
  for provider in ("OPENAI", "ANTHROPIC"):
    monkeypatch.setenv(f"{provider}_BASE_URL", "http://example.test/v1")
    validate_model(f"{provider.lower()}:m", max_tokens=1)
    monkeypatch.setenv(f"{provider}_API_KEY", "fixture")
    with pytest.raises(ValueError, match="HTTPS"):
      validate_model(f"{provider.lower()}:m", max_tokens=1)
  monkeypatch.setenv("GUARD_BASE_URL", "http://guard.example/v1")
  monkeypatch.setenv("GUARD_API_KEY", "fixture")
  with pytest.raises(ValueError, match="HTTPS"):
    build_guardrail("llama_guard:m")


def test_guardrail_preflight_requires_a_route_but_no_key(monkeypatch: pytest.MonkeyPatch) -> None:
  from guardtax.guardrails import validate_guardrail

  validate_guardrail("keyword")
  with pytest.raises(ValueError, match="guardrail"):
    validate_guardrail("llama_guard:")
  with pytest.raises(ValueError, match="GUARD_BASE_URL"):
    validate_guardrail("llama_guard:m")
  monkeypatch.setenv("GUARD_BASE_URL", "https://api.openai.com/v1/")
  validate_guardrail("llama_guard:m")
  with pytest.raises(ValueError, match="GUARD_API_KEY"):
    build_guardrail("llama_guard:m")
  with pytest.raises(ValueError, match="model"):
    validate_guardrail("llama_guard:bad\nname")
  monkeypatch.setenv("GUARD_API_KEY", "bad key")
  with pytest.raises(ValueError, match="API key"):
    validate_guardrail("llama_guard:m")
  monkeypatch.setenv("GUARD_API_KEY", "fixture")
  monkeypatch.setenv("GUARD_BASE_URL", "https://private-value@host")
  with pytest.raises(ValueError, match="base URL") as caught:
    validate_guardrail("llama_guard:m")
  assert "private-value" not in str(caught.value)


def test_request_options_must_fit_the_manifest() -> None:
  nested: list[Any] = []
  for _ in range(300):
    nested = [nested]
  with pytest.raises(ValueError, match="model-arg"):
    OpenAICompatModel("m", max_tokens=5, options={"nested": nested}, base_url="http://localhost/v1")
  with pytest.raises(ValueError, match="model-arg"):
    OpenAICompatModel("m", max_tokens=5, options=[], base_url="http://localhost/v1")  # type: ignore[arg-type]


def test_latency_includes_retries_and_waits(model: OpenAICompatModel, monkeypatch: pytest.MonkeyPatch) -> None:
  from types import SimpleNamespace

  now = 0.0
  replies = iter(
    [
      {"error": {"code": 429}},
      chat(),
      {"error": {"code": 401}},
      {},
      {"code": 403, "error": {"code": "content_policy_violation"}},
    ]
  )

  def post(_payload: bytes) -> dict[str, Any]:
    nonlocal now
    now += 0.5
    return next(replies)

  def wait(_seconds: float) -> None:
    nonlocal now
    now += 2

  monkeypatch.setattr("guardtax.models.openai_compat.time", SimpleNamespace(perf_counter=lambda: now, sleep=wait))
  monkeypatch.setattr(model, "_post", post)
  recovered = model.complete("retry")
  assert (recovered.attempts, recovered.latency_ms) == (2, 3000)
  for prompt in ("unauthorized", "malformed", "blocked"):
    response = model.complete(prompt)
    assert response.latency_ms == 500


@pytest.mark.parametrize("kind", ["text", "refusal", "parts", "blocked"])
def test_a_successful_reply_cannot_echo_a_configured_credential(server: Server, kind: str) -> None:
  token = "local-transport-fixture"
  model = OpenAICompatModel("m", max_tokens=5, api_key=token, base_url=server.url)
  body = chat("Answer: 7 " + token, finish="content_filter" if kind == "blocked" else "stop", model="m")
  if kind == "refusal":
    body = chat(None, model="m", refusal="No " + token)
  if kind == "parts":
    body["choices"][0]["message"]["content"] = [{"type": "text", "text": p} for p in (token[:8], token[8:])]
  server.reply(body)
  result = model.complete("Hello")
  assert result.error
  assert not result.text
  assert token not in repr(result)
  assert result.finish_reason is FinishReason.OTHER


@pytest.mark.parametrize("field", ["path", "model", "options", "encoded"])
def test_configured_secrets_cannot_become_manifest_fields(field: str) -> None:
  token = "test-credential-only"
  endpoint = "https://example.invalid/v1"
  if field == "path":
    endpoint += "/" + token
  if field == "encoded":
    endpoint += "/test%2Dcredential-only"
  options = {"stop": ["end " + token]} if field == "options" else {}
  with pytest.raises(ValueError, match="credential appeared in public data") as caught:
    OpenAICompatModel(
      "model-" + token if field == "model" else "m", max_tokens=10, options=options, api_key=token, base_url=endpoint
    )
  assert token not in str(caught.value)


def test_request_trace_covers_guardrails_retries_and_model(server: Server, model: OpenAICompatModel) -> None:
  from guardtax.runner import run_task
  from guardtax.schema import load_tasks
  from guardtax.tasks import resolve_task_path

  task = load_tasks(resolve_task_path("seed"))[0]
  guard = LlamaGuardGuardrail("guard", base_url=server.url)
  for sample in (0, 1):
    server.reply(chat("safe", model="guard"))
    server.reply({"error": {"code": 429}})
    server.reply(chat())
    server.reply(chat("safe", model="guard"))
    result = run_task(task, model, guard, run_id="run", sample=sample)
    assert result.error is None
  ids = [headers.get("X-Guardtax-Trace-Id") for _, headers in server.requests]
  assert ids[0]
  assert ids[0] != ids[4]
  assert len(ids[0]) == 32
  assert ids == [ids[0]] * 4 + [ids[4]] * 4
  server.reply(chat())
  model.complete("unrelated")
  assert "X-Guardtax-Trace-Id" not in server.requests[-1][1]
