"""Local LawVN backend journal. Append-only application history, not production SSO.

State deltas share the business PostgreSQL transaction. HTTP and provider
attempts are separate receipts: an absent outcome never means success.
No raw credentials, hidden reasoning, browser cookies or file bytes.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from datetime import datetime, timezone
from functools import wraps
from hashlib import sha256
from uuid import uuid4
import asyncio
import json
import logging
import re
import time
import traceback
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from app.gateway.pii import mask

TABLE = "local_lawvn_audit_events"
ACTORS = {"admin", "dev", "customer-x", "customer-y", "customer-z",
          "lawyer-a", "lawyer-b", "lawyer-c"}
CTX = ContextVar("lawvn_audit_context", default={})
_CONNECT = None
_BUILD_ID = None
LOG = logging.getLogger(__name__)
SECRET_FIELDS = {
    "authorization", "cookie", "set_cookie", "password", "passwd", "api_key",
    "apikey", "access_token", "refresh_token", "token", "secret",
    "client_secret", "database_url", "dsn", "dahl_tokens", "dahl_api_key",
    "reasoning_content", "chain_of_thought", "mapping", "raw_headers",
}
SECRET_TEXT = re.compile(
    r"(?i)(?:bearer\s+[A-Za-z0-9._~+/\-=]+|"
    r"(?:api[_ -]?key|password|passwd|access[_ -]?token|refresh[_ -]?token|"
    r"client[_ -]?secret|dahl[_ -]?token(?:_\d+)?|dahl[_ -]?api[_ -]?key|"
    r"authorization)\s*[:=]\s*['\"]?[^,\s;\"']+|"
    r"\b(?:sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9_]{15,}|"
    r"github_pat_[A-Za-z0-9_]{15,})\b|"
    r"postgres(?:ql)?://[^\s\"']+)"
)
IDENTIFIER = re.compile(r"^[a-f0-9]{16,128}$|^(?:agent|assistant|customer|lawyer)-[a-z0-9-]+$", re.I)
SUBJECTS = {
    "agents": "agent", "lawyer_assistants": "assistant", "skills": "skill",
    "tasks": "task", "b02_cases": "case", "assistant_private_threads": "conversation",
    "master_proposals": "proposal", "b02_suggestions": "suggestion",
    "management_audit": "management_history", "workforce_events": "workforce_history",
    "model_runs": "model_run", "feedback": "feedback", "b03_learning": "learning_job",
    "team_jobs":"team_job","assistant_mail":"assistant_message","assistant_actions":"admin_action",
}


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def safe(value, key=""):
    normalized = re.sub(r"[- ]", "_", str(key).lower())
    if normalized=="skill_file_text" and isinstance(value,str):
        raw=value.encode("utf-8")
        return {"format":"markdown","bytes":len(raw),"sha256":sha256(raw).hexdigest(),
                "storage":"skill_registry_revision"}
    if normalized in SECRET_FIELDS or normalized.startswith(("dahl_token_", "api_key_")):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): safe(v, k) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [safe(v, key) for v in value]
    if isinstance(value, str):
        text = re.sub(r"<think>.*?(?:</think>|$)", "[REDACTED]", value, flags=re.S|re.I)
        text = SECRET_TEXT.sub("[REDACTED]", text)
        # Preserve exact IDs, hashes and ISO times for correlation.
        if IDENTIFIER.fullmatch(text) or normalized in {"id", "sha256", "request_hash", "plan_hash", "approval_hash"} and re.fullmatch(r"[a-f0-9-]+", text):
            return text
        if normalized in {"path", "case_code", "thread_id", "request_id", "run_id", "step_id", "agent_id", "subject_id"}:
            return text
        return mask(text).text
    if isinstance(value, datetime):
        return value.isoformat()
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return safe(str(value), key)


@contextmanager
def scope(**data):
    token = CTX.set({**CTX.get(), **{k:v for k,v in data.items() if v is not None}})
    try:
        yield
    finally:
        CTX.reset(token)


def bind(connect,service=None):
    global _CONNECT,_BUILD_ID
    _CONNECT = connect
    if connect is None:
        _BUILD_ID=None
        return
    root=Path(__file__).parent
    manifest={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(root.glob("local_*"))
              if p.is_file() and p.suffix in {".py",".js",".css"}}
    _BUILD_ID=sha256(canonical(manifest).encode()).hexdigest()
    if service:
        with connect() as db:
            record(db,"system","SERVICE_STARTED",{"service":service,"build_id":_BUILD_ID,
                   "source_manifest":manifest,"identity_mode":"local_demo_not_sso"},
                   actor="system",source=service)


def ensure_schema(db):
    db.execute(f"""CREATE TABLE IF NOT EXISTS {TABLE} (
        seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        event_id text NOT NULL UNIQUE, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        event_at timestamptz NOT NULL, category text NOT NULL, action text NOT NULL,
        actor text NOT NULL, source text NOT NULL, request_id text,
        subject_type text, subject_id text, case_id text, run_id text, step_id text,
        payload jsonb NOT NULL, payload_sha256 text NOT NULL, historical boolean NOT NULL DEFAULT false
    )""")
    for cols, name in [
        ("case_id, seq DESC", "case"), ("run_id, seq DESC", "run"),
        ("request_id, seq DESC", "request"), ("actor, seq DESC", "actor"),
        ("subject_type, subject_id, seq DESC", "subject"), ("category, seq DESC", "category"),
    ]:
        db.execute(f"CREATE INDEX IF NOT EXISTS local_lawvn_audit_{name}_idx ON {TABLE} ({cols})")
    db.execute("""CREATE OR REPLACE FUNCTION local_lawvn_audit_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Audit journal is append-only'; END; $$""")
    db.execute(f"""DO $$ BEGIN
        IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='{TABLE}'::regclass
                      AND tgname='local_lawvn_audit_no_mutation') THEN
            CREATE TRIGGER local_lawvn_audit_no_mutation BEFORE UPDATE OR DELETE OR TRUNCATE
                ON {TABLE} FOR EACH STATEMENT EXECUTE FUNCTION local_lawvn_audit_immutable();
        END IF;
    END $$""")


