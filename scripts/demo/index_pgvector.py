"""Lập index pgvector staging từ cùng corpus và E5 như Qdrant."""
import sys
from time import perf_counter

from build_corpus import DEMO, ROOT, jsonl

sys.path.insert(0, str(ROOT / "backend"))

from app.agentic_demo.pg_store import PgVectorStore
from app.agentic_demo.retriever import LocalE5


def main() -> None:
    start = perf_counter()
    store, close = PgVectorStore.open(LocalE5())
    try:
        count = store.index(list(jsonl(DEMO / "corpus/chunks.jsonl")))
    finally:
        close()
    print(f"chunks_indexed={count} elapsed_s={perf_counter() - start:.2f}")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        sys.exit(str(exc))
