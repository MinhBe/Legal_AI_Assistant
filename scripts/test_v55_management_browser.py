"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-management-browser"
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

    def nav(page):
        click('[data-page="'+page+'"]')
        wait("document.querySelector('.mg-shell')?.dataset.mgPage==="+json.dumps(page))
    def login(id):
        cdp("Page.navigate",{"url":"http://127.0.0.1:8766/?demo="+id+"&open=1"})
        wait("typeof demoId!=='undefined' && demoId==="+json.dumps(id)+" && !document.getElementById('app').classList.contains('hide') && !!document.querySelector('.mg-shell[data-mg-page]')",20)
    def text_click(t,scope=".mg-shell"):
        expr="[...document.querySelectorAll("+json.dumps(scope+" button")+")].find(b=>b.textContent.trim()==="+json.dumps(t)+")"
        wait("!!("+expr+")")
        js("("+expr+").click()")
    def width_check(name):
        check(name,"document.documentElement.scrollWidth<=innerWidth+2 && document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    login("admin")
    nav("admin_workforce")
    check("admin_three_distinct_tabs","['admin_workforce','admin_lawyers','admin_desk'].every(p=>!!document.querySelector('[data-page='+p+']'))")
    check("agent_grid_actual_data","document.querySelectorAll('.mg-tile[data-entity-id]').length===9 && document.querySelector('.mg-stats').innerText.includes('13')")
    width_check("desktop_agent_overview_no_overflow")
    shot("01_admin_agents_light")
    text_click("T\u1ea1o Agent")
    wait("!!document.querySelector('dialog[open]')")
    check("create_agent_specialty_and_count","!!document.querySelector('dialog input[type=number]') && [...document.querySelectorAll('dialog select option')].some(x=>x.value==='research')")
    js("document.querySelector('dialog').close()")
    click('[data-entity-id="agent-01"]')
    wait("!!document.querySelector('.mg-detail-tabs')")
    check("agent_detail_tabs","document.querySelectorAll('.mg-detail-tabs button').length===5")
    text_click("K\u1ef9 n\u0103ng")
    check("admin_skill_controls","[...document.querySelectorAll('.mg-shell button')].some(b=>b.textContent.includes('Th\u00eam skill'))")
    shot("02_admin_agent_skills_light")
    nav("admin_lawyers")
    check("three_lawyer_cards","document.querySelectorAll('.mg-tile[data-entity-id]').length===3")
    shot("03_admin_lawyers_light")
    click('[data-entity-id="A"]')
    wait("!!document.querySelector('.mg-three')")
    check("lawyer_detail_team_case","document.querySelector('.mg-three').innerText.includes('HoSo-KhachX-235804-301126') && document.querySelector('.mg-three').innerText.includes('Agent 1')")
    check("admin_read_only_detail","!document.querySelector('.mg-compose') && ![...document.querySelectorAll('.mg-shell button')].some(b=>b.textContent.includes('Duy\u1ec7t v\u00e0 g\u1eedi'))")
    width_check("desktop_lawyer_detail_no_overflow")
    shot("04_admin_lawyer_detail_light")
    nav("admin_desk")
    check("one_real_case","document.querySelectorAll('.mg-tile[data-entity-id]').length===1 && document.querySelector('.mg-tile').innerText.includes('HoSo-KhachX-235804-301126')")
    shot("05_admin_cases_light")
    click('.mg-tile[data-entity-id]')
    wait("!!document.querySelector('.mg-split')")
    check("case_progress_four_of_four","document.querySelector('.mg-track').getAttribute('aria-valuenow')==='4' && document.querySelector('.mg-track').getAttribute('aria-valuemax')==='4'")
    shot("06_admin_case_detail_light")
    js("setTheme('dark')")
    check("dark_mode","document.documentElement.getAttribute('data-theme')==='dark'")
    shot("07_admin_case_detail_dark")
    nav("admin_workforce")
    js("mgGo('admin_workforce')")
    wait("document.querySelectorAll('.mg-tile[data-entity-id]').length===9")
    shot("08_admin_agents_dark")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    js("setTheme('light')")
    check("mobile_bottom_navigation","getComputedStyle(document.getElementById('mgMobileNav')).display!=='none' && document.querySelectorAll('#mgMobileNav button').length===3")
    wait("document.querySelector('.sidebar').getBoundingClientRect().right<=1")
    check("mobile_sidebar_closed","document.querySelector('.sidebar').getBoundingClientRect().right<=1")
    width_check("mobile_agent_overview_no_overflow")
    shot("09_admin_agents_mobile")
    click('[data-entity-id="assistant-a"]')
    wait("!!document.querySelector('.mg-detail-tabs')")
    check("fixed_assistant_no_config_action","![...document.querySelectorAll('.mg-shell button')].some(b=>b.textContent.includes('C\u1ea5u h\u00ecnh & ph\u00e2n c\u00f4ng'))")
    width_check("mobile_agent_detail_no_overflow")
    shot("10_admin_assistant_detail_mobile")
    js("mgGo('admin_lawyers')")
    wait("document.querySelectorAll('.mg-tile[data-entity-id]').length===3")
    width_check("mobile_lawyers_no_overflow")
    shot("11_admin_lawyers_mobile")
    click('[data-entity-id="A"]')
    wait("!!document.querySelector('.mg-three')")
    width_check("mobile_lawyer_detail_no_overflow")
    shot("12_admin_lawyer_detail_mobile")
    js("mgGo('admin_desk')")
    wait("document.querySelectorAll('.mg-tile[data-entity-id]').length===1")
    width_check("mobile_case_list_no_overflow")
    shot("13_admin_cases_mobile")
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    login("lawyer-a")
    nav("lawyer_assistant")
    check("assistant_chat_exists","!!document.querySelector('.mg-compose') && !!document.querySelector('.mg-chat')")
    check("existing_result_approval_not_replaced","document.querySelector('.mg-compose textarea').disabled && [...document.querySelectorAll('.mg-chat button')].some(b=>b.textContent.includes('Duy\u1ec7t v\u00e0 g\u1eedi'))")
    width_check("desktop_assistant_no_overflow")
    shot("14_lawyer_assistant_light")
    nav("lawyer_bots")
    check("lawyer_four_personnel_no_create","document.querySelectorAll('.mg-tile[data-entity-id]').length===4 && ![...document.querySelectorAll('.mg-shell button')].some(b=>b.textContent.includes('T\u1ea1o Agent'))")
    shot("15_lawyer_agents_light")
    nav("lawyer_queue")
    check("lawyer_one_case","document.querySelectorAll('.mg-tile[data-entity-id]').length===1")
    click('.mg-tile[data-entity-id]')
    wait("!!document.querySelector('.mg-split')")
    check("lawyer_case_has_approval","[...document.querySelectorAll('.mg-shell button')].some(b=>b.textContent.includes('Duy\u1ec7t v\u00e0 g\u1eedi'))")
    shot("16_lawyer_case_light")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    js("mgGo('lawyer_assistant')")
    wait("!!document.querySelector('.mg-compose')")
    width_check("mobile_assistant_no_overflow")
    check("mobile_composer_visible","document.querySelector('.mg-compose').getBoundingClientRect().bottom<=document.querySelector('#mgMobileNav').getBoundingClientRect().top+2")
    shot("17_lawyer_assistant_mobile")
    js("setTheme('dark')")
    shot("18_lawyer_assistant_mobile_dark")

finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
