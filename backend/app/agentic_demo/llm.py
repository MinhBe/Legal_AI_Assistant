"""Dùng ChatOpenAI cho Kaggle Unicorn → DAHL → Space, giữ usage riêng của provider."""
import os
import random
from functools import lru_cache
from typing import Literal

import httpx
from langchain_core.runnables import RunnableConfig, RunnableLambda
from langchain_openai import ChatOpenAI
from openai import APIConnectionError, APIStatusError, APITimeoutError
from pydantic import Field

from app.config import Settings
from app.llm.router import _usage, strip_think

from .llm_routing import KaggleFirstChat, safe_base_url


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


def _validated_url(value, *, space=False):
    return safe_base_url(value, require_v1=space)


_RETRYABLE = ("RateLimitError", "InternalServerError", "TimeoutError", "APIConnectionError")


def _names(exc):
    return (type(exc).__name__, type(exc.__cause__).__name__ if exc.__cause__ else "")


def _retryable(exc):
    # langchain_openai bọc lỗi SDK (OpenAIRateLimitError, OpenAITimeoutError…): xét tên và lỗi gốc.
    return any(n.endswith(r) for n in _names(exc) for r in _RETRYABLE)


def _timed_out(exc):
    return any(n.endswith("TimeoutError") for n in _names(exc))


class DemoChatOpenAI(ChatOpenAI):
    http_client: httpx.Client | None = Field(default_factory=lambda: httpx.Client(follow_redirects=False), exclude=True)
    http_async_client: httpx.AsyncClient | None = Field(
        default_factory=lambda: httpx.AsyncClient(follow_redirects=False), exclude=True)

    """GLM free trên DAHL hay báo 429 "concurrency capacity" cho mọi key cùng lúc: lỗi tạm thời
    thì thử lần lượt (model, key) dự phòng ngay trong model, để bind_tools/structured output
    vẫn dùng được (RunnableWithFallbacks không có bind_tools)."""

    fallback_pairs: list = Field(default_factory=list, exclude=True, repr=False)

    def _candidates(self, slow):
        # Model đã hết giờ chờ thì các key khác của nó cũng nghẽn: bỏ qua, sang model kế.
        yield self
        for model, key in self.fallback_pairs:
            if model in slow:
                continue
            yield DemoChatOpenAI(model=model, base_url=self.openai_api_base, api_key=key,
                                 timeout=self.request_timeout, temperature=self.temperature,
                                 max_tokens=self.max_tokens, max_retries=0,
                                 use_responses_api=False, extra_body=self.extra_body,
                                 http_client=self.http_client, http_async_client=self.http_async_client)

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
            message.response_metadata.update(self.metadata or {})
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


ModelChoice = Literal["base", "finetuned"]
LOCAL_MODELS = {"base": "qwen2.5:7b", "finetuned": "lawvn-v1a:latest"}