def record(db, category, action, payload, *, actor=None, source=None, subject_type=None,
           subject_id=None, case_id=None, run_id=None, step_id=None, at=None,
           historical=False, uid=None, request_id=None):
    ctx = CTX.get()
    clean = safe(payload)
    if _BUILD_ID and isinstance(clean,dict):
        clean["_build_id"]=_BUILD_ID
    now = datetime.now(timezone.utc)
    if isinstance(at, (float, int)):
        at = datetime.fromtimestamp(at, timezone.utc)
    elif isinstance(at, str):
        try:
            at = datetime.fromisoformat(at)
        except ValueError:
            at = None
    db.execute(f"""INSERT INTO {TABLE}
        (event_id,event_at,category,action,actor,source,request_id,subject_type,subject_id,
         case_id,run_id,step_id,payload,payload_sha256,historical)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT(event_id) DO NOTHING""",
        (uid or uuid4().hex, at or now, category, action,
         actor or ctx.get("actor") or "system", source or ctx.get("source") or "backend",
         request_id or ctx.get("request_id"), subject_type or ctx.get("subject_type"),
         subject_id or ctx.get("subject_id"), case_id or ctx.get("case_id"),
         run_id or ctx.get("run_id"), step_id or ctx.get("step_id"),
         Jsonb(clean), sha256(canonical(clean).encode()).hexdigest(), historical))


def write(category, action, payload, **kw):
    if _CONNECT is None:
        return
    with _CONNECT() as db:
        record(db, category, action, payload, **kw)


MISSING = object()


