"""Dahl cache metadata regression and isolated benchmark import tests."""
import hashlib,json,time
from unittest.mock import patch,MagicMock
import httpx,pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.legal_b import local_usage as u,local_cache_benchmark as b,local_dahl as dahl,local_audit as au
from test_local_usage_cache_pg import rec,NOW,vector_conn
from test_local_b03_pg import pg,lab

def dahl_usage(read=0,write=6912):
    return {"prompt_tokens":8364,"completion_tokens":6,"total_tokens":8370,
            "prompt_tokens_details":{"cached_tokens":read,"created_cache_tokens":write}}

def test_observed_glm_cache_write():
    r=u.normalize({"usage_report":u.provider_usage(dahl_usage())},NOW)
    assert r["cache_read_tokens"]==0 and r["cache_write_tokens"]==6912
    assert r["cache_status"]=="NO_READ" and r["total_tokens"]==8370
    assert r["cache_write_fields"]==["created_cache_tokens"]
    assert r["estimated_usd"]==.0001674
    assert r["fresh_input_tokens"] is None

def test_responses_style_cache_fields():
    r=u.normalize({"usage_report":u.provider_usage({"input_tokens":100,"output_tokens":20,
        "input_tokens_details":{"cached_tokens":80,"created_cache_tokens":0},
        "output_tokens_details":{"reasoning_tokens":5}})},NOW)
    assert r["total_tokens"]==120 and r["cache_status"]=="HIT"
    assert r["cache_write_tokens"]==0 and r["fresh_input_tokens"]==20
    assert r["reasoning_tokens"]==5

@pytest.mark.parametrize("usage,field,issue",[
    ({"prompt_tokens_details":{"cached_tokens":50},"input_tokens_details":{"cached_tokens":40}},
        "cache_read_tokens","CACHE_READ_CONFLICT"),
    ({"prompt_tokens_details":{"created_cache_tokens":50,"cache_write_tokens":40}},
        "cache_write_tokens","CACHE_WRITE_CONFLICT"),
    ({"prompt_tokens_details":{"created_cache_tokens":101}},
        "cache_write_tokens","CACHE_WRITE_RANGE"),
])
def test_contradictory_metadata_not_counted(usage,field,issue):
    r=u.normalize(rec(usage_report=u.provider_usage(usage)),NOW)
    assert r[field] is None and issue in r["issues"]

def test_read_and_write_coverage_independent():
    values=[{"cached_tokens":0,"created_cache_tokens":60},{"cached_tokens":50},
            {"created_cache_tokens":20},{}]
    rows=[dict(u.normalize(rec(usage_report=v),NOW),status="RETURNED",elapsed_ms=5,http_status=200) for v in values]
    s=u.aggregate(rows)
    assert s["cache_hits"]==1 and s["cache_no_reads"]==1 and s["cache_unknown"]==2
    assert s["cache_read_tokens"]==50 and s["cache_write_tokens"]==80
    assert s["cache_measured"]==2 and s["cache_write_measured"]==2
    assert s["cache_write_requests"]==2 and s["request_hit_rate"]==.5
    assert s["cache_read_ratio"]==.25 and s["total_tokens"]==500

@pytest.mark.parametrize("finish",["stop","length"])
def test_adapter_persists_new_fields_even_if_output_incomplete(lab,pg,finish):
    payload={"choices":[{"message":{"content":"OK"},"finish_reason":finish}],
             "usage":dahl_usage(128,6912)}
    client=MagicMock();client.__enter__.return_value=client
    client.post.return_value=httpx.Response(200,json=payload)
    # No real keys or network. Bind the isolated schema audit connector.
    au.bind(pg.connect)
    with au.scope(actor="agent-test"),patch.object(dahl,"_active_keys",return_value=["TEST_ONLY"]),patch.object(dahl,"_COOLDOWN",0),patch.object(dahl.httpx,"Client",return_value=client):
        if finish=="length":
            with pytest.raises(dahl.DahlUnavailable):dahl.call_dahl(dahl.DEFAULT,[{"role":"user","content":"Test"}])
        else:dahl.call_dahl(dahl.DEFAULT,[{"role":"user","content":"Test"}])
    assert client.post.call_count==1
    with pg.connect() as db:
        rows=u.read_rows(db)
    assert len(rows)==1 and rows[0]["cache_read_tokens"]==128 and rows[0]["cache_write_tokens"]==6912
    assert rows[0]["status"]==("RETURNED" if finish=="stop" else "FAILED")
    assert rows[0]["total_tokens"]==8370

def test_import_isolated_and_idempotent(lab,pg,tmp_path):
    usage1=dahl_usage()
    usage2={"input_tokens":100,"output_tokens":10,"total_tokens":110}
    rows=[{"name":"cold","model":"zai-org/GLM-5.3-Flash","endpoint":"chat","http_status":200,
        "usage":usage1,"total_tokens":8370,"balance_delta":8370,"elapsed_ms":10,
        "private":"PRIVATE_BENCHMARK_SENTINEL"},
        {"name":"warm","model":"zai-org/GLM-5.3-Flash","endpoint":"responses","http_status":200,
        "usage":usage2,"total_tokens":110,"balance_delta":110,"elapsed_ms":11}]
    report={"synthetic_only":True,"same_key":True,"stop_reason":"PLAN_COMPLETE",
            "started_at":NOW.timestamp(),"finished_at":NOW.timestamp()+1,
            "calls":rows,"reported_tokens":8480,"observed_balance_delta":8480}
    p=tmp_path/"benchmark.json";p.write_text(json.dumps(report),encoding="utf-8")
    sha=hashlib.sha256(p.read_bytes()).hexdigest()
    with pg.connect() as db:
        with pytest.raises(ValueError):b.import_report(db,p,"0"*64)
        assert b.import_report(db,p,sha)
        assert not b.import_report(db,p,sha)
        assert not u.read_rows(db)
        x=b.read_benchmarks(db,True)
        assert x["summary"]["cache_write_tokens"]==6912 and x["summary"]["total_tokens"]==8480
        assert x["summary"]["cache_unknown"]==1 and x["summary"]["cache_measured"]==1
        assert x["observed_balance_delta"]==8480 and not x["included_in_agent_totals"]
        assert len(x["reports"])==1 and len(x["calls"])==2
        assert "PRIVATE_BENCHMARK_SENTINEL" not in json.dumps(x)
        assert x["calls"][0]["usage_report"]["created_cache_tokens"]==6912
        assert "usage_report" not in b.read_benchmarks(db)["calls"][0]
    app=FastAPI();u.register_usage(app,lambda:vector_conn(pg))
    with TestClient(app) as c:
        def get(who):return c.get("/api/usage/overview",headers={"X-LawVN-Demo-Account":who})
        assert get("lawyer-a").status_code==403
        admin=get("admin").json();coder=get("dev").json()
        assert admin["summary"]["attempts"]==0 and admin["benchmark"]["summary"]["attempts"]==2
        assert "usage_report" not in admin["benchmark"]["calls"][0]
        assert coder["benchmark"]["calls"][0]["usage_report"]["created_cache_tokens"]==6912
