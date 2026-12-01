"""V5.5 assistant conversation and plan visualization additions."""
from pathlib import Path
import shutil
import time
base = Path("backend/app/legal_b")
backup = Path(r"E:\LawVN-Lab\backups") / ("v55-assistant-ui-before-" + time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True, exist_ok=False)
p = base / "local_v55_management.js"
shutil.copy2(p, backup / p.name)
s = p.read_text(encoding="utf-8")

def one(old, new):
    global s
    if s.count(old) != 1:
        raise RuntimeError("Unexpected seam: " + old[:150])
    s = s.replace(old, new, 1)

one("let mgStreamAbort=null,mgStreamKey=null;", "let mgStreamAbort=null,mgStreamKey=null,mgAssistantMode='case';")
one("function mgGo(page,id=null){mgSelected[page]=id;", "function mgGo(page,id=null){if(page==='lawyer_assistant'&&id){mgChatCase=id;mgAssistantMode='case'}mgSelected[page]=id;")
one("  if(t.error)info.append(mgSub(t.error));", "  if(t.source_need&&t.source_need.kind!=='none')info.append(mgLookup(t.source_need));\n  if(t.error)info.append(mgSub(t.error));")
a=s.index("function mgApproval(c,reload){")
b=s.index("function mgRunOutput(",a)
s=s[:a]+r'''const mgSourceLabels={official_web:'Nguồn chính thức bên ngoài',legal_corpus:'Kho pháp luật',user_document:'Tài liệu được cung cấp'};
function mgLookup(need){
 const box=mgGroup('mg-lookup',mgRow(mgIcon('search'),mgEl('strong','Cần tra cứu: '+(mgSourceLabels[need.kind]||need.kind))));
 if(need.query)box.append(mgSub(need.query));
 box.append(mgSub(need.status==='BLOCKED_NO_CONNECTOR'?'Chưa kết nối công cụ · Chưa tra cứu':need.status==='NOT_REQUIRED'?'Không yêu cầu nguồn':need.status));
 return box
}
function mgWaveGraph(steps){
 const host=mgGroup('mg-wavegraph');
 const work=steps.filter(s=>s.stage!=='PLAN');
 if(!work.length)return mgEmpty('Chưa có kế hoạch phân công.');
 const waves=new Map();
 let previous=0;
 for(const s of work){
  const wave=s.wave??previous+1;previous=wave;
  if(!waves.has(wave))waves.set(wave,[]);
  waves.get(wave).push(s)
 }
 for(const [wave,rows] of waves){
  const node=mgGroup('mg-wave');node.dataset.wave=wave;
  node.append(mgBetween(mgEl('strong',rows.some(s=>s.stage==='SYNTHESIZE')?'Tổng hợp':'Giai đoạn '+wave),mgSub(rows.filter(s=>s.status==='COMPLETED').length+'/'+rows.length+' hoàn thành')));
  if(rows.length>1)node.append(mgEl('p','Có thể chạy song song · Worker hiện chạy tuần tự','mg-wave-label'));
  const groups=new Map();
  for(const s of rows){
   const key=s.group||s.title||deskStages[s.stage]||s.stage;
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push(s)
  }
  const branch=mgGroup('mg-branches');
  for(const [title,assignments] of groups){
   const box=mgGroup('mg-branch',mgEl('strong',title));
   box.dataset.agents=String(assignments.length);
   const workers=mgGroup('mg-wave-workers');
   for(const s of assignments){
    const agent=s.agent_name||s.agent||s.agent_id;
    const tile=mgGroup('mg-wave-worker',mgBetween(mgRow(mgAvatar(s.stage==='SYNTHESIZE'?'headset':'bot'),mgEl('strong',agent)),mgStatus(s.status)));
    if(s.title&&s.title!==title)tile.append(mgSub(s.title));
    if(s.source_need&&s.source_need.kind!=='none')tile.append(mgLookup(s.source_need));
    workers.append(tile)
   }
   box.append(workers);branch.append(box)
  }
  node.append(branch);host.append(node);
  if(wave!==[...waves.keys()].at(-1))host.append(mgEl('div','↓','mg-wave-arrow'))
 }
 return host
}
function mgApproval(c,reload){
 const r=c.run,artifact=r.artifact;
 const card=mgCard('Bản trả lời cho khách',
  mgGroup('mg-customer-preview',mgSub('Câu hỏi của khách'),mgEl('p',c.question),mgSub('Nội dung khách sẽ nhận'),mgEl('div',artifact.reply,'mg-result')));
 card.append(mgEl('p','Nội bộ · Chưa đối chiếu nguồn chính thức. Luật sư kiểm tra và sửa trước khi gửi.','mg-notice'));
 if(artifact.internal_note){const notes=mgEl('details',undefined,'mg-detail');notes.append(mgEl('summary','Ghi chú nội bộ (khách không thấy)'),mgEl('div',artifact.internal_note,'mg-result'));card.append(notes)}
 const edit=mgButton('Chỉnh sửa câu trả lời',()=>mgDialog('Chỉnh sửa bản trả khách',body=>{
  const answer=wfText(artifact.reply,true);answer.style.minHeight='230px';body.append(wfField('Nội dung khách sẽ nhận',answer));
  return async()=>{await mgApi('cases/'+c.id+'/reply',{run_id:r.id,sha256:r.approval_hash,reply:answer.value});showToast('Đã lưu phiên bản mới')}
 },'Lưu phiên bản'),'','pen');
 card.append(mgRow(edit,mgButton('Duyệt và gửi khách',async()=>{if(!confirm('Gửi đúng nội dung trong bản xem trước cho khách?'))return;await deskApi('cases/'+c.id+'/decision',{run_id:r.id,sha256:r.approval_hash,action:'approve'});await reload()},true,'check'),
 mgButton('Yêu cầu làm lại',async()=>{if(!confirm('Từ chối bản hiện tại để giao việc lại?'))return;await deskApi('cases/'+c.id+'/decision',{run_id:r.id,sha256:r.approval_hash,action:'reject'});await reload()})));
 return card
}
function mgPlanCard(c,reload){
 const r=c.run,card=mgCard('Kế hoạch của trợ lý',mgEl('div',r.plan.summary,'mg-result'));
 if(r.plan.private_note){
  const note=mgEl('details',undefined,'mg-detail');
  note.append(mgEl('summary','Yêu cầu ngoài hồ sơ · trao đổi nội bộ'),mgEl('div',r.plan.private_note,'mg-result'),
   mgButton('Mở trao đổi riêng',()=>{mgAssistantMode='private';mgRefresh()}));
  card.append(note)
 }
 if(!r.plan_schema||r.plan_schema<2)card.append(mgSub('Kế hoạch cũ · Chưa ghi nhận nhu cầu tra cứu theo từng nhiệm vụ.'));
 card.append(mgWaveGraph(r.steps));
 if(r.status==='WAITING_PLAN'){
  card.append(mgRow(mgButton('Xác nhận kế hoạch',async()=>{await mgApi('cases/'+c.id+'/plan',{run_id:r.id,sha256:r.plan_hash,action:'confirm'});await reload()},true,'check'),mgButton('Điều chỉnh',async()=>{await mgApi('cases/'+c.id+'/plan',{run_id:r.id,sha256:r.plan_hash,action:'reject'});await reload()})));
 }
 return card
}
''' + s[b:]
one(" const content=mgCard('Nhiệm vụ',mgTaskList(c.steps,false));"," const content=mgCard('Nhiệm vụ',mgWaveGraph(c.steps));")
one("if(lawyer)overview.append(mgButton('Trao đổi với trợ lý',()=>{mgChatCase=c.id;mgGo('lawyer_assistant')},true,'chat'));", "if(lawyer)overview.append(mgButton('Trao đổi với trợ lý',()=>{mgChatCase=c.id;mgAssistantMode='case';mgGo('lawyer_assistant')},true,'chat'));")
one(" const sel=mgSelect(data.cases.map(c=>[c.id,c.case_code]),current?.id,'Hồ sơ đang trao đổi');", """ chat.append(mgTabs([['case','Hồ sơ'],['private','Trao đổi riêng']],mgAssistantMode,id=>{mgAssistantMode=id;mgRefresh()}));
 if(mgAssistantMode==='private'){mgPrivateChat(chat,info,wrap,data,assistant);return}
 const sel=mgSelect(data.cases.map(c=>[c.id,c.case_code]),current?.id,'Hồ sơ đang trao đổi');""")
