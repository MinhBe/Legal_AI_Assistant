"""Install audit into the existing local backend; no production changes."""
from pathlib import Path
import ast
import shutil
import time

base=Path("backend/app/legal_b")
backup=Path(r"E:\LawVN-Lab\backups")/("v55-audit-before-"+time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True,exist_ok=False)
changes={}

def load(name):
    p=base/name
    shutil.copy2(p,backup/name)
    return p.read_text(encoding="utf-8")

def one(s,a,b):
    if s.count(a)!=1:
        raise RuntimeError("Unexpected seam: "+a[:160]+" count="+str(s.count(a)))
    return s.replace(a,b,1)

s=load("local_preview_engine.py")
s=one(s,"from app.rag.bm25 import _Bm25","from app.rag.bm25 import _Bm25\nfrom app.legal_b import local_audit")
s=one(s,'            c.execute("CREATE TABLE IF NOT EXISTS local_lab_snapshots (partition text PRIMARY KEY, payload jsonb)")',
'''            c.execute("CREATE TABLE IF NOT EXISTS local_lab_snapshots (partition text PRIMARY KEY, payload jsonb)")
            local_audit.ensure_schema(c)''')
s=one(s,'''            if changed:
                c.execute("UPDATE local_lab_snapshots SET payload=%s WHERE partition=%s",(Jsonb(row),partition))''',
'''            if changed:
                # Both changes are committed together or rolled back together.
                local_audit.journal_snapshot(c,partition,old,row)
                c.execute("UPDATE local_lab_snapshots SET payload=%s WHERE partition=%s",(Jsonb(row),partition))''')
changes["local_preview_engine.py"]=s

s=load("local_preview.py")
s=one(s,"from app.legal_b import local_dahl as dahl","from app.legal_b import local_dahl as dahl, local_audit")
s=one(s,'''        self.lock=threading.RLock()
        self.model_lock=threading.Lock()''',
'''        local_audit.bind(self.store.connect)
        with self.store.connect() as db:
            local_audit.backfill(db)
        self.audit_fault=False
        self.lock=threading.RLock()
        self.model_lock=threading.Lock()''')
s=one(s,'''    def save(self):
        self.store.transact("local_preview_meta",lambda old:(self.meta,None,True))''',
'''    def save(self):
        if self.audit_fault:
            raise RuntimeError("Audit transaction failed; restart required")
        try:
            self.store.transact("local_preview_meta",lambda old:(self.meta,None,True))
        except Exception:
            # Do not accept more mutations from dirty in-memory state after
            # a failed transaction. Recovery reloads authoritative DB state.
            self.audit_fault=True
            self.stop.set()
            raise''')
s=one(s,'''            except Exception:
                import logging
                logging.getLogger(__name__).error('Case desk worker failed; inspect state')''',
'''            except Exception as exc:
                import logging,traceback
                try:
                    local_audit.write("system","WORKER_EXCEPTION",{
                        "error_type":type(exc).__name__,
                        "frames":[{"file":Path(f.filename).name,"line":f.lineno,"function":f.name}
                                  for f in traceback.extract_tb(exc.__traceback__)[-12:]]},
                        actor="system:worker",source="runtime")
                except Exception:
                    pass
                logging.getLogger(__name__).error('Case desk worker failed; inspect audit')''')
s=one(s,'''    resp=await call_next(request)
    resp.headers["Cache-Control"]="no-store"''',
'''    if request.url.path!="/api/health" and getattr(getattr(app.state,"lab",None),"audit_fault",False):
        return JSONResponse({"detail":"Audit transaction failed; runtime blocked until recovery"},503)
    resp=await local_audit.audit_http(request,call_next,app.state.lab.store.connect,"runtime")
    resp.headers["Cache-Control"]="no-store"''')
s=one(s,'return dict(status="ok",database=db[0],postgres=db[1],pgvector=v[0],vector_probe_distance=dist,scope="synthetic local lab",model_provider="Dahl (B01/B02), Ollama (legacy local lab)")',
'''return dict(status="audit_blocked" if lab().audit_fault else "ok",database=db[0],postgres=db[1],pgvector=v[0],vector_probe_distance=dist,scope="synthetic local lab",model_provider="Dahl (B01/B02), Ollama (legacy local lab)",audit="BLOCKED" if lab().audit_fault else "APPEND_ONLY")''')
changes["local_preview.py"]=s

s=load("local_dahl.py")
s=one(s,"from app.gateway.pii import mask","from app.gateway.pii import mask\nfrom app.legal_b.local_audit import observe_dahl")
s=one(s,"def call_dahl(model, messages, *, json_mode=False, max_tokens=768):","@observe_dahl\ndef call_dahl(model, messages, *, json_mode=False, max_tokens=768):")
changes["local_dahl.py"]=s