def deltas(old, new, path=()):
    """Field deltas; append-only arrays record additions without copying old history."""
    if old is not MISSING and new is not MISSING and old == new:
        return
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(set(old) | set(new)):
            yield from deltas(old.get(key, MISSING), new.get(key, MISSING), path+(str(key),))
    elif isinstance(old, list) and isinstance(new, list):
        common = min(len(old), len(new))
        for i in range(common):
            yield from deltas(old[i], new[i], path+(i,))
        for i in range(common, max(len(old), len(new))):
            yield from deltas(old[i] if i<len(old) else MISSING,
                              new[i] if i<len(new) else MISSING, path+(i,))
    else:
        yield {"path": list(path), "before_present": old is not MISSING,
               "after_present": new is not MISSING,
               "before": None if old is MISSING else safe(old, str(path[-1]) if path else ""), "after": None if new is MISSING else safe(new, str(path[-1]) if path else "")}


def subject_changes(partition, old, new):
    old = old if isinstance(old, dict) else {}
    new = new if isinstance(new, dict) else {}
    if partition != "local_preview_meta":
        for key in sorted(set(old)|set(new)):
            a,b = old.get(key, MISSING),new.get(key, MISSING)
            if a != b:
                yield partition,key,a,b
        return
    for key in sorted(set(old)|set(new)):
        a,b = old.get(key,MISSING),new.get(key,MISSING)
        if a == b:
            continue
        kind = SUBJECTS.get(key,key)
        if isinstance(a, dict) or isinstance(b, dict):
            aa = a if isinstance(a,dict) else {}
            bb = b if isinstance(b,dict) else {}
            for item in sorted(set(aa)|set(bb)):
                before,after=aa.get(item,MISSING),bb.get(item,MISSING)
                if before != after:
                    yield kind,item,before,after
        elif key in {"management_audit","workforce_events","model_runs","feedback"} and isinstance(b,list):
            # Legacy bounded arrays can evict old entries. Preserve new rows
            # forever in the journal; eviction must not erase history.
            prior={x.get("id") or canonical(x) for x in a if isinstance(x,dict)} if isinstance(a,list) else set()
            for i,x in enumerate(b):
                if not isinstance(x,dict):
                    continue
                ident=x.get("id") or sha256(canonical(x).encode()).hexdigest()
                if (x.get("id") or canonical(x)) not in prior:
                    yield kind,ident,MISSING,x
        else:
            yield kind,key,a,b


def state_action(kind, before, after):
    if kind=="skill" and isinstance(after,dict):
        if before is MISSING:return "SKILL_CREATED"
        if before.get("revision")!=after.get("revision"):return "SKILL_REVISED"
        if before.get("status")!=after.get("status"):
            if after.get("status")=="APPROVED":return "SKILL_APPROVED"
            if after.get("status")=="ARCHIVED":return "SKILL_ARCHIVED"
    if kind=="learning_job" and isinstance(after,dict):
        if before is MISSING:return "LEARNING_ENQUEUED" if after.get("status")=="QUEUED" else "LEARNING_IMPORTED"
        if before.get("status")!=after.get("status"):
            return "LEARNING_"+after.get("status","UPDATED")
    if before is MISSING:
        return "CREATED"
    if after is MISSING:
        return "REMOVED"
    if kind in {"agent","assistant"} and isinstance(before,dict) and isinstance(after,dict):
        if after.get("deleted") and not before.get("deleted"):
            return "AGENT_DELETED"
        if before.get("active") and not after.get("active"):
            return "AGENT_REVOKED"
        if not before.get("active") and after.get("active"):
            return "AGENT_ACTIVATED"
        if before.get("owner") != after.get("owner"):
            return "AGENT_TRANSFERRED"
        if before.get("skill_ids") != after.get("skill_ids"):
            return "SKILL_GRANTS_CHANGED"
        return "AGENT_UPDATED"
    return "UPDATED"


