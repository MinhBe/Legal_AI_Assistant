"""Integrate B03 with the existing LawVN Lab/Desk/Management seams."""
from pathlib import Path
import ast,time,shutil

root=Path("backend/app/legal_b")
backup=Path(r"E:\LawVN-Lab\backups")/("v55-b03-before-"+time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True,exist_ok=False)
changes={}
def load(name):
    p=root/name;shutil.copy2(p,backup/name);return p.read_text(encoding="utf-8")
def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError("Unexpected seam: "+a[:180]+" count="+str(s.count(a)))
    return s.replace(a,b,1)

s=load("local_preview.py")
s=one(s,"        self.management=Management(self)\n        self.thread=",
'''        self.management=Management(self)
        from app.legal_b.local_b03 import B03
        self.b03=B03(self)
        self.thread=''')
s=one(s,'''            if not a:raise ValueError("Agent not found")
            if action=="transfer"''',
'''            if not a or a.get("deleted"):raise ValueError("Agent not found or deleted")
            if action=="transfer"''')
s=one(s,'''            if action=="transfer":a["owner"]=owner
            # Prior run authority''',
'''            if action=="transfer":
                a["owner"]=owner
                # A lawyer-scoped learned skill never follows the Agent to
                # another lawyer and does not reappear on A->B->A transfer.
                a["skill_ids"]=[sid for sid in a.get("skill_ids",[])
                    if not self.meta["skills"].get(sid,{}).get("scope_owner")
                    or self.meta["skills"][sid]["scope_owner"]==owner]
            # Prior run authority''')
s=one(s,"                if self.management.private.tick():continue",
          "                if self.management.private.tick():continue\n                if self.b03.tick():continue")
s+="\nfrom app.legal_b.local_b03 import register_b03\nregister_b03(app)\n"
changes["local_preview.py"]=s

s=load("local_management.py")
s=one(s,'''    reply: str = Field(min_length=1, max_length=12000)''',
'''    reply: str = Field(min_length=1, max_length=12000)
    reason: str = Field(default="", max_length=1200)''')
s=one(s,'''        return [deepcopy(catalog[sid]) for sid in a.get("skill_ids", [])
                if sid in catalog and catalog[sid].get("approved")
                and not catalog[sid].get("fixture")]''',
'''        return [{k: deepcopy(v) for k,v in catalog[sid].items()
                 if k not in {"version_history","source"}} for sid in a.get("skill_ids", [])
                if sid in catalog and catalog[sid].get("approved")
                and catalog[sid].get("status","APPROVED")=="APPROVED"
                and not catalog[sid].get("fixture")
                and not a.get("deleted")
                and catalog[sid].get("scope_owner") in {None,a["owner"]}]''')
s=one(s,'''        if not a:
            raise HTTPException(404, "Không tìm thấy Agent")''',
'''        if not a or a.get("deleted"):
            raise HTTPException(404, "Không tìm thấy Agent hoặc đã xóa")''')
s=one(s,'''                "fixture": False, "kind": "PROMPT_INSTRUCTION",
            }''',
'''                "fixture": False, "kind": "PROMPT_INSTRUCTION", "status": "APPROVED",
                "origin": "ADMIN_INLINE", "version_history": [], "scope_owner": None,
            }''')
s=one(s,'''            if not s or not s.get("approved") or s.get("fixture"):
                raise ValueError("Kỹ năng chưa được duyệt")
            ids = a["skill_ids"]''',
'''            if not s or s.get("fixture"):
                raise ValueError("Không tìm thấy kỹ năng")
            if d.enabled and (not s.get("approved") or s.get("status","APPROVED")!="APPROVED"):
                raise ValueError("Kỹ năng chưa được duyệt")
            if d.enabled and s.get("scope_owner") not in {None,a["owner"]}:
                raise ValueError("Kỹ năng chỉ được cấp trong phạm vi luật sư đã học")
            ids = a["skill_ids"]''')
s=one(s,'''            for a in agents:
                if who != "admin" and a["owner"] != owner:''',
'''            for a in agents:
                if a.get("deleted"):
                    continue
                if who != "admin" and a["owner"] != owner:''')
