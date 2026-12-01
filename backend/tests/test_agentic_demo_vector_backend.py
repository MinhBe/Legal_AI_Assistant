"""Kiểm hợp đồng chọn backend và đổi điểm cosine sang điểm xếp hạng."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from app.agentic_demo import pg_store, vector_store


def test_choose_backend(monkeypatch):
    encoder, client = object(), MagicMock()
    monkeypatch.setattr(vector_store, "connect_qdrant", lambda: client)
    monkeypatch.setattr(vector_store, "make_store", lambda actual, embedder: (actual, embedder))
    monkeypatch.setattr(pg_store.PgVectorStore, "open", lambda embedder: (embedder, "pg"))
    monkeypatch.delenv("VECTOR_BACKEND", raising=False)
    assert vector_store.open_dense_store(encoder) == ((client, encoder), client.close)
    monkeypatch.setenv("VECTOR_BACKEND", "pgvector")
    assert vector_store.open_dense_store(encoder) == (encoder, "pg")
    with pytest.raises(ValueError, match="VECTOR_BACKEND"):
        vector_store.open_dense_store(encoder, "unknown")


def test_pgvector_adapter():
    db = MagicMock()
    encoder = SimpleNamespace(embed_query=lambda question: [1.0, 0.0])
    payload = {"chunk_id": "chunk-a", "doc_id": "doc-a"}
    db.execute.return_value.fetchall.return_value = [("Điều A", payload, 0.25)]
    store = pg_store.PgVectorStore(db, encoder)
    [(doc, score)] = store.similarity_search_with_score("câu hỏi", k=3)
    assert doc.page_content == "Điều A" and doc.metadata == payload and score == 0.75
    sql, params = db.execute.call_args.args
    assert "<=>" in sql and "ORDER BY distance" in sql and params == ("[1.0,0.0]", 3)
    assert store.similarity_search_with_score("", k=0) == []


def test_pgvector_manifest_rejects_mismatch():
    db = MagicMock()
    encoder = SimpleNamespace(size=384, artifact_hashes={"model.onnx": "test"})
    store = pg_store.PgVectorStore(db, encoder)
    db.execute.return_value.fetchone.return_value = ({"point_count": 1},)
    with pytest.raises(RuntimeError, match="manifest"):
        store.verify_index(encoder, {"chunk-a"})


def test_live_pgvector_hnsw_is_usable():
    pytest.importorskip("psycopg")
    try:
        db = pg_store.connect_pg()
    except RuntimeError:
        pytest.skip("Không có kết nối Postgres lab.")
    with db, db.transaction():
        if db.execute("SELECT to_regclass('agentic_demo.chunks')").fetchone()[0] is None:
            pytest.skip("Chưa nạp index demo.")
        row = db.execute("SELECT embedding::text FROM agentic_demo.chunks LIMIT 1").fetchone()
        if row is None:
            pytest.skip("Index demo trống.")
        db.execute("SET LOCAL enable_seqscan = off")
        params = (row[0], 1)
        plan = db.execute("EXPLAIN (COSTS OFF) " + pg_store.DENSE_SQL, params).fetchall()
        assert any("Index Scan using chunks_embedding_hnsw" in line for (line,) in plan)
        _, payload, distance = db.execute(pg_store.DENSE_SQL, params).fetchone()
        assert payload["chunk_id"] and distance == pytest.approx(0.0, abs=1e-5)
