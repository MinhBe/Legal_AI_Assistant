"""Usage and cache contract tests: real isolated PostgreSQL, no Dahl spend."""
from copy import deepcopy
from datetime import datetime,timezone,timedelta
from unittest.mock import patch,MagicMock
from uuid import uuid4
import json,time
import httpx,pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg import sql
from app.legal_b import local_usage as u,local_semantic_cache as sc,local_audit as au,local_dahl as dahl
from test_local_b03_pg import pg,lab

NOW=datetime(2026,12,1,tzinfo=timezone.utc)

def rec(i=100,o=25,**kw):
    return {"provider":"Dahl","model":"test-model","prompt_tokens":i,"completion_tokens":o,
            "total_tokens":i+o if i is not None and o is not None else None,"elapsed_ms":15,
            "http_status":200,**kw}

def test_usage_missing_never_zero():
    r=u.normalize(rec(),NOW)
    assert r["input_tokens"]==100 and r["output_tokens"]==25
    assert r["cache_read_tokens"] is None and r["cache_write_tokens"] is None
    assert r["cache_status"]=="UNKNOWN" and r["actual_usd"] is None
    assert r["estimated_usd"]==0.0000025
    assert u.normalize(rec(None,None),NOW)["estimated_usd"] is None

def test_cache_hit_and_read_not_extra_tokens():
    raw=u.provider_usage({"prompt_tokens":100,"completion_tokens":25,"total_tokens":125,
                           "prompt_tokens_details":{"cached_tokens":80,"cache_write_tokens":0},
                           "completion_tokens_details":{"reasoning_tokens":10}})
    r=u.normalize(rec(usage_report=raw),NOW)
    assert r["cache_read_tokens"]==80 and r["uncached_input_tokens"]==20
    assert r["fresh_input_tokens"]==20 and r["cache_status"]=="HIT"
    assert r["total_tokens"]==125 and r["reasoning_tokens"]==10
    assert r["estimated_usd"]==0.0000025
    zero=u.normalize(rec(usage_report={"cached_tokens":0}),NOW)
    assert zero["cache_status"]=="NO_READ" and zero["fresh_input_tokens"] is None

@pytest.mark.parametrize("raw",[
    {"cached_tokens":101},
    {"cached_tokens":20,"prompt_cache_hit_tokens":30},
    {"cached_tokens":80,"prompt_cache_miss_tokens":30},
    {"cached_tokens":-1},
    {"cache_read_input_tokens":90,"cache_creation_input_tokens":10},
])
def test_ambiguous_cache_read_not_guessed(raw):
    assert u.normalize(rec(usage_report=raw),NOW)["cache_read_tokens"] is None

def test_invalid_total_and_reasoning():
    r=u.normalize(rec(total_tokens=300,reasoning_tokens=50),NOW)
    assert "TOTAL_MISMATCH" in r["issues"] and r["estimated_usd"] is None
    assert r["reasoning_tokens"] is None

def test_coverage_rates_separate():
    rows=[u.normalize(rec(usage_report={"cached_tokens":50}),NOW),
          u.normalize(rec(usage_report={"cached_tokens":0}),NOW),
          u.normalize(rec(None,None),NOW)]
    for r in rows:r.update(status="RETURNED",elapsed_ms=20,http_status=200)
    x=u.aggregate(rows)
    assert x["attempts"]==3 and x["usage_measured"]==2 and x["input_tokens"]==200
    assert x["cache_measured"]==2 and x["request_hit_rate"]==.5 and x["cache_read_ratio"]==.25
    assert x["actual_usd"] is None and x["cache_write_tokens"] is None

def test_prefix_fingerprint_changes_only_with_stable_part():
    msgs=[{"role":"system","content":"Stable system"},
          {"role":"user","content":'APPROVED_SKILLS_V1\n{"approved_skills":[{"name":"review","content":"stable"}]}\nDYNAMIC_TASK_V1\nquestion one'}]
    a=u.prompt_fingerprint(msgs)
    b=u.prompt_fingerprint([msgs[0],{"role":"user","content":msgs[1]["content"].replace("one","two")}])
    c=u.prompt_fingerprint([msgs[0],{"role":"user","content":msgs[1]["content"].replace('"stable"','"v2"')}])
    assert a["stable_prefix_hash"]==b["stable_prefix_hash"] and a["full_hash"]!=b["full_hash"]
    assert a["stable_prefix_hash"]!=c["stable_prefix_hash"]
    assert a["provider_cache_confirmed"] is False

def test_provider_adapter_records_usage_no_external_call():
    data={"choices":[{"message":{"content":"Test response"},"finish_reason":"stop"}],
          "usage":{"prompt_tokens":100,"completion_tokens":25,"total_tokens":125,
                   "prompt_tokens_details":{"cached_tokens":80},"completion_tokens_details":{"reasoning_tokens":10}}}
    client=MagicMock();client.__enter__.return_value=client
    client.post.return_value=httpx.Response(200,json=data)
    with patch.object(dahl,"_active_keys",return_value=["TEST_ONLY"]),patch.object(dahl,"_COOLDOWN",0),patch.object(dahl.httpx,"Client",return_value=client):
        r=dahl.call_dahl(dahl.DEFAULT,[{"role":"system","content":"Stable"},{"role":"user","content":"Question"}])
    assert r["usage_report"]["cached_tokens"]==80 and r["prompt_profile"]["provider_cache_confirmed"] is False
    assert u.normalize(r,NOW)["cache_read_tokens"]==80
    assert client.post.call_count==1

