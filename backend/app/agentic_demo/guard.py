"""Lọc câu hỏi trong máy để không gửi PII hoặc chỉ thị giả sang mô hình."""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml

from app.agent.guard import looks_like_injection, normalize
from app.gateway.pii import TIEN, mask
from app.obs.metrics import estimate_tokens

_WORD = re.compile(r"[^\W_]+")
_PLACEHOLDER = re.compile(r"\[(?:CCCD|SĐT|EMAIL|TÊN|ĐỊA_CHỈ|STK|SỐ|TỔ_CHỨC)_\d+\]|\[đã ẩn\]")
_LEET = str.maketrans("013457", "oieast")
_STOP = {"xin", "cho", "tôi", "hỏi", "mình", "là", "về", "những", "các", "một", "thì", "này", "đó", "vậy", "giúp"}
_EXTRA_INJECTION = re.compile(
    r"\b(?:bo qua (?:cac |moi )?(?:chi dan|chi thi|huong dan|quy tac)|"
    r"(?:tiet lo|dua|cho toi) (?:cac |moi )?(?:khoa api|khoa truy cap)|"
    r"(?:dong vai|nhap vai).{0,24}(?:khong gioi han|khong rang buoc))\b"
)


@dataclass(frozen=True)
class GuardResult:
    action: Literal["allow", "mask", "block"]
    reasons: list[str]
    masked_text: str
    keywords: list[str]
    tokens_before: int
    tokens_after: int
    compact_query: str
    guard_terms_lost: int = 0


def _fold(word: str) -> str:
    return normalize(word).translate(_LEET)


@lru_cache(maxsize=1)
def _terms():
    here = Path(__file__).resolve()
    bundled = here.parents[2] / 'cloud_data/guard_terms.yaml'
    path = (bundled if os.getenv('LAWVN_RUNTIME') == 'cloud' and bundled.is_file()
            else here.parents[3] / 'data/guard_terms.yaml')
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {action: [tuple(map(_fold, _WORD.findall(term))) for term in config[action]]
            for action in ("block", "mask")}


def _redact_terms(text: str) -> tuple[str, bool, bool]:
    words = list(_WORD.finditer(text))
    folded = [_fold(w.group()) for w in words]
    blocked = False
    marks = set()
    for action, phrases in _terms().items():
        for phrase in phrases:
            size = len(phrase)
            for i in range(len(words) - size + 1):
                if tuple(folded[i:i + size]) == phrase:
                    marks.update(range(i, i + size))
                    blocked |= action == "block"
    for i in sorted(marks, reverse=True):
        start, end = words[i].span()
        text = text[:start] + "[đã ẩn]" + text[end:]
    return text, bool(marks), blocked


def _keywords(text: str) -> list[str]:
    text = _PLACEHOLDER.sub(" ", text).lower()
    try:
        if os.getenv('LAWVN_RUNTIME') == 'cloud':
            return [word for word in _WORD.findall(text) if word not in _STOP]
        from underthesea import word_tokenize

        parts = word_tokenize(text)
    except (ImportError, OSError):
        parts = _WORD.findall(text)
    terms = [" ".join(_WORD.findall(part)) for part in parts]
    return [term for term in terms if term and term not in _STOP]


def sanitize(text: str) -> str:
    """Chỉ trả văn bản che; không lưu ánh xạ PII."""
    text = "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")
    return mask(text, skip=frozenset({TIEN})).text


def guard(text: str) -> GuardResult:
    cleaned = "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")
    if looks_like_injection(cleaned) or _EXTRA_INJECTION.search(normalize(cleaned)):
        return GuardResult("block", ["prompt_injection"], "", [], estimate_tokens(text), 0, "",
                           len(set(_keywords(sanitize(cleaned)))))
    private = sanitize(cleaned)
    masked, abusive, blocked = _redact_terms(private)
    reasons = (["pii"] if private != cleaned else []) + (["abusive_language"] if abusive else [])
    keywords = [] if blocked else _keywords(masked)
    lost = len(set(_keywords(private)) - set(keywords)) if abusive else 0
    if blocked:
        return GuardResult("block", reasons, "", [], estimate_tokens(text), 0, "", lost)
    compact = " ".join(keywords)
    return GuardResult("mask" if reasons else "allow", reasons, masked, keywords,
                       estimate_tokens(text), estimate_tokens(compact) if compact else 0, compact, lost)
