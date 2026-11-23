"""Truy hồi cho bản Vercel (VERCEL-004): BM25 âm tiết, cold start, không ghi đĩa, không model.

Test thuần Python: DB là stub trả fixture node nhỏ, không cần Postgres, model hay khoá.
"""

from __future__ import annotations

import builtins

import pytest

from app.config import get_settings
from app.rag import bm25 as bm25_mod
from app.rag import search as search_mod
from app.rag.search import search_nodes, search_precedents

# Fixture node: ba điều khác nhau để câu hỏi về thử việc phải về đúng một node.
NODES = [
    {
        "node_id": "blld2019-d25-k1", "doc_id": "blld2019", "level": "clause",
        "article_no": "25", "clause_no": "1", "point_letter": None,
        "heading": "Thời gian thử việc",
        "text": "Thời gian thử việc tối đa đối với công việc đơn giản là 06 ngày làm việc.",
        "effective_from": "2021-01-01", "effective_to": None,
    },
    {
        "node_id": "blld2019-d113-k1", "doc_id": "blld2019", "level": "clause",
        "article_no": "113", "clause_no": "1", "point_letter": None,
        "heading": "Nghỉ hằng năm",
        "text": "Người lao động làm việc đủ 12 tháng cho một người sử dụng lao động "
                "thì được nghỉ hằng năm 12 ngày làm việc.",
        "effective_from": "2021-01-01", "effective_to": None,
    },
    {
        "node_id": "blld2019-d107-k1", "doc_id": "blld2019", "level": "clause",
        "article_no": "107", "clause_no": "1", "point_letter": None,
        "heading": "Làm thêm giờ",
        "text": "Làm thêm giờ là khoảng thời gian làm việc ngoài thời giờ làm việc bình thường.",
        "effective_from": "2021-01-01", "effective_to": None,
    },
    {
        "node_id": "blld2012-d25-k1", "doc_id": "blld2012", "level": "clause",
        "article_no": "25", "clause_no": "1", "point_letter": None,
        "heading": "Thử việc",
        "text": "Thời gian thử việc tối đa đối với công việc đơn giản là 06 ngày làm việc.",
        "effective_from": "2013-05-01", "effective_to": "2021-01-01",
    },
]

_COLS = ["node_id", "doc_id", "level", "article_no", "clause_no", "point_letter", "heading", "text"]


class _Row:
    """Dòng giả lập: hỗ trợ `row[0]` (như _allowed_ids) và `row._mapping` (như _fetch)."""

    def __init__(self, data: dict) -> None:
        self._data = data

    @property
    def _mapping(self) -> dict:
        return self._data

    def __getitem__(self, i):
        return list(self._data.values())[i]


class _Result:
    def __init__(self, rows: list[_Row]) -> None:
        self._rows = rows

    def all(self) -> list[_Row]:
        return self._rows

    def first(self):
        return self._rows[0] if self._rows else None

    def scalar(self):
        row = self.first()
        return None if row is None else row[0]

    def __iter__(self):
        return iter(self._rows)


class _FakeDb:
    """Session giả: nhận diện ba truy vấn mà đường BM25 dùng, áp bộ lọc ngày hiệu lực."""

    def __init__(self, nodes: list[dict] | None = None) -> None:
        self.nodes = NODES if nodes is None else nodes
        self.queries: list[str] = []

    def execute(self, stmt, params: dict | None = None) -> _Result:
        sql = " ".join(str(stmt).split())
        self.queries.append(sql)
        params = params or {}
        if "node_id = ANY" in sql:
            ids = list(params.get("ids") or [])
            by_id = {n["node_id"]: n for n in self.nodes}
            return _Result([_Row({c: by_id[i][c] for c in _COLS}) for i in ids if i in by_id])
        if "coalesce(heading,'') || ' ' || text" in sql:
            return _Result([
                _Row({"node_id": n["node_id"],
                      "doc": f"{n['heading']} {n['text']}"})
                for n in sorted(self.nodes, key=lambda n: n["node_id"])
            ])
        if "SELECT node_id FROM legal_node" in sql:
            keep = self._filtered(sql, params)
            return _Result([_Row({"node_id": n["node_id"]}) for n in keep])
        if "count(*) FROM legal_node" in sql:
            return _Result([_Row({"n": len(self.nodes)})])
        raise AssertionError(f"truy vấn ngoài phạm vi test: {sql}")

    def _filtered(self, sql: str, params: dict) -> list[dict]:
        if "effective_from <= :d" in sql:
            d = params["d"]
            return [
                n for n in self.nodes
                if str(n["effective_from"]) <= str(d)
                and (n["effective_to"] is None or str(n["effective_to"]) > str(d))
            ]
        if "effective_to IS NULL" in sql:
            return [n for n in self.nodes if n["effective_to"] is None]
        return list(self.nodes)


