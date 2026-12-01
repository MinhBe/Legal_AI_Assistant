"""V5.5 local restoration. Demo identities are not production SSO."""
from pathlib import Path
import json
import os
import re
from uuid import uuid4
from contextlib import asynccontextmanager
import hashlib

import psycopg
import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, Response, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from typing import Literal
from app.legal_b import local_audit

REPO = Path(__file__).resolve().parents[3]
ORIGINAL = REPO / "deploy/app-v55/index.html"
ACCOUNTS = {
    "customer-x": ("customer", "Khách X"),
    "customer-y": ("customer", "Khách Y"),
    "customer-z": ("customer", "Khách Z"),
    "lawyer-a": ("lawyer", "Luật sư A"),
    "lawyer-b": ("lawyer", "Luật sư B"),
    "lawyer-c": ("lawyer", "Luật sư C"),
    "admin": ("admin", "Quản lý"),
    "dev": ("dev", "Lập trình viên"),
}

def render_demo():
    src = ORIGINAL.read_text(encoding="utf-8")
    def one(old, new):
        nonlocal src
        if src.count(old) != 1:
            raise RuntimeError("V5.5 seam changed: " + old[:80])
        src = src.replace(old, new, 1)
    inject = r"""
const demoAccounts={
 'customer-x':{role:'customer',name:'Khách X'},'customer-y':{role:'customer',name:'Khách Y'},'customer-z':{role:'customer',name:'Khách Z'},
 'lawyer-a':{role:'lawyer',name:'Luật sư A'},'lawyer-b':{role:'lawyer',name:'Luật sư B'},'lawyer-c':{role:'lawyer',name:'Luật sư C'},
 'admin':{role:'admin',name:'Quản lý'},'dev':{role:'dev',name:'Lập trình viên'}};
const demoParams=new URLSearchParams(location.search);
let demoId=demoParams.get('demo');
if(!Object.hasOwn(demoAccounts,demoId)){try{demoId=sessionStorage.getItem('lawvn-demo-current')}catch(e){}}
if(!Object.hasOwn(demoAccounts,demoId))demoId='customer-x';
const demoAccount=demoAccounts[demoId];
try{sessionStorage.setItem('lawvn-demo-current',demoId)}catch(e){}
const demoDefault={customer:'customer-x',lawyer:'lawyer-a',admin:'admin',dev:'dev'};
function demoKey(k){return k==='lawvn-theme'?k:'lawvn-demo:'+demoId+':'+k}
function demoChoose(id,mode){
 if(!Object.hasOwn(demoAccounts,id))return;
 if(id===demoId&&mode==='choose'){setStep('role');return}
 const url=new URL('/',location.origin);url.searchParams.set('demo',id);url.searchParams.set(mode,'1');location.assign(url.toString());
}

let demoPendingId=null;
function demoFeatureOptions(){
 return prefs.role==='customer'?features:(rolePages[prefs.role]||[]).filter(x=>x.id!=='system_flow');
}
function demoSelectRole(role){
 if(!roles.some(r=>r.id===role))return;
 if(prefs.role!==role){prefs.role=role;prefs.features=[];demoPendingId=null}
 setStep('role');
}
function demoIdentityChoices(){
 const ids=Object.keys(demoAccounts).filter(id=>demoAccounts[id].role===prefs.role);
 if(!ids.includes(demoPendingId))demoPendingId=ids.length===1?ids[0]:null;
 const r=roles.find(x=>x.id===prefs.role);
 return '<div class="role-choice-list" id="onboardIdentities">'+ids.map(id=>'<button class="role-choice '+(id===demoPendingId?'selected':'')+'" data-demo-id="'+id+'" aria-pressed="'+(id===demoPendingId)+'"><span class="choice-symbol">'+icon(r.i)+'</span><span class="choice-label">'+escapeHTML(demoAccounts[id].name)+'</span><span class="role-check">'+(id===demoPendingId?icon('check'):'')+'</span></button>').join('')+'</div>';
}
function demoFinish(){
 if(!demoPendingId||demoAccounts[demoPendingId]?.role!==prefs.role)return;
 const u=new URL('/',location.origin);
 u.searchParams.set('demo',demoPendingId);
 u.searchParams.set('finish','1');
 u.searchParams.set('features',prefs.features.filter(id=>demoFeatureOptions().some(x=>x.id===id)).join(','));
 u.searchParams.set('locale',prefs.locale);
 location.assign(u.toString());
}
function demoFetch(url,options={}){
 const headers=new Headers(options.headers||{});headers.set('X-LawVN-Demo-Account',demoId);
 return fetch(url,{...options,headers});
}
document.addEventListener('click',e=>{const b=e.target.closest('[data-demo-id],[data-demo-switch],[data-demo-finish]');if(!b)return;e.preventDefault();e.stopImmediatePropagation();if(b.dataset.demoId){if(demoAccounts[b.dataset.demoId]?.role===prefs.role){demoPendingId=b.dataset.demoId;setStep('identity')}}else if(b.dataset.demoFinish){demoFinish()}else demoChoose(b.dataset.demoSwitch,'open')},true);
"""
    one("const storage=(()=>", inject+"\nconst storage=(()=>")
    one("return window.localStorage}catch", "return {getItem:k=>window.localStorage.getItem(demoKey(k)),setItem:(k,v)=>window.localStorage.setItem(demoKey(k),v),removeItem:k=>window.localStorage.removeItem(demoKey(k))}}catch")
    one("let prefs={role:'customer',", "let prefs={role:demoAccount.role,")
    # Role -> features -> demo identity -> original V5.5 warmup.
    one("f.innerHTML=btnAction(tr('next'),'setup');}", "f.innerHTML=btnAction('Quay lại','welcome',false)+btnAction(tr('next'),'features');}")
    one("const index={welcome:0,role:1,setup:2,features:3,warmup:4}[s]", "const index={welcome:0,role:1,setup:2,features:2,identity:3,warmup:4}[s]")
    one(chr(36)+"{features.map(x=>", chr(36)+"{demoFeatureOptions().map(x=>")
    one(chr(36)+"{tr('featureQ')}</h1><p>"+chr(36)+"{tr('featureSub')}", chr(36)+"{prefs.role==='lawyer'?'Bạn muốn luật sư có những tính năng gì?':prefs.role==='customer'?'Bạn muốn khách hàng có những tính năng gì?':tr('featureQ')}</h1><p>"+chr(36)+"{tr('featureSub')}")
    one("f.innerHTML=btnAction(tr('skip'),'warmup',false)+btnAction(tr('next'),'warmup');}", "f.innerHTML=btnAction('Quay lại','role',false)+btnAction(tr('next'),'identity');}")
    one("if(s==='warmup'){b.innerHTML=", """if(s==='identity'){b.innerHTML='<div class="onboard-mark">'+icon('user')+'</div><h1>'+(prefs.role==='lawyer'?'Bạn muốn là luật sư nào?':prefs.role==='customer'?'Bạn muốn là khách hàng nào?':'Chọn tài khoản demo')+'</h1><p>Mỗi tài khoản có không gian làm việc riêng trong bản thử nghiệm.</p>'+demoIdentityChoices();f.innerHTML=btnAction('Quay lại','features',false)+'<button class="primary" data-demo-finish="1" '+(demoPendingId?'':'disabled')+'>'+tr('next')+'</button>';}
 if(s==='warmup'){b.innerHTML=""")
    old = next(l for l in src.splitlines() if l.startswith("function renderAccount()"))
    new = r"""function renderAccount(){$('accountToggle').innerHTML=icon('user')+'<span class="account-name">'+escapeHTML(demoAccount.name)+'</span><span class="account-arrow">'+icon('chevright')+'</span>';$('accountMenu').innerHTML='<div class="popover-title">Chọn vị trí · Tài khoản demo</div>'+roles.map(r=>'<div class="popover-title">'+escapeHTML(localName(r))+'</div>'+Object.keys(demoAccounts).filter(id=>demoAccounts[id].role===r.id).map(id=>'<button class="popover-item" data-demo-switch="'+id+'">'+icon(r.i)+'<span>'+escapeHTML(demoAccounts[id].name)+'</span>'+(id===demoId?icon('check'):'')+'</button>').join('')).join('')+'<div class="popover-sep"></div><div class="popover-title">Mô phỏng tài khoản local, chưa phải SSO</div><button class="popover-item" data-restart="true">'+icon('refresh')+'<span>'+tr('reset')+'</span></button>';}"""
    one(old,new)
    one("if(target.dataset.role){prefs.role=target.dataset.role;setStep('role');return}", "if(target.dataset.role){demoSelectRole(target.dataset.role);return}")
    one("prefs.role=legacy;prefs.locale=", "prefs.role=demoAccount.role;prefs.locale=")
    one("function newChat(){sessionMessages=[];", "function newChat(){chatThreadId=null;sessionMessages=[];")
    one("prefs.role='customer';prefs.locale='vi';prefs.features=[];currentPage='chat';", "storage.removeItem('lawvn-demo-session');chatThreadId=null;prefs.role=demoAccount.role;prefs.locale='vi';prefs.features=[];currentPage=roleDefault[prefs.role];")
    if src.count("fetch('/api/") != 4:
        raise RuntimeError("Unexpected original API seams")
    src=src.replace("fetch('/api/","demoFetch('/api/")
    one('src="https://lawvn-graph.vercel.app/graph?embed=1&theme=', 'src="/graph-unavailable?embed=1&theme=')
    one("window.open('https://lawvn-graph.vercel.app/graph','_blank','noopener')","window.open('/graph-unavailable','_blank','noopener')")
    one("$('sendBtn').onclick=sendMessage;$('micBtn').onclick=toggleRecognition;", "$('sendBtn').onclick=sendMessage;$('micBtn').onclick=()=>showToast('Voice chưa nối engine local.');")
    one("if(storage.getItem('lawvn-onboarded')==='1')openApp();else setStep('welcome');",r"""
try{
 const saved=JSON.parse(storage.getItem('lawvn-demo-session')||'null');
 if(saved){
  sessionMessages=Array.isArray(saved.messages)?saved.messages:[];
  recentChats=Array.isArray(saved.recents)?saved.recents:[];
  chatThreadId=typeof saved.thread==='string'?saved.thread:null;
  $('messageInput').value=typeof saved.draft==='string'?saved.draft:'';
 }
}catch(e){}
window.addEventListener('pagehide',()=>{
 if($('app').classList.contains('hide'))return;
 try{storage.setItem('lawvn-demo-session',JSON.stringify({messages:sessionMessages.slice(-60),recents:recentChats.slice(0,40),thread:chatThreadId,draft:$('messageInput').value}))}catch(e){}
});
if(demoParams.get('finish')==='1'){
 prefs.role=demoAccount.role;
 prefs.locale='vi';
 prefs.features=[...new Set((demoParams.get('features')||'').split(','))].filter(id=>demoFeatureOptions().some(x=>x.id===id));
 currentPage=prefs.features.find(id=>currentNav().some(x=>x.id===id))||roleDefault[prefs.role];
 storage.setItem('lawvn-preferences',JSON.stringify({role:prefs.role,locale:prefs.locale,features:prefs.features}));
 setStep('warmup');
}else if(demoParams.get('choose')==='1')setStep('role');
else if(demoParams.get('open')==='1'||storage.getItem('lawvn-onboarded')==='1')openApp();
else setStep('welcome');
""")
    one("const roleDefault={customer:'chat',lawyer:'lawyer_queue',admin:'admin_template',dev:'dev_trace'};",
        "Object.assign(paths,{bot:'<rect x=\"4\" y=\"7\" width=\"16\" height=\"13\" rx=\"4\"/><path d=\"M12 3v4M1 12v4M23 12v4M8 13h1M15 13h1M9 17h6\"/>',headset:'<path d=\"M3 13v-2a9 9 0 0 1 18 0v2M3 13h4v6H3zM17 13h4v6h-4zM17 19c0 2-3 3-5 3\"/>',bars:'<path d=\"M4 20V13h4v7M10 20V8h4v12M16 20V3h4v17\"/>',grid:'<rect x=\"3\" y=\"3\" width=\"7\" height=\"7\" rx=\"1\"/><rect x=\"14\" y=\"3\" width=\"7\" height=\"7\" rx=\"1\"/><rect x=\"3\" y=\"14\" width=\"7\" height=\"7\" rx=\"1\"/><rect x=\"14\" y=\"14\" width=\"7\" height=\"7\" rx=\"1\"/>',list:'<path d=\"M4 5h16M4 12h16M4 19h16\"/>',lock:'<rect x=\"5\" y=\"10\" width=\"14\" height=\"11\" rx=\"2\"/><path d=\"M8 10V6a4 4 0 0 1 8 0v4\"/>'});"
        "rolePages.admin.unshift({id:'admin_workforce',i:'bot',vi:'Quản lý Agent',en:'Agents',zh:'Agents'},{id:'admin_lawyers',i:'users',vi:'Quản lý luật sư',en:'Lawyers',zh:'Lawyers'},{id:'admin_desk',i:'folder',vi:'Quản lý hồ sơ',en:'Cases',zh:'Cases'});"
        "rolePages.lawyer=[{id:'lawyer_assistant',i:'headset',vi:'Trợ lý của tôi',en:'Assistant',zh:'Assistant'},{id:'lawyer_bots',i:'bot',vi:'Nhân sự AI',en:'My agents',zh:'Agents'},{id:'lawyer_queue',i:'folder',vi:'Hồ sơ của tôi',en:'My cases',zh:'Cases'},...rolePages.lawyer.filter(x=>x.id==='system_flow')];"
        "nav.splice(1,0,{id:'customer_cases',i:'folder',vi:'Hồ sơ của tôi',en:'My cases',zh:'My cases'});"
        "rolePages.admin.splice(3,0,{id:'admin_skills',i:'layers',vi:'Quản lý Skill',en:'Skills',zh:'Skills'});"
        "rolePages.dev.unshift({id:'dev_audit',i:'list',vi:'Nhật ký hệ thống',en:'Audit history',zh:'Audit history'},{id:'dev_skills',i:'layers',vi:'Quản lý Skill',en:'Skills',zh:'Skills'});"
        "rolePages.admin.push({id:'admin_usage',i:'bars',vi:'Thống kê AI',en:'AI usage',zh:'AI usage'});"
        "rolePages.dev.push({id:'dev_usage',i:'bars',vi:'Thống kê AI',en:'AI usage',zh:'AI usage'});"
        "const roleDefault={customer:'chat',lawyer:'lawyer_assistant',admin:'admin_workforce',dev:'dev_audit'};")
    one("function renderWorkspace(){const p=$('workspacePage');",
        (Path(__file__).with_name("local_v55_workforce.js")).read_text(encoding="utf-8")
        +"\n"+(Path(__file__).with_name("local_v55_case_desk.js")).read_text(encoding="utf-8")
        +"\n"+(Path(__file__).with_name("local_v55_management.js")).read_text(encoding="utf-8")
        +"\n"+(Path(__file__).with_name("local_v55_audit.js")).read_text(encoding="utf-8")
        +"\n"+(Path(__file__).with_name("local_v55_b03.js")).read_text(encoding="utf-8")
        +"\n"+(Path(__file__).with_name("local_v55_usage.js")).read_text(encoding="utf-8")
        +"\nfunction renderWorkspace(){const p=$('workspacePage');"
        +"if(['admin_usage','dev_usage'].includes(currentPage)){p.classList.remove('workflow-host');usageRender(p);return;}"
        +"if(['admin_skills','dev_skills'].includes(currentPage)){p.classList.remove('workflow-host');skillRender(p);return;}"
        +"if(currentPage==='dev_audit'){p.classList.remove('workflow-host');auditRender(p);return;}"
        +"if(['admin_workforce','admin_lawyers','admin_desk','lawyer_assistant','lawyer_bots','lawyer_queue','lawyer_case','lawyer_plan'].includes(currentPage)){p.classList.remove('workflow-host');mgRender(p);return;}if(currentPage==='customer_cases'){p.classList.remove('workflow-host');renderDesk(p);return;}")
    one("</head>", "<style id=\"lawvn-management-css\">"+Path(__file__).with_name("local_v55_management.css").read_text(encoding="utf-8")+"</style></head>")
    old_recent = next(l for l in src.splitlines() if l.startswith("function renderRecents()"))
    one(old_recent, old_recent.replace("const s=$('recents');", "const s=$('recents');if(['admin','lawyer'].includes(prefs.role)){s.replaceChildren();$('newChatBtn').classList.add('hide');return;}"))
    one("function openApp(){clearInterval(warmTimer);", "function openApp(){clearInterval(warmTimer);const requested=demoParams.get('page');if(currentNav().some(x=>x.id===requested))currentPage=requested;")
    one("function switchPage(id,clearMenus=true){currentPage=id;", "function switchPage(id,clearMenus=true){mgStop();auditStop();skillStop();usageStop();currentPage=id;mgMobileNav();mgSyncUrl();")
    one("async function streamAnswer(question,ans){", "async function streamAnswer(question,ans){if(!chatThreadId)chatThreadId=demoId+'-'+crypto.randomUUID().replace(/-/g,'');ans.requestId=ans.requestId||crypto.randomUUID();")
    one("message:question||'(tệp đính kèm)',thread_id:chatThreadId,history,demo:true", "message:question||'(tệp đính kèm)',thread_id:chatThreadId,request_id:ans.requestId,attachments:attachments.map(a=>({name:a.file.name,size:a.file.size,media_type:a.file.type||''})),demo:true")
    one("else if(ev==='error'){throw new Error(d.message||d.detail||'lỗi')}", "else if(ev==='case_received'){ans.caseId=d.case_id;ans.actions=[{label:'Xem hồ sơ và tiến độ',act:'case',primary:true}]}else if(ev==='error'){throw new Error(d.message||d.detail||'lỗi')}")
    one("if(a.act==='ask'){", "if(a.act==='case'){deskSelected=m.caseId||null;switchPage('customer_cases');return}if(a.act==='ask'){")
    return src

