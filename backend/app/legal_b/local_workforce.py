"""V5.5 workforce control plane using the existing Lab registry and A02 runtime."""
from __future__ import annotations
from copy import deepcopy
from typing import Literal
from uuid import uuid4
import hashlib
import json
import time

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field, ConfigDict, ValidationError
from app.legal_b import local_dahl as dahl
from app.gateway.pii import mask

Owner=Literal["POOL","A","B","C"]
Domain=Literal["labor","insurance","contract","review"]
Action=Literal["create","transfer","revoke","activate","none"]

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid")

class Create(Strict):
    name:str=Field(min_length=1,max_length=60)
    domain:Domain
    owner:Owner="POOL"
    model:str=dahl.DEFAULT

class Change(Strict):
    action:Literal["transfer","revoke","activate"]
    owner:Owner|None=None
    expected_epoch:int=Field(ge=1)

class MasterRequest(Strict):
    instruction:str=Field(min_length=1,max_length=1000)
    model:str=dahl.DEFAULT
    synthetic_confirmed:bool=False

class ProposedAction(Strict):
    action:Action
    bot_id:str|None=None
    name:str|None=Field(default=None,max_length=60)
    domain:Domain|None=None
    owner:Owner|None=None
    reason:str=Field(default="",max_length=800)

class ProposalSet(Strict):
    summary:str=Field(max_length=1000)
    actions:list[ProposedAction]=Field(max_length=5)

class Approval(Strict):
    sha256:str=Field(min_length=64,max_length=64)

class Job(Strict):
    bot_id:str
    query:str=Field(min_length=1,max_length=500)
    synthetic_confirmed:bool=False
    use_dahl:bool=True

def actor(req, roles):
    a=req.headers.get("x-lawvn-demo-account","")
    if a=="admin" and "admin" in roles:return a
    if a in {"lawyer-a","lawyer-b","lawyer-c"} and "lawyer" in roles:return a[-1].upper()
    raise HTTPException(403,"Tài khoản demo không có quyền với chức năng này.")

