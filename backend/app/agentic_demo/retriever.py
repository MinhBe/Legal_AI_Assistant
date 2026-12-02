"""Tìm kiếm staging bằng E5 + BM25; giải thích mỗi điểm và hạng dùng trong RRF."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import unicodedata
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from rank_bm25 import BM25Okapi

if TYPE_CHECKING:
    from langchain_core.embeddings import Embeddings
    from langchain_qdrant import QdrantVectorStore
    from qdrant_client import QdrantClient

try:
    from langchain_core.embeddings import Embeddings as _EncoderBase
except ModuleNotFoundError as exc:
    if exc.name != 'langchain_core':
        raise
    _EncoderBase = object  # Cloud không cần adapter giao diện của LangChain.

from .retrieval_types import Chunk, DenseStore, Hit, Mode, tokens
from .temporal import mode_for, temporal_hit

ROOT = Path(__file__).resolve().parents[3]
COLLECTION = "lawvn_agentic_demo_g1"
MODEL_DIR = ROOT / "data/models/semantic-e5-small"
DEFAULT_INDEX_DIR = ROOT / "data/demo/qdrant"
MANIFEST_NAME = "INDEX_MANIFEST.json"
BATCH_SIZE = 32


class LocalE5(_EncoderBase):
    """Dùng đúng artifact ONNX nội bộ, không tự tải model hoặc gọi API."""

    size = 384

    def __init__(self, model_dir: Path | None = None) -> None:
        model_dir = MODEL_DIR if model_dir is None else model_dir
        self.artifact_hashes = self._artifact_hashes(model_dir)
        try:
            import onnxruntime as ort
        except ModuleNotFoundError as exc:
            raise RuntimeError("Model E5 ONNX cần onnxruntime trong .venv; không tự cài runtime.") from exc
        from tokenizers import Tokenizer

        tokenizer_path = model_dir / 'tokenizer.json'
        self.tokenizer = (Tokenizer.from_file(str(tokenizer_path)) if tokenizer_path.is_file()
                          else Tokenizer.from_buffer(gzip.decompress(tokenizer_path.with_suffix('.json.gz').read_bytes())))
        self.tokenizer.enable_truncation(max_length=512)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("<pad>"), pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        model_path = model_dir / 'model.onnx'
        model = (str(model_path) if model_path.is_file()
                 else gzip.decompress(model_path.with_suffix('.onnx.gz').read_bytes()))
        self.session = ort.InferenceSession(model, sess_options=options, providers=['CPUExecutionProvider'])

    @staticmethod
    def _artifact_hashes(model_dir: Path | None = None) -> dict[str, str]:
        model_dir = MODEL_DIR if model_dir is None else model_dir
        hashes = {}
        for name in ("model.onnx", "tokenizer.json"):
            try:
                path = model_dir / name
                with (path.open('rb') if path.is_file() else gzip.open(path.with_name(name + '.gz'), 'rb')) as stream:
                    hashes[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
            except OSError as exc:
                raise RuntimeError(f"Không đọc được artifact E5 {name}.") from exc
        return hashes

    def _embed(self, texts: list[str], prefix: str) -> list[list[float]]:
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

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "passage: ")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "query: ")[0]


def connect_qdrant() -> QdrantClient:
    """Chỉ mở index local do chính máy tạo và kiểm soát: Qdrant local đọc pickle.

    Production dùng Qdrant server qua QDRANT_URL. Manifest không xác thực index local.
    """
    from qdrant_client import QdrantClient

    url = os.getenv("QDRANT_URL")
    if url:
        return QdrantClient(url=url)
    return QdrantClient(path=os.getenv("QDRANT_PATH") or str(DEFAULT_INDEX_DIR))


def make_store(client: QdrantClient, embedder: Embeddings, collection: str = COLLECTION) -> QdrantVectorStore:
    from langchain_qdrant import QdrantVectorStore
    from langchain_qdrant.qdrant import QdrantVectorStoreError
    from qdrant_client import models

    if isinstance(embedder, LocalE5) and not client.collection_exists(collection):
        raise RuntimeError("Chưa có collection Qdrant; chạy lại scripts/demo/index_qdrant.py.")
    try:
        return QdrantVectorStore(client=client, collection_name=collection, embedding=embedder,
                                 distance=models.Distance.COSINE)
    except (QdrantVectorStoreError, ValueError) as exc:
        if not isinstance(embedder, LocalE5):
            raise
        raise RuntimeError("Collection Qdrant không tương thích; chạy lại scripts/demo/index_qdrant.py "
                           "với collection phù hợp.") from exc


def index_manifest_path(client: QdrantClient) -> Path:
    options = client.init_options
    if path := options.get("path"):
        return Path(path).resolve() / MANIFEST_NAME
    # Sidecar riêng cho mỗi server; không dùng nhầm manifest của index local.
    target = str(options.get("url") or options.get("location") or options.get("host"))
    return DEFAULT_INDEX_DIR.parent / "qdrant-server" / hashlib.sha256(target.encode()).hexdigest() / MANIFEST_NAME


def _index_signature(store: QdrantVectorStore, encoder: LocalE5, point_count: int) -> dict[str, object]:
    return {"collection": store.collection_name, "sha256": encoder.artifact_hashes,
            "dimensions": encoder.size, "point_count": point_count}


def write_index_manifest(store: QdrantVectorStore, point_count: int) -> None:
    encoder = store.embeddings
    if not isinstance(encoder, LocalE5):
        raise TypeError("Manifest G1 yêu cầu encoder E5.")
    path = index_manifest_path(store.client)
    path.parent.mkdir(parents=True, exist_ok=True)
    manifest = {**_index_signature(store, encoder, point_count), "indexed_at": datetime.now(UTC).isoformat()}
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _verify_index(store: QdrantVectorStore, encoder: LocalE5, expected_ids: set[str]) -> None:
    advice = "Chạy lại scripts/demo/index_qdrant.py."
    try:
        manifest = json.loads(index_manifest_path(store.client).read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or datetime.fromisoformat(manifest["indexed_at"]).tzinfo is None:
            raise ValueError("Thiếu thời điểm lập index (có múi giờ).")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise RuntimeError(f"INDEX_MANIFEST.json thiếu hoặc không hợp lệ. {advice}") from exc
    signature = _index_signature(store, encoder, len(expected_ids))
    for key, expected in signature.items():
        if manifest.get(key) != expected:
            detail = {"point_count": "point_count không khớp corpus",
                      "sha256": "SHA-256 của model.onnx hoặc tokenizer.json đã đổi"}.get(key, key)
            raise RuntimeError(f"INDEX_MANIFEST.json không khớp ({detail}). {advice}")
    if indexed_ids(store.client, store.collection_name) != expected_ids:
        raise RuntimeError(f"ID trong Qdrant không khớp corpus. {advice}")


def upsert_chunks(store: QdrantVectorStore, chunks: Sequence[Chunk]) -> None:
    """Dùng chunk_id trực tiếp làm point ID để lần chạy lại ghi đè cùng điểm."""
    from langchain_core.documents import Document

    for start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[start:start + BATCH_SIZE]
        docs = [Document(page_content=row["text"], metadata={k: v for k, v in row.items() if k != "text"})
                for row in batch]
        store.add_documents(docs, ids=[row["chunk_id"] for row in batch], batch_size=BATCH_SIZE)


def indexed_ids(client: QdrantClient, collection: str = COLLECTION) -> set[str]:
    offset = None
    result = set()
    while True:
        points, offset = client.scroll(collection, limit=256, offset=offset, with_payload=False, with_vectors=False)
        result.update(str(point.id) for point in points)
        if offset is None:
            return result


class HybridRetriever:
    """Ghép hạng cosine/BM25; kiểm manifest và corpus khi dùng index E5."""

    def __init__(self, chunks: Sequence[Chunk], store: QdrantVectorStore | DenseStore | None = None,
                 candidate_k: int = 50, rrf_k: int = 60) -> None:
        if rrf_k <= 0:
            raise ValueError("rrf_k phải > 0.")
        self.chunks = {r["chunk_id"]: r for r in chunks}
        if store is not None and isinstance(encoder := store.embeddings, LocalE5):
            if hasattr(store, 'verify_index'):
                store.verify_index(encoder, set(self.chunks))
            else:
                _verify_index(store, encoder, set(self.chunks))
        self.ids = sorted(self.chunks)
        self.store = store
        self.candidate_k = candidate_k
        self.rrf_k = rrf_k
        tokenized = [tokens(self.chunks[i]["text"]) for i in self.ids]
        self.term_sets = [set(t) for t in tokenized]
        self.bm25 = BM25Okapi(tokenized) if any(tokenized) else None

    def _rank(self, query, query_tokens, limit, mode, eligible):
        dense, sparse = {}, {}
        if mode != "bm25":
            if self.store is None:
                raise ValueError("Cần vector store cho dense/hybrid.")
            hits = self.store.similarity_search_with_score(unicodedata.normalize("NFC", query), k=limit)
            ordered = sorted(((doc.metadata["chunk_id"], float(score)) for doc, score in hits
                              if doc.metadata["chunk_id"] in eligible),
                             key=lambda hit: (-hit[1], hit[0]))
            dense = {key: (n, score) for n, (key, score) in enumerate(ordered, 1)}
        if mode != "dense" and self.bm25 is not None:
            scores = self.bm25.get_scores(query_tokens)
            query_terms = set(query_tokens)
            matches = (i for i, terms in enumerate(self.term_sets) if terms & query_terms and self.ids[i] in eligible)
            order = sorted(matches, key=lambda i: (-scores[i], self.ids[i]))[:limit]
            sparse = {self.ids[i]: (n, float(scores[i])) for n, i in enumerate(order, 1)}
        return dense, sparse

    def _results(self, query: str, k: int, mode: Mode, temporal_mode: str | None,
                 sparse_query: str | None, temporal_query: str | None = None) -> dict[Mode, list[Hit]]:
        if mode not in {"dense", "bm25", "hybrid"}:
            raise ValueError(f"Chế độ tìm kiếm không hỗ trợ: {mode}")
        query_tokens = tokens(sparse_query if sparse_query is not None else query)
        if k <= 0 or not query_tokens or not self.ids:
            return {"dense": [], "bm25": [], "hybrid": []}
        policy, point = mode_for(query if temporal_query is None else temporal_query, temporal_mode)
        eligible = {key: hit for key, chunk in self.chunks.items() if (hit := temporal_hit(chunk, policy, point))}
        dense, sparse = self._rank(query, query_tokens, max(k, self.candidate_k), mode, eligible)
        selected = dict.fromkeys([*dense, *sparse])
        terms = set(query_tokens)
        result: dict[str, Hit] = {}
        for key in selected:
            dr, ds = dense.get(key, (None, None))
            br, bs = sparse.get(key, (None, None))
            chunk, temporal = eligible[key]
            result[key] = {**chunk, "explain": {**temporal,
                "dense_score": ds, "dense_rank": dr, "bm25_score": bs, "bm25_rank": br,
                "rrf_score": sum(1 / (self.rrf_k + rank) for rank in (dr, br) if rank is not None),
                "matched_terms": sorted(terms.intersection(tokens(chunk["text"]))),
                "provision_ref": chunk["provision_ref"], "quality_status": chunk["quality_status"],
                "sources": chunk["sources"],
            }}
        hybrid = sorted(selected, key=lambda key: (-result[key]["explain"]["rrf_score"], key))
        return {"dense": [result[key] for key in list(dense)[:k]],
                "bm25": [result[key] for key in list(sparse)[:k]],
                "hybrid": [result[key] for key in hybrid[:k]]}

    def rankings(self, query: str, k: int = 10, *, temporal_mode: str | None = None,
                 sparse_query: str | None = None) -> dict[Mode, list[Hit]]:
        return self._results(query, k, "hybrid", temporal_mode, sparse_query)

    def search(self, query: str, k: int = 10, mode: Mode = "hybrid", *, temporal_mode: str | None = None,
               sparse_query: str | None = None, temporal_query: str | None = None) -> list[Hit]:
        return self._results(query, k, mode, temporal_mode, sparse_query, temporal_query)[mode]
