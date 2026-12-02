/* B02 case desk mounted in original V5.5 navigation. All content is text nodes. */
let deskSelected=null,deskGeneration=0,deskAbort=null,deskListTimer=null;
const deskStates={UNASSIGNED:'Chờ phân công',RECEIVED:'Đã tiếp nhận',QUEUED:'Đang chờ worker',RUNNING:'Đang xử lý',WAITING_APPROVAL:'Chờ luật sư duyệt',IN_REVIEW:'Đang được xử lý',RELEASED:'Đã trả khách',FAILED:'Lỗi',UNKNOWN:'Chưa rõ kết quả',CANCELLED:'Đã thu hồi quyền',REJECTED:'Yêu cầu làm lại'};
const deskStages={PLAN:'Lập kế hoạch',EXECUTE:'Thực thi',REVIEW:'Kiểm tra chéo',SYNTHESIZE:'Tổng hợp & đề nghị duyệt'};
const deskLabel=x=>deskStates[x]||x;
const deskStepLabel=x=>({QUEUED:'Chờ chạy',RUNNING:'Đang chạy',COMPLETED:'Hoàn thành',FAILED:'Thất bại',SKIPPED:'Bỏ qua — chưa chạy',CANCELLED:'Đã hủy',UNKNOWN:'Chưa rõ kết quả'}[x]||x);
const deskName=id=>id?.startsWith('agent-')?'Agent '+Number(id.slice(6)):id||'';
function deskPre(text){const p=wfEl('div',text);Object.assign(p.style,{whiteSpace:'pre-wrap',overflowWrap:'anywhere',lineHeight:'1.65',padding:'8px 0'});return p}
async function deskApi(path,body){
 const response=await demoFetch('/api/desk/'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const x=await response.json();if(!response.ok)throw Error(typeof x.detail==='string'?x.detail:JSON.stringify(x.detail||x));return x
}
function deskOpen(id){deskSelected=id;renderDesk($('workspacePage'))}
function deskStatus(c){return wfTag(deskLabel(c.status))}
let deskSearchState={query:'',tags:{}};
function deskList(cases){
 const card=wfCard(prefs.role==='customer'?'Hồ sơ của tôi':prefs.role==='admin'?'Hồ sơ toàn hệ thống':'Hàng đợi của '+demoAccount.name);
 const results=mgGroup('mg-stack');
 const opts=[...(prefs.role==='customer'?[]:tagLawyers([...new Set(cases.map(c=>c.lawyer))])),...tagCases(cases)];
 const paint=()=>{
  results.replaceChildren();
  const rows=cases.filter(c=>tagFilter(deskSearchState,{lawyer:c.lawyer,case:c.id})&&tagFold([c.case_code,c.question,c.reply,lawyerLabel(c.lawyer)].filter(Boolean).join(' ')).includes(tagFold(deskSearchState.query)));
  for(const c of rows){
   const d=wfEl('div',undefined,'role-list-item');
   d.append(wfFlex(deskStatus(c),wfEl('strong',c.case_code),prefs.role==='customer'?wfEl('span','Bộ phận tư vấn','role-muted'):wfEl('span',lawyerLabel(c.lawyer),'role-muted')),wfEl('p',c.question),wfButton('Mở hồ sơ',()=>deskOpen(c.id),true));
   results.append(d);
  }
  if(!rows.length)results.append(mgEmpty(cases.length?'Không có kết quả phù hợp.':'Chưa có hồ sơ. Gửi câu hỏi từ tài khoản khách hàng.'));
 };
 card.append(tagSearch(deskSearchState,opts,prefs.role==='customer'?'Tìm hồ sơ, từ khóa…':'Tìm luật sư, hồ sơ, từ khóa…',paint),results);paint();return card
}
function deskStart(c,bots){
 const card=wfCard('Giao việc dài hạn');
 card.append(wfEl('p','Chọn ba Agent khác nhau. Vai trò lập kế hoạch, thực thi, kiểm tra chỉ áp dụng cho hồ sơ này; không thay đổi personality của Agent.','role-muted'));
 const active=bots.filter(b=>b.active&&b.active_runs===0);
 if(active.length<3){
  card.append(wfEl('p','Cần ít nhất 3 Agent được Quản lý cấp và đang rảnh. Chuyển sang Quản lý → Nhân sự AI để phân công.','notice'));
  return card;
 }
 const items=active.map(b=>[b.id,b.name]),plan=wfSelect(items,active[0].id),execute=wfSelect(items,active[1].id),review=wfSelect(items,active[2].id);
 plan.id='deskPlanner';execute.id='deskExecutor';review.id='deskReviewer';
 const inst=wfText('Agent lập kế hoạch, Agent thực thi theo kế hoạch, Agent kiểm tra chéo và gửi nhận xét về Agent lập kế hoạch. Sau đó tổng hợp và hỏi tôi có gửi khách không.',true);
 inst.id='deskInstruction';
 const request=crypto.randomUUID();
 const g=wfEl('div',undefined,'two-col');
 g.append(wfField('Planner',plan),wfField('Executor',execute),wfField('Reviewer',review));
 card.append(g,wfField('Yêu cầu điều phối',inst),wfEl('p','Dahl · GLM-5.3-Flash. Nội dung câu hỏi và yêu cầu được lọc thông tin nhận dạng trước khi gửi.','role-muted'),wfButton('Giao việc và chạy 3 Agent',async()=>{
  if(new Set([plan.value,execute.value,review.value]).size!==3)throw Error('Chọn 3 Agent khác nhau.');
  await deskApi('cases/'+c.id+'/start',{planner:plan.value,executor:execute.value,reviewer:review.value,instruction:inst.value,request_id:request});
  showToast('Đã giao công việc, có thể rời màn hình.');deskOpen(c.id)
 },true));
 return card
}
function deskRenderProgress(host,c){
 host.replaceChildren();
 const r=c.run;if(!r){host.append(wfEl('p','Chưa giao Agent.','role-muted'));return}
 const h=wfFlex(wfEl('strong','Lần xử lý '+c.attempt_no),deskStatus(c),wfTag('Dahl'));
 host.append(h);
 const graph=wfEl('div');Object.assign(graph.style,{display:'grid',gridTemplateColumns:'repeat(4,minmax(125px,1fr))',gap:'8px',overflowX:'auto',margin:'12px 0'});
 for(const step of r.steps){
  const d=wfEl('div',undefined,'surface-card');d.style.padding='12px';d.dataset.stage=step.stage;
  d.append(wfEl('strong',deskName(step.agent)),wfEl('p',deskStages[step.stage]),wfTag(deskStepLabel(step.status)));
  if(step.receipt?.elapsed_ms!=null)d.append(wfEl('p',step.receipt.elapsed_ms+' ms','role-muted'));
  graph.append(d)
 }
 host.append(graph);
 for(const step of r.steps){
  if(step.status==='QUEUED'||step.status==='SKIPPED')continue;
  const card=wfCard(deskName(step.agent)+' · '+deskStages[step.stage]);
  card.append(wfTag(deskStepLabel(step.status)));
  if(step.error){
   const detail=step.diagnostic||r.diagnostic;
   const payment=detail?.http_status===402||step.error.includes('HTTP 402');
   card.append(wfEl('p',payment?'Dahl HTTP 402 — quota hoặc thanh toán chưa đáp ứng.':step.error,'notice'));
   card.append(wfEl('p','Lỗi tại '+deskStages[step.stage]+' · '+deskName(step.agent)+' · Lần thử '+step.attempt+'. Các bước phụ thuộc chưa được thực hiện.','role-muted'));
   card.append(wfDetails('Chi tiết kỹ thuật',{run_id:r.id,assignment_id:step.id,stage:step.stage,agent:step.agent,attempt:step.attempt,provider:'Dahl',model:r.profiles?.[step.agent]||null,http_status:detail?.http_status??(payment?402:null),code:detail?.code||(payment?'DAHL_PAYMENT_REQUIRED':'HISTORICAL_ERROR'),elapsed_ms:detail?.elapsed_ms??null,finish_reason:detail?.finish_reason??null,requested_max_tokens:detail?.requested_max_tokens??null,completion_tokens:detail?.completion_tokens??null,reasoning_tokens:detail?.reasoning_tokens??null,final_content_chars:detail?.final_content_chars??null,original_error:step.error,automatic_retry:false,fallback:false}));
  }
  if(step.receipt){
   card.append(deskPre(step.receipt.output),wfDetails('Model receipt · token và thời gian',{...step.receipt,output:undefined}));
   if(step.stage==='REVIEW')card.append(wfEl('p','Nhận xét được đưa vào context của '+deskName(r.agents[0])+' ở bước tổng hợp.','role-muted'));
  }
  host.append(card)
 }
 if(r.error&&!r.steps.some(step=>step.error))host.append(wfEl('p',r.error,'notice'));
 if(c.suggestions?.length){
  const sg=wfCard('Gợi ý thao tác tiếp theo');
  c.suggestions.forEach(t=>sg.append(wfEl('p',t)));
  host.append(sg)
 }
 if(r.status==='WAITING_APPROVAL'){
  const a=wfCard(deskName(r.agents[0])+' — Bạn có muốn gửi câu trả lời cho khách không?');
  a.id='deskApproval';
  a.append(wfEl('p','Luật sư cần kiểm tra nguồn pháp luật hiện hành trước khi duyệt.','notice'),deskPre(r.artifact.reply),wfDetails('Version / SHA-256',{run_id:r.id,artifact_id:r.artifact.id,sha256:r.approval_hash}));
  if(prefs.role==='lawyer'){
   a.append(wfFlex(wfButton('Duyệt và gửi khách',async()=>{
      if(!confirm('Xác nhận gửi bản trả lời đã kiểm tra cho khách?'))return;
      await deskApi('cases/'+c.id+'/decision',{run_id:r.id,sha256:r.approval_hash,action:'approve'});showToast('Đã trả khách');deskOpen(c.id)
   },true),wfButton('Không duyệt / làm lại',async()=>{
      await deskApi('cases/'+c.id+'/decision',{run_id:r.id,sha256:r.approval_hash,action:'reject'});deskOpen(c.id)
   })));
   const output=wfEl('div');
   a.append(wfButton('Gợi ý hỏi thêm',async()=>{
      const v=await deskApi('cases/'+c.id+'/suggest',{run_id:r.id});
      output.replaceChildren(wfEl('p',v.suggestion||'Không có câu gợi ý phù hợp.'),wfDetails('Biên nhận gợi ý',v.receipt));
   }),output)
  }
  host.append(a)
 }
 if(c.delivery)host.append(wfEl('p','Đã gửi câu trả lời được duyệt cho khách hàng.','notice'));
}
async function deskStream(cid,token,host,initial){
 let cursor=initial.cursor||0,abort=new AbortController();deskAbort=abort;
 while(token===deskGeneration&&!abort.signal.aborted&&['lawyer_queue','admin_desk'].includes(currentPage)){
  try{
   const response=await demoFetch('/api/desk-stream/'+cid+'?after='+cursor,{signal:abort.signal});
   if(!response.ok||!response.body)throw Error('Event stream unavailable');
   const reader=response.body.getReader(),decoder=new TextDecoder();let buf='';
   for(;;){
    const chunk=await reader.read();if(chunk.done)break;
    if(abort.signal.aborted||token!==deskGeneration){await reader.cancel();return}
    buf+=decoder.decode(chunk.value,{stream:true});let i,changed=false;
    while((i=buf.indexOf('\n\n'))>=0){
     const part=buf.slice(0,i);buf=buf.slice(i+2);
     const id=Number((part.match(/^id: (\d+)$/m)||[])[1]),line=(part.match(/^data: (.*)$/m)||[])[1];
     if(!line||!id||id<=cursor)continue;
     const ev=JSON.parse(line);cursor=id;changed=true;
     const stream=$('deskEvents');
     if(stream&&!stream.querySelector('[data-seq="'+id+'"]')){const row=wfEl('div',id+' · '+ev.type+(ev.stepName?' · '+ev.stepName:ev.name?' · '+ev.name:''),'role-muted');row.dataset.seq=id;stream.append(row)}
    }
    if(changed){
     const fresh=await deskApi('cases/'+cid);
     if(token!==deskGeneration||abort.signal.aborted)return;
     deskRenderProgress(host,fresh);
     if(!['RUNNING','QUEUED'].includes(fresh.status)){await reader.cancel();return}
    }
   }
  }catch(e){if(abort.signal.aborted)return}
  if(!['lawyer_queue','admin_desk'].includes(currentPage))return;
  await new Promise(r=>setTimeout(r,700))
 }
}
async function renderDesk(p){
 const token=++deskGeneration;deskAbort?.abort();clearInterval(deskListTimer);
 p.replaceChildren();
 const wrap=wfEl('div',undefined,'content-wrap');wrap.style.maxWidth='1180px';
 const head=wfEl('div',undefined,'page-head'),title=wfEl('div');
 title.append(wfEl('h1',prefs.role==='admin'?'Hồ sơ & điều phối':prefs.role==='lawyer'?'Hàng đợi xử lý': 'Hồ sơ của tôi'),wfEl('p','Quản lý hồ sơ, phân công và theo dõi công việc.'));
 head.append(title,wfButton('Làm mới',()=>renderDesk(p)));wrap.append(head);p.append(wrap);
 try{
  const cases=await deskApi('cases');if(token!==deskGeneration||!['lawyer_queue','customer_cases','admin_desk'].includes(currentPage))return;
  const c=cases.find(x=>x.id===deskSelected);
  if(!c){
    deskSelected=null;wrap.append(deskList(cases));
    return
  }
  const q=wfCard(c.case_code);
  q.append(wfFlex(deskStatus(c),wfTag(prefs.role==='customer'?'Bộ phận tư vấn':lawyerLabel(c.lawyer)),wfButton('Về hàng đợi',()=>{deskSelected=null;renderDesk(p)})),deskPre(c.question));
  wrap.append(q);
  if(prefs.role==='customer'){
   const result=wfCard(c.reply?'Câu trả lời đã được luật sư duyệt':'Tiến độ hồ sơ');
   result.append(deskPre(c.reply||(c.status==='UNASSIGNED'?'Yêu cầu đã được gửi, đang chờ phân công luật sư.':'Hồ sơ đã được tiếp nhận. Nội dung nội bộ của các Agent sẽ không hiển thị ở đây.')));
   if(c.delivery_id)result.append(wfEl('small','Đã tiếp nhận câu trả lời của luật sư.'));
   wrap.append(result);
   deskListTimer=setInterval(async()=>{if(token!==deskGeneration||currentPage!=='customer_cases'){clearInterval(deskListTimer);return}try{const latest=await deskApi('cases/'+c.id);if(latest.status!==c.status)renderDesk(p)}catch(e){}},3000);
   return
  }
  const r=c.run;
  if(prefs.role==='lawyer'&&(!r||['FAILED','UNKNOWN','CANCELLED','REJECTED'].includes(r.status))){
    const w=await wfApi('state');if(token!==deskGeneration)return;
    wrap.append(deskStart(c,w.bots))
  }
  const progress=wfCard('Tiến độ và trao đổi Agent');wrap.append(progress);deskRenderProgress(progress,c);
  if(r){
   const ev=wfCard('Sự kiện của lần xử lý hiện tại');
   const log=wfEl('div');log.id='deskEvents';log.style.maxHeight='240px';log.style.overflow='auto';
   const data=await deskApi('cases/'+c.id+'/events?after=0');
   for(const row of data.events.filter(row=>row.run_id===r.id))log.append(wfEl('div',row.seq+' · '+row.event.type+(row.event.stepName?' · '+row.event.stepName:row.event.name?' · '+row.event.name:''),'role-muted'));
   const collapse=wfEl('details');collapse.append(wfEl('summary','Nhật ký kỹ thuật · lần '+c.attempt_no),log);ev.append(collapse);wrap.append(ev);
   if(['QUEUED','RUNNING'].includes(c.status)){
     // Start at the cursor from the snapshot so events after snapshot can
     // trigger a fresh projection even if the first replay was delayed.
     deskStream(c.id,token,progress,c)
   }
  }
 }catch(e){if(token===deskGeneration)wrap.append(wfEl('p',e.message,'notice'))}
}
