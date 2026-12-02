"""Local-only P0+B01 test workspace. Uses canonical fixture Workflow/Authority/Runtime."""
from __future__ import annotations
import os
import time
import json
import hashlib
import threading
from pathlib import Path
from copy import deepcopy
from uuid import uuid4
from datetime import date
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from app.legal_b.auth.policy import Authority, Denied, Grant, Matter, Membership, Op, Scope, Session
from app.legal_b.case_api.workflow import Seats, Workflow, Rejected
from app.legal_b.agent.a02_runtime import Assignment, Runtime, PARTITION, b02_task_reader, Conflict
from app.legal_b.local_preview_engine import PgStore, retrieve, benchmark, tags, infer
from app.legal_b import local_dahl as dahl, local_audit

ROOT=Path(__file__).resolve().parent
SCOPES={x:Scope("local_lab",f"matter_{x.lower()}") for x in ("A","B","C")}
END=4102444800
ACTIVE={"QUEUED","RUNNING"}

class Lab:
    def __init__(self):
        if os.environ.get("LAWVN_LOCAL_LAB")!="1":
            raise RuntimeError("Explicit local lab flag required")
        cfg=dict(line.split("=",1) for line in Path(os.environ["LAWVN_LAB_DB_ENV"]).read_text(encoding="utf-8-sig").splitlines() if "=" in line)
        self.store=PgStore(cfg)
        self.guard=self.store.connect()
        self.guard.autocommit=True
        if not self.guard.execute("SELECT pg_try_advisory_lock(81294123)").fetchone()[0]:
            self.guard.close()
            raise RuntimeError("Local lab already running")
        local_audit.bind(self.store.connect,service='runtime')
        with self.store.connect() as db:
            local_audit.backfill(db)
        self.audit_fault=False
        self.lock=threading.RLock()
        self.model_lock=threading.Lock()
        self.stop=threading.Event()
        self.auto=False
        self.clock=time.time
        ops=frozenset({Op.READ,Op.WRITE,Op.SEARCH,Op.OBJECT,Op.EVENT})
        self.acl=Authority(sessions={x:Session(x,"b01-fixture",END) for x in ("A","B","C")},
            members={("local_lab",x):Membership(frozenset({"assigned_lawyer"})) for x in ("A","B","C")},
            matters={s:Matter("OPEN",1,1,frozenset({"A","B","C"}),END) for s in SCOPES.values()},
            grants=[Grant("grant_"+x,s,x,ops,END) for x,s in SCOPES.items()],mandates={},clock=self.clock)
        self.workflow=Workflow(self.acl,self.store,subjects={"A":"A","B":"B","C":"C"},opened={s:Seats(x,"B" if x=="A" else "A") for x,s in SCOPES.items()},
            stage_lookup=lambda _:None,evidence={},clock=self.clock)
        if self.store.read("local_preview_meta") is None:
            agents={}
            for x,name,domain,owner in (("a1","Agent Lao động","labor","A"),("a2","Agent BHXH","insurance","A"),("a3","Agent Hợp đồng","contract","B"),("a4","Agent Kiểm định","review","B")):
                agents[x]=dict(id=x,name=name,domain=domain,owner=owner,epoch=1,active=True,budget=10,capacity=2)
            self.store.transact("local_preview_meta",lambda old:(dict(agents=agents,tasks={},skills={},model_runs=[],feedback=[]),None,True))
        self.meta=self.store.read("local_preview_meta")
        self.runtime=Runtime(self.store,self.acl,b02_task_reader(self.store),
            [self.assignment(m) for m in self.meta["tasks"].values()],clock=self.clock)
        self.refresh()
        from app.legal_b.local_case_desk import Desk
        self.desk=Desk(self)
        from app.legal_b.local_management import Management
        self.management=Management(self)
        from app.legal_b.local_b03 import B03
        self.b03=B03(self)
        from app.legal_b import local_usage
        from app.legal_b.local_semantic_cache import Semantic
        with self.store.connect() as db:
            local_usage.backfill(db,self.meta)
        self.semantic=Semantic(self)
        self.thread=threading.Thread(target=self.worker,daemon=True,name="lawvn-local-worker")
        self.thread.start()
    def save(self):
        if self.audit_fault:
            raise RuntimeError("Audit transaction failed; restart required")
        try:
            self.store.transact("local_preview_meta",lambda old:(self.meta,None,True))
        except Exception:
            # Do not accept more mutations from dirty in-memory state after
            # a failed transaction. Recovery reloads authoritative DB state.
            self.audit_fault=True
            self.stop.set()
            raise
    def assignment(self,m):
        return Assignment(SCOPES[m["owner"]],m["task_id"],m["owner"],m["owner"],"grant_"+m["owner"],
            m["epoch"],"local-fixture-v1",0 if m.get("revoked") else END)
    def rows(self):
        return self.store.read(PARTITION) or {}
    def refresh(self):
        self.runtime.reconcile()
        rows=self.rows()
        changed=False
        for rid,r in rows.items():
            tid=r["assignment"][2]
            if tid in self.meta["tasks"] and self.meta["tasks"][tid].get("run_id")!=rid:
                self.meta["tasks"][tid]["run_id"]=rid
                changed=True
        if changed:self.save()
        return rows
    def accounting(self,aid,rows):
        used=reserved=active=0
        for m in self.meta["tasks"].values():
            if m["agent"]!=aid:continue
            st=rows.get(m.get("run_id"),{}).get("status")
            if st in ACTIVE:
                reserved+=m["units"];active+=1
            elif st=="SUCCEEDED":used+=m["units"]
        if hasattr(self,'desk'):
            used+=self.desk.units(aid);active+=self.desk.busy(aid)
        return dict(spent_units=used,reserved_units=reserved,active_runs=active)
    def route(self,owner,domain,rows):
        out=[]
        for a in self.meta["agents"].values():
            u=self.accounting(a["id"],rows)
            why=[]
            if not a["active"]:why.append("Đã thu hồi")
            if a["owner"]!=owner:why.append("Sai luật sư")
            if a["domain"]!=domain:why.append("Sai chuyên môn")
            if u["active_runs"]>=a["capacity"]:why.append("Hết capacity")
            if u["spent_units"]+u["reserved_units"]+1>a["budget"]:why.append("Hết budget mẫu")
            score=100-10*u["active_runs"]-u["spent_units"]
            out.append(dict(id=a["id"],name=a["name"],eligible=not why,score=score if not why else None,reasons=why))
        return sorted(out,key=lambda a:(not a["eligible"],-(a["score"] or 0),a["id"]))
    def state(self):
        with self.lock:
            rows=self.refresh()
            return dict(mode="LOCAL_SYNTHETIC",agents=[dict(a,**self.accounting(a["id"],rows)) for a in self.meta["agents"].values()],
                tasks=[dict(m,run=rows.get(m.get("run_id"))) for m in self.meta["tasks"].values()],
                skills=[s for s in self.meta["skills"].values() if s.get("fixture")],model_runs=self.meta["model_runs"][-20:],
                feedback=self.meta["feedback"][-30:],worker_auto=self.auto,
                gate=dict(release="BLOCKED",real_corpus="BLOCKED_R01",runtime="single-process A02 on PostgreSQL adapter",
                    authorization="fixture authority; single local operator",models="local only; unverified legal quality"))
    def create_agent(self,name,domain,owner):
        with self.lock:
            aid=uuid4().hex[:12]
            self.meta["agents"][aid]=dict(id=aid,name=name,domain=domain,owner=owner,epoch=1,active=True,budget=10,capacity=2)
            self.save()
            return aid
    def change_agent(self,aid,action,owner=None):
        with self.lock:
            a=self.meta["agents"].get(aid)
            if not a or a.get("deleted"):raise ValueError("Agent not found or deleted")
            if action=="transfer" and owner not in (*SCOPES,"POOL"):raise ValueError("Invalid lawyer")
            a["epoch"]+=1
            if action=="revoke":a["active"]=False
            elif action=="activate":a["active"]=True
            if action=="transfer":
                a["owner"]=owner
                # A lawyer-scoped learned skill never follows the Agent to
                # another lawyer and does not reappear on A->B->A transfer.
                a["skill_ids"]=[sid for sid in a.get("skill_ids",[])
                    if not self.meta["skills"].get(sid,{}).get("scope_owner")
                    or self.meta["skills"][sid]["scope_owner"]==owner]
            # Prior run authority cannot follow the new owner.
            for m in self.meta["tasks"].values():
                if m["agent"]==aid and not m.get("revoked"):
                    m["revoked"]=True;m["epoch"]=a["epoch"]
                    self.runtime.replace_assignment(self.assignment(m))
            if hasattr(self,"desk"):self.desk.cancel_stale(aid)
            self.save()
            self.refresh()
            return a
    def dispatch(self,d):
        with self.lock:
            candidates=self.route(d.owner,d.domain,self.refresh())
            chosen=next((a for a in candidates if a["eligible"] and (not d.agent or a["id"]==d.agent)),None)
            if not chosen:raise ValueError("No authorized and available agent")
            if d.model and d.model.startswith("dahl:"):
                if not d.synthetic_confirmed:raise ValueError("Synthetic data confirmation required")
                dahl.validate_model(d.model[5:])
                if not dahl.info()["configured"]:raise ValueError("Dahl is not configured")
            elif d.model and d.model not in {m["name"] for m in tags()}:raise ValueError("Local model unavailable")
            a=self.meta["agents"][chosen["id"]]
            scope=SCOPES[d.owner]
            key=uuid4().hex
            case=self.workflow.read_case(d.owner,scope)
            result=self.workflow.command(d.owner,scope,"create_task",{"depends_on":[],"template":"fixture-memo-v1"},key="c_"+key,etag=f'"v{case["version"]}"')
            tid=result["entity_id"]
            for action in ("assign","ready"):
                result=self.workflow.command(d.owner,scope,action,{},key=action+"_"+key,etag=f'"v{result["version"]}"',task_id=tid)
            m=dict(task_id=tid,run_id=None,agent=a["id"],owner=d.owner,epoch=a["epoch"],domain=d.domain,
                query=d.query,profile=d.profile,as_of=d.as_of,model=d.model,units=1,routing=candidates,output=None,created=time.time())
            self.meta["tasks"][tid]=m
            self.save()
            self.runtime.replace_assignment(self.assignment(m))
            rid=self.runtime.admit(d.owner,scope,tid,key="r_"+key,seconds=60)
            m["run_id"]=rid
            self.save()
            return dict(task_id=tid,run_id=rid,agent=chosen)
    def cancel(self,rid):
        with self.lock:
            m=next((x for x in self.meta["tasks"].values() if x.get("run_id")==rid),None)
            if not m:raise ValueError("Run not found")
            self.runtime.cancel(m["owner"],rid)
            return dict(status="cancel requested")
    def work(self,mode="complete"):
        with self.lock:
            lease=self.runtime.claim("local_worker")
            if lease is None:return dict(status="NO_CLAIM")
            m=next((x for x in self.meta["tasks"].values() if x.get("run_id")==lease.run_id),None)
            if m is None:
                self.runtime.fail(lease)
                return dict(status="MISSING_TASK_BINDING")
            if mode in ("retry","fail"):
                self.runtime.fail(lease,retryable=mode=="retry")
                return dict(status="RETRY_REQUESTED" if mode=="retry" else "FAILED",run_id=lease.run_id)
            if mode=="checkpoint":
                cp=self.runtime.commit_fixture_effect(lease)
                return dict(status="CHECKPOINT_SAVED_LEASE_WILL_EXPIRE",run_id=lease.run_id,checkpoint=cp)
            payload=deepcopy(m)
            skills=[s["content"] for s in self.meta["skills"].values() if s.get("fixture") and s["approved"] and s["domain"]==m["domain"]]
        pulse=threading.Event()
        def heartbeat():
            while not pulse.wait(1):
                try:self.runtime.heartbeat(lease)
                except Exception:return
        thread=threading.Thread(target=heartbeat,daemon=True)
        thread.start()
        try:
            evidence=retrieve(payload["query"],payload["domain"],payload["as_of"],payload["profile"])
            result=dict(evidence=evidence,draft="Fixture review only; no legal opinion",model_receipt=None,
                skills_applied=len(skills),review_required=True,action_allowed=False)
            if payload["model"] and payload["model"].startswith("dahl:"):
                # The cloud demo never includes local case memory or approved skill text.
                prompt="Synthetic workforce test only. Produce a short checklist, not legal advice.\n"+payload["query"]+"\n"
                prompt+="\n".join(d["id"]+": "+d["text"] for d in evidence["hits"]) or "No sample evidence."
                result["skills_applied"]=0
                with self.model_lock:
                    result["model_receipt"]=dahl.infer_dahl(payload["model"][5:],prompt)
            elif payload["model"] and evidence["hits"]:
                prompt="Synthetic document experiment; no legal advice. Summarize the supplied fictional records in Vietnamese.\n"
                prompt+="\n".join(skills)[:250]+"\n"+payload["query"]+"\n"+"\n".join(d["id"]+": "+d["text"] for d in evidence["hits"])
                with self.model_lock:
                    result["model_receipt"]=infer(payload["model"],prompt)
            with self.lock:
                self.runtime.heartbeat(lease)
                cp=self.runtime.commit_fixture_effect(lease)
                self.runtime.succeed(lease)
                m["output"]=result
                m["checkpoint"]=cp
                self.save()
                return dict(status="SUCCEEDED_FIXTURE",run_id=lease.run_id)
        except Exception as exc:
            with self.lock:
                try:self.runtime.fail(lease,retryable=False)
                except (Conflict,Denied):pass
                m["error"]=str(exc) if isinstance(exc,dahl.DahlUnavailable) else "Execution interrupted or authority expired; no output released"
                self.save()
                self.refresh()
            return dict(status="FAILED_OR_FENCED",run_id=lease.run_id)
        finally:
            pulse.set()
            thread.join(timeout=2)
    def worker(self):
        while not self.stop.wait(.6):
            try:
                if self.desk.tick():continue
                if self.management.private.tick():continue
                if self.management.collaboration.tick():continue
                if self.b03.tick():continue
                if self.semantic.tick():continue
            except Exception as exc:
                import logging,traceback
                try:
                    local_audit.write("system","WORKER_EXCEPTION",{
                        "error_type":type(exc).__name__,
                        "frames":[{"file":Path(f.filename).name,"line":f.lineno,"function":f.name}
                                  for f in traceback.extract_tb(exc.__traceback__)[-12:]]},
                        actor="system:worker",source="runtime")
                except Exception:
                    pass
                logging.getLogger(__name__).error('Case desk worker failed; inspect audit')
            if self.auto:
                try:self.work()
                except Exception:pass
    def skill(self,domain,content):
        with self.lock:
            sid=uuid4().hex
            self.meta["skills"][sid]=dict(id=sid,domain=domain,content=content,sha256=hashlib.sha256(content.encode()).hexdigest(),approved=False,revision=1,fixture=True)
            self.save()
            return self.meta["skills"][sid]
    def approve_skill(self,sid,digest):
        with self.lock:
            s=self.meta["skills"].get(sid)
            if not s or not s.get("fixture") or s["sha256"]!=digest:raise ValueError("Stale or non-fixture approval")
            s["approved"]=True
            s["approved_at"]=time.time()
            self.save()
            return s
    def model_run(self,model,prompt):
        with self.model_lock:r=infer(model,prompt)
        with self.lock:
            self.meta["model_runs"].append(r)
            self.save()
        return r
    def close(self):
        self.stop.set()
        self.thread.join(timeout=2)
        self.guard.close()

