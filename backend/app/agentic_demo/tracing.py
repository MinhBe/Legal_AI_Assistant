"""Ghi bằng chứng từng node mà không lưu câu hỏi, prompt hoặc phản hồi thô."""
from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from langchain_core.callbacks import BaseCallbackHandler

_ID = re.compile(r"[0-9a-f]{32}")
_USAGE_KEYS = ("input_tokens", "output_tokens", "reasoning_tokens", "cache_read_tokens", "cache_write_tokens")


def token_usage(result=None):
    usage = getattr(result, "usage", None) or {}
    return {key: usage.get(key) for key in _USAGE_KEYS}


class TraceStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def write(self, row):
        self.path.mkdir(parents=True, exist_ok=True)
        temp = self.path / f"{row['trace_id']}.tmp"
        temp.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(temp.with_suffix(".json"))

    def get(self, trace_id):
        if not _ID.fullmatch(trace_id):
            return None
        try:
            return json.loads((self.path / f"{trace_id}.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None

    def list(self, limit):
        files = sorted((f for f in self.path.glob("*.json") if _ID.fullmatch(f.stem)),
                       key=lambda f: (f.stat().st_mtime_ns, f.name), reverse=True)
        return [{k: row[k] for k in ("trace_id", "kind", "started_at", "status")}
                for f in files[:limit] if (row := self.get(f.stem)) is not None]


class Trace:
    def __init__(self, store, kind):
        self.store = store
        self.id = uuid4().hex
        self.started = datetime.now(UTC)
        self.row = {"trace_id": self.id, "kind": kind, "started_at": self.started.isoformat(), "spans": []}
        self.prompt_timing = _PromptTiming()

    def remote_trace(self):
        # Dùng client SDK v2 sẵn có, chỉ sau khi đã lưu local.
        try:
            if os.getenv("LANGFUSE_ENABLED", "").lower() == "true":
                from app.obs import lf

                client = lf._client()
                if client is None:
                    return
                remote = client.trace(id=self.id, name=self.row["kind"],
                                      metadata={"status": self.row["status"]})
                for span in self.row["spans"]:
                    remote.span(name=span["node"], input=span["input"], output=span["output"],
                                start_time=datetime.fromisoformat(span["started_at"]),
                                end_time=datetime.fromisoformat(span["ended_at"]))
                for start, end in self.prompt_timing.times:
                    prompt_span = remote.span(name="chat_prompt_template", start_time=start)
                    prompt_span.end(end_time=end)
        except Exception:
            pass  # local là bản ghi bắt buộc; gửi từ xa best effort

    def prompt_config(self):
        return {"callbacks": [self.prompt_timing]}

    def wrap(self, name, node):
        def run(state):
            start, tic = datetime.now(UTC), perf_counter()
            request = {"question_chars": len(state.get("question", "")),
                       "compact_tokens_estimated": getattr(state.get("guard_result"), "tokens_after", None),
                       "hit_count": len(state.get("hits", ()))}
            summary = {}
            try:
                output, summary = node(state)
                return output
            except Exception as exc:
                summary = {"error_type": type(exc).__name__}
                raise
            finally:
                self.row["spans"].append({"node": name, "input": request, "output": summary,
                                         "started_at": start.isoformat(), "ended_at": datetime.now(UTC).isoformat(),
                                         "elapsed_ms": round((perf_counter() - tic) * 1000, 3)})
        return run

    def finish(self, status):
        self.row["status"] = status
        self.store.write(self.row)
        self.remote_trace()


class _PromptTiming(BaseCallbackHandler):
    """Thu thời điểm LangChain tại chỗ, không thu payload."""

    def __init__(self):
        self.started = {}
        self.times = []

    def on_chain_start(self, serialized, inputs, *, run_id, **kwargs):
        self.started[run_id] = datetime.now(UTC)

    def on_chain_end(self, outputs, *, run_id, **kwargs):
        start = self.started.pop(run_id, None)
        if start is not None:
            self.times.append((start, datetime.now(UTC)))

    on_chain_error = on_chain_end
