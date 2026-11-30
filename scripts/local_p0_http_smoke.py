"""HTTP smoke test against the local synthetic preview; no remote calls."""
import httpx
import time
import json
from pathlib import Path

results=[]
with httpx.Client(base_url="http://127.0.0.1:8765",trust_env=False,timeout=25,headers={"X-LawVN-Lab":"1"}) as c:
    def check(name, f):
        t=time.perf_counter()
        try:
            actual=f()
            results.append({"name":name,"status":"PASS","ms":round((time.perf_counter()-t)*1000,2),"actual":actual})
            print("PASS",name,flush=True)
            return actual
        except Exception as e:
            results.append({"name":name,"status":"FAIL","error":str(e)[:300]})
            print("FAIL",name,str(e)[:150],flush=True)
    def get(path):
        r=c.get(path);r.raise_for_status();return r.json()
    def post(path,body):
        r=c.post(path,json=body)
        if r.status_code>=400:raise RuntimeError(f"{r.status_code} {r.text[:200]}")
        return r.json()
    def require(ok,actual):
        assert ok,repr(actual)[:250]
        return actual
    check("postgres_pgvector",lambda:require(get("/api/health")["vector_probe_distance"]==0,get("/api/health")))
    check("ui_http",lambda:require(c.get("/").status_code==200,{"bytes":len(c.get("/").content)}))
    check("future_exact_abstain",lambda:require((x:=post("/api/retrieve",{"query":"LAB-FUTURE","domain":"labor","as_of":"2026-11-30","profile":"bm25"}))["status"]=="NO_EVIDENCE",x))
    check("historic_version",lambda:require((x:=post("/api/retrieve",{"query":"LAB-L01","domain":"labor","as_of":"2024-11-30","profile":"exact"}))["hits"][0]["id"]=="LAB-L01",x))
    check("benchmark",lambda:require(len((x:=get("/api/benchmark"))["results"])==5,x))
    check("model_catalog",lambda:require(len((x:=get("/api/models"))["installed"])>=1,{"models":[m["name"] for m in x["installed"]]}))
    # Do not claim other users' queued or running tasks.
    before=get("/api/state")
    if before["worker_auto"] or any((t.get("run") or {}).get("status") in ("QUEUED","RUNNING") for t in before["tasks"]):
        results.append({"name":"workforce_runtime_flow","status":"BLOCKED","reason":"Operator has active jobs; avoid touching them"})
    else:
        a=check("create_test_agent",lambda:post("/api/agents",{"name":"[TEST] Kiểm định P0","domain":"review","owner":"B"}))
        if a:
            aid=a["id"]
            check("route_explanation",lambda:(lambda r: require(any(x["id"]==aid and x["eligible"] for x in r),r))(get("/api/routing/B/review")))
            d={"query":"kiểm định nguồn ngày hiệu lực","domain":"review","owner":"B","agent":aid,"profile":"bm25","model":None}
            run=check("dispatch_canonical_workflow",lambda:post("/api/dispatch",d))
            if run:
                rid=run["run_id"]
                def complete():
                    x=post("/api/work",{"mode":"complete"})
                    assert x["run_id"]==rid
                    st=next(t for t in get("/api/state")["tasks"] if t["run_id"]==rid)
                    return require(st["run"]["status"]=="SUCCEEDED" and st["run"]["checkpoint"] and st["output"]["action_allowed"] is False,
                                   {"status":st["run"]["status"],"evidence":st["output"]["evidence"]["status"],"checkpoint":st["run"]["checkpoint"]})
                check("runtime_checkpoint_retrieval",complete)
            run2=check("dispatch_second",lambda:post("/api/dispatch",d))
            check("transfer_epoch",lambda:post("/api/agents/"+aid,{"action":"transfer","owner":"A"}))
            if run2:
                check("transfer_fences_old_run",lambda:require((t:=next(t for t in get("/api/state")["tasks"] if t["run_id"]==run2["run_id"]))["run"]["status"]=="CANCELLED",{"status":t["run"]["status"],"revoked":t["revoked"]}))
            check("revoke_test_agent",lambda:post("/api/agents/"+aid,{"action":"revoke"}))
    skill=check("create_skill",lambda:post("/api/skills",{"domain":"review","content":"[TEST] Chỉ sử dụng nguồn mẫu được phép; không phát hành."}))
    if skill:
        check("reject_stale_skill_hash",lambda:require((r:=c.post("/api/skills/"+skill["id"]+"/approve",json={"sha256":"wrong"})).status_code==409,{"http":r.status_code}))
        check("approve_exact_skill_hash",lambda:require((x:=post("/api/skills/"+skill["id"]+"/approve",{"sha256":skill["sha256"]}))["approved"],{"approved":True,"sha256":x["sha256"]}))
    check("release_blocked",lambda:require(get("/api/security")["release_gate"]=="BLOCKED",{"gate":"BLOCKED"}))
    check("same_origin_guard",lambda:require(c.post("/api/worker",json={"enabled":True},headers={"Origin":"http://other.invalid"}).status_code==403,{"http":403}))
    check("feedback_persistence",lambda:post("/api/feedback",{"feature":"[TEST] Smoke test","verdict":"keep","note":"Automated local HTTP receipt, not user evaluation."}))
report={"scope":"synthetic local HTTP, not legal accuracy","cases":results,"pass":sum(x["status"]=="PASS" for x in results),"fail":sum(x["status"]=="FAIL" for x in results),"blocked":sum(x["status"]=="BLOCKED" for x in results)}
path=Path(r"E:\LawVN-Lab\artifacts\local-p0-b01-http-smoke.json")
path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps({k:v for k,v in report.items() if k!="cases"},ensure_ascii=False),flush=True)
