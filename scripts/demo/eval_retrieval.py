"""Đo retrieval trên cùng tập câu hỏi có nhãn chunk, không đo đúng/sai pháp lý."""

import argparse
import json
import sys
from time import perf_counter

from build_corpus import DEMO, ROOT, jsonl

sys.path.insert(0, str(ROOT / "backend"))

from app.agentic_demo.retriever import (  # noqa: E402
    COLLECTION, HybridRetriever, LocalE5, connect_qdrant, indexed_ids, make_store,
)


def scores(results, expected):
    retrieved = [row["chunk_id"] for row in results]
    return (len(expected.intersection(retrieved[:5])) / len(expected),
            len(expected.intersection(retrieved[:10])) / len(expected),
            next((1 / rank for rank, key in enumerate(retrieved[:10], 1) if key in expected), 0.0))


def evaluate(retriever, cases, mode):
    totals = {name: [0.0, 0.0, 0.0] for name in (("bm25",) if mode == "bm25" else ("dense", "bm25", "hybrid"))}
    for case in cases:
        question = case["question"]
        expected = set(case["expected_chunk_ids"])
        ranked = (retriever.rankings(question, k=10) if mode == "all"
                  else {"bm25": retriever.search(question, k=10, mode="bm25")})
        for name, results in ranked.items():
            for index, score in enumerate(scores(results, expected)):
                totals[name][index] += score
    metrics = dict.fromkeys(("dense", "bm25", "hybrid"))
    for name, values in totals.items():
        metrics[name] = dict(zip(("recall@5", "recall@10", "mrr@10"), (x / len(cases) for x in values)))
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", default="holdout")
    parser.add_argument("--mode", choices=("all", "bm25"), default="all")
    args = parser.parse_args()
    start = perf_counter()
    chunks = list(jsonl(DEMO / "corpus/chunks.jsonl"))
    split = [row for row in jsonl(DEMO / "corpus/eval.jsonl") if row["split"] == args.split]
    cases = [row for row in split if row["expected_chunk_ids"]]
    if not split or not cases:
        raise RuntimeError(f"Split {args.split!r} không có câu hỏi với nhãn chunk đo được.")
    if args.mode == "all":
        encoder = LocalE5()
        client = connect_qdrant()
        try:
            if not client.collection_exists(COLLECTION) or indexed_ids(client) != {row["chunk_id"] for row in chunks}:
                raise RuntimeError("Index không khớp corpus; chạy index_qdrant.py trước.")
            metrics = evaluate(HybridRetriever(chunks, make_store(client, encoder)), cases, args.mode)
        finally:
            client.close()
    else:
        metrics = evaluate(HybridRetriever(chunks), cases, args.mode)

    report = {
        "split": args.split, "mode": args.mode, "quality_status": "STAGING_NOT_GOLD_APPROVED",
        "queries_total": len(split), "queries_scored": len(cases),
        "queries_without_resolved_chunk_labels": len(split) - len(cases),
        "queries_with_unmapped_explicit_chunk_ids": sum(bool(r["unmapped_explicit_chunk_ids"]) for r in split),
        "metric_scope": "Macro metrics over resolved chunk labels only; not legal accuracy or abstention.",
        "elapsed_s": round(perf_counter() - start, 3), "metrics": metrics,
    }
    output = DEMO / "eval/retrieval_eval.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=2)
    output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        sys.exit(str(exc))
