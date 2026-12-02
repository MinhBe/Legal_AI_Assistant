"""Owner-scoped live-state reads with disposable PostgreSQL and no provider."""
from uuid import uuid4
from unittest.mock import patch
import json
import pytest
from fastapi.testclient import TestClient
from app.legal_b import local_dahl as dahl
from app.legal_b.local_management import UnifiedCommand,CaseCreate,CreateAgents
from app.legal_b.local_collaboration import MailIn
from test_local_b03_pg import pg,lab,build
from test_local_intake_pg import app_for
from test_local_v55_management import receipt

def cmd(text,case=None):return UnifiedCommand(instruction=text,request_id=uuid4().hex,case_id=case)
def h(who):return {"X-LawVN-Demo-Account":who}
def create(mg,q,owner,customer="customer-x"):
    return mg.create_case(CaseCreate(question=q,customer=customer,lawyer=owner,request_id=uuid4().hex))
def answer(mg,who,q,cid=None):
    x=mg.message(who,cmd(q,cid))
    assert x["kind"] in ("answer","inbox"),x
    t=x["turn"]
    assert t["status"]=="COMPLETED" and t["source"]=="LOCAL_REGISTRY" and t["receipt"] is None
    return t

def test_pending_and_mail_scope(lab,pg):
    mg=lab.management
    a=create(mg,"CASE-A-PRIVATE","A")
    b=create(mg,"CASE-B-PRIVATE","B")
    with TestClient(app_for(lab)) as c,patch.object(dahl,"call_dahl") as model,patch.object(dahl,"info",return_value={"configured":False}):
        r=c.post("/api/desk/submit",headers=h("customer-z"),json={"question":"UNASSIGNED-PRIVATE","thread_id":"customer-z-"+uuid4().hex,"request_id":uuid4().hex})
        assert r.status_code==200,r.text
        pending=r.json()["id"]
        def mail(src,dst,message):
            return mg.collaboration.send_mail(src,MailIn(recipient=dst,message=message,request_id=uuid4().hex))
        ma=mail("lawyer-b","lawyer-a","ONLY-A-MAIL")
        mb=mail("lawyer-a","lawyer-b","ONLY-B-MAIL")
        mm=mail("lawyer-a","admin","ONLY-MANAGEMENT-MAIL")
        for q in ("Còn cái gì pending không?", "Quản lý cần xem còn việc gì chờ xử lý", "kiem tra pending"):
            t=answer(mg,"admin",q)
            assert "Hiện có 3 hồ sơ chưa hoàn tất" in t["answer"]
            assert "Chờ phân công: 1" in t["answer"]
            assert "Chưa bắt đầu xử lý: 2" in t["answer"]
            assert "Thông báo chưa đọc của bạn: 1" in t["answer"]
            assert {l["id"] for l in t["links"]}=={a,b,pending}
            assert all(s not in t["answer"] for s in ("CASE-A-PRIVATE","CASE-B-PRIVATE","UNASSIGNED-PRIVATE","ONLY-A-MAIL","ONLY-B-MAIL"))
        for who,own,other in [("lawyer-a",a,b),("lawyer-b",b,a)]:
            t=answer(mg,who,"Có việc gì cần xử lý không?")
            assert "Hiện có 1 hồ sơ chưa hoàn tất" in t["answer"]
            assert {l["id"] for l in t["links"]}=={own}
            assert "Chờ phân công:" not in t["answer"]
        for who,expected in (("admin","ONLY-MANAGEMENT-MAIL"),("lawyer-a","ONLY-A-MAIL"),("lawyer-b","ONLY-B-MAIL"),("lawyer-c",None)):
            for q in ("Có thông báo mới không?", "Kiểm tra hộp thư", "Đọc thông báo"):
                t=answer(mg,who,q)
                for marker in ("ONLY-MANAGEMENT-MAIL","ONLY-A-MAIL","ONLY-B-MAIL"):
                    assert (marker in t["answer"])==(marker==expected)
                assert mg.collaboration.inbox(who)["unread"]==int(expected is not None)
        assert "ONLY-B-MAIL" not in answer(mg,"admin","Xem thông báo của luật sư B")["answer"]
        assert "ONLY-B-MAIL" not in answer(mg,"lawyer-a","Xem hộp thư của luật sư B")["answer"]
        assert not any(m["read_at"] for m in mg.collaboration.mail.values())
        t=answer(mg,"lawyer-a","Còn gì pending không",a)
        assert {l["id"] for l in t["links"]}=={a} and "Thông báo" not in t["answer"]
        for who in ("dev","customer-x","assistant-a"):
            r=c.post("/api/manage/assistant/message",headers=h(who),json=cmd("Còn pending không?").model_dump())
            assert r.status_code==403
        assert c.post("/api/manage/assistant/message",headers=h("lawyer-b"),json=cmd("Còn pending không?",a).model_dump()).status_code==404
        assert not mg.private.tick()
        model.assert_not_called()
    restored=build(pg,True).management
    assert restored.private.view("ADMIN")[-1]["source"]=="LOCAL_REGISTRY"
    assert len(restored.desk.cases)==3

def test_reads_refresh_and_no_foreign_skills(lab):
    mg=lab.management
    with patch.object(dahl,"call_dahl") as model:
        before=answer(mg,"admin","Còn pending không?")
        assert "Hiện có 0 hồ sơ" in before["answer"]
        cid=create(mg,"NEW-CASE","C")
        assert "Hiện có 1 hồ sơ" in answer(mg,"admin","Còn pending không?")["answer"]
        assert "Hiện có 0 hồ sơ" in answer(mg,"lawyer-a","Còn pending không?")["answer"]
        assert {l["id"] for l in answer(mg,"lawyer-c","Còn pending không?")["links"]}=={cid}
        mg.create(CreateAgents(category="review",name="OWN-TEAM-SENTINEL",owner="A"))
        mg.create(CreateAgents(category="research",name="OTHER-TEAM-SENTINEL",owner="B"))
        t=answer(mg,"lawyer-a","Xem Skill được cấp cho tôi")
        assert "OWN-TEAM-SENTINEL" in t["answer"] and "OTHER-TEAM-SENTINEL" not in t["answer"]
        model.assert_not_called()

def test_local_reads_do_not_enter_provider_history(lab):
    mg=lab.management
    mg.collaboration.send_mail("lawyer-a",MailIn(recipient="admin",message="MAIL-LOCAL-ONLY-SENTINEL",request_id=uuid4().hex))
    with patch.object(dahl,"info",return_value={"configured":True,"models":[dahl.DEFAULT],"default":dahl.DEFAULT}),patch.object(dahl,"call_dahl",return_value=receipt("Phản hồi")) as model:
        assert "MAIL-LOCAL-ONLY-SENTINEL" in answer(mg,"admin","Kiểm tra hộp thư")["answer"]
        assert mg.message("admin",cmd("Chào bạn"))["kind"]=="answer"
        assert mg.private.tick()
        assert model.call_count==1
        assert "MAIL-LOCAL-ONLY-SENTINEL" not in json.dumps(model.call_args.args[1],ensure_ascii=False)

@pytest.fixture(autouse=True)
def _mock_native_protocol():
    # These existing test providers return a normal final text response.
    with patch("app.legal_b.local_tools.mode_for",return_value="native"):
        yield
