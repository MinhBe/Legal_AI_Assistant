"""Cố định holdout, prompt RAG và căn cứ; chỉ đổi artifact Ollama đang sinh."""
import asyncio
import ctypes
import hashlib
import json
import os
import random
import re
import sys
import time
from collections import Counter
from statistics import mean

import httpx
from build_corpus import DEMO, ROOT, jsonl
from langchain_core.messages import AIMessage

sys.path.insert(0, str(ROOT / "backend"))
from app.agentic_demo.generation import rag_input, select_hits, verify
from app.agentic_demo.graph import MIN_RRF, DemoGraphs
from app.agentic_demo.lc import LawRetriever, hit_from_doc, parse_reply
from app.agentic_demo.llm import LOCAL_MODELS
from app.agentic_demo.prompts import demo_prompt
from app.agentic_demo.retriever import HybridRetriever, LocalE5, tokens
from app.agentic_demo.vector_store import open_dense_store

SEED, RAM_LIMIT = 42, 85.0
LOAD_RESERVE_MIB = 2560  # Dự phòng theo đỉnh lúc thử nạp 7B trên máy lab.
REFUSAL = re.compile(r"không\s+(?:có đủ|đủ|(?:có|tìm thấy)\s+căn cứ|thể\s+(?:trả lời|kết luận|xác định))", re.IGNORECASE)
UUID_MARKER = re.compile(r"\[[a-f0-9-]{36}\]", re.IGNORECASE)
OPTIONS = {"num_thread": 4, "temperature": 0, "seed": SEED, "num_ctx": 8192, "num_predict": 320}
OUTPUT = DEMO / "eval/finetune_compare.json"


def ram_status():
    if sys.platform == "win32":
        class Memory(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32), ("total", ctypes.c_uint64),
                        ("available", ctypes.c_uint64), ("other", ctypes.c_uint64 * 5)]
        info = Memory()
        info.length = ctypes.sizeof(info)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
            raise RuntimeError("Không đo được RAM Windows.")
        return info.total, info.available
    if sys.platform.startswith("linux"):
        with open("/proc/meminfo", encoding="ascii") as stream:
            stats = {line.split()[0]: int(line.split()[1]) for line in stream}
        return stats["MemTotal:"] * 1024, stats["MemAvailable:"] * 1024
    raise RuntimeError("Chưa có bộ đo RAM cho hệ điều hành này.")


def prepare():
    raw = {row["canonical_id"]: row["record"] for row in jsonl(DEMO / "input/EVALUATION_DATASET.jsonl")}
    buckets = {True: [], False: []}
    for row in sorted(jsonl(DEMO / "corpus/eval.jsonl"), key=lambda r: r["eval_id"]):
        if row["split"] != "holdout":
            continue
        record = raw[row["eval_id"]]
        label = str(record.get("expected_action") or record.get("expected_behavior") or "").upper()
        kind = str(record.get("test_type") or "").upper()
        abstain = label == "ABSTAIN" or (not label and kind in {"ABSTENTION", "TEMPORAL_ABSTENTION", "MISSING_INFORMATION"})
        if (abstain or (label == "ANSWER" and row["expected_chunk_ids"])) and (ref := record.get("expected_answer")):
            buckets[abstain].append({**row, "reference": ref, "expected_abstain": abstain})
    rng = random.Random(SEED)
    cases = rng.sample(buckets[True], 10) + rng.sample(buckets[False], 30)
    rng.shuffle(cases)
    chunks = list(jsonl(DEMO / "corpus/chunks.jsonl"))
    store, close = open_dense_store(LocalE5(), "qdrant")
    try:
        retriever = HybridRetriever(chunks, store)
        law, prompt = LawRetriever(hybrid=retriever), demo_prompt("chat")
        for case in cases:
            state = DemoGraphs._input(case["question"], "benchmark")
            query, _ = DemoGraphs._guard(state)
            docs = law.invoke(query["query"]) if "query" in query else []
            case["hits"] = select_hits(map(hit_from_doc, docs), MIN_RRF)
            case["question"] = state["masked"]
            case["messages"] = [{"role": {"system": "system", "human": "user"}[m.type], "content": m.content}
                                for m in prompt.format_messages(**rag_input(state["compact"], case["hits"]))]
        return cases, retriever.chunks
    finally:
        close()