def conn():
    cfg=dict(line.split("=",1) for line in Path(os.environ["LAWVN_LAB_DB_ENV"]).read_text(encoding="utf-8-sig").splitlines() if "=" in line)
    return psycopg.connect(host="127.0.0.1",port=55432,dbname=cfg["POSTGRES_DB"],user=cfg["POSTGRES_USER"],password=cfg["POSTGRES_PASSWORD"],connect_timeout=5)

@asynccontextmanager
async def lifespan(app):
    app.state.rendered=render_demo()
    with conn() as db:
        local_audit.ensure_schema(db)
        db.execute("""CREATE TABLE IF NOT EXISTS local_v55_escalations (
            id text PRIMARY KEY, owner text NOT NULL, question text NOT NULL,
            thread_id text, status text NOT NULL DEFAULT 'pending', reply text,
            reviewer text, created_at timestamptz NOT NULL DEFAULT now())""")
        for row in db.execute("SELECT id,owner,question,thread_id,status,reply,reviewer,created_at FROM local_v55_escalations"):
            payload=dict(zip(("id","owner","question","thread_id","status","reply","reviewer","created_at"),row))
            local_audit.record(db,"history","ESCALATION_IMPORTED",payload,
                               actor="unknown-historical",source="postgres-backfill",
                               subject_type="escalation",subject_id=row[0],historical=True,
                               at=row[7],uid="baseline:escalation:"+row[0])
    local_audit.bind(conn,service='v55')
    yield

