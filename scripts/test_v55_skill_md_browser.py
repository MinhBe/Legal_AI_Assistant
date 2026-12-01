"""Exercise V5.5 onboarding in an isolated real Chrome profile."""
import subprocess, time, json, base64, uuid
from pathlib import Path
import httpx
from websockets.sync.client import connect

root=Path(r"E:\LawVN-Lab")
out=root/"artifacts"/"v55-skill-md-browser"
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
    def text_click(t):
        e="[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==="+json.dumps(t)+")"
        wait("!!("+e+") && !("+e+").disabled")
        js("("+e+").click()")
    text_click("Upload Skill")
    wait("!!document.querySelector('dialog[open] input[type=file]')")
    check("file_input_accepts_md","document.querySelector('dialog[open] input[type=file]').accept.includes('.md')")
    check("save_requires_preview","[...document.querySelectorAll('dialog[open] button')].find(b=>b.innerText.trim()==='Lưu nháp').disabled")
    cdp("DOM.enable")
    doc=cdp("DOM.getDocument")["root"]["nodeId"]
    node=cdp("DOM.querySelector",{"nodeId":doc,"selector":"dialog[open] input[type=file]"})["nodeId"]
    cdp("DOM.setFileInputFiles",{"nodeId":node,"files":[str(root/"temp"/"upstream-docx-SKILL.md")]})
    wait("document.querySelector('[data-skill-preview]').innerText.includes('Đúng định dạng Agent Skills')",20)
    check("actual_file_preview","document.querySelector('[data-skill-preview]').innerText.includes('docx')")
    check("save_unlocked_after_validation","![...document.querySelectorAll('dialog[open] button')].find(b=>b.innerText.trim()==='Lưu nháp').disabled")
    check("actual_md_body_visible","document.querySelector('.skill-md-editor').value.startsWith('---')")
    shot("01_upload_preview")
    js("(()=>{let a=document.querySelector('.skill-md-editor');a.value='# Invalid';a.dispatchEvent(new Event('input'))})()")
    check("edit_invalidates_preview","[...document.querySelectorAll('dialog[open] button')].find(b=>b.innerText.trim()==='Lưu nháp').disabled")
    text_click("Xem trước")
    wait("document.querySelector('[data-skill-preview]').innerText.includes('Thiếu YAML')")
    check("invalid_file_feedback","document.querySelector('[data-skill-preview]').innerText.includes('Thiếu YAML')")
    text_click("Hủy")
    text_click("Tạo Skill")
    wait("!!document.querySelector('.skill-md-editor') && document.querySelector('.skill-md-editor').value.includes('name: legal-review')")
    text_click("Xem trước")
    wait("document.querySelector('[data-skill-preview]').innerText.includes('Đúng định dạng Agent Skills')")
    check("generated_template_valid","document.querySelector('.skill-md-editor').value.startsWith('---'+String.fromCharCode(10))")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.4)
    check("mobile_dialog_width","document.querySelector('dialog[open]').getBoundingClientRect().width<=innerWidth && document.documentElement.scrollWidth<=innerWidth+2")
    shot("02_mobile_template")
    text_click("Hủy")
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    click('[data-skill-id=b03-source-verification]')
    wait("document.querySelector('.skill-split').innerText.includes('Tải SKILL.md')")
    check("generated_file_download_button","[...document.querySelectorAll('button')].some(b=>b.innerText.trim()==='Tải SKILL.md')")
    text_click("Chỉnh sửa")
    wait("!!document.querySelector('.skill-md-editor') && document.querySelector('.skill-md-editor').value.includes('name: lawvn-b03-source-verification')")
    check("edit_full_document","document.querySelector('.skill-md-editor').value.includes('description:')")
    text_click("Hủy")
    text_click("Tải phiên bản mới")
    wait("!!document.querySelector('dialog[open] input[type=file]')")
    check("revision_file_upload","document.querySelector('dialog[open]').innerText.includes('Phiên bản mới giữ nguyên name')")
    text_click("Hủy")
    check("no_test_skill_imported","document.querySelectorAll('[data-skill-id]').length===8")
    cdp("Page.navigate",{"url":"http://127.0.0.1:8766/?demo=dev&open=1&page=dev_skills"})
    wait("typeof demoId!=='undefined' && demoId==='dev' && document.querySelectorAll('[data-skill-id]').length===8")
    check("coder_read_only","![...document.querySelectorAll('button')].some(b=>b.innerText.trim()==='Upload Skill')")
    click('[data-skill-id=b03-source-verification]')
    check("coder_document_download","[...document.querySelectorAll('button')].some(b=>b.innerText.trim()==='Tải SKILL.md')")
    shot("03_coder_document")

finally:
 p.terminate()
 try:p.wait(timeout=5)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 (out/"receipt.json").write_text(json.dumps({"browser":"isolated Chrome CDP","checks":checks,"passed":len(checks)},ensure_ascii=False,indent=2),encoding="utf-8")
 print("CHECKS",len(checks),flush=True)
