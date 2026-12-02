"""Explicit report flow on isolated PostgreSQL; no model or case side effects."""
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.legal_b import local_feedback as f,local_v55 as v55,local_audit as au
from test_local_b03_pg import pg,lab

def headers(who):return {"X-LawVN-Demo-Account":who}
def data(text):return {"message":text,"request_id":uuid4().hex}
def setup_app(lab,pg):
    with pg.connect() as db:f.ensure_schema(db)
    app=FastAPI()
    f.register_feedback(app,pg.connect,v55.actor,v55.ACCOUNTS)
    return app

def test_feedback_scope_and_persistence(lab,pg):
    app=setup_app(lab,pg)
    with TestClient(app) as c:
        for who in ("customer-x","lawyer-a","admin"):
            payload=data("Vấn đề thử nghiệm "+who)
            r=c.post("/api/feedback",headers=headers(who),json=payload)
            assert r.status_code==201,r.text
            assert set(r.json())=={"id","created_at"}
            assert c.post("/api/feedback",headers=headers(who),json=payload).json()==r.json()
            changed={**payload,"message":"Nội dung khác"}
            assert c.post("/api/feedback",headers=headers(who),json=changed).status_code==409
        listing=c.get("/api/feedback",headers=headers("dev"))
        assert listing.status_code==200,listing.text
        rows=listing.json()["items"]
        assert len(rows)==3 and {r["role"] for r in rows}=={"customer","lawyer","admin"}
        assert all(set(r)=={"id","sender","role","message","created_at"} for r in rows)
        assert c.get("/api/feedback?limit=1",headers=headers("dev")).json()["has_more"]
        assert c.get("/api/feedback?limit=1&offset=3",headers=headers("dev")).json()=={"items":[],"has_more":False}
        for who in ("customer-x","customer-y","lawyer-a","lawyer-b","admin","invalid"):
            assert c.get("/api/feedback",headers=headers(who)).status_code==403
        assert c.get("/api/feedback").status_code==403
        for who in ("dev","invalid"):
            assert c.post("/api/feedback",headers=headers(who),json=data("Report")).status_code==403
        for payload in (data("   "),data("x"*2001),{**data("Report"),"sender":"admin"},{**data("Report"),"case_id":"unknown"}):
            assert c.post("/api/feedback",headers=headers("customer-x"),json=payload).status_code==422
    assert not lab.desk.cases
    assert not lab.management.collaboration.jobs and not lab.management.collaboration.mail
    with pg.connect() as db:
        assert db.execute(f"SELECT count(*) FROM {f.TABLE}").fetchone()[0]==3
        assert db.execute(f"SELECT count(*) FROM {au.TABLE} WHERE action='FEEDBACK_SUBMITTED'").fetchone()[0]==3
    with TestClient(setup_app(lab,pg)) as c:
        assert len(c.get("/api/feedback",headers=headers("dev")).json()["items"])==3

def test_feedback_redaction_and_concurrent_retry(lab,pg):
    app=setup_app(lab,pg)
    payload=data("Số điện thoại 0912345678. password=example-secret-value. Lỗi khi mở trang.")
    with TestClient(app) as c:
        def send(_):
            r=c.post("/api/feedback",headers=headers("lawyer-b"),json=payload)
            assert r.status_code==201,r.text
            return r.json()["id"]
        with ThreadPoolExecutor(max_workers=3) as pool:
            ids=list(pool.map(send,range(3)))
        assert len(set(ids))==1
        rows=c.get("/api/feedback",headers=headers("dev")).json()["items"]
        assert len(rows)==1
        assert "0912345678" not in rows[0]["message"] and "example-secret-value" not in rows[0]["message"]
        assert "Lỗi khi mở trang." in rows[0]["message"]
        # Text only: no client-controlled data fields or hidden context.
        assert "case_id" not in rows[0]
    with pg.connect() as db:
        assert db.execute(f"SELECT count(*) FROM {au.TABLE} WHERE action='FEEDBACK_SUBMITTED'").fetchone()[0]==1
