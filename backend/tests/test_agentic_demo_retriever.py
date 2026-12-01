"""Fixture Qdrant trong RAM, không tải model hay gọi dịch vụ ngoài."""

import pytest
from langchain_core.embeddings import Embeddings
from qdrant_client import QdrantClient, models

from app.agentic_demo.retriever import HybridRetriever, make_store, upsert_chunks


class FakeEmbedder(Embeddings):
    def embed_documents(self, texts):
        return [[1.0, 0.0] if text.startswith("Tiền") else [0.0, 1.0] for text in texts]

    def embed_query(self, text):
        return [1.0, 0.0]


@pytest.fixture
def demo():
    chunks = [
        {"chunk_id": f"00000000-0000-0000-0000-{i:012d}", "doc_id": "doc", "doc_title": "Văn bản",
         "text": text, "provision_ref": f"Điều {i}", "quality_status": "STAGING_NOT_GOLD_APPROVED"}
        for i, text in enumerate(("Tiền lương", "Nghỉ phép hằng năm", "Kỷ luật lao động"), 1)
    ]
    client = QdrantClient(":memory:")
    client.create_collection("test_demo", vectors_config=models.VectorParams(size=2, distance=models.Distance.COSINE))
    try:
        store = make_store(client, FakeEmbedder(), collection="test_demo")
        upsert_chunks(store, chunks)
        upsert_chunks(store, chunks)
        assert client.count("test_demo", exact=True).count == len(chunks)
        yield HybridRetriever(chunks, store)
    finally:
        client.close()


def test_rrf_and_explain(demo):
    ranks = demo.rankings("NGHI\u0309, PHÉP!", k=3)
    dense, sparse, hybrid = (ranks[key] for key in ("dense", "bm25", "hybrid"))
    assert dense[0]["text"] == "Tiền lương"
    assert [r["text"] for r in sparse] == ["Nghỉ phép hằng năm"]
    assert hybrid[0]["chunk_id"] == sparse[0]["chunk_id"]
    explain = hybrid[0]["explain"]
    dense_explain = next(r["explain"] for r in dense if r["chunk_id"] == hybrid[0]["chunk_id"])
    assert explain == {
        "dense_rank": dense_explain["dense_rank"], "dense_score": pytest.approx(0.0),
        "bm25_rank": 1, "bm25_score": pytest.approx(sparse[0]["explain"]["bm25_score"]),
        "rrf_score": pytest.approx(1 / 61 + 1 / (60 + dense_explain["dense_rank"])),
        "matched_terms": ["nghỉ", "phép"], "provision_ref": "Điều 2",
        "quality_status": "STAGING_NOT_GOLD_APPROVED",
    }
    assert explain["bm25_score"] > 0
    assert hybrid[1]["explain"]["bm25_rank"] is None
    assert hybrid[1]["explain"]["bm25_score"] is None
    assert hybrid[1]["explain"]["rrf_score"] == pytest.approx(1 / 61)


def test_no_match_and_empty_query(demo):
    assert demo.search("XYZ", mode="bm25") == []
    assert demo.search("  ?!") == []
    sparse_only = HybridRetriever(list(demo.chunks.values()))
    assert sparse_only.search("lương", mode="bm25")[0]["explain"]["dense_rank"] is None