def digest(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def register_workforce(app):
    def lab():return app.state.lab
    def props(l):return l.meta.setdefault("master_proposals",{})
    def events(l):return l.meta.setdefault("workforce_events",[])
    def audit(l,kind,bot,**extra):
        events(l).append(dict(id=uuid4().hex,at=time.time(),kind=kind,bot_id=bot,**extra))
        l.meta["workforce_events"]=events(l)[-300:]
    def add(l,d,aid=None):
        dahl.validate_model(d.model)
        if not d.name.strip():raise ValueError("Tên bot trống")
        aid=aid or uuid4().hex[:12]
        if aid in l.meta["agents"]:raise ValueError("Bot ID already used")
        l.meta["agents"][aid]=dict(id=aid,name=d.name.strip(),domain=d.domain,owner=d.owner,
            epoch=1,active=True,budget=10,capacity=2,model_profile=d.model)
        audit(l,"BOT_CREATED",aid,owner=d.owner)
        return l.meta["agents"][aid]
    def change(l,aid,d):
        a=l.meta["agents"].get(aid)
        if not a or a["epoch"]!=d.expected_epoch:raise ValueError("Bot đã thay đổi. Hãy làm mới trước khi xác nhận.")
        if d.action=="transfer" and d.owner is None:raise ValueError("Thiếu nơi phân công")
        prev=a["owner"]
        out=l.change_agent(aid,d.action,d.owner)
        audit(l,d.action.upper(),aid,previous_owner=prev,owner=out["owner"],epoch=out["epoch"])
        return out

    @app.get("/api/workforce/state")
    def state(req:Request):
        who=actor(req,{"admin","lawyer"})
        l=lab()
        with l.lock:
            data=l.state()
            bots=[dict(a,model_profile=a.get("model_profile") or dahl.DEFAULT) for a in data["agents"]
                  if (who=="admin" or a["owner"]==who) and a.get("number") is not None]
            tasks=[deepcopy(t) for t in data["tasks"] if (who=="admin" or t["owner"]==who) and t["agent"] in {b["id"] for b in bots}]
            if who!="admin":
                for t in tasks:t.pop("routing",None)
            return {"actor":who,"bots":bots,"tasks":tasks,"provider":dahl.info(),
                "proposals":list(props(l).values())[-30:] if who=="admin" else [],
                "audit":[], # Central history is available only in the Coder audit API.
                "worker_auto":data["worker_auto"],"mode":"DEMO_NOT_SSO"}

    @app.post("/api/workforce/bots")
    def create(d:Create,req:Request):
        actor(req,{"admin"})
        l=lab()
        with l.lock:
            a=add(l,d)
            l.save()
            return deepcopy(a)

    @app.post("/api/workforce/bots/{aid}/change")
    def mutate(aid:str,d:Change,req:Request):
        actor(req,{"admin"})
        l=lab()
        with l.lock:
            a=change(l,aid,d)
            l.save()
            return deepcopy(a)

    @app.post("/api/workforce/master")
    def master(d:MasterRequest,req:Request):
        actor(req,{"admin"})
        if not d.synthetic_confirmed:raise ValueError("Chỉ gửi yêu cầu điều phối hư cấu đến Dahl sau khi xác nhận.")
        l=lab()
        with l.lock:bots=deepcopy(l.state()["agents"])
        by_id={b["id"]:b for b in bots}
        roster=[{k:b[k] for k in ("id","name","domain","owner","epoch","active","active_runs","capacity")} for b in bots]
        system="""You are LawVN's workforce planning assistant for synthetic data.
Propose management actions, never execute. Reply ONLY JSON object:
{"summary":"Vietnamese explanation","actions":[{"action":"create|transfer|revoke|activate|none","bot_id":null,"name":null,"domain":null,"owner":null,"reason":"short Vietnamese reason"}]}.
Use only supplied bot_id for transfer/revoke/activate. Create requires name, domain and owner.
Domains: labor, insurance, contract, review. Owners: POOL, A, B, C. Maximum 5 actions.
Use none for unclear or unsupported requests. Never make legal claims or change permissions."""
        receipt=dahl.call_dahl(d.model,[{"role":"system","content":system},
           {"role":"user","content":"ROSTER: "+json.dumps(roster,ensure_ascii=False)+"\nREQUEST: "+mask(d.instruction).text}],
           json_mode=True,max_tokens=1600)
        try:
            raw=receipt["output"].strip()
            fence=chr(96)*3
            if raw.startswith(fence):raw=raw.split("\n",1)[-1].rsplit(fence,1)[0].strip()
            plan=ProposalSet.model_validate_json(raw)
        except (ValueError,ValidationError):
            raise ValueError("Dahl trả lời nhưng JSON proposal không đạt schema. Không có thay đổi nào được thực hiện.") from None
        prepared=[]
        for p in plan.actions:
            if p.action=="none":continue
            if p.action=="create":
                if not p.name or not p.domain or not p.owner or p.bot_id is not None:raise ValueError("Proposal tạo Bot thiếu trường hoặc có ID không hợp lệ.")
                epoch=None
            else:
                if p.bot_id not in by_id:raise ValueError("Master đề xuất Bot không tồn tại.")
                if p.action=="transfer" and p.owner is None:raise ValueError("Proposal chưa có luật sư nhận.")
                epoch=by_id[p.bot_id]["epoch"]
            payload={"action":p.model_dump(),"expected_epoch":epoch,"model":d.model}
            prepared.append(dict(id=uuid4().hex,payload=payload,sha256=digest(payload),
                status="PENDING",created_at=time.time(),expires_at=time.time()+600))
        safe_receipt={k:v for k,v in receipt.items() if k!="output"}
        with l.lock:
            for p in prepared:props(l)[p["id"]]=p
            audit(l,"MASTER_PROPOSED",None,count=len(prepared),model=d.model,receipt=safe_receipt)
            l.save()
        return {"summary":plan.summary,"proposals":prepared,"receipt":safe_receipt,"mutation_applied":False}

    @app.post("/api/workforce/master/{pid}/apply")
    def apply(pid:str,d:Approval,req:Request):
        actor(req,{"admin"})
        l=lab()
        with l.lock:
            p=props(l).get(pid)
            if not p or p["sha256"]!=d.sha256 or digest(p["payload"])!=d.sha256:raise ValueError("Proposal không tồn tại hoặc hash sai.")
            if p["status"]=="APPLIED":return {"status":"APPLIED","bot_id":p["result_bot_id"],"replayed":True}
            if p["status"]!="PENDING" or p["expires_at"]<time.time():raise ValueError("Proposal hết hạn hoặc đã bị từ chối.")
            x=p["payload"];a=ProposedAction.model_validate(x["action"])
            if a.action=="create":
                bot=add(l,Create(name=a.name,domain=a.domain,owner=a.owner,model=x["model"]),aid="m_"+pid[:12])
            elif a.action in {"transfer","revoke","activate"}:
                bot=change(l,a.bot_id,Change(action=a.action,owner=a.owner,expected_epoch=x["expected_epoch"]))
            else:raise ValueError("No executable action")
            p["status"]="APPLIED";p["result_bot_id"]=bot["id"];p["applied_at"]=time.time()
            audit(l,"MASTER_APPROVED",bot["id"],proposal_id=pid)
            l.save()
            return {"status":"APPLIED","bot_id":bot["id"],"replayed":False}

    @app.post("/api/workforce/master/{pid}/reject")
    def reject(pid:str,d:Approval,req:Request):
        actor(req,{"admin"})
        l=lab()
        with l.lock:
            p=props(l).get(pid)
            if not p or p["sha256"]!=d.sha256 or p["status"]!="PENDING":raise ValueError("Không thể từ chối proposal này.")
            p["status"]="REJECTED";l.save()
            return {"status":"REJECTED"}

    @app.post("/api/workforce/tasks")
    def job(d:Job,req:Request):
        who=actor(req,{"lawyer"})
        if d.use_dahl and not d.synthetic_confirmed:raise ValueError("Cần xác nhận dữ liệu thử nghiệm trước khi gọi Dahl.")
        from app.legal_b.local_preview import DispatchIn
        l=lab()
        with l.lock:
            a=l.meta["agents"].get(d.bot_id)
            if not a or a["owner"]!=who or not a["active"]:raise HTTPException(403,"Bot chưa được phân công cho luật sư này.")
            model="dahl:"+a.get("model_profile",dahl.DEFAULT) if d.use_dahl else None
            result=l.dispatch(DispatchIn(query=mask(d.query).text if d.use_dahl else d.query,
                 owner=who,domain=a["domain"],agent=a["id"],model=model,synthetic_confirmed=d.synthetic_confirmed))
            l.auto=True
            return result

    @app.post("/api/workforce/tasks/{rid}/cancel")
    def cancel(rid:str,req:Request):
        who=actor(req,{"lawyer"})
        l=lab()
        with l.lock:
            if not any(t["run_id"]==rid and t["owner"]==who for t in l.meta["tasks"].values()):raise HTTPException(403,"Run không thuộc luật sư này.")
            return l.cancel(rid)
