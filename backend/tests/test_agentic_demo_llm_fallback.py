"""GLM free trên DAHL hay 429 cho mọi key: model demo phải tự chuyển (model, key) dự phòng."""
import openai
import pytest
from langchain_openai import ChatOpenAI
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.messages import AIMessage

from app.agentic_demo.llm import DemoChatOpenAI




def _rate_limit():
    import httpx

    req = httpx.Request("POST", "http://x")
    return openai.RateLimitError("busy", response=httpx.Response(429, request=req), body=None)


def _llm():
    llm = DemoChatOpenAI(model="glm", base_url="http://127.0.0.1:9/v1", api_key="k0", max_retries=0)
    llm.fallback_pairs = [("glm", "k1"), ("minimax", "k2")]
    return llm


def test_rate_limit_falls_back_to_next_model(monkeypatch):
    seen = []

    def fake(self, messages, stop=None, run_manager=None, **kw):
        seen.append(self.model_name)
        if self.model_name == "glm":
            raise _rate_limit()
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])

    monkeypatch.setattr(ChatOpenAI, "_generate", fake)
    assert _llm().invoke("hi").content == "ok"
    assert seen == ["glm", "glm", "minimax"]


def test_non_retryable_error_is_raised(monkeypatch):
    def fake(self, messages, stop=None, run_manager=None, **kw):
        raise ValueError("bad")

    monkeypatch.setattr(ChatOpenAI, "_generate", fake)
    with pytest.raises(ValueError):
        _llm().invoke("hi")


def test_timeout_skips_other_keys_of_same_model(monkeypatch):
    import httpx

    seen = []

    def fake(self, messages, stop=None, run_manager=None, **kw):
        seen.append(self.model_name)
        if self.model_name == "glm":
            raise openai.APITimeoutError(request=httpx.Request("POST", "http://x"))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])

    monkeypatch.setattr(ChatOpenAI, "_generate", fake)
    assert _llm().invoke("hi").content == "ok"
    assert seen == ["glm", "minimax"]
