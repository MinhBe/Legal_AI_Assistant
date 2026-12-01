"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-onboarding"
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
    begin("lawyer")
    check("lawyer_feature_options","!!document.querySelector('[data-feature=lawyer_bots]') && !!document.querySelector('[data-feature=lawyer_queue]') && !document.querySelector('[data-feature=calc]')")
    shot("01_lawyer_features")
    click('[data-feature="lawyer_bots"]')
    click('[data-act="identity"]')
    check("lawyer_abc_identity_after_features","step==='identity' && document.querySelectorAll('[data-demo-id]').length===3 && !!document.querySelector('[data-demo-id=lawyer-c]') && !document.querySelector('[data-demo-id=customer-x]')")
    check("identity_must_be_chosen","document.querySelector('[data-demo-finish]').disabled")
    shot("02_lawyer_identity")
    click('[data-demo-id="lawyer-c"]')
    click('[data-demo-finish]')
    wait("typeof demoId!=='undefined' && demoId==='lawyer-c' && !document.getElementById('app').classList.contains('hide')",20)
    check("lawyer_c_selected_workspace","prefs.role==='lawyer' && currentPage==='lawyer_bots' && prefs.features.includes('lawyer_bots') && document.getElementById('accountToggle').textContent.includes('C')")
    shot("03_lawyer_c")
    begin("customer")
    check("customer_feature_options","!!document.querySelector('[data-feature=contract]') && !!document.querySelector('[data-feature=watch]') && !document.querySelector('[data-feature=lawyer_bots]')")
    click('[data-feature="contract"]')
    click('[data-act="identity"]')
    check("customer_xyz_identity_after_features","step==='identity' && document.querySelectorAll('[data-demo-id]').length===3 && !!document.querySelector('[data-demo-id=customer-y]') && !document.querySelector('[data-demo-id=lawyer-a]')")
    shot("04_customer_identity")
    click('[data-demo-id="customer-y"]')
    click('[data-demo-finish]')
    wait("typeof demoId!=='undefined' && demoId==='customer-y' && !document.getElementById('app').classList.contains('hide')",20)
    check("customer_y_selected_workspace","prefs.role==='customer' && currentPage==='contract' && prefs.features.includes('contract')")
    check("account_preferences_are_separate","JSON.parse(localStorage.getItem('lawvn-demo:lawyer-c:lawvn-preferences')).features.includes('lawyer_bots') && JSON.parse(localStorage.getItem('lawvn-demo:customer-y:lawvn-preferences')).features.includes('contract')")
    shot("05_customer_y")
    begin("admin")
    check("admin_feature_options","!!document.querySelector('[data-feature=admin_workforce]')")
    click('[data-feature="admin_workforce"]')
    click('[data-act="identity"]')
    check("admin_single_identity","document.querySelectorAll('[data-demo-id]').length===1 && !document.querySelector('[data-demo-finish]').disabled")
    click('[data-demo-finish]')
    wait("typeof demoId!=='undefined' && demoId==='admin' && !document.getElementById('app').classList.contains('hide')",20)
    check("admin_workforce_open","currentPage==='admin_workforce' && prefs.role==='admin'")
    shot("06_admin")
finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
