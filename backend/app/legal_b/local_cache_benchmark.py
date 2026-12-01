"""Import completed, synthetic Dahl probe reports into a separate audit category.
No inference, credentials, prompts, or response content are accessed.
"""
from __future__ import annotations
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,re
from app.legal_b import local_audit as au,local_usage as u

CATEGORY="cache_benchmark"
ACTION="CACHE_BENCHMARK_IMPORTED"
MAX_FILE=1024*1024

def import_report(db,path,expected_sha256):
    path=Path(path)
    if path.stat().st_size>MAX_FILE:raise ValueError("Benchmark too large")
    raw=path.read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=expected_sha256:raise ValueError("Benchmark SHA256 mismatch")
    uid="cache-benchmark:"+digest
    if db.execute(f"SELECT 1 FROM {au.TABLE} WHERE event_id=%s",(uid,)).fetchone():return False
    report=json.loads(raw)
    if report.get("synthetic_only") is not True or report.get("same_key") is not True or report.get("stop_reason")!="PLAN_COMPLETE":
        raise ValueError("Only completed synthetic single-key reports can be imported")
    started=u.finite(report.get("started_at"))
    finished=u.finite(report.get("finished_at"))
    if started is None or finished is None or finished<started:raise ValueError("Benchmark times invalid")
    calls=report.get("calls")
    if not isinstance(calls,list) or not 1<=len(calls)<=128:raise ValueError("Invalid benchmark count")
    clean=[]
    names=set()
    for row in calls:
        name=row.get("name");model=row.get("model");endpoint=row.get("endpoint")
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",name) or name in names:
            raise ValueError("Invalid or duplicate benchmark name")
        names.add(name)
        if not isinstance(model,str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",model):
            raise ValueError("Invalid model identifier")
        if endpoint not in {"chat","stream","responses"} or row.get("http_status")!=200:
            raise ValueError("Only completed HTTP 200 benchmark calls supported")
        usage=u.provider_usage(row.get("usage"))
        receipt={"provider":"Dahl","model":model,"http_status":200,
                 "elapsed_ms":u.finite(row.get("elapsed_ms")),"usage_report":usage}
        normalized=u.normalize(receipt,finished)
        if normalized["total_tokens"] is None or normalized["total_tokens"]!=row.get("total_tokens") or "TOTAL_MISMATCH" in normalized["issues"]:
            raise ValueError("Usage total mismatch")
        clean.append({"name":name,"model":model,"endpoint":endpoint,"receipt":receipt,
                      "balance_delta":u.number(row.get("balance_delta")),
                      "ttft_ms":u.finite(row.get("ttft_ms")),
                      "first_visible_ms":u.finite(row.get("first_visible_ms"))})
    total=sum(u.normalize(r["receipt"],finished)["total_tokens"] for r in clean)
    if total!=report.get("reported_tokens"):raise ValueError("Report total mismatch")
    delta=u.number(report.get("observed_balance_delta"))
    if delta is not None and all(r["balance_delta"] is not None for r in clean):
        if sum(r["balance_delta"] for r in clean)!=delta:raise ValueError("Report balance delta mismatch")
    payload={"source_sha256":digest,"source_filename":path.name,"started_at":started,"finished_at":finished,
             "reported_tokens":total,"observed_balance_delta":delta,"calls":clean,
             "synthetic_only":True,"same_key":True,"not_agent_usage":True}
    au.record(db,CATEGORY,ACTION,payload,actor="system",source="benchmark_import",
              subject_type="cache_benchmark",subject_id=digest,at=finished,historical=True,uid=uid)
    return True

def read_benchmarks(db,include_fields=False):
    reports=[];rows=[]
    for p in db.execute(f"SELECT payload FROM {au.TABLE} WHERE category=%s AND action=%s ORDER BY seq",(CATEGORY,ACTION)):
        data=p[0]
        meta={k:v for k,v in data.items() if k not in {"calls","_build_id"}}
        reports.append(meta)
        for call in data["calls"]:
            r={**u.normalize(call["receipt"],data["finished_at"]),
                "name":call["name"],"model":call["model"],"endpoint":call["endpoint"],
                "status":"RETURNED","http_status":call["receipt"]["http_status"],
                "elapsed_ms":call["receipt"]["elapsed_ms"],"balance_delta":call["balance_delta"],
                "ttft_ms":call.get("ttft_ms"),"first_visible_ms":call.get("first_visible_ms"),
                "report_sha256":data["source_sha256"]}
            rows.append(r)
    deltas=[r["observed_balance_delta"] for r in reports]
    public=[r if include_fields else {k:v for k,v in r.items() if k not in {"usage_report","issues","cache_read_fields","cache_write_fields"}} for r in rows]
    return {"reports":reports,"summary":u.aggregate(rows),"by_model":u.grouped(rows,"model"),"calls":public,
            "observed_balance_delta":sum(deltas) if deltas and all(v is not None for v in deltas) else None,
            "included_in_agent_totals":False}
