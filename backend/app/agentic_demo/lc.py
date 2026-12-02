"""Nối truy xuất và soạn thảo với các contract chuẩn của LangChain."""
import json
import re
from typing import Any

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import tool
from pydantic import BaseModel, StrictStr, ValidationError

from app.agent.guard import filter_chunks, looks_like_injection
from app.llm.router import parse_json

from .generation import template_instruction
from .guard import guard, sanitize
from .llm import message_usage
from .prompts import demo_prompt


class LawRetriever(BaseRetriever):
    hybrid: Any
    k: int = 6
    sparse_query: str | None = None
    temporal_mode: str | None = None
    temporal_query: str | None = None

    def _get_relevant_documents(self, query, *, run_manager):
        if not query:
            return []
        options = {key: value for key in ('sparse_query', 'temporal_mode', 'temporal_query')
                   if (value := getattr(self, key))}
        hits, _ = filter_chunks(self.hybrid.search(query, k=self.k, **options))
        docs = []
        for hit in hits:
            if looks_like_injection(hit["text"]):
                continue
            metadata = {key: hit[key] for key in ("chunk_id", "provision_ref", "doc_title")}
            if "doc_id" in hit:
                metadata["doc_id"] = hit["doc_id"]
            explain = dict(hit["explain"])
            if "matched_terms" in explain:
                explain["matched_terms"] = [sanitize(term) for term in explain["matched_terms"]]
            docs.append(Document(page_content=sanitize(hit["text"]), metadata={**metadata, "explain": explain}))
        return docs


def hit_from_doc(doc):
    return {**doc.metadata, "text": doc.page_content}


def law_tools(retriever, neighbors):
    @tool
    def search_law(query: str) -> list[dict]:
        """Tìm căn cứ pháp luật theo từ khóa tiếng Việt; trả đoạn và chunk_id."""
        return [hit_from_doc(doc) for doc in retriever.invoke(guard(query).compact_query)]

    @tool
    def get_provision(chunk_id: str) -> dict | None:
        """Đọc chính xác đoạn luật theo chunk_id đã biết."""
        hit = retriever.hybrid.chunks.get(chunk_id)
        if not hit or not filter_chunks([hit])[0] or looks_like_injection(hit["text"]):
            return None
        return {**{k: hit[k] for k in ("chunk_id", "provision_ref", "doc_title")}, "text": sanitize(hit["text"])}

    @tool
    def kg_neighbors(node_id: str) -> dict | None:
        """Tìm nút liên quan cách một cạnh trong đồ thị tri thức theo node_id."""
        return neighbors(node_id)

    @tool
    def list_templates() -> list[str]:
        """Liệt kê ID khung soạn thảo có thể chọn: notice (thông báo), general (văn bản chung)."""
        return ["notice", "general"]

    @tool
    def load_template(id: str) -> str | None:
        """Nạp khung soạn thảo theo ID notice hoặc general, không truy cập tệp tùy ý."""
        return template_instruction(id) if id in {"notice", "general"} else None

    return [search_law, get_provision, kg_neighbors, list_templates, load_template]


class LegalReply(BaseModel):
    answer: StrictStr
    citations: list[StrictStr]


_LABELLED = re.compile(r"^\s*answer\s*:\s*(?P<answer>.*?)\s*citations\s*:\s*(?P<cites>\[.*?\])\s*$", re.DOTALL | re.IGNORECASE)


def _loose_reply(text):
    """Một số model trả dạng `answer: ... citations: [...]` dù được yêu cầu JSON; vẫn đọc được,
    còn việc kiểm trích dẫn có thật vẫn do `verify` đảm nhận."""
    match = _LABELLED.match(text or "")
    if not match:
        raise ValueError("không đúng định dạng")
    return {"answer": match["answer"], "citations": json.loads(match["cites"])}


_MARKER = re.compile(r"\[([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\]")


def _marked_text(text):
    """Model trả markdown thường kèm [chunk_id] thay cho JSON: lấy marker làm citations;
    `verify` vẫn kiểm từng ID có trong kết quả truy xuất."""
    ids = list(dict.fromkeys(_MARKER.findall(text or "")))
    if not ids:
        raise ValueError("không có trích dẫn")
    return {"answer": text.strip(), "citations": ids}


def parse_reply(message):
    usage = message_usage(message)
    for loader in (parse_json, _loose_reply, _marked_text):
        try:
            return LegalReply.model_validate(loader(message.content)).model_dump(), usage
        except (ValueError, TypeError, ValidationError):
            continue
    return {}, usage


def answer_chain(model):
    return demo_prompt("chat") | model | RunnableLambda(parse_reply, name="parse_legal_reply")