app=FastAPI(title="LawVN V5.5 Local Restoration",lifespan=lifespan)
@app.middleware("http")
async def loopback(request: Request, call_next):
    if request.client.host not in {"127.0.0.1","::1"} or request.headers.get("host") not in {"127.0.0.1:8766","localhost:8766"}:
        return JSONResponse({"detail":"Local operator only"},status_code=403)
    if request.method not in {"GET","HEAD","OPTIONS"}:
        if request.headers.get("origin") not in {None,"http://127.0.0.1:8766","http://localhost:8766"}:
            return JSONResponse({"detail":"Cross-origin mutation denied"},status_code=403)
    res=await local_audit.audit_http(request,call_next,conn,"v55")
    res.headers["Cache-Control"]="no-store"
    res.headers["X-Content-Type-Options"]="nosniff"
    res.headers["Permissions-Policy"]="microphone=(), camera=()"
    res.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob: data:; font-src 'self' data:; connect-src 'self'; frame-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'"
    return res

def actor(req, roles=None, required=True):
    a=req.headers.get("x-lawvn-demo-account")
    if not a and not required:
        return "customer-x"
    if a not in ACCOUNTS or (roles and ACCOUNTS[a][0] not in roles):
        raise HTTPException(403,"Demo account outside this workspace")
    return a

