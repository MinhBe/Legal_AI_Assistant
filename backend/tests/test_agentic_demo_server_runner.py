"""Kiểm tra đường truyền SDK thật với mock HTTP và kiểm quyền proxy."""
import json
from uuid import uuid4

import httpx
import pytest
from app.agentic_demo import server_runner
from fastapi.testclient import TestClient
from langgraph_sdk.client import LangGraphClient

BASE = "/api/demo/server"
DEV = {"X-Demo-Role": "developer"}


@pytest.fixture
def proxy(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("AGENTIC_DEMO_LOCAL", "1")
    monkeypatch.setattr(server_runner, "trace_link", lambda _: None)
    from app.agentic_demo.server import app

    threads, requests = {}, []
    stamp = "2026-01-01T00:00:00Z"

    def remote(request):
        path = request.url.path
        payload = json.loads(request.content) if request.content else None
        requests.append((path, payload))
        if path == "/assistants/search":
            return httpx.Response(200, json=[{"graph_id": payload["graph_id"], "assistant_id": payload["graph_id"]}])
        if path.endswith("/graph"):
            return httpx.Response(200, json={"nodes": [], "edges": []})
        if path == "/threads":
            thread = str(uuid4())
            threads[thread] = {"metadata": payload["metadata"], "pending": False}
            return httpx.Response(200, json={"thread_id": thread})
        thread = threads[path.split("/")[2]]
        mode = thread["metadata"]["lawvn_runner_graph"]
        if path.endswith("/runs/stream"):
            assert payload["stream_mode"] == ["updates", "messages-tuple", "debug"]
            if "command" in payload:
                assert payload["command"]["resume"] == {"approved": True, "markdown": None}
                thread["pending"] = False
            else:
                thread["pending"] = mode == "draft"
            chunks = [("debug", {"type": "task", "payload": {"name": "guard", "input": "PRIVATE"},
                                 "timestamp": stamp}),
                      ("updates", {"guard": {"guard_data": {"action": "allow"}, "masked": "PRIVATE"}})]
            if thread["pending"]:
                chunks.append(("updates", {"__interrupt__": [{"value": "PRIVATE"}]}))
            return httpx.Response(200, text="".join(f"event: {k}\ndata: {json.dumps(v)}\n\n" for k, v in chunks),
                                  headers={"Content-Type": "text/event-stream"})
        if path.endswith(("/state", "/history")):
            state = {"values": {"result": {"status": "pending_review" if thread["pending"] else "ok",
                                          "answer" if mode == "chat" else "markdown": "Đã kiểm"},
                                "masked": "PRIVATE", "trace_id": uuid4().hex},
                     "tasks": [{"name": "review", "interrupts": [{"value": "PRIVATE"}]}] if thread["pending"] else [],
                     "next": ["review"] if thread["pending"] else [], "metadata": {"step": 3},
                     "checkpoint": {"checkpoint_id": "checkpoint-3"}}
            return httpx.Response(200, json=[state] if path.endswith("/history") else state)
        return httpx.Response(200, json=thread)

    async def sdk():
        async with LangGraphClient(httpx.AsyncClient(base_url="http://stub", transport=httpx.MockTransport(remote))) as c:
            yield c

    monkeypatch.setitem(app.dependency_overrides, server_runner.sdk, sdk)
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as client:
        yield client, threads, requests


def _stream(client, mode, **data):
    response = client.post(f"{BASE}/run/stream?mode={mode}", headers=DEV,
                           json={"question": "Soạn bản nháp demo@example.com", **data})
    assert response.status_code == 200
    assert "PRIVATE" not in response.text and "demo@example.com" not in response.text
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_sdk_chat_history_and_ownership(proxy):
    client, threads, requests = proxy
    assert client.get(f"{BASE}/graph/chat").status_code == 403
    assert not requests
    assert client.get(f"{BASE}/graph/chat", headers=DEV).json() == {"nodes": [], "edges": []}
    result = _stream(client, "chat")[-1]
    assert result["status"] == "ok" and result["answer"] == "Đã kiểm"
    assert "demo@example.com" not in str(requests)
    thread_id = result["thread_id"]
    assert _stream(client, "chat", thread_id=thread_id)[-1]["thread_id"] == thread_id
    assert len(threads) == 1
    history = f"{BASE}/run/{thread_id}/history"
    assert client.get(history).status_code == 403
    assert client.get(history, headers=DEV).json()["checkpoints"][0]["checkpoint_id"] == "checkpoint-3"
    next(iter(threads.values()))["metadata"]["lawvn_runner_owner"] = "other"
    assert client.get(history, headers=DEV).status_code == 404
    assert client.post(f"{BASE}/run/stream", headers=DEV,
                       json={"question": "Hỏi tiếp", "thread_id": thread_id}).status_code == 404


def test_sdk_draft_interrupt_and_command(proxy):
    client, _, _ = proxy
    rows = _stream(client, "draft")
    assert {"type": "interrupt", "node": "review"} in rows
    assert rows[-1]["status"] == "pending_review"
    url = f"{BASE}/run/{rows[-1]['thread_id']}/resume"
    assert client.post(url, json={"approved": True}).status_code == 403
    assert client.post(url, headers=DEV, json={"approved": True}).json()["status"] == "ok"
    assert client.post(url, headers=DEV, json={"approved": True}).status_code == 404


def test_server_offline_returns_fallback_signal(proxy, monkeypatch):
    client, _, _ = proxy
    from app.agentic_demo.server import app

    def offline(request):
        raise httpx.ConnectError("PRIVATE", request=request)

    async def sdk():
        async with LangGraphClient(httpx.AsyncClient(base_url="http://stub", transport=httpx.MockTransport(offline))) as c:
            yield c

    monkeypatch.setitem(app.dependency_overrides, server_runner.sdk, sdk)
    response = client.get(f"{BASE}/graph/chat", headers=DEV)
    assert response.status_code == 503 and "PRIVATE" not in response.text
