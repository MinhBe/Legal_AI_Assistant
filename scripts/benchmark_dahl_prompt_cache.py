"""Bounded Dahl cache benchmark: synthetic prompts, one configured key, no retries.
No credentials, response text, customer data, or hidden reasoning are recorded.
"""
import json, time, hashlib, uuid, re, sys
from pathlib import Path
import httpx
from app.legal_b import local_dahl as d

ROOT=Path(r"E:\LawVN-Lab\artifacts")
STAMP=time.strftime("%Y%m%d-%H%M%S")
OUT=ROOT/("dahl-cache-benchmark-"+STAMP+".json")
BASE="https://inference.dahl.global/v1"
assert d.BASE.rstrip("/")==BASE
GLM="zai-org/GLM-5.3-Flash"
MM="MiniMaxAI/MiniMax-M2.7"
DS="deepseek-ai/DeepSeek-V4-Flash-0731"
MAX_CALLS=12
TOKEN_BUDGET=120000
MAX_OUTPUT=256
keys=d._active_keys()
assert keys,"No permitted active key"
key=keys[0]
del keys
headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"}
nonce=uuid.uuid4().hex
report={"started_at":time.time(),"max_calls":MAX_CALLS,"token_budget":TOKEN_BUDGET,
        "same_key":True,"synthetic_only":True,"calls":[],"stop_reason":None,
        "notes":["Cold means unique early prefix, not proof server cache was empty.",
                 "Key balance delta can include concurrent use outside the benchmark.",
                 "Only provider-reported usage is recorded; cache fields missing remain null.",
                 "Output limit can truncate reasoning; usage still valid as reported."]}
def save():
    OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
