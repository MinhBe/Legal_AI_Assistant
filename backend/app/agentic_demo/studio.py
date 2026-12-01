"""Xuất graph cho Studio; API server tự quản lý checkpoint."""
from langchain_core.runnables import RunnableConfig

from app.agentic_demo.runtime import graphs


def chat(config: RunnableConfig):
    return graphs()._chat_graph(None)


def draft(config: RunnableConfig):
    demo = graphs()
    return demo.build_draft(None)
