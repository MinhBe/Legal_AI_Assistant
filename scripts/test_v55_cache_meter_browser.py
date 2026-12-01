"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-cache-meter-browser"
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
    wait("typeof demoId!=='undefined' && demoId==='admin' && currentPage==='admin_usage' && !!document.querySelector('[data-cache-benchmark]')",20)
    check("actual_runtime_totals_preserved","document.querySelector('[data-usage-page]').innerText.includes('40.555') && document.querySelector('[data-usage-page]').innerText.includes('26.519')")
    check("runtime_coverage_explicit","document.querySelector('.usage-cache-grid').innerText.includes('Read coverage: 0/30') && document.querySelector('.usage-cache-grid').innerText.includes('Write coverage: 0/30')")
    check("benchmark_measured_write","document.querySelector('[data-cache-benchmark]').innerText.includes('13.824') && document.querySelector('[data-cache-benchmark]').innerText.includes('98.669')")
    check("benchmark_denominators","document.querySelector('[data-cache-benchmark]').innerText.includes('Read: 2/12') && document.querySelector('[data-cache-benchmark]').innerText.includes('N/A 10')")
    check("benchmark_not_agent_cost","document.querySelector('[data-cache-benchmark]').innerText.includes('không cộng vào thống kê Agent')")
    js("document.querySelector('[data-cache-benchmark]').scrollIntoView({block:'center'})")
    shot("01_admin_cache_benchmark")
    click('[data-cache-benchmark] > details > summary')
    check("twelve_real_calls","document.querySelectorAll('.usage-benchmark-calls tbody tr').length===12")
    check("admin_no_raw_provider","!document.querySelector('[data-cache-benchmark] .audit-json')")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.4)
    check("mobile_width_contained","document.documentElement.scrollWidth<=innerWidth+2 && document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    js("document.querySelector('[data-cache-benchmark]').scrollIntoView({block:'start'})")
    shot("02_admin_mobile_cache")
    js("setTheme('dark')")
    check("dark_theme","document.documentElement.getAttribute('data-theme')==='dark'")
    shot("03_admin_mobile_dark")
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":base+"/?demo=dev&open=1&page=dev_usage"})
    wait("typeof demoId!=='undefined' && demoId==='dev' && !!document.querySelector('[data-cache-benchmark] .audit-json')")
    check("coder_provider_fields","document.querySelector('[data-cache-benchmark] .audit-json').textContent.includes('created_cache_tokens')")
    check("coder_original_report_hash","document.querySelector('[data-cache-benchmark] .audit-json').textContent.includes('41fcb1918a15643765c1e9240d12ce7f3c22513752c9a20cd3b1b8cd44c873d0')")
    click('.usage-calls button')
    wait("[...document.querySelectorAll('[data-usage-page] .mg-card')].some(x=>x.innerText.includes('Trường provider read / write'))")
    check("coder_per_request_cache_details","[...document.querySelectorAll('[data-usage-page] .mg-card')].some(x=>x.innerText.includes('Trường provider read / write')&&x.innerText.includes('Cảnh báo dữ liệu'))")
    cdp("Page.navigate",{"url":base+"/?demo=lawyer-a&open=1&page=admin_usage"})
    wait("typeof demoId!=='undefined' && demoId==='lawyer-a' && !!document.querySelector('.mg-shell')")
    check("lawyer_usage_hidden","!document.querySelector('[data-usage-page]') && !document.querySelector('[data-cache-benchmark]')")

finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