class _ExplodingDb:
    """DB cấm chạm: mọi truy vấn đều nổ."""

    def execute(self, *a, **k):
        raise AssertionError("đường demo không được truy vấn DB ở đây")


class _ReadOnlyFs:
    """Mọi thao tác đĩa đều nổ như filesystem chỉ đọc của Function."""

    def __truediv__(self, other):
        raise PermissionError(f"filesystem chỉ đọc: {other}")

    def exists(self):
        raise PermissionError("stat bị cấm")

    def open(self, *a, **k):
        raise PermissionError("mở tệp bị cấm")

    def mkdir(self, *a, **k):
        raise PermissionError("tạo thư mục bị cấm")

    def __fspath__(self):
        raise PermissionError("truy cập đường dẫn bị cấm")


@pytest.fixture
def demo(monkeypatch):
    """Bật cờ demo cùng cấu hình xung đột: hybrid + underthesea + rerank."""
    s = get_settings()
    monkeypatch.setattr(s, "vercel_demo", True)
    monkeypatch.setattr(s, "search_mode", "hybrid")
    monkeypatch.setattr(s, "bm25_tokenizer", "underthesea")
    monkeypatch.setattr(s, "rerank_enabled", True)
    monkeypatch.setattr(bm25_mod, "_CACHE_DIR", _ReadOnlyFs())
    monkeypatch.setattr(search_mod, "_doc_names", {"blld2019": "Bộ luật Lao động 2019"})
    bm25_mod._INDEX.clear()
    bm25_mod._TOKENS.clear()
    yield s
    bm25_mod._INDEX.clear()
    bm25_mod._TOKENS.clear()


def _forbid_ml(monkeypatch) -> None:
    """Nạp underthesea/sentence-transformers/torch là lỗi test (Function không có chúng)."""
    real_import = builtins.__import__
    blocked = ("underthesea", "sentence_transformers", "torch")

    def _import(name, *args, **kwargs):
        if name.split(".")[0] in blocked:
            raise AssertionError(f"bản demo không được nạp {name}")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _import)


def _forbid_vector(monkeypatch) -> None:
    def _boom(*a, **k):
        raise AssertionError("bản demo không được gọi đường vector/embedding")

    monkeypatch.setattr(search_mod, "_vector", _boom)
    monkeypatch.setattr(search_mod, "embed_one", _boom)


def test_demo_cold_search_reads_no_cache_and_loads_no_model(demo, monkeypatch):
    """Cold search với cache bộ nhớ rỗng: FS chỉ đọc, không model, vẫn ra đúng node."""
    _forbid_ml(monkeypatch)
    _forbid_vector(monkeypatch)
    db = _FakeDb()
    q = "Thời gian thử việc tối đa là bao lâu?"

    hits = search_nodes(db, q, top_k=3, mode="vector", rerank=True)
    assert hits, "cold search phải trả kết quả"
    assert hits[0]["node_id"] == "blld2019-d25-k1"
    assert hits[0]["display"].startswith("Điều 25")
    assert all(h["score"] > 0 for h in hits)

    # Cache trong bộ nhớ đã ấm: cùng câu hỏi, cùng kết quả, không dựng lại chỉ mục.
    warm = search_nodes(db, q, top_k=3, mode="hybrid", rerank=True)
    assert [h["node_id"] for h in warm] == [h["node_id"] for h in hits]


