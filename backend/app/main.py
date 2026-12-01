"""Điểm vào API — Trợ lý pháp luật lao động."""

from __future__ import annotations

import json
import os
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from sqlalchemy import text
from starlette.routing import Match

from app.agentic_demo.api import router as agentic_demo_router
from app.api.routes import router
from app.intake.routes import router as intake_router
from app.collect.routes import router as collect_router
from app.contract.routes import router as contract_router
from app.intel.subscribe_routes import router as intel_sub_router
from app.docgen.routes import router as docgen_router
from app.auth import accounts
from app.config import get_settings
from app.db.base import Base, SessionLocal, engine
from app.demo_limits import DemoRateLimitMiddleware

# Bảng §5 của docs/vercel-deploy-plan.md: method + route template đã đăng ký, không theo prefix.
DEMO_ALLOWED: frozenset[tuple[str, str]] = frozenset({
    ("GET", "/health"),
    ("POST", "/api/chat"),
    ("GET", "/api/documents"),
    ("GET", "/api/law/{node_id}"),
    ("GET", "/api/law/verify"),
    ("GET", "/api/law_as_of"),
    ("GET", "/api/node/{node_id}/history"),
    ("POST", "/api/search"),
    ("GET", "/api/graph"),
    ("POST", "/api/draft/preview"),
    ("POST", "/api/draft/export"),
    ("GET", "/api/docgen/templates"),
    ("GET", "/api/docgen/templates/{tid}"),
    ("POST", "/api/docgen/lint"),
    ("POST", "/api/docgen/templates/{tid}/generate"),
    ("POST", "/api/contract/review"),
    ("GET", "/api/intel/items"),
    ("GET", "/api/intel/runs"),
    ("GET", "/api/intel/digest"),
    ("GET", "/api/intel/alerts"),
    ("GET", "/api/intel/precedents"),
    ("GET", "/api/intel/domains"),
    ("GET", "/api/intel/subscriptions"),
    ("GET", "/api/intel/subscriptions/{sub_id}/feed"),
    ("POST", "/api/auth/login"),
    ("GET", "/api/auth/me"),
    # Minh 23/11: câu không đủ căn cứ gửi cho Admin/Developer tiếp nhận và duyệt
    ("POST", "/api/escalate"),
    ("GET", "/api/review/cases"),
    ("PATCH", "/api/escalations/{esc_id}"),
})

DEMO_DETAIL = "Chưa hỗ trợ trên bản online"


def demo_routes(routes, prefix: str = ""):
    """(route, template) của mọi route đã đăng ký, kể cả router lồng nhau.

    FastAPI cũ để APIRoute trực tiếp trong `app.routes`; bản mới bọc trong `_IncludedRouter`
    nên phải đi theo `original_router`. Dùng đường dẫn gốc để so với bảng §5."""
    for route in routes:
        sub = getattr(route, "original_router", None)
        if sub is not None:
            inc = getattr(route, "include_context", None)
            child_prefix = prefix + (getattr(inc, "prefix", "") or "")
            yield from demo_routes(sub.routes, child_prefix)
            continue
        path = getattr(route, "path", None)
        if path is not None:
            yield route, prefix + path


def _demo_path(path: str) -> str:
    """Bỏ dấu `/` cuối trước khi đối chiếu để redirect không mở đường bị chặn."""
    return path.rstrip("/") or "/"


