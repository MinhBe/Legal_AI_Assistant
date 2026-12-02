let skillTagState={query:'',tags:{}};
/* B03 registry and learning, existing V5.5 tokens and DOM helpers. */
let skillGeneration=0,skillMode='catalog',skillQuery='',skillSelection=null;
const skillStatus={DRAFT:'Chờ duyệt',APPROVED:'Đã duyệt',ARCHIVED:'Đã lưu trữ',READY_FOR_ANALYSIS:'Sẵn sàng chọn',QUEUED:'Đang chờ',RUNNING:'Đang học',COMPLETED:'Đã phân tích',FAILED:'Lỗi',UNKNOWN:'Chưa rõ kết quả'};
function skillStop(){skillGeneration++}
function skillBadge(s){const e=mgStatus(s);e.textContent=skillStatus[s]||mgLabels[s]||s;return e}
async function skillApi(path,body){
 const r=await demoFetch('/api/b03/'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const d=await r.json();if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:JSON.stringify(d.detail||d));return d
}
function skillRefresh(){skillRender($('workspacePage'))}
function skillDialog(title,build,saveLabel='Lưu'){
 const d=mgEl('dialog',undefined,'mg-dialog'),body=mgGroup('mg-stack');
 d.append(mgEl('h2',title),body);const handler=build(body);
 d.append(mgBetween(mgButton('Hủy',()=>d.close()),mgButton(saveLabel,async()=>{await handler();d.close();skillRefresh()},true)));
 d.addEventListener('close',()=>d.remove(),{once:true});document.body.append(d);d.showModal()
}
async function skillDocument(s,revision){
 const r=await demoFetch('/api/b03/skills/'+s.id+'/document'+(revision?'?revision='+revision:''));
 if(!r.ok){const d=await r.json();throw Error(d.detail||'Không đọc được file Skill')}
 return {bytes:await r.arrayBuffer(),sha:r.headers.get('X-Skill-SHA256')}
}
function skillDownload(s,revision){
 return skillDocument(s,revision).then(doc=>{
  const blob=new Blob([doc.bytes],{type:'text/markdown;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');
  a.href=url;a.download='SKILL.md';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)
 })
}
async function skillMdApi(path,bytes,params){
 const r=await demoFetch('/api/b03/'+path+'?'+new URLSearchParams(params),{method:'POST',headers:{'Content-Type':'text/markdown;charset=utf-8'},body:bytes});
 const x=await r.json();if(!r.ok)throw Error(typeof x.detail==='string'?x.detail:JSON.stringify(x.detail||x));return x
}
const skillTemplate='---\nname: legal-review\ndescription: Kiểm tra bản nháp pháp lý khi cần hậu kiểm.\nmetadata:\n  lawvn-title: Hậu kiểm pháp lý\n  version: "1.0"\n---\n\n# Mục tiêu\n\nKiểm tra nội dung, căn cứ và dữ kiện.\n\n## Quy trình\n\n1. Xác định yêu cầu.\n2. Kiểm tra bằng chứng.\n3. Ghi lỗi và phần chưa kiểm chứng.\n\n## Đầu ra\n\nBáo cáo lỗi và đề xuất sửa.\n';
function skillEditor(data,s=null,upload=false){
 if(demoId!=='admin')return;
 const d=mgEl('dialog',undefined,'mg-dialog skill-md-dialog'),body=mgGroup('mg-stack');
 d.append(mgEl('h2',upload?(s?'Tải phiên bản mới':'Upload Skill'):(s?'Chỉnh sửa SKILL.md':'Tạo SKILL.md')),body);
 const file=mgEl('input');file.type='file';file.accept='.md,text/markdown';file.setAttribute('aria-label','Chọn file SKILL.md');
 const fileInfo=mgSub('Chọn file .md, UTF-8, tối đa 64 KiB');
 const drop=mgGroup('skill-drop',mgRow(mgIcon('file'),mgEl('strong','Kéo thả hoặc chọn SKILL.md')),file,fileInfo);
 const editor=wfText('',true);editor.classList.add('skill-md-editor');editor.setAttribute('aria-label','Nội dung SKILL.md');
 const report=mgGroup('mg-stack');report.dataset.skillPreview='1';
 let bytes=null,filename='SKILL.md',preview=null,generation=0;
 const save=mgButton('Lưu nháp',async()=>{
  if(!preview||!bytes)throw Error('Cần xem trước và kiểm tra file');
  const p={filename,file_sha256:preview.file_sha256};
  if(s){p.expected_revision=s.revision;p.expected_sha256=s.sha256}
  const result=await skillMdApi(s?'skills/'+s.id+'/import':'skills/import',bytes,p);
  skillSelection=result.id;skillMode='catalog';d.close();skillRefresh();showToast('Đã lưu SKILL.md')
 },true);
 save.disabled=true;
 const invalidate=()=>{generation++;preview=null;save.disabled=true;report.replaceChildren()};
 const showPreview=x=>{
  report.replaceChildren(mgCard('Xem trước',mgRow(mgIcon('check'),mgEl('strong','Đúng định dạng Agent Skills')),
   mgLine('name',x.frontmatter.name),mgLine('description',x.frontmatter.description),mgLine('File',x.filename+' · '+x.bytes+' byte'),mgSub('SHA-256: '+x.file_sha256)));
  if(x.frontmatter.license)report.append(mgLine('License',x.frontmatter.license));
  if(x.frontmatter.compatibility)report.append(mgLine('Compatibility',x.frontmatter.compatibility));
  if(x.frontmatter['allowed-tools'])report.append(mgLine('Khai báo tool',x.frontmatter['allowed-tools']));
  for(const w of x.warnings||[])report.append(mgEl('p',w,'mg-notice'));
  const full=mgEl('details',undefined,'mg-detail');full.append(mgEl('summary','Chỉ dẫn dùng khi chạy Agent'),mgEl('pre',x.content,'audit-json'));report.append(full)
 };
 async function validate(){
  if(!bytes)throw Error('Chọn hoặc nhập file SKILL.md trước');
  const g=++generation;preview=null;save.disabled=true;report.replaceChildren(mgSub('Đang kiểm tra YAML…'));
  try{const x=await skillMdApi('skills/preview',bytes,{filename});if(g!==generation||!d.open)return;preview=x;showPreview(x);save.disabled=false}
  catch(e){if(g===generation&&d.open)report.replaceChildren(mgEl('p',e.message,'mg-notice'));throw e}
 }
 async function choose(f){
  if(!f)return;invalidate();bytes=null;
  if(!f.name.toLowerCase().endsWith('.md')||f.size>65536||f.size===0){file.value='';fileInfo.textContent='Chỉ nhận file .md không rỗng, tối đa 64 KiB';return}
  const g=generation,raw=await f.arrayBuffer();if(g!==generation||!d.open)return;
  bytes=raw;filename=f.name;fileInfo.textContent=f.name+' · '+f.size+' byte';
  try{editor.value=new TextDecoder('utf-8',{fatal:true}).decode(raw)}catch(e){editor.value='';report.replaceChildren(mgEl('p','File không phải UTF-8','mg-notice'));return}
  try{await validate()}catch(e){}
 }
 editor.oninput=()=>{invalidate();bytes=new TextEncoder().encode(editor.value);filename='SKILL.md';fileInfo.textContent='Nội dung đã sửa · cần xem trước lại';file.value=''};
 file.onchange=()=>choose(file.files[0]);drop.ondragover=e=>{e.preventDefault();drop.classList.add('drag')};drop.ondragleave=()=>drop.classList.remove('drag');drop.ondrop=e=>{e.preventDefault();drop.classList.remove('drag');choose(e.dataTransfer.files[0])};
 const verify=mgButton('Xem trước',validate,false,'check');
 body.append(drop,wfField('SKILL.md',editor),report,mgSub(s?'Phiên bản mới giữ nguyên name; lưu nháp sẽ thu hồi quyền phiên bản cũ.':'Lưu file nháp, duyệt rồi mới cấp cho Agent. Không tự chạy script hoặc cấp tool.'));
 d.append(mgBetween(mgButton('Hủy',()=>d.close()),mgRow(verify,save)));d.addEventListener('close',()=>{generation++;d.remove()},{once:true});document.body.append(d);d.showModal();
 if(!upload){
  if(s){const g=generation;skillDocument(s).then(x=>{if(g!==generation||!d.open)return;bytes=x.bytes;editor.value=new TextDecoder('utf-8',{fatal:true}).decode(bytes);fileInfo.textContent='SKILL.md · v'+s.revision}).catch(e=>showToast(e.message))}
  else{editor.value=skillTemplate;bytes=new TextEncoder().encode(editor.value)}
 }
}
function skillAssign(s,data){
 skillDialog('Cấp '+s.name,body=>{
  const a=data.agents.filter(x=>!x.skill_ids.includes(s.id)&&(!s.scope_owner||x.owner===s.scope_owner));
  const sel=mgSelect(a.map(x=>[x.id,x.name+' · '+mgOwner(x.owner)]),undefined,'Agent');
  body.append(wfField('Chọn Agent',sel),mgSub('Phiên bản '+s.revision+' · Chỉ dẫn, không cấp công cụ'));
  if(!a.length)body.append(mgEmpty('Không có Agent phù hợp.'));
  return async()=>{const x=a.find(a=>a.id===sel.value);if(!x)throw Error('Chọn Agent');await mgApi('agents/'+x.id+'/grants',{skill_id:s.id,expected_epoch:x.epoch,enabled:true,skill_revision:s.revision,skill_sha256:s.sha256});showToast('Đã cấp Skill')}
 },'Cấp Skill')
}
function learningPicker(sources){
 const chosen=new Set(),owners=[...new Set(sources.map(s=>s.owner))].sort();
 const owner=mgSelect(owners.map(o=>[o,lawyerLabel(o)]),owners[0],'Luật sư nguồn');
 const customer=mgSelect([],undefined,'Khách hàng');
 const target=mgSelect(['A','B','C'].map(o=>[o,lawyerLabel(o)]),owner.value||'A','Luật sư nhận kinh nghiệm');
 const list=mgGroup('mg-stack'),count=mgSub('0 hồ sơ được chọn');
 const panel=mgCard('Chọn lịch sử để học',mgSub('Chỉ học các hồ sơ được đánh dấu. Không chuyển hồ sơ hoặc quyền dữ liệu.'));
 let busy=false;
 const run=mgButton('Chạy Learning Agent',async()=>{
  if(busy)return;
  const rows=sources.filter(s=>chosen.has(s.id)&&s.owner===owner.value&&s.customer===customer.value);
  if(!rows.length||rows.length>10)throw Error('Chọn từ 1 đến 10 hồ sơ');
  if(!confirm('Phân tích '+rows.length+' hồ sơ đã chọn bằng Dahl? Kết quả chỉ là đề xuất Skill.'))return;
  busy=true;run.disabled=true;
  try{
   const j=await skillApi('learning/select',{owner:owner.value,customer:customer.value,target_owner:target.value,request_id:crypto.randomUUID().replaceAll('-',''),sources:rows.map(s=>({source_id:s.id,evidence_hash:s.evidence_hash}))});
   skillSelection=j.id;skillRefresh();showToast('Đã xếp hàng lượt học')
  }finally{busy=false;run.disabled=chosen.size===0}
 },true,'bot');
 run.dataset.learningRun='1';
 function update(){count.textContent=chosen.size+' hồ sơ được chọn';run.disabled=busy||chosen.size===0||chosen.size>10}
 function draw(){
  list.replaceChildren();
  const rows=sources.filter(s=>s.owner===owner.value&&s.customer===customer.value);
  for(const s of rows){
   const input=mgEl('input');input.type='checkbox';input.checked=chosen.has(s.id);input.dataset.learningSource=s.id;input.setAttribute('aria-label','Chọn '+s.case_code);
   const label=mgEl('label',undefined,'learning-source');label.append(input,mgGroup('mg-info',mgEl('strong',s.case_code),mgSub(s.question_preview||''),mgSub(mgTime(s.delivery_at)+' · '+s.run_count+' lượt xử lý · '+s.task_count+' nhiệm vụ'),mgSub(s.evidence_count+' bằng chứng · '+s.human_edits+' lần sửa')));
   input.onchange=()=>{if(input.checked){if(chosen.size>=10){input.checked=false;showToast('Tối đa 10 hồ sơ mỗi lượt');return}chosen.add(s.id)}else chosen.delete(s.id);update()};
   list.append(label)
  }
  if(!rows.length)list.append(mgEmpty('Không có hồ sơ đã hoàn thành cho lựa chọn này.'));
  update()
 }
 function customers(){
  chosen.clear();
  const ids=[...new Set(sources.filter(s=>s.owner===owner.value).map(s=>s.customer).filter(Boolean))];
  customer.replaceChildren(...ids.map(id=>{const o=mgEl('option',mgCustomer(id));o.value=id;return o}));
  target.value=owner.value||'A';draw()
 }
 owner.onchange=customers;customer.onchange=()=>{chosen.clear();draw()};
 panel.append(mgGroup('learning-filters',wfField('Luật sư nguồn',owner),wfField('Khách hàng',customer),wfField('Chuyển giao cho',target)),list,mgBetween(count,run));
 customers();return panel
}
function skillCaseCard(j){
 const c=mgCard('Lịch sử Learning',mgRow(skillBadge(j.status),mgSub(j.evidence_count+' bằng chứng · '+j.human_edits+' lần sửa')));
 c.dataset.learningCase=j.id;
 c.append(mgSub('Lịch sử đã lưu. Quản lý chọn hồ sơ cần học; không tự chạy AI khi đóng hồ sơ.'));
 for(const p of j.proposals||[])c.append(mgLine(p.name,p.evidence_count+' bằng chứng'+(p.priority?' · AI đã xếp ưu tiên':''),p.draft_id?mgSub('Đã tạo nháp'):null,'check'));
 return c
}
function skillRender(host){
 const gen=++skillGeneration,admin=demoId==='admin',dev=demoId==='dev';
 if(!admin&&!dev){host.replaceChildren(mgEmpty('Không có quyền quản lý Skill'));return}
 const wrap=mgGroup('mg-shell');wrap.dataset.skillPage='1';
 host.replaceChildren(wrap);wrap.append(mgHead('Quản lý Skill',admin?'Thư viện kỹ năng, cấp quyền và đề xuất từ Learning Agent.':'Kiểm tra phiên bản, nguồn gốc và bằng chứng học.','layers',mgButton('Làm mới',skillRefresh,false,'refresh')));
 const content=mgGroup('mg-stack');wrap.append(content);content.append(mgSub('Đang tải PostgreSQL…'));
 const live=()=>gen===skillGeneration&&wrap.isConnected&&['admin_skills','dev_skills'].includes(currentPage);
 skillApi('state').then(data=>{
  if(!live())return;
  function paint(){
   content.replaceChildren(mgTabs([['catalog','Thư viện Skill'],['learning','Learning Agent'],['deleted','Agent đã xóa']],skillMode,mode=>{skillMode=mode;skillSelection=null;paint()}));
   if(skillMode==='catalog')catalog();
   else if(skillMode==='learning')learning();
   else{
    const c=mgCard('Agent đã xóa',mgSub('Không còn được phân công. Lịch sử vẫn được giữ.'));
    for(const a of data.deleted_agents)c.append(mgLine(a.name,a.id+' · '+mgTime(a.deleted_at),mgSub('Đã xóa'),'bot'));
    if(!data.deleted_agents.length)c.append(mgEmpty('Chưa có Agent bị xóa.'));
    content.append(c)
   }
  }
  function catalog(){
   content.append(mgStats([['Tổng Skill',data.skills.length,'layers'],['Đã duyệt',data.skills.filter(s=>s.status==='APPROVED').length,'check'],['Chờ duyệt',data.skills.filter(s=>s.status==='DRAFT').length,'file']]));
   const f=skillTagState;f.query=skillQuery;
   const opts=[...data.skills.map(s=>({kind:'skill',id:s.id,label:s.name,search:s.name+' '+s.id,icon:'layers'})),...tagLawyers(),...tagAgents(data.agents)];
   const search=tagSearch(f,opts,'Tìm Skill, luật sư, Agent…',()=>draw());
   const list=mgGroup('mg-grid'),detail=mgCard('Chi tiết Skill',mgEmpty('Chọn một Skill để xem.'));
   content.append(mgGroup('mg-filter',search,admin?mgButton('Upload Skill',()=>skillEditor(data,null,true),true,'file'):null,admin?mgButton('Tạo Skill',()=>skillEditor(data),false,'plus'):null),mgGroup('skill-split',list,detail));
   const draw=()=>{
    list.replaceChildren();
    const q=tagFold(f.query);skillQuery=f.query;
    const rows=data.skills.filter(s=>tagFilter(f,{skill:s.id,lawyer:s.scope_owner,agent:data.agents.filter(a=>a.skill_ids.includes(s.id)).map(a=>a.id)})&&tagFold(s.name+' '+s.content).includes(q));
    for(const s of rows){
     const grants=data.agents.filter(a=>a.skill_ids.includes(s.id)).length;
     const b=mgEl('button',undefined,'mg-tile');b.dataset.skillId=s.id;b.append(mgRow(mgAvatar('layers'),mgGroup('mg-info',mgEl('strong',s.name),mgSub(s.document?.frontmatter?.name||'SKILL.md')),mgIcon('chevright')),mgRow(skillBadge(s.status),mgSub('v'+s.revision)),mgBetween(mgSub(grants+' Agent'),mgSub(s.scope_owner?lawyerLabel(s.scope_owner):'Dùng chung')));
     b.onclick=()=>show(s);list.append(b)
    }
    if(!rows.length)list.append(mgEmpty('Không tìm thấy Skill.'));
   };
   function show(s){
    skillSelection=s.id;
    detail.replaceChildren(mgBetween(mgEl('h2',s.name),skillBadge(s.status)),mgSub('v'+s.revision+' · '+(s.scope_owner?lawyerLabel(s.scope_owner):'Dùng chung')),
     mgEl('div',s.content,'mg-result'),mgSub('Chỉ dẫn nghiệp vụ · Không tự cấp quyền công cụ'));
    if(s.source?.url&&s.source.url.startsWith('https://github.com/anthropics/skills/')){
     const a=mgEl('a','Nguồn Anthropic');a.href=s.source.url;a.target='_blank';a.rel='noopener noreferrer';
     detail.append(mgGroup('mg-stack',a,mgSub('Blob '+s.source.blob_sha),mgSub(s.source.reuse||'')))
    }else if(s.origin==='CASE_LEARNING')detail.append(mgSub('Nguồn: Learning Agent · đề xuất từ bằng chứng hồ sơ'));
    if(s.document){
     const meta=s.document.frontmatter||{};
     detail.append(mgCard('SKILL.md',mgLine('name',meta.name),mgLine('description',meta.description),mgSub(s.document.source_kind==='UPLOADED_MD'?'File tải lên · '+s.document.bytes+' byte':'File sinh từ thư viện Skill'),mgButton('Tải SKILL.md',()=>skillDownload(s),false,'file')));
     for(const w of s.document.warnings||[])detail.append(mgEl('p',w,'mg-notice'));
     const old=mgEl('details',undefined,'mg-detail');old.append(mgEl('summary','Các phiên bản file ('+(s.version_history||[]).length+')'));
     for(const v of s.version_history||[])old.append(mgLine('v'+v.revision,v.document?.file_sha256||v.sha256,mgButton('Tải .md',()=>skillDownload(s,v.revision))));
     if(s.version_history?.length)detail.append(old)
    }
    const grants=data.agents.filter(a=>a.skill_ids.includes(s.id));
    detail.append(mgEl('h3','Agent được cấp ('+grants.length+')'));
    for(const a of grants)detail.append(mgLine(a.name,mgOwner(a.owner),admin?mgButton('Thu hồi',async()=>{if(!confirm('Thu hồi Skill và vô hiệu quyền cũ?'))return;await mgApi('agents/'+a.id+'/grants',{expected_epoch:a.epoch,skill_id:s.id,enabled:false});skillRefresh()}):null,'bot'));
    if(admin&&s.status!=='ARCHIVED'){
     const actions=mgGroup('mg-row');
     if(s.status==='DRAFT')actions.append(mgButton('Duyệt Skill',async()=>{if(!confirm('Duyệt chỉ dẫn phiên bản '+s.revision+'?'))return;await skillApi('skills/'+s.id+'/approve',{expected_revision:s.revision,sha256:s.sha256});skillRefresh()},true,'check'));
     if(s.status==='APPROVED')actions.append(mgButton('Cấp cho Agent',()=>skillAssign(s,data),true,'plus'));
     actions.append(mgButton('Chỉnh sửa',()=>skillEditor(data,s),false,'pen'),mgButton('Tải phiên bản mới',()=>skillEditor(data,s,true),false,'file'),mgButton('Lưu trữ & thu hồi',async()=>{if(!confirm('Lưu trữ Skill và thu hồi mọi quyền cấp?'))return;await skillApi('skills/'+s.id+'/archive',{expected_revision:s.revision,sha256:s.sha256});skillRefresh()}));
     detail.append(actions)
    }
    const v=mgEl('details',undefined,'mg-detail');v.append(mgEl('summary','Phiên bản và nguồn gốc'),mgEl('pre',JSON.stringify({sha256:s.sha256,origin:s.origin,source:s.source,version_history:s.version_history||[]},null,2),'audit-json'));detail.append(v);
    if(innerWidth<=840)detail.scrollIntoView({block:'start',behavior:'smooth'})
   }
   draw();const s=data.skills.find(x=>x.id===skillSelection);if(s)show(s)
  }
  function learning(){
   const jobs=data.learning,sources=data.learning_sources||[];
   content.append(mgStats([['Hồ sơ đã đóng',sources.length,'folder'],['Đã phân tích',jobs.filter(j=>j.status==='COMPLETED').length,'check'],['Đang chờ / học',jobs.filter(j=>['QUEUED','RUNNING'].includes(j.status)).length,'bot']]));
   if(admin)content.append(learningPicker(sources));
   const list=mgGroup('mg-stack'),detail=mgCard('Kết quả học',mgEmpty('Chọn một lượt học đã tạo.'));
   content.append(mgGroup('skill-split',mgCard('Lượt học',list),detail));
   for(const j of jobs){
    const b=mgEl('button',undefined,'mg-tile');b.dataset.learningId=j.id;
    b.append(mgRow(mgAvatar('folder'),mgGroup('mg-info',mgEl('strong',j.case_code),mgSub(lawyerLabel(j.source_owner||j.owner)+' → '+lawyerLabel(j.target_owner||j.owner))),mgIcon('chevright')),mgRow(skillBadge(j.status),mgSub(j.evidence_count+' bằng chứng')));
    b.onclick=()=>show(j);list.append(b)
   }
   if(!jobs.length)list.append(mgEmpty('Chưa có lượt học được yêu cầu.'));
   async function show(j){
    skillSelection=j.id;
    detail.replaceChildren(mgBetween(mgEl('h2',j.case_code),skillBadge(j.status)),mgSub(lawyerLabel(j.owner)+' · '+j.human_edits+' lần sửa · '+j.evidence_count+' bằng chứng'));
    detail.append(mgSub('Nguồn: '+lawyerLabel(j.source_owner||j.owner)+' · '+(j.source_customer?mgCustomer(j.source_customer):'Lịch sử cũ')+' · Chuyển giao: '+lawyerLabel(j.target_owner||j.owner)));
    for(const src of j.source_cases||[])detail.append(mgLine(src.case_code,src.evidence_count+' bằng chứng',null,'folder'));
    if(j.historical)detail.append(mgSub('Lượt học lịch sử.'));
    if(j.error)detail.append(mgEl('p',j.error,'mg-notice'));
    detail.append(mgEl('h3','Đề xuất cải tiến'));
    for(const p of j.proposals||[]){
     const d=mgCard(p.name,mgSub(p.evidence_count+' bằng chứng · '+(p.origin==='MODEL_PRIORITIZED'?'AI xếp ưu tiên '+p.priority:'Tín hiệu quy tắc')),mgEl('div',p.content,'mg-result'));
     if(admin&&j.status==='COMPLETED')d.append(p.draft_id?mgButton('Mở Skill nháp',()=>{skillMode='catalog';skillSelection=p.draft_id;paint()}):mgButton('Tạo Skill nháp',async()=>{await skillApi('learning/'+j.id+'/draft',{pattern:p.pattern});skillRefresh()},true,'plus'));
     detail.append(d)
    }
    if(j.coverage)detail.append(mgSub('Model nhận '+j.coverage.selected_count+'/'+j.coverage.total+' trích đoạn; toàn bộ bằng chứng giữ tại backend.'));
    if(dev){
     const raw=mgEl('details',undefined,'mg-detail');raw.append(mgEl('summary','Bằng chứng học & kết quả AI'),mgSub('Đang tải…'));detail.append(raw);
     try{const x=await skillApi('learning/'+j.id);if(!live()||skillSelection!==j.id)return;raw.replaceChildren(mgEl('summary','Bằng chứng học & kết quả AI'),mgEl('pre',JSON.stringify({analysis:x.analysis,coverage:x.coverage,evidence:x.evidence,receipt:x.receipt},null,2),'audit-json'));
      if(x.analysis?.items?.length){
       const panel=mgCard('Đề xuất AI cần rà soát',mgSub('Không đưa chi tiết khách hàng vào thư viện chung. Coder chỉ gửi nháp; Quản lý duyệt và cấp.'));
       for(const item of x.analysis.items){
        const p=j.proposals.find(p=>p.pattern===item.pattern);
        if(!p)continue;
        const entry=mgCard(p.name,mgSub('Ưu tiên '+item.priority+' · '+item.evidence_ids.join(', ')),mgEl('div',item.rationale,'mg-result'),mgEl('div',item.proposed_instruction,'mg-result'));
        if(!p.draft_id)entry.append(mgButton('Rà soát và gửi Skill nháp',()=>skillDialog('Khái quát hóa chỉ dẫn',body=>{
         const n=wfText(p.name),c=wfText(item.proposed_instruction,true);c.style.minHeight='200px';
         const ack=mgEl('input');ack.type='checkbox';body.append(wfField('Tên Skill',n),wfField('Chỉ dẫn đã loại dữ liệu hồ sơ',c),mgRow(ack,mgSub('Tôi đã kiểm tra và loại thông tin khách hàng, dữ liệu riêng và chỉ dẫn vượt quyền.')));
         return async()=>{if(!ack.checked)throw Error('Cần rà soát trước khi gửi');await skillApi('learning/'+j.id+'/propose',{pattern:item.pattern,name:n.value,content:c.value,evidence_hash:x.evidence_hash,review_ack:true});showToast('Đã gửi bản nháp cho Quản lý')}
        },'Gửi nháp'),true,'plus'));
        panel.append(entry)
       }
       detail.insertBefore(panel,raw)
      }}
     catch(e){raw.append(mgEmpty(e.message))}
    }
    if(innerWidth<=840)detail.scrollIntoView({block:'start',behavior:'smooth'})
   }
   const j=jobs.find(j=>j.id===skillSelection);if(j)show(j)
  }
  paint()
 }).catch(e=>{if(live())content.replaceChildren(mgEmpty(e.message))})
}
