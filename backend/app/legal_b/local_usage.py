"""Usage and cost projection of the authoritative append-only LawVN audit ledger."""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import hashlib,json,math
from fastapi import HTTPException,Request
from app.legal_b import local_audit as au

PRICE={"provider":"Dahl","effective_from":"2026-10-28","usd_per_million":0.02,
       "basis":"input_plus_output_reported","source":"https://inference.dahl.global/pricing",
       "cache_discount_confirmed":False,"currency":"USD","kind":"PUBLIC_RATE_ESTIMATE"}
MARKER="usage-history-v1"
METRICS=("input_tokens","output_tokens","total_tokens","reasoning_tokens","cache_read_tokens",
         "cache_write_tokens","uncached_input_tokens","fresh_input_tokens","estimated_usd","actual_usd")

def number(x):
    return x if type(x) is int and x>=0 else None

def finite(x):
    return x if type(x) in (float,int) and math.isfinite(x) and x>=0 else None

def sha(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def context():
    c=au.CTX.get()
    return {k:c[k] for k in ("owner","customer","case_code","stage","operation","subject_type","subject_id") if k in c}

def provider_usage(usage):
    """Allowlisted numeric usage; retain distinct aliases to detect conflicts.
    Dahl GLM returns prompt_tokens_details.created_cache_tokens in live traffic.
    Responses-style usage has input_tokens_details instead.
    """
    if not isinstance(usage,dict):usage={}
    def sub(key):
        v=usage.get(key)
        return v if isinstance(v,dict) else {}
    p=sub("prompt_tokens_details");i=sub("input_tokens_details")
    c=sub("completion_tokens_details");o=sub("output_tokens_details")
    fields={k:number(usage.get(k)) for k in ("prompt_tokens","completion_tokens","total_tokens","input_tokens","output_tokens",
        "prompt_cache_hit_tokens","prompt_cache_miss_tokens","cache_read_input_tokens","cache_creation_input_tokens")}
    for k in ("cached_tokens","cache_write_tokens","created_cache_tokens"):
        fields[k]=number(p.get(k))
        fields["input_details_"+k]=number(i.get(k))
        fields["top_level_"+k]=number(usage.get(k))
    fields["reasoning_tokens"]=number(c.get("reasoning_tokens"))
    fields["output_details_reasoning_tokens"]=number(o.get("reasoning_tokens"))
    return {k:v for k,v in fields.items() if v is not None}

def normalize(rec,at=None):
    rec=rec if isinstance(rec,dict) else {}
    raw=rec.get("usage_report") or {}
    raw=raw if isinstance(raw,dict) else {}
    inp=number(rec.get("prompt_tokens"))
    out=number(rec.get("completion_tokens"))
    if out is None:out=number(rec.get("output_tokens"))
    if inp is None:inp=number(raw.get("prompt_tokens"))
    if inp is None:inp=number(raw.get("input_tokens"))
    if out is None:out=number(raw.get("completion_tokens"))
    if out is None:out=number(raw.get("output_tokens"))
    total=number(rec.get("total_tokens"))
    if total is None:total=number(raw.get("total_tokens"))
    issues=[]
    if inp is not None and out is not None:
        if total is None:total=inp+out
        elif total!=inp+out:issues.append("TOTAL_MISMATCH")
    reason=number(rec.get("reasoning_tokens"))
    if reason is None:reason=number(raw.get("reasoning_tokens"))
    if reason is None:reason=number(raw.get("output_details_reasoning_tokens"))
    if reason is not None and out is not None and reason>out:
        issues.append("REASONING_EXCEEDS_OUTPUT");reason=None
    read_fields=("cached_tokens","prompt_cache_hit_tokens","input_details_cached_tokens","top_level_cached_tokens")
    candidates=[number(raw.get(k)) for k in read_fields]
    candidates=[x for x in candidates if x is not None]
    read=candidates[0] if candidates and len(set(candidates))==1 else None
    if len(set(candidates))>1:issues.append("CACHE_READ_CONFLICT")
    if read is not None and (inp is None or read>inp):
        issues.append("CACHE_READ_RANGE");read=None
    miss=number(raw.get("prompt_cache_miss_tokens"))
    if miss is not None and read is not None and inp!=read+miss:
        issues.append("CACHE_MISS_CONFLICT");read=None
    # A reported cache write is shown as a counter, but the Dahl public API
    # does not document a disjoint write/read billing partition.
    write_fields=("created_cache_tokens","cache_write_tokens","input_details_created_cache_tokens",
                  "input_details_cache_write_tokens","top_level_created_cache_tokens","top_level_cache_write_tokens",
                  "cache_creation_input_tokens")
    writes=[number(raw.get(k)) for k in write_fields]
    writes=[v for v in writes if v is not None]
    write=writes[0] if writes and len(set(writes))==1 else None
    if len(set(writes))>1:issues.append("CACHE_WRITE_CONFLICT")
    if write is not None and inp is not None and write>inp and any(number(raw.get(k)) is not None for k in write_fields[:-1]):
        issues.append("CACHE_WRITE_RANGE");write=None
    uncached=inp-read if inp is not None and read is not None else None
    fresh=uncached if write==0 and uncached is not None else None
    if write is not None and uncached is not None and write>uncached:
        issues.append("CACHE_WRITE_SEMANTICS_UNCONFIRMED")
    rate=None;est=None
    if isinstance(at,(float,int)):at=datetime.fromtimestamp(at,timezone.utc)
    if isinstance(at,datetime):
        if at.date().isoformat()>=PRICE["effective_from"] and inp is not None and out is not None and "TOTAL_MISMATCH" not in issues and rec.get("provider","Dahl")=="Dahl":
            rate=PRICE
            est=float(Decimal(inp+out)*Decimal("0.02")/Decimal(1000000))
    return dict(input_tokens=inp,output_tokens=out,total_tokens=total,reasoning_tokens=reason,
        cache_read_tokens=read,cache_write_tokens=write,uncached_input_tokens=uncached,
        fresh_input_tokens=fresh,cache_status="UNKNOWN" if read is None else "HIT" if read else "NO_READ",
        cache_read_fields=[k for k in read_fields if number(raw.get(k)) is not None],
        cache_write_fields=[k for k in write_fields if number(raw.get(k)) is not None],
        estimated_usd=est,actual_usd=None,price=rate,issues=issues,usage_report=raw)

def prompt_fingerprint(messages):
    """Fingerprint actual masked wire prompt, not a claimed provider cache hit."""
    parts=[{"role":m["role"],"content":m["content"]} for m in messages]
    stable=[]
    for m in parts:
        if m["role"]=="system":
            stable.append(m);continue
        if m["role"]=="user" and m["content"].startswith("APPROVED_SKILLS_V1\n"):
            # First prefix is a standalone JSON line; dynamic user text follows.
            first=m["content"].split("\nDYNAMIC_TASK_V1\n",1)[0]
            stable.append({"role":"user","content":first})
        break
    return {"full_hash":sha(parts),"stable_prefix_hash":sha(stable),
            "stable_prefix_bytes":len(json.dumps(stable,ensure_ascii=False,separators=(",",":")).encode()),
            "wire_chars":sum(len(m["content"]) for m in parts),"message_count":len(parts),
            "strategy":"stable_system_and_granted_skills_v1","provider_cache_confirmed":False}

def backfill(db,meta):
    if db.execute(f"SELECT 1 FROM {au.TABLE} WHERE event_id=%s",(MARKER,)).fetchone():return 0
    live_ids={r[0] for r in db.execute(f"SELECT payload->'receipt'->>'id' FROM {au.TABLE} WHERE action='MODEL_CALL_RETURNED'") if r[0]}
    live_steps={r[0] for r in db.execute(f"SELECT step_id FROM {au.TABLE} WHERE category='model' AND step_id IS NOT NULL")}
    n=0
    def emit(s,rec,actor,case=None,run=None,owner=None,customer=None,stage=None,request_id=None):
        nonlocal n
        if not rec and not s.get("attempt") and not s.get("started"):return
        sid=s["id"]
        if sid in live_steps or rec.get("id") in live_ids:return
        at=rec.get("at") or s.get("finished") or s.get("started")
        if not isinstance(at,(int,float)):at=None
        p={k:rec.get(k) for k in ("id","provider","model","prompt_tokens","completion_tokens","output_tokens",
          "total_tokens","reasoning_tokens","elapsed_ms","http_status","finish_reason","usage_report","code","outcome_unknown","prompt_profile")}
        p["provider"]=p["provider"] or "Dahl"
        p["model"]=p["model"] or (run or {}).get("profiles",{}).get(actor)
        status="RETURNED" if rec.get("id") else "UNKNOWN" if rec.get("outcome_unknown") else "FAILED" if rec.get("http_status") is not None or rec.get("code") else "ATTEMPT_UNVERIFIED"
        uid="usage-history:"+sid
        au.record(db,"usage_history","HISTORICAL_MODEL_ATTEMPT",
            {"call_id":uid,"receipt":p,"status":status,"context":{"owner":owner,"customer":customer,
             "case_code":case.get("case_code") if case else None,"stage":stage},
             "business_status":s.get("status"),"time_known":at is not None},
             actor=actor,source="receipt_backfill",subject_type="model_call",subject_id=uid,
             case_id=case["id"] if case else None,run_id=run["id"] if run else None,step_id=sid,
             request_id=request_id,at=at,historical=True,uid=uid)
        n+=1
    for c in meta.get("b02_cases",{}).values():
        for r in c.get("history",[])+([c["run"]] if c.get("run") else []):
            for s in r.get("steps",[]):
                if not s.get("attempt"):continue
                emit(s,s.get("receipt") or s.get("diagnostic") or {},s["agent"],c,r,c["lawyer"],c["customer"],s["stage"],r.get("request_id"))
    for owner,turns in meta.get("assistant_private_threads",{}).items():
        for s in turns:
            if s.get("status") not in {"COMPLETED","FAILED","UNKNOWN"}:continue
            emit(s,s.get("receipt") or {},f"assistant-{owner.lower()}",owner=owner,stage="CHAT",request_id=s.get("request_id"))
    for j in meta.get("b03_learning",{}).values():
        if j.get("attempt"):
            emit(j,j.get("receipt") or {},"learning-agent",owner=j.get("target_owner"),stage="LEARNING",request_id=j.get("request_id"))
    au.record(db,"system","USAGE_BACKFILL_COMPLETE",{"imported_attempts":n,"note":"Retained receipts only; prior missing usage stays null."},
              historical=True,uid=MARKER)
    return n

def read_rows(db,days=0):
    # Source ledger is append-only. A start without terminal receipt is unknown
    # (or running recently), not an additional billable inference.
    where="category IN ('model','usage_history') AND action IN ('MODEL_CALL_STARTED','MODEL_CALL_RETURNED','MODEL_CALL_FAILED','HISTORICAL_MODEL_ATTEMPT')"
    # Keep start/outcome correlated even when a time boundary splits them.
    cur=db.execute(f"""SELECT seq,event_at,action,actor,subject_id,case_id,run_id,step_id,request_id,payload,historical
        FROM {au.TABLE} WHERE {where} ORDER BY seq""")
    grouped={}
    for seq,at,action,actor,cid,case,run,step,req,p,historical in cur:
        cid=cid or p.get("call_id")
        if not cid:continue
        row=grouped.setdefault(cid,{"id":cid,"actor":actor,"case_id":case,"run_id":run,"step_id":step,"request_id":req,
            "started_at":at,"status":"PENDING_OR_UNKNOWN","historical":historical,"model":p.get("model"),"provider":"Dahl",
            "context":{},"receipt":{},"start_seq":None,"end_seq":None,"time_known":True})
        if action=="MODEL_CALL_STARTED":
            row.update(started_at=at,start_seq=seq,model=p.get("model") or row["model"])
            row["context"].update(p.get("context") or {})
        else:
            rec=p.get("receipt") or p.get("diagnostic") or {}
            rec=rec if isinstance(rec,dict) else {}
            status=p.get("status") if historical else "RETURNED" if action=="MODEL_CALL_RETURNED" else "UNKNOWN" if rec.get("outcome_unknown") else "FAILED"
            row.update(end_seq=seq,ended_at=at,status=status,receipt=rec,model=rec.get("model") or p.get("model") or row["model"],
                provider=rec.get("provider") or "Dahl",historical=historical,business_status=p.get("business_status"),
                time_known=p.get("time_known",True))
            row["context"].update(p.get("context") or {})
    cutoff=datetime.now(timezone.utc)-timedelta(days=days) if days else None
    rows=[]
    for row in grouped.values():
        at=row.get("ended_at") or row["started_at"]
        if cutoff and (not row["time_known"] or at<cutoff):continue
        rec=row.pop("receipt")
        row.update(normalize(rec,at if row["time_known"] else None))
        if rec.get('variant') == 'v55':
            row.update(variant='v55', llm_route=rec.get('llm_route'), wire_model=rec.get('wire_model'))
        row.update(elapsed_ms=finite(rec.get("elapsed_ms")),http_status=number(rec.get("http_status")),
            finish_reason=rec.get("finish_reason"),error_code=rec.get("code"),receipt_id=rec.get("id"),
            prompt_profile=rec.get("prompt_profile"),at=at,**{k:row["context"].get(k) for k in ("owner","customer","case_code","stage")})
        rows.append(row)
    seen=set()
    for row in sorted(rows,key=lambda r:(r["at"],r["id"])):
        h=(row.get("prompt_profile") or {}).get("stable_prefix_hash")
        key=(row["actor"],row["owner"],row["customer"],row["model"],h)
        row["local_prefix_seen_before"]=key in seen if h else None
        if h:seen.add(key)
    return sorted(rows,key=lambda r:(r["at"],r["id"]),reverse=True)

def aggregate(rows):
    n=len(rows);known={k:sum(r.get(k) is not None for r in rows) for k in METRICS}
    total={k:sum(r[k] for r in rows if r.get(k) is not None) if known[k] else None for k in METRICS}
    for k in ("estimated_usd","actual_usd"):
        if total[k] is not None:total[k]=round(total[k],10)
    measured=[r for r in rows if r["input_tokens"] is not None and r["output_tokens"] is not None]
    cache=[r for r in rows if r["cache_read_tokens"] is not None and r["input_tokens"] is not None]
    denominator=sum(r["input_tokens"] for r in cache)
    latencies=[r["elapsed_ms"] for r in rows if r["elapsed_ms"] is not None]
    return {**total,"attempts":n,"provider_http_observed":sum(r["http_status"] is not None for r in rows),
        "returned":sum(r["status"]=="RETURNED" for r in rows),"usage_measured":len(measured),
        "usage_coverage":len(measured)/n if n else None,"cache_measured":len(cache),
        "cache_hits":sum(r["cache_read_tokens"]>0 for r in cache),
        "cache_no_reads":sum(r["cache_read_tokens"]==0 for r in cache),
        "cache_unknown":n-len(cache),
        "cache_read_coverage":len(cache)/n if n else None,
        "cache_write_measured":known["cache_write_tokens"],
        "cache_write_requests":sum(r["cache_write_tokens"] is not None and r["cache_write_tokens"]>0 for r in rows),
        "cache_write_coverage":known["cache_write_tokens"]/n if n else None,
        "request_hit_rate":sum(r["cache_read_tokens"]>0 for r in cache)/len(cache) if cache else None,
        "cache_read_ratio":sum(r["cache_read_tokens"] for r in cache)/denominator if denominator else None,
        "known":known,"latency_avg_ms":sum(latencies)/len(latencies) if latencies else None}

def grouped(rows,key,inventory=()):
    buckets=defaultdict(list)
    for r in rows:buckets[r.get(key) or "unknown"].append(r)
    for k in inventory:buckets.setdefault(k,[])
    out=[{"key":k,**aggregate(v)} for k,v in buckets.items()]
    return sorted(out,key=lambda x:(-(x["total_tokens"] or 0),x["key"]))

def permitted(req):
    if req.headers.get("x-lawvn-demo-account") not in {"admin","dev"}:
        raise HTTPException(403,"Chỉ Quản lý và Coder xem thống kê tài nguyên")
    return req.headers.get("x-lawvn-demo-account")

def register_usage(app,connect):
    @app.get("/api/usage/overview")
    def overview(req:Request,days:int=0,agent:str="",model:str="",owner:str="",case_id:str="",offset:int=0,limit:int=50):
        who=permitted(req)
        if days not in {0,1,7,30,90} or offset<0 or not 1<=limit<=100:raise HTTPException(422,"Invalid usage filter")
        with connect() as db:
            allrows=read_rows(db,days)
            meta=db.execute("SELECT payload FROM local_lab_snapshots WHERE partition='local_preview_meta'").fetchone()
            meta=meta[0] if meta else {}
            cases=meta.get("b02_cases",{})
            pending={cid for cid,c in cases.items() if c.get("lawyer")=="POOL"}
            if who=="dev":allrows=[r for r in allrows if r.get("case_id") not in pending]
            names={a["id"]:a["name"] for k in ("agents","lawyer_assistants") for a in meta.get(k,{}).values()}
            names.setdefault("learning-agent","Learning Agent")
            names.setdefault("assistant-admin","Trợ lý Quản lý")
            rows=[r for r in allrows if (not agent or r["actor"]==agent) and (not model or r["model"]==model)
                  and (not owner or r["owner"]==owner) and (not case_id or r["case_id"]==case_id)]
            # No prompts/replies are returned by this API, even to admin.
            safe_rows=[{k:v for k,v in r.items() if k not in {"context","prompt_profile","usage_report","issues","start_seq","end_seq","receipt_id","local_prefix_seen_before"}} for r in rows[offset:offset+limit]]
            series=defaultdict(list)
            for r in rows:
                day=(r["at"]+timedelta(hours=7)).date().isoformat() if r["time_known"] else "unknown"
                series[day].append(r)
            from app.legal_b.local_semantic_cache import stats
            cache=stats(db)
            from app.legal_b.local_cache_benchmark import read_benchmarks
            benchmark=read_benchmarks(db,include_fields=who=="dev")
        return {"summary":aggregate(rows),"by_agent":grouped(rows,"actor",names if not any((agent,model,owner,case_id)) else ()),
                "by_model":grouped(rows,"model"),"by_owner":grouped(rows,"owner"),
                "by_customer":grouped(rows,"customer"),"by_case":grouped(rows,"case_id"),"by_request":grouped(rows,"request_id"),
                "daily":[{"date":k,**aggregate(v)} for k,v in sorted(series.items())],
                "calls":safe_rows,"next_offset":offset+limit if offset+limit<len(rows) else None,
                "filters":{"agents":names,"cases":{c["id"]:c["case_code"] for c in cases.values() if who=="admin" or c["id"] not in pending},"models":sorted({r["model"] for r in allrows if r["model"]}),"owners":["A","B","C","ADMIN"]},
                "pricing":[PRICE],"semantic":cache,"benchmark":benchmark,"identity_mode":"local_demo_not_sso",
                "history_basis":"retained_receipts_and_audit","cache_mode":"provider_observation_only"}
    @app.get("/api/usage/calls/{cid:path}")
    def detail(cid:str,req:Request):
        if permitted(req)!="dev":raise HTTPException(403,"Chỉ Coder xem chi tiết kỹ thuật")
        with connect() as db:
            item=next((r for r in read_rows(db) if r["id"]==cid),None)
            if item and item.get("case_id"):
                row=db.execute("SELECT payload->'b02_cases'->(%s::text)->>'lawyer' FROM local_lab_snapshots WHERE partition='local_preview_meta'",(item["case_id"],)).fetchone()
                if row and row[0]=="POOL":item=None
        if not item:raise HTTPException(404,"Usage call not found")
        return item
