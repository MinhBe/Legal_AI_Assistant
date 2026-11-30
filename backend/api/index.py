"""Entrypoint ASGI cho Vercel Function (Root Directory: `backend/`).

Vercel dùng biến `app` bên dưới, không chạy Uvicorn. Mọi route/prefix do `app.main`
quyết định, nên `vercel.json` chỉ rewrite `/api/:path*` và `/health` vào Function này và
giữ nguyên đường dẫn gốc — không thêm `/api` lần nữa, không redirect.
"""

from __future__ import annotations

from app.main import app

__all__ = ["app"]
