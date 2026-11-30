"""Bề mặt API + cloud-only cho bản Vercel demo (contract VERCEL-005).

Test thuần Python chạy được khi không có Postgres: `TestClient` không chạy lifespan, DB là
stub qua dependency override, mọi nhà cung cấp LLM/probe đều là stub fail-on-call. Không mạng,
không DB thật, không model.
"""

from __future__ import annotations

import json
import os
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api import routes as api_routes
from app.auth import deps as auth_deps
from app.auth import tokens
from app.config import get_settings
from app.db.base import get_db
from app.docgen import routes as docgen_routes
from app.llm import router as r
from app.llm.context import data_class_scope
from app.main import DEMO_ALLOWED, app, demo_routes

DEMO_DETAIL = "Chưa hỗ trợ trên bản online"
PII_DETAIL = (
    "Bản online chỉ trả lời câu hỏi pháp luật chung, không hỗ trợ câu hỏi có dữ liệu cá nhân. "
    "Vui lòng bỏ thông tin cá nhân rồi gửi lại."
)
NO_CLOUD = "Bản online đang thiếu tuyến mô hình trả lời. Vui lòng thử lại sau."
LLM_ERROR = "Không nhận được câu trả lời từ mô hình. Vui lòng thử lại."

# Bảng §5 của docs/vercel-deploy-plan.md — chép tay, không lấy từ mã cần kiểm.
TABLE_5 = frozenset({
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
})

MSG = [{"role": "user", "content": "Thời gian thử việc tối đa là bao lâu?"}]
BROKEN_MULTIPART = {
    "content": b"day khong phai multipart",
    "headers": {"content-type": "multipart/form-data; boundary=x"},
}


# ---------- fixtures ----------


def _clear_dahl_env(monkeypatch) -> None:
    """Máy chạy test có thể có DAHL_TOKEN_*: xoá để chỉ dùng tuyến giả."""
    for name in list(os.environ):
        if name.upper().startswith(("DAHL_TOKEN", "DAHL_TOKENS")):
            monkeypatch.delenv(name, raising=False)


def _cloud(monkeypatch) -> None:
    """Tuyến đám mây giả: một key trong biến TEST_VERCEL_CLOUD_KEY, không đọc /keys thật."""
    s = get_settings()
    _clear_dahl_env(monkeypatch)
    monkeypatch.setattr(s, "cloud_llm_keys_dir", "")
    monkeypatch.setattr(s, "cloud_llm_api_key_env", "TEST_VERCEL_CLOUD_KEY")
    monkeypatch.setenv("TEST_VERCEL_CLOUD_KEY", "k1")
    monkeypatch.setattr(s, "cloud_llm_model", "cloud-test")
    monkeypatch.setattr(s, "cloud_llm_fallback_models", "")
    monkeypatch.setattr(s, "cloud_llm_reasoning_effort", "")
    monkeypatch.setattr(s, "cloud_llm_min_tokens", 0)
    monkeypatch.setattr(s, "cloud_llm_timeout", 45.0)
    monkeypatch.setattr(s, "deepseek_api_key", None)
    monkeypatch.setattr(r, "_KEYS", r.KeyRotation())


def _no_cloud(monkeypatch) -> None:
    """Thiếu tuyến đám mây (không đọc biến môi trường thật)."""
    monkeypatch.setattr(type(get_settings()), "cloud_route", lambda self: None)


def _fail(name: str):
    def boom(*a, **k):
        raise AssertionError(f"đường demo không được gọi {name}")
    return boom


@pytest.fixture
def demo(monkeypatch):
    """Bật cờ VERCEL_DEMO cùng tuyến đám mây giả."""
    s = get_settings()
    monkeypatch.setattr(s, "vercel_demo", True)
    _cloud(monkeypatch)
    return s


@pytest.fixture
def client():
    c = TestClient(app)  # không vào context manager: không chạy lifespan (không DDL/seed)
    yield c
    c.close()


class _Db:
    """Session giả: chỉ đủ cho các handler được mở trong test."""

    def __init__(self, row=None, scalars=(), scalar=0) -> None:
        self.row, self._scalars, self._scalar = row, list(scalars), scalar
        self.queries: list = []

    def get(self, model, key):
        return self.row

    def scalar(self, *a, **k):
        return self._scalar

    def scalars(self, *a, **k):
        self.queries.append(a)
        return SimpleNamespace(all=lambda: self._scalars)

    def execute(self, *a, **k):
        raise AssertionError("handler được mở không nên truy vấn DB trong test")