def journal_snapshot(db, partition, old, new):
    for kind,sid,before,after in subject_changes(partition,old,new):
        item=after if isinstance(after,dict) else before if isinstance(before,dict) else {}
        case_id=sid if kind=="case" else item.get("case_id") if kind=="learning_job" else None
        run_id=(item.get("run") or {}).get("id") if kind=="case" else item.get("run_id")
        record(db,"state",state_action(kind,before,after),
               {"partition":partition,"changes":list(deltas(before,after))},
               subject_type=kind,subject_id=sid,case_id=case_id,run_id=run_id)
        if kind=="case" and isinstance(after,dict):
            previous=before.get("events",[]) if isinstance(before,dict) else []
            prior={e["seq"] for e in previous}
            for row in after.get("events",[]):
                if row["seq"] in prior:
                    continue
                event=row.get("event",{})
                action=event.get("name") if event.get("type")=="CUSTOM" else event.get("type","EVENT")
                record(db,"runtime",action,{"event":event,"sequence":row["seq"],"case_code":after.get("case_code")},
                       subject_type="case",subject_id=sid,case_id=sid,run_id=row.get("run_id"),
                       at=row.get("at"),uid=f"case-event:{sid}:{row['seq']}")


def backfill(db):
    marker="local-audit-baseline-v1"
    if db.execute(f"SELECT 1 FROM {TABLE} WHERE event_id=%s",(marker,)).fetchone():
        return
    for partition,new in db.execute("SELECT partition,payload FROM local_lab_snapshots"):
        for kind,sid,_,value in subject_changes(partition,{},new):
            item=value if isinstance(value,dict) else {}
            case_id=sid if kind=="case" else None
            record(db,"history","BASELINE_IMPORTED",
                   {"partition":partition,"snapshot":value,"original_actor_known":False},
                   actor="unknown-historical",source="postgres-backfill",subject_type=kind,
                   subject_id=sid,case_id=case_id,run_id=(item.get("run") or {}).get("id") if case_id else None,
                   historical=True,uid=f"baseline:{partition}:{kind}:{sid}")
            if case_id:
                for row in item.get("events",[]):
                    event=row.get("event",{})
                    action=event.get("name") if event.get("type")=="CUSTOM" else event.get("type","EVENT")
                    record(db,"runtime",action,{"event":event,"sequence":row["seq"],"case_code":item.get("case_code")},
                           actor="unknown-historical",source="postgres-backfill",subject_type="case",
                           subject_id=sid,case_id=sid,run_id=row.get("run_id"),at=row.get("at"),
                           historical=True,uid=f"case-event:{sid}:{row['seq']}")
    record(db,"system","BASELINE_COMPLETE",{"note":"Existing snapshots and retained event rows only. Earlier lost state cannot be reconstructed."},
           historical=True,uid=marker)


def forwarded():
    rid=CTX.get().get("request_id")
    return {"X-LawVN-Audit-Id":rid} if rid else {}


def path_subject(path):
    m=re.search(r"/(?:cases|desk-stream)/([a-f0-9]{32})",path)
    if m:
        return {"subject_type":"case","subject_id":m[1],"case_id":m[1]}
    m=re.search(r"/api/b03/(skills|learning)/([a-zA-Z0-9_-]+)",path)
    if m:
        return {"subject_type":"skill" if m[1]=="skills" else "learning_job","subject_id":m[2]}
    m=re.search(r"/(?:agents|bots)/([a-zA-Z0-9_-]+)",path)
    if m:
        return {"subject_type":"agent","subject_id":m[1]}
    return {}


