"""V5.5 projection of public-law V7 research into the existing chat protocol."""
from __future__ import annotations

import re
import httpx
from openai import APIError
from psycopg import Error as DatabaseError

from app.gateway.classify import gate, CLASS_C

NOTICE = "Nguồn thuộc kho staging, chưa được luật sư đối chiếu; chưa xác nhận hiệu lực pháp luật."
UNAVAILABLE = "Dịch vụ tra cứu pháp luật hiện chưa khả dụng. Vui lòng thử lại hoặc dùng /luatsu."
PRIVATE = "Tra cứu tự động trong bản demo chỉ nhận câu hỏi pháp luật không chứa dữ liệu cá nhân hoặc tệp khách hàng. Hãy bỏ thông tin riêng tư hoặc dùng /luatsu."
INSUFFICIENT = "Không đủ căn cứ trong kho demo để trả lời câu hỏi này."
BLOCKED = "Yêu cầu không phù hợp với chức năng tra cứu pháp luật."
CHUNK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{1,127}$")


def request_research(question: str, thread: str, *, origin='text', model_id=None) -> dict:
    from .local_v55_rag import ask

    return ask(question, thread, origin=origin, model_id=model_id)


def legal_question(question):
    from .local_assistant_reads import normalized

    return bool(re.search(r'\b(?:phap luat|luat lao dong|bo luat|nghi dinh|thong tu|thu viec|'
                          r'hop dong lao dong|bao hiem xa hoi|tro cap thoi viec|tien luong|nghi phep|'
                          r'labou?r law|probation|employment contract|annual leave|severance)\b',
                          normalized(question)))


def project_result(result: dict) -> tuple[str,str,list[dict]]:
    status=result.get("status")
    english = result.get('language') == 'en'
    if status=="blocked":
        return "BLOCKED", 'This request is outside legal research.' if english else BLOCKED, []
    if status=="insufficient_basis":
        return "INSUFFICIENT_BASIS", 'There is insufficient legal basis in the demo corpus.' if english else INSUFFICIENT, []
    if status!="ok":
        raise ValueError("Unknown research status")
    answer=result.get("answer")
    refs=result.get("citations")
    if not isinstance(answer,str) or not answer.strip() or not isinstance(refs,list) or not refs:
        raise ValueError("Answer lacks evidence")
    projected=[]
    seen=set()
    for ref in refs:
        if not isinstance(ref,dict):
            raise ValueError("Invalid citation")
        cid,title,provision=(ref.get(k) for k in ("chunk_id","doc_title","provision_ref"))
        if not all(isinstance(x,str) and x.strip() for x in (cid,title,provision)) or not CHUNK_ID.fullmatch(cid):
            raise ValueError("Incomplete citation")
        if cid in seen:
            continue
        seen.add(cid)
        projected.append({"chunk_id":cid,"display":title+" — "+provision})
    # Replace only exact citation markers that the upstream verifier accepted.
    for i,ref in enumerate(projected,1):
        answer=answer.replace("["+ref["chunk_id"]+"]","["+str(i)+"]")
    notice = 'Staging sources have not been verified by a lawyer; their legal effect is not confirmed.' if english else NOTICE
    return "STAGING_RESEARCH",answer.strip()+"\n\n"+notice,projected


def research_events(question: str, thread: str, *, has_attachments: bool=False, origin='text', model_id=None):
    yield "start",{"thread_id":thread}
    decision=gate(question)
    if has_attachments or decision.data_class!=CLASS_C:
        yield "token",{"text":PRIVATE}
        yield "done",{"status":"PRIVATE_DATA_BLOCKED","local_demo":True}
        return
    yield "step",{"label":"Đang tra cứu kho pháp luật demo"}
    try:
        options = {'origin': origin} if origin != 'text' else {}
        if model_id is not None:
            options['model_id'] = model_id
        result=request_research(decision.message,thread,**options)
        status,answer,refs=project_result(result)
    except (httpx.HTTPError, APIError, DatabaseError, ValueError, TypeError, KeyError, RuntimeError, OSError, ImportError):
        yield "token",{"text":UNAVAILABLE}
        yield "done",{"status":"RESEARCH_UNAVAILABLE","local_demo":True}
        return
    if result.get('source') and result.get('language'):
        yield 'input_meta', {'source': result['source']['type'], 'language': result['language']}
    if 'model' in result:
        yield 'model', result['model']
    yield "token",{"text":answer}
    if refs:
        yield "section",{"title":"Căn cứ truy xuất","detail":"",
                         "citations":refs}
    yield "done",{"status":status,"local_demo":True,
                  "corpus":"STAGING_NOT_GOLD_APPROVED","citation_count":len(refs)}
