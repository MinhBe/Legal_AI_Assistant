"""Apply B01/B02 local integration without rewriting original V5.5 asset."""
from pathlib import Path
import ast

def edit(path, replacements, tail=""):
    p=Path(path);s=p.read_text(encoding="utf-8")
    for old,new in replacements:
        if s.count(old)!=1:raise RuntimeError("Source seam changed: "+old[:120])
        s=s.replace(old,new,1)
    s+=tail
    if p.suffix==".py":ast.parse(s)
    p.write_text(s,encoding="utf-8")
    print("PATCHED",path)

edit("backend/app/legal_b/local_preview.py",[
    ("        self.refresh()\n        self.thread=", "        self.refresh()\n        from app.legal_b.local_case_desk import Desk\n        self.desk=Desk(self)\n        self.thread="),
    ("        return dict(spent_units=used,reserved_units=reserved,active_runs=active)",
     "        if hasattr(self,'desk'):\n            used+=self.desk.units(aid);active+=self.desk.busy(aid)\n        return dict(spent_units=used,reserved_units=reserved,active_runs=active)"),
    ('            self.save()\n            self.refresh()\n            return a',
     '            if hasattr(self,"desk"):self.desk.cancel_stale(aid)\n            self.save()\n            self.refresh()\n            return a'),
    ("        while not self.stop.wait(.6):\n            if self.auto:",
     "        while not self.stop.wait(.6):\n            try:\n                if self.desk.tick():continue\n            except Exception:\n                import logging\n                logging.getLogger(__name__).error('Case desk worker failed; inspect state')\n            if self.auto:")
],"\nfrom app.legal_b.local_case_desk import register_desk\nregister_desk(app)\n")
edit("backend/app/legal_b/local_case_desk.py",[
    ('                self.emit(c,dict(type="RUN_ERROR",message=r["error"],code="ASSIGNMENT_REVOKED"))',
     '                self.custom(c,"lawvn.assignment.revoked",{"run_id":r["id"],"reason":r["error"]})'),
    ('            with l.model_lock:\n                receipt=dahl.call_dahl',
     '            with l.model_lock:\n                with l.lock:\n                    if r["status"]!="RUNNING" or not self.valid(c,r):\n                        self.cancel_stale();l.save();return True\n                receipt=dahl.call_dahl'),
    ('                r["status"]="FAILED";r["error"]=step["error"]',
     '                r["status"]="UNKNOWN" if "unknown" in step["error"].lower() or "không khả dụng" in step["error"].lower() else "FAILED";r["error"]=step["error"]')
])
# Workforce keeps its original API and registry; only V5.5 projection filters
# the old specialized fixture bots. Legacy endpoints remain intact.
edit("backend/app/legal_b/local_workforce.py",[
    ('if who=="admin" or a["owner"]==who]',
     'if (who=="admin" or a["owner"]==who) and a.get("number") is not None]'),
    ('if who=="admin" or t["owner"]==who]',
     'if (who=="admin" or t["owner"]==who) and t["agent"] in {b["id"] for b in bots}]')
])
# Existing V5.5 restoration seams. Keep role choices, CSS, onboarding.
p=Path("backend/app/legal_b/local_v55.py")
s=p.read_text(encoding="utf-8")
def one(a,b):
    global s
    if s.count(a)!=1:raise RuntimeError("V55 seam changed: "+a[:120])
    s=s.replace(a,b,1)
one('        "const roleDefault={customer:', '        "rolePages.admin.splice(1,0,{id:\'admin_desk\',i:\'folder\',vi:\'Hồ sơ & điều phối\',en:\'Cases\',zh:\'Cases\'});"\n        "nav.splice(1,0,{id:\'customer_cases\',i:\'folder\',vi:\'Hồ sơ của tôi\',en:\'My cases\',zh:\'My cases\'});"\n        "const roleDefault={customer:')
one('(Path(__file__).with_name("local_v55_workforce.js")).read_text(encoding="utf-8")',
    '(Path(__file__).with_name("local_v55_workforce.js")).read_text(encoding="utf-8")\n        +"\\n"+(Path(__file__).with_name("local_v55_case_desk.js")).read_text(encoding="utf-8")')
one('if(currentPage===\'admin_workforce\'||currentPage===\'lawyer_bots\'){p.classList.remove(\'workflow-host\');renderWorkforcePage(p,currentPage===\'admin_workforce\');return;}',
    'if([\'admin_desk\',\'lawyer_queue\',\'customer_cases\'].includes(currentPage)){p.classList.remove(\'workflow-host\');renderDesk(p);return;}if(currentPage===\'admin_workforce\'||currentPage===\'lawyer_bots\'){p.classList.remove(\'workflow-host\');renderWorkforcePage(p,currentPage===\'admin_workforce\');return;}')
