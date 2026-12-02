"""Mở demo nội bộ bằng vai trò đã ký; không tin header tự khai vai trò."""
# ruff: noqa: B008  # FastAPI dùng Depends ở tham số để khai báo dependency.
from __future__ import annotations

import os
from functools import cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, StringConstraints

from app.auth.deps import current_user

from .debug_data import case_for
from .diagnostics import Label, diagnose
from .feedback import FeedbackStore, dataset_links, ensure_dataset, sync_event
from .llm import ModelChoice
from .obs import demo_client, trace_link
from .upload_request import MULTIPART_SCHEMA

router = APIRouter(prefix="/api/demo", tags=["agentic-demo"])


def _require(*roles):
    def dependency(user: dict = Depends(current_user)):
        role = {"dev": "developer"}.get(user["role"], user["role"])
        if os.getenv("DEMO_MODE", "").lower() != "true" or not user.get("username") or role not in roles:
            raise HTTPException(403, "Không có quyền truy cập chức năng demo này.")
        return user
    return dependency


chat_user = _require("developer", "admin", "lawyer", "user")
developer = _require("developer")
lawyer = _require("lawyer")


def get_graphs():
    from .runtime import graphs

    try:
        return graphs()
    except Exception:  # noqa: BLE001 - không gửi chi tiết lỗi ra client.
        raise HTTPException(503, "Kho demo chưa sẵn sàng.") from None


def get_kg():
    from .runtime import knowledge_graph

    try:
        return knowledge_graph()
    except Exception:  # noqa: BLE001 - biên API.
        raise HTTPException(503, "Đồ thị tri thức demo chưa sẵn sàng.") from None


ThreadId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class RequestBody(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]


class ChatBody(RequestBody):
    thread_id: ThreadId | None = None
    model: ModelChoice | None = None


class FeedbackBody(BaseModel):
    trace_id: ThreadId
    label: Label
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    replay_question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)] | None = None


class ReviewBody(BaseModel):
    approved: bool
    markdown: Annotated[str, StringConstraints(max_length=16000)] | None = None


def _principal(user):
    role = {"dev": "developer"}.get(user["role"], user["role"])
    return f"{role}:{user['username']}", role


def _run(call, *args):
    try:
        return call(*args)
    except Exception:  # noqa: BLE001 - biên API.
        raise HTTPException(503, "Chưa thể xử lý yêu cầu demo.") from None


@router.post("/chat")
def chat(body: ChatBody, model: ModelChoice | None = None, user=Depends(chat_user), demo=Depends(get_graphs)):
    scope, role = _principal(user)
    if (model or body.model) and role != "developer":
        raise HTTPException(403, "Chỉ developer được chọn mô hình demo.")
    if model and body.model and model != body.model:
        raise HTTPException(422, "Model trong query và body không khớp.")
    choice = model or body.model
    args = (body.question, scope, body.thread_id, role)
    return _run(demo.chat, *args, choice) if choice else _run(demo.chat, *args)


async def _media_chat(request, user, demo, kind):
    from app.upload.extract import TooLarge, UnsupportedFile

    from .ingest import EmptyInputError, Incoming
    from .media import AUDIO_LIMIT, FILE_LIMIT, AudioInputError, MediaTypeError, audio_type, document_type
    from .speech import AsrBusy
    from .upload_request import read_upload

    data, claimed, thread = await read_upload(request, AUDIO_LIMIT if kind == "audio" else FILE_LIMIT)
    try:
        check = audio_type if kind == "audio" else document_type
        _, mime = await run_in_threadpool(check, data, claimed)
        scope, role = _principal(user)
        return await run_in_threadpool(demo.chat, Incoming(kind, data, mime), scope, thread, role)
    except AsrBusy:
        raise HTTPException(409, "ASR đang bận.") from None
    except TooLarge:
        raise HTTPException(413, "Tệp vượt giới hạn xử lý.") from None
    except (MediaTypeError, UnsupportedFile):
        raise HTTPException(415, "Định dạng hoặc MIME tệp không hợp lệ.") from None
    except (AudioInputError, EmptyInputError) as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception:  # noqa: BLE001 - không gửi chi tiết engine hay nội dung lên client.
        raise HTTPException(503, "Chưa thể xử lý yêu cầu demo.") from None


@router.post("/chat/audio", openapi_extra=MULTIPART_SCHEMA)
async def chat_audio(request: Request, user=Depends(chat_user), demo=Depends(get_graphs)):
    return await _media_chat(request, user, demo, "audio")


