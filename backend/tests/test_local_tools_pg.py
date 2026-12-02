"""Native/structured selection, real isolated PostgreSQL, no real provider."""
import json,time
from uuid import uuid4
from copy import deepcopy
from unittest.mock import patch,MagicMock
import pytest,httpx
from fastapi import HTTPException,FastAPI
from fastapi.testclient import TestClient
from app.legal_b import local_tools as t,local_audit as au,local_dahl as dahl
from app.legal_b.local_management import UnifiedCommand,CaseCreate,CreateAgents,ConfigureAgent,SkillGrant
from app.legal_b.local_collaboration import ConfirmIn,MailIn
from app.legal_b.local_case_desk import Submit,IntakeAssign
from app.legal_b.local_b03 import SkillInput,Revision
from test_local_b03_pg import pg,lab,build
from test_local_intake_pg import app_for
from test_local_v55_management import receipt

INFO={"configured":True,"models":[dahl.DEFAULT],"default":dahl.DEFAULT}
def req(q,cid=None):return UnifiedCommand(instruction=q,request_id=uuid4().hex,case_id=cid)
def h(who):return {"X-LawVN-Demo-Account":who}
def call(name,args):return {"name":name,"arguments":args}
def native(calls):
    return receipt("")|{"tool_calls":[{"id":uuid4().hex,"type":"function","function":{"name":x["name"],"arguments":json.dumps(x["arguments"],ensure_ascii=False)}} for x in calls]}
def structured(calls):return receipt(json.dumps({"kind":"tool_calls","calls":calls},ensure_ascii=False))
def fixture_case(mg,owner,question,customer="customer-x"):
    return mg.create_case(CaseCreate(customer=customer,lawyer=owner,question=question,request_id=uuid4().hex))
def pending_case(mg,question):
    return mg.desk.submit("customer-z",Submit(lawyer="POOL",question=question,thread_id="customer-z-"+uuid4().hex,request_id=uuid4().hex))["id"]

def run(mg,who,calls,cid=None,mode="native",q="Vui lòng thực hiện yêu cầu theo dữ liệu hệ thống.",expected="COMPLETED"):
    d=req(q,cid)
    with patch.object(t,"mode_for",return_value=mode),patch.object(dahl,"info",return_value=INFO),patch.object(dahl,"call_dahl",return_value=native(calls) if mode=="native" else structured(calls)) as provider:
        # Exercise the actual public assistant dispatcher, not just a tool function.
        r=mg.message(who,d)
        assert r["kind"]=="answer" and r["turn"]["status"]=="QUEUED",r
        assert mg.private.tick()
        turn=mg.private.threads[t.owner_of(who)][-1]
        assert turn["status"]==expected,turn
        assert provider.call_count==1
        again=mg.message(who,d)
        assert again["turn"]["id"]==turn["id"]
        assert not mg.private.tick()
        assert provider.call_count==1
        assert "tool_calls" not in (turn.get("receipt") or {})
        return deepcopy(turn),provider.call_args

def action(mg,who,turn):
    a=mg.collaboration.actions[turn["proposal_id"]]
    assert a["status"]=="WAITING_CONFIRMATION" and a["owner"]==t.owner_of(who)
    return a
def confirm(mg,who,a,decision="confirm"):
    return mg.collaboration.confirm(who,a["id"],ConfirmIn(sha256=a["sha256"],decision=decision))

def test_tool_schema_role_scope():
    assert len(t.REGISTRY)==12
    assert set(t.allowed("admin"))==set(t.REGISTRY)-{"delegate_task"}
    assert set(t.allowed("lawyer-a"))==set(t.REGISTRY)-{"assign_case","create_agent","grant_skill"}
    assert "get_inbox" not in t.allowed("lawyer-a","case")
    assert "send_notification" not in t.allowed("lawyer-a","case")
    for who in ("dev","customer-x","assistant-a"):
        with pytest.raises(HTTPException):t.schemas(who)
    for name in t.REGISTRY:
        assert t.REGISTRY[name][0].model_json_schema()["additionalProperties"] is False

