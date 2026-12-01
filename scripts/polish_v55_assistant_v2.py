from pathlib import Path
base=Path("backend/app/legal_b")
p=base/"local_management.py"
s=p.read_text(encoding="utf-8")
s=s.replace('Literal["none", "official_web", "legal_corpus", "user_document"]','Literal["none", "official_web", "external_web", "legal_corpus", "user_document"]')
s=s.replace('source chỉ nhận none, official_web, legal_corpus, user_document.','source chỉ nhận none, official_web, external_web, legal_corpus, user_document.')
s=s.replace('"Nếu cần thông tin hiện hành','"Nếu cần thông tin hiện hành')
old='''            if t.source != "none" and not t.search_query.strip():
                t.search_query = t.title'''
new='''            # The planner may omit a source. Explicit search intent must
            # still remain visible, without claiming a retrieval happened.
            if t.source == "none" and candidates_for_source.get(t.agent_id) == "research" and re.search(
                r"tra cứu|tìm kiếm|tìm nguồn|văn bản.*hiệu lực|nguồn.*chính thức", t.title+" "+t.instruction, re.I
            ):
                t.source = "official_web"
            if t.source != "none" and not t.search_query.strip():
                t.search_query = t.title'''
assert s.count(old)==1
s=s.replace(old,new)
old='''        previous = 0
        used = set()'''
assert s.count(old)==1
s=s.replace(old,'''        previous = 0
        used = set()
        candidates_for_source = {a["id"]: a["category"] for a in r["candidates"]}''')
s=s.replace('r"bản ghi chú trình|\\[chưa đối chiếu văn bản"', 'r"bản ghi chú trình|kết quả cuối\\s*[-–:]|\\[chưa đối chiếu văn bản"')
compile(s,str(p),"exec");p.write_text(s,encoding="utf-8")
p=base/"local_v55_management.js";s=p.read_text(encoding="utf-8")
s=s.replace("mgAssistantMode='case';","mgAssistantMode=storage.getItem('mg-assistant-mode')==='private'?'private':'case';",1)
s=s.replace("function mgGo(page,id=null){if(page==='lawyer_assistant'&&id){mgChatCase=id;mgAssistantMode='case'}","function mgSetAssistantMode(mode){mgAssistantMode=mode;storage.setItem('mg-assistant-mode',mode)}\nfunction mgGo(page,id=null){if(page==='lawyer_assistant'&&id){mgChatCase=id;mgSetAssistantMode('case')}")
s=s.replace("official_web:'Nguồn chính thức bên ngoài',legal_corpus:", "official_web:'Nguồn chính thức bên ngoài',external_web:'Web bên ngoài',legal_corpus:")
s=s.replace("mgButton('Mở trao đổi riêng',()=>{mgAssistantMode='private';mgRefresh()})","mgButton('Mở trao đổi riêng',()=>{mgSetAssistantMode('private');mgGo('lawyer_assistant')})")
s=s.replace("mgChatCase=c.id;mgAssistantMode='case';mgGo('lawyer_assistant')","mgChatCase=c.id;mgSetAssistantMode('case');mgGo('lawyer_assistant')")
s=s.replace("id=>{mgAssistantMode=id;mgRefresh()}","id=>{mgSetAssistantMode(id);mgRefresh()}")
s=s.replace("t.error?mgSub(t.error):null||mgSub('Đang chờ kết quả thật từ Dahl…')","t.error?mgSub(t.error):mgSub('Đang chờ kết quả thật từ Dahl…')")
p.write_text(s,encoding="utf-8")
print("SOURCE_FALLBACK_AND_PRIVATE_MODE_OK")