s=load("local_case_desk.py")
s=one(s,"from app.legal_b import local_dahl as dahl","from app.legal_b import local_dahl as dahl, local_audit")
s=one(s,'''                receipt=dahl.call_dahl(model,messages,json_mode=planning or drafting,max_tokens=8192)''',
'''                with local_audit.scope(actor=step["agent"],case_id=cid,run_id=rid,step_id=sid,
                                       request_id=r.get("request_id")):
                    receipt=dahl.call_dahl(model,messages,json_mode=planning or drafting,max_tokens=8192)''')
# Capture the immutable claimed step and completion under the same business
# transaction, with explicit scope rather than a guessed human actor.
s=one(s,'''            # Persist claim and event before provider invocation.
            l.save()''',
'''            # Persist claim and event before provider invocation.
            with local_audit.scope(actor=step["agent"],source="runtime",case_id=c["id"],
                                   run_id=r["id"],step_id=step["id"],request_id=r.get("request_id")):
                l.save()''')
s=one(s,'''                else:r["status"]="QUEUED"
            l.save()
        return True''',
'''                else:r["status"]="QUEUED"
            with local_audit.scope(actor=step["agent"],source="runtime",case_id=cid,
                                   run_id=rid,step_id=sid,request_id=r.get("request_id")):
                l.save()
        return True''')
changes["local_case_desk.py"]=s

s=load("local_assistant_chat.py")
s=one(s,"from app.legal_b import local_dahl as dahl","from app.legal_b import local_dahl as dahl, local_audit")
s=one(s,'''            with l.model_lock:
                rec = dahl.call_dahl(model, messages, max_tokens=8192)''',
'''            with l.model_lock, local_audit.scope(actor=assistant["id"],step_id=turn["id"],
                                                  request_id=turn["request_id"]):
                rec = dahl.call_dahl(model, messages, max_tokens=8192)''')
s=one(s,'''            messages.append({"role": "user", "content": turn["question"]})
            l.save()''',
'''            messages.append({"role": "user", "content": turn["question"]})
            with local_audit.scope(actor=assistant["id"],source="runtime",step_id=turn["id"],request_id=turn["request_id"]):
                l.save()''')
s=one(s,'''            turn["finished"] = time.time()
            l.save()''',
'''            turn["finished"] = time.time()
            with local_audit.scope(actor=assistant["id"],source="runtime",step_id=turn["id"],request_id=turn["request_id"]):
                l.save()''')
changes["local_assistant_chat.py"]=s

s=load("local_management.py")
s=one(s,'        del self.audit_rows[:-500]','        # Legacy projection remains bounded; new PostgreSQL journal retains each appended event.\n        del self.audit_rows[:-500]')
changes["local_management.py"]=s

s=load("local_workforce.py")
s=one(s,'"audit":events(l)[-50:] if who=="admin" else [],','"audit":[], # Central history is available only in the Coder audit API.')
changes["local_workforce.py"]=s

s=load("local_v55.py")
s=one(s,"from typing import Literal","from typing import Literal\nfrom app.legal_b import local_audit")
s=one(s,'''    with conn() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS local_v55_escalations''',
'''    local_audit.bind(conn)
    with conn() as db:
        local_audit.ensure_schema(db)
        db.execute("""CREATE TABLE IF NOT EXISTS local_v55_escalations''')
s=one(s,'''            reviewer text, created_at timestamptz NOT NULL DEFAULT now())""")
    yield''',
'''            reviewer text, created_at timestamptz NOT NULL DEFAULT now())""")
        for row in db.execute("SELECT id,owner,question,thread_id,status,reply,reviewer,created_at FROM local_v55_escalations"):
            payload=dict(zip(("id","owner","question","thread_id","status","reply","reviewer","created_at"),row))
            local_audit.record(db,"history","ESCALATION_IMPORTED",payload,
                               actor="unknown-historical",source="postgres-backfill",
                               subject_type="escalation",subject_id=row[0],historical=True,
                               at=row[7],uid="baseline:escalation:"+row[0])
    yield''')
s=one(s,'''    res=await call_next(request)
    res.headers["Cache-Control"]="no-store"''',
'''    res=await local_audit.audit_http(request,call_next,conn,"v55")
    res.headers["Cache-Control"]="no-store"''')
s=one(s,'''headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":a},
              json=''', '''headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":a,**local_audit.forwarded()},
              json=''')
s=s.replace('headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who,"Content-Type":"application/json"}',
            'headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who,"Content-Type":"application/json",**local_audit.forwarded()}')
s=one(s,'''        db.execute("INSERT INTO local_v55_escalations(id,owner,question,thread_id) VALUES (%s,%s,%s,%s)",(eid,a,d.question,d.thread_id))''',
'''        db.execute("INSERT INTO local_v55_escalations(id,owner,question,thread_id) VALUES (%s,%s,%s,%s)",(eid,a,d.question,d.thread_id))
        local_audit.record(db,"state","ESCALATION_CREATED",{"owner":a,"question":d.question,"thread_id":d.thread_id,"status":"pending"},
                           subject_type="escalation",subject_id=eid)''')
