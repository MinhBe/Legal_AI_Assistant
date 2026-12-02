"""Collaboration contract: actual isolated PostgreSQL, mock provider only."""
from copy import deepcopy
from uuid import uuid4
from unittest.mock import patch
import pytest
import json,pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.legal_b import local_dahl as dahl,local_audit as au
from app.legal_b.local_management import CreateAgents,UnifiedCommand,Command,SkillCreate,ConfigureAgent
from app.legal_b.local_collaboration import TeamIn,MailIn,ConfirmIn,label
from test_local_b03_pg import pg,lab,build
from test_local_intake_pg import app_for
from test_local_v55_management import receipt

INFO={"configured":True,"models":[dahl.DEFAULT],"default":dahl.DEFAULT}
def cmd(text,**kw):return UnifiedCommand(instruction=text,request_id=uuid4().hex,**kw)
def h(who):return {"X-LawVN-Demo-Account":who}
def roster(l):
    ids=[f"agent-{n:02d}" for n in (1,2,3)]
    for aid in ids:
        a=l.meta["agents"][aid]
        l.management.configure(aid,ConfigureAgent(expected_epoch=a["epoch"],name=a["name"],category=a["category"],owner="A",active=True))
    return ids
def status(exc,n):
    assert exc.value.status_code==n

def test_four_fixed_assistants_and_private_admin(lab,pg):
    mg=lab.management
    assert len(mg.assistants)==4
    for owner in ("A","B","C","ADMIN"):
        aid="assistant-"+owner.lower()
        assert mg.assistants[aid]["name"]==label(owner) and mg.assistants[aid]["fixed"]
    with patch.object(dahl,"info",return_value=INFO):
        mg.private.enqueue("admin",Command(instruction="Quản lý hỏi riêng",request_id=uuid4().hex))
        with patch.object(dahl,"call_dahl",return_value=receipt("Phản hồi riêng")) as provider:
            assert mg.private.tick()
            assert provider.call_count==1
        assert mg.snapshot("admin")["private_chat"][-1]["answer"]=="Phản hồi riêng"
        for who in ("lawyer-a","lawyer-b","lawyer-c"):
            assert mg.snapshot(who)["private_chat"]==[]
        for who in ("dev","customer-x","assistant-a"):
            with pytest.raises(HTTPException) as err:mg.private.enqueue(who,cmd("Không có quyền"))
            status(err,403)
    assert build(pg,True).management.assistants==mg.assistants

def test_exact_word_chain_order_and_scope(lab,pg):
    mg=lab.management;ids=roster(lab)
    other=mg.create(CreateAgents(category="general",owner="B"))[0]
    question="gọi 3 agent của tôi vào chơi nối từ đi nối theo số thứ tự là được 1 rồi 2 rồi 3, tôi trước, Học tập"
    request=cmd(question)
    with patch.object(dahl,"info",return_value=INFO),patch.object(dahl,"call_dahl",side_effect=[receipt("Tập thể"),receipt("Thể thao"),receipt("Thao tác")]) as provider:
        result=mg.message("lawyer-a",request)
        j=result["job"]
        assert [s["agent_id"] for s in j["steps"]]==ids
        assert j["seed"]=="Học tập" and j["status"]=="QUEUED"
        assert mg.message("lawyer-a",request)["job"]["id"]==j["id"]
        assert all(lab.desk.busy(a)==1 for a in ids)
        for who in ("lawyer-b","lawyer-c","admin","dev","customer-x","assistant-b"):
            with pytest.raises(HTTPException):
                mg.collaboration.enqueue(who,TeamIn(instruction="Không có quyền",agent_ids=ids,request_id=uuid4().hex))
        with pytest.raises(HTTPException):
            mg.collaboration.enqueue("lawyer-a",TeamIn(instruction="Agent ngoài quyền",agent_ids=[other],request_id=uuid4().hex))
        for _ in ids:assert mg.collaboration.tick()
        assert not mg.collaboration.tick()
        assert provider.call_count==3
        for call,word in zip(provider.call_args_list,["Học tập","Tập thể","Thể thao"]):
            assert call.args[1][-1]["content"]=="Cụm trước: "+word
        actual=mg.collaboration.jobs[j["id"]]
        assert [s["output"] for s in actual["steps"]]==["Tập thể","Thể thao","Thao tác"]
        assert actual["status"]=="COMPLETED"
        assert all(lab.desk.units(a)==1 and lab.desk.busy(a)==0 for a in ids)
        assert len(lab.desk.cases)==0
        assert mg.snapshot("lawyer-a")["collaboration"]["teams"][0]["status"]=="COMPLETED"
        assert mg.snapshot("lawyer-b")["collaboration"]["teams"]==[]
        assert mg.snapshot("admin")["collaboration"]["teams"]==[]
    assert build(pg,True).management.collaboration.jobs[j["id"]]["status"]=="COMPLETED"

