"""Lưu E5 trong schema demo riêng; chuyển khoảng cách cosine về điểm như Qdrant."""
from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from .retriever import BATCH_SIZE, COLLECTION

if TYPE_CHECKING:
    from langchain_core.documents import Document

    from .retrieval_types import Chunk
    from .retriever import LocalE5

DEFAULT_CONFIG = Path(r"E:\LawVN-Lab\services\local-p0-b01\postgres.env")
DDL = (
    "CREATE SCHEMA IF NOT EXISTS agentic_demo",
    """CREATE TABLE IF NOT EXISTS agentic_demo.chunks (
       chunk_id uuid PRIMARY KEY, doc_id text NOT NULL, provision_ref text NOT NULL,
       text text NOT NULL, payload jsonb NOT NULL, embedding vector(384) NOT NULL)""",
    """CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw ON agentic_demo.chunks
       USING hnsw (embedding vector_cosine_ops)""",
    """CREATE INDEX IF NOT EXISTS chunks_text_gin ON agentic_demo.chunks
       USING gin (to_tsvector('simple', text))""",
    """CREATE TABLE IF NOT EXISTS agentic_demo.index_manifest (
       collection text PRIMARY KEY, metadata jsonb NOT NULL)""",
)
DENSE_SQL = """SELECT text, payload, embedding <=> %s::vector AS distance
               FROM agentic_demo.chunks ORDER BY distance LIMIT %s"""
UPSERT_SQL = """INSERT INTO agentic_demo.chunks AS current (chunk_id, doc_id, provision_ref, text, payload, embedding)
                VALUES (%s, %s, %s, %s, %s::jsonb, %s::vector)
                ON CONFLICT (chunk_id) DO UPDATE SET doc_id=excluded.doc_id, provision_ref=excluded.provision_ref,
                text=excluded.text, payload=excluded.payload, embedding=excluded.embedding
                WHERE current IS DISTINCT FROM excluded"""


def connect_pg():
    """Chỉ nạp thông tin lab vào driver, không đưa cấu hình vào lỗi hoặc log."""
    import psycopg

    try:
        path = Path(os.environ.get("LAWVN_LAB_DB_ENV") or DEFAULT_CONFIG)
        cfg = dict(line.split("=", 1) for line in path.read_text(encoding="utf-8-sig").splitlines()
                   if "=" in line and not line.lstrip().startswith("#"))
        return psycopg.connect(host="127.0.0.1", port=55432, dbname=cfg["POSTGRES_DB"],
                               user=cfg["POSTGRES_USER"], password=cfg["POSTGRES_PASSWORD"],
                               connect_timeout=5, autocommit=True,
                               options="-c search_path=pg_catalog,public -c hnsw.ef_search=100")
    except (OSError, UnicodeError, KeyError, psycopg.Error):
        raise RuntimeError("Không kết nối được Postgres lab; kiểm tra container và LAWVN_LAB_DB_ENV.") from None


def _signature(encoder, count):
    return {"collection": COLLECTION, "sha256": encoder.artifact_hashes,
            "dimensions": encoder.size, "point_count": count}


def _vector(values):
    return json.dumps(values, separators=(",", ":"), allow_nan=False)


class PgVectorStore:
    def __init__(self, connection, embedder):
        self.db = connection
        self.embeddings = embedder

    @classmethod
    def open(cls, embedder):
        db = connect_pg()
        return cls(db, embedder), db.close

    @staticmethod
    def document(page_content, metadata):
        from langchain_core.documents import Document

        return Document(page_content=page_content, metadata=metadata)

    def similarity_search_with_score(self, query: str, k: int) -> list[tuple[Document, float]]:
        if k <= 0:
            return []
        vector = _vector(self.embeddings.embed_query(query))
        records = self.db.execute(DENSE_SQL, (vector, k)).fetchall()
        return [(self.document(page_content=text, metadata=payload), 1.0 - distance)
                for text, payload, distance in records]

    def ids(self) -> set[str]:
        return {str(row[0]) for row in self.db.execute("SELECT chunk_id FROM agentic_demo.chunks")}

    def verify_index(self, encoder: LocalE5, expected_ids: set[str]) -> None:
        with self.db.transaction():
            self.db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            self.verify_snapshot(encoder, expected_ids)

    def verify_snapshot(self, encoder: LocalE5, expected_ids: set[str]) -> None:
        """Kiểm manifest trong snapshot do caller quản lý."""
        import psycopg

        msg = "Index/manifest pgvector thiếu hoặc không khớp với corpus và encoder."
        try:
            row = self.db.execute("SELECT metadata FROM agentic_demo.index_manifest WHERE collection=%s",
                                  (COLLECTION,)).fetchone()
            manifest = row[0] if row else {}
            signature = _signature(encoder, len(expected_ids))
            if not expected_ids or any(manifest.get(key) != v for key, v in signature.items()):
                raise RuntimeError(msg)
            if datetime.fromisoformat(manifest["indexed_at"]).tzinfo is None or self.ids() != expected_ids:
                raise RuntimeError(msg)
        except (psycopg.errors.UndefinedTable, AttributeError, KeyError, TypeError, ValueError):
            raise RuntimeError(msg) from None

    def index(self, chunks: list[Chunk]) -> int:
        expected = {row["chunk_id"] for row in chunks}
        if not expected or len(expected) != len(chunks):
            raise RuntimeError("Corpus trống hoặc trùng chunk_id.")
        with self.db.transaction(), self.db.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(856928122)")
            if not cur.execute("SELECT 1 FROM pg_extension WHERE extname='vector'").fetchone():
                raise RuntimeError("Database lab chưa bật extension vector; không tự thay đổi extension dùng chung.")
            for sql in DDL:
                cur.execute(sql)
            if self.ids() - expected:
                raise RuntimeError("agentic_demo.chunks chứa ID cũ; không tự xóa dữ liệu.")
            for start in range(0, len(chunks), BATCH_SIZE):
                batch = chunks[start:start + BATCH_SIZE]
                vectors = self.embeddings.embed_documents([row["text"] for row in batch])
                cur.executemany(UPSERT_SQL, [
                    (row["chunk_id"], row["doc_id"], row["provision_ref"], row["text"],
                     json.dumps({key: v for key, v in row.items() if key != "text"}, ensure_ascii=False),
                     _vector(values)) for row, values in zip(batch, vectors, strict=True)
                ])
            if self.ids() != expected:
                raise RuntimeError("ID pgvector không khớp corpus.")
            manifest = {**_signature(self.embeddings, len(expected)),
                        "indexed_at": datetime.now(UTC).isoformat()}
            cur.execute("""INSERT INTO agentic_demo.index_manifest VALUES (%s, %s::jsonb)
                           ON CONFLICT (collection) DO UPDATE SET metadata=excluded.metadata""",
                        (COLLECTION, json.dumps(manifest)))
            cur.execute("ANALYZE agentic_demo.chunks")
        return len(expected)