@router.post("/chat/file", openapi_extra=MULTIPART_SCHEMA)
async def chat_file(request: Request, user=Depends(chat_user), demo=Depends(get_graphs)):
    return await _media_chat(request, user, demo, "file")


async def _trace_role(user=Depends(chat_user)):
    from .asr_trace import role_for_trace

    token = role_for_trace.set(_principal(user)[1])
    try:
        yield
    finally:
        role_for_trace.reset(token)


def _record_transcript(kind, text, info):
    from .asr_trace import record_transcript

    record_transcript(kind, text, info)


# Bản serverless không mang package ASR cục bộ; không chặn khởi động app chính.
try:
    from lawvn_voice import create_router
except ModuleNotFoundError as exc:
    if exc.name != 'lawvn_voice':
        raise
else:
    router.include_router(create_router(dependencies=[Depends(_trace_role)], on_transcript=_record_transcript))


@router.post("/draft")
def draft(body: RequestBody, user=Depends(lawyer), demo=Depends(get_graphs)):
    return _run(demo.draft, body.question, *_principal(user))


@router.post("/draft/{thread_id}/review")
def review(thread_id: ThreadId, body: ReviewBody, user=Depends(lawyer), demo=Depends(get_graphs)):
    result = _run(demo.resume_draft, thread_id, body.approved, body.markdown, *_principal(user))
    if result["status"] == "no_pending_review":
        raise HTTPException(404, "Không tìm thấy bản nháp chờ duyệt.")
    return result


def get_traces():
    from .runtime import traces

    return traces()


@router.get("/trace/{trace_id}", dependencies=[Depends(developer)])
def trace(trace_id: str, store=Depends(get_traces)):
    row = _run(store.get, trace_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy trace.")
    return row


@cache
def get_feedback():
    from .runtime import ROOT

    return FeedbackStore(ROOT / 'data/demo/feedback.jsonl')


def get_debug_client():
    return demo_client()


def _chat_trace(store, trace_id):
    row = trace(trace_id, store)
    if row.get('kind') != 'chat':
        raise HTTPException(422, 'Chức năng chẩn đoán này chỉ áp dụng cho chat.')
    return row


@router.post('/feedback', dependencies=[Depends(developer)])
def feedback(body: FeedbackBody, store=Depends(get_traces), ledger=Depends(get_feedback),
             client=Depends(get_debug_client)):
    row = _chat_trace(store, body.trace_id)
    event = _run(ledger.add, body.trace_id, body.label, body.note, body.replay_question, case_for(row))
    synced = False
    if client is not None:
        try:
            ensure_dataset(client)
            sync_event(client, event)
            synced = True
        except Exception:  # noqa: BLE001 - giữ event local để CLI đồng bộ lại.
            synced = False
    return {'feedback_id': event['feedback_id'], 'langfuse_synced': synced,
            'replay_available': bool(event['replay_question'])}


@router.get('/diagnose/{trace_id}', dependencies=[Depends(developer)])
def diagnose_trace(trace_id: ThreadId, store=Depends(get_traces), ledger=Depends(get_feedback),
                   client=Depends(get_debug_client)):
    row = _chat_trace(store, trace_id)
    parent_id = next((s['output'].get('basis_trace_id') for s in row.get('spans', [])
                      if s['node'] == 'cache_lookup'), None)
    parent = _run(store.get, parent_id) if parent_id else None
    reports = _run(lambda: sorted({e['label'] for e in ledger.events() if e['trace_id'] == trace_id}))
    return {**diagnose(row, case_for(row), parent), 'reported_labels': reports,
            'trace_url': trace_link(trace_id), **dataset_links(client)}


@router.get("/traces", dependencies=[Depends(developer)])
def traces_list(limit: int = Query(20, ge=1, le=100), store=Depends(get_traces)):
    return {"traces": _run(store.list, limit)}


@router.get("/rag/debug", dependencies=[Depends(developer)])
def rag_debug(q: str = Query(..., min_length=1, max_length=6000), demo=Depends(get_graphs)):
    return _run(demo.rag_debug, q)


@router.get("/kg", dependencies=[Depends(developer)])
def kg(node_id: str = Query(..., min_length=1, max_length=250), depth: int = Query(1, ge=0, le=3),
       graph=Depends(get_kg)):
    result = graph.neighbors(node_id, depth)
    if result is None:
        raise HTTPException(404, "Không tìm thấy nút.")
    return result


@router.get("/cache/stats", dependencies=[Depends(developer)])
def cache_stats(demo=Depends(get_graphs)):
    return demo.cache.stats()
