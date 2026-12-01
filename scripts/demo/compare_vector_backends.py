"""Đo cùng holdout và cùng BM25/RRF để cô lập khác biệt giữa hai dense store."""
import argparse
import json
import os
import sys
from pathlib import Path
from time import perf_counter

import httpx
import numpy as np
from build_corpus import DEMO, ROOT, jsonl
from eval_retrieval import scores

sys.path.insert(0, str(ROOT / "backend"))

from app.agentic_demo.pg_store import DENSE_SQL, _vector
from app.agentic_demo.retriever import COLLECTION, HybridRetriever, LocalE5
from app.agentic_demo.vector_store import open_dense_store


def qdrant_size(store, collection_dir):
    info = store.client.get_collection(COLLECTION)
    out = {"points": info.points_count, "indexed_vectors": info.indexed_vectors_count,
           "method": "collection_files_apparent_bytes", "collection_bytes": None}
    if collection_dir is None and (local_path := store.client.init_options.get("path")):
        collection_dir = Path(local_path) / "collection" / COLLECTION
    if collection_dir is not None and collection_dir.is_dir():
        out["collection_bytes"] = sum(p.stat().st_size for p in collection_dir.rglob("*") if p.is_file())
    else:
        out["method"] = "telemetry: logical vectors/payloads only, excluding overhead, not disk size"
        try:
            url = store.client.init_options["url"].rstrip("/")
            response = httpx.get(f"{url}/telemetry", params={"details_level": 3}, timeout=10)
            response.raise_for_status()
            collection = next(c for c in response.json()["result"]["collections"]["collections"]
                              if c["id"] == COLLECTION)
            shards = [shard["local"] for shard in collection["shards"]]
            for key in ("vectors_size_bytes", "payloads_size_bytes"):
                out[key] = sum(shard[key] for shard in shards)
        except (KeyError, TypeError, StopIteration, httpx.HTTPError):
            out["method"] = "size unavailable"
    return out


def pgvector_size(store, query, candidate_k):
    total, hnsw, gin, indexes = store.db.execute("""SELECT pg_total_relation_size('agentic_demo.chunks'),
        pg_relation_size('agentic_demo.chunks_embedding_hnsw'), pg_relation_size('agentic_demo.chunks_text_gin'),
        pg_indexes_size('agentic_demo.chunks')""").fetchone()
    vector = _vector(store.embeddings.embed_query(query))
    plan = store.db.execute("EXPLAIN (FORMAT JSON) " + DENSE_SQL, (vector, candidate_k)).fetchone()[0][0]["Plan"]
    return {"collection_bytes": total, "hnsw_bytes": hnsw, "gin_bytes": gin, "all_indexes_bytes": indexes,
            "method": "pg_total_relation_size (heap, TOAST, indexes); index sizes via pg_relation_size",
            "dense_plan_example": plan}


def measure(retriever, cases, mode):
    for case in cases[:5]:
        retriever.search(case["question"], k=10, mode=mode)
    times, values = [], []
    for case in cases:
        start = perf_counter()
        hits = retriever.search(case["question"], k=10, mode=mode)
        times.append((perf_counter() - start) * 1000)
        values.append(scores(hits, set(case["expected_chunk_ids"])))
    return {**dict(zip(("recall@5", "recall@10", "mrr@10"), np.mean(values, axis=0).tolist())),
            **dict(zip(("latency_p50_ms", "latency_p95_ms"), np.percentile(times, (50, 95)).tolist())),
            "per_query_ms": {case["eval_id"]: round(ms, 3) for case, ms in zip(cases, times)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qdrant-collection-dir", type=Path, help="Thư mục collection khi đo dung lượng file server.")
    args = parser.parse_args()
    os.environ.setdefault("QDRANT_URL", "http://127.0.0.1:6333")
    chunks = list(jsonl(DEMO / "corpus/chunks.jsonl"))
    holdout = [case for case in jsonl(DEMO / "corpus/eval.jsonl") if case["split"] == "holdout"]
    cases = [case for case in holdout if case["expected_chunk_ids"]]
    if not cases:
        raise RuntimeError("Holdout không có nhãn chunk.")
    encoder = LocalE5()
    out = {"split": "holdout", "queries_total": len(holdout), "queries_scored": len(cases),
           "quality_status": "STAGING_NOT_GOLD_APPROVED", "dimensions": encoder.size, "sha256": encoder.artifact_hashes,
           "measurement": "Macro metrics; serial end-to-end incl. E5; 5 warmups per backend/mode; shared corpus BM25/RRF",
           "backends": {}}
    for backend in ("qdrant", "pgvector"):
        store, close = open_dense_store(encoder, backend)
        try:
            retriever = HybridRetriever(chunks, store)
            size = (qdrant_size(store, args.qdrant_collection_dir) if backend == "qdrant"
                    else pgvector_size(store, cases[0]["question"], retriever.candidate_k))
            metrics = {mode: measure(retriever, cases, mode) for mode in ("dense", "hybrid")}
            out["backends"][backend] = {"size": size, "metrics": metrics}
        finally:
            close()
    path = DEMO / "eval/vector_backends.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    print(f"{path.relative_to(ROOT)}: {len(cases)}/{len(holdout)} truy vấn có nhãn")


if __name__ == "__main__":
    main()
