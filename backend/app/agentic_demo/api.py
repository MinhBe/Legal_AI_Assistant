"""Mở demo nội bộ bằng vai trò đã ký; không tin header tự khai vai trò."""
# ruff: noqa: B008  # FastAPI dùng Depends ở tham số để khai báo dependency.
from __future__ import annotations

import os
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, StringConstraints

from app.auth.deps import current_user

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
def chat(body: ChatBody, user=Depends(chat_user), demo=Depends(get_graphs)):
    scope, role = _principal(user)
    return _run(demo.chat, body.question, scope, body.thread_id, role)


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


@router.post("/asr", openapi_extra=MULTIPART_SCHEMA)
async def asr(request: Request, lang: Literal['vi', 'en', 'auto'] = 'vi', user=Depends(chat_user)):
    from .dictation import upload
    from .media import AUDIO_LIMIT, AudioInputError, MediaTypeError
    from .speech import AsrBusy
    from .upload_request import read_upload

    data, mime, _ = await read_upload(request, AUDIO_LIMIT)
    try:
        return await run_in_threadpool(upload, data, mime, lang, _principal(user)[1])
    except AsrBusy:
        raise HTTPException(409, "ASR đang bận.") from None
    except MediaTypeError:
        raise HTTPException(415, "Định dạng hoặc MIME âm thanh không hợp lệ.") from None
    except AudioInputError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception:  # noqa: BLE001 - không tiết lộ lỗi ASR.
        raise HTTPException(503, "Chưa thể chép lời.") from None


@router.websocket("/asr/stream")
async def asr_stream(ws: WebSocket, _user=Depends(chat_user)):
    from .dictation import stream
    from .speech import LANGUAGES, SESSION

    lang = ws.query_params.get('lang', 'vi')
    if lang not in LANGUAGES:
        raise HTTPException(422, "lang phải là vi, en hoặc auto.")
    if not SESSION.acquire(blocking=False):
        await ws.accept()
        await ws.send_json({'type': 'error', 'code': 'busy'})
        await ws.close(code=1013)
        return
    try:
        await ws.accept()
        await stream(ws, lang)
    finally:
        SESSION.release()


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