def test_invalid_chain_stops_no_retry(lab):
    ids=roster(lab);mg=lab.management
    with patch.object(dahl,"info",return_value=INFO),patch.object(dahl,"call_dahl",return_value=receipt("Sai từ")) as provider:
        j=mg.collaboration.enqueue("lawyer-a",TeamIn(instruction="Nối từ",seed="Học tập",agent_ids=ids,request_id=uuid4().hex))["job"]
        assert mg.collaboration.tick()
        assert not mg.collaboration.tick() and provider.call_count==1
    x=mg.collaboration.jobs[j["id"]]
    assert x["status"]=="FAILED" and [s["status"] for s in x["steps"]]==["FAILED","SKIPPED","SKIPPED"]
    assert not any(s["output"] for s in x["steps"])

def test_direct_conversation_and_revocation_fence(lab):
    mg=lab.management;aid=roster(lab)[0]
    with patch.object(dahl,"info",return_value=INFO),patch.object(dahl,"call_dahl",return_value=receipt("Kết quả riêng")) as provider:
        mg.message("lawyer-a",cmd("PRIVATE-ONE",agent_id=aid));mg.collaboration.tick()
        mg.message("lawyer-a",cmd("Tiếp tục",agent_id=aid));mg.collaboration.tick()
        assert "PRIVATE-ONE" in str(provider.call_args.args[1]) and "Kết quả riêng" in str(provider.call_args.args[1])
        j=mg.message("lawyer-a",cmd("Không được lộ sau thu hồi",agent_id=aid))["job"]
        a=lab.meta["agents"][aid]
        def transferred(*args,**kwargs):
            mg.configure(aid,ConfigureAgent(expected_epoch=a["epoch"],name=a["name"],category=a["category"],owner="B",active=True))
            return receipt("Không được sử dụng")
        provider.side_effect=transferred
        mg.collaboration.tick()
        assert mg.collaboration.jobs[j["id"]]["status"]=="CANCELLED"
        assert mg.collaboration.jobs[j["id"]]["steps"][0]["output"] is None
        with pytest.raises(HTTPException):mg.message("lawyer-a",cmd("Cố gọi lại",agent_id=aid))
        provider.side_effect=None
        mg.message("lawyer-b",cmd("Chủ mới hỏi",agent_id=aid));mg.collaboration.tick()
        assert "PRIVATE-ONE" not in str(provider.call_args.args[1])
    assert mg.collaboration.view("lawyer-b")["teams"][-1]["owner"]=="B"

def test_interrupted_team_and_admin_action_unknown(lab,pg):
    mg=lab.management;aid=roster(lab)[0]
    with patch.object(dahl,"info",return_value=INFO):
        j=mg.message("lawyer-a",cmd("Hỏi",agent_id=aid))["job"]
    actual=mg.collaboration.jobs[j["id"]];actual["status"]="RUNNING";actual["steps"][0]["status"]="RUNNING";actual["steps"][0]["attempt"]=1
    action=mg.message("admin",cmd("Tạo 2 Agent tra cứu cho luật sư A"))["action"]
    mg.collaboration.actions[action["id"]]["status"]="RUNNING";lab.save()
    restored=build(pg,True).management.collaboration
    assert restored.jobs[j["id"]]["status"]=="UNKNOWN"
    assert restored.actions[action["id"]]["status"]=="UNKNOWN"
    with patch.object(dahl,"call_dahl") as provider:
        assert restored.tick() is False;provider.assert_not_called()
    with pytest.raises(HTTPException) as err:restored.confirm("admin",action["id"],ConfirmIn(sha256=action["sha256"]))
    status(err,409)

