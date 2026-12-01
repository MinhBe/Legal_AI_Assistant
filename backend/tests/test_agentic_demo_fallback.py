"""Kiểm hợp đồng DAHL → Space bằng OpenAI SDK, không gọi mạng thật."""
import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from langchain_core.callbacks import BaseCallbackHandler

from app.agentic_demo import llm
from app.agentic_demo.lc import parse_reply

CID = "95ad471b-22f0-471a-b894-83ffedb60119"
DAHL = "inference.dahl.global"
SPACE = "stub.hf.space"


class TraceSpy(BaseCallbackHandler):
    def __init__(self):
        self.attempts = []

    def on_chat_model_start(self, serialized, messages, *, metadata, **kwargs):
        self.attempts.append((metadata.get("llm_route"), metadata.get("llm_fallback_reason")))


@pytest.fixture
def routing(monkeypatch):
    config = SimpleNamespace(cloud_llm_timeout=1, cloud_route=lambda: config.route, route=SimpleNamespace(
        base_url=f"https://{DAHL}/v1", api_key="stub-dahl", models=["glm"], reasoning_effort="", min_tokens=0,
    ))
    monkeypatch.setattr(llm, "_provider_settings", lambda: config)
    for name in ("DEMO_LLM_MODEL_OVERRIDE", "DEMO_LLM_LOCAL_ONLY", "DEMO_FALLBACK_ONLY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DEMO_FALLBACK_LLM_URL", f"https://{SPACE}/v1")
    monkeypatch.setenv("DEMO_FALLBACK_LLM_MODEL", "qwen3-demo")
    monkeypatch.setenv("DEMO_FALLBACK_LLM_KEY_ENV", "H1_STUB_KEY")
    monkeypatch.setenv("H1_STUB_KEY", "stub-space")
    real_model = llm.DemoChatOpenAI
    requests = []
    options = {DAHL: 200, SPACE: 200, "reply": json.dumps({"answer": "Có căn cứ.", "citations": [CID]})}

    def serve(request):
        host = request.url.host
        # Không gửi request tới host ngoài fixture.
        assert host in (DAHL, SPACE)
        assert request.url.path == "/v1/chat/completions"
        payload = json.loads(request.content)
        requests.append((host, payload))
        assert request.headers["authorization"] == f"Bearer stub-{'space' if host == SPACE else 'dahl'}"
        status = options[host]
        if status == "timeout":
            raise httpx.ReadTimeout("stub timeout", request=request)
        if status != 200:
            return httpx.Response(status, json={"error": {"message": "stub"}})
        return httpx.Response(200, json={"model": payload["model"], "choices": [{"index": 0,
            "message": {"role": "assistant", "content": "<think>ẩn</think>" + options["reply"]},
            "finish_reason": "stop"}]})

    transport = httpx.MockTransport(serve)
    with httpx.Client(transport=transport) as http:
        monkeypatch.setattr(llm, "DemoChatOpenAI", lambda **kw: real_model(http_client=http,
                            http_async_client=httpx.AsyncClient(transport=transport), **kw))
        yield config, options, requests


@pytest.mark.parametrize(("status", "reason"), [("timeout", "timeout"), (402, "http_402"), (503, "http_503")])
def test_failover_once(routing, status, reason):
    _, options, requests = routing
    options[DAHL] = status
    spy = TraceSpy()
    message = llm.chat_model().invoke("Câu hỏi", config={"callbacks": [spy]})
    assert [host for host, _ in requests] == [DAHL, SPACE]
    assert spy.attempts == [("dahl", None), ("hf_space_1p7b", reason)]
    assert message.response_metadata["llm_route"] == "hf_space_1p7b"
    assert message.response_metadata["llm_fallback_reason"] == reason
    assert parse_reply(message)[0] == {"answer": "Có căn cứ.", "citations": [CID]}


def test_dahl_success(routing):
    _, _, requests = routing
    message = llm.chat_model().invoke("Câu hỏi")
    assert [host for host, _ in requests] == [DAHL]
    assert message.response_metadata["llm_route"] == "dahl"


@pytest.mark.parametrize(("dahl", "space", "hosts"), [(401, 200, [DAHL]), (502, 503, [DAHL, SPACE])])
def test_stop_without_more_attempts(routing, dahl, space, hosts):
    from openai import APIStatusError

    _, options, requests = routing
    options.update({DAHL: dahl, SPACE: space})
    with pytest.raises(APIStatusError) as error:
        llm.chat_model().invoke("Câu hỏi")
    assert error.value.status_code == (dahl if len(hosts) == 1 else space)
    assert [host for host, _ in requests] == hosts


@pytest.mark.parametrize("reply", [f'answer: Có căn cứ. citations: ["{CID}"]', f"Có căn cứ. [{CID}]"])
def test_fallback_only_async_supports_parser_and_tool_binding(routing, monkeypatch, reply):
    config, options, requests = routing
    config.cloud_route = lambda: pytest.fail("Không đọc DAHL khi fallback-only")
    options["reply"] = reply
    monkeypatch.setenv("DEMO_FALLBACK_ONLY", "true")
    tool = {"type": "function", "function": {"name": "search_law", "parameters": {"type": "object"}}}
    message = asyncio.run(llm.chat_model(tool_calling=True).bind_tools([tool]).ainvoke("Câu hỏi"))
    assert [host for host, _ in requests] == [SPACE]
    assert requests[0][1]["tools"] == [tool]
    assert message.response_metadata["llm_fallback_reason"] == "fallback_only"
    assert parse_reply(message)[0]["citations"] == [CID]
    assert "<think>" not in message.content


@pytest.mark.parametrize("primary", [True, False])
def test_never_direct_deepseek(routing, monkeypatch, primary):
    config, _, requests = routing
    monkeypatch.setenv("DEMO_ALLOW_DEEPSEEK", "true")  # Cờ cũ không thể mở lại tuyến này.
    if primary:
        config.route.base_url = "https://api.deepseek.com./v1"
    else:
        monkeypatch.setenv("DEMO_FALLBACK_LLM_URL", "https://api.deepseek.com/v1")
    with pytest.raises(ValueError, match="DeepSeek"):
        llm.chat_model()
    assert not requests


def test_missing_fallback_secret_fails_closed(routing, monkeypatch):
    _, _, requests = routing
    monkeypatch.delenv("H1_STUB_KEY")
    with pytest.raises(ValueError, match="DEMO_FALLBACK_LLM_KEY_ENV"):
        llm.chat_model()
    assert not requests