Domain=Literal["labor","insurance","contract","review"]
Owner=Literal["A","B","C"]
Profile=Literal["bm25","bm25-fold","tfidf","rrf-lexical","exact"]
class AgentIn(BaseModel):
    name:str=Field(min_length=1,max_length=60)
    domain:Domain
    owner:Owner
class ChangeIn(BaseModel):
    action:Literal["transfer","revoke","activate"]
    owner:Owner|None=None
class SearchIn(BaseModel):
    query:str=Field(min_length=1,max_length=500)
    domain:Literal["all","labor","insurance","contract","review"]="all"
    profile:Profile="bm25"
    as_of:date=date(2026,11,30)
    k:int=Field(default=5,ge=1,le=10)
class DispatchIn(BaseModel):
    query:str=Field(min_length=1,max_length=500)
    owner:Owner
    domain:Domain
    agent:str|None=None
    profile:Profile="bm25"
    as_of:str="2026-11-30"
    model:str|None=None
    synthetic_confirmed:bool=False
class WorkIn(BaseModel):
    mode:Literal["complete","retry","checkpoint","fail"]="complete"
class AutoIn(BaseModel):
    enabled:bool
class SkillIn(BaseModel):
    domain:Domain
    content:str=Field(min_length=1,max_length=700)
class ApproveIn(BaseModel):
    sha256:str
