"""Ràng buộc đầu ra vào đúng tập đoạn đã truy xuất, không suy diễn hiệu lực."""
import json
import re
from functools import lru_cache
from math import isfinite

from .guard import sanitize

NOTICE = "Nguồn thuộc kho staging, chưa được luật sư đối chiếu."
INSUFFICIENT = "Không đủ căn cứ trong kho demo để trả lời yêu cầu này."
_ID_MARKER = re.compile(r"\[([a-zA-Z0-9][a-zA-Z0-9-]+)\]")


def citations(hits):
    return [{key: hit[key] for key in ("chunk_id", "provision_ref", "doc_title")} for hit in hits]


def rag_input(question, hits):
    basis = [{**ref, "text": hit["text"]} for ref, hit in zip(citations(hits), hits, strict=True)]
    return {"question": question, "basis": json.dumps(basis, ensure_ascii=False)}


def select_hits(raw, min_rrf):
    return [hit for hit in raw if isinstance(score := hit["explain"].get("rrf_score"), (int, float))
            and isfinite(score) and score >= min_rrf]


def cited_ids(text):
    return _ID_MARKER.findall(text)


def citations_outside_basis(reply, hits):
    allowed = {hit['chunk_id'] for hit in hits}
    ids = reply.get('citations') or []
    return len((set(ids) | set(cited_ids(reply.get('answer', '')))) - allowed)


def safe_markdown(text, allowed):
    parts = _ID_MARKER.split(text)
    return "".join((f"[{part}]" if part in allowed else f"[{sanitize(part)}]") if i % 2 else sanitize(part)
                   for i, part in enumerate(parts))


def verify(reply, hits, corpus):
    text, ids = reply.get("answer"), reply.get("citations")
    if not isinstance(text, str) or not text.strip() or not isinstance(ids, list) or not ids:
        return None
    allowed = {hit["chunk_id"]: hit for hit in hits}
    def known_source(cid):
        keys = ("doc_id", "doc_title", "provision_ref")
        return any(all(allowed[cid].get(k) == source.get(k) for k in keys)
                   for source in [corpus[cid], *corpus[cid].get("sources", [])])

    if any(not isinstance(cid, str) or cid not in allowed or cid not in corpus or not known_source(cid)
           for cid in ids):
        return None
    # Mọi [chunk_id] trong câu trả lời phải nằm trong citations đã xác minh; model không
    # chèn marker cho từng ý thì vẫn nhận, vì danh sách citations đã được kiểm từng ID.
    if not set(_ID_MARKER.findall(text)) <= set(ids):
        return None
    # Không áp regex PII lên các ID căn cứ đã xác minh, tránh che nhầm dãy số trong UUID.
    checked = safe_markdown(text, allowed)
    return checked.strip(), citations([allowed[cid] for cid in dict.fromkeys(ids)])


@lru_cache(maxsize=2)
def template_instruction(kind):
    from app.docgen.service import placeholders
    from app.legal_b.local_skill_document import parse_document

    body = ("# Thông báo\n\n## Người nhận\n{{nguoi_nhan}}\n\n## Nội dung\n{{noi_dung}}" if kind == "notice"
            else "# Dự thảo văn bản\n\n## Tình tiết\n{{tinh_tiet}}\n\n## Nội dung\n{{noi_dung}}")
    raw = (f"---\nname: draft-{kind}\ndescription: Khung soạn thảo demo\n---\n{body}").encode()
    skill = parse_document(raw)
    template = skill["runtime_content"]
    fields = ", ".join(placeholders(template))
    return f"Soạn Markdown theo khung dưới đây; trường thiếu ({fields}) để nguyên placeholder.\n{template}"

