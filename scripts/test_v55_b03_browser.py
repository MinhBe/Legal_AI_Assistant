"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-b03-browser"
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
    url="http://127.0.0.1:8766/?demo=admin&open=1&page=admin_skills"
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":url})
    wait("typeof demoId!=='undefined' && demoId==='admin' && currentPage==='admin_skills' && document.querySelectorAll('[data-skill-id]').length===8",20)
    check("admin_skill_tab","!!document.querySelector('[data-page=admin_skills]')")
    check("eight_skill_drafts","document.querySelectorAll('[data-skill-id]').length===8")
    check("admin_skill_navigation","new URL(location.href).searchParams.get('page')==='admin_skills'")
    shot("01_admin_skill_catalog")
    click('[data-skill-id=b03-source-verification]')
    wait("document.querySelector('.skill-split').innerText.includes('Duyệt Skill')")
    check("source_and_revision_visible","document.querySelector('.skill-split a').href.startsWith('https://github.com/anthropics/skills/') && document.querySelector('.skill-split').innerText.includes('v1')")
    check("draft_cannot_grant","![...document.querySelectorAll('.skill-split button')].some(b=>b.textContent.includes('Cấp cho Agent'))")
    shot("02_admin_skill_detail")
    def text_click(t):
        e="[...document.querySelectorAll('.mg-shell button')].find(b=>b.textContent.trim()==="+json.dumps(t)+")"
        wait("!!("+e+")")
        js("("+e+").click()")
    text_click("Learning Agent")
    wait("document.querySelectorAll('[data-learning-id]').length===2")
    check("two_historical_learning_jobs","document.querySelectorAll('[data-learning-id]').length===2")
    click('[data-learning-id]')
    wait("document.querySelector('.skill-split').innerText.includes('Tạo Skill nháp')")
    check("admin_learning_actions","document.querySelector('.skill-split').innerText.includes('Phân tích bằng Dahl') && document.querySelector('.skill-split').innerText.includes('Tín hiệu quy tắc')")
    shot("03_admin_learning")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.5)
    check("admin_mobile_no_overflow","document.documentElement.scrollWidth<=innerWidth+2 && document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    check("mobile_skill_navigation","[...document.querySelectorAll('#mgMobileNav button')].some(b=>b.innerText.includes('Skill'))")
    shot("04_admin_learning_mobile")
    js("setTheme('dark')")
    check("dark_theme_preserved","document.documentElement.getAttribute('data-theme')==='dark'")
    shot("05_admin_learning_dark")
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":"http://127.0.0.1:8766/?demo=dev&open=1&page=dev_skills"})
    wait("typeof demoId!=='undefined' && demoId==='dev' && currentPage==='dev_skills' && !!document.querySelector('[data-skill-id]')")
    check("coder_skill_tab","!!document.querySelector('[data-page=dev_skills]')")
    click('[data-skill-id=b03-source-verification]')
    wait("document.querySelector('.skill-split').innerText.includes('Nguồn Anthropic')")
    check("coder_no_admin_mutations","![...document.querySelectorAll('.mg-shell button')].some(b=>['Tạo Skill','Duyệt Skill','Cấp cho Agent','Lưu trữ & thu hồi'].includes(b.textContent.trim()))")
    text_click("Learning Agent")
    wait("!!document.querySelector('[data-learning-id]')")
    click('[data-learning-id]')
    wait("!!document.querySelector('.skill-split .audit-json') && document.querySelector('.skill-split .audit-json').textContent.includes('evidence')")
    check("coder_real_evidence","document.querySelector('.skill-split .audit-json').textContent.includes('CUSTOMER_QUESTION')")
    check("coder_no_auto_approve","![...document.querySelectorAll('.mg-shell button')].some(b=>b.textContent.includes('Phân tích bằng Dahl')||b.textContent.includes('Tạo Skill nháp'))")
    shot("06_coder_learning_evidence")
    cdp("Page.navigate",{"url":"http://127.0.0.1:8766/?demo=lawyer-a&open=1&page=lawyer_assistant&case=04562b61dbe04fa0b6d325abba929a41"})
    wait("typeof demoId!=='undefined' && demoId==='lawyer-a' && !!document.querySelector('[data-learning-case]')")
    check("lawyer_learning_summary","!!document.querySelector('[data-learning-case]') && document.querySelector('[data-learning-case]').innerText.includes('Learning Agent')")
    check("lawyer_no_skill_management","!document.querySelector('[data-page=admin_skills]') && !document.querySelector('[data-page=dev_skills]')")
    shot("07_lawyer_learning_summary")

finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
