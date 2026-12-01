"""Server độc lập để trình diễn backend agentic (LangGraph + LangChain + Qdrant) trên máy local.

Vì sao: app chính cần PostgreSQL, seed tài khoản và scheduler; khi phỏng vấn chỉ cần
mở Swagger và gọi /api/demo. Server này chỉ gắn router demo và thay đăng nhập bằng
vai chọn qua header `X-Demo-Role`. Cơ chế này CHỈ dành cho máy local: bắt buộc
`AGENTIC_DEMO_LOCAL=1`, và chỉ nhận request từ 127.0.0.1.

Chạy (từ thư mục backend):
    $env:AGENTIC_DEMO_LOCAL='1'; $env:DEMO_MODE='true'
    ..\\.venv\\Scripts\\python.exe -X utf8 -m uvicorn app.agentic_demo.server:app --host 127.0.0.1 --port 8010
Mở http://127.0.0.1:8010/docs
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse

from app.auth.deps import current_user

from .api import chat_user, router
from .forms.api import router as forms_router
from .runner import router as runner_router

ROLES = {"developer", "admin", "lawyer", "user"}

if os.getenv("AGENTIC_DEMO_LOCAL") != "1":
    raise RuntimeError("Server demo local chỉ chạy khi AGENTIC_DEMO_LOCAL=1.")

app = FastAPI(title="LawVN Agentic Demo (local)", version="0.1.0")


def _local_demo_user(request: Request, x_demo_role: str = Header("user")) -> dict:
    """Thay xác thực thật bằng vai demo; từ chối mọi request không đến từ loopback."""
    host = request.client.host if request.client else ""
    if host not in {"127.0.0.1", "::1"}:
        raise HTTPException(403, "Server demo chỉ nhận request từ máy local.")
    role = x_demo_role.strip().lower()
    if role not in ROLES:
        raise HTTPException(400, f"X-Demo-Role phải là một trong {sorted(ROLES)}.")
    return {"username": f"demo-{role}", "role": role}


app.dependency_overrides[current_user] = _local_demo_user
app.include_router(router)
app.include_router(runner_router)
app.include_router(forms_router)


@app.get('/forms', include_in_schema=False, dependencies=[Depends(chat_user)])
def forms_page():
    return FileResponse(Path(__file__).parent / 'static/forms.html', media_type='text/html', headers={
        'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
        'Content-Security-Policy': "default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; "
                                   "style-src 'unsafe-inline'; frame-src 'self' blob:; frame-ancestors 'none'",
    })


@app.get("/health")
def health() -> dict:
    return {"ok": True, "demo_mode": os.getenv("DEMO_MODE", "").lower() == "true"}
