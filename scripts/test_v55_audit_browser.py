"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-audit-browser"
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
    url="http://127.0.0.1:8766/?demo=dev&open=1&page=dev_audit"
    cid="04562b61dbe04fa0b6d325abba929a41"
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":url})
    wait("typeof demoId!=='undefined' && demoId==='dev' && currentPage==='dev_audit' && !!document.querySelector('[data-audit-seq]')",20)
    check("coder_audit_tab","!!document.querySelector('[data-page=dev_audit]') && !!document.querySelector('[data-audit-page]')")
    check("backend_events_rendered","document.querySelectorAll('[data-audit-seq]').length>0")
    check("developer_url_synced","new URL(location.href).searchParams.get('page')==='dev_audit'")
    shot("01_coder_audit_overview")
    def text_click(t):
        e="[...document.querySelectorAll('.mg-shell button')].find(b=>b.textContent.trim()==="+json.dumps(t)+")"
        wait("!!("+e+")")
        js("("+e+").click()")
    js("(()=>{const s=document.querySelector('select[aria-label=\"Loại sự kiện\"]');s.value='history';s.dispatchEvent(new Event('change'))})()")
    wait("auditFilter.category==='history' && !!document.querySelector('[data-audit-seq]')")
    js("document.querySelector('input[aria-label=\"Case ID\"]').value="+json.dumps(cid))
    text_click("Tra cứu")
    wait("auditFilter.case_id==="+json.dumps(cid)+" && document.querySelectorAll('[data-audit-seq]').length===1")
    check("historical_case_filter","document.querySelector('[data-audit-seq]').innerText.includes("+json.dumps(cid)+")")
    click('[data-audit-seq]')
    wait("!!document.querySelector('.audit-json') && document.querySelector('.audit-layout').innerText.includes('SHA-256 khớp')")
    check("historical_receipt_hash","document.querySelector('.audit-json').textContent.includes('plan_history')")
    check("actual_case_history_content","document.querySelector('.audit-json').textContent.includes('GTA 6')")
    shot("02_coder_audit_case_detail")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.5)
    check("mobile_no_horizontal_overflow","document.documentElement.scrollWidth<=innerWidth+2 && document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    shot("03_coder_audit_mobile")
    js("setTheme('dark')")
    check("dark_theme_preserved","document.documentElement.getAttribute('data-theme')==='dark'")
    shot("04_coder_audit_mobile_dark")
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":"http://127.0.0.1:8766/?demo=admin&open=1&page=dev_audit"})
    wait("typeof demoId!=='undefined' && demoId==='admin' && !!document.querySelector('.mg-shell')")
    check("admin_has_no_audit_tab","!document.querySelector('[data-page=dev_audit]') && !document.querySelector('[data-audit-page]')")
    cdp("Page.navigate",{"url":"http://127.0.0.1:8766/?demo=lawyer-a&open=1&page=dev_audit"})
    wait("typeof demoId!=='undefined' && demoId==='lawyer-a' && !!document.querySelector('.mg-shell')")
    check("lawyer_has_no_audit_tab","!document.querySelector('[data-page=dev_audit]') && !document.querySelector('[data-audit-page]')")

finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