def test_ledger_live_and_backfill_dedup(lab,pg):
    at=time.time()
    cid=uuid4().hex;rid=uuid4().hex;s1=uuid4().hex;s2=uuid4().hex;receipt_id=uuid4().hex
    p=rec(id=receipt_id,at=at)
    meta={"b02_cases":{cid:{"id":cid,"case_code":"test-case","customer":"customer-x","lawyer":"A",
           "history":[],"run":{"id":rid,"request_id":"request-test","steps":[
            {"id":s1,"agent":"agent-01","stage":"PLAN","attempt":1,"receipt":p,"status":"COMPLETED","started":at},
            {"id":s2,"agent":"agent-02","stage":"REVIEW","attempt":1,"status":"FAILED","started":at,
             "diagnostic":{"http_status":200,"prompt_tokens":20,"completion_tokens":10,"total_tokens":30}}]}}}}
    with pg.connect() as db:
        for action,payload in [("MODEL_CALL_STARTED",{"call_id":"live","model":"test-model","context":{"owner":"A","customer":"customer-x"}}),
                               ("MODEL_CALL_RETURNED",{"call_id":"live","receipt":p,"context":{"owner":"A","customer":"customer-x"}})]:
            au.record(db,"model",action,payload,actor="agent-01",subject_id="live",case_id=cid,run_id=rid,step_id=s1)
        assert u.backfill(db,meta)==1
        assert u.backfill(db,meta)==0
        rows=u.read_rows(db)
    assert len(rows)==2
    x=u.aggregate(rows)
    assert x["input_tokens"]==120 and x["output_tokens"]==35 and x["total_tokens"]==155
    assert x["usage_measured"]==2
    assert {r["status"] for r in rows}=={"RETURNED","FAILED"}
    assert all(r["cache_read_tokens"] is None for r in rows)

def vector_conn(pg):
    db=pg.connect()
    schema=db.execute("SELECT current_schema()").fetchone()[0]
    assert schema.startswith("b03_test_")
    db.execute(sql.SQL("SET search_path TO {},public,pg_catalog").format(sql.Identifier(schema)))
    return db

def case(owner="A",customer="customer-x",question="same",age=0):
    rid=uuid4().hex
    return {"id":uuid4().hex,"lawyer":owner,"customer":customer,"question":question,
            "run":{"id":rid,"status":"RELEASED","skill_snapshot":{}},
            "delivery":{"id":uuid4().hex,"run_id":rid,"sha256":uuid4().hex,"reply":"Synthetic answer","at":time.time()-age}}

def test_vector_scope_and_invalidations(pg):
    v=[1.0]+[0.0]*383
    same=case();other=case(customer="customer-y");wrong=case(owner="B");expired=case(age=31*86400)
    query=case()
    cases={c["id"]:c for c in (same,other,wrong,expired,query)}
    with vector_conn(pg) as db:
        sc.ensure(db)
        for c in (same,other,wrong,expired):assert sc.index(db,c,v)
        out=sc.search(db,query,v,cases)
        assert out["candidate_case_id"]==same["id"] and out["similarity"]==1
        assert out["candidate"] and not out["served"]
        same["delivery"]["reply"]="Modified"
        out=sc.search(db,query,v,cases)
        assert out["status"]=="SHADOW_MISS" and not out["served"]
        query["customer"]="customer-y"
        assert sc.search(db,query,v,cases)["candidate_case_id"]==other["id"]
        query["lawyer"]="C"
        assert sc.search(db,query,v,cases)["status"]=="SHADOW_MISS"
        assert sc.stats(db)["entries"]==3

def test_real_cpu_embeddings():
    import numpy as np
    a=sc.embed("When must an employee give notice?")
    b=sc.embed("When should an employee give notice?")
    assert len(a)==384 and abs(float(np.linalg.norm(a))-1)<.0001
    assert float(np.dot(a,b))>.8

def test_usage_routes_role_and_data_minimization(lab,pg):
    with vector_conn(pg) as db:
        sc.ensure(db)
        au.record(db,"model","MODEL_CALL_RETURNED",{"call_id":"call-test","receipt":rec(id="receipt-test",
            output="CUSTOMER_PRIVATE_SENTINEL",prompt_profile={"stable_prefix_hash":"HIDDEN_PREFIX"})},
            actor="agent-01",subject_id="call-test")
    app=FastAPI();u.register_usage(app,lambda:vector_conn(pg))
    with TestClient(app) as c:
        def h(a):return {"X-LawVN-Demo-Account":a}
        for a in ["lawyer-a","customer-x",""]:
            assert c.get("/api/usage/overview",headers=h(a)).status_code==403
        res=c.get("/api/usage/overview",headers=h("admin"))
        assert res.status_code==200,res.text
        assert res.json()["summary"]["input_tokens"]==100
        assert "CUSTOMER_PRIVATE_SENTINEL" not in res.text and "HIDDEN_PREFIX" not in res.text
        assert c.get("/api/usage/calls/call-test",headers=h("admin")).status_code==403
        r=c.get("/api/usage/calls/call-test",headers=h("dev"))
        assert r.status_code==200 and r.json()["prompt_profile"]["stable_prefix_hash"]=="HIDDEN_PREFIX"
        assert "CUSTOMER_PRIVATE_SENTINEL" not in r.text
        assert c.get("/api/usage/overview?days=123",headers=h("dev")).status_code==422
