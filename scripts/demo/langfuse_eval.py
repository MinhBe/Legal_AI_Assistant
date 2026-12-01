"""Đăng holdout lên Langfuse và đo retrieval/citation/refusal trên graph thật."""
import random
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.agentic_demo.generation import cited_ids
from app.agentic_demo.guard import guard
from app.agentic_demo.obs import demo_client
from app.agentic_demo.runtime import graphs, rows

DATASET = "lawvn-holdout-30"
SEED = 73
METRICS = ("retrieval_hit@5", "citation_valid", "refused")


def holdout(cases):
    labeled = sorted((r for r in cases if r["split"] == "holdout" and r["expected_chunk_ids"]),
                     key=lambda r: r["eval_id"])
    return random.Random(SEED).sample(labeled, 30)


def score(result, trace, expected, corpus):
    ranked = next((s["output"]["hits"] for s in trace["spans"] if s["node"] == "retrieve"), [])
    hits = {hit["chunk_id"] for hit in ranked}
    top5 = {hit["chunk_id"] for hit in ranked[:5]}
    refs = result.get("citations", ())
    ids = {ref["chunk_id"] for ref in refs}
    answered = result["status"] == "ok"
    valid = (answered and bool(ids) and ids == set(cited_ids(result.get("answer", ""))) and
             all(ref["chunk_id"] in hits and ref["chunk_id"] in corpus and
                 ref["provision_ref"] == corpus[ref["chunk_id"]]["provision_ref"] for ref in refs))
    return dict(zip(METRICS, map(int, (bool(top5.intersection(expected)), valid, not answered))))


def main():
    client = demo_client()
    if client is None or not client.auth_check():
        print("BLOCKED: Langfuse local chưa bật hoặc chưa xác thực.", file=sys.stderr)
        return 1
    sample = holdout(rows("eval.jsonl"))
    try:
        client.get_dataset(DATASET)
    except Exception as exc:
        if getattr(exc, "status_code", None) != 404:
            raise
        client.create_dataset(DATASET, description=f"30 holdout có nhãn chunk, mẫu cố định seed {SEED}.")
    item_ids = []
    for case in sample:
        item_id = uuid5(NAMESPACE_URL, f"{DATASET}/{case['eval_id']}").hex
        item_ids.append(item_id)
        client.create_dataset_item(DATASET, id=item_id, input={"question": guard(case["question"]).masked_text},
                                   expected_output={"chunk_ids": case["expected_chunk_ids"]})
    items = {item.id: item for item in client.get_dataset(DATASET).items}
    demo = graphs()
    run_name = datetime.now(UTC).strftime("g3-%Y%m%dT%H%M%SZ")
    totals = dict.fromkeys(METRICS, 0)
    links = []
    for index, (case, item_id) in enumerate(zip(sample, item_ids), 1):
        try:
            # Scope riêng theo case: không tái dùng cache để đo retrieval ở mọi lượt.
            result = demo.chat(case["question"], scope=f"eval:{run_name}:{index}", role="evaluator")
            trace_id = result["trace_id"]
            scores = score(result, demo.traces.get(trace_id), case["expected_chunk_ids"], demo.retriever.chunks)
        except Exception as exc:  # noqa: BLE001 - giữ số lượt lỗi, không in payload.
            print(f"{index:02d}/30 ERROR {type(exc).__name__}", flush=True)
            continue
        for name, value in scores.items():
            totals[name] += value
            client.score(name=name, value=value, trace_id=trace_id)
        links.append((item_id, trace_id))
        print(f"{index:02d}/30 {result['status']} " + " ".join(f"{k}={v}" for k, v in scores.items()), flush=True)
    client.flush()
    for item_id, trace_id in links:
        items[item_id].link(None, run_name=run_name, trace_id=trace_id)
    n = len(links)
    print(f"Dataset: {DATASET} | Run: {run_name} | Hoàn tất: {n}/30")
    print(f"{'Chỉ số':<20} {'Số lượt':>10} {'Tỉ lệ':>10}")
    for name, total in totals.items():
        ratio = f"{total/n:.1%}" if n else "—"
        print(f"{name:<20} {f'{total}/{n}':>10} {ratio:>10}")
    return int(n != 30)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001 - chỉ báo loại lỗi tại biên CLI.
        print(f"BLOCKED: eval ({type(exc).__name__})", file=sys.stderr)
        raise SystemExit(1) from None
