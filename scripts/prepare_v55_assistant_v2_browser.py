"""Browser checks: real workspace plus isolated DOM projection, no test case rows."""
from pathlib import Path
p=Path("scripts/test_v55_onboarding_browser.py")
s=p.read_text(encoding="utf-8")
a=s.index('    begin("lawyer")')
b=s.index("\nfinally:",a)
new=r'''
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    cdp("Page.navigate",{"url":"http://127.0.0.1:8766/?demo=lawyer-a&open=1"})
    wait("typeof demoId!=='undefined' && demoId==='lawyer-a' && !!document.querySelector('.mg-compose')")
    check("two_conversation_modes","document.querySelectorAll('.mg-chat-layout .mg-detail-tabs button').length===2")
    check("published_case_preserved","mgSnapshot.cases.length===1 && mgSnapshot.cases[0].status==='RELEASED'")
    js("mgSetAssistantMode('private');mgRefresh()")
    wait("!!document.querySelector('textarea[aria-label=\"Câu hỏi riêng\"]')")
    check("private_chat_available_after_release","!document.querySelector('.mg-compose textarea').disabled")
    check("private_chat_no_case_context","!document.querySelector('.mg-chat').innerText.includes('HoSo-KhachX') && !document.querySelector('.mg-chat').innerText.includes(mgSnapshot.cases[0].question)")
    check("no_approval_in_private_chat","![...document.querySelectorAll('.mg-shell button')].some(b=>b.textContent.includes('Duyệt và gửi'))")
    shot("01_private_chat_light")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.4)
    check("mobile_private_no_horizontal_overflow","document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    check("mobile_private_composer_visible","document.querySelector('.mg-compose').getBoundingClientRect().bottom<=document.querySelector('#mgMobileNav').getBoundingClientRect().top+2")
    shot("02_private_chat_mobile")
    js("setTheme('dark')")
    shot("03_private_chat_dark")
    # Isolated rendering contract. These illustrative tasks are never
    # submitted to the server, never recorded in PostgreSQL, never run.
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    js("setTheme('light');mgStop()")
    tasks=[
      {"stage":"TASK_01","title":"Xác định thông tin cần tra cứu","group":"Tra cứu và đối chiếu nguồn","wave":1,"agent_name":"Agent 1","status":"QUEUED","source_need":{"kind":"official_web","query":"Văn bản có hiệu lực năm 2026","status":"BLOCKED_NO_CONNECTOR","evidence_count":0}},
      {"stage":"TASK_02","title":"Đối chiếu yêu cầu tìm nguồn","group":"Tra cứu và đối chiếu nguồn","wave":1,"agent_name":"Agent 2","status":"QUEUED","source_need":{"kind":"official_web","query":"Ngày hiệu lực, văn bản thay thế","status":"BLOCKED_NO_CONNECTOR","evidence_count":0}},
      {"stage":"TASK_03","title":"Hậu kiểm","group":"Hậu kiểm","wave":2,"agent_name":"Agent 3","status":"QUEUED"},
      {"stage":"SYNTHESIZE","title":"Tổng hợp","group":"Tổng hợp","wave":3,"agent_name":"Trợ lý A","status":"QUEUED"},
    ]
    js("(()=>{const w=mgGroup('mg-shell');w.append(mgHead('Bố cục kế hoạch','Kiểm thử hiển thị độc lập - không phải lượt chạy thật','bot'),mgWaveGraph("+json.dumps(tasks,ensure_ascii=False)+"));$('workspacePage').replaceChildren(w)})()")
    check("two_agents_in_one_task_box","document.querySelector('.mg-branch[data-agents=\"2\"]').querySelectorAll('.mg-wave-worker').length===2")
    check("parallel_compatible_not_fake_parallel","document.querySelector('.mg-wave-label').innerText.includes('Worker hiện chạy tuần tự')")
    check("search_need_and_blocker_visible","document.querySelectorAll('.mg-lookup').length===2 && [...document.querySelectorAll('.mg-lookup')].every(x=>x.innerText.includes('Chưa tra cứu'))")
    check("dependency_waves_in_order","[...document.querySelectorAll('.mg-wave')].map(x=>x.dataset.wave).join(',')==='1,2,3'")
    shot("04_wave_layout_example_desktop")
    cdp("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    time.sleep(.4)
    check("mobile_wave_no_overflow","document.querySelector('.mg-shell').scrollWidth<=document.querySelector('.mg-shell').clientWidth+2")
    shot("05_wave_layout_example_mobile")
    cdp("Emulation.setDeviceMetricsOverride",{"width":1440,"height":900,"deviceScaleFactor":1,"mobile":False})
    fixture={"id":"render-only","question":"Năm 2026 có quy định lao động nào thay đổi không?","run":{"id":"render-only","approval_hash":"render-only","artifact":{"reply":"Chào anh/chị, tôi cần đối chiếu văn bản chính thức trước khi xác nhận những thay đổi cụ thể. Anh/chị đang quan tâm đến tiền lương, hợp đồng hay chế độ bảo hiểm?","internal_note":"Nội bộ: chưa kiểm chứng nguồn."}}}
    js("(()=>{const w=mgGroup('mg-shell');w.append(mgHead('Bố cục bản trả khách','Ví dụ kiểm thử giao diện, không phát hành','folder'),mgApproval("+json.dumps(fixture,ensure_ascii=False)+",()=>{}));$('workspacePage').replaceChildren(w)})()")
    check("customer_preview_question_and_answer","document.querySelector('.mg-customer-preview').innerText.includes('Năm 2026') && document.querySelector('.mg-customer-preview').innerText.includes('Chào anh/chị')")
    check("internal_note_separate_from_customer_preview","!document.querySelector('.mg-customer-preview').innerText.includes('Nội bộ:') && document.querySelector('.mg-detail').innerText.includes('Ghi chú nội bộ')")
    check("edit_draft_action_present","[...document.querySelectorAll('.mg-shell button')].some(b=>b.textContent.includes('Chỉnh sửa câu trả lời'))")
    shot("06_customer_draft_example")
'''
s=(s[:a]+new+s[b:]).replace('out=root/"artifacts"/"v55-onboarding"','out=root/"artifacts"/"v55-assistant-v2-browser"')
s=s.replace('    def shot(name):\n        cdp("Page.enable")','    def shot(name):\n        time.sleep(.36)\n        cdp("Page.enable")')
Path("scripts/test_v55_assistant_v2_browser.py").write_text(s,encoding="utf-8")
