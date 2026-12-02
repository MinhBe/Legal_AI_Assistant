"""Giữ trace Langfuse gốc nhưng không xuất payload hoặc lỗi thô."""
import os
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit

from app.config import Settings

_ROOT = Path(__file__).resolve().parents[3]
KEYS = _ROOT / "data/demo/langfuse_local.keys"


def hide_payload(*, data):
    return "[payload không lưu]" if data is not None else None


def demo_settings():
    # Đọc qua cấu hình; chỉ dùng file demo khi được bật tường minh.
    key_file = KEYS if os.getenv("DEMO_LANGFUSE_LOCAL", "").lower() == "true" else None
    return Settings(_env_file=key_file)


@cache
def demo_client():
    try:
        config = demo_settings()
        url = urlsplit(config.langfuse_host)
        if (not config.langfuse_enabled or not config.langfuse_public_key or not config.langfuse_secret_key
                or url.hostname not in {"127.0.0.1", "localhost", "langfuse", "::1"} or url.username):
            return None
        from langfuse import Langfuse

        return Langfuse(public_key=config.langfuse_public_key, secret_key=config.langfuse_secret_key,
                        host=config.langfuse_host, mask=hide_payload, timeout=3)
    except Exception:  # noqa: BLE001 - cấu hình quan sát không được chặn graph.
        return None


def _handler(remote):
    from langgraph.errors import GraphBubbleUp

    from .lf_callback import callback_class

    CallbackHandler = callback_class()

    def scrub(callback):
        def call(self, error, **kwargs):
            safe = error if isinstance(error, GraphBubbleUp) else RuntimeError(type(error).__name__)
            return callback(self, safe, **kwargs)
        return call

    class PrivateHandler(CallbackHandler):
        on_chain_error = scrub(CallbackHandler.on_chain_error)
        on_llm_error = scrub(CallbackHandler.on_llm_error)
        on_retriever_error = scrub(CallbackHandler.on_retriever_error)
        on_tool_error = scrub(CallbackHandler.on_tool_error)

    return PrivateHandler(stateful_client=remote, mask=hide_payload)


def remote_run(trace_id, kind, thread_id, role, *, variant=None):
    try:
        client = demo_client()
        if client is not None:
            variant = variant or os.getenv("DEMO_VARIANT")
            trace = client.trace(id=trace_id, name=kind, session_id=thread_id, user_id=role,
                                 tags=[f"variant={variant}"] if variant else [])
            return trace, [_handler(trace)]
    except Exception:  # noqa: BLE001 - vẫn chạy với trace JSON.
        return None, []
    return None, []


def trace_link(trace_id):
    client = demo_client()
    if client is not None:
        try:
            project = client.client.projects.get().data[0].id
            return f"{client.base_url}/project/{project}/traces/{trace_id}"
        except Exception:  # noqa: BLE001 - CLI sẽ in đường dẫn JSON local.
            return None
