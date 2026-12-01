"""Single assistant conversation and canonical local deep links."""
from pathlib import Path
import shutil
import time

base = Path("backend/app/legal_b")
backup = Path(r"E:\LawVN-Lab\backups") / ("v55-unified-ui-before-" + time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True, exist_ok=False)
p = base / "local_v55_management.js"
shutil.copy2(p, backup / p.name)
s = p.read_text(encoding="utf-8")

def one(old, new):
    global s
    if s.count(old) != 1:
        raise RuntimeError("Unexpected seam: " + old[:150])
    s = s.replace(old, new, 1)

one("let mgStreamAbort=null,mgStreamKey=null,mgAssistantMode=storage.getItem('mg-assistant-mode')==='private'?'private':'case';",
    "let mgStreamAbort=null,mgStreamKey=null;\nmgChatCase=demoParams.has('case')?(demoParams.get('case')==='none'?'':demoParams.get('case')):null;\nstorage.removeItem('mg-assistant-mode');")
a=s.index("function mgSetAssistantMode(")
b=s.index("function mgFilterState(",a)
s=s[:a]+r'''function mgSyncUrl(){
 if(!['admin','lawyer'].includes(demoAccount.role))return;
 const u=new URL(location.href);
 u.searchParams.set('demo',demoId);u.searchParams.set('open','1');u.searchParams.set('page',currentPage);
 for(const k of ['finish','choose','features','utm_source'])u.searchParams.delete(k);
 if(currentPage==='lawyer_assistant'&&mgChatCase!==null)u.searchParams.set('case',mgChatCase||'none');
 else u.searchParams.delete('case');
 if(mgSelected[currentPage])u.searchParams.set('entity',mgSelected[currentPage]);else u.searchParams.delete('entity');
 history.replaceState(null,'',u);
}
if(demoParams.get('entity')&&mgPageIds.includes(demoParams.get('page')))mgSelected[demoParams.get('page')]=demoParams.get('entity');
function mgGo(page,id=null){if(page==='lawyer_assistant'&&id)mgChatCase=id;mgSelected[page]=page==='lawyer_assistant'?null:id;mgAgentTab='info';mgCaseTab='tasks';switchPage(page)}
''' + s[b:]
one("const key=s.group||s.title||deskStages[s.stage]||s.stage;", "const key=(s.scope||'case')+'|'+(s.group||s.title||deskStages[s.stage]||s.stage);")
one("for(const [title,assignments] of groups){\n   const box=mgGroup('mg-branch',mgEl('strong',title));",
"""for(const [key,assignments] of groups){
   const cut=key.indexOf('|'),scope=key.slice(0,cut),title=key.slice(cut+1);
   const box=mgGroup('mg-branch',mgBetween(mgEl('strong',title),mgSub(scope==='lawyer'?'Cho luật sư':'Cho hồ sơ')));
   box.dataset.scope=scope;""")
one("s.stage==='SYNTHESIZE'?'headset':'bot'", "(s.agent||s.agent_id||'').startsWith('assistant-')?'headset':'bot'")
one(""" if(r.plan.private_note){
  const note=mgEl('details',undefined,'mg-detail');
  note.append(mgEl('summary','Yêu cầu ngoài hồ sơ · trao đổi nội bộ'),mgEl('div',r.plan.private_note,'mg-result'),
   mgButton('Mở trao đổi riêng',()=>{mgSetAssistantMode('private');mgGo('lawyer_assistant')}));
  card.append(note)
 }""",
""" if(r.plan_origin==='INSTRUCTION_REPAIR')card.append(mgSub('Bản hiệu chỉnh theo yêu cầu · Chưa thực thi'));
 if(r.plan.private_note)card.append(mgEl('p',r.plan.private_note,'mg-notice'));
 if(r.plan.requirements?.length){
  const exact=mgEl('details',undefined,'mg-detail');
  exact.append(mgEl('summary','Đối chiếu '+r.plan.requirements.length+' yêu cầu phân công'));
  for(const q of r.plan.requirements)exact.append(mgLine(q.text,'Đã ánh xạ: '+r.steps.filter(s=>s.covers?.includes(q.id)).map(s=>s.agent_name).join(', '),mgIcon('check')));
  card.append(exact)
 }""")
