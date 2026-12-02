"""Unified V5.5 research routing: HTTP contract and fail-closed staging boundary."""
from unittest.mock import patch,MagicMock
import hashlib
import httpx,pytest
from app.legal_b import local_research as r

FIXTURE={"status":"ok","answer":"Nội dung thử nghiệm [fixture-1]",
         "citations":[{"chunk_id":"fixture-1","doc_title":"Văn bản thử nghiệm","provision_ref":"Điều 1"}],
         "trace_id":"internal-trace-not-for-customer","thread_id":"internal-thread"}

def events(q="Quy định nghỉ việc năm 2026",**kw):
    return list(r.research_events(q,"customer-x-"+"a"*32,**kw))

def test_projection_requires_grounded_citations():
    result=r.project_result(FIXTURE)
    assert result[0]=="STAGING_RESEARCH"
    assert "[1]" in result[1] and "[fixture-1]" not in result[1]
    assert r.NOTICE in result[1]
    assert result[2]==[{"chunk_id":"fixture-1","display":"Văn bản thử nghiệm — Điều 1"}]

@pytest.mark.parametrize("result",[
    {"status":"ok","answer":"unsupported","citations":[]},
    {"status":"ok","answer":"unsupported","citations":[{"chunk_id":"x","doc_title":"T","provision_ref":"P"}]},
    {"status":"ok","answer":"unsupported","citations":[{"chunk_id":"fixture-1","doc_title":"T"}]},
    {"status":"unexpected","answer":"unverified"},
])
def test_malformed_answer_fail_closed(result):
    with patch.object(r,"request_research",return_value=result) as call:
        ev=events()
    call.assert_called_once()
    assert ev[-1][1]["status"]=="RESEARCH_UNAVAILABLE"
    assert not any(k=="section" or k=="case_received" for k,v in ev)
    assert "unsupported" not in str(ev)

@pytest.mark.parametrize("question,attachments",[
    ("Số điện thoại của tôi là 0912345678",False),
    ("Quy định nghỉ việc năm 2026",True),
])
def test_private_data_never_reaches_demo_graph(question,attachments):
    with patch.object(r,"request_research") as call:
        ev=events(question,has_attachments=attachments)
    call.assert_not_called()
    assert ev[-1][1]["status"]=="PRIVATE_DATA_BLOCKED"

@pytest.mark.parametrize("upstream,expected",[
    ("blocked","BLOCKED"),("insufficient_basis","INSUFFICIENT_BASIS")
])
def test_non_answer_status_not_fabricated(upstream,expected):
    with patch.object(r,"request_research",return_value={"status":upstream,"answer":"ignore","citations":[]}) as call:
        ev=events()
    call.assert_called_once()
    assert ev[-1][1]["status"]==expected
    assert not any(k=="case_received" or k=="section" for k,v in ev)

def test_timeout_no_retry():
    with patch.object(r,"request_research",side_effect=httpx.ReadTimeout("timeout")) as call:
        ev=events()
    call.assert_called_once()
    assert ev[-1][1]["status"]=="RESEARCH_UNAVAILABLE"

def test_success_event_contract():
    with patch.object(r,"request_research",return_value=FIXTURE) as call:
        ev=events()
    call.assert_called_once()
    assert [k for k,v in ev]==["start","step","token","section","done"]
    assert ev[-1][1]=={"status":"STAGING_RESEARCH","local_demo":True,
                       "corpus":"STAGING_NOT_GOLD_APPROVED","citation_count":1}
    assert "internal-trace-not-for-customer" not in str(ev)
    assert "internal-thread" not in str(ev)

def test_fixed_local_endpoint_and_account_scoped_threads():
    client=MagicMock()
    client.__enter__.return_value=client
    client.post.return_value=httpx.Response(200,json=FIXTURE,request=httpx.Request("POST",r.DEMO_CHAT_URL))
    with patch.object(r.httpx,"Client",return_value=client) as ctor:
        for owner in ("customer-x","customer-y"):
            assert r.request_research("Luật lao động",owner+"-"+"a"*32)==FIXTURE
    assert ctor.call_count==2 and client.post.call_count==2
    bodies=[c.kwargs["json"] for c in client.post.call_args_list]
    assert all(c.args==(r.DEMO_CHAT_URL,) and c.kwargs["headers"]=={"X-Demo-Role":"user"} for c in client.post.call_args_list)
    assert all(set(b)=={"question","thread_id"} and len(b["thread_id"])==32 for b in bodies)
    assert bodies[0]["thread_id"]!=bodies[1]["thread_id"]
    assert ctor.call_args.kwargs["trust_env"] is False
    assert ctor.call_args.kwargs["follow_redirects"] is False
