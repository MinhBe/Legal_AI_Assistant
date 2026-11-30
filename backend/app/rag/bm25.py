"""BM25 trong bộ nhớ trên legal_node.

Kho khoảng 3.000 node nên chấm điểm toàn kho mỗi câu hỏi chỉ mất vài mili giây.
Tách từ underthesea cho cả kho mất vài chục giây, nên chỉ mục được lưu vào
data/cache và chỉ dựng lại khi số node hoặc tham số đổi.

Bản Vercel (VERCEL_DEMO=true) luôn tách theo âm tiết và chỉ cache trong bộ nhớ:
Function có filesystem chỉ đọc và không cài underthesea/pickle cache.
"""

from __future__ import annotations

import math
import hashlib
import json
import pickle
import threading
from collections import Counter, defaultdict
from pathlib import Path

from loguru import logger
from sqlalchemy import text

from app.config import get_settings
from app.rag.text import normalize

settings = get_settings()
_CACHE_DIR = Path("/app/data/cache")
_LOCK = threading.Lock()
_INDEX: dict[str, _Bm25] = {}


def tokens(s: str, tokenizer: str) -> list[str]:
    s = normalize(s).lower()
    if not s:
        return []
    if tokenizer == "underthesea":
        from underthesea import word_tokenize

        return word_tokenize(s, format="text").split()
    return s.split()


class _Bm25:
    def __init__(self, ids: list[str], docs: list[list[str]], k1: float, b: float) -> None:
        self.ids, self.k1, self.b = ids, k1, b
        self.len = [len(d) for d in docs]
        self.avg = sum(self.len) / max(len(docs), 1)
        self.post: dict[str, list[tuple[int, int]]] = defaultdict(list)  # từ -> [(doc, tf)]
        for i, d in enumerate(docs):
            for w, tf in Counter(d).items():
                self.post[w].append((i, tf))
        n = len(docs)
        self.idf = {w: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5)) for w, p in self.post.items()}

    def top(self, q: list[str], k: int, allowed: set[str] | None) -> list[tuple[str, float]]:
        score: dict[int, float] = defaultdict(float)
        for w in set(q):
            for i, tf in self.post.get(w, ()):
                norm = tf + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg)
                score[i] += self.idf[w] * tf * (self.k1 + 1) / norm
        ranked = sorted(score.items(), key=lambda x: -x[1])
        out = []
        for i, s in ranked:
            if allowed is None or self.ids[i] in allowed:
                out.append((self.ids[i], s))
                if len(out) == k:
                    break
        return out


_TOKENS: dict[str, list[list[str]]] = {}


def _content_rows(db):
    return db.execute(text(
        "SELECT node_id, coalesce(heading,'') || ' ' || text FROM legal_node ORDER BY node_id")).all()


def _content_fingerprint(rows):
    payload = json.dumps([(str(r[0]), r[1]) for r in rows],
                         ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _doc_tokens(db, tokenizer: str, rows=None) -> tuple[list[str], list[list[str]]]:
    """Cache identity includes node IDs and content; equal counts are insufficient."""
    rows = _content_rows(db) if rows is None else rows
    key = f"tok_{tokenizer}_{_content_fingerprint(rows)}"
    if key in _TOKENS:
        return [r[0] for r in rows], _TOKENS[key]
    if settings.vercel_demo:
        docs = [tokens(r[1], tokenizer) for r in rows]
        _TOKENS.clear()
        _TOKENS[key] = docs
        return [r[0] for r in rows], docs
    path = _CACHE_DIR / f"{key}.pkl"
    if path.exists():
        with path.open("rb") as f:
            docs = pickle.load(f)
    else:
        logger.info("Tách từ BM25 ({}) cho {} node...", tokenizer, len(rows))
        docs = [tokens(r[1], tokenizer) for r in rows]
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as f:
            pickle.dump(docs, f)
    _TOKENS.clear()
    _TOKENS[key] = docs
    return [r[0] for r in rows], docs


def _build(db, tokenizer: str, rows=None) -> _Bm25:
    ids, docs = _doc_tokens(db, tokenizer, rows)
    return _Bm25(ids, docs, settings.bm25_k1, settings.bm25_b)


def search_bm25(db, query: str, k: int, allowed: set[str] | None,
                tokenizer: str | None = None) -> list[tuple[str, float]]:
    # Demo: luôn âm tiết, bỏ qua cấu hình/đối số underthesea (không có trong bundle).
    tok = "syllable" if settings.vercel_demo else (tokenizer or settings.bm25_tokenizer)
    rows = _content_rows(db)
    cache_key = f"{tok}:{_content_fingerprint(rows)}:{settings.bm25_k1}:{settings.bm25_b}"
    with _LOCK:
        if cache_key not in _INDEX:
            _INDEX.clear()
            _INDEX[cache_key] = _build(db, tok, rows)
        idx = _INDEX[cache_key]
    return idx.top(tokens(query, tok), k, allowed)