@pytest.mark.parametrize("mode",["native","structured"])
def test_multi_read_and_owner_isolation(lab,pg,mode):
    mg=lab.management;au.bind(pg.connect)
    a=fixture_case(mg,"A","ALPHA-PRIVATE-SENTINEL")
    b=fixture_case(mg,"B","BETA-PRIVATE-SENTINEL","customer-y")
    p=pending_case(mg,"UNASSIGNED-PRIVATE-SENTINEL")
    mg.create(CreateAgents(category="research",owner="A",name="ALPHA-AGENT"))
    mg.create(CreateAgents(category="review",owner="B",name="BETA-AGENT"))
    mg.collaboration.send_mail("lawyer-b",MailIn(recipient="lawyer-a",message="ALPHA-INBOX-SENTINEL",request_id=uuid4().hex))
    mg.collaboration.send_mail("lawyer-a",MailIn(recipient="lawyer-b",message="BETA-INBOX-SENTINEL",request_id=uuid4().hex))
    turn,args=run(mg,"lawyer-a",[call("get_pending_work",{}),call("get_case",{"case_ref":a}),call("get_inbox",{})],mode=mode)
    assert turn["source"]=="TOOL_CALLING" and all(r["status"]=="COMPLETED" for r in turn["tool_trace"])
    assert "ALPHA-PRIVATE-SENTINEL" in turn["answer"] and "ALPHA-INBOX-SENTINEL" in turn["answer"]
    assert not any(x in turn["answer"] for x in ("BETA-PRIVATE","BETA-INBOX","UNASSIGNED-PRIVATE"))
    assert {l["id"] for l in turn["links"]}=={a}
    assert "ALPHA-INBOX-SENTINEL" not in str(args.args)
    assert mg.collaboration.inbox("lawyer-a")["unread"]==1
    admin,_=run(mg,"admin",[call("list_cases",{"status":"UNASSIGNED"}),call("list_agents",{"lawyer":"Lý Văn Sắc"}),call("get_task_status",{"case_ref":b})],mode=mode)
    assert {x["id"] for x in admin["links"]}=={p,b}
    assert "BETA-AGENT" in admin["answer"] and "ALPHA-AGENT" not in admin["answer"]
    with pg.connect() as db:
        rows=db.execute(f"SELECT action,payload FROM {au.TABLE} WHERE category='tool'").fetchall()
        assert sum(r[0]=="TOOL_COMPLETED" for r in rows)==6
        assert all("ALPHA-INBOX" not in str(r[1]) and "BETA-PRIVATE" not in str(r[1]) and p not in str(r[1]) for r in rows)
    restored=build(pg,True).management
    assert restored.private.view("A")[-1]["answer"]==turn["answer"]

@pytest.mark.parametrize("bad",[
    [call("get_inbox",{"owner":"B"})],
    [call("list_cases",{"limit":True})],
    [call("list_cases",{"limit":31})],
    [call("list_cases",{"lawyer":"Lý Văn Sắc","actor":"admin"})],
    [call("query_sql",{"query":"SELECT *"})],
    [call("create_agent",{"category":"research"})],
    [call("send_notification",{"recipient":"Quản lý","message":"test"}),call("get_inbox",{})],
    [call("get_inbox",{})]*4,
])
def test_malformed_or_forbidden_never_executes(lab,bad):
    mg=lab.management;before=deepcopy(mg.l.meta["agents"])
    turn,_=run(mg,"lawyer-a",bad,expected="FAILED")
    assert not mg.collaboration.actions and not mg.collaboration.mail
    assert mg.l.meta["agents"]==before and not turn.get("tool_trace")

