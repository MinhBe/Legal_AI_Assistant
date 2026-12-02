"""V5.5 customer research bridge to the existing local staging RAG service.

Only ordinary public legal questions may leave the V5.5 process for the
demo graph. This is not production legal advice or corpus admission.
No retries, no uploads, no automatic intake, no new model/provider.
"""
from __future__ import annotations

import hashlib
import re
import httpx

from app.gateway.classify import gate, CLASS_C

DEMO_CHAT_URL = "http://127.0.0.1:8011/api/demo/chat"
NOTICE = "Nguồn thuộc kho staging, chưa được luật sư đối chiếu; chưa xác nhận hiệu lực pháp luật."
UNAVAILABLE = "Dịch vụ tra cứu pháp luật hiện chưa khả dụng. Vui lòng thử lại hoặc dùng /luatsu."
PRIVATE = "Tra cứu tự động trong bản demo chỉ nhận câu hỏi pháp luật không chứa dữ liệu cá nhân hoặc tệp khách hàng. Hãy bỏ thông tin riêng tư hoặc dùng /luatsu."
INSUFFICIENT = "Không đủ căn cứ trong kho demo để trả lời câu hỏi này."
BLOCKED = "Yêu cầu không phù hợp với chức năng tra cứu pháp luật."
CHUNK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{1,127}$")


def request_research(question: str, thread: str) -> dict:
    # The upstream local demo has a shared demo-user identity. Domain-separate
    # the existing account-scoped UUID so checkpoint histories stay separate.
    upstream_thread = hashlib.sha256(("lawvn-v55-public-research-v1\0"+thread).encode("utf-8")).hexdigest()[:32]
    with httpx.Client(trust_env=False, follow_redirects=False,
                      timeout=httpx.Timeout(180,connect=3)) as client:
        response = client.post(DEMO_CHAT_URL, headers={"X-Demo-Role":"user"},
                               json={"question":question,"thread_id":upstream_thread})
        response.raise_for_status()
        result=response.json()
    if not isinstance(result,dict):
        raise ValueError("Invalid research response")
    return result


def project_result(result: dict) -> tuple[str,str,list[dict]]:
    status=result.get("status")
    if status=="blocked":
        return "BLOCKED",BLOCKED,[]
    if status=="insufficient_basis":
        return "INSUFFICIENT_BASIS",INSUFFICIENT,[]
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
    return "STAGING_RESEARCH",answer.strip()+"\n\n"+NOTICE,projected


def research_events(question: str, thread: str, *, has_attachments: bool=False):
    yield "start",{"thread_id":thread}
    decision=gate(question)
    if has_attachments or decision.data_class!=CLASS_C:
        yield "token",{"text":PRIVATE}
        yield "done",{"status":"PRIVATE_DATA_BLOCKED","local_demo":True}
        return
    yield "step",{"label":"Đang tra cứu kho pháp luật demo"}
    try:
        result=request_research(decision.message,thread)
        status,answer,refs=project_result(result)
    except (httpx.HTTPError,ValueError,TypeError,KeyError):
        yield "token",{"text":UNAVAILABLE}
        yield "done",{"status":"RESEARCH_UNAVAILABLE","local_demo":True}
        return
    yield "token",{"text":answer}
    if refs:
        yield "section",{"title":"Căn cứ truy xuất","detail":"",
                         "citations":refs}
    yield "done",{"status":status,"local_demo":True,
                  "corpus":"STAGING_NOT_GOLD_APPROVED","citation_count":len(refs)}