def token_f1(answer, reference):
    a, b = Counter(tokens(answer)), Counter(tokens(reference))
    return 2 * sum((a & b).values()) / max(sum(a.values()) + sum(b.values()), 1)


async def request_chat(http, model, messages, memory):
    async def stream():
        start = time.perf_counter()
        last, pieces = {}, []
        async with http.stream("POST", "/api/chat", json={"model": model, "messages": messages, "stream": True,
                               "keep_alive": "2m", "options": OPTIONS}) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                last = json.loads(line)
                if "error" in last:
                    raise RuntimeError("Ollama báo lỗi khi sinh.")
                pieces.append(last.get("message", {}).get("content", ""))
        if not last.get("done"):
            raise RuntimeError("Ollama không hoàn tất câu trả lời.")
        return "".join(pieces), last, time.perf_counter() - start

    task = asyncio.create_task(stream())
    try:
        while not task.done():
            memory.check()
            await asyncio.wait({task}, timeout=0.1)
        memory.check()
        return task.result()
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


class MemoryGate:
    peak = 0.0

    def check(self, reserve_mib=0):
        total, available = ram_status()
        self.peak = max(self.peak, 100 * (1 - available / total))
        headroom_mib = (available - total * (1 - RAM_LIMIT / 100)) / 2**20
        if headroom_mib < reserve_mib:
            raise RuntimeError(f"BLOCKED RAM: còn {headroom_mib:.0f} MiB trước ngưỡng {RAM_LIMIT:.0f}%; "
                               f"cần dự phòng {reserve_mib} MiB.")


def unload(http, tag):
    http.post("/api/generate", json={"model": tag, "keep_alive": 0}).raise_for_status()
    for _ in range(40):
        res = http.get("/api/ps")
        res.raise_for_status()
        if tag not in {row["name"] for row in res.json()["models"]}:
            return True
        time.sleep(0.25)
    raise RuntimeError("Chưa xác nhận được Ollama đã unload model.")


def metadata(http, name):
    response = http.post("/api/show", json={"model": name})
    response.raise_for_status()
    data = response.json()
    modelfile = data.get("modelfile", "")
    return {"tag": name, "details": data["details"], "parameters": data.get("parameters"),
            "blob_sha256": next(iter(re.findall(r"(?m)^FROM .*sha256[:-]([a-f0-9]{64})\s*$", modelfile)), None),
            "adapter_in_modelfile": bool(re.search(r"(?m)^ADAPTER\s", modelfile)),
            "architecture": data["model_info"].get("general.architecture"),
            "gguf_name": data["model_info"].get("general.name")}


def assess(case, text, data, latency, corpus):
    reply, _ = parse_reply(AIMessage(content=text))
    valid = verify(reply, case["hits"], corpus)
    answer = UUID_MARKER.sub("", reply.get("answer", text))
    return {"eval_id": case["eval_id"], "valid_citation": valid is not None, "citations": reply.get("citations"),
            "explicit_abstain": bool(reply.get("citations") == [] and REFUSAL.search(answer)),
            "token_f1": token_f1(answer, case["reference"]), "answer_words": len(tokens(answer)), "answer": answer,
            "latency_s": latency, "output_tokens": data.get("eval_count", 0), "decode_ns": data.get("eval_duration", 0),
            "done_reason": data.get("done_reason")}