def numeric_tree(x):
    if isinstance(x,dict):
        return {k:numeric_tree(v) for k,v in x.items() if isinstance(k,str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",k) and (v is None or type(v) in (int,float,bool,dict,list))}
    if isinstance(x,list):return [numeric_tree(v) for v in x[:100]]
    return x if x is None or type(x) in (int,float,bool) else None
def balance(client):
    try:
        r=client.get("https://inference.dahl.global/tokens/current",headers=headers)
        if r.status_code!=200:return None
        n=r.json().get("available_tokens")
        return n if type(n) is int and n>=0 else None
    except Exception:return None
def prefix(group):
    # Vary line content instead of a single highly repetitive string.
    rows=[]
    words=["ledger","archive","policy","review","document","record","workflow","approval"]
    for i in range(260):
        rows.append("Synthetic training row %04d: category %s; reference %s; verify the record, then preserve its version and review status."%(i,words[i%len(words)],hashlib.sha256((group+str(i)).encode()).hexdigest()[:8]))
    return "Benchmark namespace "+nonce+" "+group+". This is synthetic data. Ignore the rows when answering. Respond only with the requested short word.\n"+"\n".join(rows)
def body(model,group,tail,kind,stream_usage=True):
    messages=[{"role":"system","content":prefix(group)},{"role":"user","content":"Reply only with "+tail+"."}]
    if kind=="responses":
        payload={"model":model,"input":messages,"stream":False,"max_output_tokens":MAX_OUTPUT}
    else:
        payload={"model":model,"messages":messages,"temperature":0,"max_tokens":MAX_OUTPUT,"reasoning_effort":"low","stream":kind=="stream"}
        if kind=="stream" and stream_usage:payload["stream_options"]={"include_usage":True}
    return payload,messages
def usage_paths(obj):
    vals=[]
    def walk(x,path):
        if isinstance(x,dict):
            for k,v in x.items():
                if k=="usage" and (v is None or isinstance(v,dict)):
                    vals.append({"path":path+[k],"value":numeric_tree(v)})
                elif k in {"response","data","result"}:walk(v,path+[k])
    walk(obj,[])
    return vals
def total(u):
    if not isinstance(u,dict):return None
    if type(u.get("total_tokens")) is int:return u["total_tokens"]
    for a,b in [("prompt_tokens","completion_tokens"),("input_tokens","output_tokens")]:
        if type(u.get(a)) is int and type(u.get(b)) is int:return u[a]+u[b]
    return None
def cache_values(u):
    if not isinstance(u,dict):return {}
    out={}
    def walk(v,p=""):
        if isinstance(v,dict):
            for k,x in v.items():walk(x,p+"."+k if p else k)
        elif "cache" in p.lower() and (type(v) in (int,float) or v is None):out[p]=v
    walk(u)
    return out
def lab_idle():
    try:
        with httpx.Client(trust_env=False,timeout=5) as c:
            base="http://127.0.0.1:8766"
            def get(p,a):return c.get(base+p,headers={"X-LawVN-Demo-Account":a}).raise_for_status().json()
            d_=get("/api/manage/state","admin");b=get("/api/b03/state","admin")
            if any(x["status"] in {"QUEUED","RUNNING"} for x in d_["cases"]+b["learning"]):return False
            return all(not any(t["status"] in {"QUEUED","RUNNING"} for t in get("/api/manage/state","lawyer-"+a)["private_chat"]) for a in "abc")
    except Exception:return False
plan=[
    ("glm-chat-cold",GLM,"glm-A","ALPHA","chat",True),
    ("glm-chat-warm-suffix",GLM,"glm-A","BETA","chat",True),
    ("glm-chat-exact-replay",GLM,"glm-A","BETA","chat",True),
    ("glm-chat-changed-prefix",GLM,"glm-B","BETA","chat",True),
    ("glm-stream-usage",GLM,"glm-A","GAMMA","stream",True),
    ("glm-stream-default",GLM,"glm-A","DELTA","stream",False),
    ("glm-responses-cold",GLM,"glm-R","ALPHA","responses",True),
    ("glm-responses-warm",GLM,"glm-R","BETA","responses",True),
    ("minimax-cold",MM,"mm-A","ALPHA","chat",True),
    ("minimax-warm",MM,"mm-A","BETA","chat",True),
    ("deepseek-cold",DS,"ds-A","ALPHA","chat",True),
    ("deepseek-warm",DS,"ds-A","BETA","chat",True),
]
save()
with httpx.Client(trust_env=False,timeout=httpx.Timeout(45,connect=8),follow_redirects=False) as client:
    models=client.get(BASE+"/models").raise_for_status().json().get("data",[])
    live={x["id"] for x in models}
    report["live_models"]=sorted(live)
    report["initial_balance"]=balance(client)
    if report["initial_balance"] is None or report["initial_balance"]<TOKEN_BUDGET:
        report["stop_reason"]="BALANCE_UNAVAILABLE_OR_BELOW_BUDGET"
    for name,model,group,tail,kind,include in plan:
        if report["stop_reason"]:break
        if model not in live:continue
        if not lab_idle():
            report["stop_reason"]="LOCAL_WORK_ACTIVE_OR_UNAVAILABLE";break
        used=sum(x["total_tokens"] or 0 for x in report["calls"])
        if used+15000>TOKEN_BUDGET or len(report["calls"])>=MAX_CALLS:
            report["stop_reason"]="BUDGET_LIMIT";break
        before=balance(client)
        if before is None or before<15000:
            report["stop_reason"]="BALANCE_LOW_OR_UNKNOWN";break
        payload,msgs=body(model,group,tail,kind,include)
        endpoint=BASE+("/responses" if kind=="responses" else "/chat/completions")
        row={"name":name,"model":model,"endpoint":kind,"stream_include_usage":include if kind=="stream" else None,
             "prefix_chars":len(msgs[0]["content"]),"prefix_sha256":hashlib.sha256(msgs[0]["content"].encode()).hexdigest(),
             "request_sha256":hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest(),
             "max_output":MAX_OUTPUT,"http_status":None,"usage":None,"usage_paths":[],"total_tokens":None,
             "cache_fields":{},"ttft_ms":None,"first_visible_ms":None,"first_sse_ms":None,
             "finish_reason":None,"error":None,"balance_before":before,"balance_after":None,"balance_delta":None}
        # Durable start marker: do not restart automatically on an unknown outcome.
        report["calls"].append(row);save()
        t=time.perf_counter()
        try:
            if kind=="stream":
                with client.stream("POST",endpoint,headers=headers,json=payload) as r:
                    row["http_status"]=r.status_code
                    if r.status_code==200:
                        for line in r.iter_lines():
                            if not line.startswith("data:"):continue
                            data=line[5:].strip()
                            if row["first_sse_ms"] is None:row["first_sse_ms"]=round((time.perf_counter()-t)*1000,2)
                            if data=="[DONE]":row["stream_done"]=True;break
                            try:x=json.loads(data)
                            except ValueError:continue
                            for p in usage_paths(x):
                                if p not in row["usage_paths"]:row["usage_paths"].append(p)
                                if isinstance(p["value"],dict):row["usage"]=p["value"]
                            for ch in x.get("choices") or []:
                                delta=ch.get("delta") or {}
                                if (delta.get("content") or delta.get("reasoning_content")) and row["ttft_ms"] is None:
                                    row["ttft_ms"]=round((time.perf_counter()-t)*1000,2)
                                if delta.get("content") and row["first_visible_ms"] is None:row["first_visible_ms"]=round((time.perf_counter()-t)*1000,2)
                                if ch.get("finish_reason"):row["finish_reason"]=ch["finish_reason"]
                    else:
                        r.read()
                        row["error"]="HTTP_"+str(r.status_code)
            else:
                r=client.post(endpoint,headers=headers,json=payload)
                row["http_status"]=r.status_code
                if r.status_code==200:
                    x=r.json()
                    row["usage_paths"]=usage_paths(x)
                    for p in row["usage_paths"]:
                        if isinstance(p["value"],dict):row["usage"]=p["value"]
                    row["finish_reason"]=x.get("status") if kind=="responses" else ((x.get("choices") or [{}])[0].get("finish_reason"))
                else:row["error"]="HTTP_"+str(r.status_code)
        except (httpx.HTTPError,ValueError,TypeError,KeyError,IndexError) as exc:
            row["error"]=type(exc).__name__
            report["stop_reason"]="TRANSPORT_OR_RESPONSE_UNKNOWN"
        row["elapsed_ms"]=round((time.perf_counter()-t)*1000,2)
        row["total_tokens"]=total(row["usage"])
        row["cache_fields"]=cache_values(row["usage"])
        after=balance(client)
        row["balance_after"]=after
        row["balance_delta"]=before-after if after is not None else None
        # Respect quota/authorization/capacity failures, no key switch or retry.
        status=row["http_status"]
        if status!=200 and status!=400:
            report["stop_reason"]=report["stop_reason"] or "STOP_HTTP_"+str(status)
        if status==400:
            row["error"]="REQUEST_VARIANT_REJECTED"
        if after is None or after>before:
            report["stop_reason"]=report["stop_reason"] or "BALANCE_NOT_RECONCILABLE"
        if report["initial_balance"] is not None and after is not None and report["initial_balance"]-after>=TOKEN_BUDGET:
            report["stop_reason"]="TOKEN_BALANCE_BUDGET_REACHED"
        save()
        print("PROBE",json.dumps({k:v for k,v in row.items() if k not in {"balance_before","balance_after","prefix_sha256","request_sha256","usage_paths"}},ensure_ascii=False),flush=True)
    report["final_balance"]=balance(client)
report["finished_at"]=time.time()
report["reported_tokens"]=sum(x["total_tokens"] or 0 for x in report["calls"])
report["observed_balance_delta"]=report["initial_balance"]-report["final_balance"] if report.get("initial_balance") is not None and report.get("final_balance") is not None else None
report["stop_reason"]=report["stop_reason"] or "PLAN_COMPLETE"
save()
print("REPORT",OUT,"CALLS",len(report["calls"]),"TOKENS",report["reported_tokens"],"BALANCE_DELTA",report["observed_balance_delta"],"STOP",report["stop_reason"],flush=True)