one('    return src\n','''    one("async function streamAnswer(question,ans){", "async function streamAnswer(question,ans){if(!chatThreadId)chatThreadId=demoId+'-'+crypto.randomUUID().replace(/-/g,'');ans.requestId=ans.requestId||crypto.randomUUID();")
    one("message:question||'(tệp đính kèm)',thread_id:chatThreadId,history,demo:true", "message:question||'(tệp đính kèm)',thread_id:chatThreadId,request_id:ans.requestId,history,demo:true")
    one("else if(ev==='error'){throw new Error(d.message||d.detail||'lỗi')}", "else if(ev==='case_received'){ans.caseId=d.case_id;ans.actions=[{label:'Xem hồ sơ và tiến độ',act:'case',primary:true}]}else if(ev==='error'){throw new Error(d.message||d.detail||'lỗi')}")
    one("if(a.act==='ask'){", "if(a.act==='case'){deskSelected=m.caseId||null;switchPage('customer_cases');return}if(a.act==='ask'){")
    return src
''')
one('class ChatIn(BaseModel):\n    message:str=Field(max_length=6000)\n    thread_id:str|None=None',
    'class ChatIn(BaseModel):\n    message:str=Field(min_length=1,max_length=3000)\n    thread_id:str|None=None\n    request_id:str|None=None')
a=s.index('@app.post("/api/chat")')
b=s.index('@app.post("/api/escalate")',a)
s=s[:a]+'''@app.post("/api/chat")
def chat(d:ChatIn,req:Request):
    a=actor(req,{"customer"})
    thread=d.thread_id if d.thread_id and re.fullmatch(re.escape(a)+r"-[0-9a-f]{32}",d.thread_id) else a+"-"+uuid4().hex
    try:
        with httpx.Client(trust_env=False,timeout=8) as client:
            r=client.post("http://127.0.0.1:8765/api/desk/submit",
              headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":a},
              json={"question":d.message,"thread_id":thread,"request_id":d.request_id or uuid4().hex})
        if r.status_code>=400:return Response(r.content,status_code=r.status_code,media_type="application/json")
        ticket=r.json()
    except (httpx.HTTPError,ValueError,KeyError):
        raise HTTPException(503,"Local desk unavailable") from None
    def sse():
        for event,payload in [
            ("start",{"thread_id":thread}),
            ("step",{"label":"Đã lưu hồ sơ vào hàng đợi luật sư A"}),
            ("token",{"text":"Đã tiếp nhận câu hỏi của bạn. Hồ sơ "+ticket["id"][:8]+" đang chờ Luật sư A xử lý. Bạn có thể xem tiến độ trong Hồ sơ của tôi. Câu trả lời sẽ chỉ xuất hiện sau khi luật sư duyệt."}),
            ("case_received",{"case_id":ticket["id"]}),
            ("done",{"status":"RECEIVED","local_demo":True})]:
            yield "event: "+event+"\\\\ndata: "+json.dumps(payload,ensure_ascii=False)+"\\\\n\\\\n"
    return StreamingResponse(sse(),media_type="text/event-stream")

'''.replace('\\\\n','\\n')+s[b:]
# Local-only API bridge, explicit allowed route patterns.
s+='''
@app.api_route("/api/desk/{rest:path}",methods=["GET","POST"])
async def desk_proxy(rest:str,req:Request):
    who=actor(req)
    valid=(req.method=="GET" and (rest=="cases" or re.fullmatch(r"cases/[a-f0-9]{32}(?:/events)?",rest))) or (req.method=="POST" and re.fullmatch(r"cases/[a-f0-9]{32}/(?:start|decision|suggest)",rest))
    if not valid:raise HTTPException(404,"Unknown desk route")
    body=await req.body()
    if len(body)>16384:raise HTTPException(413,"Request too large")
    try:
        async with httpx.AsyncClient(trust_env=False,timeout=httpx.Timeout(65,connect=3)) as client:
            r=await client.request(req.method,"http://127.0.0.1:8765/api/desk/"+rest,
                params=dict(req.query_params),headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who,"Content-Type":"application/json"},content=body)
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
                    yield "id: "+str(cursor)+"\\n"+"data: "+json.dumps(row["event"],ensure_ascii=False)+"\\n\\n"
                yield ": heartbeat\\n\\n"
                await asyncio.sleep(.8)
    return StreamingResponse(gen(),media_type="text/event-stream",headers={"X-Accel-Buffering":"no"})
'''
# Repair literal newlines generated inside Python source string literals.
s=s.replace('yield "id: "+str(cursor)+"\n"+"data: "+json.dumps(row["event"],ensure_ascii=False)+"\n\n"', 'yield "id: "+str(cursor)+"\\n"+"data: "+json.dumps(row["event"],ensure_ascii=False)+"\\n\\n"')
s=s.replace('yield ": heartbeat\n\n"', 'yield ": heartbeat\\n\\n"')
ast.parse(s);p.write_text(s,encoding="utf-8")
print("PATCHED V55 desk bridge")
