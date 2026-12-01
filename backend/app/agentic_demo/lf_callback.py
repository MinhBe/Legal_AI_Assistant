"""Nối callback SDK v2 với langchain-core, không cần gói LangChain đời cũ."""
import _imp
import sys
from functools import cache
from importlib.util import find_spec
from types import ModuleType


@cache
def callback_class():
    # SDK 2.60 nhập ba alias LangChain 0.x, nhưng chỉ dùng các kiểu từ core.
    # Chỉ thêm alias trong lúc import SDK; không giữ namespace giả trong ứng dụng.
    if find_spec("langchain") is not None:
        try:
            from langfuse.callback import CallbackHandler

            return CallbackHandler
        except ModuleNotFoundError:
            pass

    from langchain_core import agents, callbacks, documents

    aliases = {
        "langchain": ModuleType("langchain"),
        "langchain.callbacks": callbacks,
        "langchain.callbacks.base": callbacks,
        "langchain.schema": ModuleType("langchain.schema"),
        "langchain.schema.agent": agents,
        "langchain.schema.document": documents,
    }
    _imp.acquire_lock()
    saved = {key: sys.modules.get(key) for key in aliases}
    try:
        sys.modules.update(aliases)
        from langfuse.callback import CallbackHandler

        return CallbackHandler
    finally:
        for key, original in saved.items():
            if original is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = original
        _imp.release_lock()
