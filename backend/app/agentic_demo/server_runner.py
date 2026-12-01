"""Proxy chỉ dành cho developer trên server demo local; không phát debug thô."""
# ruff: noqa: B008
import json
from datetime import datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from .api import ChatBody, ReviewBody, ThreadId, _principal, developer
from .guard import sanitize
from .obs import trace_link

router = APIRouter(prefix="/api/demo/server", dependencies=[Depends(developer)], tags=["agent-runner-server"])
Mode = Literal["chat", "draft"]
MODES = ["updates", "messages-tuple", "debug"]
NODES = {"guard", "cache_lookup", "retrieve", "answer", "cache_write", "agent", "tools", "self_check", "review"}
HEADERS = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}


async def sdk():
    try:
        from langgraph_sdk.client import LangGraphClient
    except ImportError:
        raise HTTPException(503, "Chưa có LangGraph SDK.") from None
    # Không nhận URL/token từ client hoặc từ proxy môi trường.
    async with LangGraphClient(httpx.AsyncClient(base_url="http://127.0.0.1:2024", trust_env=False,
                                               timeout=httpx.Timeout(180, connect=2))) as client:
        yield client


async def _call(method, *args, **kwargs):
    try:
        return await method(*args, **kwargs)
    except (httpx.ConnectError, httpx.ConnectTimeout):
        raise HTTPException(503, "Không kết nối được LangGraph Server local.") from None
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(404, "Không tìm thấy phiên hoặc graph demo.") from None
        raise HTTPException(502, "LangGraph Server chưa xử lý được yêu cầu.") from None
    except httpx.HTTPError:
        raise HTTPException(502, "Không đọc được phản hồi LangGraph Server.") from None


def _owner(user):
    return sha256(_principal(user)[0].encode()).hexdigest()


async def _assistant(client, mode):
    rows = await _call(client.assistants.search, graph_id=mode, limit=10)
    for row in rows:
        if row["graph_id"] == mode:
            return row["assistant_id"]
    raise HTTPException(502, "LangGraph Server chưa đăng ký graph demo.")


async def _owned(client, thread_id, user, mode=None):
    thread = str(UUID(thread_id))
    info = await _call(client.threads.get, thread)
    meta = info.get("metadata") or {}
    kind = meta.get("lawvn_runner_graph")
    if (meta.get("lawvn_runner_owner") != _owner(user) or kind not in {"chat", "draft"}
            or (mode and mode != kind)):
        raise HTTPException(404, "Không tìm thấy phiên demo.")
    return thread, kind


@router.get("/graph/{mode}")
async def graph_shape(mode: Mode, client=Depends(sdk)):
    assistant = await _assistant(client, mode)
    return await _call(client.assistants.get_graph, assistant)


def _event_rows(part):
    event, data = part.event, part.data
    if event == "debug" and data.get("type") in {"task", "task_result"}:
        node = data.get("payload", {}).get("name")
        if node in NODES:
            yield {"type": "node_start" if data["type"] == "task" else "node_end", "node": node,
                   "at": data.get("timestamp")}
    elif event in {"messages", "messages-tuple"} and isinstance(data, list) and len(data) == 2:
        node = data[1].get("langgraph_node")
        if node in {"answer", "agent"}:
            yield {"type": "llm_token", "node": node, "chunks": 1}
    elif event == "updates":
        if data.get("__interrupt__"):
            yield {"type": "interrupt", "node": "review"}
        if update := data.get("guard"):
            summary = update.get("guard_data", {})
            yield {"type": "guard", "node": "guard", "action": summary.get("action"),
                   "used_history": bool(update.get("contextual"))}
        if "cache_lookup" in data:
            hit = (data["cache_lookup"] or {}).get("result")
            yield {"type": "cache", "node": "cache_lookup", "cache": "hit" if hit else "miss"}
        if update := data.get("retrieve"):
            yield {"type": "retriever", "node": "retrieve", "hits": [
                {key: hit[key] for key in ("chunk_id", "provision_ref")} for hit in update.get("hits", [])]}


async def _state_result(client, thread, mode):
    state = await _call(client.threads.get_state, thread)
    values = state["values"]
    result = {key: value for key, value in values["result"].items()
              if key in {"status", "answer", "markdown", "citations", "basis", "notice"}}
    if mode == "draft" and result["status"] == "blocked":
        result = {"status": "blocked", "markdown": result["answer"], "basis": []}
    trace_id = values.get("trace_id")
    return {"type": "result", **result, "thread_id": UUID(thread).hex, "trace_id": trace_id,
            "trace_url": await run_in_threadpool(trace_link, trace_id) if trace_id else None}