s=one(s,'''                    "categories": CATEGORIES, "catalog": [deepcopy(s) for s in self.l.meta["skills"].values()
                    if s.get("approved") and not s.get("fixture") and (who == "admin" or any(s["id"] in b.get("skill_ids", []) for b in rows))],''',
'''                    "categories": CATEGORIES, "catalog": [{k:deepcopy(v) for k,v in s.items() if k not in {"version_history","source"}} for s in self.l.meta["skills"].values()
                    if s.get("approved") and not s.get("fixture") and s.get("status","APPROVED")=="APPROVED"
                    and (who == "admin" or any(s["id"] in {x["id"] for x in b["skills"]} for b in rows))],''')
s=one(s,'''                if a["owner"] != c["lawyer"] or not a["active"] or self.desk.busy''',
'''                if a.get("deleted") or a["owner"] != c["lawyer"] or not a["active"] or self.desk.busy''')
s=one(s,'''                             "version": old.get("version", 1)+1, "edited_by": who,
                             "source_status": "NOT_VERIFIED", "audience": "CUSTOMER"}''',
'''                             "version": old.get("version", 1)+1, "edited_by": who,
                             "edited_at": time.time(), "edit_reason": mask(d.reason.strip()).text,
                             "source_status": "NOT_VERIFIED", "audience": "CUSTOMER"}''')
s=one(s,'''self.desk.custom(c, "lawvn.reply.edited", {"version": r["artifact"]["version"], "sha256": r["approval_hash"]})''',
'''self.desk.custom(c, "lawvn.reply.edited", {"version": r["artifact"]["version"], "sha256": r["approval_hash"],"editor":who,"reason":r["artifact"]["edit_reason"]})''')
changes["local_management.py"]=s

s=load("local_case_desk.py")
s=one(s,'''        out["suggestions"]=self.context_actions(c,a)
        return out''',
'''        out["suggestions"]=self.context_actions(c,a)
        if hasattr(self.l,"b03"):
            out["learning"]=self.l.b03.case_summary(c)
        return out''')
s=one(s,'''                self.custom(c,"lawvn.demo.delivered",{"delivery_id":c["delivery"]["id"]})
            else:''',
'''                self.custom(c,"lawvn.demo.delivered",{"delivery_id":c["delivery"]["id"]})
                # Same authoritative snapshot transaction as publication:
                # one learning job per immutable delivery.
                if hasattr(self.l,"b03"):
                    self.l.b03.enqueue(c)
            else:''')
changes["local_case_desk.py"]=s

s=load("local_audit.py")
s=one(s,'''    "model_runs": "model_run", "feedback": "feedback",
}''',
'''    "model_runs": "model_run", "feedback": "feedback", "b03_learning": "learning_job",
}''')
s=one(s,'''        if before.get("active") and not after.get("active"):
            return "AGENT_REVOKED"''',
'''        if after.get("deleted") and not before.get("deleted"):
            return "AGENT_DELETED"
        if before.get("active") and not after.get("active"):
            return "AGENT_REVOKED"''')
s=one(s,'''        case_id=sid if kind=="case" else None
        run_id=(item.get("run") or {}).get("id") if kind=="case" else item.get("run_id")
        record(db,"state",''',
'''        case_id=sid if kind=="case" else item.get("case_id") if kind=="learning_job" else None
        run_id=(item.get("run") or {}).get("id") if kind=="case" else item.get("run_id")
        record(db,"state",''')
s=one(s,'''    m=re.search(r"/(?:agents|bots)/([a-zA-Z0-9_-]+)",path)''',
'''    m=re.search(r"/api/b03/(skills|learning)/([a-zA-Z0-9_-]+)",path)
    if m:
        return {"subject_type":"skill" if m[1]=="skills" else "learning_job","subject_id":m[2]}
    m=re.search(r"/(?:agents|bots)/([a-zA-Z0-9_-]+)",path)''')
changes["local_audit.py"]=s

s=load("local_v55.py")
s=one(s,'''        "rolePages.dev.unshift({id:'dev_audit',i:'list',vi:'Nhật ký hệ thống',en:'Audit history',zh:'Audit history'});"''',
'''        "rolePages.admin.splice(3,0,{id:'admin_skills',i:'layers',vi:'Quản lý Skill',en:'Skills',zh:'Skills'});"
        "rolePages.dev.unshift({id:'dev_audit',i:'list',vi:'Nhật ký hệ thống',en:'Audit history',zh:'Audit history'},{id:'dev_skills',i:'layers',vi:'Quản lý Skill',en:'Skills',zh:'Skills'});"''')