one(" const locked=!current||!full||['QUEUED','RUNNING','WAITING_PLAN','WAITING_APPROVAL','RELEASED'].includes(full.status);", " const locked=!current||!full||['QUEUED','RUNNING','WAITING_PLAN','WAITING_APPROVAL','RELEASED'].includes(full.status);")
one(" input.placeholder=locked?", " input.placeholder=locked?") if " input.placeholder=locked?" in s else None
one("  if(page==='lawyer_assistant'){\n   mgChatCase=data.cases", "  if(page==='lawyer_assistant'&&mgAssistantMode==='case'){\n   mgChatCase=data.cases")
one("  const signature=JSON.stringify([data.agents,data.lawyers,data.cases,full,page,mgSelected[page],mgChatCase]);","  const signature=JSON.stringify([data.agents,data.lawyers,data.cases,full,page,mgSelected[page],mgChatCase,mgAssistantMode,data.private_chat]);")
one("if(r.status==='RELEASED'&&full.delivery)transcript.append(mgCard('Đã gửi khách',mgEl('div',full.delivery.reply,'mg-result')));","if(r.status==='RELEASED'&&full.delivery)transcript.append(mgEl('p','Hồ sơ đã trả khách. Muốn hỏi việc khác, chuyển sang Trao đổi riêng.','mg-notice'));")
s+=r'''
function mgPrivateChat(chat,info,wrap,data,assistant){
 const turns=data.private_chat||[];
 const transcript=mgGroup('mg-chat');transcript.setAttribute('aria-label','Trao đổi riêng với trợ lý');
 if(!turns.length)transcript.append(mgGroup('mg-reply',mgEl('strong','Bạn muốn hỏi gì?'),mgSub('Hội thoại riêng không liên quan đến hồ sơ khách hàng.')));
 for(const t of turns){
  transcript.append(mgEl('div',t.question,'mg-bubble'));
  const reply=mgGroup('mg-reply',mgRow(mgIcon('headset'),mgEl('strong',assistant.name)));
  if(t.status==='COMPLETED')reply.append(mgEl('p',t.answer),mgSub(t.receipt?.elapsed_ms==null?'Dahl':'Dahl · '+(t.receipt.elapsed_ms/1000).toFixed(2)+' s'));
  else reply.append(mgStatus(t.status),t.error?mgSub(t.error):null||mgSub('Đang chờ kết quả thật từ Dahl…'));
  transcript.append(reply)
 }
 chat.append(transcript);
 requestAnimationFrame(()=>{if(transcript.isConnected)transcript.scrollTop=transcript.scrollHeight});
 const busy=turns.some(t=>['QUEUED','RUNNING'].includes(t.status));
 const input=mgEl('textarea');input.placeholder='Hỏi bất kỳ điều gì với '+assistant.name+'...';input.setAttribute('aria-label','Câu hỏi riêng');input.maxLength=2000;input.disabled=busy;
 const draftKey='mg-private-draft';input.value=storage.getItem(draftKey)||'';input.oninput=()=>storage.setItem(draftKey,input.value);
 const rid=crypto.randomUUID(),send=mgButton('Gửi',async()=>{if(!input.value.trim())throw Error('Nhập câu hỏi');await mgApi('assistant/chat',{instruction:input.value,request_id:rid});storage.removeItem(draftKey);input.value='';await mgRefresh()},true,'arrowup');send.disabled=busy;
 chat.append(mgGroup('mg-compose',input,mgBetween(mgSub('Trao đổi riêng · Không gửi khách'),send)),mgSub('Dahl · Chưa có công cụ tìm kiếm ngoài. Không nhập dữ liệu nhạy cảm.'));
 info.replaceChildren(mgEl('h2','Không gian riêng'),mgLine('Tách khỏi hồ sơ','Không giao nhiệm vụ hoặc phát hành cho khách',null,'lock'),mgLine('Nguồn ngoài','Chưa kết nối công cụ tra cứu',null,'search'),mgLine('Hồ sơ đang quản lý',String(data.cases.length),mgButton('Mở hồ sơ',()=>mgGo('lawyer_queue')),'folder'));
 wrap.append(mgGroup('mg-chat-layout',chat,info))
}
'''
p.write_text(s,encoding="utf-8")
p=base/"local_v55_management.css"
shutil.copy2(p,backup/p.name)
s=p.read_text(encoding="utf-8")
s+='''
/* Plan nodes are grouped by dependency wave, not animation or inferred execution. */
.mg-wavegraph{display:grid;gap:8px}
.mg-wave{border:1px solid var(--line);border-radius:14px;padding:12px;background:var(--bg);display:grid;gap:9px}
.mg-wave-arrow{text-align:center;color:var(--muted);line-height:1.25;font-size:20px}
.mg-wave-label{margin:0;color:var(--muted);font-size:12px}
.mg-branches,.mg-wave-workers{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,205px),1fr));gap:8px}
.mg-branch{background:var(--panel);border:1px solid var(--line);padding:10px;border-radius:11px;display:grid;gap:10px;overflow-wrap:anywhere}
.mg-branch>strong{font-size:14px;font-weight:600}
.mg-wave-worker{background:var(--bg);border:1px solid var(--line);border-radius:9px;padding:10px;display:grid;gap:6px}
.mg-wave-worker .mg-avatar{height:28px;width:28px}.mg-wave-worker .mg-avatar .icon{height:16px;width:16px}
.mg-lookup{background:var(--soft);border-radius:8px;padding:8px;display:grid;gap:5px;color:var(--text);font-size:12px;overflow-wrap:anywhere}
.mg-lookup .icon{height:15px;width:15px}.mg-lookup strong{font-size:12px}
.mg-customer-preview{border:1px solid var(--line);border-radius:12px;padding:12px;display:grid;gap:5px}
.mg-customer-preview p{margin:0 0 9px;line-height:1.55;overflow-wrap:anywhere}
.mg-customer-preview .mg-result{font-size:14px;line-height:1.7}
.mg-chat-layout>.mg-card:first-child>.mg-detail-tabs{margin:0;flex:none}
@media(max-width:840px){
 .mg-branches,.mg-wave-workers{grid-template-columns:1fr}
 .mg-wave{padding:9px}.mg-branch{padding:8px}
 .mg-chat-layout>.mg-card:first-child{height:calc(100dvh - 225px);min-height:430px}
 .mg-chat-layout>.mg-card:first-child>.mg-detail-tabs button{padding:7px 10px}
 .mg-chat-layout>.mg-card:first-child>.mg-compose textarea{min-height:48px}
}
'''
p.write_text(s,encoding="utf-8")
print("ASSISTANT_V2_UI_OK",backup)
