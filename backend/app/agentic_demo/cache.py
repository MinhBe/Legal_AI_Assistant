"""Cache demo trong RAM; ứng viên ngữ nghĩa không tự cấp quyền tái sử dụng."""
from collections import OrderedDict
from copy import deepcopy
from hashlib import sha256
from threading import Lock
from time import monotonic

from app.legal_b.local_semantic_cache import THRESHOLD, vector


class DemoCache:
    def __init__(self, embed=None, *, capacity=128, ttl_s=900):
        self.embed = embed
        self.capacity, self.ttl_s = capacity, ttl_s
        self.entries = OrderedDict()
        self.counts = dict(hits=0, misses=0, writes=0, semantic_candidates=0)
        self.lock = Lock()

    def prepare(self, question, scope):
        # Giữ cả dấu câu, chữ hoa và chữ phủ định: không dùng từ khoá làm cache key.
        key = sha256((scope + "\0" + " ".join(question.split())).encode()).digest()
        embedding = None
        if self.embed is not None:
            try:
                embedding = self.embed(question)
                vector(embedding)  # tái dùng kiểm tra kích thước/giá trị hữu hạn của local cache
            except Exception:
                embedding = None
        return scope, key, embedding

    def _expire(self, now):
        for key in [key for key, entry in self.entries.items() if entry[0] <= now]:
            del self.entries[key]

    def lookup(self, prepared):
        scope, key, embedding = prepared
        with self.lock:
            self._expire(monotonic())
            if key in self.entries:
                self.entries.move_to_end(key)
                self.counts["hits"] += 1
                return deepcopy(self.entries[key][3]), True
            nearby = embedding is not None and any(
                owner == scope and other is not None and sum(a * b for a, b in zip(embedding, other)) >= THRESHOLD
                for _, owner, other, _ in self.entries.values()
            )
            self.counts["misses"] += 1
            self.counts["semantic_candidates"] += int(nearby)
            return None, nearby

    def write(self, prepared, result):
        scope, key, embedding = prepared
        with self.lock:
            now = monotonic()
            self._expire(now)
            self.entries[key] = (now + self.ttl_s, scope, embedding, deepcopy(result))
            self.entries.move_to_end(key)
            while len(self.entries) > self.capacity:
                self.entries.popitem(last=False)
            self.counts["writes"] += 1

    def stats(self):
        with self.lock:
            self._expire(monotonic())
            return {**self.counts, "entries": len(self.entries), "ttl_s": self.ttl_s,
                    "semantic_threshold": THRESHOLD, "reuse": "exact_only"}