class VercelDemoGate:
    """ASGI gate: chỉ mở đúng method/template của bảng §5, chặn trước body/dependencies."""

    def __init__(self, app, routes) -> None:
        self.app = app
        self.routes = list(routes)
        # Route WebSocket (STT trực tiếp) không có `methods`: HTTP vào path đó vẫn là đã biết.
        self.ws_routes = [(r, t) for r, t in self.routes if not getattr(r, "methods", None)]

    def _known(self, probe) -> tuple[bool, bool]:
        """(có route khớp path, được phép) theo đúng method + template."""
        known = allowed = False
        for route, template in self.routes:
            match, _ = route.matches(probe)
            if match is Match.FULL:
                known = True
                if (probe.get("method", ""), template) in DEMO_ALLOWED:
                    allowed = True
                    break
            elif match is Match.PARTIAL:
                known = True
        if not known:
            known = any(r.matches(dict(probe, type="websocket"))[0] is Match.FULL
                        for r, _ in self.ws_routes)
        return known, allowed

    @staticmethod
    async def _reject(send) -> None:
        body = json.dumps({"detail": DEMO_DETAIL}, ensure_ascii=False).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": 501,
            "headers": [(b"content-type", b"application/json; charset=utf-8"),
                        (b"content-length", str(len(body)).encode())],
        })
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if not get_settings().vercel_demo:
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            # STT trực tiếp không có trên bản online: từ chối, không accept.
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        probe = dict(scope, path=_demo_path(scope.get("path", "/")))
        known, allowed = self._known(probe)
        if known and not allowed:  # route đã biết nhưng ngoài bảng §5 (kể cả sai method)
            return await self._reject(send)
        return await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    # Chế độ Vercel demo: bỏ qua DDL, seed, warm-up, scheduler — chỉ yield.
    if settings.vercel_demo:
        logger.info("Khởi động chế độ Vercel demo (bỏ qua DDL/seed/scheduler).")
        yield
        return

    # pgvector đã bật ở db/init; tạo bảng nếu chưa có.
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Base.metadata.create_all(bind=engine)
    logger.info("DB sẵn sàng, bảng đã tạo.")
    # Tài khoản demo (AUTH1): tạo còn thiếu, đổi vai trò nếu roles.py đã đổi.
    db = SessionLocal()
    try:
        accounts.seed(db)
    except Exception as exc:  # noqa: BLE001 — không seed được thì API vẫn chạy, chỉ là chưa đăng nhập được
        logger.warning("Không tạo được tài khoản demo: {}", exc)
    finally:
        db.close()
    # Model embedding nạp lười mất ~12 giây, dồn hết vào câu hỏi đầu tiên sau mỗi
    # lần khởi động; nạp sẵn ở luồng nền để API vẫn lên ngay.
    threading.Thread(target=_warm_up, name="warm-up", daemon=True).start()
    # Tin pháp luật mới (LI1): luồng nền quét danh sách văn bản mới mỗi ngày một lượt.
    from app.intel import scheduler as intel_scheduler

    if settings.intel_enabled:
        intel_scheduler.start()
    yield
    intel_scheduler.stop()


def _warm_up() -> None:
    from app.rag.embeddings import embed_one

    t0 = time.monotonic()
    try:
        embed_one("khởi động")
        logger.info("Model embedding sẵn sàng sau {:.1f}s.", time.monotonic() - t0)
    except Exception as exc:  # noqa: BLE001 — không nạp được thì câu hỏi đầu tự nạp
        logger.warning("Nạp sẵn model embedding lỗi: {}", exc)


app = FastAPI(title="Trợ lý pháp luật lao động", version="0.1.0", lifespan=lifespan)

# Rate limiting cho demo công khai (bật khi DEMO_MODE=true)
app.add_middleware(DemoRateLimitMiddleware)

# CORS — cho phép cả localhost (dev) và domain Vercel (demo)
_extra_origins = [o.strip() for o in os.getenv("EXTRA_CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        # chế độ ôn phỏng vấn: cùng frontend, mở ở cổng 3001
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        *_extra_origins,
    ],
    allow_methods=["*"],
    allow_headers=["Authorization", "X-Client-Id", "Content-Type", "*"],
)

app.include_router(router)
app.include_router(intake_router)
app.include_router(collect_router)
app.include_router(contract_router)
app.include_router(intel_sub_router)
app.include_router(docgen_router)
app.include_router(agentic_demo_router)

# Gate demo ngoài cùng: chặn trước rate-limit/body/dependencies khi VERCEL_DEMO bật.
app.add_middleware(VercelDemoGate, routes=list(demo_routes(app.router.routes)))
