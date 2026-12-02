"""Entrypoint ASGI cho Vercel Function (Root Directory: `backend/`).

Vercel dùng biến `app` bên dưới, không chạy Uvicorn. Mọi route/prefix do `app.main`
quyết định, nên `vercel.json` chỉ rewrite `/api/:path*` và `/health` vào Function này và
giữ nguyên đường dẫn gốc — không thêm `/api` lần nữa, không redirect.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

if os.getenv('LAWVN_RUNTIME') == 'cloud':
    vendor = Path(__file__).resolve().parents[1] / 'cloud_vendor'
    if vendor.is_dir():
        sys.path.insert(0, str(vendor))
    from app.v55_cloud import app
else:
    from app.main import app

__all__ = ["app"]