@app.get("/",response_class=HTMLResponse)
def index():return app.state.rendered
@app.get("/original")
def original():return Response(ORIGINAL.read_bytes(),media_type="text/html; charset=utf-8")
@app.get("/api/health")
def health():
    with conn() as db:
        v=db.execute("SELECT current_database(),current_setting('server_version')").fetchone()
    return dict(status="ok",version="V5.5-local",database=v[0],source_sha256=hashlib.sha256(ORIGINAL.read_bytes()).hexdigest(),
      account_mode="local_demo_not_sso",accounts=list(ACCOUNTS),corpus="NOT_ADMITTED",cloud_calls=True,provider_execution="Dahl via local worker",audit="POSTGRES_APPEND_ONLY")
@app.get("/graph-unavailable",response_class=HTMLResponse)
def graph_unavailable():
    return """<!doctype html><meta charset="utf-8"><style>:root{color-scheme:light dark;font-family:Segoe UI,sans-serif}body{display:grid;place-items:center;min-height:90vh;text-align:center;color:#888}p{max-width:420px;line-height:1.7}</style><p>Knowledge Graph chưa nối kho dữ liệu local đã duyệt. Không nhúng bản online trong phiên thử này.</p>"""

class AttachmentMeta(BaseModel):
    name:str=Field(max_length=240)
    size:int=Field(ge=0)
    media_type:str=Field(default="",max_length=128)

