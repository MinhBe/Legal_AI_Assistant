"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-unified-v3-browser"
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
    url="http://127.0.0.1:8766/?demo=lawyer-a&open=1&utm_source=chatgpt.com"
    cid="04562b61dbe04fa0b6d325abba929a41"
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":url})
    wait("typeof demoId!=='undefined' && demoId==='lawyer-a' && !!document.querySelector('.mg-compose') && !!document.querySelector('.mg-wave')")
    check("original_link_opens_latest_case","mgChatCase==="+json.dumps(cid)+" && currentPage==='lawyer_assistant'")
    check("canonical_case_url","new URL(location.href).searchParams.get('case')==="+json.dumps(cid)+" && new URL(location.href).searchParams.get('page')==='lawyer_assistant'")
    check("single_composer_no_mode_tabs","document.querySelectorAll('.mg-compose textarea').length===1 && document.querySelectorAll('.mg-chat-layout>.mg-card>.mg-detail-tabs').length===0")
    check("all_nine_assignments","document.querySelectorAll('.mg-wave-worker').length===9 && document.querySelectorAll('.mg-wave').length===5")
    check("two_research_scopes","document.querySelectorAll('.mg-branch[data-scope=lawyer]').length>=3 && document.querySelectorAll('.mg-branch[data-scope=case]').length>=3")
    check("four_lookup_requirements","document.querySelectorAll('.mg-wavegraph .mg-lookup').length===4")
    check("final_agent_3","[...document.querySelectorAll('.mg-wave-worker')].at(-1).innerText.includes('Agent 3')")
    check("one_chat_can_continue","!document.querySelector('.mg-compose textarea').disabled")
    shot("01_unified_latest_case_desktop")
    js("document.querySelector('.mg-chat').scrollTop=0")
    shot("02_unified_plan_desktop")
    cdp("Page.reload")
    wait("typeof mgChatCase!=='undefined' && mgChatCase==="+json.dumps(cid)+" && !!document.querySelector('.mg-wave')")
    check("reload_keeps_case","document.querySelectorAll('.mg-wave-worker').length===9")
    click('[data-page=lawyer_bots]')
    wait("currentPage==='lawyer_bots' && !!document.querySelector('.mg-tile')")
    check("agent_tab_navigates","new URL(location.href).searchParams.get('page')==='lawyer_bots'")
    click('[data-page=lawyer_queue]')
    wait("currentPage==='lawyer_queue' && !!document.querySelector('.mg-tile')")
    check("case_tab_navigates","new URL(location.href).searchParams.get('page')==='lawyer_queue'")
    click('[data-page=lawyer_assistant]')
    wait("currentPage==='lawyer_assistant' && !!document.querySelector('.mg-compose') && !!document.querySelector('.mg-wave')")
    check("assistant_tab_keeps_case","mgChatCase==="+json.dumps(cid))
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.5)
    check("mobile_no_overflow","document.documentElement.scrollWidth<=innerWidth+2 && document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    check("mobile_composer_visible","document.querySelector('.mg-compose').getBoundingClientRect().bottom<=document.querySelector('#mgMobileNav').getBoundingClientRect().top+2")
    shot("03_unified_mobile")
    js("setTheme('dark')")
    shot("04_unified_mobile_dark")
    js("setTheme('light')")
    sel="document.querySelector('.mg-chat-layout select')"
    js("(()=>{const s="+sel+";s.value='';s.dispatchEvent(new Event('change'))})()")
    wait("mgChatCase==='' && !!document.querySelector('.mg-compose') && !document.querySelector('.mg-wave') && !document.querySelector('.mg-compose textarea').disabled")
    check("no_case_chat_same_composer","!document.querySelector('.mg-compose textarea').disabled && !document.querySelector('.mg-wave')")
    check("no_case_url","new URL(location.href).searchParams.get('case')==='none'")
    shot("05_unified_no_case_mobile")
    js("(()=>{const s="+sel+";s.value="+json.dumps(cid)+";s.dispatchEvent(new Event('change'))})()")
    wait("mgChatCase==="+json.dumps(cid)+" && !!document.querySelector('.mg-wave')")
    check("case_switch_restores_plan","document.querySelectorAll('.mg-wave-worker').length===9")

finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
