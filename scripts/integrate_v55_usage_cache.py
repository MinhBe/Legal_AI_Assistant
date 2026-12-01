"""Wire B04 usage and cache measurement into the existing local runtime."""
from pathlib import Path
import ast,shutil,time
root=Path("backend/app/legal_b")
backup=Path(r"E:\LawVN-Lab\backups")/("v55-usage-cache-before-"+time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True,exist_ok=False)
changes={}
def load(name):
    p=root/name;shutil.copy2(p,backup/name);return p.read_text(encoding="utf-8")
def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError("Unexpected seam "+a[:120]+" count="+str(s.count(a)))
    return s.replace(a,b,1)

s=load("local_dahl.py")
s=one(s,"from app.legal_b.local_audit import observe_dahl","from app.legal_b.local_audit import observe_dahl\nfrom app.legal_b.local_usage import provider_usage,prompt_fingerprint")
s=one(s,'''    t=time.perf_counter()
    try:
        with httpx.Client''','''    profile=prompt_fingerprint(clean)
    t=time.perf_counter()
    try:
        with httpx.Client''')
s=one(s,'''              "final_content_chars":len(text),"requests":1}''','''              "final_content_chars":len(text),"requests":1,
              "usage_report":provider_usage(usage),"prompt_profile":profile}''')
s=one(s,'''    except DahlUnavailable:
        raise
    except httpx.HTTPError:''','''    except DahlUnavailable as exc:
        exc.details.setdefault("prompt_profile",profile)
        raise
    except httpx.HTTPError:''')
changes["local_dahl.py"]=s

s=load("local_audit.py")
s=one(s,'''        call_id=uuid4().hex
        with scope(source="dahl"):
            write("model","MODEL_CALL_STARTED",
                  {"call_id":call_id,"model":model,"messages":messages,"options":kw,"input_view":"sanitized_pre_adapter"},''',
'''        call_id=uuid4().hex
        from app.legal_b.local_usage import context
        usage_context=context()
        with scope(source="dahl"):
            write("model","MODEL_CALL_STARTED",
                  {"call_id":call_id,"model":model,"messages":messages,"options":kw,"input_view":"sanitized_pre_adapter","context":usage_context},''')
s=one(s,'''{"call_id":call_id,"model":model,"error_type":type(exc).__name__,''','''{"call_id":call_id,"model":model,"context":usage_context,"error_type":type(exc).__name__,''')
s=one(s,'''write("model","MODEL_CALL_RETURNED",{"call_id":call_id,"receipt":result},''','''write("model","MODEL_CALL_RETURNED",{"call_id":call_id,"receipt":result,"context":usage_context},''')
changes["local_audit.py"]=s

s=load("local_preview.py")
s=one(s,'''        self.b03=B03(self)
        self.thread=''','''        self.b03=B03(self)
        from app.legal_b import local_usage
        from app.legal_b.local_semantic_cache import Semantic
        with self.store.connect() as db:
            local_usage.backfill(db,self.meta)
        self.semantic=Semantic(self)
        self.thread=''')
s=one(s,'''                if self.b03.tick():continue''','''                if self.b03.tick():continue
                if self.semantic.tick():continue''')
changes["local_preview.py"]=s

s=load("local_case_desk.py")
# Preserve the existing instructions, audience separation and task ordering;
# move stable granted-skill data ahead of the dynamic user input only.
s=one(s,'''                    messages[1]["content"]+="\\n"+json.dumps({"approved_skills":[{"name":x["name"],"content":x["content"]} for x in granted]},ensure_ascii=False)''',
'''                    skill_prefix=json.dumps({"approved_skills":[{"name":x["name"],"content":x["content"]} for x in granted]},ensure_ascii=False,separators=(",",":"))
                    messages[1]["content"]="APPROVED_SKILLS_V1\\n"+skill_prefix+"\\nDYNAMIC_TASK_V1\\n"+messages[1]["content"]''')
s=one(s,'''                messages[1]["content"]+="\\n\\n"+json.dumps({"task":step.get("instruction",""),
                    "approved_skills":[{"name":x["name"],"content":x["content"]} for x in granted]},ensure_ascii=False)''',
'''                skill_prefix=json.dumps({"approved_skills":[{"name":x["name"],"content":x["content"]} for x in granted]},ensure_ascii=False,separators=(",",":"))
                messages[1]["content"]="APPROVED_SKILLS_V1\\n"+skill_prefix+"\\nDYNAMIC_TASK_V1\\n"+messages[1]["content"]+"\\n\\n"+json.dumps({"task":step.get("instruction","")},ensure_ascii=False)''')
