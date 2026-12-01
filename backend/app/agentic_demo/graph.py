"""Hai đồ thị giữ checkpoint theo phiên; chỉ đưa nội dung đã lọc vào state."""
from __future__ import annotations

import re
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import TypedDict
from uuid import uuid4

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command
from langsmith import tracing_context

from . import generation
from .cache import DemoCache
from .debug_data import question_key, rag_debug
from .draft_agent import DraftAgent
from .generation import INSUFFICIENT, NOTICE, safe_markdown, verify
from .guard import guard
from .lc import LawRetriever, answer_chain, hit_from_doc, law_tools
from .llm import ModelChoice, local_chat_model
from .obs import remote_run
from .temporal import mode_for
from .tracing import Trace, TraceStore, graph_stream, token_usage

BLOCKED = "Xin lỗi, mình không thể xử lý yêu cầu này. Bạn có thể hỏi lại về pháp luật lao động."
MIN_RRF = 0.022  # Ngưỡng RRF, không phải xác suất đúng.
_FOLLOW_UP = re.compile(r"\b(vậy|đó|này|trường hợp ấy|nếu thế|còn nếu)\b", re.IGNORECASE)


class State(TypedDict, total=False):
    masked: str
    compact: str
    guard_data: dict
    previous_query: str
    query: str
    contextual: bool
    scope: str
    hits: list[dict]
    result: dict
    prepared_cache: tuple | None
    model: ModelChoice | None
    messages: list
    steps: int
    candidate: dict
    trace_id: str
    question_key: str


class RunContext(TypedDict):
    trace: Trace


