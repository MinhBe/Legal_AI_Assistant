"""Dùng ChatOpenAI với tuyến hiện có, giữ cả cache usage riêng của provider."""
import os
from functools import lru_cache

from langchain_openai import ChatOpenAI

from app.config import Settings
from app.llm.router import _usage, strip_think


def _first_reported(*values):
    return next((value for value in values if type(value) is int and value >= 0), None)


def provider_usage(response):
    u = getattr(response, "usage", None)
    details = getattr(u, "prompt_tokens_details", None)
    tin, tout, reasoning = _usage(response)
    return {
        "input_tokens": tin, "output_tokens": tout, "reasoning_tokens": reasoning,
        "cache_read_tokens": _first_reported(getattr(details, "cached_tokens", None),
                                             getattr(u, "prompt_cache_hit_tokens", None),
                                             getattr(u, "cache_read_tokens", None)),
        "cache_write_tokens": _first_reported(getattr(details, "cache_write_tokens", None),
                                              getattr(u, "cache_write_tokens", None)),
    }


@lru_cache(maxsize=1)
def _provider_settings():
    # Demo dùng gateway DAHL; máy local đặt key ở DAHL_API_KEY nên lấy tên biến đó khi chưa cấu hình.
    extra = {}
    if not os.getenv("CLOUD_LLM_API_KEY_ENV") and os.getenv("DAHL_API_KEY"):
        extra["cloud_llm_api_key_env"] = "DAHL_API_KEY"
    # Thư mục nhiều key DAHL (router xoay vòng có sẵn của app); không chép key vào repo.
    return Settings(_env_file=None, cloud_llm_keys_dir=os.getenv("DEMO_LLM_KEYS_DIR", ""), **extra)


def _reject_paid_deepseek(route):
    """Minh không dùng DeepSeek API trả phí: chặn tuyến DeepSeek trực tiếp (fallback cũ của
    cloud_route khi thiếu key DAHL). Model DeepSeek qua gateway DAHL vẫn được."""
    from urllib.parse import urlsplit

    host = (urlsplit(route.base_url).hostname or "").lower()
    if host.endswith("deepseek.com") and os.getenv("DEMO_ALLOW_DEEPSEEK", "").lower() != "true":
        raise RuntimeError("Tuyến DeepSeek trả phí bị tắt cho demo; đặt DAHL_API_KEY hoặc DEMO_LLM_LOCAL_ONLY=true.")


_RETRYABLE = ("RateLimitError", "InternalServerError", "TimeoutError", "APIConnectionError")


def _names(exc):
    return (type(exc).__name__, type(exc.__cause__).__name__ if exc.__cause__ else "")


def _retryable(exc):
    # langchain_openai bọc lỗi SDK (OpenAIRateLimitError, OpenAITimeoutError…): xét tên và lỗi gốc.
    return any(n.endswith(r) for n in _names(exc) for r in _RETRYABLE)


def _timed_out(exc):
    return any(n.endswith("TimeoutError") for n in _names(exc))


class DemoChatOpenAI(ChatOpenAI):
    """GLM free trên DAHL hay báo 429 "concurrency capacity" cho mọi key cùng lúc: lỗi tạm thời
    thì thử lần lượt (model, key) dự phòng ngay trong model, để bind_tools/structured output
    vẫn dùng được (RunnableWithFallbacks không có bind_tools)."""

    fallback_pairs: list = []

    def _candidates(self, slow):
        # Model đã hết giờ chờ thì các key khác của nó cũng nghẽn: bỏ qua, sang model kế.
        yield self
        for model, key in self.fallback_pairs:
            if model in slow:
                continue
            yield DemoChatOpenAI(model=model, base_url=self.openai_api_base, api_key=key,
                                 timeout=self.request_timeout, temperature=self.temperature,
                                 max_tokens=self.max_tokens, max_retries=0,
                                 use_responses_api=False, extra_body=self.extra_body)

    def _failed(self, exc, llm, slow):
        if not _retryable(exc):
            raise exc
        if _timed_out(exc):
            slow.add(llm.model_name)
        return exc

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        last, slow = None, set()
        for llm in self._candidates(slow):
            try:
                return ChatOpenAI._generate(llm, messages, stop=stop, run_manager=run_manager, **kwargs)
            except Exception as exc:  # noqa: BLE001
                last = self._failed(exc, llm, slow)
        raise last

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        last, slow = None, set()
        for llm in self._candidates(slow):
            try:
                return await ChatOpenAI._agenerate(llm, messages, stop=stop, run_manager=run_manager, **kwargs)
            except Exception as exc:  # noqa: BLE001
                last = self._failed(exc, llm, slow)
        raise last

    def _create_chat_result(self, response, generation_info=None):
        result = super()._create_chat_result(response, generation_info)
        if not isinstance(response, dict):
            usage = provider_usage(response)
        else:
            from types import SimpleNamespace

            raw = dict(response.get("usage") or {})
            for key in ("prompt_tokens_details", "completion_tokens_details"):
                if isinstance(raw.get(key), dict):
                    raw[key] = SimpleNamespace(**raw[key])
            usage = provider_usage(SimpleNamespace(usage=SimpleNamespace(**raw)))
        for generation in result.generations:
            message = generation.message
            message.response_metadata["demo_usage"] = usage
            if isinstance(message.content, str):
                message.content = strip_think(message.content)
        return result


def message_usage(message):
    from .tracing import USAGE_KEYS

    raw = message.response_metadata.get("demo_usage", {})
    meta = message.usage_metadata or {}
    standard = {"input_tokens": meta.get("input_tokens"), "output_tokens": meta.get("output_tokens"),
                "reasoning_tokens": meta.get("output_token_details", {}).get("reasoning"),
                "cache_read_tokens": meta.get("input_token_details", {}).get("cache_read"),
                "cache_write_tokens": meta.get("input_token_details", {}).get("cache_creation")}
    return {key: _first_reported(raw.get(key), standard.get(key)) for key in USAGE_KEYS}


def chat_model(*, tool_calling=False):
    config = _provider_settings()
    local_only = os.getenv("DEMO_LLM_LOCAL_ONLY", "").lower() == "true"
    route = None if local_only else config.cloud_route()
    if route is None:
        base, key, model, timeout = config.ollama_base_url, "ollama", config.local_model, config.local_timeout
    else:
        _reject_paid_deepseek(route)
        base, key, model, timeout = route.base_url, route.api_key, route.models[0], config.cloud_llm_timeout
    options = {"extra_body": {"reasoning_effort": route.reasoning_effort}} if route and route.reasoning_effort else {}
    if tool_calling and route and model.lower().startswith("deepseek"):
        # Thinking mode yêu cầu phát lại reasoning_content khi có tool; demo không lưu reasoning thô.
        options = {"extra_body": {"thinking": {"type": "disabled"}}}
    llm = DemoChatOpenAI(model=model, base_url=base, api_key=key, timeout=timeout, temperature=0,
                         max_tokens=max(1500, route.min_tokens if route else 0), max_retries=0,
                         use_responses_api=False, **options)
    if route is not None:
        # Mỗi model thử tối đa 3 key, điểm bắt đầu ngẫu nhiên để không dồn vào một key.
        import random

        keys = list(getattr(route, "api_keys", None) or [key])
        start = random.randrange(len(keys))
        llm.fallback_pairs = [(m, keys[(start + i) % len(keys)])
                              for m in route.models for i in range(min(len(keys), 3))]
    return llm
