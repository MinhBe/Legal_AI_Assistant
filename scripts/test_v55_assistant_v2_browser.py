"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-assistant-v2-browser"
out.mkdir(parents=True,exist_ok=True)
profile=root/"temp"/("v55-browser-"+uuid.uuid4().hex[:8])
profile.mkdir(parents=True)
chrome=Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
if not chrome.is_file():chrome=Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
p=subprocess.Popen([str(chrome),"--headless=new","--disable-gpu","--no-first-run","--no-default-browser-check",
 "--disable-background-networking","--remote-debugging-port=0","--remote-debugging-address=127.0.0.1",
 "--user-data-dir="+str(profile),"--window-size=1280,900","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
checks=[]
try:
 portfile=profile/"DevToolsActivePort"
 for _ in range(100):
    if portfile.is_file():break
    if p.poll() is not None:raise RuntimeError("Chrome exited")
    time.sleep(.1)
 port=int(portfile.read_text().splitlines()[0])
 with httpx.Client(trust_env=False,timeout=4) as h:
    pages=h.get(f"http://127.0.0.1:{port}/json/list").json()
 uri=next(x["webSocketDebuggerUrl"] for x in pages if x["type"]=="page")
 with connect(uri,max_size=30*1024*1024,open_timeout=5) as ws:
    seq=0
    def cdp(method,params=None):
        global seq
        seq+=1;ident=seq
        ws.send(json.dumps(dict(id=ident,method=method,params=params or {})))
        while True:
            d=json.loads(ws.recv(timeout=12))
            if d.get("id")==ident:
                if "error" in d:raise RuntimeError(d["error"]["message"])
                return d.get("result",{})
    def js(expr):
        x=cdp("Runtime.evaluate",{"expression":expr,"returnByValue":True,"awaitPromise":True})
        if "exceptionDetails" in x:raise RuntimeError(x["exceptionDetails"].get("text","JS exception"))
        return x.get("result",{}).get("value")
    def wait(expr,seconds=10):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            try:
                v=js(expr)
                if v:return v
            except Exception:pass
            time.sleep(.12)
        raise AssertionError("Timeout: "+expr)
    def click(selector):
        s=json.dumps(selector)
        wait("!!document.querySelector("+s+") && !document.querySelector("+s+").disabled")
        js("document.querySelector("+s+").click()")
    def check(name,expr):
        assert js(expr),name
        checks.append(name)
        print("PASS",name,flush=True)
    def shot(name):
        time.sleep(.36)
        cdp("Page.enable")
        data=cdp("Page.captureScreenshot",{"format":"png","captureBeyondViewport":False})["data"]
        (out/(name+".png")).write_bytes(base64.b64decode(data))
    def begin(role):
        cdp("Page.navigate",{"url":"http://127.0.0.1:8766/?choose=1"})
        wait("typeof step!=='undefined' && step==='role'")
        click('[data-role="'+role+'"]')
        check(role+"_role_before_features","step==='role' && !document.querySelector('[data-demo-id]')")
        click('[data-act="features"]')
        wait("step==='features'")

    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":"http://127.0.0.1:8766/?demo=lawyer-a&open=1"})
    wait("typeof demoId!=='undefined' && demoId==='lawyer-a' && !!document.querySelector('.mg-compose')")
    check("two_conversation_modes","document.querySelectorAll('.mg-chat-layout .mg-detail-tabs button').length===2")
    check("published_case_preserved","mgSnapshot.cases.length===1 && mgSnapshot.cases[0].status==='RELEASED'")
    js("mgSetAssistantMode('private');mgRefresh()")
    wait("!!document.querySelector('textarea[aria-label=\"Câu hỏi riêng\"]')")
    check("private_chat_available_after_release","!document.querySelector('.mg-compose textarea').disabled")
    check("private_chat_no_case_context","!document.querySelector('.mg-chat').innerText.includes('HoSo-KhachX') && !document.querySelector('.mg-chat').innerText.includes(mgSnapshot.cases[0].question)")
    check("no_approval_in_private_chat","![...document.querySelectorAll('.mg-shell button')].some(b=>b.textContent.includes('Duyệt và gửi'))")
    shot("01_private_chat_light")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.4)
    check("mobile_private_no_horizontal_overflow","document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    check("mobile_private_composer_visible","document.querySelector('.mg-compose').getBoundingClientRect().bottom<=document.querySelector('#mgMobileNav').getBoundingClientRect().top+2")
    shot("02_private_chat_mobile")
    js("setTheme('dark')")
    shot("03_private_chat_dark")
    # Isolated rendering contract. These illustrative tasks are never
    # submitted to the server, never recorded in PostgreSQL, never run.
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    js("setTheme('light');mgStop()")
    tasks=[
      {"stage":"TASK_01","title":"Xác định thông tin cần tra cứu","group":"Tra cứu và đối chiếu nguồn","wave":1,"agent_name":"Agent 1","status":"QUEUED","source_need":{"kind":"official_web","query":"Văn bản có hiệu lực năm 2026","status":"BLOCKED_NO_CONNECTOR","evidence_count":0}},
      {"stage":"TASK_02","title":"Đối chiếu yêu cầu tìm nguồn","group":"Tra cứu và đối chiếu nguồn","wave":1,"agent_name":"Agent 2","status":"QUEUED","source_need":{"kind":"official_web","query":"Ngày hiệu lực, văn bản thay thế","status":"BLOCKED_NO_CONNECTOR","evidence_count":0}},
      {"stage":"TASK_03","title":"Hậu kiểm","group":"Hậu kiểm","wave":2,"agent_name":"Agent 3","status":"QUEUED"},
      {"stage":"SYNTHESIZE","title":"Tổng hợp","group":"Tổng hợp","wave":3,"agent_name":"Trợ lý A","status":"QUEUED"},
    ]
    js("(()=>{const w=mgGroup('mg-shell');w.append(mgHead('Bố cục kế hoạch','Kiểm thử hiển thị độc lập - không phải lượt chạy thật','bot'),mgWaveGraph("+json.dumps(tasks,ensure_ascii=False)+"));$('workspacePage').replaceChildren(w)})()")
    check("two_agents_in_one_task_box","document.querySelector('.mg-branch[data-agents=\"2\"]').querySelectorAll('.mg-wave-worker').length===2")
    check("parallel_compatible_not_fake_parallel","document.querySelector('.mg-wave-label').innerText.includes('Worker hiện chạy tuần tự')")
    check("search_need_and_blocker_visible","document.querySelectorAll('.mg-lookup').length===2 && [...document.querySelectorAll('.mg-lookup')].every(x=>x.innerText.includes('Chưa tra cứu'))")
    check("dependency_waves_in_order","[...document.querySelectorAll('.mg-wave')].map(x=>x.dataset.wave).join(',')==='1,2,3'")
    shot("04_wave_layout_example_desktop")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.4)
    check("mobile_wave_no_overflow","document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    shot("05_wave_layout_example_mobile")
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    fixture={"id":"render-only","question":"Năm 2026 có quy định lao động nào thay đổi không?","run":{"id":"render-only","approval_hash":"render-only","artifact":{"reply":"Chào anh/chị, tôi cần đối chiếu văn bản chính thức trước khi xác nhận những thay đổi cụ thể. Anh/chị đang quan tâm đến tiền lương, hợp đồng hay chế độ bảo hiểm?","internal_note":"Nội bộ: chưa kiểm chứng nguồn."}}}
    js("(()=>{const w=mgGroup('mg-shell');w.append(mgHead('Bố cục bản trả khách','Ví dụ kiểm thử giao diện, không phát hành','folder'),mgApproval("+json.dumps(fixture,ensure_ascii=False)+",()=>{}));$('workspacePage').replaceChildren(w)})()")
    check("customer_preview_question_and_answer","document.querySelector('.mg-customer-preview').innerText.includes('Năm 2026') && document.querySelector('.mg-customer-preview').innerText.includes('Chào anh/chị')")
    check("internal_note_separate_from_customer_preview","!document.querySelector('.mg-customer-preview').innerText.includes('Nội bộ:') && document.querySelector('.mg-detail').innerText.includes('Ghi chú nội bộ')")
    check("edit_draft_action_present","[...document.querySelectorAll('.mg-shell button')].some(b=>b.textContent.includes('Chỉnh sửa câu trả lời'))")
    shot("06_customer_draft_example")

finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
