"""Tách kiểu dữ liệu và giao diện dense để dùng chung hai backend."""
from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING, Literal, NotRequired, Protocol, TypedDict

if TYPE_CHECKING:
    from langchain_core.documents import Document
    from langchain_core.embeddings import Embeddings

    from .retriever import LocalE5

Mode = Literal["dense", "bm25", "hybrid"]
TERMS = re.compile(r"[^\W_]+")


class DenseStore(Protocol):
    @property
    def embeddings(self) -> Embeddings | None: ...

    def similarity_search_with_score(self, query: str, k: int) -> list[tuple[Document, float]]: ...

    def verify_index(self, encoder: LocalE5, expected_ids: set[str]) -> None: ...


class Source(TypedDict):
    doc_id: str
    doc_title: str
    provision_ref: str
    effective_status: NotRequired[Literal['current', 'superseded', 'unknown']]
    effective_from: NotRequired[str | None]
    effective_until: NotRequired[str | None]
    observed_current_on: NotRequired[str | None]
    superseded_by: NotRequired[str | None]


class Chunk(Source):
    # Các trường nguồn trực tiếp là nguồn đầu, giữ tương thích với luồng trích dẫn cũ.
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
    effective_status: Literal['current', 'superseded', 'unknown']
    temporal_mode: Literal['all', 'current', 'as_of']
    as_of: str
    temporal_reason: str | None
    provision_ref: str
    quality_status: str
    sources: list[Source]


class Hit(Chunk):
    explain: Explain


def tokens(text: str) -> list[str]:
    return TERMS.findall(unicodedata.normalize("NFC", text).lower())
