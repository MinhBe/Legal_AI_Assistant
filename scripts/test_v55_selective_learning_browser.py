"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-selective-learning-browser"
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
    def get(path,who):
        with httpx.Client(trust_env=False,timeout=10) as h:
            return h.get(base+path,headers={"X-LawVN-Demo-Account":who}).raise_for_status().json()
    data=get("/api/b03/state","admin")
    expected=len(data["skills"])
    sources=[x for x in data["learning_sources"] if x["owner"]=="A" and x["customer"]=="customer-x"]
    assert len(sources)==2 and not data["learning"]
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":base+"/?demo=admin&open=1&page=admin_skills"})
    wait("typeof demoId!=='undefined' && demoId==='admin' && currentPage==='admin_skills' && document.querySelectorAll('[data-skill-id]').length==="+str(expected),20)
    def text_click(t):
        e="[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==="+json.dumps(t)+")"
        wait("!!("+e+") && !("+e+").disabled")
        js("("+e+").click()")
    check("registry_without_specialty","!document.querySelector('.mg-shell select[aria-label=\"Chuyên môn\"]')")
    text_click("Upload Skill")
    wait("!!document.querySelector('dialog[open] input[type=file]')")
    check("admin_file_upload_restored","document.querySelector('dialog[open] input[type=file]').accept.includes('.md')")
    check("upload_without_specialty","!document.querySelector('dialog[open] select')")
    cdp("DOM.enable")
    doc=cdp("DOM.getDocument")["root"]["nodeId"]
    node=cdp("DOM.querySelector",{"nodeId":doc,"selector":"dialog[open] input[type=file]"})["nodeId"]
    cdp("DOM.setFileInputFiles",{"nodeId":node,"files":[str(root/"temp"/"upstream-docx-SKILL.md")]})
    wait("document.querySelector('[data-skill-preview]').innerText.includes('Đúng định dạng Agent Skills')",20)
    check("actual_anthropic_preview","document.querySelector('[data-skill-preview]').innerText.includes('docx')")
    shot("01_admin_upload_no_specialty")
    text_click("Hủy")
    text_click("Learning Agent")
    wait("document.querySelectorAll('[data-learning-source]').length===2")
    check("actual_case_history_inventory","[...document.querySelectorAll('[data-learning-source]')].every(x=>!x.checked)")
    check("no_default_learning","document.querySelector('[data-learning-run]').disabled")
    click('[data-learning-source]')
    check("select_one_case","document.querySelectorAll('[data-learning-source]:checked').length===1 && !document.querySelector('[data-learning-run]').disabled")
    js("document.querySelectorAll('[data-learning-source]')[1].click()")
    check("select_multiple_cases","document.querySelectorAll('[data-learning-source]:checked').length===2")
    js("document.querySelectorAll('[data-learning-source]')[1].click()")
    check("deselect_one_case","document.querySelectorAll('[data-learning-source]:checked').length===1")
    check("transfer_target_select","!!document.querySelector('select[aria-label=\"Luật sư nhận kinh nghiệm\"]')")
    js("document.querySelector('select[aria-label=\"Luật sư nhận kinh nghiệm\"]').value='B'")
    shot("02_selected_history_transfer")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.4)
    check("responsive_selection","document.documentElement.scrollWidth<=innerWidth+2 && document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    shot("03_mobile_learning")
    js("setTheme('dark')")
    check("dark_theme","document.documentElement.getAttribute('data-theme')==='dark'")
    shot("04_mobile_learning_dark")
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":base+"/?demo=dev&open=1&page=dev_skills"})
    wait("typeof demoId!=='undefined' && demoId==='dev' && currentPage==='dev_skills' && !!document.querySelector('[data-skill-id]')")
    check("coder_no_upload","![...document.querySelectorAll('button')].some(b=>b.innerText.trim()==='Upload Skill')")
    text_click("Learning Agent")
    wait("document.querySelector('.mg-shell').innerText.includes('Chưa có lượt học được yêu cầu')")
    check("coder_no_learning_dispatch","!document.querySelector('[data-learning-run]')")
    assert get("/api/b03/state","admin")==data

finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
