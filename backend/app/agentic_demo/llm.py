"""Dùng client OpenAI-compatible sẵn có, giữ nguyên usage provider báo về."""
from functools import lru_cache
from types import SimpleNamespace

from app.config import Settings
from app.llm.router import _usage, get_router, strip_think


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


def route_llm(messages, _task):
    config = _provider_settings()
    route = config.cloud_route()
    if route is None:
        base, key, model, timeout = config.ollama_base_url, "ollama", config.local_model, config.local_timeout
    else:
        base, key, model, timeout = route.base_url, route.api_key, route.models[0], config.cloud_llm_timeout
    options = {"extra_body": {"reasoning_effort": route.reasoning_effort}} if route and route.reasoning_effort else {}
    with get_router()._openai_client(base, key, timeout) as client:
        response = client.chat.completions.create(model=model, messages=messages, temperature=0,
                                                  max_tokens=max(1500, route.min_tokens if route else 0), **options)
    return SimpleNamespace(text=strip_think(response.choices[0].message.content or ""),
                           usage=provider_usage(response))
