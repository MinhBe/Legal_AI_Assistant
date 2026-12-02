"""Case workspaces use canonical IDs and isolated PostgreSQL, no live provider."""
from uuid import uuid4
from copy import deepcopy
from unittest.mock import patch
import pytest
import json,pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.legal_b.local_case_desk import Submit
from app.legal_b.local_management import UnifiedCommand,CaseCreate,Command
from app.legal_b import local_dahl as dahl
from test_local_b03_pg import pg,lab,build
from test_local_intake_pg import app_for
from test_local_v55_management import receipt

INFO={"configured":True,"models":[dahl.DEFAULT],"default":dahl.DEFAULT}
def h(who):return {"X-LawVN-Demo-Account":who}
def cmd(text,cid=None):return UnifiedCommand(instruction=text,request_id=uuid4().hex,case_id=cid)
def create(mg,q,owner="A",customer="customer-x"):
    return mg.create_case(CaseCreate(question=q,customer=customer,lawyer=owner,request_id=uuid4().hex))

def test_assignment_provisions_workspace_and_acl(lab,pg):
    mg=lab.management
    with TestClient(app_for(lab)) as c,patch.object(dahl,"call_dahl") as model:
        r=c.post("/api/desk/submit",headers=h("customer-x"),json=dict(question="PENDING-PRIVATE",thread_id="customer-x-"+uuid4().hex,request_id=uuid4().hex))
        assert r.status_code==200,r.text
        cid=r.json()["id"];path="/api/manage/cases/"+cid+"/workspace"
        for who in ("lawyer-a","lawyer-b","lawyer-c"):
            assert c.get("/api/manage/workspaces",headers=h(who)).json()==[]
            assert c.get(path,headers=h(who)).status_code==404
        assert c.post("/api/desk/cases/"+cid+"/assign",headers=h("admin"),json={"lawyer":"A"}).status_code==200
        rows=c.get("/api/manage/workspaces",headers=h("lawyer-a")).json()
        assert len(rows)==1 and rows[0]["workspace_id"]==cid and "question" not in rows[0]
        w=c.get(path,headers=h("lawyer-a")).json()
        assert w["workspace_id"]==cid and w["case"]["question"]=="PENDING-PRIVATE"
        assert w["turns"]==w["legacy_turns"]==[]
        for who in ("lawyer-b","lawyer-c"):
            assert c.get(path,headers=h(who)).status_code==404
            assert c.post("/api/manage/assistant/message",headers=h(who),json=cmd("Xem hồ sơ",cid).model_dump()).status_code==404
        for who in ("admin","dev","customer-x"):
            assert c.get(path,headers=h(who)).status_code==403
            assert c.get("/api/manage/workspaces",headers=h(who)).status_code==403
        assert c.post("/api/desk/cases/"+cid+"/assign",headers=h("admin"),json={"lawyer":"B"}).status_code==409
        other=create(mg,"SECOND-CASE")
        assert {r["workspace_id"] for r in c.get("/api/manage/workspaces",headers=h("lawyer-a")).json()}=={cid,other}
        assert len(lab.desk.cases)==2
        model.assert_not_called()
    assert {r["workspace_id"] for r in build(pg,True).management.workspace_index("lawyer-a")}=={cid,other}