class ModelIn(BaseModel):
    model:str
    prompt:str=Field(min_length=1,max_length=700)
class FeedbackIn(BaseModel):
    feature:str=Field(max_length=80)
    verdict:Literal["keep","fix","remove"]
    note:str=Field(default="",max_length=1000)

@asynccontextmanager
async def lifespan(app):
    app.state.lab=Lab()
    yield
    app.state.lab.close()

app=FastAPI(title="LawVN Local P0 + B01 Preview",lifespan=lifespan)
@app.middleware("http")
async def local_only(request:Request,call_next):
    if request.client.host not in {"127.0.0.1","::1"} or request.headers.get("host") not in {"127.0.0.1:8765","localhost:8765"}:
        return JSONResponse({"detail":"Local operator only"},403)
    if request.method not in {"GET","HEAD","OPTIONS"}:
        origin=request.headers.get("origin")
        if request.headers.get("x-lawvn-lab")!="1" or (origin and origin not in {"http://127.0.0.1:8765","http://localhost:8765"}):
            return JSONResponse({"detail":"Local same-origin command required"},403)
    if request.url.path!="/api/health" and getattr(getattr(app.state,"lab",None),"audit_fault",False):
        return JSONResponse({"detail":"Audit transaction failed; runtime blocked until recovery"},503)
    resp=await local_audit.audit_http(request,call_next,app.state.lab.store.connect,"runtime")
    resp.headers["Cache-Control"]="no-store"
    resp.headers["X-Content-Type-Options"]="nosniff"
    return resp

