"""One bounded inference diagnostic per configured Dahl credential.
Never print credentials, response bodies, or authorization headers.
No retries, no fallback, no changes to provider or application config.
"""
from app.legal_b import local_dahl
import httpx,hashlib,time,json,os,re
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
keys=local_dahl._configured_keys()
lab=Path(r"E:\LawVN-Lab")
out=lab/"artifacts"/"dahl-key-audit"
out.mkdir(parents=True,exist_ok=True)
stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
dest=out/("audit-"+stamp+".json")
rows=[]
src={}
def label(key,source):
    if key:src.setdefault(key,[]).append(source)
for name,value in os.environ.items():
    if name.upper()=="DAHL_API_KEY" or name.upper()=="DAHL_TOKEN" or re.fullmatch(r"DAHL_TOKEN_\d+",name.upper()):
        label(value.strip().strip("\"'"),"env:"+name)
    elif name.upper()=="DAHL_TOKENS":
        for i,line in enumerate(value.replace(",","\n").splitlines(),1):
            label(line.split("=",1)[-1].strip().strip("\"'"),"env:DAHL_TOKENS:"+str(i))
original=Path.home()/"Documents"/"RAG"/"RAG"
for p in (original/".env",Path(os.environ["LAWVN_LAB_DB_ENV"]).parent/".env"):
    if p.is_file():
        for i,line in enumerate(p.read_text(encoding="utf-8-sig").splitlines(),1):
            m=re.match(r"^\s*(?:export\s+)?(DAHL_API_KEY|DAHL_TOKEN_\d+)\s*=\s*(.+?)\s*$",line,re.I)
            if m:label(m.group(2).strip().strip("\"'"),p.name+":"+m.group(1)+":"+str(i))
for directory in (original/"keys",lab/"keys",Path(os.environ["LAWVN_LAB_DB_ENV"]).parent/"keys"):
    if not directory.is_dir():continue
    for p in sorted(directory.glob("dahl*.keys")):
        if not p.is_file():continue
        for i,line in enumerate(p.read_text(encoding="utf-8-sig").splitlines(),1):
            line=line.strip()
            if not line or line.startswith("#"):continue
            m=re.match(r"^(?:export\s+)?[A-Za-z_][A-Za-z0-9_.-]*\s*[=:]\s*(.+)$",line)
            label((m.group(1) if m else line).strip().strip("\"'"),p.name+":"+str(i))
def report():
    totals=dict(Counter(r["status"] for r in rows))
    data={"timestamp_utc":stamp,"provider":"Dahl","model":local_dahl.DEFAULT,
          "unique_configured":len(keys),"tested":sum(r["status"]!="UNTESTED" for r in rows),
          "totals":totals,"rows":rows,"requests_per_key_max":1,
          "max_completion_tokens":32,"automatic_retry":False,"cost":None}
    dest.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    return data
print("AUDIT_START unique_keys="+str(len(keys))+" model="+local_dahl.DEFAULT,flush=True)
# Use the configured official provider destination only. A payment/auth failure
# is not retried, and a 429 is not followed by a retry under a different key.
# This is a one-time credential health inventory, not a workload failover.
with httpx.Client(trust_env=False,timeout=httpx.Timeout(12.0,connect=5.0),follow_redirects=False,transport=httpx.HTTPTransport(retries=0)) as client:
    for index,key in enumerate(keys,1):
        row={"key_id":f"K{index:02d}","fingerprint":hashlib.sha256(key.encode()).hexdigest()[:12],
             "source":src.get(key,["configured loader"]),"http":None,"status":"UNKNOWN","elapsed_ms":None}
        t=time.perf_counter()
        try:
            r=client.post(local_dahl.BASE+"/chat/completions",
              headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},
              json={"model":local_dahl.DEFAULT,"messages":[{"role":"user","content":"Reply only OK."}],"temperature":0,"stream":False,"max_tokens":32})
            row["http"]=r.status_code
            if 200<=r.status_code<300:
                try:
                    data=r.json()
                    choice=data["choices"][0];m=choice.get("message") or {}
                    content=m.get("content")
                    row["status"]="USABLE" if isinstance(content,str) and content.strip() else "ACCEPTED_NO_FINAL_TEXT"
                    row["finish_reason"]=choice.get("finish_reason") if choice.get("finish_reason") in {"stop","length","tool_calls","content_filter",None} else "other"
                    usage=data.get("usage") or {}
                    for n in ("prompt_tokens","completion_tokens","total_tokens"):
                        v=usage.get(n);row[n]=v if type(v) is int and v>=0 else None
                except (ValueError,TypeError,KeyError,IndexError,AttributeError):
                    row["status"]="INVALID_RESPONSE"
            elif r.status_code==402:row["status"]="PAYMENT_REQUIRED"
            elif r.status_code==401:row["status"]="UNAUTHORIZED"
            elif r.status_code==403:row["status"]="FORBIDDEN"
            elif r.status_code==429:row["status"]="RATE_LIMITED"
            elif r.status_code in (400,404,422):row["status"]="MODEL_OR_REQUEST_REJECTED"
            elif 500<=r.status_code<600:row["status"]="SERVER_ERROR"
            else:row["status"]="HTTP_OTHER"
            if r.status_code==402:
                # Record known error categories only, not raw provider text.
                body=r.text[:3000].lower()
                row["provider_hint"]=next((k for k in ("insufficient balance","insufficient credit","insufficient funds","credit","balance","payment","quota","billing") if k in body),None)
        except httpx.TimeoutException:row["status"]="TIMEOUT"
        except httpx.HTTPError:row["status"]="NETWORK_ERROR"
        except Exception:row["status"]="UNKNOWN"
        row["elapsed_ms"]=round((time.perf_counter()-t)*1000)
        rows.append(row);report()
        print(row["key_id"],row["fingerprint"],",".join(row["source"]),row["http"],row["status"],row.get("provider_hint") or "",flush=True)
        # Do not evade a provider rate limit by immediately cycling credentials.
        if row["status"]=="RATE_LIMITED":
            for j,k in enumerate(keys[index:],index+1):
                rows.append({"key_id":f"K{j:02d}","fingerprint":hashlib.sha256(k.encode()).hexdigest()[:12],"source":src.get(k,["configured loader"]),"http":None,"status":"UNTESTED","reason":"Stopped audit after HTTP 429"})
            break
        time.sleep(.8)
data=report()
print("AUDIT_COMPLETE",json.dumps({k:v for k,v in data.items() if k!="rows"},ensure_ascii=False),flush=True)
print("REPORT",str(dest),flush=True)
