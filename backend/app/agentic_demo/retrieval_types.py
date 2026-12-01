"""Kiểu và token hóa dùng chung cho truy xuất dense/sparse."""
import re
import unicodedata
from typing import Literal, TypedDict

TERMS = re.compile(r'[^\W_]+')
Mode = Literal['dense', 'bm25', 'hybrid']


class Source(TypedDict):
    doc_id: str
    doc_title: str
    provision_ref: str


class Chunk(Source):
    # Giữ nguồn đầu để tương thích với luồng trích dẫn cũ.
    chunk_id: str
    text: str
    quality_status: str
    sources: list[Source]


class Explain(TypedDict):
    dense_score: float | None
    dense_rank: int | None
    bm25_score: float | None
    bm25_rank: int | None
    rrf_score: float
    matched_terms: list[str]
    provision_ref: str
    quality_status: str
    sources: list[Source]


class Hit(Chunk):
    explain: Explain


def tokens(text: str) -> list[str]:
    return TERMS.findall(unicodedata.normalize('NFC', text).lower())