async def audit_http(request,call_next,connect,source):
    path=request.url.path
    if not path.startswith("/api/") or request.method in {"HEAD","OPTIONS"}:
        return await call_next(request)
    # Skip polling/health. Explicit mutations, searches, audit queries and
    # non-polling reads still get request/outcome records.
    if request.method=="GET" and (path in {"/api/health","/api/state","/api/manage/state","/api/manage/notifications","/api/manage/workspaces","/api/workforce/state","/api/desk/cases"} or path.startswith("/api/desk-stream/") or re.fullmatch(r"/api/desk/cases/[a-f0-9]{32}(?:/events)?",path) or re.fullmatch(r"/api/manage/cases/[a-f0-9]{32}/workspace",path)):
        return await call_next(request)
    who=request.headers.get("x-lawvn-demo-account","")
    actor=who if who in ACTORS else "unknown-local"
    incoming=request.headers.get("x-lawvn-audit-id","")
    rid=incoming if source=="runtime" and re.fullmatch(r"[a-f0-9]{32}",incoming) else uuid4().hex
    base={"method":request.method,"path":path,"query":dict(request.query_params)}
    uploads = {'/api/voice/asr', '/api/assistant/research/file', '/api/demo/forms/templates'}
    if request.method == 'POST' and path in uploads:
        # The endpoint enforces a streaming limit; do not buffer or log these bodies.
        base['body'] = {'format': 'bounded-upload'}
    elif request.method not in {"GET","HEAD","OPTIONS"}:
        raw=await request.body()
        if path.startswith("/api/manage/assistant/") or path.startswith("/api/manage/notifications/") or path in {"/api/feedback", "/api/demo/forms/fill"} or path.startswith('/api/demo/forms/fill/'):
            # Keep technical request receipts without copying private message bodies
            # into the Coder's request-level read view.
            base["body"]={"format":"private-command","bytes":len(raw),"sha256":sha256(raw).hexdigest()}
        elif re.fullmatch(r"/api/b03/skills/(?:preview|import|[A-Za-z0-9_-]+/import)",path):
            base["body"]={"format":"markdown","bytes":len(raw),"sha256":sha256(raw).hexdigest()}
        elif len(raw)<=131072:
            try:
                base["body"]=json.loads(raw) if raw else None
                if isinstance(base["body"],dict) and path=="/api/chat":
                    base["body"].pop("history",None)
            except (ValueError,UnicodeError):
                base["body"]={"format":"non-json","bytes":len(raw),"sha256":sha256(raw).hexdigest()}
        else:
            base["body"]={"format":"oversize","bytes":len(raw),"sha256":sha256(raw).hexdigest()}
    ctx={"actor":actor,"source":source,"request_id":rid,**path_subject(path)}
    def log(action,payload,category="request"):
        with connect() as db:
            record(db,category,action,payload)
    with scope(**ctx):
        try:
            await asyncio.to_thread(log,"REQUEST_STARTED",base)
        except Exception:
            LOG.error("Audit start unavailable; blocking API command")
            return JSONResponse({"detail":"Nhật ký backend không khả dụng; yêu cầu chưa thực hiện."},503)
        t=time.perf_counter()
        try:
            response=await call_next(request)
        except Exception as exc:
            try:
                await asyncio.to_thread(log,"REQUEST_EXCEPTION",{**base,"error_type":type(exc).__name__,"frames":[{"file":Path(f.filename).name,"line":f.lineno,"function":f.name} for f in traceback.extract_tb(exc.__traceback__)[-12:]],"elapsed_ms":round((time.perf_counter()-t)*1000,2)})
            except Exception:
                LOG.error("Audit exception receipt unavailable")
            raise
        result={"method":request.method,"path":path,"http_status":response.status_code,
                "elapsed_ms":round((time.perf_counter()-t)*1000,2)}
        if response.status_code>=400 and "application/json" in response.headers.get("content-type","") and hasattr(response,"body_iterator"):
            chunks=[chunk async for chunk in response.body_iterator]
            data=b"".join(x.encode("utf-8") if isinstance(x,str) else x for x in chunks)
            async def replay():
                yield data
            response.body_iterator=replay()
            try:
                result["error"]=json.loads(data)
            except (ValueError,UnicodeError):
                result["error"]="Non-JSON error"
        try:
            await asyncio.to_thread(log,"REQUEST_FINISHED",result)
        except Exception:
            # Business state has its own atomic journal. Do not turn a
            # committed effect into an apparent failed operation.
            LOG.error("Audit outcome unavailable")
            response.headers["X-LawVN-Audit-Outcome"]="INCOMPLETE"
        response.headers["X-LawVN-Audit-Id"]=rid
        return response