def test_chat_history_and_planner_are_case_scoped(lab,pg):
    mg=lab.management
    a=create(mg,"CASE-ALPHA-SENTINEL")
    b=create(mg,"CASE-BETA-SENTINEL")
    # Historical turns were stored before isolation and cannot be trusted as
    # context. Keep the record without using it in new prompts.
    mg.private.threads["A"].append(dict(id=uuid4().hex,request_id=uuid4().hex,request_hash="legacy",
        question="LEGACY-MIXED-SENTINEL",answer="LEGACY-ANSWER",context_case_id=a,status="COMPLETED",created=1))
    with patch.object(dahl,"info",return_value=INFO),patch.object(dahl,"call_dahl",side_effect=[receipt("PERSONAL-REPLY"),receipt("ALPHA-REPLY"),receipt("BETA-REPLY"),receipt("ALPHA-FOLLOWUP"),receipt("PERSONAL-FOLLOWUP")]) as provider:
        def run(text,cid=None):
            d=cmd(text,cid)
            result=mg.message("lawyer-a",d)
            assert result["kind"]=="answer",result
            assert mg.private.tick()
            assert mg.message("lawyer-a",d)["turn"]["id"]==result["turn"]["id"]
            return json.dumps(provider.call_args.args[1],ensure_ascii=False)
        personal=run("PERSONAL-SENTINEL")
        alpha=run("ALPHA-QUESTION",a)
        beta=run("BETA-QUESTION",b)
        follow=run("ALPHA-FOLLOW",a)
        again=run("PERSONAL-FOLLOW")
        assert "CASE-ALPHA-SENTINEL" in alpha and "CASE-BETA-SENTINEL" in beta
        assert "ALPHA-QUESTION" in follow and "ALPHA-REPLY" in follow
        assert "PERSONAL-SENTINEL" in again and "PERSONAL-REPLY" in again
        assert all(x not in personal+again for x in ("CASE-ALPHA-SENTINEL","CASE-BETA-SENTINEL","ALPHA-REPLY","BETA-REPLY"))
        assert all(x not in alpha+follow for x in ("PERSONAL-SENTINEL","PERSONAL-REPLY","CASE-BETA-SENTINEL","BETA-REPLY","LEGACY-MIXED-SENTINEL"))
        assert all(x not in beta for x in ("PERSONAL-SENTINEL","ALPHA-REPLY","CASE-ALPHA-SENTINEL","LEGACY-MIXED-SENTINEL"))
        assert provider.call_count==5
        from app.legal_b.local_management import CreateAgents
        mg.create(CreateAgents(category="research",owner="A"))
        mg.command(a,"lawyer-a",Command(instruction="Tra cứu căn cứ",request_id=uuid4().hex))
        p=json.dumps(mg.planner_messages(lab.desk.cases[a],lab.desk.cases[a]["run"]),ensure_ascii=False)
        assert "ALPHA-REPLY" in p and all(x not in p for x in ("PERSONAL-REPLY","BETA-REPLY","LEGACY-ANSWER"))
    assert len(mg.snapshot("lawyer-a")["private_chat"])==2
    w=mg.workspace(a,"lawyer-a")
    assert len(w["turns"])==2 and len(w["legacy_turns"])==1
    assert len(mg.workspace(b,"lawyer-a")["turns"])==1
    assert lab.desk.public(lab.desk.cases[a])["reply"] is None
    restored=build(pg,True).management
    assert restored.workspace(a,"lawyer-a")["turns"]==w["turns"]
    assert restored.workspace(b,"lawyer-a")["turns"]==mg.workspace(b,"lawyer-a")["turns"]

def test_local_reads_without_dahl_and_no_cross_case_data(lab):
    mg=lab.management
    a=create(mg,"ALPHA-FACT")
    b=create(mg,"BETA-FACT")
    foreign=create(mg,"FOREIGN-FACT","B")
    from app.legal_b.local_management import CreateAgents
    own=mg.create(CreateAgents(category="research",name="OWN-AGENT-SENTINEL",owner="A"))[0]
    mg.create(CreateAgents(category="review",name="FOREIGN-AGENT-SENTINEL",owner="B"))
    with patch.object(dahl,"call_dahl") as model:
        r=mg.message("lawyer-a",cmd("nói tôi nghe các agent hiện tại của tôi đang là những ai"))["turn"]
        assert r["source"]=="LOCAL_REGISTRY" and "OWN-AGENT-SENTINEL" in r["answer"] and "FOREIGN-AGENT-SENTINEL" not in r["answer"]
        latest=mg.message("lawyer-a",cmd("xem hồ sơ khách X mới nhất cho tôi"))["turn"]
        assert latest["links"][0]["id"]==b
        assert all(x not in latest["answer"] for x in ("ALPHA-FACT","BETA-FACT","FOREIGN-FACT"))
        current=mg.message("lawyer-a",cmd("Xem hồ sơ này",a))["turn"]
        assert "ALPHA-FACT" in current["answer"] and "BETA-FACT" not in current["answer"]
        refused=mg.message("lawyer-a",cmd("xem hồ sơ khách X mới nhất",a))["turn"]
        assert "ALPHA-FACT" not in refused["answer"] and "BETA-FACT" not in refused["answer"]
        with pytest.raises(HTTPException):mg.message("lawyer-a",cmd("Xem hồ sơ",foreign))
        assert not mg.private.tick()
        model.assert_not_called()

def test_revoke_before_case_chat_provider(lab):
    mg=lab.management;cid=create(mg,"REVOCATION-FACT")
    with patch.object(dahl,"info",return_value=INFO),patch.object(dahl,"call_dahl") as model:
        t=mg.message("lawyer-a",cmd("Câu hỏi riêng về hồ sơ",cid))["turn"]
        lab.desk.cases[cid]["lawyer"]="B" # simulate future reassignment
        assert mg.private.tick()
        model.assert_not_called()
    assert mg.private.threads["A"][-1]["status"]=="CANCELLED"
    with pytest.raises(HTTPException):mg.workspace(cid,"lawyer-a")
    assert mg.workspace(cid,"lawyer-b")["turns"]==[]

@pytest.fixture(autouse=True)
def _mock_native_protocol():
    # These existing test providers return a normal final text response.
    with patch("app.legal_b.local_tools.mode_for",return_value="native"):
        yield
