"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-skill-admin-only-browser"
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
    data=get("/api/manage/state","admin")
    agent=next(x for x in data["agents"] if x["owner"]=="A" and not x["fixed"])
    url=base+"/?demo=admin&open=1&page=admin_skills"
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":url})
    wait("typeof demoId!=='undefined' && demoId==='admin' && currentPage==='admin_skills' && !!document.querySelector('[data-skill-id]')",20)
    def text_click(t):
        e="[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==="+json.dumps(t)+")"
        wait("!!("+e+") && !("+e+").disabled")
        js("("+e+").click()")
    check("admin_no_upload","![...document.querySelectorAll('button')].some(b=>b.innerText.trim()==='Upload Skill')")
    text_click("Tạo Skill")
    wait("!!document.querySelector('dialog[open]')")
    check("admin_text_editor_no_file","!document.querySelector('dialog[open] input[type=file]') && !!document.querySelector('dialog[open] textarea')")
    text_click("Hủy")
    click('[data-skill-id]')
    check("existing_md_export_preserved","[...document.querySelectorAll('button')].some(b=>b.innerText.trim()==='Tải SKILL.md')")
    shot("01_admin_catalog")
    cdp("Page.navigate",{"url":base+"/?demo=admin&open=1&page=admin_workforce&entity="+agent["id"]})
    wait("typeof demoId!=='undefined' && demoId==='admin' && currentPage==='admin_workforce' && !!document.querySelector('.mg-shell')",20)
    text_click("Kỹ năng")
    check("admin_assign_only","[...document.querySelectorAll('button')].some(b=>b.innerText.trim()==='Cấp Skill') && ![...document.querySelectorAll('button')].some(b=>b.innerText.trim()==='Upload Skill')")
    shot("02_admin_agent")
    cdp("Page.navigate",{"url":base+"/?demo=lawyer-a&open=1&page=lawyer_bots&entity="+agent["id"]})
    wait("typeof demoId!=='undefined' && demoId==='lawyer-a' && currentPage==='lawyer_bots' && !!document.querySelector('.mg-shell')",20)
    text_click("Kỹ năng")
    check("lawyer_readonly","document.querySelector('.mg-shell').innerText.includes('Skill do Admin cấp') && ![...document.querySelectorAll('button')].some(b=>['Cấp Skill','Thu hồi skill','Upload Skill','Tạo Skill','Mở thư viện Skill'].includes(b.innerText.trim()))")
    check("lawyer_no_registry","!document.querySelector('[data-page=admin_skills]') && !document.querySelector('[data-page=dev_skills]')")
    shot("03_lawyer_readonly")

finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
