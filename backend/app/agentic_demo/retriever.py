"""Tìm kiếm staging bằng E5 + BM25; giải thích mỗi điểm và hạng dùng trong RRF."""

import os
import re
import unicodedata
from pathlib import Path

import numpy as np
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient, models
from rank_bm25 import BM25Okapi

ROOT = Path(__file__).resolve().parents[3]
COLLECTION = "lawvn_agentic_demo_g1"
MODEL_DIR = ROOT / "data/models/semantic-e5-small"
BATCH_SIZE = 32
TERMS = re.compile(r"[^\W_]+")


def tokens(text):
    return TERMS.findall(unicodedata.normalize("NFC", text).lower())


class LocalE5(Embeddings):
    """Dùng đúng artifact ONNX nội bộ, không tự tải model hoặc gọi API."""

    size = 384

    def __init__(self):
        try:
            import onnxruntime as ort
        except ModuleNotFoundError as exc:
            raise RuntimeError("Model E5 ONNX cần onnxruntime trong .venv; không tự cài runtime.") from exc
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("<pad>"), pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(MODEL_DIR / "model.onnx"), sess_options=options,
                                            providers=["CPUExecutionProvider"])

    def _embed(self, texts, prefix):
        vectors = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = self.tokenizer.encode_batch([prefix + text for text in texts[start:start + BATCH_SIZE]])
            mask = np.asarray([entry.attention_mask for entry in batch], dtype=np.int64)
            inputs = {"input_ids": np.asarray([entry.ids for entry in batch], dtype=np.int64),
                      "attention_mask": mask, "token_type_ids": np.zeros_like(mask)}
            hidden = self.session.run(None, {i.name: inputs[i.name] for i in self.session.get_inputs()})[0]
            if hidden.shape != (*mask.shape, self.size):
                raise RuntimeError("Đầu ra model E5 không đúng dạng token embeddings.")
            pooled = np.einsum("btd,bt->bd", hidden, mask, dtype=np.float32, casting="unsafe")
            pooled /= mask.sum(axis=1, keepdims=True)
            norm = np.linalg.norm(pooled, axis=1, keepdims=True)
            if not np.all(np.isfinite(norm) & (norm > 0)):
                raise RuntimeError("Embedding E5 có chuẩn không hợp lệ.")
            vectors.extend((pooled / norm).tolist())
        return vectors

    def embed_documents(self, texts):
        return self._embed(texts, "passage: ")

    def embed_query(self, text):
        return self._embed([text], "query: ")[0]


def connect_qdrant():
    url = os.getenv("QDRANT_URL")
    if url:
        return QdrantClient(url=url)
    return QdrantClient(path=os.getenv("QDRANT_PATH") or str(ROOT / "data/demo/qdrant"))


def make_store(client, embedder, collection=COLLECTION):
    return QdrantVectorStore(client=client, collection_name=collection, embedding=embedder,
                             distance=models.Distance.COSINE)


def upsert_chunks(store, chunks):
    """Dùng chunk_id trực tiếp làm point ID để lần chạy lại ghi đè cùng điểm."""
    for start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[start:start + BATCH_SIZE]
        docs = [Document(page_content=row["text"], metadata={k: v for k, v in row.items() if k != "text"})
                for row in batch]
        store.add_documents(docs, ids=[row["chunk_id"] for row in batch], batch_size=BATCH_SIZE)


def indexed_ids(client, collection=COLLECTION):
    offset = None
    result = set()
    while True:
        points, offset = client.scroll(collection, limit=256, offset=offset, with_payload=False, with_vectors=False)
        result.update(str(point.id) for point in points)
        if offset is None:
            return result


class HybridRetriever:
    """Ghép theo hạng thay vì cộng điểm cosine và BM25 khác thang đo."""

    def __init__(self, chunks, store=None, candidate_k=50, rrf_k=60):
        self.chunks = {r["chunk_id"]: r for r in chunks}
        self.ids = sorted(self.chunks)
        self.store = store
        self.candidate_k = candidate_k
        self.rrf_k = rrf_k
        tokenized = [tokens(self.chunks[i]["text"]) for i in self.ids]
        self.term_sets = [set(t) for t in tokenized]
        self.bm25 = BM25Okapi(tokenized) if any(tokenized) else None

    def _rank(self, query, query_tokens, limit, mode):
        dense, sparse = {}, {}
        if mode != "bm25":
            if self.store is None:
                raise ValueError("Cần QdrantVectorStore cho dense/hybrid.")
            hits = self.store.similarity_search_with_score(unicodedata.normalize("NFC", query), k=limit)
            ordered = sorted(((doc.metadata["chunk_id"], float(score)) for doc, score in hits),
                             key=lambda hit: (-hit[1], hit[0]))
            dense = {key: (n, score) for n, (key, score) in enumerate(ordered, 1)}
        if mode != "dense" and self.bm25 is not None:
            scores = self.bm25.get_scores(query_tokens)
            query_terms = set(query_tokens)
            matches = (i for i, terms in enumerate(self.term_sets) if terms & query_terms)
            order = sorted(matches, key=lambda i: (-scores[i], self.ids[i]))[:limit]
            sparse = {self.ids[i]: (n, float(scores[i])) for n, i in enumerate(order, 1)}
        return dense, sparse

    def _results(self, query, k, mode):
        if mode not in {"dense", "bm25", "hybrid"}:
            raise ValueError(f"Chế độ tìm kiếm không hỗ trợ: {mode}")
        query_tokens = tokens(query)
        if k <= 0 or not query_tokens or not self.ids:
            return {name: [] for name in ("dense", "bm25", "hybrid")}
        dense, sparse = self._rank(query, query_tokens, max(k, self.candidate_k), mode)
        selected = dict.fromkeys([*dense, *sparse])
        terms = set(query_tokens)
        result = {}
        for key in selected:
            dr, ds = dense.get(key, (None, None))
            br, bs = sparse.get(key, (None, None))
            chunk = self.chunks[key]
            result[key] = {**chunk, "explain": {
                "dense_score": ds, "dense_rank": dr, "bm25_score": bs, "bm25_rank": br,
                "rrf_score": sum(1 / (self.rrf_k + rank) for rank in (dr, br) if rank is not None),
                "matched_terms": sorted(terms.intersection(tokens(chunk["text"]))),
                "provision_ref": chunk["provision_ref"], "quality_status": chunk["quality_status"],
            }}
        hybrid = sorted(selected, key=lambda key: (-result[key]["explain"]["rrf_score"], key))
        return {name: [result[key] for key in list(order)[:k]]
                for name, order in (("dense", dense), ("bm25", sparse), ("hybrid", hybrid))}

    def rankings(self, query, k=10):
        """Trả ba bảng xếp hạng nhưng chỉ chạy mỗi nhánh truy xuất một lần."""
        return self._results(query, k, "hybrid")

    def search(self, query, k=10, mode="hybrid"):
        return self._results(query, k, mode)[mode]