@pytest.fixture
def db_stub():
    db = _Db()
    app.dependency_overrides[get_db] = lambda: db
    yield db
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def no_dependency_runs():
    """Cắm dependency fail-on-call: gate phải chặn trước khi dependency chạy."""

    def boom():
        raise AssertionError("gate phải chặn trước dependency")

    app.dependency_overrides[get_db] = boom
    yield
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def router(demo, monkeypatch):
    monkeypatch.setattr(r.settings, "llm_legacy_race", True)  # legacy bật: demo vẫn phải bỏ qua
    return r.LLMRouter()


def _events(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in fields:
            out.append((fields["event"], json.loads(fields["data"])))
    return out


# ---------- bảng §5 và gate ASGI ----------


def test_allowlist_is_exactly_table_5_and_registered():
    assert DEMO_ALLOWED == TABLE_5
    registered = {
        (method, template)
        for route, template in demo_routes(app.router.routes)
        for method in (getattr(route, "methods", None) or [])
    }
    assert DEMO_ALLOWED <= registered
    # tham số path phải là template, không phải tiền tố
    assert ("GET", "/api/law/{node_id}") in DEMO_ALLOWED
    assert ("GET", "/api/intel/subscriptions/{sub_id}/feed") in DEMO_ALLOWED


@pytest.mark.parametrize(("method", "path", "kwargs"), [
    ("POST", "/api/uploads", BROKEN_MULTIPART),
    ("POST", "/api/contract/review-file", BROKEN_MULTIPART),
    ("POST", "/api/stt/file", BROKEN_MULTIPART),
    ("POST", "/api/intake/detect", {"json": {}}),
    ("POST", "/api/intake/apply", {"json": {}}),
    ("POST", "/api/intel/scan", {}),
    ("POST", "/api/intel/inbox/scan", {}),
    ("POST", "/api/intel/subscriptions", {"json": {"name": "theo dõi"}}),
    ("POST", "/api/intel/subscriptions/1/read", {}),
    ("GET", "/api/dev/config", {}),
    ("GET", "/api/dev/logs", {}),
    ("GET", "/api/pv", {}),
    ("POST", "/api/pv/chat", {"json": {"message": "thử"}}),
    ("DELETE", "/api/uploads/abc", {}),
    ("PUT", "/api/docgen/templates/t1", {"json": {}}),
    ("POST", "/api/docgen/suggest", {"json": {}}),
    ("GET", "/api/review/cases", {}),
    ("GET", "/api/answers", {}),
    ("GET", "/api/intel/status", {}),
    ("POST", "/api/admin/diff", {"json": {}}),
    ("POST", "/api/collect/sources/1/probe", {}),
])
def test_known_routes_outside_table_return_501_before_dependencies(
    demo, client, no_dependency_runs, method, path, kwargs
):
    resp = client.request(method, path, **kwargs)
    assert resp.status_code == 501, (path, resp.text)
    assert resp.json() == {"detail": DEMO_DETAIL}


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/docs"),
    ("GET", "/docs/"),
    ("GET", "/redoc"),
    ("GET", "/openapi.json"),
    ("POST", "/api/law/verify"),      # method khác trên path đã biết
    ("DELETE", "/health"),
    ("GET", "/api/docgen/templates/t1/generate"),
    ("GET", "/api/intel/items/abc/approve"),
    ("POST", "/api/uploads/"),         # dấu / cuối không mở đường bị chặn
    ("GET", "/api/stt/live"),          # HTTP vào path WebSocket STT
    ("POST", "/api/stt/live"),
])
def test_wrong_method_docs_and_stt_paths_return_501(
    demo, client, no_dependency_runs, method, path
):
    resp = client.request(method, path)
    assert resp.status_code == 501, (path, resp.text)
    assert resp.json() == {"detail": DEMO_DETAIL}


@pytest.mark.parametrize("path", ["/api/khong-co-that", "/zzz", "/api/law"])
def test_unknown_paths_stay_404(demo, client, path):
    assert client.get(path).status_code == 404


