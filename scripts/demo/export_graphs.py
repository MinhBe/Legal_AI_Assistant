"""Xuất Mermaid từ graph đã biên dịch, không cần corpus, mô hình hay khóa."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.agentic_demo.graph import DemoGraphs


def main():
    graphs = DemoGraphs(None, None, ROOT / "data/demo/traces")
    output = ROOT / "docs/interview-demo/graphs.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    parts = ["# Sơ đồ LangGraph — LawVN demo\n\nSinh bằng `scripts/demo/export_graphs.py`."]
    for name, graph in (("Chat", graphs.chat_graph), ("Soạn thảo và duyệt", graphs.draft_graph)):
        parts.append(f"## {name}\n\n```mermaid\n{graph.get_graph().draw_mermaid()}\n```")
    output.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    print(output.relative_to(ROOT))


if __name__ == "__main__":
    main()
