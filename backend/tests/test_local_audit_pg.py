"""Real PostgreSQL audit checks in a disposable schema, never product cases."""
from copy import deepcopy
from uuid import uuid4
from unittest.mock import patch
import json
import os

import pytest
from fastapi import FastAPI,Request,HTTPException
from fastapi.testclient import TestClient
from psycopg import sql,DatabaseError
from psycopg.types.json import Jsonb

from app.legal_b import local_audit as au
from app.legal_b.local_preview_engine import PgStore
from app.legal_b.local_v55 import conn


@pytest.fixture(scope="module")
def pg():
    schema="audit_test_"+uuid4().hex[:12]
    with conn() as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    def connect():
        db=conn()
        db.execute(sql.SQL("SET search_path TO {},pg_catalog").format(sql.Identifier(schema)))
        return db
    try:
        with patch.object(PgStore,"connect",lambda self:connect()):
            store=PgStore({})
            yield connect,store
    finally:
        au.bind(None)
        with conn() as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def rows(connect,where="",params=()):
    with connect() as db:
        cur=db.execute(f"SELECT {au.COLUMNS},payload FROM {au.TABLE} "+where+" ORDER BY seq",params)
        return [au.row_dict(cur,r) for r in cur.fetchall()]


def test_redaction_and_diff():
    clean=au.safe({"api_key":"sentinel-secret","prompt":"password=EXAMPLE_SECRET 0912345678 <think>hidden</think>",
                   "prompt_tokens":17,"run_id":"1234567890abcdef1234567890abcdef"})
    text=json.dumps(clean)
    assert "sentinel-secret" not in text and "EXAMPLE_SECRET" not in text and "0912345678" not in text and "hidden" not in text
    assert clean["prompt_tokens"]==17 and clean["run_id"]=="1234567890abcdef1234567890abcdef"
    d=list(au.deltas({"api_key":"old-secret","x":None},{"api_key":"new-secret","x":1}))
    assert "old-secret" not in str(d) and "new-secret" not in str(d)
    assert d[1]["before_present"] and d[1]["before"] is None


def test_import_existing_history_idempotent(pg):
    connect,store=pg
    baseline={"agents":{"agent-01":{"name":"Agent 1","owner":"A","active":True,"epoch":1,"skill_ids":[]}},
              "skills":{},"b02_cases":{"case-test":{"id":"case-test","question":"Customer original question",
                "events":[{"seq":1,"at":1700000000,"run_id":None,"event":{"type":"CUSTOM","name":"lawvn.case.received","value":{}}}],
                "run":None,"history":[],"delivery":None}},
              "assistant_private_threads":{"A":[{"id":"turn-test","question":"Lawyer original question","answer":"Initial answer","status":"COMPLETED"}]},
              "management_audit":[{"id":"old-1","kind":"AGENT_CREATED","at":1700000000}]}
    with connect() as db:
        db.execute("INSERT INTO local_lab_snapshots(partition,payload) VALUES ('local_preview_meta',%s)",(Jsonb(baseline),))
        au.backfill(db)
    first=rows(connect)
    with connect() as db:au.backfill(db)
    assert rows(connect)==first
    assert any(r["historical"] and r["case_id"]=="case-test" and r["actor"]=="unknown-historical" for r in first)
    assert any(r["action"]=="lawvn.case.received" and int(r["event_at"].timestamp())==1700000000 for r in first)


def mutate(store,fn):
    def effect(old):
        fn(old)
        return old,None,True
    store.transact("local_preview_meta",effect)


def test_authority_and_conversation_history(pg):
    connect,store=pg
    with au.scope(actor="admin",request_id="request-admin",source="runtime"):
        mutate(store,lambda m:m["agents"]["agent-01"].update(owner="B",epoch=2))
        mutate(store,lambda m:m["agents"]["agent-01"].update(skill_ids=["skill-test"],epoch=3))
        mutate(store,lambda m:m["agents"]["agent-01"].update(active=False,epoch=4))
    r=rows(connect,"WHERE subject_id='agent-01' AND category='state'")
    assert [e["action"] for e in r]==["AGENT_TRANSFERRED","SKILL_GRANTS_CHANGED","AGENT_REVOKED"]
    assert all(e["actor"]=="admin" and e["request_id"]=="request-admin" for e in r)
    assert any(d["path"]==["owner"] and d["before"]=="A" and d["after"]=="B" for d in r[0]["payload"]["changes"])
    with au.scope(actor="lawyer-a",request_id="request-lawyer",source="runtime"):
        mutate(store,lambda m:m["assistant_private_threads"]["A"].append({"id":"turn-new","question":"Lawyer followup","status":"QUEUED"}))
        mutate(store,lambda m:m["assistant_private_threads"]["A"][-1].update(answer="Assistant result",status="COMPLETED"))
    assert any("Lawyer followup" in str(r["payload"]) for r in rows(connect,"WHERE subject_type='conversation'"))
    assert any("Assistant result" in str(r["payload"]) for r in rows(connect,"WHERE subject_type='conversation'"))


def test_case_event_and_dedup(pg):
    connect,store=pg
    def event(m):
        c=m["b02_cases"]["case-test"]
        c["run"]={"id":"run-test","instruction":"Lawyer dispatch instruction","status":"RUNNING"}
        c["events"].append({"seq":2,"at":1700000001,"run_id":"run-test","event":{"type":"RUN_STARTED"}})
    with au.scope(actor="lawyer-a",request_id="request-case"):
        mutate(store,event)
        mutate(store,lambda m:m["b02_cases"]["case-test"]["run"].update(status="WAITING_APPROVAL"))
    entries=rows(connect,"WHERE event_id='case-event:case-test:2'")
    assert len(entries)==1 and entries[0]["run_id"]=="run-test"
    assert any("Lawyer dispatch instruction" in str(r["payload"]) for r in rows(connect,"WHERE case_id='case-test'"))