def test_gate_off_keeps_local_surface(client):
    """Ngoài demo, route cũ vẫn như trước (không 501)."""
    assert client.get("/api/khong-co-that").status_code == 404
    resp = client.get("/openapi.json")
    assert resp.status_code == 200 and "openapi" in resp.json()


def test_allowed_route_passes_gate_with_path_and_query_params(demo, client, db_stub):
    doc = client.get("/api/documents?limit=1")
    assert doc.status_code == 200 and doc.json() == []
    node = client.get("/api/law/blld2019-d25-k1?as_of=2022-01-01")
    assert node.status_code == 404, node.text  # handler chạy, DB stub không có node
    tpl = client.get("/api/docgen/templates/t1?detail=1")
    assert tpl.status_code == 404, tpl.text


def test_allowed_route_keeps_auth(monkeypatch, demo, client, db_stub):
    monkeypatch.setattr(auth_deps.settings, "auth_required", True)
    s = get_settings()
    monkeypatch.setattr(s, "auth_secret", "test-secret-vercel-demo")
    monkeypatch.setattr(tokens, "_secret", None)
    monkeypatch.setattr(api_routes, "build_graph", lambda *a, **k: {"nodes": [], "edges": []})

    assert client.get("/api/graph").status_code == 401
    token = tokens.issue("demo", "vercel_demo")
    ok = client.get("/api/graph", headers={"Authorization": f"Bearer {token}"})
    assert ok.status_code == 200 and ok.json() == {"nodes": [], "edges": []}


# ---------- chat: biến thể, PII, quota, SSE ----------


def test_chat_demo_rejects_variants_before_quota_and_pipeline(
    demo, client, db_stub, monkeypatch
):
    monkeypatch.setattr(api_routes.quota, "check_and_count", _fail("quota"))
    monkeypatch.setattr(api_routes, "run_chat", _fail("pipeline"))

    for body in (
        {"message": "Thời gian thử việc tối đa?", "mode": "pv"},
        {"message": "Thời gian thử việc tối đa?", "mode": "agents"},
        {"message": "Thời gian thử việc tối đa?", "use_uploads": True},
    ):
        resp = client.post("/api/chat", json=body)
        assert resp.status_code == 501, resp.text
        assert resp.json() == {"detail": "Chưa hỗ trợ trên bản online"}


@pytest.mark.parametrize("pii_in_history", [False, True])
def test_chat_demo_rejects_pii_before_quota_and_pipeline(
    demo, client, db_stub, monkeypatch, pii_in_history
):
    monkeypatch.setattr(api_routes.quota, "check_and_count", _fail("quota"))
    monkeypatch.setattr(api_routes, "run_chat", _fail("pipeline"))
    body = {"message": "Thời gian thử việc tối đa?"}
    if pii_in_history:  # PII chỉ nằm trong history, không nằm trong message
        body["history"] = [{"role": "user", "content": "Tôi là Nguyễn Văn A, số 0912345678"}]
    else:
        body["message"] = "Chị Lan 0912345678 nghỉ thai sản mấy tháng?"

    resp = client.post("/api/chat", json=body)
    assert resp.status_code == 422, resp.text
    assert resp.json() == {"detail": PII_DETAIL}
    assert "0912345678" not in resp.text


def test_chat_demo_without_cloud_returns_503_before_quota(demo, client, db_stub, monkeypatch):
    _no_cloud(monkeypatch)
    monkeypatch.setattr(api_routes.quota, "check_and_count", _fail("quota"))
    monkeypatch.setattr(api_routes, "run_chat", _fail("pipeline"))

    resp = client.post("/api/chat", json={"message": "Thời gian thử việc tối đa?"})
    assert resp.status_code == 503
    assert resp.json() == {"detail": NO_CLOUD}
    assert "dahl" not in resp.text.lower() and "key" not in resp.text.lower()


