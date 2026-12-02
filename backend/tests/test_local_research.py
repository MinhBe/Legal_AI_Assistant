"""Unified V5.5 research: SSE contract and fail-closed staging boundary."""
from unittest.mock import patch, MagicMock

from app.legal_b import local_v55_rag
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

def test_v7_uses_account_scoped_threads():
    graph = MagicMock()
    graph.chat.return_value = FIXTURE
    graph.traces.get.return_value = {'trace_id': FIXTURE['trace_id'], 'spans': []}
    with patch.object(local_v55_rag, 'graphs', return_value=graph):
        for owner in ('customer-x', 'customer-y'):
            assert r.request_research('Luật lao động', owner+'-'+'a'*32)==FIXTURE
    first, second = [c.args for c in graph.chat.call_args_list]
    assert first[0].payload == second[0].payload == 'Luật lao động'
    assert first[1] == 'v55:customer-x' and second[1] == 'v55:customer-y'
    assert len(first[2]) == len(second[2]) == 32 and first[2] != second[2]
