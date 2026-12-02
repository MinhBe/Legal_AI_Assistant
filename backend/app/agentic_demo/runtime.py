"""Nạp corpus và vector store một lần để chia sẻ index trong tiến trình demo."""
import json
from collections import defaultdict
from functools import cache
from pathlib import Path
from threading import Lock

ROOT = Path(__file__).resolve().parents[3]
CORPUS = ROOT / "data/demo/corpus"
_LOCK = Lock()


def rows(filename):
    with (CORPUS / filename).open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


@cache
def traces():
    from .tracing import TraceStore

    return TraceStore(ROOT / "data/demo/traces")


@cache
def _graphs():
    from .llm import chat_model

    return build_graphs(chat_model(), draft_model=chat_model(tool_calling=True))


def build_graphs(model, *, draft_model=None, trace_dir=None, **options):
    from .cache import DemoCache
    from .graph import DemoGraphs
    from .guard import sanitize
    from .retriever import HybridRetriever, LocalE5
    from .vector_store import open_dense_store

    embedder = LocalE5()
    store, close = open_dense_store(embedder)
    try:
        retriever = HybridRetriever(rows("chunks.jsonl"), store)
        def neighbors(node_id):
            # Chỉ đưa lân cận nhỏ và đã che vào model/checkpoint.
            found = knowledge_graph().neighbors(node_id, 1)
            if found is None:
                return None
            nodes = found["nodes"][:12]
            ids = {node["id"] for node in nodes}
            edges = [e for e in found["edges"] if {e["source"], e["target"]} <= ids][:24]
            return {key: [{k: sanitize(v) if isinstance(v, str) and k not in {"id", "source", "target"} else v
                           for k, v in row.items() if isinstance(v, (str, int, float))} for row in values]
                    for key, values in (("nodes", nodes), ("edges", edges))}

        return DemoGraphs(retriever, model, trace_dir or traces().path, cache=DemoCache(embedder.embed_query),
                          neighbors=neighbors, draft_llm=draft_model, **options)
    except Exception:
        close()
        raise


def graphs():
    with _LOCK:
        return _graphs()


class KnowledgeGraph:
    def __init__(self, nodes, edges):
        self.nodes = {row["id"]: row for row in nodes}
        self.edges = [edge for edge in edges if edge["source"] in self.nodes and edge["target"] in self.nodes]
        self.adj = defaultdict(set)
        for edge in self.edges:
            src, dst = edge["source"], edge["target"]
            self.adj[src].add(dst)
            self.adj[dst].add(src)

    def neighbors(self, node_id, depth):
        if node_id not in self.nodes:
            return None
        seen = layer = {node_id}
        for _ in range(depth):
            layer = {adj for key in layer for adj in self.adj.get(key, ())} - seen
            seen = seen | layer
            if not layer:
                break
        return {"node_id": node_id, "depth": depth, "nodes": [self.nodes[key] for key in sorted(seen)],
                "edges": [e for e in self.edges if e["source"] in seen and e["target"] in seen]}


@cache
def knowledge_graph():
    return KnowledgeGraph(rows("kg_nodes.jsonl"), rows("kg_edges.jsonl"))