def test_chat_demo_streams_start_token_citation_done_once(demo, client, db_stub, monkeypatch):
    counted: list[int] = []
    monkeypatch.setattr(api_routes.quota, "check_and_count",
                        lambda db, user: counted.append(1) or 7)

    def fake_chat(message, history=None, mode="law", **kwargs):
        yield "step", {"name": "retrieve"}
        yield "token", {"text": "Thời gian thử việc tối đa là 06 ngày làm việc."}
        yield "citation", {"n": 1, "node_id": "blld2019-d25-k1",
                           "display": "Điều 25 Bộ luật Lao động 2019", "text": "…"}
        yield "timeframe", {"event": None}  # ngoài demo sẽ chấm rủi ro và tạo hồ sơ
        yield "done", {"category": "legal"}

    monkeypatch.setattr(api_routes, "run_chat", fake_chat)

    resp = client.post("/api/chat", json={"message": "Thời gian thử việc tối đa?"})
    assert resp.status_code == 200
    events = _events(resp.text)
    names = [name for name, _ in events]
    assert names == ["start", "step", "token", "citation", "timeframe", "done"], names
    assert events[0][1]["remaining"] == 7
    assert events[0][1]["thread_id"]
    assert events[2][1]["text"].startswith("Thời gian thử việc")
    assert events[3][1]["node_id"] == "blld2019-d25-k1"
    assert counted == [1]
    # bản online: không hồ sơ câu trả lời, không ca duyệt, không ID hồ sơ
    assert "record" not in names and "risk" not in names
    assert "data/demo" not in resp.text


def test_chat_demo_quota_exhausted_429_before_sse(demo, client, db_stub, monkeypatch):
    from fastapi import HTTPException

    def exhausted(db, user):
        raise HTTPException(status_code=429, detail="Đã hết 20 câu hỏi hôm nay")

    monkeypatch.setattr(api_routes.quota, "check_and_count", exhausted)
    monkeypatch.setattr(api_routes, "run_chat", _fail("pipeline"))

    resp = client.post("/api/chat", json={"message": "Thời gian thử việc tối đa?"})
    assert resp.status_code == 429
    assert "start" not in resp.text and "event:" not in resp.text


def test_chat_demo_error_after_start_is_safe_and_ends_stream(demo, client, db_stub, monkeypatch):
    monkeypatch.setattr(api_routes.quota, "check_and_count", lambda db, user: 7)

    def broken(message, history=None, mode="law", **kwargs):
        yield "token", {"text": "Đang trả lời"}
        raise RuntimeError("raw SDK detail: sk-live-secret timeout at 10.0.0.1")

    monkeypatch.setattr(api_routes, "run_chat", broken)

    resp = client.post("/api/chat", json={"message": "Thời gian thử việc tối đa?"})
    assert resp.status_code == 200
    events = _events(resp.text)
    assert [name for name, _ in events] == ["start", "token", "error"]
    assert events[-1][1]["message"] == LLM_ERROR
    assert "sk-live" not in resp.text and "raw SDK" not in resp.text
    assert "record" not in resp.text and "risk" not in resp.text


# ---------- graph và docgen ----------


@pytest.mark.parametrize("query", [
    "?mode=pv",
    "?uploads=true",
    "?doc_id=abc123",
    "?mode=law&doc_id=abc123",
])
def test_graph_demo_blocks_variants_before_builder(demo, client, db_stub, monkeypatch, query):
    monkeypatch.setattr(api_routes, "build_graph", _fail("build_graph"))
    monkeypatch.setattr(api_routes, "build_pv_graph", _fail("build_pv_graph"))

    resp = client.get(f"/api/graph{query}")
    assert resp.status_code == 501, resp.text
    assert resp.json() == {"detail": DEMO_DETAIL}


def test_graph_demo_allows_law_without_uploads(demo, client, db_stub, monkeypatch):
    seen: dict = {}

    def fake_graph(db, query, top_k, doc_id=None, include_uploads=False):
        seen.update(query=query, top_k=top_k, doc_id=doc_id, include_uploads=include_uploads)
        return {"nodes": [], "edges": []}

    monkeypatch.setattr(api_routes, "build_graph", fake_graph)
    resp = client.get("/api/graph?query=thử%20việc&top_k=10")
    assert resp.status_code == 200
    assert seen == {"query": "thử việc", "top_k": 10, "doc_id": None, "include_uploads": False}


def _template(locked: int | None = 1):
    return SimpleNamespace(id="t1", locked_version=locked)


