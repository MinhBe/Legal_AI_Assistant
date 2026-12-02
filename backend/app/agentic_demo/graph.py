"""Hai đồ thị giữ checkpoint theo phiên; chỉ đưa nội dung đã lọc vào state."""
from __future__ import annotations

import re
from functools import lru_cache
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
from .chat_nodes import ChatNodes
from .debug_data import rag_debug
from .draft_agent import DraftAgent
from .generation import safe_markdown
from .ingest import Incoming, detect_node, guarded, ingest_input
from .lc import LawRetriever, law_tools
from .obs import remote_run
from .tracing import Trace, TraceStore, graph_stream
from .translation import Translator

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
    model: str | None
    messages: list
    steps: int
    candidate: dict
    trace_id: str
    question_key: str
    source: dict
    language: str
    translated_query: str


class RunContext(TypedDict):
    trace: Trace
    incoming: Incoming | None


class DemoGraphs(ChatNodes):
    def __init__(self, retriever, llm, trace_dir: Path, *, cache=None, min_rrf=MIN_RRF, neighbors=None,
                 chat_checkpointer=None, draft_checkpointer=None, draft_llm=None,
                 variant=None, temporal_mode=None, local_files=False, chat_model_for=None):
        self.retriever, self.llm, self.min_rrf = retriever, llm, min_rrf
        self.variant, self.local_files = variant, local_files
        self.law = LawRetriever(hybrid=retriever, temporal_mode=temporal_mode)
        self.translator = Translator(llm)
        self.chat_model_for = chat_model_for
        if chat_model_for is not None:
            self.chat_translator_for = lru_cache(maxsize=4)(lambda choice: Translator(chat_model_for(choice)))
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
        nodes = {"guard": self._guard, "cache_lookup": self._lookup, "translate": self._translate,
                 "retrieve": self._retrieve, "answer": self._answer, "cache_write": self._write}
        if builder is None:
            nodes["detect_lang"] = detect_node
        graph = (builder or self._builder)(nodes)
        if builder is None:
            def ingest(state, runtime: Runtime[RunContext]):
                trace = runtime.context["trace"]
                return trace.wrap("ingest", lambda _: ingest_input(runtime.context["incoming"], trace),
                                  runtime.stream_writer)(state)

            graph.add_node("ingest", ingest)
            graph.add_edge(START, "ingest")
            graph.add_edge("ingest", "detect_lang")
            graph.add_edge("detect_lang", "guard")
        else:
            graph.add_edge(START, "guard")
        graph.add_conditional_edges("guard", lambda state: not state.get("result"),
                                    {True: "cache_lookup", False: END})
        graph.add_conditional_edges("cache_lookup", self._after_lookup,
                                    {"retrieve": "retrieve", "translate": "translate", "end": END})
        graph.add_edge("translate", "retrieve")
        graph.add_edge("retrieve", "answer")
        graph.add_edge("answer", "cache_write")
        graph.add_edge("cache_write", END)
        return graph.compile(checkpointer=checkpointer)

    def _after_lookup(self, state):
        if state.get("result"):
            return "end"
        return ("translate" if state.get("language", "vi") != "vi" and state["query"]
                and not self._local_file(state) else "retrieve")

    @staticmethod
    def _input(question, scope):
        clean = guarded(question) if question is not None else {"masked": "", "compact": "", "guard_data": {}}
        return {**clean, "scope": sha256(scope.encode()).hexdigest(), "query": "", "translated_query": "",
                "language": "vi", "contextual": False, "result": {}, "prepared_cache": None,
                "hits": [], "messages": [], "steps": 0}

    @staticmethod
    def thread_config(scope, thread_id):
        key = sha256(f"{scope}\0{thread_id}".encode()).hexdigest()
        return {"configurable": {"thread_id": key}}

    def _events(self, graph, kind, data, scope, thread_id, role, live=False, incoming=None):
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
            options = {'variant': self.variant} if self.variant else {}
            remote, callbacks = remote_run(trace.id, kind, thread_id, role, **options)
            if self.variant:
                trace.row['variant'] = self.variant
            config["callbacks"] = callbacks
            trace.remote = remote
            status = "error"
            try:
                state, pending = {}, None
                for mode, update in graph_stream(graph, data, config, trace, live, incoming=incoming):
                    if mode == "values":
                        state = update
                    elif mode == "interrupt":
                        pending = update
                        yield {"node": "review", "interrupted": True}
                    else:
                        yield update
                result = pending or state["result"]
                status = result["status"]
                if kind == "chat":
                    result = {**result, "source": state["source"], "guard": state["guard_data"],
                              "language": state["language"]}
                    if state["source"]["type"] == "audio":
                        result["transcript"] = state["masked"]
                if kind == "draft" and status == "blocked":
                    result = {"status": status, "markdown": result["answer"], "basis": []}
            finally:
                trace.finish(status, remote)
        yield {"result": {**result, "trace_id": trace.id, "thread_id": thread_id}}

    def stream_events(self, question, *, thread_id=None, scope="direct", role="user", draft=False, live=False, model=None):
        graph, kind = (self.draft_graph, "draft") if draft else (self.chat_graph, "chat")
        # Bản nháp mới luôn có thread riêng; tránh ghi đè một interrupt đang chờ.
        thread_id = uuid4().hex if draft else thread_id or uuid4().hex
        incoming = None if draft else question if isinstance(question, Incoming) else Incoming("text", question)
        data = {**self._input(question if draft else None, scope), "model": model}
        return self._events(graph, kind, data, scope, thread_id, role, live=live, incoming=incoming)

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
            answer = ('I cannot process this request. You can ask me about Vietnamese labour law.'
                      if state.get('language') == 'en' else BLOCKED)
            return {"result": {"status": "blocked", "answer": answer, "citations": []}}, summary
        compact, previous = state["compact"], state.get("previous_query", "")
        contextual = bool(previous and 0 < len(compact.split()) <= 20 and _FOLLOW_UP.search(state["masked"]))
        query = f"{previous} {compact}" if contextual else compact
        return {"query": query, "contextual": contextual}, {**summary, "used_history": contextual}

    def rag_debug(self, question):
        return rag_debug(self, question)