s=one(s,'''        row=db.execute("UPDATE local_v55_escalations SET status=%s,reply=%s,reviewer=%s WHERE id=%s AND status='pending' RETURNING id",(d.status,d.reply,a,eid)).fetchone()
    if not row:raise HTTPException(409,"Not pending")''',
'''        before=db.execute("SELECT status,reply,reviewer FROM local_v55_escalations WHERE id=%s FOR UPDATE",(eid,)).fetchone()
        row=db.execute("UPDATE local_v55_escalations SET status=%s,reply=%s,reviewer=%s WHERE id=%s AND status='pending' RETURNING id",(d.status,d.reply,a,eid)).fetchone()
        if row:
            local_audit.record(db,"state","ESCALATION_DECIDED",
                               {"before":list(before),"after":[d.status,d.reply,a]},
                               subject_type="escalation",subject_id=eid)
    if not row:raise HTTPException(409,"Not pending")''')
# Record attached file metadata from the actual customer Send action. This is
# not an upload endpoint: current local V5.5 does not transmit file bytes.
s=one(s,'''class ChatIn(BaseModel):
    message:str=Field(min_length=1,max_length=3000)
    thread_id:str|None=None
    request_id:str|None=None''',
'''class AttachmentMeta(BaseModel):
    name:str=Field(max_length=240)
    size:int=Field(ge=0)
    media_type:str=Field(default="",max_length=128)

class ChatIn(BaseModel):
    message:str=Field(min_length=1,max_length=3000)
    thread_id:str|None=None
    request_id:str|None=None
    attachments:list[AttachmentMeta]=Field(default_factory=list,max_length=20)''')
s=one(s,'''        ticket=r.json()
    except (httpx.HTTPError,ValueError,KeyError):''',
'''        ticket=r.json()
        if d.attachments:
            with conn() as db:
                local_audit.record(db,"state","ATTACHMENT_METADATA_RECEIVED",
                                   {"files":[f.model_dump() for f in d.attachments],
                                    "bytes_received":False,"status":"METADATA_ONLY",
                                    "note":"V5.5 selected-file metadata; actual upload not connected."},
                                   actor=a,subject_type="case",subject_id=ticket["id"],case_id=ticket["id"])
    except (httpx.HTTPError,ValueError,KeyError):''')
# Make the server-backed audit view part of the existing Coder navigation.
s=one(s,'''        "const roleDefault={customer:'chat',lawyer:'lawyer_assistant',admin:'admin_workforce',dev:'dev_trace'};")''',
'''        "rolePages.dev.unshift({id:'dev_audit',i:'list',vi:'Nhật ký hệ thống',en:'Audit history',zh:'Audit history'});"
        "const roleDefault={customer:'chat',lawyer:'lawyer_assistant',admin:'admin_workforce',dev:'dev_audit'};")''')
s=one(s,'''        +"\\n"+(Path(__file__).with_name("local_v55_management.js")).read_text(encoding="utf-8")
        +"\\nfunction renderWorkspace(){const p=$('workspacePage');"''',
'''        +"\\n"+(Path(__file__).with_name("local_v55_management.js")).read_text(encoding="utf-8")
        +"\\n"+(Path(__file__).with_name("local_v55_audit.js")).read_text(encoding="utf-8")
        +"\\nfunction renderWorkspace(){const p=$('workspacePage');"
        +"if(currentPage==='dev_audit'){p.classList.remove('workflow-host');auditRender(p);return;}"''')
s=one(s,'''    one("function switchPage(id,clearMenus=true){currentPage=id;", "function switchPage(id,clearMenus=true){mgStop();currentPage=id;mgMobileNav();mgSyncUrl();")''',
'''    one("function switchPage(id,clearMenus=true){currentPage=id;", "function switchPage(id,clearMenus=true){mgStop();auditStop();currentPage=id;mgMobileNav();mgSyncUrl();")''')
s=one(s,'''    one("message:question||'(tệp đính kèm)',thread_id:chatThreadId,history,demo:true", "message:question||'(tệp đính kèm)',thread_id:chatThreadId,request_id:ans.requestId,history,demo:true")''',
'''    one("message:question||'(tệp đính kèm)',thread_id:chatThreadId,history,demo:true", "message:question||'(tệp đính kèm)',thread_id:chatThreadId,request_id:ans.requestId,attachments:attachments.map(a=>({name:a.file.name,size:a.file.size,media_type:a.file.type||''})),demo:true")''')
s += "\n\nlocal_audit.register_routes(app,conn)\n"
changes["local_v55.py"]=s

for name,content in changes.items():
    ast.parse(content)
for name,content in changes.items():
    (base/name).write_text(content,encoding="utf-8")
print("AUDIT_INTEGRATED",backup,list(changes))
