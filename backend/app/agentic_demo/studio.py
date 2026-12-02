"""Đồ thị cho Studio và Agent Chat UI; Server giữ checkpoint."""
from __future__ import annotations

import re
from typing import Annotated, TypedDict, get_type_hints
from uuid import uuid4

from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    messages_from_dict,
    messages_to_dict,
)
from langchain_core.runnables import RunnableConfig
from langchain_core.runnables.config import (
    ensure_config,
    merge_configs,
    set_config_context,
)
from langgraph.config import get_stream_writer
from langgraph.errors import GraphInterrupt
from langgraph.graph import StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import interrupt

from app.agentic_demo.graph import State
from app.agentic_demo.llm import ModelChoice
from app.agentic_demo.obs import remote_run
from app.agentic_demo.runtime import graphs
from app.agentic_demo.tracing import Trace


# Kênh công khai của Agent Chat UI tách khỏi hội thoại nội bộ giữa agent và tool.
class StudioInput(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    model: ModelChoice | None
    runner_scope: str


StudioState = TypedDict("StudioState", {**get_type_hints(State),
                                        **get_type_hints(StudioInput, include_extras=True),
                                        "draft_messages": list, "trace_id": str}, total=False)
_MASKED_PII = re.compile(r"\[(?:CCCD|SĐT|EMAIL|TÊN|ĐỊA_CHỈ|STK)_\d+\]")


def _draft_messages(state):
    return messages_from_dict(state.get("draft_messages", []))


def _review_prompt(result):
    action = "Duyệt bản nháp"
    response = interrupt({
        "action_requests": [{"name": action, "args": {"markdown": result["markdown"]},
                             "description": "Duyệt hoặc từ chối bản nháp có căn cứ đã được kiểm tra."}],
        "review_configs": [{"action_name": action, "allowed_decisions": ["approve", "reject"]}],
    })
    if not isinstance(response, dict) or "decisions" not in response:
        return response  # Command gửi từ Runner.
    decisions = response["decisions"]
    return {"approved": isinstance(decisions, list) and len(decisions) == 1
            and isinstance(decisions[0], dict) and decisions[0].get("type") == "approve"}


def _graph(kind, config):
    demo = graphs()
    runtime_config = config.get("configurable", {})
    execution = runtime_config.get("__is_for_execution__", False)
    trace = Trace(demo.traces, kind) if execution else None
    remote, callbacks = (remote_run(trace.id, kind, runtime_config.get("thread_id"), "studio")
                         if trace else (None, []))

    def builder(nodes):
        graph = StateGraph(StudioState, input_schema=StudioInput)

        def wrap(name, node):
            def run(state):
                data = dict(state)
                data["messages"] = _draft_messages(state)
                prepared = {}
                if name == "guard":
                    messages = state.get("messages", [])
                    last = messages[-1] if messages else None
                    question = last.text if isinstance(last, HumanMessage) else ""
                    scope = state.get("runner_scope", "")
                    scope = scope if re.fullmatch(r"[0-9a-f]{64}", scope) else "studio"
                    prepared = demo._input(question[:6000], scope)
                    if kind == 'chat':
                        from .lang import detect_language

                        prepared['language'] = detect_language(prepared['masked'])
                    prepared["trace_id"] = trace.id if trace else uuid4().hex
                    if not question.strip() or len(question) > 6000:
                        prepared["guard_data"].update(action="block", reasons=["invalid_input"])
                    elif prepared["guard_data"]["action"] == "allow" and _MASKED_PII.search(question):
                        prepared["guard_data"].update(action="mask", reasons=["pii"])
                    data.update(prepared)

                try:
                    # Không stream văn bản sinh thô trước khi kiểm căn cứ và che PII.
                    with set_config_context(merge_configs(ensure_config(), {"tags": ["nostream"]})) as ctx:
                        output = (ctx.run(trace.wrap(name, node, get_stream_writer()), data)
                                  if trace else ctx.run(node, data)[0])
                except GraphInterrupt:
                    if trace:
                        trace.finish("pending_review", remote)
                    raise
                except Exception:
                    if trace:
                        trace.finish("error", remote)
                    raise

                updates = {**prepared, **output}
                if "messages" in updates:
                    updates["draft_messages"] = messages_to_dict(updates.pop("messages"))
                if trace:
                    updates["trace_id"] = trace.id
                result = data.get("result") if name == "cache_write" else output.get("result")
                if result and name != "answer":
                    text = result.get("answer") or result.get("markdown")
                    if text:
                        updates["messages"] = [AIMessage(content=text)]
                    if trace and result["status"] != "pending_review":
                        trace.finish(result["status"], remote)
                return updates

            return run

        for name, node in nodes.items():
            graph.add_node(name, wrap(name, node))
        return graph

    if kind == "chat":
        compiled = demo._chat_graph(None, builder=builder)
    else:
        agent = demo.draft_agent
        compiled = agent.build(builder, demo._guard, None, get_messages=_draft_messages,
                               review_node=lambda state: agent.review(state, prompt=_review_prompt))
    return compiled.with_config(callbacks=callbacks) if callbacks else compiled


def chat(config: RunnableConfig):
    return _graph("chat", config)


def draft(config: RunnableConfig):
    return _graph("draft", config)