class ChatIn(BaseModel):
    message:str=Field(min_length=1,max_length=3000)
    thread_id:str|None=None
    request_id:str|None=None
    attachments:list[AttachmentMeta]=Field(default_factory=list,max_length=20)
class EscIn(BaseModel):
    question:str=Field(min_length=1,max_length=4000)
    thread_id:str|None=None
class DecisionIn(BaseModel):
    status:Literal["approved","denied"]
    reply:str=Field(default="",max_length=4000)

@app.post("/api/chat")
def chat(d:ChatIn,req:Request):
    a=actor(req,{"customer"})
    thread=d.thread_id if d.thread_id and re.fullmatch(re.escape(a)+r"-[0-9a-f]{32}",d.thread_id) else a+"-"+uuid4().hex
    try:
        with httpx.Client(trust_env=False,timeout=8) as client:
            r=client.post("http://127.0.0.1:8765/api/desk/submit",
              headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":a,**local_audit.forwarded()},
              json={"question":d.message,"thread_id":thread,"request_id":d.request_id or uuid4().hex})
        if r.status_code>=400:return Response(r.content,status_code=r.status_code,media_type="application/json")
        ticket=r.json()
        if d.attachments:
            with conn() as db:
                local_audit.record(db,"state","ATTACHMENT_METADATA_RECEIVED",
                                   {"files":[f.model_dump() for f in d.attachments],
                                    "bytes_received":False,"status":"METADATA_ONLY",
                                    "note":"V5.5 selected-file metadata; actual upload not connected."},
                                   actor=a,subject_type="case",subject_id=ticket["id"],case_id=ticket["id"])
    except (httpx.HTTPError,ValueError,KeyError):
        raise HTTPException(503,"Local desk unavailable") from None
    def sse():
        for event,payload in [
            ("start",{"thread_id":thread}),
            ("step",{"label":"Đã lưu hồ sơ vào hàng đợi luật sư A"}),
            ("token",{"text":"Đã tiếp nhận câu hỏi của bạn. Hồ sơ "+ticket["case_code"]+" đang chờ Luật sư A xử lý. Bạn có thể xem tiến độ trong Hồ sơ của tôi. Câu trả lời sẽ chỉ xuất hiện sau khi luật sư duyệt."}),
            ("case_received",{"case_id":ticket["id"],"case_code":ticket["case_code"]}),
            ("done",{"status":"RECEIVED","local_demo":True})]:
            yield "event: "+event+"\ndata: "+json.dumps(payload,ensure_ascii=False)+"\n\n"
    return StreamingResponse(sse(),media_type="text/event-stream")