async def _run(client, thread, assistant, **kwargs):
    async for part in client.runs.stream(thread, assistant, stream_mode=MODES, multitask_strategy="reject", **kwargs):
        if part.event == "error":
            raise RuntimeError("LangGraph run failed")
        for row in _event_rows(part):
            yield row


async def _sse(client, thread, mode, assistant, payload):
    def pack(row):
        return "data: " + json.dumps(row, ensure_ascii=False) + "\n\n"

    starts = {}
    try:
        async for row in _run(client, thread, assistant, input=payload):
            if row["type"] in {"node_start", "node_end"}:
                stamp = datetime.fromisoformat(row.pop("at"))
                node = row["node"]
                if row["type"] == "node_start":
                    starts[node] = stamp
                else:
                    row["elapsed_ms"] = round((stamp - starts.pop(node, stamp)).total_seconds() * 1000, 3)
            yield pack(row)
        yield pack(await _state_result(client, thread, mode))
    except Exception:  # noqa: BLE001 - không xuất dữ liệu debug, input hoặc lỗi nhà cung cấp.
        yield pack({"type": "error", "message": "LangGraph Server chưa xử lý được yêu cầu demo."})


@router.post("/run/stream")
async def run_stream(body: ChatBody, mode: Mode = "chat", user=Depends(developer), client=Depends(sdk)):
    if body.model and mode != "chat":
        raise HTTPException(422, "Chỉ chọn mô hình cho graph Chat.")
    assistant = await _assistant(client, mode)
    owner = _owner(user)
    if mode == "chat" and body.thread_id:
        thread, _ = await _owned(client, body.thread_id, user, mode)
    else:
        created = await _call(client.threads.create, metadata={"lawvn_runner_owner": owner, "lawvn_runner_graph": mode})
        thread = created["thread_id"]
    payload = {"messages": [{"role": "user", "content": sanitize(body.question)}],
               "model": body.model, "runner_scope": owner}
    return StreamingResponse(_sse(client, thread, mode, assistant, payload), media_type="text/event-stream",
                             headers=HEADERS)


@router.get("/run/{thread_id}/history")
async def history(thread_id: ThreadId, user=Depends(developer), client=Depends(sdk)):
    thread, _ = await _owned(client, thread_id, user)
    snapshots = await _call(client.threads.get_history, thread, limit=51)
    rows = []
    for index, row in enumerate(snapshots[:50]):
        parent = snapshots[index + 1] if index + 1 < len(snapshots) else None
        old = parent["values"] if parent else {}
        values, meta = row["values"], row.get("metadata") or {}
        interrupted = [task["name"] for task in row.get("tasks", []) if task.get("interrupts")]
        rows.append({"checkpoint_id": row["checkpoint"]["checkpoint_id"],
                     "node": ", ".join(interrupted or (parent["next"] if parent else [])) or meta.get("source"),
                     "step": meta.get("step"), "changed_keys": sorted(key for key in old.keys() | values.keys()
                               if key not in old or key not in values or old[key] != values[key]),
                     "next": list(row["next"]), "interrupted": bool(interrupted)})
    return {"checkpoints": rows}


@router.post("/run/{thread_id}/resume")
async def resume(thread_id: ThreadId, body: ReviewBody, user=Depends(developer), client=Depends(sdk)):
    from langgraph_sdk.schema import Command

    thread, mode = await _owned(client, thread_id, user, "draft")
    state = await _call(client.threads.get_state, thread)
    if not any(task["name"] == "review" and task.get("interrupts") for task in state.get("tasks", [])):
        raise HTTPException(404, "Không tìm thấy bản nháp chờ duyệt.")
    assistant = await _assistant(client, mode)
    decision = {"approved": body.approved, "markdown": sanitize(body.markdown) if body.markdown is not None else None}
    try:
        async for _ in _run(client, thread, assistant, command=Command(resume=decision), strict_resume=True):
            pass
        return await _state_result(client, thread, mode)
    except Exception:  # noqa: BLE001 - không xuất lỗi server/provider.
        raise HTTPException(502, "LangGraph Server chưa xử lý được bước duyệt.") from None
