"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-usage-cache-browser"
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
    base="http://127.0.0.1:8766"
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":base+"/?demo=admin&open=1&page=admin_usage"})
    wait("typeof demoId!=='undefined' && demoId==='admin' && currentPage==='admin_usage' && document.querySelectorAll('.usage-table').length>=3",20)
    check("admin_usage_navigation","!!document.querySelector('[data-page=admin_usage]')")
    check("actual_totals","document.querySelector('[data-usage-page]').innerText.includes('40.555') && document.querySelector('[data-usage-page]').innerText.includes('26.519')")
    check("token_in_out_table","document.querySelector('.usage-table').innerText.includes('Input') && document.querySelector('.usage-table').innerText.includes('Output') && document.querySelector('.usage-table').innerText.includes('Agent 3')")
    check("unknown_cache","document.querySelector('.usage-cache-grid').innerText.includes('N/A') && document.querySelector('.usage-cache-grid').innerText.includes('Shadow Mode')")
    check("price_source","[...document.querySelectorAll('.usage-table a')].some(a=>a.href==='https://inference.dahl.global/pricing')")
    check("admin_no_technical_detail","![...document.querySelectorAll('.usage-calls button')].some(b=>b.textContent.trim()==='Chi tiết')")
    shot("01_admin_usage")
    def text_click(t):
        e="[...document.querySelectorAll('[data-usage-page] button')].find(b=>b.textContent.trim()==="+json.dumps(t)+")"
        wait("!!("+e+") && !("+e+").disabled")
        js("("+e+").click()")
    text_click("Model")
    wait("document.querySelector('.mg-detail-tabs button.on').textContent==='Model' && document.querySelectorAll('.usage-table').length>=3")
    check("group_by_model","document.querySelector('.usage-table').innerText.includes('GLM') || document.querySelector('.usage-table').innerText.includes('glm')")
    text_click("Tin nhắn / yêu cầu")
    wait("document.querySelector('.mg-detail-tabs button.on').textContent==='Tin nhắn / yêu cầu' && document.querySelectorAll('.usage-table').length>=3")
    check("request_group_render","document.querySelector('.usage-table tbody').children.length>0")
    text_click("Agent")
    wait("document.querySelector('.mg-detail-tabs button.on').textContent==='Agent' && document.querySelectorAll('.usage-table').length>=3")
    js("(()=>{const s=document.querySelector('select[aria-label=Agent]');s.value='agent-03';s.dispatchEvent(new Event('change'))})()")
    wait("document.querySelector('[data-usage-page]').innerText.includes('8.614') && document.querySelectorAll('.usage-table').length>=3")
    check("agent_filter","document.querySelector('.usage-table tbody').children.length===1 && document.querySelector('.usage-table').innerText.includes('12.442')")
    text_click("Bỏ lọc")
    wait("document.querySelector('[data-usage-page]').innerText.includes('40.555') && document.querySelectorAll('.usage-table').length>=3")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.5)
    check("mobile_horizontal_scroll_contained","document.documentElement.scrollWidth<=innerWidth+2 && document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    check("mobile_usage_navigation","[...document.querySelectorAll('#mgMobileNav button')].some(b=>b.innerText.includes('Usage'))")
    shot("02_admin_mobile")
    js("setTheme('dark')")
    check("dark_theme","document.documentElement.getAttribute('data-theme')==='dark'")
    shot("03_admin_mobile_dark")
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":base+"/?demo=dev&open=1&page=dev_usage"})
    wait("typeof demoId!=='undefined' && demoId==='dev' && currentPage==='dev_usage' && !!document.querySelector('.usage-calls button')")
    check("coder_usage_navigation","!!document.querySelector('[data-page=dev_usage]')")
    click('.usage-calls button')
    wait("document.querySelector('[data-usage-page]').innerText.includes('Usage gốc, prefix hash') && !!document.querySelector('[data-usage-page] .audit-json')")
    check("coder_detail","document.querySelector('[data-usage-page] .audit-json').textContent.includes('input_tokens') && document.querySelector('[data-usage-page] .audit-json').textContent.includes('historical')")
    check("audit_link","[...document.querySelectorAll('[data-usage-page] button')].some(b=>b.textContent.trim()==='Mở Audit Trail')")
    shot("04_coder_detail")
    text_click("Mở Audit Trail")
    wait("currentPage==='dev_audit' && !!document.querySelector('[data-audit-seq]')")
    check("audit_correlation","!!auditFilter.subject_id")
    cdp("Page.navigate",{"url":base+"/?demo=lawyer-a&open=1&page=admin_usage"})
    wait("typeof demoId!=='undefined' && demoId==='lawyer-a' && !!document.querySelector('.mg-shell')")
    check("lawyer_usage_hidden","!document.querySelector('[data-usage-page]') && !document.querySelector('[data-page=admin_usage]')")

finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
