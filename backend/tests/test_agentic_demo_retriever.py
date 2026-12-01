"""Fixture Qdrant trong RAM, không tải model hay gọi dịch vụ ngoài."""

import json
from pathlib import Path

import pytest
from app.agentic_demo import retriever
from app.agentic_demo.retriever import (
    HybridRetriever,
    LocalE5,
    make_store,
    upsert_chunks,
)
from langchain_core.embeddings import Embeddings
from qdrant_client import QdrantClient, models


@pytest.fixture
def build_corpus(monkeypatch):
    # Image backend chỉ chứa backend/, không chứa scripts/demo của repo.
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    return pytest.importorskip("scripts.demo.build_corpus")


class FakeEmbedder(Embeddings):
    def embed_documents(self, texts):
        return [[1.0, 0.0] if text.startswith("Tiền") else [0.0, 1.0] for text in texts]

    def embed_query(self, text):
        return [1.0, 0.0]


@pytest.fixture
def demo():
    chunks = [
        {"chunk_id": f"00000000-0000-0000-0000-{i:012d}", "doc_id": "doc", "doc_title": "Văn bản",
         "text": text, "provision_ref": f"Điều {i}", "quality_status": "STAGING_NOT_GOLD_APPROVED",
         "sources": [{"doc_id": "doc", "doc_title": "Văn bản", "provision_ref": f"Điều {i}"}]}
        for i, text in enumerate(("Tiền lương", "Nghỉ phép hằng năm", "Kỷ luật lao động"), 1)
    ]
    chunks[1]["sources"].append({"doc_id": "doc-2", "doc_title": "Văn bản 2", "provision_ref": "Điều 9"})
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
        "quality_status": "STAGING_NOT_GOLD_APPROVED", "sources": hybrid[0]["sources"],
        "effective_status": "unknown", "temporal_mode": "current", "as_of": retriever.mode_for("")[1].isoformat(),
        "temporal_reason": None,
    }
    assert [source["doc_id"] for source in explain["sources"]] == ["doc", "doc-2"]
    assert explain["bm25_score"] > 0
    assert hybrid[1]["explain"]["bm25_rank"] is None
    assert hybrid[1]["explain"]["bm25_score"] is None
    assert hybrid[1]["explain"]["rrf_score"] == pytest.approx(1 / 61)


def test_no_match_and_empty_query(demo):
    assert demo.search("XYZ", mode="bm25") == []
    assert demo.search("  ?!") == []
    sparse_only = HybridRetriever(list(demo.chunks.values()))
    assert sparse_only.search("lương", mode="bm25")[0]["explain"]["dense_rank"] is None


@pytest.mark.parametrize("rrf_k", [0, -1])
def test_rrf_k_must_be_positive(rrf_k):
    with pytest.raises(ValueError, match="rrf_k"):
        HybridRetriever([], rrf_k=rrf_k)


def test_index_manifest(demo, tmp_path, monkeypatch):
    # Dùng chính hàm fingerprint với artifact giả, không nạp ONNX.
    class FakeE5(FakeEmbedder, LocalE5):
        size = 2

        def __init__(self):
            self.artifact_hashes = self._artifact_hashes()

    monkeypatch.setattr(retriever, "MODEL_DIR", tmp_path)
    manifest_path = tmp_path / "INDEX_MANIFEST.json"
    monkeypatch.setattr(retriever, "index_manifest_path", lambda _: manifest_path)
    (tmp_path / "model.onnx").write_bytes(b"model A")
    (tmp_path / "tokenizer.json").write_bytes(b"tokenizer A")
    client = demo.store.client
    store = make_store(client, FakeE5(), collection="test_demo")
    chunks = list(demo.chunks.values())
    with pytest.raises(RuntimeError, match="index_qdrant.py"):
        HybridRetriever(chunks, store)
    retriever.write_index_manifest(store, len(chunks))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["point_count"] == len(chunks)
    assert manifest["dimensions"] == 2
    assert manifest["indexed_at"]
    assert HybridRetriever(chunks, store).search("lương")
    with pytest.raises(RuntimeError, match="point_count.*corpus"):
        HybridRetriever(chunks[:-1], store)
    wrong_ids = [*chunks[:-1], {**chunks[-1], "chunk_id": "different"}]
    with pytest.raises(RuntimeError, match="ID trong Qdrant.*corpus"):
        HybridRetriever(wrong_ids, store)
    manifest_path.write_text(json.dumps({**manifest, "dimensions": 3}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="dimensions"):
        HybridRetriever(chunks, store)
    manifest_path.write_text("{", encoding="utf-8")
    with pytest.raises(RuntimeError, match="không hợp lệ"):
        HybridRetriever(chunks, store)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    for artifact in ("model.onnx", "tokenizer.json"):
        path = tmp_path / artifact
        original = path.read_bytes()
        path.write_bytes(b"replacement")
        new_store = make_store(client, FakeE5(), collection="test_demo")
        with pytest.raises(RuntimeError, match=r"SHA-256"):
            HybridRetriever(chunks, new_store)
        path.write_bytes(original)


def test_build_preserves_sources_and_skips_orphans(build_corpus, tmp_path, monkeypatch):
    def record(ident, **fields):
        return {"canonical_id": ident, "record": fields}

    monkeypatch.setattr(build_corpus, "ROOT", tmp_path)
    gold, out = tmp_path / "input", tmp_path / "corpus"
    gold.mkdir()
    data = {
        "CANONICAL_DOCUMENTS": [record("a", title="Văn bản A"), record("b", title="Văn bản B")],
        "LEGAL_PROVISIONS": [record("p-b", document_id="b", article_number=2), record("orphan-p")],
        "RETRIEVAL_CHUNKS": [
            record("c-a", document_id="a", article_number=1, text="Nghỉ  phép"),
            record("c-b", document_id="b", article_number=2, parent_id="p-b", text="Nghỉ phép"),
            record("c-b2", document_id="b", article_number=2, text="Nghỉ phép"),
            record("orphan-c", text="Mất nguồn"),
        ],
        "EVALUATION_DATASET": [record("q1", question="?", expected_doc_ids=["b"]),
                               record("q2", question="?", expected_provision_ids=["p-b"]),
                               record("q3", question="?", expected_chunk_ids=["c-b"])],
    }
    for table in build_corpus.TABLES:
        build_corpus.write_jsonl(gold / f"{table}.jsonl", data.get(table, []))

    stats = build_corpus.build(gold, out)
    assert stats["inputs"]["LEGAL_PROVISIONS"]["missing_document_id"] == 1
    assert stats["inputs"]["RETRIEVAL_CHUNKS"]["missing_document_id"] == 1
    assert all(row["id"] is not None for row in build_corpus.jsonl(out / "kg_nodes.jsonl"))
    assert all(row["source"] and row["target"] for row in build_corpus.jsonl(out / "kg_edges.jsonl"))
    chunk, = build_corpus.jsonl(out / "chunks.jsonl")
    assert [(s['doc_id'], s['provision_ref'], s['effective_status']) for s in chunk['sources']] == [
        ('a', 'Điều 1', 'unknown'), ('b', 'Điều 2', 'unknown'),
    ]
    for case in build_corpus.jsonl(out / "eval.jsonl"):
        assert case["expected_chunk_ids"] == [chunk["chunk_id"]]
        assert "b" in case["expected_doc_ids"]


def test_gold_dir_must_be_inside_repo(build_corpus, tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(build_corpus, "ROOT", root)
    with pytest.raises(ValueError, match="LAWVN_GOLD_DIR"):
        build_corpus.build(root / "..", root / "corpus")