def summarize(rows, cases):
    if not rows:
        return {}
    by_id = {c["eval_id"]: c for c in cases}
    positive = [r for r in rows if not by_id[r["eval_id"]]["expected_abstain"]]
    negative = [r for r in rows if by_id[r["eval_id"]]["expected_abstain"]]
    elapsed = sum(r["decode_ns"] for r in rows) / 1e9
    return {"answerable_n": len(positive), "abstention_n": len(negative),
            "valid_citation_rate": mean(r["valid_citation"] for r in positive) if positive else None,
            "correct_abstention_rate": mean(r["explicit_abstain"] for r in negative) if negative else None,
            "token_f1": mean(r["token_f1"] for r in rows), "mean_answer_words": mean(r["answer_words"] for r in rows),
            "mean_latency_s": mean(r["latency_s"] for r in rows),
            "decode_tokens_s": sum(r["output_tokens"] for r in rows) / elapsed if elapsed else None}


def save(report, cases, memory):
    report["peak_sampled_ram_pct"] = round(memory.peak, 3)
    for entry in report["models"].values():
        entry["metrics"] = summarize(entry["rows"], cases)
    outputs = {name: {r["eval_id"]: r["answer"] for r in m["rows"]} for name, m in report["models"].items()}
    first_examples = [c for c in cases if c["expected_abstain"]][:1] + [c for c in cases if not c["expected_abstain"]][:2]
    report["examples"] = [{"eval_id": c["eval_id"], "question": c["question"], "reference": c["reference"],
                           "expected_abstain": c["expected_abstain"],
                           "answers": {name: values.get(c["eval_id"]) for name, values in outputs.items()}}
                          for c in first_examples]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUTPUT.with_suffix(".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(OUTPUT)


async def run_models(http, control, report, cases, corpus, memory):
    for name, tag in LOCAL_MODELS.items():
        memory.check(reserve_mib=LOAD_RESERVE_MIB)
        try:
            for i, case in enumerate(cases, 1):
                text, data, latency = await request_chat(http, tag, case["messages"], memory)
                report["models"][name]["rows"].append(assess(case, text, data, latency, corpus))
                save(report, cases, memory)
                print(f"{name} {i}/{len(cases)} {latency:.2f}s RAM max={memory.peak:.2f}%", flush=True)
        finally:
            report["models"][name]["unloaded"] = unload(control, tag)


async def main():
    os.environ.setdefault("QDRANT_URL", "http://127.0.0.1:6333")
    cases, corpus = prepare()
    report = {"split": "holdout", "seed": SEED, "planned_n": len(cases), "options": OPTIONS, "status": "running",
              "quality_status": "STAGING_NOT_GOLD_APPROVED", "ram_limit_pct": RAM_LIMIT,
              "load_reserve_mib": LOAD_RESERVE_MIB,
              "provenance": "Unverified fine-tune lineage: modelfile and GGUF metadata do not prove QLoRA training.",
              "cases": [{"eval_id": c["eval_id"], "expected_abstain": c["expected_abstain"],
                         "basis_ids": [h["chunk_id"] for h in c["hits"]],
                         "messages_sha256": hashlib.sha256(json.dumps(c["messages"], ensure_ascii=False).encode()).hexdigest()}
                        for c in cases], "models": {}}
    memory = MemoryGate()
    try:
        options = {"base_url": "http://127.0.0.1:11434", "timeout": 120, "trust_env": False}
        with httpx.Client(**options) as control:
            loaded = control.get("/api/ps")
            loaded.raise_for_status()
            if loaded.json()["models"]:
                raise RuntimeError("Ollama đang phục vụ model khác; không tranh RAM hoặc unload model đang dùng.")
            for name, tag in LOCAL_MODELS.items():
                report["models"][name] = {"metadata": metadata(control, tag), "rows": []}
            async with httpx.AsyncClient(**options) as http:
                await run_models(http, control, report, cases, corpus, memory)
            report["status"] = "done"
    except (RuntimeError, httpx.HTTPError) as exc:
        report["status"] = "blocked"
        report["reason"] = str(exc)
        raise SystemExit(str(exc)) from None
    finally:
        save(report, cases, memory)


if __name__ == "__main__":
    asyncio.run(main())