class DemoGraphs:
    def __init__(self, retriever, llm, trace_dir: Path, *, cache=None, min_rrf=MIN_RRF, neighbors=None,
                 chat_checkpointer=None, draft_checkpointer=None, draft_llm=None):
        self.retriever, self.llm, self.min_rrf = retriever, llm, min_rrf
        self.law = LawRetriever(hybrid=retriever)
        self.cache = cache if cache is not None else DemoCache()
        self.traces = TraceStore(trace_dir)
        self._locks = [Lock() for _ in range(32)]
        self.chat_graph = self._chat_graph(chat_checkpointer or MemorySaver())
        self.draft_agent = DraftAgent(draft_llm if draft_llm is not None else llm, retriever,
                                      law_tools(self.law, neighbors or (lambda _: None)), min_rrf)
        self.draft_graph = self.build_draft(draft_checkpointer or MemorySaver())

    def build_draft(self, checkpointer):
        return self.draft_agent.build(self._builder, self._guard, checkpointer)

    @staticmethod
    def _builder(nodes):
        graph = StateGraph(State, context_schema=RunContext)

        def instrument(name, node):
            def traced(state, runtime: Runtime[RunContext]):
                trace = (runtime.context or {}).get("trace")
                return trace.wrap(name, node, runtime.stream_writer)(state) if trace else node(state)[0]
            return traced

        for name, node in nodes.items():
            graph.add_node(name, instrument(name, node))
        return graph

    def _chat_graph(self, checkpointer, *, builder=None):
        graph = (builder or self._builder)({"guard": self._guard, "cache_lookup": self._lookup,
                               "retrieve": self._retrieve, "answer": self._answer, "cache_write": self._write})
        graph.add_edge(START, "guard")
        def should_continue(state):
            return not state.get("result")
        graph.add_conditional_edges("guard", should_continue, {True: "cache_lookup", False: END})
        graph.add_conditional_edges("cache_lookup", should_continue, {True: "retrieve", False: END})
        graph.add_edge("retrieve", "answer")
        graph.add_edge("answer", "cache_write")
        graph.add_edge("cache_write", END)
        return graph.compile(checkpointer=checkpointer)

    @staticmethod
    def _input(question, scope):
        # Guard chạy tại biên trước callback/checkpoint; node guard ghi quyết định và rẽ nhánh.
        decision = guard(question)
        summary = {"action": decision.action, "reasons": decision.reasons, "keyword_count": len(decision.keywords),
                   "tokens_before": decision.tokens_before, "tokens_after": decision.tokens_after,
                   "guard_terms_lost": decision.guard_terms_lost, "token_counts_estimated": True}
        # Không checkpoint danh tính người dùng; chỉ giữ băm để phân vùng cache/checkpoint.
        return {"masked": decision.masked_text, "compact": decision.compact_query, "guard_data": summary,
                "scope": sha256(scope.encode()).hexdigest(), "query": "", "contextual": False, "result": {},
                "prepared_cache": None, "hits": [], "messages": [], "steps": 0,
                "question_key": question_key(generation.sanitize(question))}

    @staticmethod
    def thread_config(scope, thread_id):
        key = sha256(f"{scope}\0{thread_id}".encode()).hexdigest()
        return {"configurable": {"thread_id": key}}

    def _events(self, graph, kind, data, scope, thread_id, role, live=False):
        # Thread nội bộ phân vùng bằng principal, không dùng tên tài khoản trong telemetry.
        config = {**self.thread_config(scope, thread_id), "run_name": f"lawvn_{kind}"}
        key = config["configurable"]["thread_id"]
        trace = Trace(self.traces, kind)
        if isinstance(data, dict):
            data['trace_id'] = trace.id
        review_missing = {"status": "no_pending_review", "basis": []}
        with self._locks[int(key[:4], 16) % len(self._locks)], tracing_context(enabled=False):
            if isinstance(data, Command):
                checkpoint = graph.get_state(config)
                if "review" not in checkpoint.next:
                    yield {"result": {**review_missing, "thread_id": thread_id}}
                    return
                approved, markdown = data.resume["approved"], data.resume["markdown"]
                allowed = {hit["chunk_id"] for hit in checkpoint.values["hits"]}
                invalid = bool(approved and markdown is not None and set(generation.cited_ids(markdown)) - allowed)
                safe = safe_markdown(markdown, allowed) if approved and markdown is not None and not invalid else None
                data = Command(resume={"approved": approved, "markdown": safe, "invalid_citations": invalid})
            remote, callbacks = remote_run(trace.id, kind, thread_id, role)
            config["callbacks"] = callbacks
            status = "error"
            try:
                state, pending = {}, None
                for mode, update in graph_stream(graph, data, config, trace, live):
                    if mode == "values":
                        state = update
                    elif mode == "interrupt":
                        pending = update
                        yield {"node": "review", "interrupted": True}
                    else:
                        yield update
                result = pending or state["result"]
                status = result["status"]
                if kind == "draft" and status == "blocked":
                    result = {"status": status, "markdown": result["answer"], "basis": []}
            finally:
                trace.finish(status, remote)
        yield {"result": {**result, "trace_id": trace.id, "thread_id": thread_id}}

    def stream_events(self, question, *, thread_id=None, scope="direct", role="user", draft=False, live=False, model=None):
        graph, kind = (self.draft_graph, "draft") if draft else (self.chat_graph, "chat")
        # Bản nháp mới luôn có thread riêng; tránh ghi đè một interrupt đang chờ.
        thread_id = uuid4().hex if draft else thread_id or uuid4().hex
        data = {**self._input(question, scope), "model": model}
        return self._events(graph, kind, data, scope, thread_id, role, live=live)

    @staticmethod
    def _result(events):
        for event in events:
            if "result" in event:
                return event["result"]
        raise RuntimeError("Đồ thị không có kết quả")

    def chat(self, question, scope="direct", thread_id=None, role="user", model=None):
        return self._result(self.stream_events(question, thread_id=thread_id, scope=scope, role=role, model=model))

    def draft(self, question, scope="direct", role="lawyer"):
        return self._result(self.stream_events(question, scope=scope, role=role, draft=True))

    def resume_draft(self, thread_id, approved, markdown=None, scope="direct", role="lawyer"):
        command = Command(resume={"approved": approved, "markdown": markdown})
        return self._result(self._events(self.draft_graph, "draft", command, scope, thread_id, role))

    @staticmethod
    def _guard(state):
        summary = state["guard_data"]
        if summary["action"] == "block":
            return {"result": {"status": "blocked", "answer": BLOCKED, "citations": []}}, summary
        compact, previous = state["compact"], state.get("previous_query", "")
        contextual = bool(previous and 0 < len(compact.split()) <= 20 and _FOLLOW_UP.search(state["masked"]))
        query = f"{previous} {compact}" if contextual else compact
        return {"query": query, "contextual": contextual}, {**summary, "used_history": contextual}

    def _lookup(self, state):
        if state.get("model"):
            return {}, {"cache": "miss", "bypass": "model_override"}
        if state["guard_data"]["action"] != "allow" or not state["query"] or state["contextual"]:
            return {}, {"cache": "miss", "bypass": "masked_contextual_or_empty"}
        policy, point = mode_for(state['query'])
        prepared = self.cache.prepare(state['masked'], f'{state["scope"]}:{policy}:{point}')
        found, candidate = self.cache.lookup(prepared)
        if found:
            source = found.pop('_basis_trace_id', None)
            return {'result': found, 'previous_query': state['compact']}, {
                'cache': 'hit', 'usage': token_usage(), 'basis_trace_id': source}
        return {"prepared_cache": prepared}, {"cache": "miss", "semantic_candidate": candidate}

    def _retrieve(self, state):
        ranked = self.law.model_copy(update={'k': 50}).invoke(state['query'])
        raw = [hit_from_doc(doc) for doc in ranked[:self.law.k]]
        hits = generation.select_hits(raw, self.min_rrf)
        return {'hits': hits}, {'min_rrf_score': self.min_rrf, 'hits': [
            {key: h[key] for key in ('chunk_id', 'provision_ref', 'explain')} for h in raw],
            'accepted': len(hits), 'top_k': self.law.k,
            'ranked_chunk_ids': [doc.metadata['chunk_id'] for doc in ranked]}

    def _answer(self, state):
        verified, usage, reply = None, token_usage(), {}
        if state["hits"]:
            question = state["compact"]
            if state["contextual"]:
                question = f"{question}\nNgữ cảnh lượt trước: {state['previous_query']}"
            model = local_chat_model(choice) if (choice := state.get("model")) else self.llm
            reply, usage = answer_chain(model).invoke(generation.rag_input(question, state["hits"]))
            verified = verify(reply, state["hits"], self.retriever.chunks)
        result = ({"status": "ok", "answer": verified[0], "citations": verified[1], "notice": NOTICE}
                  if verified else {"status": "insufficient_basis", "answer": INSUFFICIENT, "citations": []})
        updates = {"result": result}
        if verified and not state["contextual"]:
            updates["previous_query"] = state["compact"]
        return updates, {'status': result['status'], 'citations': result['citations'], 'usage': usage,
                         'citations_outside_basis': generation.citations_outside_basis(reply, state['hits'])}

    def _write(self, state):
        if state.get("prepared_cache") and state["result"]["status"] == "ok":
            self.cache.write(state['prepared_cache'], {**state['result'], '_basis_trace_id': state.get('trace_id')})
            return {}, {"cache": "write"}
        return {}, {"cache": "miss", "write_skipped": True}

    def rag_debug(self, question):
        return rag_debug(self, question)