def test_snapshot_and_journal_rollback_together(pg):
    connect,store=pg
    original=store.read("local_preview_meta");before=len(rows(connect))
    real=au.journal_snapshot
    def fail(db,partition,old,new):
        real(db,partition,old,new)
        raise RuntimeError("simulated journal failure")
    with patch.object(au,"journal_snapshot",side_effect=fail):
        with pytest.raises(RuntimeError):
            mutate(store,lambda m:m["agents"]["agent-01"].update(owner="C"))
    assert store.read("local_preview_meta")==original and len(rows(connect))==before


@pytest.mark.parametrize("statement",["UPDATE local_lawvn_audit_events SET actor='changed'","DELETE FROM local_lawvn_audit_events","TRUNCATE local_lawvn_audit_events"])
def test_append_only(pg,statement):
    connect,_=pg
    before=len(rows(connect))
    with pytest.raises(DatabaseError):
        with connect() as db:db.execute(statement)
    assert len(rows(connect))==before


def test_provider_receipts(pg):
    connect,_=pg
    au.bind(connect)
    @au.observe_dahl
    def provider(model,messages,**kw):
        if model=="error":
            raise ValueError("synthetic failure")
        return {"id":"provider-receipt","output":"Model result","prompt_tokens":12,"elapsed_ms":15,"finish_reason":"stop","provider_cost":None}
    try:
        with au.scope(actor="agent-03",case_id="case-test",run_id="run-test",step_id="step-test"):
            assert provider("test",[{"role":"user","content":"API_KEY=EXAMPLE_SECRET user message"}])["output"]=="Model result"
            with pytest.raises(ValueError):provider("error",[{"role":"user","content":"Another message"}])
        r=rows(connect,"WHERE category='model'")
        assert [e["action"] for e in r][-4:]==["MODEL_CALL_STARTED","MODEL_CALL_RETURNED","MODEL_CALL_STARTED","MODEL_CALL_FAILED"]
        assert all(e["case_id"]=="case-test" and e["run_id"]=="run-test" and e["step_id"]=="step-test" and e["actor"]=="agent-03" for e in r)
        assert "EXAMPLE_SECRET" not in str(r)
        assert r[-3]["payload"]["receipt"]["prompt_tokens"]==12
        assert r[-3]["payload"]["receipt"]["provider_cost"] is None
    finally:
        au.bind(None)


@pytest.fixture
def client(pg):
    connect,store=pg
    app=FastAPI()
    @app.middleware("http")
    async def log(req:Request,call_next):
        return await au.audit_http(req,call_next,connect,"test-api")
    @app.post("/api/command")
    async def command(req:Request):
        data=await req.json()
        if data.get("denied"):raise HTTPException(403,"Denied")
        mutate(store,lambda m:m["agents"]["agent-01"].update(name=data["name"]))
        return {"ok":True}
    au.register_routes(app,connect)
    with TestClient(app) as c:yield c


def test_http_correlation_and_denied_request(client,pg):
    connect,_=pg
    r=client.post("/api/command",headers={"X-LawVN-Demo-Account":"admin"},json={"name":"Changed by HTTP"})
    assert r.status_code==200
    rid=r.headers["X-LawVN-Audit-Id"]
    events=rows(connect,"WHERE request_id=%s",(rid,))
    assert [x["action"] for x in events]==["REQUEST_STARTED","AGENT_UPDATED","REQUEST_FINISHED"]
    assert all(x["actor"]=="admin" for x in events)
    d=client.post("/api/command",headers={"X-LawVN-Demo-Account":"lawyer-b"},json={"denied":True})
    assert d.status_code==403
    rs=rows(connect,"WHERE request_id=%s",(d.headers["X-LawVN-Audit-Id"],))
    assert len(rs)==2 and rs[-1]["payload"]["http_status"]==403 and rs[-1]["payload"]["error"]["detail"]=="Denied"


@pytest.mark.parametrize("actor",["admin","lawyer-a","lawyer-b","customer-x",""])
def test_only_coder_can_read(client,actor):
    h={"X-LawVN-Demo-Account":actor}
    assert client.get("/api/audit/events",headers=h).status_code==403
    assert client.get("/api/audit/events/1",headers=h).status_code==403


def test_coder_filters_detail_pagination(client,pg):
    connect,_=pg
    h={"X-LawVN-Demo-Account":"dev"}
    response=client.get("/api/audit/events",headers=h,params={"category":"state","subject_id":"agent-01","limit":2})
    assert response.status_code==200,response.text
    d=response.json();assert len(d["events"])==2 and d["next_before"]
    seq=d["events"][0]["seq"]
    detail=client.get(f"/api/audit/events/{seq}",headers=h)
    assert detail.status_code==200 and detail.json()["hash_matches"]
    assert "changes" in detail.json()["payload"]
    page=client.get("/api/audit/events",headers=h,params={"category":"state","subject_id":"agent-01","limit":2,"before":d["next_before"]}).json()
    assert all(e["seq"]<d["next_before"] for e in page["events"])
    assert any(r["action"]=="AUDIT_DETAIL_VIEWED" and r["actor"]=="dev" for r in rows(connect,"WHERE category='access'"))
    assert client.post("/api/audit/events",headers=h,json={}).status_code==405


def test_new_store_preserves_history(pg):
    connect,store=pg
    baseline=rows(connect)
    other=PgStore({})
    assert other.read("local_preview_meta")==store.read("local_preview_meta")
    with connect() as db:au.backfill(db)
    assert rows(connect)==baseline