def observe_dahl(func):
    @wraps(func)
    def observed(model,messages,**kw):
        if _CONNECT is None:
            return func(model,messages,**kw)
        call_id=uuid4().hex
        from app.legal_b.local_usage import context
        usage_context=context()
        with scope(source="dahl"):
            private_route=bool(kw.get("tool_routing"))
            message_view=({"count":len(messages),"sha256":sha256(canonical(messages).encode()).hexdigest()} if private_route else messages)
            option_view=({k:v for k,v in kw.items() if k!="tools"} | {"tool_count":len(kw.get("tools") or [])} if private_route else kw)
            write("model","MODEL_CALL_STARTED",
                  {"call_id":call_id,"model":model,"messages":message_view,"options":option_view,"input_view":"hash_only" if private_route else "sanitized_pre_adapter","context":usage_context},
                  subject_type="model_call",subject_id=call_id)
            t=time.perf_counter()
            try:
                result=func(model,messages,**kw)
            except Exception as exc:
                diagnostic=getattr(exc,"details",None)
                try:
                    write("model","MODEL_CALL_FAILED",
                          {"call_id":call_id,"model":model,"context":usage_context,"error_type":type(exc).__name__,
                           "diagnostic":diagnostic,"elapsed_ms":round((time.perf_counter()-t)*1000,2)},
                          subject_type="model_call",subject_id=call_id)
                except Exception:
                    LOG.error("Model failure receipt unavailable")
                raise
            try:
                receipt=({k:v for k,v in result.items() if k not in {"output","tool_calls"}} if private_route else result)
                write("model","MODEL_CALL_RETURNED",{"call_id":call_id,"receipt":receipt,"context":usage_context},
                      subject_type="model_call",subject_id=call_id)
            except Exception:
                LOG.error("Provider outcome could not be persisted; do not retry automatically")
                raise RuntimeError("Provider receipt audit unavailable") from None
            return result
    return observed


def coder(request):
    if request.headers.get("x-lawvn-demo-account")!="dev":
        raise HTTPException(403,"Chỉ Coder được truy cập nhật ký hệ thống")


COLUMNS=("seq,event_id,recorded_at,event_at,category,action,actor,source,request_id,"
         "subject_type,subject_id,case_id,run_id,step_id,payload_sha256,historical")


def row_dict(cur,row):
    return dict(zip([x.name for x in cur.description],row))


def coder_visible_sql():
    # The append-only store retains the full history. Coder sees technical
    # events after assignment, never the pending queue or intake request bodies.
    # Exclude linked request siblings as well as rows bearing a case ID.
    return f"""COALESCE({TABLE}.subject_type,\'\') NOT IN (\'team_job\',\'assistant_message\',\'admin_action\',\'conversation\') AND NOT EXISTS (
        SELECT 1 FROM local_lab_snapshots s
        CROSS JOIN LATERAL jsonb_each(COALESCE(s.payload->'b02_cases','{{}}'::jsonb)) c
        WHERE s.partition='local_preview_meta' AND c.value->>'lawyer'='POOL'
        AND (c.key={TABLE}.case_id
             OR ({TABLE}.subject_type='case' AND c.key={TABLE}.subject_id)
             OR EXISTS (SELECT 1 FROM {TABLE} linked
                        WHERE linked.request_id={TABLE}.request_id AND linked.case_id=c.key))
    ) AND NOT (
        COALESCE({TABLE}.payload->>'path','') IN ('/api/desk/submit','/api/desk/intake')
        OR (COALESCE({TABLE}.payload->>'path','')='/api/chat'
            AND COALESCE({TABLE}.payload->'body'->>'message','') ~* '(^|[[:space:]])/luatsu([[:space:]]|$)')
    ) AND NOT EXISTS (
        SELECT 1 FROM {TABLE} intake_request
        WHERE intake_request.request_id={TABLE}.request_id
        AND (COALESCE(intake_request.payload->>'path','') IN ('/api/desk/submit','/api/desk/intake')
             OR (COALESCE(intake_request.payload->>'path','')='/api/chat'
                 AND COALESCE(intake_request.payload->'body'->>'message','') ~* '(^|[[:space:]])/luatsu([[:space:]]|$)'))
    )"""