@app.exception_handler(ValueError)
@app.exception_handler(Denied)
@app.exception_handler(Rejected)
@app.exception_handler(Conflict)
async def rejected(request,exc):
    return JSONResponse({"detail":"Command rejected by fixture guard" if isinstance(exc,(Denied,Rejected,Conflict)) else str(exc)},409)
def lab():return app.state.lab
@app.get("/",response_class=HTMLResponse)
def index():return (ROOT/"local_preview.html").read_text(encoding="utf-8")
@app.get("/api/health")
def health():
    with lab().store.connect() as c:
        db=c.execute("SELECT current_database(),current_setting('server_version')").fetchone()
        v=c.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()
        dist=c.execute("SELECT '[1,0,0]'::vector <=> '[1,0,0]'::vector").fetchone()[0]
    return dict(status="audit_blocked" if lab().audit_fault else "ok",database=db[0],postgres=db[1],pgvector=v[0],vector_probe_distance=dist,scope="synthetic local lab",model_provider="Dahl (B01/B02), Ollama (legacy local lab)",audit="BLOCKED" if lab().audit_fault else "APPEND_ONLY")
@app.get("/api/state")
def state():return lab().state()
@app.post("/api/agents")
def agent(d:AgentIn):return dict(id=lab().create_agent(d.name,d.domain,d.owner))
@app.post("/api/agents/{aid}")
def change(aid:str,d:ChangeIn):return lab().change_agent(aid,d.action,d.owner)
@app.get("/api/routing/{owner}/{domain}")
def routing(owner:Owner,domain:Domain):
    with lab().lock:return lab().route(owner,domain,lab().refresh())