@app.post("/api/escalate")
def escalate(d:EscIn,req:Request):
    a=actor(req,{"customer"})
    eid=uuid4().hex[:16]
    if d.thread_id and not re.fullmatch(re.escape(a)+r"-[0-9a-f]{32}",d.thread_id):
        raise HTTPException(409,"Thread does not belong to this demo account")
    with conn() as db:
        db.execute("INSERT INTO local_v55_escalations(id,owner,question,thread_id) VALUES (%s,%s,%s,%s)",(eid,a,d.question,d.thread_id))
        local_audit.record(db,"state","ESCALATION_CREATED",{"owner":a,"question":d.question,"thread_id":d.thread_id,"status":"pending"},
                           subject_type="escalation",subject_id=eid)
    return dict(id=eid,status="pending",local_demo=True)
@app.get("/api/review/cases")
def queue(req:Request,status:str="pending"):
    actor(req,{"admin","dev"})
    if status not in {"pending","approved","denied"}:raise HTTPException(422,"Unknown status")
    with conn() as db:
        rows=db.execute("SELECT id,owner,question,created_at,status FROM local_v55_escalations WHERE status=%s ORDER BY created_at DESC LIMIT 100",(status,)).fetchall()
    return [dict(id=r[0],owner=r[1],question=ACCOUNTS[r[1]][1]+" · "+r[2],created_at=r[3].isoformat(),status=r[4],source="user") for r in rows]
