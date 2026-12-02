"""Kiểm tra SSE, checkpoint và duyệt bằng mô hình giả."""
import json

import pytest
from app.agentic_demo.api import get_graphs
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from tests.test_agentic_demo_graph import QUESTION, demo  # noqa: F401

BASE = "/api/demo/run"
DEV = {"X-Demo-Role": "developer"}


@pytest.fixture
def client(demo, monkeypatch):  # noqa: F811
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("AGENTIC_DEMO_LOCAL", "1")
    monkeypatch.setattr("app.agentic_demo.graph.remote_run", lambda *args: (None, []))
    monkeypatch.setattr("app.agentic_demo.runner.trace_link", lambda _: None)
    from app.agentic_demo.server import app

    with monkeypatch.context() as patch:
        patch.setitem(app.dependency_overrides, get_graphs, lambda: demo[0])
        with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as test_client:
            yield test_client


def events(client, q, mode="chat", **params):
    response = client.get(f"{BASE}/stream", params={"q": q, "mode": mode, **params}, headers=DEV)
    assert response.status_code == 200
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_chat_events_and_history(client):
    private = "demo@example.com"
    rows = events(client, f"{QUESTION} {private}")
    nodes = ["ingest", "detect_lang", "guard", "cache_lookup", "retrieve", "answer", "cache_write"]
    assert [(e["type"], e["node"]) for e in rows if e["type"] in {"node_start", "node_end"}] == [
        (phase, node) for node in nodes for phase in ("node_start", "node_end")]
    assert all(e["elapsed_ms"] >= 0 for e in rows if e["type"] == "node_end")
    assert next(e for e in rows if e["type"] == "guard")["action"] == "mask"
    assert next(e for e in rows if e["type"] == "retriever")["hits"][0]["provision_ref"] == "Điều 25"
    assert private not in json.dumps(rows)
    result = rows[-1]
    assert result["type"] == "result" and result["status"] == "ok"
    thread = result["thread_id"]
    history = client.get(f"{BASE}/{thread}/history", headers=DEV).json()["checkpoints"]
    assert len(history) >= len(nodes) and {e["node"] for e in history} >= set(nodes)
    assert "hits" in next(e for e in history if e["node"] == "retrieve")["changed_keys"]
    again = events(client, "Vậy còn trường hợp đó?", thread_id=thread)
    assert next(e for e in again if e["type"] == "guard")["used_history"]


def test_token_progress_and_cache(client, demo):  # noqa: F811
    demo[0].llm = FakeListChatModel(responses=['{"answer":"Mẫu [chunk-1].","citations":["chunk-1"]}'])
    rows = events(client, QUESTION)
    tokens = [e for e in rows if e["type"] == "llm_token"]
    assert len(tokens) > 1 and all(set(e) == {"type", "node", "chunks"} for e in tokens)
    assert rows[-1]["status"] == "ok"
    assert next(e for e in events(client, QUESTION) if e["type"] == "cache")["cache"] == "hit"


def test_runner_draft_and_roles(client):
    rows = events(client, "Soạn thông báo thử việc", "draft")
    assert [e["tool"] for e in rows if e["type"] == "tool_start"] == ["load_template", "search_law"]
    assert any(e["type"] == "tool_end" and e["hits"] for e in rows)
    assert rows[-1]["status"] == "pending_review"
    thread = rows[-1]["thread_id"]
    resume = f"{BASE}/{thread}/resume"
    assert client.post(resume, json={"approved": True}).status_code == 403
    assert client.post(resume, json={"approved": True}, headers=DEV).json()["status"] == "ok"
    history = client.get(f"{BASE}/{thread}/history", headers=DEV).json()["checkpoints"]
    assert history[0]["node"] == "review"
    assert client.post(resume, json={"approved": True}, headers=DEV).status_code == 404
    for path in (f"{BASE}/stream?q=test", f"{BASE}/{thread}/history", "/api/demo/graph/chat"):
        assert client.get(path).status_code == 403
    assert client.get("/api/demo/graph/draft", headers=DEV).json()["edges"]
    page = client.get('/runner')
    assert page.status_code == 200 and 'Chẩn đoán' in page.text
    assert client.get('/runner/runner-debug.js').status_code == 200
