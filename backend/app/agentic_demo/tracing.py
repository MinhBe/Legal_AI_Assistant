"""Ghi bằng chứng từng node mà không lưu câu hỏi, prompt hoặc phản hồi thô."""
from __future__ import annotations

import json
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from langchain_core.messages import AIMessageChunk
from langgraph.errors import GraphInterrupt

_ID = re.compile(r"[0-9a-f]{32}")
USAGE_KEYS = ("input_tokens", "output_tokens", "reasoning_tokens", "cache_read_tokens", "cache_write_tokens")


_llm_routes = ContextVar('demo_llm_routes', default=None)


def record_llm_route(metadata):
    if (routes := _llm_routes.get()) is not None:
        routes.append({key: metadata[key] for key in ('llm_route', 'llm_route_reason', 'model_name') if key in metadata})


def token_usage():
    return dict.fromkeys(USAGE_KEYS)


def graph_stream(graph, data, config, trace, live, *, incoming=None):
    modes = ["values", "updates", "custom", "messages"] if live else ["values", "updates"]
    for mode, update in graph.stream(data, config, context={"trace": trace, "incoming": incoming}, stream_mode=modes):
        if mode in {"values", "custom"}:
            yield mode, update
        elif mode == "messages":
            message, metadata = update
            if isinstance(message, AIMessageChunk) and (message.content or message.tool_call_chunks):
                # PII có thể vắt qua nhiều mảnh, nên không gửi nội dung từng mảnh.
                yield mode, {"type": "llm_token", "node": metadata.get("langgraph_node"), "chunks": 1}
        elif mode == "updates":
            for node, value in update.items():
                if node == "__interrupt__":
                    yield "interrupt", value[0].value
                else:
                    yield mode, {"node": node}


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
        self.remote = None
        self.started = datetime.now(UTC)
        self.row = {"trace_id": self.id, "kind": kind, "started_at": self.started.isoformat(), "spans": []}

    def wrap(self, name, node, emit=None):
        def run(state):
            start, tic = datetime.now(UTC), perf_counter()
            if emit:
                emit({"type": "node_start", "node": name, "at": start.isoformat()})
            request = {"question_chars": len(state.get("masked", "")),
                       "compact_tokens_estimated": state.get("guard_data", {}).get("tokens_after"),
                       "hit_count": len(state.get("hits", ()))}
            summary = {}
            if name == 'guard' and self.row['kind'] == 'chat' and state.get('question_key'):
                self.row['question_key'] = state['question_key']
            routes = []
            route_context = _llm_routes.set(routes)
            try:
                output, summary = node(state)
                return output
            except GraphInterrupt:
                summary = {"status": "pending_review"}
                raise
            except Exception as exc:
                summary = {"error_type": type(exc).__name__}
                raise
            finally:
                _llm_routes.reset(route_context)
                if routes:
                    summary = {**summary, **routes[-1]}
                end = datetime.now(UTC).isoformat()
                elapsed = round((perf_counter() - tic) * 1000, 3)
                self.row["spans"].append({"node": name, "input": request, "output": summary,
                                         "started_at": start.isoformat(), "ended_at": end, "elapsed_ms": elapsed})
                if name in {"asr", "ocr"} and self.remote is not None:
                    try:
                        self.remote.span(name=name, start_time=start, end_time=datetime.fromisoformat(end),
                                         metadata=summary)
                    except Exception:  # noqa: BLE001 - JSON local vẫn là nguồn dự phòng.
                        pass
                if emit:
                    if name == "guard" and "action" in summary:
                        emit({"type": "guard", "node": name, **summary})
                    if "cache" in summary:
                        emit({"type": "cache", "node": name, **summary})
                    if name == "retrieve" and "hits" in summary:
                        emit({"type": "retriever", "node": name, **summary})
                    emit({"type": "node_end", "node": name, "at": end, "elapsed_ms": elapsed,
                          "status": summary.get("status"), "usage": summary.get("usage")})
        return run

    def finish(self, status, remote=None):
        self.row["status"] = status
        self.store.write(self.row)
        if remote is not None:
            try:
                remote.update(metadata={"status": status, "nodes": [
                    {"node": s["node"], "elapsed_ms": s["elapsed_ms"],
                     **{k: v for k, v in s["output"].items() if k != "transcript_masked"}}
                    for s in self.row["spans"]]})
            except Exception:  # noqa: BLE001 - JSON local đã lưu, Langfuse là best effort.
                return
