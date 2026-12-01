"""Mở luồng quan sát đã rút gọn trên server demo local."""
# ruff: noqa: B008
import json
from functools import partial
from pathlib import Path
from typing import Literal

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse

from .api import ReviewBody, ThreadId, _principal, _run, developer, get_graphs
from .llm import ModelChoice
from .obs import trace_link

router = APIRouter(tags=["agent-runner"])
STATIC = Path(__file__).with_name("static")
Mode = Literal["chat", "draft"]


@router.get("/runner", include_in_schema=False)
def page():
    return FileResponse(STATIC / "runner.html", headers={"Referrer-Policy": "no-referrer"})


@router.get("/runner/{asset}", include_in_schema=False)
def asset_file(asset: Literal["runner.js", "runner-debug.js", "runner.css"]):
    return FileResponse(STATIC / asset)


@router.get("/api/demo/graph/{name}", dependencies=[Depends(developer)])
def graph_shape(name: Mode, demo=Depends(get_graphs)):
    graph = demo.chat_graph if name == "chat" else demo.draft_graph
    return graph.get_graph().to_json()


def _result(result):
    return {"type": "result", **result, "trace_url": trace_link(result["trace_id"])}


async def _sse(demo, options):
    send, receive = anyio.create_memory_object_stream(16)

    def produce():
        def emit(event):
            anyio.from_thread.run(send.send, event)

        try:
            with_events = demo.stream_events(**options, live=True)
            try:
                for row in with_events:
                    if "result" in row:
                        emit(_result(row["result"]))
                    elif "type" in row:
                        emit(row)
                    elif row.get("interrupted"):
                        emit({"type": "interrupt", "node": row["node"]})
            finally:
                with_events.close()
        except (anyio.BrokenResourceError, anyio.ClosedResourceError):
            pass
        except Exception:  # noqa: BLE001 - không xuất prompt hoặc lỗi nhà cung cấp.
            try:
                emit({"type": "error", "message": "Chưa thể xử lý yêu cầu demo."})
            except (anyio.BrokenResourceError, anyio.ClosedResourceError):
                pass
        finally:
            anyio.from_thread.run_sync(send.close)

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(partial(anyio.to_thread.run_sync, produce, abandon_on_cancel=True))
        with receive:
            async for row in receive:
                yield "data: " + json.dumps(row, ensure_ascii=False) + "\n\n"


@router.get("/api/demo/run/stream")
def run_stream(q: str = Query(..., min_length=1, max_length=6000), mode: Mode = "chat",
               thread_id: ThreadId | None = None, model: ModelChoice | None = None,
               user=Depends(developer), demo=Depends(get_graphs)):
    if model and mode != "chat":
        raise HTTPException(422, "Chỉ chọn mô hình cho graph Chat.")
    scope, role = _principal(user)
    options = {"question": q, "thread_id": thread_id, "scope": scope, "role": role, "draft": mode == "draft"}
    if model:
        options["model"] = model
    return StreamingResponse(_sse(demo, options), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


def _history(demo, scope, thread_id):
    config = demo.thread_config(scope, thread_id)
    for graph in (demo.chat_graph, demo.draft_graph):
        snapshots = list(graph.get_state_history(config, limit=51))
        if snapshots:
            break
    rows = []
    for index, row in enumerate(snapshots[:50]):
        parent = snapshots[index + 1] if index + 1 < len(snapshots) else None
        old = parent.values if parent else {}
        keys = sorted(key for key in old.keys() | row.values.keys()
                      if key not in old or key not in row.values or old[key] != row.values[key])
        metadata = row.metadata or {}
        interrupted = [task.name for task in row.tasks if task.interrupts]
        completed = parent.next if parent else ()
        rows.append({"checkpoint_id": row.config["configurable"]["checkpoint_id"],
                     "node": ", ".join(interrupted or completed) or metadata.get("source"),
                     "step": metadata.get("step"), "changed_keys": keys, "next": list(row.next),
                     "interrupted": bool(interrupted)})
    return rows


@router.get("/api/demo/run/{thread_id}/history")
def history(thread_id: ThreadId, user=Depends(developer), demo=Depends(get_graphs)):
    rows = _run(_history, demo, _principal(user)[0], thread_id)
    if not rows:
        raise HTTPException(404, "Không tìm thấy phiên demo.")
    return {"checkpoints": rows}


@router.post("/api/demo/run/{thread_id}/resume")
def resume(thread_id: ThreadId, body: ReviewBody, user=Depends(developer), demo=Depends(get_graphs)):
    # Chỉ router local: developer mô phỏng bước luật sư, không đổi ACL của API thật.
    result = _run(demo.resume_draft, thread_id, body.approved, body.markdown, *_principal(user))
    if result["status"] == "no_pending_review":
        raise HTTPException(404, "Không tìm thấy bản nháp chờ duyệt.")
    return _result(result)