def test_cross_case_workspace_and_foreign_agents(lab):
    mg=lab.management;a=fixture_case(mg,"A","A-ONLY");b=fixture_case(mg,"B","B-ONLY");a2=fixture_case(mg,"A","A2-ONLY")
    foreign=mg.create(CreateAgents(category="review",owner="B",name="FOREIGN-WORKER"))[0]
    for ref in (b,a2):
        turn,_=run(mg,"lawyer-a",[call("get_case",{"case_ref":ref})],cid=a)
        assert turn["tool_trace"][0]["status"]=="DENIED" and not turn["links"]
        assert "B-ONLY" not in turn["answer"] and "A2-ONLY" not in turn["answer"]
    t2,_=run(mg,"lawyer-a",[call("get_case",{})],cid=a)
    assert "A-ONLY" in t2["answer"] and "A2-ONLY" not in t2["answer"]
    run(mg,"lawyer-a",[call("get_inbox",{})],cid=a,expected="FAILED")
    turn,_=run(mg,"lawyer-a",[call("delegate_task",{"instruction":"Do work","agent_refs":[foreign]})])
    assert turn["tool_trace"][0]["status"]=="DENIED" and not mg.collaboration.actions

def test_write_confirmation_exact_and_idempotent(lab,pg):
    mg=lab.management;au.bind(pg.connect)
    p=pending_case(mg,"CASE-TO-ASSIGN")
    turn,_=run(mg,"admin",[call("assign_case",{"case_ref":p,"lawyer":"Trần Văn Phượng"})])
    a=action(mg,"admin",turn)
    assert mg.desk.cases[p]["lawyer"]=="POOL"
    with TestClient(app_for(lab)) as c:
        path="/api/manage/assistant/actions/"+a["id"]+"/confirm"
        assert c.post(path,headers=h("lawyer-a"),json={"sha256":a["sha256"]}).status_code in (403,404)
        assert c.post(path,headers=h("admin"),json={"sha256":"0"*64}).status_code==409
        result=c.post(path,headers=h("admin"),json={"sha256":a["sha256"]})
        assert result.status_code==200,result.text
        assert result.json()["status"]=="COMPLETED"
        assert c.post(path,headers=h("admin"),json={"sha256":a["sha256"]}).json()==result.json()
    assert mg.desk.cases[p]["lawyer"]=="A"
    assert any(w["id"]==p for w in mg.workspace_index("lawyer-a"))
    before=len(mg.l.meta["agents"])
    turn,_=run(mg,"admin",[call("create_agent",{"category":"research","count":2,"lawyer":"Lý Văn Sắc"})],mode="structured")
    a=action(mg,"admin",turn)
    assert len(mg.l.meta["agents"])==before
    with patch.object(dahl,"call_dahl") as provider:
        result=confirm(mg,"admin",a)
        assert result["status"]=="COMPLETED" and len(result["result"]["ids"])==2
        assert confirm(mg,"admin",a)==result
        provider.assert_not_called()
    assert len(mg.l.meta["agents"])==before+2
    restored=build(pg,True).management
    assert restored.collaboration.actions[a["id"]]["status"]=="COMPLETED"

def test_mail_reject_and_owner_confirmation(lab):
    mg=lab.management
    t1,_=run(mg,"lawyer-a",[call("send_notification",{"recipient":"Quản lý","message":"PRIVATE-NOTE"})])
    a=action(mg,"lawyer-a",t1);assert not mg.collaboration.mail
    with pytest.raises(HTTPException):confirm(mg,"admin",a)
    assert confirm(mg,"lawyer-a",a,"reject")["status"]=="REJECTED"
    assert not mg.collaboration.mail
    with pytest.raises(HTTPException):confirm(mg,"lawyer-a",a)
    t2,_=run(mg,"lawyer-a",[call("send_notification",{"recipient":"Quản lý","message":"PRIVATE-NOTE"})],mode="structured")
    a=action(mg,"lawyer-a",t2);assert not mg.collaboration.mail
    result=confirm(mg,"lawyer-a",a)
    assert result["status"]=="COMPLETED" and confirm(mg,"lawyer-a",a)==result
    assert len(mg.collaboration.mail)==1 and mg.collaboration.inbox("admin")["unread"]==1