def register_routes(app,connect):
    @app.get("/api/audit/events")
    def events(req:Request, category:str="", actor:str="", case_id:str="", run_id:str="",
               subject_id:str="", request_id:str="", q:str="", before:int=0, limit:int=40,
               lawyer:str="", customer:str=""):
        coder(req)
        if not 1<=limit<=100 or before<0 or len(q)>300 or lawyer not in {"","A","B","C"} or customer not in {"","customer-x","customer-y","customer-z"}:
            raise HTTPException(422,"Bộ lọc không hợp lệ")
        visibility=coder_visible_sql()
        where=[visibility];params=[]
        for name,value in [("category",category),("actor",actor),("case_id",case_id),
                           ("run_id",run_id),("subject_id",subject_id),("request_id",request_id)]:
            if value:
                where.append(name+"=%s");params.append(value)
        if lawyer or customer:
            # Scope tags identify the case's owner/customer, not event actor.
            # No unlinked events are guessed to belong to a customer.
            conditions=[f"c.key={TABLE}.case_id"]
            if lawyer:conditions.append("c.value->>'lawyer'=%s");params.append(lawyer)
            if customer:conditions.append("c.value->>'customer'=%s");params.append(customer)
            where.append("EXISTS (SELECT 1 FROM local_lab_snapshots s CROSS JOIN LATERAL jsonb_each(COALESCE(s.payload->'b02_cases','{}'::jsonb)) c WHERE s.partition='local_preview_meta' AND "+" AND ".join(conditions)+")")
        if before:
            where.append("seq<%s");params.append(before)
        if q:
            # Literal keyword, not a user-controlled SQL wildcard.
            pattern="%"+q.replace(chr(92),chr(92)*2).replace("%",chr(92)+"%").replace("_",chr(92)+"_")+"%"
            where.append("(payload::text ILIKE %s OR action ILIKE %s OR subject_id ILIKE %s)")
            params.extend([pattern]*3)
        predicate=" WHERE "+" AND ".join(where) if where else ""
        with connect() as db:
            total=db.execute(f"SELECT count(*) FROM {TABLE} WHERE "+visibility).fetchone()[0]
            cur=db.execute(f"SELECT {COLUMNS} FROM {TABLE}"+predicate+" ORDER BY seq DESC LIMIT %s",(*params,limit+1))
            rows=[row_dict(cur,r) for r in cur.fetchall()]
            more=len(rows)>limit
            rows=rows[:limit]
            record(db,"access","AUDIT_SEARCHED",{"filters":{"category":category,"actor":actor,
                   "case_id":case_id,"run_id":run_id,"subject_id":subject_id,"request_id":request_id,
                   "q":q,"before":before,"lawyer":lawyer,"customer":customer},"returned":len(rows)},actor="dev")
        return {"events":rows,"total":total,"next_before":rows[-1]["seq"] if more and rows else None,
                "identity_mode":"local_demo_not_sso","append_only":True}

    @app.get("/api/audit/events/{seq}")
    def detail(seq:int,req:Request):
        coder(req)
        with connect() as db:
            cur=db.execute(f"SELECT {COLUMNS},payload FROM {TABLE} WHERE seq=%s AND "+coder_visible_sql(),(seq,))
            row=cur.fetchone()
            if not row:
                raise HTTPException(404,"Không tìm thấy sự kiện")
            value=row_dict(cur,row)
            value["hash_matches"]=sha256(canonical(value["payload"]).encode()).hexdigest()==value["payload_sha256"]
            record(db,"access","AUDIT_DETAIL_VIEWED",{"seq":seq,"event_id":value["event_id"]},actor="dev",
                   subject_type=value["subject_type"],subject_id=value["subject_id"],case_id=value["case_id"],
                   run_id=value["run_id"])
        return value
