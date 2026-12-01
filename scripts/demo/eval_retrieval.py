"""Đo retrieval trên cùng tập câu hỏi có nhãn chunk, không đo đúng/sai pháp lý."""

import argparse
import json
import sys
from time import perf_counter

from build_corpus import DEMO, ROOT, jsonl

sys.path.insert(0, str(ROOT / "backend"))

from app.agentic_demo.retriever import (
    HybridRetriever,
    LocalE5,
    connect_qdrant,
    make_store,
)


def scores(results, expected):
    retrieved = [row["chunk_id"] for row in results]
    return (len(expected.intersection(retrieved[:5])) / len(expected),
            len(expected.intersection(retrieved[:10])) / len(expected),
            next((1 / rank for rank, key in enumerate(retrieved[:10], 1) if key in expected), 0.0))


def evaluate(retriever, cases, mode, temporal_mode=None):
    totals = {name: [0.0, 0.0, 0.0] for name in (("bm25",) if mode == "bm25" else ("dense", "bm25", "hybrid"))}
    stale = dict.fromkeys(totals, 0)
    for case in cases:
        question = case["question"]
        expected = set(case["expected_chunk_ids"])
        ranked = (retriever.rankings(question, k=10, temporal_mode=temporal_mode) if mode == "all"
                  else {"bm25": retriever.search(question, k=10, mode="bm25", temporal_mode=temporal_mode)})
        for name, results in ranked.items():
            stale[name] += int(any(row.get('effective_status') == 'superseded' for row in results[:5]))
            for index, score in enumerate(scores(results, expected)):
                totals[name][index] += score
    metrics = dict.fromkeys(("dense", "bm25", "hybrid"))
    for name, values in totals.items():
        metrics[name] = dict(zip(("recall@5", "recall@10", "mrr@10"), (x / len(cases) for x in values)))
        metrics[name]['queries_top5_superseded'] = stale[name]
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", default="holdout")
    parser.add_argument("--mode", choices=("all", "bm25"), default="all")
    parser.add_argument("--compare-temporal", action="store_true")
    args = parser.parse_args()
    start = perf_counter()
    chunks = list(jsonl(DEMO / "corpus/chunks.jsonl"))
    split = [row for row in jsonl(DEMO / "corpus/eval.jsonl") if row["split"] == args.split]
    cases = [row for row in split if row["expected_chunk_ids"]]
    if not split or not cases:
        raise RuntimeError(f"Split {args.split!r} không có câu hỏi với nhãn chunk đo được.")
    def measure(retriever):
        if args.compare_temporal:
            return {policy: evaluate(retriever, cases, args.mode, policy) for policy in ('all', 'current')}
        return evaluate(retriever, cases, args.mode)

    if args.mode == "all":
        encoder = LocalE5()
        client = connect_qdrant()
        try:
            # Dùng cùng cổng kiểm manifest/ID như retriever runtime trước khi chấm dense/hybrid.
            metrics = measure(HybridRetriever(chunks, make_store(client, encoder)))
        finally:
            client.close()
    else:
        metrics = measure(HybridRetriever(chunks))

    report = {
        "split": args.split, "mode": args.mode, "quality_status": "STAGING_NOT_GOLD_APPROVED",
        "queries_total": len(split), "queries_scored": len(cases),
        "queries_without_resolved_chunk_labels": len(split) - len(cases),
        "queries_with_unmapped_explicit_chunk_ids": sum(bool(r["unmapped_explicit_chunk_ids"]) for r in split),
        "metric_scope": "Macro metrics over resolved chunk labels only; not legal accuracy or abstention.",
        "elapsed_s": round(perf_counter() - start, 3), "metrics": metrics,
    }
    output = DEMO / ('eval/r2_temporal_eval.json' if args.compare_temporal else 'eval/retrieval_eval.json')
    output.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=2)
    output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        sys.exit(str(exc))
