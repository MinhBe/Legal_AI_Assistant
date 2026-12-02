"""Cloud V7: cùng E5/BM25/RRF/temporal với staging, dữ liệu chỉ đọc từ pgvector."""
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock
from types import SimpleNamespace

import psycopg

from app.agentic_demo.pg_store import PgVectorStore
from app.agentic_demo.retriever import HybridRetriever, LocalE5

MODEL_DIR = Path(__file__).resolve().parents[1] / 'cloud_models/e5-int8'
_LOCK = Lock()


def connect():
    url = os.getenv('NEON_DATABASE_URL')
    if not url:
        raise RuntimeError('Thiếu NEON_DATABASE_URL.')
    try:
        return psycopg.connect(url, autocommit=True, connect_timeout=4,
                               options='-c search_path=pg_catalog,public -c hnsw.ef_search=100 '
                                       '-c statement_timeout=6000')
    except (psycopg.Error, ValueError) as exc:
        # Preserve the exception type for sanitized logging (never log exception text or traceback).
        raise RuntimeError('Không kết nối được cơ sở dữ liệu cloud.') from exc


@lru_cache(maxsize=1)
def _encoder():
    return LocalE5(MODEL_DIR)


def encoder():
    with _LOCK:
        return _encoder()


class SnapshotStore(PgVectorStore):
    verify_index = PgVectorStore.verify_snapshot
    document = staticmethod(SimpleNamespace)


def build_retriever(db):
    chunks = [{**payload, 'text': text} for text, payload in db.execute(
        'SELECT text, payload FROM agentic_demo.chunks ORDER BY chunk_id')]
    return HybridRetriever(chunks, SnapshotStore(db, encoder()))


def retrieve(question, *, temporal_query=None, sparse_query=None):
    with connect() as db, db.transaction():
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        return build_retriever(db).search(question, k=5, temporal_mode='current',
                                          temporal_query=temporal_query, sparse_query=sparse_query)
