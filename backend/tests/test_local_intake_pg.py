"""Local intake regression: real isolated PostgreSQL, no production data or model calls."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch, MagicMock
from uuid import uuid4
import asyncio,json
import httpx,pytest
from fastapi import FastAPI,HTTPException,Request
from fastapi.testclient import TestClient
from app.legal_b.local_case_desk import register_desk,Submit,IntakeAssign
from app.legal_b.local_management import register_management
from app.legal_b.local_identity import route_question,LAWYER_NAMES
from app.legal_b import local_dahl as dahl,local_v55 as v55,local_audit as au,local_research,local_usage
from test_local_b03_pg import pg,lab,build

def headers(actor):return {"X-LawVN-Demo-Account":actor}
def payload(q="Nghỉ việc năm 2026",who="customer-x"):
    return dict(question=q,thread_id=who+"-"+uuid4().hex,request_id=uuid4().hex)
def app_for(l):
    app=FastAPI()
    app.state.lab=l
    register_desk(app);register_management(app)
    return app
def sse(res):
    async def read():
        return "".join([x.decode() if isinstance(x,bytes) else x async for x in res.body_iterator])
    return asyncio.run(read())
def test_queue_and_customer_projection(lab,pg):
    app=app_for(lab)
    with patch.object(dahl,"call_dahl") as model, patch.object(dahl,"info",return_value={}):
        with TestClient(app) as c:
            p=payload("Nghỉ việc năm 2026 — SECRET-CUSTOMER-X")
            r=c.post("/api/desk/submit",headers=headers("customer-x"),json=p)
            assert r.status_code==200,r.text
            ticket=r.json();cid=ticket["id"];path="/api/desk/cases/"+cid
            assert ticket["status"]=="UNASSIGNED" and "lawyer" not in ticket
            assert c.post("/api/desk/submit",headers=headers("customer-x"),json=p).json()["id"]==cid
            assert c.post("/api/desk/submit",headers=headers("customer-x"),json={**p,"lawyer":"A"}).status_code==422
            assert c.get("/api/desk/intake",headers=headers("customer-x")).status_code==403
            assert c.get("/api/desk/intake",headers=headers("dev")).status_code==403
            assert c.get(path,headers=headers("customer-y")).status_code==404
            for who in ("lawyer-a","lawyer-b","lawyer-c","dev"):
                assert c.get(path,headers=headers(who)).status_code==404
                assert c.get(path+"/events",headers=headers(who)).status_code==404
                assert c.get("/api/desk/cases",headers=headers(who)).json()==[]
                assert c.get("/api/desk/intake",headers=headers(who)).status_code==403
                for body in ({},{"lawyer":"B"}):
                    assert c.post(path+"/assign",headers=headers(who),json=body).status_code==403
                if who.startswith("lawyer-"):
                    state=c.get("/api/manage/state",headers=headers(who)).json()
                    assert state["cases"]==[] and state["intake"]==[]
                    assert cid not in json.dumps(state) and "SECRET" not in json.dumps(state)
            assert c.post(path+"/assign",headers=headers("customer-x"),json={}).status_code==403
            admin=c.get("/api/manage/state",headers=headers("admin")).json()
            assert admin["cases"][0]["lawyer"]=="POOL"
            assert admin["intake"][0]["id"]==cid
            assert c.get(path+"/events",headers=headers("admin")).json()["status"]=="UNASSIGNED"
            assert c.post(path+"/assign",headers=headers("admin"),json={}).status_code==422
            assert c.post(path+"/assign",headers=headers("admin"),json={"lawyer":"B"}).status_code==200
            assert c.get(path,headers=headers("lawyer-b")).json()["question"]==ticket["question"]
            assert c.get(path,headers=headers("lawyer-a")).status_code==404
            public=c.get(path,headers=headers("customer-x")).json()
            assert public["status"]=="RECEIVED" and "lawyer" not in public and "assigned_by" not in public
            assert c.get(path+"/events",headers=headers("customer-x")).status_code==403
            assert c.post(path+"/assign",headers=headers("lawyer-a"),json={}).status_code==403
            assert c.post(path+"/assign",headers=headers("admin"),json={"lawyer":"C"}).status_code==409
            assert c.post("/api/desk/submit",headers=headers("customer-x"),json=p).json()["id"]==cid
            assert c.get("/api/desk/intake",headers=headers("lawyer-a")).status_code==403
            assert c.get("/api/desk/intake",headers=headers("admin")).json()==[]
            assert c.get("/api/desk/cases",headers=headers("lawyer-b")).json()[0]["id"]==cid
            assert c.get("/api/desk/cases",headers=headers("lawyer-a")).json()==[]
            assert c.get("/api/desk/cases",headers=headers("lawyer-c")).json()==[]
            assert not lab.desk.tick()
        model.assert_not_called()
    restored=build(pg,True)
    assert restored.desk.cases[cid]["lawyer"]=="B"
    assert restored.desk.cases[cid]["assigned_by"]=="admin"
    assert len([e for e in restored.desk.cases[cid]["events"] if e["event"].get("name")=="lawvn.case.assigned"])==1
    with pg.connect() as db:
        assert db.execute(f"SELECT count(*) FROM {au.TABLE} WHERE case_id=%s AND action=%s",(cid,"lawvn.case.assigned")).fetchone()[0]==1

def test_concurrent_admin_assign_one_winner(lab,pg):
    p=payload("Bảo hiểm xã hội",who="customer-y")
    app=app_for(lab)
    with TestClient(app) as c:
        ticket=c.post("/api/desk/submit",headers=headers("customer-y"),json=p).json()
        cid=ticket["id"];path="/api/desk/cases/"+cid
        gate=Barrier(3)
        def claim(who,body):
            gate.wait(timeout=8)
            return c.post(path+"/assign",headers=headers(who),json=body).status_code
        with ThreadPoolExecutor(max_workers=3) as pool:
            fs=[pool.submit(claim,"admin",{"lawyer":owner}) for owner in ("A","B","C")]
            results=[f.result(timeout=15) for f in fs]
        assert sorted(results)==[200,409,409]
        owner=lab.desk.cases[cid]["lawyer"]
        assert c.get(path,headers=headers("lawyer-"+owner.lower())).status_code==200
        assert not lab.desk.intake("admin")
        assert c.get("/api/desk/intake",headers=headers("lawyer-a")).status_code==403
    assert build(pg,True).desk.cases[cid]["lawyer"]==owner

@pytest.mark.parametrize("message,expected",[
    ("Luật lao động 2026 /luatsu",("Luật lao động 2026","POOL")),
    ("/luatsu Luật lao động 2026",("Luật lao động 2026","POOL")),
    ("Luật lao động 2026",("Luật lao động 2026",None)),
    ("Đọc https://example.org/a/b ngày 01/12/2026",("Đọc https://example.org/a/b ngày 01/12/2026",None)),
    ("Tôi hỏi về luật sư C",("Tôi hỏi về luật sư C",None)),
])
def test_route_intent(message,expected):assert route_question(message)==expected

@pytest.mark.parametrize("message,selected",[
    ("/luatsu",None),("Câu hỏi /luatsu A",None),("/luatsu B",None),
    ("Câu hỏi","B"),("Câu hỏi /luatsu /luatsu",None),
])
def test_reject_named_route(message,selected):
    with pytest.raises(ValueError):route_question(message,selected)

def test_chat_sse_no_name_or_model(lab):
    req=Request({"type":"http","method":"POST","path":"/api/chat","headers":[(b"x-lawvn-demo-account",b"customer-x")]})
    client=MagicMock();client.__enter__.return_value=client
    def post(url,headers,json):
        out=lab.desk.submit(headers["X-LawVN-Demo-Account"],Submit(**json,lawyer="POOL"))
        out.pop("lawyer",None)
        return httpx.Response(200,json=out)
    client.post.side_effect=post
    d=v55.ChatIn(message="Luật 2026 /luatsu",thread_id="customer-x-"+uuid4().hex,request_id=uuid4().hex)
    with patch.object(v55.httpx,"Client",return_value=client),patch.object(dahl,"call_dahl") as model:
        body=sse(v55.chat(d,req))
        assert 'case_received' in body and 'UNASSIGNED' in body
        assert '"lawyer"' not in body and '"lawyer_name"' not in body
        assert all(name not in body for name in LAWYER_NAMES.values())
        assert "lawyer" not in client.post.call_args.kwargs["json"]
        with patch.object(local_research,"request_research",return_value={"status":"ok","answer":"Nội dung minh họa [fixture-1]","citations":[{"chunk_id":"fixture-1","doc_title":"Nguồn thử","provision_ref":"Điều 1"}]}) as lookup:
            plain=sse(v55.chat(v55.ChatIn(message="Luật 2026"),req))
            lookup.assert_called_once()
        assert "STAGING_RESEARCH" in plain and "case_received" not in plain and "Nguồn thử" in plain
        assert client.post.call_count==1 and len(lab.desk.cases)==1
        model.assert_not_called()
    with pytest.raises(HTTPException) as err:v55.chat(v55.ChatIn(message="Luật 2026",lawyer="B"),req)
    assert err.value.status_code==422

def test_role_html():
    customer=v55.render_demo(False)
    internal=v55.render_demo(True)
    assert all(n not in customer for n in LAWYER_NAMES.values())
    assert all(n in internal for n in LAWYER_NAMES.values())
    assert "lawyer-route-menu" not in customer
    assert "{id:'lawyer_intake'" not in internal and "intake-board" in internal

def test_pending_case_not_in_coder_audit_or_usage(lab,pg):
    app=app_for(lab)
    au.register_routes(app,pg.connect)
    local_usage.register_usage(app,pg.connect)
    secret="PRIVATE-INTAKE-SENTINEL"
    p=payload(secret)
    # Simulate the two actual HTTP middleware receipts around submission.
    # Also include an unlinked in-flight chat request, which must be private
    # even before a case ID exists in the snapshot.
    rid=uuid4().hex
    orphan=uuid4().hex
    with pg.connect() as db:
        au.record(db,"request","REQUEST_STARTED",{"path":"/api/chat","body":{"message":secret+" /luatsu"}},actor="customer-x",request_id=rid)
        au.record(db,"request","REQUEST_STARTED",{"path":"/api/desk/submit","body":p},actor="customer-x",request_id=rid)
        au.record(db,"request","REQUEST_STARTED",{"path":"/api/chat","body":{"message":"ORPHAN-INTAKE-SENTINEL /luatsu"}},actor="customer-y",request_id=orphan)
        au.record(db,"request","REQUEST_STARTED",{"path":"/api/chat","body":{"message":"PUBLIC-RESEARCH-SENTINEL"}},actor="customer-y",request_id=uuid4().hex)
    with au.scope(actor="customer-x",request_id=rid,source="runtime"):
        cid=lab.desk.submit("customer-x",Submit(**p,lawyer="POOL"))["id"]
    with pg.connect() as db:
        au.record(db,"request","REQUEST_FINISHED",{"path":"/api/chat","http_status":200},actor="customer-x",request_id=rid)
        au.record(db,"state","ATTACHMENT_METADATA_RECEIVED",{"files":[{"name":"PRIVATE-ATTACHMENT-SENTINEL"}]},case_id=cid,subject_type="case",subject_id=cid)
        au.record(db,"runtime","TECHNICAL_PUBLIC_PROBE",{"marker":"PUBLIC-RESEARCH-SENTINEL"},actor="system")
        cur=db.execute(f"SELECT seq FROM {au.TABLE} WHERE case_id=%s OR request_id IN (%s,%s)",(cid,rid,orphan))
        private_seqs=[row[0] for row in cur.fetchall()]
        assert len(private_seqs)>=5
    with TestClient(app) as c:
        h=headers("dev")
        listing=c.get("/api/audit/events",headers=h,params={"limit":100})
        assert listing.status_code==200,listing.text
        assert not set(private_seqs)&{e["seq"] for e in listing.json()["events"]}
        assert cid not in listing.text
        for params in ({"case_id":cid},{"request_id":rid},{"q":secret},{"q":"ORPHAN-INTAKE-SENTINEL"},{"customer":"customer-x"}):
            assert c.get("/api/audit/events",headers=h,params=params).json()["events"]==[]
        for seq in private_seqs:
            assert c.get(f"/api/audit/events/{seq}",headers=h).status_code==404
        visible=c.get("/api/audit/events",headers=h,params={"q":"PUBLIC-RESEARCH-SENTINEL"}).json()["events"]
        assert visible
        for who in ("admin","dev"):
            r=c.get("/api/usage/overview",headers=headers(who))
            assert r.status_code==200,r.text
            assert (cid in r.json()["filters"]["cases"])==(who=="admin")
        assert c.post("/api/desk/cases/"+cid+"/assign",headers=headers("admin"),json={"lawyer":"B"}).status_code==200
        # Coder may observe assigned-case technical events again, while raw
        # intake request receipts remain outside its read scope.
        technical=c.get("/api/audit/events",headers=h,params={"case_id":cid,"q":"lawvn.case.assigned"}).json()["events"]
        assert any(e["action"]=="lawvn.case.assigned" for e in technical)
        assert c.get("/api/audit/events",headers=h,params={"request_id":rid}).json()["events"]==[]
        assert cid in c.get("/api/usage/overview",headers=h).json()["filters"]["cases"]
    with pg.connect() as db:
        assert db.execute(f"SELECT count(*) FROM {au.TABLE} WHERE request_id=%s",(rid,)).fetchone()[0]>=3

