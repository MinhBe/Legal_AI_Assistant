"""Routing and entity tag search tests; never create product cases or call Dahl."""
from uuid import uuid4
from pathlib import Path
from unittest.mock import patch,MagicMock
import asyncio,json
import pytest,httpx
from fastapi import FastAPI,HTTPException,Request
from fastapi.testclient import TestClient
from pydantic import ValidationError
from app.legal_b.local_identity import LAWYER_NAMES,route_question
from app.legal_b.local_case_desk import Submit,hash_of
from app.legal_b import local_v55 as v55,local_audit as au,local_dahl as dahl
from test_local_b03_pg import pg,lab,build

@pytest.mark.parametrize("text,selected,result",[
    ("Tra cứu luật lao động 2026",None,("Tra cứu luật lao động 2026",None)),
    ("Tra cứu luật lao động 2026 /luatsu",None,("Tra cứu luật lao động 2026","POOL")),
    ("/luatsu Tra cứu luật lao động 2026",None,("Tra cứu luật lao động 2026","POOL")),
    ("Đọc https://example.org/a/b và ngày 01/12/2026",None,("Đọc https://example.org/a/b và ngày 01/12/2026",None)),
    ("Tôi muốn hỏi về luật sư C",None,("Tôi muốn hỏi về luật sư C",None)),
    ("Câu hỏi /LUATSU",None,("Câu hỏi","POOL")),
])
def test_route_question(text,selected,result):
    assert route_question(text,selected)==result

@pytest.mark.parametrize("text,selected",[
    ("/luatsu A",None),("/luatsu",None),("Câu hỏi /luatsu D",None),
    ("Câu hỏi /luatsu A","B"),("Câu hỏi","C")])
def test_invalid_selection(text,selected):
    with pytest.raises(ValueError):route_question(text,selected)

def submit(l,customer="customer-x",lawyer="A",question="Câu hỏi"):
    return l.desk.submit(customer,Submit(question=question,lawyer=lawyer,
          thread_id=customer+"-"+uuid4().hex,request_id=uuid4().hex))

def test_route_scope_persistence_and_replay(lab,pg):
    l=lab
    d=Submit(question="Kiểm tra định tuyến",thread_id="customer-x-"+uuid4().hex,request_id=uuid4().hex,lawyer="B")
    with patch.object(dahl,"call_dahl") as call:
        c=l.desk.submit("customer-x",d)
        assert c["lawyer"]=="B"
        assert l.desk.submit("customer-x",d)["id"]==c["id"]
        with pytest.raises(ValueError):l.desk.submit("customer-x",d.model_copy(update={"lawyer":"C"}))
        with pytest.raises(HTTPException):l.desk.submit("lawyer-a",d)
        with pytest.raises(ValidationError):Submit(question="bad",thread_id=d.thread_id,request_id=d.request_id,lawyer="D")
        a=submit(l);cc=submit(l,lawyer="C")
        assert a["lawyer"]=="A" and cc["lawyer"]=="C"
        assert not l.desk.tick()
        call.assert_not_called()
    restored=build(pg,True)
    with patch.object(dahl,"info",return_value={}):
        for who,case in [("lawyer-a",a),("lawyer-b",c),("lawyer-c",cc)]:
            state=restored.management.snapshot(who)
            assert [x["id"] for x in state["cases"]]==[case["id"]]
            assert state["lawyers"][0]["name"]==LAWYER_NAMES[case["lawyer"]]
        with pytest.raises(HTTPException):restored.desk.get(c["id"],"lawyer-a")
        with pytest.raises(HTTPException):restored.desk.get(c["id"],"customer-y")
        assert restored.desk.get(c["id"],"customer-x")["lawyer"]=="B"

def test_legacy_default_a_idempotency(lab):
    d=Submit(question="Legacy",thread_id="customer-x-"+uuid4().hex,request_id=uuid4().hex)
    c=lab.desk.submit("customer-x",d)
    assert lab.desk.cases[c["id"]]["request_hash"]==hash_of(["customer-x",d.thread_id,d.question])
    assert lab.desk.submit("customer-x",d)["id"]==c["id"]

@pytest.mark.parametrize("lawyer",["A","B","C"])
def test_frontend_proxy_rejects_customer_selection(lab,lawyer):
    req=Request({"type":"http","method":"POST","path":"/api/chat","headers":[(b"x-lawvn-demo-account",b"customer-x")]})
    with patch.object(v55.httpx,"Client") as client:
        d=v55.ChatIn(message="Tra cứu luật lao động 2026 /luatsu "+lawyer,thread_id="customer-x-"+uuid4().hex,request_id=uuid4().hex)
        with pytest.raises(HTTPException) as exc:v55.chat(d,req)
        assert exc.value.status_code==422
        with pytest.raises(HTTPException) as exc:v55.chat(v55.ChatIn(message="Tra cứu luật lao động 2026",lawyer=lawyer),req)
        assert exc.value.status_code==422
        assert not lab.desk.cases
        client.assert_not_called()

def test_audit_entity_and_keyword_filters(lab,pg):
    a=submit(lab,lawyer="A",question="luật lao động 2026")
    b=submit(lab,lawyer="B",question="luật lao động 2026")
    y=submit(lab,customer="customer-y",lawyer="A",question="luật lao động 2026")
    unrelated=submit(lab,lawyer="A",question="bảo hiểm")
    with pg.connect() as db:
        for c in (a,b,y,unrelated):
            au.record(db,"test_tag","TAG_TEST",{"text":c["question"]},actor="system",case_id=c["id"])
        au.record(db,"test_tag","TAG_TEST",{"text":"luật lao động 2026"},actor="lawyer-a")
    app=FastAPI();au.register_routes(app,pg.connect)
    with TestClient(app) as c:
        params={"category":"test_tag","lawyer":"A","customer":"customer-x","q":"lao động"}
        r=c.get("/api/audit/events",headers={"X-LawVN-Demo-Account":"dev"},params=params)
        assert r.status_code==200,r.text
        assert [x["case_id"] for x in r.json()["events"]]==[a["id"]]
        assert c.get("/api/audit/events",headers={"X-LawVN-Demo-Account":"admin"},params=params).status_code==403
        assert c.get("/api/audit/events",headers={"X-LawVN-Demo-Account":"lawyer-a"},params=params).status_code==403
        assert c.get("/api/audit/events",headers={"X-LawVN-Demo-Account":"dev"},params={**params,"lawyer":"Z"}).status_code==422
        r=c.get("/api/audit/events",headers={"X-LawVN-Demo-Account":"dev"},params={**params,"q":"%"})
        assert r.status_code==200 and not r.json()["events"]