s=one(s,'''                with local_audit.scope(actor=step["agent"],case_id=cid,run_id=rid,step_id=sid,
                                       request_id=r.get("request_id")):
                    receipt=dahl.call_dahl''',
'''                if planning and hasattr(l,"semantic"):
                    try:
                        # Shadow comparison uses only this case question,
                        # never adds a cached reply to the model context.
                        l.semantic.lookup({k:c[k] for k in ("id","question","customer","lawyer")},rid)
                    except Exception:
                        import logging
                        logging.getLogger(__name__).warning("Semantic telemetry unavailable; no cached reply served")
                    with l.lock:
                        if r["status"]!="RUNNING" or not self.valid(c,r):
                            self.cancel_stale();l.save();return True
                with local_audit.scope(actor=step["agent"],case_id=cid,run_id=rid,step_id=sid,
                                       request_id=r.get("request_id"),owner=c["lawyer"],customer=c["customer"],
                                       case_code=c["case_code"],stage=step["stage"],operation=step.get("operation")):
                    receipt=dahl.call_dahl''')
changes["local_case_desk.py"]=s

s=load("local_assistant_chat.py")
s=one(s,'''with l.model_lock, local_audit.scope(actor=assistant["id"],step_id=turn["id"],
                                                  request_id=turn["request_id"]):''',
'''with l.model_lock, local_audit.scope(actor=assistant["id"],step_id=turn["id"],
                                                  request_id=turn["request_id"],owner=owner,stage="CHAT",
                                                  case_id=turn.get("context_case_id")):''')
changes["local_assistant_chat.py"]=s

s=load("local_b03.py")
s=one(s,'''run_id=j["run_id"],subject_type="learning_job",subject_id=jid):
                rec=dahl.call_dahl''',
'''run_id=j["run_id"],subject_type="learning_job",subject_id=jid,
                                           owner=j.get("target_owner"),customer=j.get("source_customer"),stage="LEARNING"):
                rec=dahl.call_dahl''')
changes["local_b03.py"]=s

s=load("local_v55.py")
s=one(s,'''        "rolePages.dev.unshift({id:'dev_audit' ''','''        "rolePages.dev.unshift({id:'dev_audit' ''') if False else s
a='''        "const roleDefault={customer:'chat',lawyer:'lawyer_assistant',admin:'admin_workforce',dev:'dev_audit'};")'''
b='''        "rolePages.admin.push({id:'admin_usage',i:'bars',vi:'Thống kê AI',en:'AI usage',zh:'AI usage'});"
        "rolePages.dev.push({id:'dev_usage',i:'bars',vi:'Thống kê AI',en:'AI usage',zh:'AI usage'});"
        "const roleDefault={customer:'chat',lawyer:'lawyer_assistant',admin:'admin_workforce',dev:'dev_audit'};")'''
s=one(s,a,b)
s=one(s,'''        +"\\n"+(Path(__file__).with_name("local_v55_b03.js")).read_text(encoding="utf-8")
        +"\\nfunction renderWorkspace''',
'''        +"\\n"+(Path(__file__).with_name("local_v55_b03.js")).read_text(encoding="utf-8")
        +"\\n"+(Path(__file__).with_name("local_v55_usage.js")).read_text(encoding="utf-8")
        +"\\nfunction renderWorkspace''')
s=one(s,'''        +"if(['admin_skills','dev_skills'].includes(currentPage))''',
'''        +"if(['admin_usage','dev_usage'].includes(currentPage)){p.classList.remove('workflow-host');usageRender(p);return;}"
        +"if(['admin_skills','dev_skills'].includes(currentPage))''')
s=one(s,"mgStop();auditStop();skillStop();currentPage=id;","mgStop();auditStop();skillStop();usageStop();currentPage=id;")
s+="\nfrom app.legal_b.local_usage import register_usage\nregister_usage(app,conn)\n"
changes["local_v55.py"]=s

s=load("local_semantic_cache.py")
s=one(s,'''"ready":bool(last and last[0]=="SEMANTIC_INDEXED" and entries),''','''"ready":bool(last and last[0]!="SEMANTIC_UNAVAILABLE" and entries),''')
changes["local_semantic_cache.py"]=s

for name,s in changes.items():ast.parse(s)
for name,s in changes.items():(root/name).write_text(s,encoding="utf-8")
print("CACHE_USAGE_WIRED",backup,list(changes))