s=one(s,'''        +"\\n"+(Path(__file__).with_name("local_v55_audit.js")).read_text(encoding="utf-8")
        +"\\nfunction renderWorkspace''',
'''        +"\\n"+(Path(__file__).with_name("local_v55_audit.js")).read_text(encoding="utf-8")
        +"\\n"+(Path(__file__).with_name("local_v55_b03.js")).read_text(encoding="utf-8")
        +"\\nfunction renderWorkspace''')
s=one(s,'''        +"if(currentPage==='dev_audit'){p.classList.remove('workflow-host');auditRender(p);return;}"''',
'''        +"if(['admin_skills','dev_skills'].includes(currentPage)){p.classList.remove('workflow-host');skillRender(p);return;}"
        +"if(currentPage==='dev_audit'){p.classList.remove('workflow-host');auditRender(p);return;}"''')
s=one(s,"mgStop();auditStop();currentPage=id;","mgStop();auditStop();skillStop();currentPage=id;")
s+='''
@app.api_route("/api/b03/{rest:path}",methods=["GET","POST"])
async def b03_proxy(rest:str,req:Request):
    who=actor(req,{"admin","dev"})
    get_ok=req.method=="GET" and (rest=="state" or re.fullmatch(r"learning/[a-f0-9]{32}",rest))
    post_ok=req.method=="POST" and (rest=="skills" or re.fullmatch(
        r"skills/[A-Za-z0-9_-]+/(?:revise|approve|archive)|agents/[A-Za-z0-9_-]+/delete|learning/[a-f0-9]{32}/(?:run|draft)",rest))
    if not (get_ok or post_ok):raise HTTPException(404,"Unknown B03 route")
    if post_ok and who!="admin":raise HTTPException(403,"Chỉ Admin được thay đổi Skill và Agent")
    if req.method=="GET" and rest.startswith("learning/") and who!="dev":
        raise HTTPException(403,"Chỉ Coder xem dữ liệu học chi tiết")
    body=await req.body()
    if len(body)>32768:raise HTTPException(413,"B03 request too large")
    try:
        async with httpx.AsyncClient(trust_env=False,timeout=20) as c:
            r=await c.request(req.method,"http://127.0.0.1:8765/api/b03/"+rest,
                headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who,"Content-Type":"application/json",**local_audit.forwarded()},
                content=body)
        return Response(r.content,status_code=r.status_code,media_type="application/json")
    except httpx.HTTPError:
        raise HTTPException(503,"Runtime B03 chưa sẵn sàng") from None
'''
changes["local_v55.py"]=s

s=load("local_b03.py")
s=one(s,'''return dict(id=sid,name=mask(name.strip()).text,domain=category,content=mask(content.strip()).text,
                sha256=digest(mask(content.strip()).text),''',
'''return dict(id=sid,name=au.safe(name.strip()),domain=category,content=au.safe(content.strip()),
                sha256=digest(au.safe(content.strip())),''')
s=one(s,'''            s.update(name=mask(d.name.strip()).text,domain=d.category,content=mask(d.content.strip()).text,''',
'''            s.update(name=au.safe(d.name.strip()),domain=d.category,content=au.safe(d.content.strip()),''')
s=one(s,'''        if status in {"FAILED","UNKNOWN"}:flags.append("PROVIDER_ERROR")''',
'''        code=(r.get("diagnostic") or {}).get("code","")
        if status=="UNKNOWN" or status=="FAILED" and code not in {"PLAN_REJECTED","CUSTOMER_DRAFT_REJECTED"}:
            flags.append("PROVIDER_ERROR")''')
s=one(s,'''            if s.get("status") in {"FAILED","UNKNOWN"}:flags.append("PROVIDER_ERROR")
            code=(s.get("diagnostic") or {}).get("code")''',
'''            code=(s.get("diagnostic") or {}).get("code","")
            if s.get("status")=="UNKNOWN" or s.get("status")=="FAILED" and code not in {"PLAN_REJECTED","CUSTOMER_DRAFT_REJECTED"}:
                flags.append("PROVIDER_ERROR")''')
changes["local_b03.py"]=s

for name,s in changes.items():ast.parse(s)
for name,s in changes.items():(root/name).write_text(s,encoding="utf-8")
print("B03_BACKEND_INTEGRATED",backup,list(changes))