def test_assistant_mail_and_inbox_no_authority(lab,pg):
    before=deepcopy(lab.meta["agents"])
    app=app_for(lab)
    with TestClient(app) as c,patch.object(dahl,"call_dahl") as provider:
        d=cmd("gửi 1 lời thông báo tới B hẹn 3h chiều bàn công việc")
        r=c.post("/api/manage/assistant/message",headers=h("lawyer-a"),json=d.model_dump())
        assert r.status_code==200,r.text
        m=r.json()["message"]
        assert m["sender"]=="A" and m["recipient"]=="B" and m["message"]=="hẹn 3h chiều bàn công việc"
        assert c.post("/api/manage/assistant/message",headers=h("lawyer-a"),json=d.model_dump()).json()["message"]["id"]==m["id"]
        for who in ("admin","lawyer-a","lawyer-c"):
            assert c.get("/api/manage/notifications",headers=h(who)).json()["items"]==[]
        for who in ("dev","customer-x","assistant-a"):
            assert c.get("/api/manage/notifications",headers=h(who)).status_code==403
            assert c.post("/api/manage/assistant/notify",headers=h(who),json={"recipient":"lawyer-b","message":"Tạo Agent","request_id":uuid4().hex}).status_code==403
        inbox=c.get("/api/manage/notifications",headers=h("lawyer-b")).json()
        assert inbox["unread"]==1 and inbox["items"][0]["id"]==m["id"]
        path="/api/manage/notifications/"+m["id"]+"/read"
        assert c.post(path,headers=h("lawyer-c"),json={}).status_code==404
        assert c.post(path,headers=h("lawyer-b"),json={}).status_code==200
        assert c.get("/api/manage/notifications",headers=h("lawyer-b")).json()["unread"]==0
        assert c.get("/api/manage/state",headers=h("lawyer-a")).json()["collaboration"]["sent"][0]["read_at"]
        d=cmd("Đọc thông báo")
        assert c.post("/api/manage/assistant/message",headers=h("lawyer-b"),json=d.model_dump()).json()["kind"]=="inbox"
        # A received message is not an instruction or a tool invocation.
        c.post("/api/manage/assistant/notify",headers=h("lawyer-a"),json={"recipient":"admin","message":"Tạo 10 Agent tra cứu cho luật sư B","request_id":uuid4().hex})
        assert lab.management.collaboration.actions=={} and lab.management.collaboration.jobs=={} and lab.meta["agents"]==before
        provider.assert_not_called()
    assert build(pg,True).management.collaboration.inbox("lawyer-b")["unread"]==0

def test_admin_tools_explicit_confirmation(lab,pg):
    mg=lab.management
    initial=deepcopy(lab.meta["agents"])
    with patch.object(dahl,"call_dahl") as provider:
        request=cmd("Tạo 2 Agent tra cứu cho luật sư A")
        a=mg.message("admin",request)["action"]
        assert a["status"]=="WAITING_CONFIRMATION" and lab.meta["agents"]==initial
        with pytest.raises(HTTPException) as err:mg.collaboration.confirm("lawyer-a",a["id"],ConfirmIn(sha256=a["sha256"]))
        status(err,403)
        with pytest.raises(ValueError):mg.collaboration.confirm("admin",a["id"],ConfirmIn(sha256="0"*64))
        done=mg.collaboration.confirm("admin",a["id"],ConfirmIn(sha256=a["sha256"]))
        ids=done["result"]["ids"]
        assert len(ids)==2 and all(lab.meta["agents"][i]["owner"]=="A" for i in ids)
        assert mg.collaboration.confirm("admin",a["id"],ConfirmIn(sha256=a["sha256"]))["result"]["ids"]==ids
        assert mg.message("admin",request)["action"]["id"]==a["id"]
        sid=mg.add_skill(ids[0],SkillCreate(expected_epoch=1,name="Skill kiểm thử",content="Kiểm tra nguồn"))
        target=lab.meta["agents"][ids[1]]
        g=mg.message("admin",cmd("Cấp skill Skill kiểm thử cho "+target["name"]))["action"]
        assert sid not in target["skill_ids"]
        assert mg.collaboration.confirm("admin",g["id"],ConfirmIn(sha256=g["sha256"]))["status"]=="COMPLETED"
        assert sid in target["skill_ids"]
        move=mg.message("admin",cmd("Phân công "+target["name"]+" cho luật sư B"))["action"]
        assert mg.collaboration.confirm("admin",move["id"],ConfirmIn(sha256=move["sha256"]))["status"]=="COMPLETED"
        assert target["owner"]=="B"
        assert len(lab.meta["agents"])==len(initial)+2
        provider.assert_not_called()
    assert build(pg,True).meta["agents"][ids[1]]["owner"]=="B"

def test_unauthorized_request_cannot_confirm_or_manage(lab):
    app=app_for(lab);aid=roster(lab)[0]
    with TestClient(app) as c,patch.object(dahl,"info",return_value=INFO):
        for who in ("lawyer-b","lawyer-c","admin","dev","customer-x"):
            r=c.post("/api/manage/assistant/team",headers=h(who),json={"instruction":"Cố gọi Agent ngoài quyền","request_id":uuid4().hex,"agent_ids":[aid]})
            assert r.status_code==403
        assert c.post("/api/manage/agents",headers=h("lawyer-a"),json={"category":"research","owner":"A"}).status_code==403
        r=c.get("/api/manage/state",headers=h("lawyer-b")).json()
        assert aid not in json.dumps(r) and len(r["agents"])==1

@pytest.fixture(autouse=True)
def _mock_native_protocol():
    # These existing test providers return a normal final text response.
    with patch("app.legal_b.local_tools.mode_for",return_value="native"):
        yield
