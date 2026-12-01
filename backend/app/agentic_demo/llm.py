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
    return Settings(_env_file=None, cloud_llm_keys_dir="")


class DemoChatOpenAI(ChatOpenAI):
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
        base, key, model, timeout = route.base_url, route.api_key, route.models[0], config.cloud_llm_timeout
    options = {"extra_body": {"reasoning_effort": route.reasoning_effort}} if route and route.reasoning_effort else {}
    if tool_calling and route and model.lower().startswith("deepseek"):
        # Thinking mode yêu cầu phát lại reasoning_content khi có tool; demo không lưu reasoning thô.
        options = {"extra_body": {"thinking": {"type": "disabled"}}}
    return DemoChatOpenAI(model=model, base_url=base, api_key=key, timeout=timeout, temperature=0,
                          max_tokens=max(1500, route.min_tokens if route else 0), max_retries=0,
                          use_responses_api=False, **options)