@pytest.fixture
def docgen_calls(monkeypatch):
    calls: list = []

    def fake_generate(db, t, values, version=None):
        calls.append({"tid": t.id, "locked": t.locked_version, "version": version})
        return {"template_id": t.id, "version": version, "ok": True}

    monkeypatch.setattr(docgen_routes.dg, "generate", fake_generate)
    return calls


def test_docgen_generate_demo_only_uses_locked_version(demo, client, docgen_calls):
    db = _Db(row=_template(locked=1))
    app.dependency_overrides[get_db] = lambda: db
    try:
        ok = client.post("/api/docgen/templates/t1/generate", json={"values": {}})
        assert ok.status_code == 200 and ok.json()["version"] == 1

        same = client.post("/api/docgen/templates/t1/generate",
                           json={"values": {}, "version": 1})
        assert same.status_code == 200 and same.json()["version"] == 1

        other = client.post("/api/docgen/templates/t1/generate",
                            json={"values": {}, "version": 2})
        assert other.status_code == 422, other.text
        assert "khoá" in other.json()["detail"]

        # mẫu chưa khoá: bản online không soạn được
        db.row = _template(locked=None)
        unlocked = client.post("/api/docgen/templates/t1/generate", json={"values": {}})
        assert unlocked.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)

    # hai lần hợp lệ đều soạn từ phiên bản khoá, lần bị từ chối không gọi service
    assert docgen_calls == [
        {"tid": "t1", "locked": 1, "version": 1},
        {"tid": "t1", "locked": 1, "version": 1},
    ]


def test_docgen_generate_local_still_honours_requested_version(demo, client, docgen_calls,
                                                             monkeypatch):
    monkeypatch.setattr(get_settings(), "vercel_demo", False)
    db = _Db(row=_template(locked=1))
    app.dependency_overrides[get_db] = lambda: db
    try:
        resp = client.post("/api/docgen/templates/t1/generate",
                           json={"values": {}, "version": 3})
        assert resp.status_code == 200 and resp.json()["version"] == 3
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert docgen_calls == [{"tid": "t1", "locked": 1, "version": 3}]


# ---------- router: cloud-only, không probe, ngân sách thời gian ----------


@pytest.mark.parametrize("level", ["A", "B"])
def test_demo_rejects_ab_before_probe_and_provider(router, monkeypatch, level):
    probed: list = []
    called: list = []
    monkeypatch.setattr(r, "_probe_local", lambda: probed.append(1) or True)
    monkeypatch.setattr(r, "local_reachable", lambda: probed.append(1) or True)
    monkeypatch.setattr(router, "_call_openai", lambda *a, **k: called.append(a))

    with data_class_scope(level):
        with pytest.raises(r.LocalModelUnavailable) as exc:
            router.chat(MSG)
        assert "dữ liệu cá nhân" in str(exc.value)
        with pytest.raises(r.LocalModelUnavailable):
            list(router.stream(MSG))
    assert probed == [] and called == []


def test_demo_level_c_uses_one_cloud_call_even_with_legacy_on(router, monkeypatch):
    assert r.settings.llm_legacy_race is True  # legacy đang bật
    seen: list[dict] = []

    def fake_openai(provider, base_url, api_key, model, messages, temperature, max_tokens, **kw):
        seen.append({"provider": provider, "base_url": base_url, "api_key": api_key,
                     "model": model, "retry": kw.get("retry"), "timeout": kw.get("timeout")})
        return r.LLMResult(text="Câu trả lời thử", provider=provider, model=model)

    monkeypatch.setattr(router, "_call_openai", fake_openai)
    for name in ("_call_local", "_call_cloud", "_race_dahl"):
        monkeypatch.setattr(router, name, _fail(name))

    with data_class_scope("C"):
        res = router.chat(MSG)
        chunks = list(router.stream(MSG))

    assert res.text == "Câu trả lời thử" and chunks == ["Câu trả lời thử"]
    assert len(seen) == 2
    assert {x["provider"] for x in seen} == {"cloud"}
    assert {x["model"] for x in seen} == {"cloud-test"}
    assert {x["api_key"] for x in seen} == {"k1"}  # một key, không xoay vòng
    assert all(x["retry"] is False for x in seen)  # không thử lại
    assert {x["base_url"] for x in seen} == {r.settings.cloud_llm_base_url}


