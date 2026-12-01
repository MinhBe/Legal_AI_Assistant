"""Cho agent tự chọn công cụ, nhưng luật sư mới có quyền hoàn tất bản nháp."""
import json
from math import isfinite
from uuid import uuid4

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.config import get_stream_writer
from langgraph.graph import END, START
from langgraph.types import interrupt
from pydantic import ValidationError

from .generation import INSUFFICIENT, NOTICE, cited_ids, safe_markdown, verify
from .guard import guard
from .lc import parse_reply
from .prompts import demo_prompt

MAX_TOOL_STEPS = 3
MAX_CALLS_PER_STEP = 4


class DraftAgent:
    def __init__(self, model, retriever, tools, min_rrf):
        self.model, self.retriever, self.min_rrf = model, retriever, min_rrf
        self.tools = {item.name: item for item in tools}

    def build(self, builder, guard_node, checkpointer, *, review_node=None, get_messages=None):
        def has_tools(state):
            messages = get_messages(state) if get_messages else state.get("messages", [])
            return bool(messages and isinstance(messages[-1], AIMessage) and messages[-1].tool_calls)

        graph = builder({"guard": guard_node, "agent": self.agent, "tools": self.call_tools,
                         "self_check": self.check, "review": review_node or self.review})
        graph.add_edge(START, "guard")
        graph.add_conditional_edges("guard", lambda state: bool(state["result"]), {True: END, False: "agent"})
        graph.add_conditional_edges("agent", has_tools, {True: "tools", False: "self_check"})
        graph.add_edge("tools", "agent")
        graph.add_conditional_edges("self_check", lambda state: state["result"]["status"] == "pending_review",
                                    {True: "review", False: END})
        graph.add_edge("review", END)
        return graph.compile(checkpointer=checkpointer)

    def agent(self, state):
        prompt = demo_prompt("draft").invoke({"question": state["masked"]})
        allow_tools = state["steps"] < MAX_TOOL_STEPS
        model = self.model.bind_tools(list(self.tools.values())) if allow_tools else self.model
        message = model.invoke([*prompt.messages, *state["messages"]])
        calls = []
        for call in message.tool_calls[:MAX_CALLS_PER_STEP] if allow_tools else []:
            name = call["name"]
            if name not in self.tools:
                continue
            args = {key: guard(value[:1000]).masked_text for key, value in call["args"].items()
                    if key in self.tools[name].args and isinstance(value, str)}
            # ID cuộc gọi từ provider không có ý nghĩa nghiệp vụ; chỉ giữ ID nội bộ.
            calls.append({"name": name, "args": args, "id": uuid4().hex})
        reply, usage = parse_reply(message)
        if calls:
            return {"messages": [*state["messages"], AIMessage(content="", tool_calls=calls)]}, {
                "usage": usage, "requested_tools": [call["name"] for call in calls]}
        if reply:
            allowed = {hit["chunk_id"] for hit in state["hits"]}
            # Chỉ checkpoint văn bản đã che và các ID thực sự xuất hiện trong tool.
            if not set(reply["citations"] + cited_ids(reply["answer"])) <= allowed:
                reply = {}
            else:
                reply["answer"] = safe_markdown(reply["answer"], allowed)
        return {"candidate": reply}, {"usage": usage, "candidate": bool(reply)}

    def call_tools(self, state):
        emit = get_stream_writer()
        hits = {hit["chunk_id"]: hit for hit in state["hits"]}
        messages = list(state["messages"])
        observations = []
        for call in messages[-1].tool_calls:
            name = call["name"]
            emit({"type": "tool_start", "node": "tools", "tool": name,
                  "arg_lengths": {key: len(value) for key, value in call["args"].items()}})
            try:
                result = self.tools[name].invoke(call["args"])
            except ValidationError:
                result = None
            found = []
            if name == "search_law" and result:
                for hit in result:
                    score = hit["explain"].get("rrf_score")
                    if isinstance(score, (int, float)) and isfinite(score) and score >= self.min_rrf:
                        found.append(hit)
                result = found
            elif name == "get_provision" and result:
                found = [result]
            hits.update((hit["chunk_id"], hit) for hit in found)
            observation = {"tool": name, "found": bool(result), "hits": [
                {"chunk_id": hit["chunk_id"], "provision_ref": hit["provision_ref"],
                 "explain": hit.get("explain")} for hit in found]}
            observations.append(observation)
            if name == "search_law":
                emit({"type": "retriever", "node": "tools", "hits": observation["hits"]})
            emit({"type": "tool_end", "node": "tools", **observation})
            messages.append(ToolMessage(content=json.dumps(result, ensure_ascii=False),
                                        name=name, tool_call_id=call["id"]))
        return {"hits": list(hits.values()), "messages": messages, "steps": state["steps"] + 1}, {
            "step": state["steps"] + 1, "calls": observations}

    def check(self, state):
        verified = verify(state["candidate"], state["hits"], self.retriever.chunks)
        result = ({"status": "pending_review", "markdown": "# Bản nháp — cần luật sư duyệt\n\n" + verified[0],
                   "basis": verified[1], "notice": NOTICE}
                  if verified else self.insufficient())
        return {"result": result}, {"status": result["status"], "basis": result["basis"]}

    def review(self, state, *, prompt=interrupt):
        decision = prompt(state["result"])
        if not isinstance(decision, dict) or decision.get("approved") is not True:
            result = {"status": "rejected", "markdown": "Luật sư không duyệt bản nháp.", "basis": []}
        elif decision.get("invalid_citations"):
            result = self.insufficient()
        else:
            text = decision.get("markdown")
            if text is not None:
                allowed = {hit["chunk_id"] for hit in state["hits"]}
                if not isinstance(text, str) or len(text) > 16000 or set(cited_ids(text)) - allowed:
                    result = self.insufficient()
                    return {"result": result}, {"status": result["status"], "basis": []}
                text = safe_markdown(text, allowed)
            if text is None:
                text = state["result"]["markdown"].split("\n\n", 1)[1]
            # Bản nháp không có marker [chunk_id] thì giữ căn cứ đã kiểm ở bước self_check.
            ids = cited_ids(text) or [ref["chunk_id"] for ref in state["result"].get("basis", [])]
            verified = verify({"answer": text, "citations": ids}, state["hits"], self.retriever.chunks)
            result = ({"status": "ok", "markdown": verified[0], "basis": verified[1], "notice": NOTICE}
                      if verified else self.insufficient())
        return {"result": result}, {"status": result["status"], "basis": result["basis"]}

    @staticmethod
    def insufficient():
        return {"status": "insufficient_basis", "markdown": INSUFFICIENT, "basis": []}