@app.post("/api/dispatch")
def dispatch(d:DispatchIn):
    date.fromisoformat(d.as_of)
    return lab().dispatch(d)
@app.post("/api/cancel/{rid}")
def cancel(rid:str):return lab().cancel(rid)
@app.post("/api/work")
def work(d:WorkIn):return lab().work(d.mode)
@app.post("/api/worker")
def auto(d:AutoIn):
    lab().auto=d.enabled
    return dict(enabled=d.enabled)
@app.post("/api/retrieve")
def search(d:SearchIn):return retrieve(d.query,d.domain,d.as_of.isoformat(),d.profile,d.k)
@app.get("/api/benchmark")
def bench():return benchmark()
@app.get("/api/models")
def models():return dict(installed=tags(),neural_embedding="NOT_AVAILABLE",fallback="disabled")
@app.post("/api/infer")
def model(d:ModelIn):
    try:return lab().model_run(d.model,"Synthetic local lab; no legal advice. "+d.prompt)
    except Exception:raise HTTPException(503,"Local inference failed or unavailable; no cloud fallback") from None
@app.post("/api/skills")
def skill(d:SkillIn):return lab().skill(d.domain,d.content)
@app.post("/api/skills/{sid}/approve")
def approve(sid:str,d:ApproveIn):return lab().approve_skill(sid,d.sha256)
@app.post("/api/feedback")
def feedback(d:FeedbackIn):
    with lab().lock:
        lab().meta["feedback"].append(dict(id=uuid4().hex,**d.model_dump(),at=time.time()))
        lab().save()
    return dict(saved=True)
@app.get("/api/security")
def security():
    report=Path(os.environ.get("LAWVN_LAB_TEST_REPORT",""))
    data=None
    if report.is_file():
        try:data=json.loads(report.read_text(encoding="utf-8-sig"))
        except (ValueError,OSError):pass
    return dict(release_gate="BLOCKED",corpus="NOT_ADMITTED",fixture_only=True,
        known_limits=["No production authentication","No independent legal GOLD","Single runtime process","No cloud fallback","No automatic publication","R01 admission still HOLD"],
        regressions=data)


from app.legal_b.local_workforce import register_workforce
register_workforce(app)

from app.legal_b.local_case_desk import register_desk
register_desk(app)

from app.legal_b.local_management import register_management
register_management(app)

from app.legal_b.local_b03 import register_b03
register_b03(app)