def test_demo_deadline_is_shared_and_timeout_shrinks(router, monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(r, "_now", lambda: clock["t"])
    timeouts: list[float] = []

    def fake_openai(provider, base_url, api_key, model, messages, temperature, max_tokens, **kw):
        timeouts.append(kw["timeout"])
        return r.LLMResult(text="ok", provider=provider, model=model)

    monkeypatch.setattr(router, "_call_openai", fake_openai)

    with data_class_scope("C"):
        # chưa đặt hạn chót: dùng trọn ngân sách (nhỏ hơn CLOUD_LLM_TIMEOUT=45)
        router.chat(MSG)
        assert timeouts == [r.DEMO_LLM_BUDGET_S]

        timeouts.clear()
        with r.demo_deadline_scope(clock["t"] + r.DEMO_LLM_BUDGET_S):
            router.chat(MSG)          # còn 40 s
            clock["t"] += 30
            router.chat(MSG)          # còn 10 s
            clock["t"] += 20          # hết ngân sách
            with pytest.raises(r.LLMError) as exc:
                router.chat(MSG)
            assert "hết thời gian" in str(exc.value).lower()
            with pytest.raises(r.LLMError):
                list(router.stream(MSG))

    assert timeouts == [r.DEMO_LLM_BUDGET_S, 10.0]


def test_demo_sdk_error_is_not_retried_and_does_not_leak(router, monkeypatch):
    calls: list = []

    def boom(*a, **k):
        calls.append(1)
        raise RuntimeError("raw SDK detail: sk-live-secret timeout at 10.0.0.1")

    monkeypatch.setattr(router, "_call_openai", boom)
    with data_class_scope("C"), pytest.raises(r.LLMError) as exc:
        router.chat(MSG)
    assert calls == [1]
    assert str(exc.value) == LLM_ERROR
    assert "sk-live" not in str(exc.value) and "raw SDK" not in str(exc.value)


def test_demo_extract_json_does_not_retry(router, monkeypatch):
    calls: list = []

    def broken(*a, **k):
        calls.append(1)
        raise r.LLMError("JSON hỏng")

    monkeypatch.setattr(router, "chat", broken)
    with pytest.raises(r.LLMError):
        router.extract_json(MSG, task="route")
    assert calls == [1]


def test_demo_without_cloud_route_refuses_before_provider(router, monkeypatch):
    _no_cloud(monkeypatch)
    monkeypatch.setattr(router, "_call_openai", _fail("_call_openai"))
    with data_class_scope("C"), pytest.raises(r.LLMError) as exc:
        router.chat(MSG)
    assert str(exc.value) == NO_CLOUD


def test_health_reports_no_local_without_probe(demo, client, db_stub, monkeypatch):
    probed: list = []
    monkeypatch.setattr(r, "_probe_local", lambda: probed.append(1) or True)
    monkeypatch.setattr(r, "local_reachable", lambda: probed.append(1) or True)

    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["llm"] == {"local": False, "cloud": True}
    assert probed == []


def test_local_flag_off_keeps_old_router_branch(demo, monkeypatch):
    """Cờ tắt: router vẫn đi kế hoạch cũ (`_call_cloud`), không vào nhánh demo."""
    s = get_settings()
    monkeypatch.setattr(s, "vercel_demo", False)
    monkeypatch.setattr(s, "llm_legacy_race", False)
    monkeypatch.setattr(s, "cloud_first_for_c", True)
    monkeypatch.setattr(s, "no_local_for_c", True)
    router = r.LLMRouter()
    seen: list[str] = []
    monkeypatch.setattr(router, "available_providers",
                        lambda: {"local": False, "cloud": True})
    monkeypatch.setattr(router, "_call_cloud",
                        lambda model, *a, **k: seen.append(model) or r.LLMResult(
                            text="trả lời", provider="cloud", model=model))
    monkeypatch.setattr(router, "_call_openai", _fail("_call_openai (nhánh demo)"))

    with data_class_scope("C"):
        res = router.chat(MSG)
    assert res.text == "trả lời"
    assert seen == ["cloud-test"]


# ---------- WebSocket ----------


def test_stt_websocket_is_not_accepted(demo, client):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/stt/live"):
        pass