@app.patch("/api/escalations/{eid}")
def decide(eid:str,d:DecisionIn,req:Request):
    a=actor(req,{"admin","dev"})
    if d.status=="approved" and not d.reply.strip():raise HTTPException(422,"Reply required")
    with conn() as db:
        before=db.execute("SELECT status,reply,reviewer FROM local_v55_escalations WHERE id=%s FOR UPDATE",(eid,)).fetchone()
        row=db.execute("UPDATE local_v55_escalations SET status=%s,reply=%s,reviewer=%s WHERE id=%s AND status='pending' RETURNING id",(d.status,d.reply,a,eid)).fetchone()
        if row:
            local_audit.record(db,"state","ESCALATION_DECIDED",
                               {"before":list(before),"after":[d.status,d.reply,a]},
                               subject_type="escalation",subject_id=eid)
    if not row:raise HTTPException(409,"Not pending")
    return dict(id=eid,status=d.status,local_demo=True)

# Restricted local proxy: a single workforce runtime owns the existing registry.
@app.api_route("/api/workforce/{rest:path}",methods=["GET","POST"])
async def workforce_proxy(rest:str,req:Request):
    who=actor(req,{"admin","lawyer"})
    valid=(req.method=="GET" and rest=="state") or (req.method=="POST" and (
        rest in {"bots"} or re.fullmatch(r"bots/[A-Za-z0-9_-]+/change",rest)))
    if not valid:raise HTTPException(404,"Unknown workforce route")
    body=await req.body()
    if len(body)>16384:raise HTTPException(413,"Demo request too large")
    try:
        async with httpx.AsyncClient(trust_env=False,timeout=httpx.Timeout(65,connect=3)) as c:
            r=await c.request(req.method,"http://127.0.0.1:8765/api/workforce/"+rest,
               headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who,"Content-Type":"application/json",**local_audit.forwarded()},content=body)
        return Response(r.content,status_code=r.status_code,media_type="application/json")
    except httpx.HTTPError:
        raise HTTPException(503,"Workforce runtime local ch?a s?n s?ng.") from None

@app.api_route("/api/desk/{rest:path}",methods=["GET","POST"])
async def desk_proxy(rest:str,req:Request):
    who=actor(req)
    valid=(req.method=="GET" and (rest=="cases" or re.fullmatch(r"cases/[a-f0-9]{32}(?:/events)?",rest))) or (req.method=="POST" and re.fullmatch(r"cases/[a-f0-9]{32}/(?:decision|suggest)",rest))
    if not valid:raise HTTPException(404,"Unknown desk route")
    body=await req.body()
    if len(body)>16384:raise HTTPException(413,"Request too large")
    try:
        async with httpx.AsyncClient(trust_env=False,timeout=httpx.Timeout(195,connect=3)) as client:
            r=await client.request(req.method,"http://127.0.0.1:8765/api/desk/"+rest,
                params=dict(req.query_params),headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who,"Content-Type":"application/json",**local_audit.forwarded()},content=body)
        return Response(r.content,status_code=r.status_code,media_type="application/json")
    except httpx.HTTPError:
        raise HTTPException(503,"Local desk unavailable") from None

@app.get("/api/desk-stream/{cid}")
async def desk_stream(cid:str,req:Request,after:int=0):
    who=actor(req,{"admin","dev","lawyer"})
    if not re.fullmatch(r"[a-f0-9]{32}",cid) or after<0:raise HTTPException(422,"Invalid cursor")
    import asyncio
    url="http://127.0.0.1:8765/api/desk/cases/"+cid+"/events"
    headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who}
    async with httpx.AsyncClient(trust_env=False,timeout=5) as client:
        initial=await client.get(url,params={"after":after},headers=headers)
    if initial.status_code!=200:return Response(initial.content,status_code=initial.status_code,media_type="application/json")
    async def gen():
        cursor=after
        async with httpx.AsyncClient(trust_env=False,timeout=5) as client:
            for _ in range(16):
                if await req.is_disconnected():return
                resp=await client.get(url,params={"after":cursor},headers=headers)
                if resp.status_code!=200:return
                data=resp.json()
                for row in data["events"]:
                    cursor=row["seq"]
                    yield "id: "+str(cursor)+"\n"+"data: "+json.dumps(row["event"],ensure_ascii=False)+"\n\n"
                yield ": heartbeat\n\n"
                await asyncio.sleep(.8)
    return StreamingResponse(gen(),media_type="text/event-stream",headers={"X-Accel-Buffering":"no"})

