"""Browser -> actual HTTP proxy -> isolated PostgreSQL. No model calls or live cases."""
import base64,json,socket,subprocess,time,uuid
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch
import httpx,uvicorn
from fastapi import FastAPI,Request
from fastapi.responses import HTMLResponse
from websockets.sync.client import connect
from app.legal_b import local_v55 as v55,local_dahl as dahl,local_research,local_feedback
from app.legal_b.local_identity import LAWYER_NAMES
from test_local_b03_pg import pg,lab
from test_local_intake_pg import app_for
from app.legal_b.local_management import ConfigureAgent
from app.legal_b.local_collaboration import label
from test_local_v55_management import receipt

ROOT=Path(r"E:\LawVN-Lab")
OUT=ROOT/"artifacts"/"v55-intake-browser"
OUT.mkdir(parents=True,exist_ok=True)
def serve(app):
    sock=socket.socket();sock.bind(("127.0.0.1",0));sock.listen(128)
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,log_level="error",access_log=False,lifespan="off"))
    t=Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);t.start()
    for _ in range(150):
        if server.started:return server,t,port
        if not t.is_alive():raise RuntimeError("Fixture server stopped")
        time.sleep(.05)
    raise RuntimeError("Fixture server did not start")
def test_real_chrome_intake(lab):
    runtime_app=app_for(lab)
    research_calls=[]
    @runtime_app.post("/api/demo/chat")
    def fixture_research(body:dict,request:Request):
        assert request.headers.get("X-Demo-Role")=="user"
        assert set(body)=={"question","thread_id"}
        research_calls.append(body)
        return {"status":"ok","answer":"Kết quả tra cứu thử nghiệm [fixture-1]","citations":[{"chunk_id":"fixture-1","doc_title":"Văn bản thử nghiệm","provision_ref":"Điều 1"}]}
    runtime,rt,rport=serve(runtime_app)
    front=FastAPI()
    with lab.store.connect() as db:local_feedback.ensure_schema(db)
    local_feedback.register_feedback(front,lab.store.connect,v55.actor,v55.ACCOUNTS)
    front.state.rendered=v55.render_demo(True)
    front.state.rendered_customer=v55.render_demo(False)
    front.add_api_route("/",v55.index,methods=["GET"],response_class=HTMLResponse)
    front.add_api_route("/api/chat",v55.chat,methods=["POST"])
    front.add_api_route("/api/desk/{rest:path}",v55.desk_proxy,methods=["GET","POST"])
    front.add_api_route("/api/manage/{rest:path}",v55.management_proxy,methods=["GET","POST"])
    def redirect(url):return str(url).replace("http://127.0.0.1:8765/","http://127.0.0.1:"+str(rport)+"/")
    class Client(httpx.Client):
        def request(self,method,url,*a,**kw):return super().request(method,redirect(url),*a,**kw)
    class AsyncClient(httpx.AsyncClient):
        async def request(self,method,url,*a,**kw):return await super().request(method,redirect(url),*a,**kw)
    adapter=SimpleNamespace(Client=Client,AsyncClient=AsyncClient,HTTPError=httpx.HTTPError,Timeout=httpx.Timeout)
    front_server=ft=browser=None
    checks=[]
    profile=ROOT/"temp"/("v55-intake-browser-"+uuid.uuid4().hex[:8])
    profile.mkdir()
    chrome=Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    if not chrome.is_file():chrome=Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    try:
      with patch.object(local_research,"DEMO_CHAT_URL",f"http://127.0.0.1:{rport}/api/demo/chat"),patch.object(v55,"httpx",adapter),patch.object(dahl,"info",return_value={"configured":True,"models":[dahl.DEFAULT],"default":dahl.DEFAULT}),patch.object(dahl,"call_dahl") as model:
        front_server,ft,fport=serve(front)
        base=f"http://127.0.0.1:{fport}"
        browser=subprocess.Popen([str(chrome),"--headless=new","--disable-gpu","--no-first-run","--no-default-browser-check","--disable-background-networking","--remote-debugging-port=0","--remote-debugging-address=127.0.0.1","--user-data-dir="+str(profile),"--window-size=1440,900","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        pf=profile/"DevToolsActivePort"
        for _ in range(150):
            if pf.is_file():break
            if browser.poll() is not None:raise RuntimeError("Chrome exited")
            time.sleep(.1)
        port=int(pf.read_text().splitlines()[0])
        uri=next(x["webSocketDebuggerUrl"] for x in httpx.get(f"http://127.0.0.1:{port}/json/list",trust_env=False,timeout=5).json() if x["type"]=="page")
        with connect(uri,max_size=30*1024*1024,open_timeout=5) as ws:
            seq=0
            def cdp(method,params=None):
                nonlocal seq
                seq+=1;n=seq
                ws.send(json.dumps(dict(id=n,method=method,params=params or {})))
                while True:
                    d=json.loads(ws.recv(timeout=12))
                    if d.get("id")==n:
                        if "error" in d:raise RuntimeError(d["error"])
                        return d.get("result",{})
            def js(expr):
                result=cdp("Runtime.evaluate",{"expression":expr,"returnByValue":True,"awaitPromise":True})
                if "exceptionDetails" in result:raise RuntimeError(str(result["exceptionDetails"])[:1000])
                return result.get("result",{}).get("value")
            def wait(expr,seconds=15):
                end=time.monotonic()+seconds
                while time.monotonic()<end:
                    try:
                        v=js(expr)
                        if v:return v
                    except Exception:pass
                    time.sleep(.12)
                raise AssertionError("timeout "+expr+"; "+str(js("document.body.innerText.slice(-700)")))
            def check(name,expr):
                assert js(expr),name
                checks.append(name);print("PASS",name,flush=True)
            def nav(role,page):
                cdp("Page.navigate",{"url":base+f"/?demo={role}&open=1&page={page}"})
                expected="research" if role.startswith("customer-") and page not in {"research","customer_cases"} else ("lawyer_queue" if role.startswith("lawyer-") and page=="lawyer_intake" else page)
                wait("typeof demoId!=='undefined' && demoId==="+json.dumps(role)+" && currentPage==="+json.dumps(expected))
            def type_text(s):
                js("(()=>{const e=document.querySelector('#messageInput');e.focus();e.value="+json.dumps(s,ensure_ascii=False)+";e.dispatchEvent(new Event('input',{bubbles:true}))})()")
            def send(s):
                type_text(s);js("document.querySelector('#sendBtn').click()")
            def click_text(label):
                q=json.dumps(label,ensure_ascii=False)
                wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==="+q+"&&!b.disabled)")
                js("[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==="+q+"&&!b.disabled).click()")
            def shot(name):
                cdp("Page.enable");time.sleep(.2)
                data=cdp("Page.captureScreenshot",{"format":"png","captureBeyondViewport":False})["data"]
                (OUT/(name+".png")).write_bytes(base64.b64decode(data))
            def get(path,who):
                r=httpx.get(base+path,headers={"X-LawVN-Demo-Account":who},trust_env=False,timeout=8)
                r.raise_for_status();return r.json()
            names=json.dumps(list(LAWYER_NAMES.values()),ensure_ascii=False)
            no_names="!"+names+".some(n=>document.documentElement.outerHTML.includes(n))"
            cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
            nav("customer-x","chat")
            wait("!document.querySelector('#chatShell').classList.contains('hide')")
            check("customer_html_no_names",no_names)
            check("single_research_nav","document.querySelectorAll('#navLinks [data-page=research]').length===1 && !document.querySelector('#navLinks [data-page=chat]') && document.querySelector('#headerTitle').textContent==='Tra cứu pháp luật'")
            check("customer_nav_only_two_pages","JSON.stringify([...document.querySelectorAll('#navLinks [data-page]')].map(b=>b.dataset.page))===JSON.stringify(['research','customer_cases'])")
            check("customer_mode_only_two_pages","JSON.stringify([...document.querySelectorAll('#modeMenu [data-page]')].map(b=>b.dataset.page))===JSON.stringify(['research','customer_cases'])")
            check("customer_onboarding_only_two_features","JSON.stringify(demoFeatureOptions().map(x=>x.id))===JSON.stringify(['research','customer_cases'])")
            check("customer_suggestions_research_only","suggest.length>0 && suggest.every(x=>!['file','pen','calc'].includes(x.i))")
            check("customer_intro_no_removed_features","!document.querySelector('#heroSub').textContent.includes('kiểm tra hợp đồng') && !document.querySelector('#heroSub').textContent.includes('soạn thảo')")
            for removed in ("contract","draft","calc","watch","system_flow"):
                nav("customer-x",removed)
                check("legacy_page_redirect_"+removed,"currentPage==='research' && !document.querySelector('#chatShell').classList.contains('hide')")
                js("switchPage("+json.dumps(removed)+")")
                assert js("currentPage==='research'")
            shot("00_unified_research")
            send("Quy định nghỉ việc năm 2026")
            wait("sessionMessages.at(-1)?.text.includes('Kết quả tra cứu thử nghiệm') && sessionMessages.at(-1)?.text.includes('Văn bản thử nghiệm')")
            check("ordinary_lookup_with_citations","sessionMessages.at(-1).text.includes('Nguồn thuộc kho staging') && sessionMessages.at(-1).text.includes('Điều 1') && !sessionMessages.at(-1).caseId")
            assert len(research_calls)==1 and research_calls[0]["question"]=="Quy định nghỉ việc năm 2026"
            shot("00b_research_result")
            assert not get("/api/desk/cases","customer-x")
            type_text("/")
            check("slash_opens_immediately","!document.querySelector('#slash-command-menu').hidden && document.querySelectorAll('[data-slash-command]').length===1")
            check("single_compact_option","document.querySelector('[data-slash-command=luatsu]').textContent.includes('/luatsu') && document.querySelector('[data-slash-command=luatsu] .slash-command-description').textContent==='Chuyển câu hỏi cho luật sư' && !document.body.innerText.includes('không cần chọn luật sư')")
            check("popup_above_composer","document.querySelector('#slash-command-menu').getBoundingClientRect().bottom<document.querySelector('#composer').getBoundingClientRect().top")
            shot("01_customer_command")
            type_text("/l")
            check("partial_prefix","!document.querySelector('#slash-command-menu').hidden")
            type_text("/unknown")
            check("unknown_command_hidden","document.querySelector('#slash-command-menu').hidden")
            type_text("https://example.org/path")
            check("url_not_slash_command","document.querySelector('#slash-command-menu').hidden")
            type_text("/")
            js("document.querySelector('#messageInput').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}))")
            check("escape_dismisses","document.querySelector('#slash-command-menu').hidden")
            type_text("Câu hỏi thử /lu")
            js("document.querySelector('#messageInput').dispatchEvent(new KeyboardEvent('keydown',{key:'Tab',bubbles:true,cancelable:true}))")
            check("tab_completes_without_send","document.querySelector('#messageInput').value==='Câu hỏi thử /luatsu' && document.querySelector('#slash-command-menu').hidden")
            assert not get("/api/desk/cases","customer-x")
            type_text("/")
            cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
            check("mobile_slash_menu","!document.querySelector('#slash-command-menu').hidden && document.querySelector('#slash-command-menu').getBoundingClientRect().right<=innerWidth+2")
            shot("01b_mobile_slash")
            cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
            js("document.querySelector('[data-slash-command=luatsu]').click()")
            check("click_completes_without_send","document.querySelector('#messageInput').value==='/luatsu' && document.querySelector('#slash-command-menu').hidden")
            assert not get("/api/desk/cases","customer-x")
            js("document.querySelector('#sendBtn').click()")
            wait("!!sessionMessages.at(-1)?.caseId")
            cases=get("/api/desk/cases","customer-x")
            assert len(cases)==1 and cases[0]["status"]=="UNASSIGNED" and "lawyer" not in cases[0]
            cid=cases[0]["id"]
            check("customer_receipt_no_name",no_names+" && sessionMessages.at(-1).text.includes('chờ phân công luật sư')")
            shot("02_customer_receipt")
            for who in ("lawyer-a","lawyer-b","lawyer-c"):
                nav(who,"lawyer_intake")
                wait("!!document.querySelector('.mg-shell')")
                check(who+"_no_pending_queue","!currentNav().some(x=>x.id==='lawyer_intake') && !document.querySelector('#navLinks [data-page=lawyer_intake]') && !document.querySelector('.intake-board') && !document.body.innerText.includes('Quy định nghỉ việc năm 2026') && !document.body.innerText.includes('Nhận việc')")
                assert get("/api/manage/state",who)["cases"]==[]
                assert get("/api/manage/state",who)["intake"]==[]
                response=httpx.get(base+"/api/desk/intake",headers={"X-LawVN-Demo-Account":who},trust_env=False,timeout=5)
                assert response.status_code==403
                response=httpx.post(base+"/api/desk/cases/"+cid+"/assign",headers={"X-LawVN-Demo-Account":who},json={"lawyer":"A"},trust_env=False,timeout=5)
                assert response.status_code==403
            shot("03_lawyer_no_pending")
            nav("admin","admin_desk")
            wait("!!document.querySelector('.intake-ticket select')")
            check("admin_only_intake","document.body.innerText.includes('Chờ Quản lý phân công') && document.body.innerText.includes('Quy định nghỉ việc năm 2026') && document.body.innerText.includes('Khách X')")
            shot("04_admin_intake")
            js("document.querySelector('.intake-ticket select').value='A'")
            click_text("Phân công")
            wait("!document.querySelector('.intake-ticket select')")
            assert get("/api/desk/cases/"+cid,"lawyer-a")["lawyer"]=="A"
            assert get("/api/manage/state","lawyer-b")["cases"]==[]
            assert get("/api/manage/state","lawyer-c")["cases"]==[]
            nav("lawyer-a","lawyer_queue")
            wait("document.body.innerText.includes('Quy định nghỉ việc năm 2026')")
            check("assigned_lawyer_a_only","document.body.innerText.includes('Quy định nghỉ việc năm 2026') && !document.body.innerText.includes('Nhận việc')")
            shot("04_assigned")
            nav("customer-x","customer_cases")
            wait("document.body.innerText.includes('Đã tiếp nhận')")
            check("customer_status_anonymous",no_names+" && !document.body.innerText.includes('Luật sư A ·')")
            nav("customer-y","chat")
            wait("!document.querySelector('#chatShell').classList.contains('hide')")
            send("Bảo hiểm xã hội năm 2026 /luatsu")
            wait("!!sessionMessages.at(-1)?.caseId")
            second=get("/api/desk/cases","customer-y")[0]["id"]
            nav("admin","admin_desk")
            wait("!!document.querySelector('.intake-ticket select')")
            check("admin_system_flow_preserved","currentNav().some(x=>x.id==='system_flow') && currentNav().some(x=>x.id==='admin_desk')")
            check("internal_roles_unchanged","!rolePages.lawyer.some(x=>x.id==='lawyer_intake') && rolePages.lawyer.some(x=>x.id==='lawyer_queue') && rolePages.dev.some(x=>x.id==='dev_audit')")
            check("admin_kanban","document.querySelectorAll('.intake-lane').length===6 && document.body.innerText.includes('Bảo hiểm xã hội năm 2026')")
            shot("05_admin_kanban")
            js("document.querySelector('.intake-ticket select').value='B'")
            click_text("Phân công")
            wait("!document.querySelector('.intake-ticket select')")
            assert get("/api/desk/cases/"+second,"lawyer-b")["lawyer"]=="B"
            check("admin_assignment","document.body.innerText.includes("+json.dumps(LAWYER_NAMES["B"],ensure_ascii=False)+")")
            shot("06_admin_assigned")
            click_text("Danh sách / tìm kiếm")
            wait("!!document.querySelector('.tag-search input')")
            check("admin_search_preserved","!!document.querySelector('.tag-search input')")
            click_text("Kanban tiếp nhận")
            wait("!!document.querySelector('.intake-board')")
            cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
            check("mobile_board","document.querySelector('.intake-board').scrollWidth>document.querySelector('.intake-board').clientWidth && document.documentElement.scrollWidth<=innerWidth+3")
            shot("07_mobile_kanban")
            nav("lawyer-b","lawyer_queue")
            wait("document.body.innerText.includes('Bảo hiểm xã hội năm 2026')")
            check("assigned_lawyer_sees_case","document.body.innerText.includes('Bảo hiểm xã hội năm 2026')")
            assert len(lab.desk.cases)==2
            assert len(research_calls)==1
            model.assert_not_called()
            # The existing browser integration uses a disposable PostgreSQL
            # schema. Only this additional stage reserves mock inference.
            mg=lab.management
            for i in (1,2,3):
                aid=f"agent-{i:02d}";a=lab.meta["agents"][aid]
                mg.configure(aid,ConfigureAgent(expected_epoch=a["epoch"],name=a["name"],category=a["category"],owner="A",active=True))
            cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
            nav("lawyer-a","lawyer_assistant")
            wait("!!document.querySelector('.mg-compose textarea')")
            check("assistant_uses_owner_name","document.querySelector('.mg-title h1').textContent==="+json.dumps(label("A"),ensure_ascii=False))
            check("owner_only_agent_picker","JSON.stringify([...document.querySelector('select[aria-label=\"Người nhận\"]').options].map(x=>x.value))===JSON.stringify(['','agent-01','agent-02','agent-03'])")
            def staff_send(message):
                js("(()=>{const e=document.querySelector('.mg-compose textarea');e.focus();e.value="+json.dumps(message,ensure_ascii=False)+";e.dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('.mg-compose button').click()})()")
            staff_send("gọi 3 agent của tôi vào chơi nối từ đi nối theo số thứ tự là được 1 rồi 2 rồi 3, tôi trước, Học tập")
            wait("document.body.innerText.includes('Trao đổi Agent')")
            model.side_effect=[receipt("Tập thể"),receipt("Thể thao"),receipt("Thao tác")]
            for _ in range(3):assert mg.collaboration.tick()
            js("mgRefresh()")
            wait("document.body.innerText.includes('Thao tác')")
            check("word_chain_three_real_worker_steps","(()=>{const s=document.querySelector('.mg-chat').innerText;return s.indexOf('Tập thể')<s.indexOf('Thể thao')&&s.indexOf('Thể thao')<s.indexOf('Thao tác')})()")
            shot("08_collaboration_word_chain")
            assert model.call_count==3 and len(lab.desk.cases)==2
            staff_send("gửi 1 lời thông báo tới B hẹn 3h chiều bàn công việc")
            wait("document.querySelector('.mg-chat').innerText.includes('hẹn 3h chiều bàn công việc')")
            check("assistant_sent_message","document.querySelector('.mg-chat').innerText.includes('Đã gửi đến')")
            nav("lawyer-b","lawyer_assistant")
            wait("!!document.querySelector('.mg-compose textarea')")
            check("lawyer_b_no_foreign_agents","document.querySelector('select[aria-label=\"Người nhận\"]').options.length===1")
            wait("document.querySelector('.mg-notification-count').textContent==='1'")
            check("notification_unread_badge","!document.querySelector('.mg-notification-count').hidden")
            js("document.querySelector('.mg-notification-bell').click()")
            wait("document.querySelector('#mg-notification-dialog')?.innerText.includes('hẹn 3h chiều bàn công việc')")
            check("recipient_sees_invitation","document.querySelector('#mg-notification-dialog').innerText.includes('hẹn 3h chiều bàn công việc')")
            shot("09_notification_received")
            click_text("Đánh dấu đã đọc")
            wait("document.querySelector('.mg-notification-count').hidden")
            check("notification_read_receipt","document.querySelector('#mg-notification-dialog').innerText.includes('Đã đọc')")
            click_text("Đóng")
            nav("lawyer-c","lawyer_assistant")
            wait("!!document.querySelector('.mg-compose textarea')")
            assert get("/api/manage/notifications","lawyer-c")["items"]==[]
            check("lawyer_c_no_invitation","document.querySelector('.mg-notification-count').hidden && !document.body.innerText.includes('hẹn 3h chiều bàn công việc')")
            nav("admin","admin_assistant")
            wait("!!document.querySelector('.mg-compose textarea')")
            check("management_assistant_exists","document.querySelector('.mg-title h1').textContent==='Trợ lý Quản lý'")
            before=len(lab.meta["agents"])
            staff_send("Tạo 1 Agent tra cứu cho luật sư B")
            wait("[...document.querySelectorAll('.mg-chat button')].some(x=>x.textContent==='Xác nhận thực hiện')")
            assert len(lab.meta["agents"])==before
            check("admin_action_confirmation","document.querySelector('.mg-chat').innerText.includes('Chờ xác nhận')")
            shot("10_admin_action_confirmation")
            click_text("Xác nhận thực hiện")
            wait("document.querySelector('.mg-chat').innerText.includes('Hoàn thành')")
            assert len(lab.meta["agents"])==before+1
            assert sum(a["owner"]=="B" for a in lab.meta["agents"].values())==1
            assert len(lab.desk.cases)==2 and model.call_count==3
            check("admin_action_completed","!document.querySelector('.mg-chat').innerText.includes('Chờ xác nhận')")
            shot("11_admin_action_completed")
            check("feedback_adjacent_to_bell","document.querySelector('.mg-notification-bell').nextElementSibling?.id==='feedbackBtn'")
            js("document.querySelector('#feedbackBtn').click()")
            wait("!!document.querySelector('#feedbackDialog[open]')")
            check("feedback_empty_disabled","document.querySelector('#feedbackDialog .action-button').disabled")
            shot("12_feedback_dialog")
            def report(text):
                js("(()=>{const e=document.querySelector('#feedbackMessage');e.value="+json.dumps(text,ensure_ascii=False)+";e.dispatchEvent(new Event('input',{bubbles:true}))})()")
                click_text("Gửi phản hồi")
                wait("!document.querySelector('#feedbackDialog')")
            report("Report quản lý: kiểm tra trạng thái Agent")
            nav("lawyer-a","lawyer_assistant")
            wait("!!document.querySelector('.mg-compose textarea')")
            check("lawyer_feedback_adjacent","document.querySelector('.mg-notification-bell').nextElementSibling?.id==='feedbackBtn'")
            js("document.querySelector('#feedbackBtn').click()")
            wait("!!document.querySelector('#feedbackDialog[open]')")
            report("Report luật sư: lỗi hiển thị")
            nav("customer-x","research")
            check("customer_feedback_available","!!document.querySelector('#feedbackBtn')")
            js("document.querySelector('#feedbackBtn').click()")
            wait("!!document.querySelector('#feedbackDialog[open]')")
            report("Report khách: lỗi khi tra cứu")
            nav("dev","esc_queue")
            wait("document.querySelectorAll('.feedback-list [data-report-id]').length===3")
            check("developer_issues_page","document.querySelector('#headerTitle').textContent==='Vấn đề cần xử lý' && document.querySelector('.mg-title h1').textContent==='Vấn đề cần xử lý'")
            check("developer_removed_nav","!currentNav().some(x=>['dev_retrieval','dev_eval'].includes(x.id)) && !demoFeatureOptions().some(x=>['dev_retrieval','dev_eval'].includes(x.id))")
            check("developer_reports_only","document.querySelector('.feedback-list').innerText.includes('Report khách: lỗi khi tra cứu') && document.querySelector('.feedback-list').innerText.includes('Report luật sư: lỗi hiển thị') && document.querySelector('.feedback-list').innerText.includes('Report quản lý: kiểm tra trạng thái Agent') && !document.querySelector('#escQueue') && !document.querySelector('#feedbackBtn')")
            check("developer_removed_routes_redirect","(()=>{switchPage('dev_eval');if(currentPage!=='esc_queue')return false;switchPage('dev_retrieval');return currentPage==='esc_queue'})()")
            wait("document.querySelectorAll('.feedback-list [data-report-id]').length===3")
            shot("13_developer_reports")
            assert len(lab.desk.cases)==2 and model.call_count==3
            # Keep a lawyer's personal assistant open during a new assignment.
            nav("lawyer-a","lawyer_assistant")
            wait("!!document.querySelector('.mg-compose textarea') && document.querySelectorAll('#recents [data-workspace-id]').length===1")
            check("personal_chat_no_case_dropdown","!document.querySelector('select[aria-label=\"Ngữ cảnh hồ sơ\"]') && !document.querySelector('.mg-chat').innerText.includes('Quy định nghỉ việc năm 2026') && document.querySelector('.mg-chat').innerText.includes('Thao tác')")
            staff_send("nói tôi nghe các agent hiện tại của tôi đang là những ai")
            wait("document.querySelector('.mg-chat').innerText.includes('Dữ liệu hệ thống')")
            check("personal_real_agent_registry","document.querySelector('.mg-chat').innerText.includes('Hiện có 3 Agent được cấp cho bạn')")
            def post(path,who,body):
                r=httpx.post(base+path,headers={"X-LawVN-Demo-Account":who},json=body,trust_env=False,timeout=8);r.raise_for_status();return r.json()
            third_response=httpx.post(base+"/api/chat",headers={"X-LawVN-Demo-Account":"customer-z"},json={"message":"WORKSPACE-GAMMA: Kiểm tra quyền lợi bảo hiểm /luatsu","thread_id":"customer-z-"+uuid.uuid4().hex,"request_id":uuid.uuid4().hex},trust_env=False,timeout=12)
            third_response.raise_for_status()
            assert "case_received" in third_response.text
            third=get("/api/desk/cases","customer-z")[0]["id"]
            assert all(w["id"]!=third for w in get("/api/manage/workspaces","lawyer-a"))
            post("/api/desk/cases/"+third+"/assign","admin",{"lawyer":"A"})
            wait("[...document.querySelectorAll('#recents [data-workspace-id]')].some(b=>b.dataset.workspaceId==="+json.dumps(third)+")")
            check("assigned_workspace_appears_without_reload","currentPage==='lawyer_assistant' && document.querySelectorAll('#recents [data-workspace-id]').length===2")
            def open_workspace(case_id):
                js("[...document.querySelectorAll('#recents [data-workspace-id]')].find(b=>b.dataset.workspaceId==="+json.dumps(case_id)+").click()")
                wait("currentPage==='lawyer_workspace' && !!document.querySelector('.mg-compose textarea') && new URL(location.href).searchParams.get('case')==="+json.dumps(case_id))
            def draft(value):
                js("(()=>{const e=document.querySelector('.mg-compose textarea');e.value="+json.dumps(value)+";e.dispatchEvent(new Event('input',{bubbles:true}))})()")
            draft("PERSONAL-DRAFT")
            open_workspace(third)
            wait("document.querySelector('.mg-chat').innerText.includes('WORKSPACE-GAMMA')")
            check("new_workspace_isolated","!document.querySelector('.mg-chat').innerText.includes('Thao tác') && !document.querySelector('.mg-chat').innerText.includes('Quy định nghỉ việc năm 2026') && !document.querySelector('select[aria-label=\"Ngữ cảnh hồ sơ\"]') && document.querySelector('.mg-compose textarea').value===''")
            staff_send("Xem hồ sơ này")
            wait("document.querySelector('.mg-chat').innerText.includes('Dữ liệu hệ thống')")
            check("case_registry_reply","document.querySelector('.mg-chat').innerText.includes('Nội dung khách gửi:') && document.querySelector('.mg-chat').innerText.includes('WORKSPACE-GAMMA')")
            shot("14_workspace_gamma")
            draft("GAMMA-DRAFT")
            open_workspace(cid)
            wait("document.querySelector('.mg-chat').innerText.includes('Quy định nghỉ việc năm 2026')")
            check("other_case_workspace_isolated","!document.querySelector('.mg-chat').innerText.includes('WORKSPACE-GAMMA') && !document.querySelector('.mg-chat').innerText.includes('Thao tác') && document.querySelector('.mg-compose textarea').value===''")
            staff_send("Xem hồ sơ này")
            wait("document.querySelector('.mg-chat').innerText.includes('Dữ liệu hệ thống')")
            draft("FIRST-CASE-DRAFT")
            js("document.querySelector('#navLinks [data-page=lawyer_assistant]').click()")
            wait("currentPage==='lawyer_assistant' && !!document.querySelector('.mg-compose textarea')")
            check("personal_draft_and_chat_restored","document.querySelector('.mg-compose textarea').value==='PERSONAL-DRAFT' && document.querySelector('.mg-chat').innerText.includes('Thao tác') && !document.querySelector('.mg-chat').innerText.includes('WORKSPACE-GAMMA') && !document.querySelector('.mg-chat').innerText.includes('Quy định nghỉ việc năm 2026')")
            open_workspace(third)
            wait("document.querySelector('.mg-chat').innerText.includes('WORKSPACE-GAMMA')")
            check("workspace_draft_and_chat_restored","document.querySelector('.mg-compose textarea').value==='GAMMA-DRAFT' && document.querySelector('.mg-chat').innerText.includes('Dữ liệu hệ thống') && !document.querySelector('.mg-chat').innerText.includes('Quy định nghỉ việc năm 2026')")
            cdp("Page.reload")
            wait("typeof currentPage!=='undefined' && currentPage==='lawyer_workspace' && document.querySelector('.mg-compose textarea')?.value==='GAMMA-DRAFT'")
            check("workspace_direct_url_survives_reload","new URL(location.href).searchParams.get('case')==="+json.dumps(third)+" && document.querySelector('.mg-chat').innerText.includes('WORKSPACE-GAMMA')")
            cdp("Page.navigate",{"url":base+"/?demo=lawyer-a&open=1&page=lawyer_assistant&case="+cid})
            wait("typeof currentPage!=='undefined' && currentPage==='lawyer_workspace' && document.querySelector('.mg-compose textarea')?.value==='FIRST-CASE-DRAFT'")
            check("legacy_case_link_migrates","new URL(location.href).searchParams.get('page')==='lawyer_workspace'")
            cdp("Page.navigate",{"url":base+"/?demo=lawyer-b&open=1&page=lawyer_workspace&case="+third})
            wait("document.body.innerText.includes('Không tìm thấy hồ sơ trong không gian này')")
            check("foreign_workspace_url_denied","!document.querySelector('.mg-compose textarea') && !document.body.innerText.includes('WORKSPACE-GAMMA')")
            assert len(lab.desk.cases)==3 and model.call_count==3
            from app.legal_b import local_tools as tool_runtime,local_audit as audit_runtime
            from test_local_tools_pg import native as tool_receipt,call as tool_call
            audit_runtime.bind(lab.store.connect)
            audit_runtime.register_routes(front,lab.store.connect)
            nav("admin","admin_assistant")
            wait("!!document.querySelector('.mg-compose textarea')")
            # Unrecognized natural input must reach the provider selection path.
            with patch.object(tool_runtime,"mode_for",return_value="native"):
                model.side_effect=None
                model.return_value=tool_receipt([tool_call("list_cases",{"customer":"customer-z"})])
                staff_send("Lọc giúp tôi mục dữ liệu thuộc khách Z.")
                wait("document.querySelector('.mg-chat').innerText.includes('Đang chờ kết quả từ Dahl')")
                assert mg.private.tick()
                js("mgRefresh()")
                wait("document.querySelector('.mg-chat').innerText.includes('list_cases')")
                check("model_selected_read_rendered","document.querySelector('.mg-chat').innerText.includes('Đã truy xuất') && document.querySelector('.mg-chat').innerText.includes('Tìm thấy 1 hồ sơ')")
                count=len(lab.meta["agents"])
                model.return_value=tool_receipt([tool_call("create_agent",{"category":"review","count":1,"lawyer":"Lý Văn Sắc","name":"TOOL-UI-TEST"})])
                staff_send("Bổ sung cho đội ngũ của Lý Văn Sắc một nhân sự hậu kiểm tên TOOL-UI-TEST.")
                wait("document.querySelector('.mg-chat').innerText.includes('Đang chờ kết quả từ Dahl')")
                assert mg.private.tick()
                js("mgRefresh()")
                wait("document.querySelector('.mg-chat').innerText.includes('TOOL-UI-TEST') && [...document.querySelectorAll('.mg-chat button')].some(b=>b.textContent.trim()==='Xác nhận thực hiện')")
                check("tool_proposal_waits_for_human","[...document.querySelectorAll('.mg-chat button')].some(b=>b.textContent.trim()==='Từ chối')")
                assert len(lab.meta["agents"])==count
                shot("15_tool_proposal")
                click_text("Xác nhận thực hiện")
                wait("document.querySelector('.mg-chat').innerText.includes('Thao tác đã hoàn thành')")
                assert len(lab.meta["agents"])==count+1
                check("tool_confirmation_receipt","document.querySelector('.mg-chat').innerText.includes('Thao tác đã hoàn thành')")
                shot("16_tool_confirmed")
                model.return_value=tool_receipt([tool_call("create_agent",{"category":"review","count":1,"lawyer":"Lý Văn Sắc","name":"TOOL-UI-REJECT"})])
                staff_send("Bổ sung một nhân sự hậu kiểm nữa tên TOOL-UI-REJECT.")
                wait("document.querySelector('.mg-chat').innerText.includes('Đang chờ kết quả từ Dahl')")
                assert mg.private.tick()
                js("mgRefresh()")
                wait("[...document.querySelectorAll('.mg-chat button')].some(b=>b.textContent.trim()==='Từ chối')")
                click_text("Từ chối")
                wait("document.querySelector('.mg-chat').innerText.includes('Đã từ chối; chưa thực hiện thay đổi')")
                assert len(lab.meta["agents"])==count+1
                check("tool_rejection_no_effect","document.querySelector('.mg-chat').innerText.includes('Đã từ chối; chưa thực hiện thay đổi')")
            nav("dev","dev_audit")
            wait("!!document.querySelector('select[aria-label=\"Loại sự kiện\"]')")
            js("(()=>{const e=document.querySelector('select[aria-label=\"Loại sự kiện\"]');e.value='tool';e.dispatchEvent(new Event('change',{bubbles:true}))})()")
            wait("document.body.innerText.includes('Công cụ hoàn thành') && document.body.innerText.includes('Đề xuất thao tác')")
            check("coder_tool_audit_filter","document.querySelector('select[aria-label=\"Loại sự kiện\"]').value==='tool'")
            shot("17_tool_audit")
            assert model.call_count==6


    finally:
        if browser is not None:
            browser.terminate()
            try:browser.wait(timeout=5)
            except subprocess.TimeoutExpired:browser.kill();browser.wait()
        if front_server:
            front_server.should_exit=True;ft.join(timeout=8)
        runtime.should_exit=True;rt.join(timeout=8)
        (OUT/"receipt.json").write_text(json.dumps({"browser":"Chrome CDP","environment":"actual HTTP proxy, isolated PostgreSQL schema","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
