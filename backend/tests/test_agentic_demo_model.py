"""Kiểm model override chỉ được chọn đúng enum và đúng vai developer."""
from app.agentic_demo import api, llm, runner
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_chat_override():
    app = FastAPI()
    app.include_router(api.router)
    app.include_router(runner.router)
    app.dependency_overrides[api.get_graphs] = lambda: Demo()
    role = {"role": "developer", "username": "stub"}
    app.dependency_overrides[api.chat_user] = lambda: role
    app.dependency_overrides[api.developer] = lambda: role
    client = TestClient(app)
    body = {"question": "Câu hỏi"}
    assert client.post("/api/demo/chat", json=body).json() == {"selected": []}
    assert client.post("/api/demo/chat?model=base", json=body).json() == {"selected": ["base"]}
    assert client.post("/api/demo/chat", json={**body, "model": "finetuned"}).json() == {"selected": ["finetuned"]}
    assert client.post("/api/demo/chat?model=unknown", json=body).status_code == 422
    assert client.post("/api/demo/chat?model=base", json={**body, "model": "finetuned"}).status_code == 422
    reply = client.get("/api/demo/run/stream", params={"q": "Câu hỏi", "model": "finetuned"})
    assert reply.status_code == 200 and '"selected": "finetuned"' in reply.text
    assert client.get("/api/demo/run/stream", params={"q": "Câu hỏi", "mode": "draft", "model": "base"}).status_code == 422
    role["role"] = "lawyer"
    assert client.post("/api/demo/chat?model=base", json=body).status_code == 403


class Demo:
    def chat(self, question, scope, thread_id, role, *model):
        return {"selected": model}

    def stream_events(self, **options):
        yield {"type": "stub", "selected": options.get("model")}


def test_env_override(monkeypatch):
    monkeypatch.setattr(llm, "local_chat_model", lambda name: name)
    monkeypatch.setenv("DEMO_LLM_MODEL_OVERRIDE", "lawvn-v1a:latest")
    assert llm.chat_model() == "finetuned"