def test_demo_bm25_always_syllable_even_if_config_says_underthesea(demo, monkeypatch):
    _forbid_ml(monkeypatch)
    db = _FakeDb()

    hits = bm25_mod.search_bm25(db, "thời gian thử việc tối đa", 3, None, tokenizer="underthesea")
    assert hits[0][0] == "blld2019-d25-k1"
    keys = list(bm25_mod._INDEX)
    assert len(keys) == 1 and keys[0].startswith("syllable:"), keys
    assert "underthesea" not in keys[0]
    assert list(bm25_mod._TOKENS) == [f"tok_syllable_{len(NODES)}"]


def test_demo_search_nodes_ignores_vector_and_hybrid_requests(demo, monkeypatch):
    _forbid_vector(monkeypatch)
    db = _FakeDb()
    q = "NGHỈ HẰNG NĂM 12 ngày"

    for mode in ("vector", "hybrid", "bm25"):
        hits = search_nodes(db, q, top_k=2, mode=mode, rerank=True)
        assert hits[0]["node_id"] == "blld2019-d113-k1", mode
        assert "rerank_score" not in hits[0]
    assert not any("embedding <=" in sql for sql in db.queries)


def test_demo_search_keeps_effective_date_filter(demo, monkeypatch):
    """Bộ lọc ngày hiệu lực giữ nguyên: bản 2012 hết hiệu lực 2021 không được trả về."""
    _forbid_vector(monkeypatch)
    db = _FakeDb()
    q = "thời gian thử việc tối đa"

    now = search_nodes(db, q, top_k=5, only_in_force=True)
    assert "blld2012-d25-k1" not in [h["node_id"] for h in now]
    assert "blld2019-d25-k1" in [h["node_id"] for h in now]

    # hỏi theo thời điểm 2018: chỉ bản 2012 còn hiệu lực trong tập được xếp hạng
    from datetime import date

    old = search_nodes(db, q, top_k=5, as_of=date(2018, 6, 1))
    assert [h["node_id"] for h in old] == ["blld2012-d25-k1"]


def test_demo_precedents_returns_empty_without_touching_db(demo):
    assert search_precedents(_ExplodingDb(), "sa thải trái luật", top_k=3) == []


def test_local_still_respects_mode_and_rerank(monkeypatch):
    """Ngoài demo: mode và rerank truyền vào vẫn có hiệu lực (mock handler, không tải model)."""
    from app.rag import rerank as rerank_mod

    s = get_settings()
    monkeypatch.setattr(s, "vercel_demo", False)
    monkeypatch.setattr(search_mod, "_doc_names", {"blld2019": "Bộ luật Lao động 2019"})
    calls: dict[str, object] = {}

    def _fake_vector(db, query, k, eff_clause, params):
        calls["vector"] = (query, k, "effective_to IS NULL" in eff_clause)
        return [{c: NODES[2][c] for c in _COLS} | {"score": 0.5}]

    def _fake_bm25(db, query, k, allowed, tokenizer=None):
        # Thay BM25 thật: không cần underthesea, không stat/ghi cache đĩa.
        calls["bm25"] = (query, k, sorted(allowed or []), tokenizer)
        return [("blld2019-d107-k1", 3.0)]

    def _fake_rerank(query, rows):
        calls["rerank"] = query
        return [dict(r, rerank_score=0.9) for r in rows]

    monkeypatch.setattr(search_mod, "_vector", _fake_vector)
    monkeypatch.setattr(search_mod, "search_bm25", _fake_bm25)
    monkeypatch.setattr(rerank_mod, "rerank_rows", _fake_rerank)

    hits = search_nodes(_FakeDb(), "thử việc", top_k=1, mode="vector", rerank=True)
    assert calls["vector"][1] == max(1, s.rerank_top_n)  # pool rộng cho reranker
    assert calls["rerank"] == "thử việc"
    assert [h["node_id"] for h in hits] == ["blld2019-d107-k1"]
    assert hits[0]["rerank_score"] == 0.9

    # mode bm25 không đi đường vector; rerank=False thì không gọi reranker
    calls.clear()
    local = search_nodes(_FakeDb(), "làm thêm giờ", top_k=1, mode="bm25", rerank=False, as_of=None)
    assert "vector" not in calls
    assert calls["bm25"][0] == "làm thêm giờ"
    assert "rerank" not in calls
    assert local and local[0]["node_id"] == "blld2019-d107-k1"
    assert "rerank_score" not in local[0]