@lru_cache(maxsize=2)
def local_chat_model(choice: ModelChoice):
    return DemoChatOpenAI(model=LOCAL_MODELS[choice], api_key="ollama",
                          base_url=_validated_url(os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434/v1"),
                          timeout=120, temperature=0, max_tokens=1500, max_retries=0, use_responses_api=False)


def _space_model(required):
    url = os.getenv("DEMO_FALLBACK_LLM_URL", "").strip()
    model = os.getenv("DEMO_FALLBACK_LLM_MODEL", "").strip()
    key_env = os.getenv("DEMO_FALLBACK_LLM_KEY_ENV", "").strip()
    if not (url or model or key_env or required):
        return None
    if not url or not model:
        raise ValueError("Cần DEMO_FALLBACK_LLM_URL và DEMO_FALLBACK_LLM_MODEL cho tuyến Space.")
    key = os.getenv(key_env, "").strip()
    if not key:
        raise ValueError("DEMO_FALLBACK_LLM_KEY_ENV phải trỏ đến một biến secret đã đặt.")
    return DemoChatOpenAI(model=model, base_url=_validated_url(url, space=True), api_key=key, timeout=180,
                          temperature=0, max_tokens=384, max_retries=0, use_responses_api=False,
                          disable_streaming=True)


def _fallback_reason(exc):
    if isinstance(exc, APITimeoutError):
        return "timeout"
    if isinstance(exc, APIConnectionError):
        return "connection_error"
    if exc.status_code in {402, 429} or 500 <= exc.status_code < 600:
        return f"http_{exc.status_code}"
    return None


class RoutedChat(RunnableLambda):
    """Giữ callback của graph trên từng lần gọi thật, kể cả khi bind tool."""

    def __init__(self, primary, space):
        self.primary, self.space = primary, space
        super().__init__(self._invoke_route, afunc=self._ainvoke_route, name="demo_llm_route")

    def bind_tools(self, tools, **kwargs):
        primary = self.primary.bind_tools(tools, **kwargs) if self.primary is not None else None
        return RoutedChat(primary, self.space.bind_tools(tools, **kwargs))

    def _invoke_route(self, value, config: RunnableConfig):
        if self.primary is not None:
            try:
                return self.primary.invoke(value, config=config)
            except (APIConnectionError, APIStatusError) as exc:
                if not (reason := _fallback_reason(exc)):
                    raise
        else:
            reason = "fallback_only"
        metadata = {"llm_route": "hf_space_1p7b", "llm_fallback_reason": reason}
        message = self.space.with_config(metadata=metadata).invoke(value, config=config)
        message.response_metadata.update(metadata)
        return message

    async def _ainvoke_route(self, value, config: RunnableConfig):
        if self.primary is not None:
            try:
                return await self.primary.ainvoke(value, config=config)
            except (APIConnectionError, APIStatusError) as exc:
                if not (reason := _fallback_reason(exc)):
                    raise
        else:
            reason = "fallback_only"
        metadata = {"llm_route": "hf_space_1p7b", "llm_fallback_reason": reason}
        message = await self.space.with_config(metadata=metadata).ainvoke(value, config=config)
        message.response_metadata.update(metadata)
        return message


@lru_cache(maxsize=2)
def _unicorn_model(url, model, key):
    # Quick Tunnel không hỗ trợ SSE; timeout ngắn hơn Space để còn thời gian failover.
    return DemoChatOpenAI(model=model, base_url=url, api_key=key, timeout=45, temperature=0,
                          max_tokens=1500, max_retries=0, use_responses_api=False, disable_streaming=True,
                          metadata={"llm_route": "kaggle_unicorn"})


def chat_model(*, tool_calling=False):
    if os.getenv("DEMO_FALLBACK_ONLY", "").lower() == "true":
        return KaggleFirstChat(None, RoutedChat(None, _space_model(required=True)))
    override = os.getenv("DEMO_LLM_MODEL_OVERRIDE")
    if override and not tool_calling:
        for choice, tag in LOCAL_MODELS.items():
            if override in {choice, tag}:
                return local_chat_model(choice)
        raise ValueError("DEMO_LLM_MODEL_OVERRIDE phải là base, finetuned hoặc tag tương ứng.")
    config = _provider_settings()
    if os.getenv("DEMO_LLM_LOCAL_ONLY", "").lower() == "true":
        return DemoChatOpenAI(model=config.local_model, base_url=_validated_url(config.ollama_base_url),
                              api_key="ollama", timeout=config.local_timeout, temperature=0, max_tokens=1500,
                              max_retries=0, use_responses_api=False)
    route = config.cloud_route()
    space = _space_model(required=False)
    if route is None or getattr(route, "source", None) == "DEEPSEEK_API_KEY":
        return KaggleFirstChat(_unicorn_model, RoutedChat(None, space) if space is not None else None)
    primary = dahl_chat_model(config, route, tool_calling=tool_calling, non_streaming=space is not None)
    fallback = primary if space is None else RoutedChat(primary, space)
    return KaggleFirstChat(_unicorn_model, fallback)


def dahl_chat_model(config, route, *, model=None, tool_calling=False, non_streaming=False, retry=True):
    model = model or route.models[0]
    options = {"extra_body": {"reasoning_effort": route.reasoning_effort}} if route.reasoning_effort else {}
    if tool_calling and model.lower().startswith("deepseek"):
        # Thinking mode yêu cầu phát lại reasoning_content khi có tool; demo không lưu reasoning thô.
        options = {"extra_body": {"thinking": {"type": "disabled"}}}
    primary = DemoChatOpenAI(model=model, base_url=_validated_url(route.base_url), api_key=route.api_key,
                             timeout=config.cloud_llm_timeout, temperature=0, max_tokens=max(1500, route.min_tokens),
                             max_retries=0, use_responses_api=False, disable_streaming=non_streaming,
                             metadata={"llm_route": "dahl"}, **options)
    if not retry:
        return primary
    keys = list(dict.fromkeys(getattr(route, 'api_keys', None) or [route.api_key]))
    start = random.randrange(len(keys))
    primary.fallback_pairs = [(name, key) for name in route.models
                              for key in (keys[start:] + keys[:start])[:3] if (name, key) != (model, route.api_key)]
    if primary.fallback_pairs:
        primary.disable_streaming = True
    return primary