@app.api_route("/api/manage/{rest:path}",methods=["GET","POST"])
async def management_proxy(rest:str,req:Request):
    who=actor(req,{"admin","lawyer"})
    allowed=(req.method=="GET" and rest=="state") or (req.method=="POST" and (
        rest in {"agents","cases","assistant/chat","assistant/message"} or re.fullmatch(r"agents/[A-Za-z0-9_-]+/(?:configure|skills|grants)|cases/[a-f0-9]{32}/(?:command|plan|reply|revise)",rest)))
    if not allowed:raise HTTPException(404,"Không tìm thấy chức năng quản lý")
    if req.method=="POST" and (rest=="agents" or rest=="cases" or rest.startswith("agents/")) and who!="admin":
        raise HTTPException(403,"Chỉ Admin quản trị và cấp quyền nhân sự")
    body=await req.body()
    if len(body)>16384:raise HTTPException(413,"Yêu cầu quá dài")
    try:
        async with httpx.AsyncClient(trust_env=False,timeout=httpx.Timeout(15,connect=3)) as client:
            r=await client.request(req.method,"http://127.0.0.1:8765/api/manage/"+rest,
                headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who,"Content-Type":"application/json",**local_audit.forwarded()},content=body)
        return Response(r.content,status_code=r.status_code,media_type="application/json")
    except httpx.HTTPError:
        raise HTTPException(503,"Runtime quản lý chưa sẵn sàng") from None


local_audit.register_routes(app,conn)

@app.api_route("/api/b03/{rest:path}",methods=["GET","POST"])
async def b03_proxy(rest:str,req:Request):
    who=actor(req,{"admin","dev"})
    get_ok=req.method=="GET" and (rest=="state" or re.fullmatch(r"learning/[a-f0-9]{32}|skills/[A-Za-z0-9_-]+/document",rest))
    post_ok=req.method=="POST" and (rest in {"skills","skills/preview","skills/import","learning/select"} or re.fullmatch(
        r"skills/[A-Za-z0-9_-]+/(?:revise|approve|archive|import)|agents/[A-Za-z0-9_-]+/delete|learning/[a-f0-9]{32}/(?:run|draft|propose)",rest))
    if not (get_ok or post_ok):raise HTTPException(404,"Unknown B03 route")
    if post_ok and rest.endswith("/propose"):
        if who!="dev":raise HTTPException(403,"Chỉ Coder chuyển đề xuất AI đã rà soát")
    elif post_ok and who!="admin":
        raise HTTPException(403,"Chỉ Admin được thay đổi Skill và Agent")
    if req.method=="GET" and rest.startswith("learning/") and who!="dev":
        raise HTTPException(403,"Chỉ Coder xem dữ liệu học chi tiết")
    body=await req.body()
    markdown=post_ok and bool(re.fullmatch(r"skills/(?:preview|import|[A-Za-z0-9_-]+/import)",rest))
    if len(body)>(65536 if markdown else 32768):raise HTTPException(413,"B03 request too large")
    try:
        async with httpx.AsyncClient(trust_env=False,timeout=20) as c:
            r=await c.request(req.method,"http://127.0.0.1:8765/api/b03/"+rest,
                headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who,"Content-Type":req.headers.get("content-type","") if markdown else "application/json",**local_audit.forwarded()},
                params=list(req.query_params.multi_items()),content=body)
        result_headers={k:r.headers[k] for k in ("content-type","content-disposition","x-skill-sha256") if k in r.headers}
        return Response(r.content,status_code=r.status_code,headers=result_headers)
    except httpx.HTTPError:
        raise HTTPException(503,"Runtime B03 chưa sẵn sàng") from None

from app.legal_b.local_usage import register_usage
register_usage(app,conn)