one("mgChatCase=c.id;mgSetAssistantMode('case');mgGo('lawyer_assistant')","mgGo('lawyer_assistant',c.id)")
one("  if(step.receipt&&!(r.plan&&step.stage==='PLAN'))d.append(mgEl('div',step.receipt.output,'mg-result'),", "  if(step.scope==='lawyer')d.append(mgSub('Kết quả cho luật sư · Không gửi khách'));\n  if(step.receipt&&!(r.plan&&step.stage==='PLAN'))d.append(mgEl('div',step.receipt.output,'mg-result'),")
a=s.index("function mgAssistant(wrap,data,full){")
b=s.index("function mgRecents(data){",a)
s=s[:a]+r'''function mgAssistant(wrap,data,full){
 const assistant=data.agents.find(a=>a.fixed);
 if(!assistant){wrap.append(mgEmpty('Chưa có trợ lý.'));return}
 const current=data.cases.find(c=>c.id===mgChatCase);
 wrap.append(mgHead(assistant.name,'Trợ lý cá nhân · '+demoAccount.name,'headset',mgButton('Làm mới',mgRefresh,false,'refresh')));
 const chat=mgCard(),info=mgCard('Nhân sự được cấp');
 chat.append(mgBetween(mgRow(mgAvatar('headset',true),mgGroup('mg-info',mgEl('strong',assistant.name),mgSub('Orchestrator · Dahl')),mgIcon('lock')),mgStatus(assistant.status)));
 const cases=[...data.cases].sort((a,b)=>b.created-a.created);
 const sel=mgSelect([['','Không gắn hồ sơ'],...cases.map(c=>[c.id,c.case_code+(c.status==='RELEASED'?' · Đã trả khách':'')])],current?.id||'','Ngữ cảnh hồ sơ');
 sel.className='mg-input';sel.onchange=()=>{mgChatCase=sel.value;mgSyncUrl();mgRefresh()};
 chat.append(wfField('Ngữ cảnh đang làm việc',sel));
 const transcript=mgGroup('mg-chat');transcript.setAttribute('aria-label','Hội thoại với trợ lý');
 const entries=[];
 if(current){
  const caseBlock=mgGroup('mg-stack',mgGroup('mg-reply',mgRow(mgIcon('folder'),mgEl('strong',mgCustomer(current.customer))),mgEl('p',current.question)));
  const r=full?.run;
  if(r){
   caseBlock.append(mgEl('div',r.instruction,'mg-bubble'));
   if(r.orchestrator){
    if(r.plan)caseBlock.append(mgGroup('mg-reply',mgRow(mgIcon('headset'),mgEl('strong',assistant.name)),mgPlanCard(full,mgRefresh)));
    else caseBlock.append(mgGroup('mg-reply',mgSub(r.status==='RUNNING'||r.status==='QUEUED'?'Trợ lý đang lập kế hoạch…':r.error||mgLabels[r.status]||r.status)));
   }else caseBlock.append(mgEl('p','Lượt xử lý trước khi có trợ lý cố định. Kết quả được giữ nguyên.','mg-notice'));
   caseBlock.append(mgProgress(current.done,current.total),mgRunOutput(full,false));
   if(r.status==='WAITING_APPROVAL')caseBlock.append(mgApproval(full,mgRefresh));
  }else caseBlock.append(mgSub('Bạn có thể giao nhiệm vụ cho trợ lý ngay tại đây.'));
  entries.push({at:r?.created||current.created,node:caseBlock});
 }
 for(const t of data.private_chat||[]){
  const reply=mgGroup('mg-reply',mgRow(mgIcon('headset'),mgEl('strong',assistant.name)));
  if(t.status==='COMPLETED')reply.append(mgEl('p',t.answer));
  else reply.append(mgStatus(t.status),mgSub(t.error||'Đang chờ kết quả từ Dahl…'));
  entries.push({at:t.created,node:mgGroup('mg-stack',mgEl('div',t.question,'mg-bubble'),reply)})
 }
 if(!entries.length)transcript.append(mgGroup('mg-reply',mgEl('strong','Bạn muốn tôi làm gì?'),mgSub('Hỏi trực tiếp hoặc giao nhiệm vụ cho các Agent được cấp.')));
 for(const e of entries.sort((a,b)=>a.at-b.at))transcript.append(e.node);
 chat.append(transcript);
 requestAnimationFrame(()=>{if(transcript.isConnected)transcript.scrollTop=transcript.scrollHeight});
 const busy=(data.private_chat||[]).some(t=>['QUEUED','RUNNING'].includes(t.status));
 const input=mgEl('textarea');input.placeholder='Hỏi hoặc giao việc cho '+assistant.name+'…';input.maxLength=2000;input.setAttribute('aria-label','Yêu cầu cho trợ lý');input.disabled=busy;
 const draftKey='mg-unified-draft';input.value=storage.getItem(draftKey)||'';input.oninput=()=>storage.setItem(draftKey,input.value);
 let rid=crypto.randomUUID();
 const send=mgButton('Gửi',async()=>{
  if(!input.value.trim())throw Error('Nhập yêu cầu');
  await mgApi('assistant/message',{instruction:input.value,request_id:rid,case_id:current?.id||null,
   replace_plan_hash:full?.status==='WAITING_PLAN'?full.run.plan_hash:null});
  storage.removeItem(draftKey);input.value='';await mgRefresh()
 },true,'arrowup');send.disabled=busy;
 input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&!send.disabled){e.preventDefault();send.click()}});
 chat.append(mgGroup('mg-compose',input,mgBetween(mgSub('Dahl · Duyệt trước khi gửi khách'),send)));
 chat.append(mgSub('Nguồn ngoài chưa kết nối. Không tự mở rộng quyền Agent.'));
 for(const a of data.agents.filter(x=>!x.fixed)){
  const line=mgLine(a.name,data.categories[a.category],mgStatus(a.status),'bot');line.onclick=()=>mgGo('lawyer_bots',a.id);line.style.cursor='pointer';info.append(line)
 }
 if(data.agents.length===1)info.append(mgEmpty('Chưa được cấp Agent chuyên môn.'));
 if(current)info.append(mgCard('Tiến độ hồ sơ',mgProgress(current.done,current.total),mgTaskList(current.steps,false)));
 wrap.append(mgGroup('mg-chat-layout',chat,info))
}
''' + s[b:]
one("for(const c of data.cases.slice(0,5)){", "for(const c of [...data.cases].sort((a,b)=>b.created-a.created).slice(0,5)){")
one("b.onclick=()=>mgGo(prefs.role==='admin'?'admin_desk':'lawyer_queue',c.id);","b.onclick=()=>mgGo(prefs.role==='admin'?'admin_desk':'lawyer_assistant',c.id);")
one("""  if(page==='lawyer_assistant'&&mgAssistantMode==='case'){
   mgChatCase=data.cases.find(c=>c.id===mgChatCase)?.id||data.cases[0]?.id||null;
   if(mgChatCase)full=await deskApi('cases/'+mgChatCase)""", """  if(page==='lawyer_assistant'){
   if(mgChatCase!==''&&!data.cases.some(c=>c.id===mgChatCase)){
    mgChatCase=[...data.cases].filter(c=>c.status!=='RELEASED').sort((a,b)=>b.created-a.created)[0]?.id||'';
   }
   if(mgChatCase)full=await deskApi('cases/'+mgChatCase);
   mgSyncUrl()""")
one("mgSelected[page],mgChatCase,mgAssistantMode,data.private_chat","mgSelected[page],mgChatCase,data.private_chat")
a=s.index("function mgPrivateChat(")
s=s[:a].rstrip()+"\n"
assert "mgAssistantMode" not in s and "mgSetAssistantMode" not in s and "Trao đổi riêng" not in s
p.write_text(s,encoding="utf-8")
print("UNIFIED_UI_OK",backup)