def test_grant_and_stale_skill_fence(lab):
    mg=lab.management
    aid=mg.create(CreateAgents(category="research",owner="A",name="RESEARCH-WORKER"))[0]
    s=lab.b03.create_skill(SkillInput(name="Tool scope test",category="research",content="Verify provenance"))
    s=lab.b03.approve(s["id"],Revision(expected_revision=s["revision"],sha256=s["sha256"]))
    args={"agent_ref":aid,"skill_ref":s["id"]}
    turn,_=run(mg,"admin",[call("grant_skill",args)])
    a=action(mg,"admin",turn)
    assert s["id"] not in lab.meta["agents"][aid]["skill_ids"]
    lab.meta["agents"][aid]["epoch"]+=1
    assert confirm(mg,"admin",a)["status"]=="FAILED"
    assert s["id"] not in lab.meta["agents"][aid]["skill_ids"]
    turn,_=run(mg,"admin",[call("grant_skill",args)])
    a=action(mg,"admin",turn)
    assert confirm(mg,"admin",a)["status"]=="COMPLETED"
    assert s["id"] in lab.meta["agents"][aid]["skill_ids"]
    r,_=run(mg,"lawyer-a",[call("list_skills",{})]);assert s["name"] in r["answer"]

def test_delegate_team_and_workspace_confirmation(lab):
    mg=lab.management
    aid=mg.create(CreateAgents(category="research",owner="A",name="OWN-WORKER"))[0]
    turn,_=run(mg,"lawyer-a",[call("delegate_task",{"agent_refs":[aid],"instruction":"Tóm tắt công việc"})])
    a=action(mg,"lawyer-a",turn);assert not mg.collaboration.jobs
    lab.meta["agents"][aid]["epoch"]+=1
    assert confirm(mg,"lawyer-a",a)["status"]=="FAILED"
    turn,_=run(mg,"lawyer-a",[call("delegate_task",{"agent_refs":[aid],"instruction":"Tóm tắt công việc"})])
    a=action(mg,"lawyer-a",turn)
    with patch.object(dahl,"info",return_value=INFO),patch.object(dahl,"call_dahl") as provider:
        r=confirm(mg,"lawyer-a",a)
        assert r["status"]=="COMPLETED" and r["result"]["status"]=="QUEUED"
        assert confirm(mg,"lawyer-a",a)==r
        provider.assert_not_called()
    assert len(mg.collaboration.jobs)==1
    # Use a different available worker for the workspace plan.
    mg.create(CreateAgents(category="review",owner="A",name="SECOND-WORKER"))
    cid=fixture_case(mg,"A","WORKSPACE-FIXTURE")
    turn,_=run(mg,"lawyer-a",[call("delegate_task",{"instruction":"Chuẩn bị kế hoạch giải quyết yêu cầu"})],cid=cid)
    a=action(mg,"lawyer-a",turn)
    assert mg.desk.cases[cid]["run"] is None
    assert a["id"] not in {x["id"] for x in mg.collaboration.view("lawyer-a")["actions"]}
    assert a["id"] in {x["id"] for x in mg.workspace(cid,"lawyer-a")["actions"]}
    with patch.object(dahl,"info",return_value=INFO),patch.object(dahl,"call_dahl") as provider:
        r=confirm(mg,"lawyer-a",a)
        assert r["status"]=="COMPLETED",r
        assert mg.desk.cases[cid]["run"]["status"]=="QUEUED"
        provider.assert_not_called()

def test_malformed_json_and_rate_limit_no_retry(lab):
    mg=lab.management
    for response in (receipt('{"kind":"tool_calls","calls":[{"name":"get_inbox","arguments":{},"arguments":{}}]}'),
                     receipt("not JSON")):
        d=req("Vui lòng làm một phép thử.")
        with patch.object(t,"mode_for",return_value="structured"),patch.object(dahl,"info",return_value=INFO),patch.object(dahl,"call_dahl",return_value=response) as provider:
            mg.message("admin",d);assert mg.private.tick();assert provider.call_count==1
            assert mg.private.view("ADMIN")[-1]["status"]=="FAILED"
            assert not mg.private.tick()
    with patch.object(dahl,"info",return_value=INFO),patch.object(dahl,"call_dahl",side_effect=dahl.DahlUnavailable("Dahl 429",code="DAHL_RATE_LIMITED",http_status=429)) as provider:
        mg.message("admin",req("Vui lòng làm một phép thử khác."));assert mg.private.tick()
        assert not mg.private.tick() and provider.call_count==1
    assert not mg.collaboration.actions

