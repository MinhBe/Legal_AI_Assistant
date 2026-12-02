/* Coder-only backend audit journal, rendered with the V5.5 design system. */
let auditGeneration=0,auditFilter={category:'',actor:'',q:'',case_id:'',run_id:'',subject_id:'',request_id:''},auditCursor=0,auditStack=[],auditSelected=null;
const auditCategories=[['','Tất cả'],['state','Thay đổi dữ liệu'],['runtime','Thực thi Agent'],['model','Gọi AI'],['tool','Tool Calling'],['request','Yêu cầu API'],['history','Lịch sử nhập lại'],['access','Truy cập nhật ký'],['system','Hệ thống']];
const auditActions={CREATED:'Tạo mới',UPDATED:'Cập nhật',REMOVED:'Xóa',AGENT_REVOKED:'Thu hồi Agent',AGENT_ACTIVATED:'Kích hoạt Agent',AGENT_TRANSFERRED:'Điều chuyển Agent',AGENT_UPDATED:'Sửa Agent',SKILL_GRANTS_CHANGED:'Thay đổi quyền Skill',REQUEST_STARTED:'Tiếp nhận yêu cầu',REQUEST_FINISHED:'Kết quả yêu cầu',REQUEST_EXCEPTION:'Lỗi xử lý API',MODEL_CALL_STARTED:'Gửi yêu cầu AI',MODEL_CALL_RETURNED:'Nhận kết quả AI',MODEL_CALL_FAILED:'Lỗi AI',BASELINE_IMPORTED:'Nhập lịch sử cũ',BASELINE_COMPLETE:'Hoàn thành nhập lịch sử',AUDIT_SEARCHED:'Tra cứu nhật ký',AUDIT_DETAIL_VIEWED:'Xem chi tiết',ATTACHMENT_METADATA_RECEIVED:'Nhận thông tin tệp',WORKER_EXCEPTION:'Lỗi worker'};
Object.assign(auditActions,{AGENT_DELETED:'X?a Agent',SKILL_CREATED:'T?o Skill',SKILL_REVISED:'S?a phi?n b?n Skill',SKILL_APPROVED:'Duy?t Skill',SKILL_ARCHIVED:'L?u tr? Skill',LEARNING_ENQUEUED:'X?p h?ng Learning',LEARNING_IMPORTED:'Nh?p l?ch s? Learning',LEARNING_QUEUED:'Ch? Learning',LEARNING_RUNNING:'Learning ?ang ph?n t?ch',LEARNING_COMPLETED:'Ho?n th?nh Learning',LEARNING_FAILED:'L?i Learning',LEARNING_UNKNOWN:'Learning ch?a r? k?t qu?'});
Object.assign(auditActions,{TOOL_STARTED:'Gọi công cụ',TOOL_COMPLETED:'Công cụ hoàn thành',TOOL_PROPOSED:'Đề xuất thao tác',TOOL_DENIED:'Công cụ bị chặn',TOOL_FAILED:'Lỗi công cụ',TOOL_CONFIRM_STARTED:'Xác nhận thao tác',TOOL_CONFIRM_COMPLETED:'Thao tác hoàn thành',TOOL_CONFIRM_FAILED:'Thao tác thất bại',TOOL_CONFIRM_UNKNOWN:'Chưa rõ kết quả thao tác',TOOL_REJECTED:'Từ chối thao tác'});
const auditActors=[['','Mọi tài khoản'],['admin','Quản lý'],['dev','Coder'],...['a','b','c'].map(a=>['lawyer-'+a,lawyerLabel(a.toUpperCase())]),...['x','y','z'].map(a=>['customer-'+a,'Khách '+a.toUpperCase()]),['system','Hệ thống'],['unknown-historical','Lịch sử chưa rõ người thực hiện']];
function auditStop(){auditGeneration++}
function auditLabel(e){return auditActions[e.action]||e.action}
function auditTime(t){return new Date(t).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',hour:'2-digit',minute:'2-digit',second:'2-digit',day:'2-digit',month:'2-digit',year:'2-digit'})}
async function auditGet(path){const r=await demoFetch('/api/audit/'+path);const d=await r.json();if(!r.ok)throw Error(d.detail||'Không đọc được nhật ký');return d}
function auditRender(host){
 const g=++auditGeneration;
 if(demoId!=='dev'){host.replaceChildren(mgEmpty('Chỉ Coder được xem nhật ký hệ thống.'));return}
 const wrap=mgGroup('mg-shell');wrap.dataset.auditPage='1';host.replaceChildren(wrap);
 wrap.append(mgHead('Nhật ký hệ thống','Truy vết hành vi, thay đổi quyền, hội thoại và lỗi thực thi.','list',mgButton('Làm mới',()=>auditRender(host),false,'refresh')));
 const stats=mgGroup('mg-row',mgSub('PostgreSQL · Chỉ đọc · Dữ liệu đã lọc nhạy cảm'));
 wrap.append(stats);
 const searchState={query:auditFilter.q||'',tags:{...(auditFilter.lawyer?{lawyer:auditFilter.lawyer}:{}),...(auditFilter.customer?{customer:auditFilter.customer}:{})}};
 const search=tagSearch(searchState,[...tagLawyers(),...tagCustomers()],'Tìm luật sư, khách hàng, nội dung…',selected=>{if(selected!==false)apply()},()=>apply());
 const cat=mgSelect(auditCategories,auditFilter.category,'Loại sự kiện'),actor=mgSelect(auditActors,auditFilter.actor,'Người thực hiện');
 const caseId=mgSearch(auditFilter.case_id,'Case ID'),runId=mgSearch(auditFilter.run_id,'Run ID'),subject=mgSearch(auditFilter.subject_id,'Agent / Entity ID'),reqId=mgSearch(auditFilter.request_id,'Request ID');
 const advanced=mgEl('details',undefined,'mg-detail');advanced.open=!!(auditFilter.case_id||auditFilter.run_id||auditFilter.subject_id||auditFilter.request_id);
 advanced.append(mgEl('summary','Bộ lọc truy vết'),mgGroup('audit-filter-grid',caseId,runId,subject,reqId));
 const list=mgGroup('mg-stack'),detail=mgCard('Chi tiết sự kiện',mgEmpty('Chọn một sự kiện để xem nội dung.'));
 const actions=mgGroup('mg-row');
 const reset=()=>{auditFilter={category:'',actor:'',q:'',case_id:'',run_id:'',subject_id:'',request_id:''};auditCursor=0;auditStack=[];auditSelected=null;auditRender(host)};
 const apply=()=>{auditFilter={category:cat.value,actor:actor.value,q:searchState.query.trim(),lawyer:searchState.tags.lawyer||'',customer:searchState.tags.customer||'',case_id:caseId.value.trim(),run_id:runId.value.trim(),subject_id:subject.value.trim(),request_id:reqId.value.trim()};auditCursor=0;auditStack=[];auditSelected=null;load()};
 wrap.append(mgCard(null,mgGroup('mg-filter',search,cat,actor,mgButton('Tra cứu',apply,true,'search'),mgButton('Bỏ lọc',reset)),advanced));
 cat.onchange=apply;actor.onchange=apply;
 const pane=mgGroup('audit-layout',mgCard('Dòng sự kiện',list,actions),detail);wrap.append(pane);
 let loadGeneration=0;
 const live=()=>g===auditGeneration&&currentPage==='dev_audit'&&wrap.isConnected;
 function filterBy(key,value){if(!value)return;auditFilter={...auditFilter,category:'',actor:'',q:'',lawyer:'',customer:'',case_id:'',run_id:'',subject_id:'',request_id:'',[key]:value};auditCursor=0;auditStack=[];auditSelected=null;auditRender(host)}
 async function show(e){
  auditSelected=e.seq;
  detail.replaceChildren(mgEl('h2','Chi tiết #'+e.seq),mgSub('Đang tải…'));
  for(const b of list.querySelectorAll('[data-audit-seq]'))b.classList.toggle('audit-selected',Number(b.dataset.auditSeq)===e.seq);
  try{
   const x=await auditGet('events/'+e.seq);if(!live()||auditSelected!==e.seq)return;
   detail.replaceChildren(mgBetween(mgEl('h2',auditLabel(x)),mgSub('#'+x.seq)),
    mgSub(auditTime(x.event_at)+' · '+staffIdentityLabel(x.actor)+' · '+x.source),
    mgRow(mgSub(x.category),x.historical?mgSub('Lịch sử nhập lại'):null,mgSub(x.hash_matches?'SHA-256 khớp':'SHA-256 không khớp')));
   const ids=[['case_id','Hồ sơ'],['run_id','Run'],['step_id','Bước'],['subject_id','Đối tượng'],['request_id','Request']];
   for(const [key,label] of ids)if(x[key]){
    const b=key==='step_id'?null:mgButton('Lọc',()=>filterBy(key,x[key]));
    detail.append(mgLine(label,x[key],b));
   }
   if(Array.isArray(x.payload?.changes)){
    const diff=mgGroup('mg-stack');
    for(const d of x.payload.changes){
     const old=mgEl('pre',d.before_present?JSON.stringify(d.before,null,2):'Không tồn tại','audit-json'),now=mgEl('pre',d.after_present?JSON.stringify(d.after,null,2):'Đã xóa','audit-json');
     diff.append(mgCard(null,mgEl('strong',d.path.join(' / ')||'Toàn bộ đối tượng'),mgGroup('audit-diff',mgGroup('',mgSub('Trước'),old),mgGroup('',mgSub('Sau'),now))));
    }
    detail.append(mgEl('h3','Thay đổi trước / sau'),diff);
   }
   const raw=mgEl('details',undefined,'mg-detail');raw.open=!Array.isArray(x.payload?.changes);
   raw.append(mgEl('summary','Dữ liệu sự kiện đầy đủ'),mgEl('pre',JSON.stringify(x.payload,null,2),'audit-json'));detail.append(raw);
   detail.append(mgButton('Sao chép JSON',async()=>{await navigator.clipboard.writeText(JSON.stringify(x,null,2));showToast('Đã sao chép dữ liệu đã lọc')},false,'file'));
   if(innerWidth<=840)detail.scrollIntoView({block:'start',behavior:'smooth'});
  }catch(err){if(live()&&auditSelected===e.seq)detail.replaceChildren(mgEmpty(err.message))}
 }
 async function load(){
  const i=++loadGeneration;list.replaceChildren(mgSub('Đang đọc PostgreSQL…'));actions.replaceChildren();
  try{
   const params=new URLSearchParams({...auditFilter,limit:'30',before:String(auditCursor)});
   const d=await auditGet('events?'+params);if(!live()||i!==loadGeneration)return;
   stats.replaceChildren(mgSub(d.total.toLocaleString('vi-VN')+' sự kiện đã lưu'),mgSub('PostgreSQL · Chỉ đọc'),mgSub('Tài khoản demo, chưa phải SSO'));
   list.replaceChildren();
   for(const e of d.events){
    const title=mgEl('strong',auditLabel(e));
    const btn=mgGroup('audit-entry mg-row',mgAvatar(e.category==='model'?'bot':e.category==='runtime'?'activity':'list'),mgGroup('mg-info',title,mgSub(auditTime(e.event_at)+' · '+staffIdentityLabel(e.actor)),mgSub([e.subject_type,staffIdentityLabel(e.subject_id),e.case_id&&e.subject_id!==e.case_id?'case '+e.case_id:null].filter(Boolean).join(' · '))),mgSub('#'+e.seq),mgIcon('chevright'));
    btn.dataset.auditSeq=String(e.seq);btn.tabIndex=0;btn.setAttribute('role','button');btn.setAttribute('aria-label',auditLabel(e)+' #'+e.seq);btn.onclick=()=>show(e);btn.onkeydown=ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();show(e)}};list.append(btn)
   }
   if(!d.events.length)list.append(mgEmpty('Không có sự kiện phù hợp.'));
   const prev=mgButton('Trang trước',()=>{auditCursor=auditStack.pop()||0;load()});prev.disabled=!auditStack.length;
   const next=mgButton('Trang sau',()=>{auditStack.push(auditCursor);auditCursor=d.next_before;load()});next.disabled=!d.next_before;
   actions.append(prev,next,mgSub(d.events.length+' sự kiện'));
  }catch(err){if(live()&&i===loadGeneration)list.replaceChildren(mgEmpty(err.message))}
 }
 load();
}
