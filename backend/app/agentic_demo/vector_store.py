"""Chọn backend lúc nạp demo; mặc định giữ Qdrant."""
import os

from .retriever import connect_qdrant, make_store


def open_dense_store(embedder, backend=None):
    backend = backend if backend is not None else os.getenv("VECTOR_BACKEND", "qdrant")
    if backend == "pgvector":
        from .pg_store import PgVectorStore

        return PgVectorStore.open(embedder)
    if backend != "qdrant":
        raise ValueError("VECTOR_BACKEND phải là qdrant hoặc pgvector.")
    client = connect_qdrant()
    try:
        return make_store(client, embedder), client.close
    except Exception:
        client.close()
        raise