def test_adapter_native_and_audit_metadata_only(lab,pg):
    au.bind(pg.connect);client=MagicMock();client.__enter__.return_value=client
    payload={"choices":[{"message":{"content":None,"tool_calls":[{"id":"call_fixture","type":"function","function":{"name":"send_notification","arguments":json.dumps({"recipient":"Quản lý","message":"PRIVATE-ARGS-SENTINEL"})}}]},"finish_reason":"tool_calls"}],"usage":{"prompt_tokens":100,"completion_tokens":20,"total_tokens":120}}
    client.post.return_value=httpx.Response(200,json=payload)
    with patch.object(dahl,"_active_keys",return_value=["TEST_ONLY"]),patch.object(dahl,"_COOLDOWN",0),patch.object(dahl.httpx,"Client",return_value=client):
        r=dahl.call_dahl(dahl.DEFAULT,[{"role":"user","content":"PRIVATE-PROMPT-SENTINEL"}],tools=t.schemas("lawyer-a"),tool_routing=True,max_tokens=512)
    assert t.parse_selection(r,"native").calls[0].name=="send_notification"
    body=client.post.call_args.kwargs["json"]
    assert body["max_tokens"]==512 and body["tool_choice"]=="auto" and client.post.call_count==1
    with pg.connect() as db:
        rows=db.execute(f"SELECT payload FROM {au.TABLE} WHERE category='model'").fetchall()
    assert len(rows)==2 and all("PRIVATE-ARGS" not in str(r) and "PRIVATE-PROMPT" not in str(r) for r in rows)

def test_revoked_scope_and_interrupted_proposal_no_replay(lab,pg):
    mg=lab.management;cid=fixture_case(mg,"A","CASE-REVOKED")
    mg.create(CreateAgents(category="research",owner="A"))
    turn,_=run(mg,"lawyer-a",[call("delegate_task",{"instruction":"Chuẩn bị kế hoạch"})],cid=cid)
    a=action(mg,"lawyer-a",turn)
    lab.desk.cases[cid]["lawyer"]="B";lab.save()
    with pytest.raises(HTTPException):confirm(mg,"lawyer-a",a)
    assert lab.desk.cases[cid]["run"] is None
    turn,_=run(mg,"admin",[call("create_agent",{"category":"research"})])
    a=action(mg,"admin",turn);a["status"]="RUNNING";lab.save()
    n=len(lab.meta["agents"])
    restored=build(pg,True).management
    assert restored.collaboration.actions[a["id"]]["status"]=="UNKNOWN"
    with pytest.raises(HTTPException):confirm(restored,"admin",a)
    assert len(restored.l.meta["agents"])==n

def test_filtered_and_combined_questions_route_to_native(lab):
    mg=lab.management
    a=pending_case(mg,"FILTER-ONE")
    b=fixture_case(mg,"A","FILTER-TWO","customer-y")
    # Previously broad pending/report rules swallowed status/customer filters.
    turn,_=run(mg,"admin",[call("list_cases",{"customer":"customer-z","status":"UNASSIGNED","limit":5})],
        q="Cho tôi xem 5 hồ sơ của khách Z chưa phân công.")
    assert {l["id"] for l in turn["links"]}=={a}
    turn,_=run(mg,"admin",[call("list_cases",{"customer":"customer-y"}),call("get_inbox",{})],
        q="Cho tôi xem hồ sơ khách Y và hộp thư nội bộ.")
    assert {l["id"] for l in turn["links"]}=={b}
    assert len(turn["tool_trace"])==2
