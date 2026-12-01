"""Điều phối hai luồng có căn cứ; chỉ gọi mô hình sau guard và ngưỡng truy xuất."""
from __future__ import annotations

from math import isfinite
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from app.agent.guard import filter_chunks, looks_like_injection

from .cache import DemoCache
from .generation import NOTICE, draft_template, generate, verify
from .guard import GuardResult, guard, sanitize
from .tracing import Trace, TraceStore, token_usage

BLOCKED = "Xin lỗi, mình không thể xử lý yêu cầu này. Bạn có thể hỏi lại về pháp luật lao động."
INSUFFICIENT = "Không đủ căn cứ trong kho demo để trả lời yêu cầu này."
MIN_RRF = 0.022  # Cần giao thoa hai nhánh ở RRF k=60; đây không phải xác suất đúng.


class State(TypedDict, total=False):
    question: str
    scope: str
    trace: Trace
    guard_result: GuardResult
    hits: list[dict]
    result: dict
    prepared_cache: tuple | None
    instruction: str
    candidate: dict


class DemoGraphs:
    def __init__(self, retriever, llm, trace_dir: Path, *, cache=None, min_rrf=MIN_RRF):
        self.retriever, self.llm, self.min_rrf = retriever, llm, min_rrf
        self.cache = cache if cache is not None else DemoCache()
        self.traces = TraceStore(trace_dir)
        self.chat_graph = self._chat_graph()
        self.draft_graph = self._draft_graph()

    @staticmethod
    def _builder(nodes):
        graph = StateGraph(State)
        for name, node in nodes.items():
            def traced(state, name=name, node=node):
                return state["trace"].wrap(name, node)(state)
            graph.add_node(name, traced)
        return graph

    def _chat_graph(self):
        graph = self._builder({"guard": self._guard, "cache_lookup": self._lookup,
                               "retrieve": self._retrieve, "answer": self._answer, "cache_write": self._write})
        graph.add_edge(START, "guard")
        graph.add_conditional_edges("guard", self._continue, {True: "cache_lookup", False: END})
        graph.add_conditional_edges("cache_lookup", self._continue, {True: "retrieve", False: END})
        graph.add_edge("retrieve", "answer")
        graph.add_edge("answer", "cache_write")
        graph.add_edge("cache_write", END)
        return graph.compile()

    def _draft_graph(self):
        graph = self._builder({"guard": self._guard, "pick_skill_or_template": self._pick,
                               "retrieve_basis": self._retrieve, "draft": self._draft,
                               "self_check": self._check})
        graph.add_edge(START, "guard")
        graph.add_conditional_edges("guard", self._continue, {True: "pick_skill_or_template", False: END})
        graph.add_edge("pick_skill_or_template", "retrieve_basis")
        graph.add_edge("retrieve_basis", "draft")
        graph.add_edge("draft", "self_check")
        graph.add_edge("self_check", END)
        return graph.compile()

    @staticmethod
    def _continue(state):
        return not state.get("result")

    def _run(self, graph, kind, question, scope=""):
        trace = Trace(self.traces, kind)
        status = "error"
        try:
            # LangSmith tự động không được thu state chứa câu hỏi nguyên gốc.
            with tracing_context(enabled=False):
                state = graph.invoke({"question": question, "scope": scope, "trace": trace})
            result = state["result"]
            status = result["status"]
            if kind == "draft" and status == "blocked":
                result = {"status": status, "markdown": result["answer"], "basis": []}
            return {**result, "trace_id": trace.id}
        finally:
            trace.finish(status)

    def chat(self, question: str, scope="direct"):
        return self._run(self.chat_graph, "chat", question, scope)

    def draft(self, question: str):
        return self._run(self.draft_graph, "draft", question)

    @staticmethod
    def _guard(state):
        result = guard(state["question"])
        output = {"question": "", "guard_result": result}
        if result.action == "block":
            output["result"] = {"status": "blocked", "answer": BLOCKED, "citations": []}
        return output, {"action": result.action, "reasons": result.reasons, "keyword_count": len(result.keywords),
                        "tokens_before": result.tokens_before, "tokens_after": result.tokens_after,
                        "token_counts_estimated": True}

    def _lookup(self, state):
        result = state["guard_result"]
        if result.action != "allow" or not result.compact_query:
            return {}, {"cache": "miss", "bypass": "masked_or_empty"}
        prepared = self.cache.prepare(result.masked_text, state["scope"])
        found, candidate = self.cache.lookup(prepared)
        if found:
            return {"result": found}, {"cache": "hit", "usage": token_usage()}
        return {"prepared_cache": prepared}, {"cache": "miss", "semantic_candidate": candidate}

    @staticmethod
    def _explain(hit):
        explain = dict(hit["explain"])
        if "matched_terms" in explain:
            explain["matched_terms"] = [sanitize(term) for term in explain["matched_terms"]]
        return {"chunk_id": hit["chunk_id"], "explain": explain}

    def _retrieve(self, state):
        compact = state["guard_result"].compact_query
        raw = self.retriever.search(compact, k=6) if compact else []
        safe, _ = filter_chunks(raw)
        safe = [hit for hit in safe if not looks_like_injection(hit["text"])]
        hits = []
        for hit in safe:
            score = hit["explain"].get("rrf_score")
            if isinstance(score, (int, float)) and isfinite(score) and score >= self.min_rrf:
                hits.append(hit)
        return {"hits": hits}, {"min_rrf_score": self.min_rrf, "hits": [self._explain(hit) for hit in hits],
                                "retrieved": len(raw), "dropped_unsafe": len(raw) - len(safe)}

    def _answer(self, state):
        verified, usage = (generate(self.llm, state, state["trace"], "answer", self.retriever.chunks)
                           if state["hits"] else (None, token_usage()))
        result = ({"status": "ok", "answer": verified[0], "citations": verified[1], "notice": NOTICE}
                  if verified else {"status": "insufficient_basis", "answer": INSUFFICIENT, "citations": []})
        return {"result": result}, {"status": result["status"], "citations": result["citations"],
                                    "answer_chars": len(result["answer"]), "usage": usage}

    def _write(self, state):
        if state.get("prepared_cache") and state["result"]["status"] == "ok":
            self.cache.write(state["prepared_cache"], state["result"])
            return {}, {"cache": "write"}
        return {}, {"cache": "miss", "write_skipped": True}

    @staticmethod
    def _pick(state):
        kind, instruction = draft_template(state["guard_result"].masked_text)
        return {"instruction": instruction}, {"template": kind}

    def _draft(self, state):
        candidate, usage = (generate(self.llm, state, state["trace"], "draft", self.retriever.chunks)
                            if state["hits"] else ({}, token_usage()))
        return {"candidate": candidate}, {"usage": usage, "candidate": bool(candidate)}

    def _check(self, state):
        verified = verify(state["candidate"], state["hits"], self.retriever.chunks)
        result = ({"status": "ok", "markdown": "# Bản nháp — cần luật sư duyệt\n\n" + verified[0],
                   "basis": verified[1], "notice": NOTICE}
                  if verified else {"status": "insufficient_basis", "markdown": INSUFFICIENT, "basis": []})
        return {"result": result}, {"status": result["status"], "basis": result["basis"],
                                    "markdown_chars": len(result["markdown"])}

    def rag_debug(self, question):
        trace = Trace(self.traces, "rag_debug")
        status = "error"
        try:
            output = trace.wrap("guard", self._guard)({"question": question})
            result = output["guard_result"]
            if result.action == "block":
                status = "blocked"
                return {"status": status, "trace_id": trace.id, "hits": []}

            def search(state):
                query = state["guard_result"].compact_query
                hits = self.retriever.search(query, k=10) if query else []
                explained = [self._explain(hit) for hit in hits]
                return {"hits": explained}, {"hits": explained}

            found = trace.wrap("retrieve", search)(output)
            status = "ok"
            return {**found, "trace_id": trace.id, "status": status}
        finally:
            trace.finish(status)
