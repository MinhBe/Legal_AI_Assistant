/* LawVN V5.5 management views. DOM text nodes for all dynamic data. */
const mgPageIds=['admin_assistant','admin_workforce','admin_lawyers','admin_desk','lawyer_assistant','lawyer_bots','lawyer_queue','lawyer_case','lawyer_plan','lawyer_workspace'];
const mgLabels={WAITING_CONFIRMATION:'Chờ xác nhận',UNASSIGNED:'Chờ Quản lý phân công',RUNNING:'Đang thực thi',IDLE:'Sẵn sàng',POOL:'Chưa phân công',OFF:'Đang tắt',QUEUED:'Chờ thực thi',WAITING_PLAN:'Chờ xác nhận kế hoạch',WAITING_APPROVAL:'Chờ luật sư duyệt',RECEIVED:'Mới tiếp nhận',RELEASED:'Đã trả khách',FAILED:'Lỗi',UNKNOWN:'Chưa rõ kết quả',CANCELLED:'Đã hủy',REJECTED:'Yêu cầu làm lại',COMPLETED:'Hoàn thành',SKIPPED:'Chưa chạy'};
const mgIcons={general:'bot',research:'search',writing:'file',analysis:'bars',review:'shield',assistant:'headset'};
let mgGeneration=0,mgTimer=null,mgLoading=false,mgSnapshot=null,mgSignature='',mgAction=0;
let mgSelected={},mgFilters={},mgAgentTab='info',mgCaseTab='tasks';
let mgStreamAbort=null,mgStreamKey=null;
if(demoAccount.role==='lawyer'&&/^[a-f0-9]{32}$/.test(demoParams.get('case')||''))mgSelected.lawyer_workspace=demoParams.get('case');
storage.removeItem('mg-assistant-mode');
const mgOwner=a=>a==='POOL'?'Chưa phân công':lawyerLabel(a);
const mgAssistantName=a=>a==='ADMIN'?'Trợ lý Quản lý':'Trợ lý '+lawyerName(a);
const mgCustomer=a=>a?'Khách '+a.slice(-1).toUpperCase():'';
const mgTime=t=>t?new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',hour:'2-digit',minute:'2-digit',day:'2-digit',month:'2-digit'}):'';
function mgEl(t,text,cl){return wfEl(t,text,cl)}
function mgGroup(cl,...children){const e=mgEl('div',undefined,cl);e.append(...children.filter(Boolean));return e}
function mgIcon(name){const n=mgEl('span');n.style.display='inline-flex';n.innerHTML=icon(name);return n.firstElementChild}
function mgRow(...children){return mgGroup('mg-row',...children)}
function mgBetween(...children){return mgGroup('mg-row mg-between',...children)}
function mgSub(text){return mgEl('span',text,'mg-sub')}
function mgStatus(s){const e=mgEl('span',mgLabels[s]||s,'mg-status');e.dataset.state=s;return e}
function mgAvatar(i,fixed=false,big=false){return mgGroup('mg-avatar'+(fixed?' mg-fixed':'')+(big?' mg-big':''),mgIcon(i))}
function mgCard(title,...children){const e=mgEl('section',undefined,'mg-card mg-stack');if(title)e.append(mgEl('h2',title));e.append(...children.filter(Boolean));return e}
function mgEmpty(text){return mgEl('div',text,'mg-empty')}
function mgButton(text,fn,primary=false,ico=null){
 const b=mgEl('button',undefined,primary?'action-button':'ghost-button');b.type='button';
 if(ico)b.append(mgIcon(ico),document.createTextNode(' '));
 b.append(document.createTextNode(text));
 b.onclick=async()=>{b.disabled=true;mgAction++;try{await fn()}catch(e){showToast(e.message)}finally{mgAction--;b.disabled=false}};
 return b
}
function mgSelect(items,value,label){const e=wfSelect(items,value);e.setAttribute('aria-label',label);return e}
function mgSearch(value,placeholder){const e=mgEl('input');e.type='search';e.value=value;e.placeholder=placeholder;e.setAttribute('aria-label',placeholder);return e}
function mgProgress(done,total){
 const line=mgGroup('mg-track',mgEl('div',undefined,'mg-fill'));line.firstChild.style.width=(total?Math.min(100,100*done/total):0)+'%';
 line.setAttribute('role','progressbar');line.setAttribute('aria-label','Nhiệm vụ hoàn thành');line.setAttribute('aria-valuemin','0');line.setAttribute('aria-valuemax',String(total||1));line.setAttribute('aria-valuenow',String(done));
 return mgGroup('mg-progress',mgBetween(mgSub('Tiến độ'),mgSub(total?done+'/'+total+' nhiệm vụ':'Chưa giao việc')),line)
}
function mgHead(title,desc,ico,action){
 const label=mgGroup('mg-title',mgIcon(ico),mgEl('h1',title));
 return mgGroup('mg-head',mgGroup('',label,mgEl('p',desc)),action||mgButton('Làm mới',mgRefresh,false,'refresh'))
}
function mgBack(title,desc,ico,fn){return mgGroup('mg-head',mgGroup('mg-row',mgButton('Quay lại',fn,false,'chevleft'),mgGroup('',mgGroup('mg-title',mgIcon(ico),mgEl('h1',title)),mgEl('p',desc))),mgButton('Làm mới',mgRefresh,false,'refresh'))}
function mgStats(items){
 return mgGroup('mg-stats',...items.map(([label,n,i])=>mgGroup('mg-stat',mgAvatar(i),mgGroup('',mgEl('strong',String(n)),mgSub(label)))))
}
function mgSyncUrl(){
 if(!['admin','lawyer','dev'].includes(demoAccount.role))return;
 const u=new URL(location.href);
 u.searchParams.set('demo',demoId);u.searchParams.set('open','1');u.searchParams.set('page',currentPage);
 for(const k of ['finish','choose','features','utm_source'])u.searchParams.delete(k);
 if(currentPage==='lawyer_workspace'&&mgSelected.lawyer_workspace)u.searchParams.set('case',mgSelected.lawyer_workspace);
 else u.searchParams.delete('case');
 if(currentPage!=='lawyer_workspace'&&mgSelected[currentPage])u.searchParams.set('entity',mgSelected[currentPage]);else u.searchParams.delete('entity');
 history.replaceState(null,'',u);
}
if(demoParams.get('entity')&&mgPageIds.includes(demoParams.get('page')))mgSelected[demoParams.get('page')]=demoParams.get('entity');
function mgGo(page,id=null){
 if(page==='lawyer_assistant'&&id)page='lawyer_workspace';
 mgSelected[page]=id;mgAgentTab='info';mgCaseTab='tasks';switchPage(page)
}
function mgFilterState(page){return mgFilters[page]||=( {query:'',status:'all',owner:'all',category:'all',layout:'grid',page:1} )}
function mgTabs(items,active,change){
 return mgGroup('mg-detail-tabs',...items.map(([id,name])=>{const b=mgEl('button',name,active===id?'on':'');b.setAttribute('aria-pressed',String(active===id));b.onclick=()=>change(id);return b}))
}
function mgLine(title,desc,tail,ico){
 return mgGroup('mg-line',ico?mgAvatar(ico):null,mgGroup('mg-info',mgEl('strong',title),desc?mgSub(desc):null),tail)
}
async function mgApi(path,body){
 const response=await demoFetch('/api/manage/'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const x=await response.json();if(!response.ok)throw Error(typeof x.detail==='string'?x.detail:JSON.stringify(x.detail||x));return x
}
function mgStop(){
 mgGeneration++;mgStreamAbort?.abort();mgStreamAbort=null;mgStreamKey=null;clearInterval(mgTimer);mgTimer=null;clearInterval(wfPoll);clearInterval(deskListTimer);deskAbort?.abort();mgSignature='';
 document.querySelectorAll('dialog.mg-dialog').forEach(d=>d.close())
}
function mgMobileNav(){
 let nav=document.getElementById('mgMobileNav');
 if(!nav){nav=mgEl('nav',undefined,'mg-mobile-nav');nav.id='mgMobileNav';nav.setAttribute('aria-label','Điều hướng nhanh');document.body.append(nav)}
 const items=prefs.role==='admin'?[['admin_assistant','headset','Trợ lý'],['admin_workforce','bot','Agent'],['admin_lawyers','users','Luật sư'],['admin_desk','folder','Hồ sơ'],['admin_skills','layers','Skill'],['admin_usage','bars','Usage']]:prefs.role==='lawyer'?[['lawyer_assistant','headset','Trợ lý'],['lawyer_bots','bot','Nhân sự'],['lawyer_queue','folder','Hồ sơ']]:[];
 nav.hidden=!items.length;nav.replaceChildren(...items.map(([id,i,t])=>{const b=mgEl('button',undefined,currentPage===id?'on':'');b.append(mgIcon(i),mgEl('span',t));b.onclick=()=>mgGo(id);return b}))
}
async function mgRefresh(){await mgLoad($('workspacePage'),mgGeneration,true)}
function mgDialog(title,build,saveLabel='Lưu'){
 const d=mgEl('dialog',undefined,'mg-dialog');d.append(mgEl('h2',title));
 const body=mgGroup('mg-stack');d.append(body);const handler=build(body);
 const actions=mgBetween(mgButton('Hủy',()=>d.close()),mgButton(saveLabel,async()=>{await handler();d.close();await mgRefresh()},true));
 d.append(actions);d.addEventListener('close',()=>d.remove(),{once:true});document.body.append(d);d.showModal();
}
function mgCreateAgent(data){
 mgDialog('Tạo Agent',body=>{
  const f=mgFilterState(currentPage),category=mgSelect(Object.entries(data.categories).filter(([id])=>id!=='assistant'),['research','writing','analysis','review','general'].includes(f.category)?f.category:'research','Chuyên môn');
  const count=mgEl('input');count.type='number';count.min='1';count.max='10';count.value='1';
  const name=wfText('');name.placeholder='Tự động đặt mã nếu để trống';
  const owner=mgSelect(Object.entries(wfOwners),'POOL','Phân công');
  const model=mgSelect(data.provider.models.map(m=>[m,m]),data.provider.default,'Model');
  body.append(wfField('Chuyên môn',category),wfField('Số lượng',count),wfField('Tên (nếu tạo một Agent)',name),wfField('Phân công',owner),wfField('Model',model));
  return async()=>{const result=await mgApi('agents',{category:category.value,count:Number(count.value),name:name.value,owner:owner.value,model:model.value});showToast('Đã tạo '+result.ids.length+' Agent')}
 },'Tạo Agent')
}
function mgConfigure(a,data){
 mgDialog('Cấu hình '+a.name,body=>{
  const name=wfText(a.name),category=mgSelect(Object.entries(data.categories).filter(([id])=>id!=='assistant'),a.category,'Chuyên môn');
  const owner=mgSelect(Object.entries(wfOwners),a.owner,'Luật sư'),active=mgSelect([['true','Bật'],['false','Tắt']],String(a.active),'Trạng thái');
  body.append(wfField('Tên Agent',name),wfField('Chuyên môn',category),wfField('Phân công',owner),wfField('Trạng thái',active),mgEl('p','Đổi quyền hoặc chuyên môn sẽ vô hiệu hóa các công việc và bản duyệt còn phụ thuộc quyền cũ.','mg-notice'));
  return async()=>{await mgApi('agents/'+a.id+'/configure',{expected_epoch:a.epoch,name:name.value,category:category.value,owner:owner.value,active:active.value==='true'});showToast('Đã lưu cấu hình')}
 })
}
function mgGrantSkill(a,data){
 mgDialog('Cấp kỹ năng đã có',body=>{
  const available=data.catalog.filter(s=>!a.skill_ids?.includes(s.id)&&(!s.scope_owner||s.scope_owner===a.owner));
  const select=mgSelect(available.map(s=>[s.id,s.name]),undefined,'Kỹ năng');
  body.append(wfField('Kỹ năng',select));
  return async()=>{const s=available.find(s=>s.id===select.value);if(!s)throw Error('Chưa có kỹ năng khả dụng');await mgApi('agents/'+a.id+'/grants',{expected_epoch:a.epoch,skill_id:s.id,enabled:true,skill_revision:s.revision,skill_sha256:s.sha256})}
 },'Cấp kỹ năng')
}
function mgCreateCase(){
 mgDialog('Tạo hồ sơ',body=>{
  const customer=mgSelect([['customer-x','Khách X'],['customer-y','Khách Y'],['customer-z','Khách Z']],'customer-x','Khách hàng');
  const lawyer=mgSelect(['A','B','C'].map(o=>[o,lawyerLabel(o)]),'A','Luật sư');
  const question=wfText('',true),request=crypto.randomUUID();
  body.append(wfField('Khách hàng',customer),wfField('Luật sư phụ trách',lawyer),wfField('Nội dung',question));
  return async()=>{const x=await mgApi('cases',{customer:customer.value,lawyer:lawyer.value,question:question.value,request_id:request});mgSelected.admin_desk=x.id;showToast('Đã tiếp nhận hồ sơ')}
 },'Tạo hồ sơ')
}
function mgTile(title,sub,ico,status,onClick,extra=[],fixed=false){
 const b=mgEl('button',undefined,'mg-tile');b.type='button';
 b.append(mgRow(mgAvatar(ico,fixed),mgGroup('mg-info',mgEl('strong',title),mgSub(sub)),mgIcon('chevright')),mgRow(mgStatus(status),fixed?mgIcon('lock'):null),...extra);
 b.onclick=onClick;return b
}
function mgOverview(wrap,data,kind){
 const admin=prefs.role==='admin',page=currentPage,f=mgFilterState(page);
 const items=kind==='agents'?data.agents:kind==='lawyers'?data.lawyers:data.cases;
 const title=kind==='agents'?(admin?'Quản lý Agent':'Nhân sự AI'):kind==='lawyers'?'Quản lý luật sư':admin?'Quản lý hồ sơ':'Hồ sơ của tôi';
 const desc=kind==='agents'?'Nhân sự, chuyên môn và trạng thái thực thi.':kind==='lawyers'?'Theo dõi luật sư và đội ngũ được cấp.':'Theo dõi hồ sơ và tiến độ xử lý.';
 const ico=kind==='agents'?'bot':kind==='lawyers'?'users':'folder';
 const action=admin&&kind==='agents'?mgButton('Tạo Agent',()=>mgCreateAgent(data),true,'plus'):admin&&kind==='cases'?mgButton('Tạo hồ sơ',mgCreateCase,true,'plus'):null;
 wrap.append(mgHead(title,desc,ico,action));
 if(admin&&kind==='cases')wrap.append(mgButton('Kanban tiếp nhận',()=>{f.layout='grid';mgRefresh()}));
 const count=s=>items.filter(x=>x.status===s).length;
 const stats=kind==='agents'?[['Tổng nhân sự',items.length,'bot'],['Đang thực thi',count('RUNNING'),'audio'],['Sẵn sàng',count('IDLE'),'check'],['Chưa phân công',count('POOL'),'users'],['Đang tắt',count('OFF'),'stop']]:
 kind==='lawyers'?[['Luật sư',items.length,'scale'],['Đang thực thi',count('RUNNING'),'audio'],['Chờ duyệt',count('WAITING_APPROVAL'),'file'],['Sẵn sàng',count('IDLE'),'check']]:
 [['Tổng hồ sơ',items.length,'folder'],['Đang xử lý',count('RUNNING')+count('QUEUED'),'audio'],['Chờ duyệt',count('WAITING_APPROVAL'),'file'],['Đã trả khách',count('RELEASED'),'check']];
 wrap.append(mgStats(stats));
 const grid=mgGroup('mg-grid'),foot=mgGroup('mg-pagefoot');
 const categoryBar=mgGroup('mg-chipbar');
 const cats=[['all','Tất cả'],...Object.entries(data.categories).filter(([id])=>id!=='general'||items.some(x=>x.category==='general'))];
 const caseCats=[['all','Tất cả'],['RUNNING','Đang xử lý'],['WAITING_PLAN','Chờ kế hoạch'],['WAITING_APPROVAL','Chờ duyệt'],['RELEASED','Đã trả khách'],['FAILED','Có lỗi']];
 function matchesStatus(x){
  if(f.status==='all')return true;
  if(kind==='cases'&&f.status==='RUNNING')return ['RUNNING','QUEUED'].includes(x.status);
  if(kind==='cases'&&f.status==='FAILED')return ['FAILED','UNKNOWN','CANCELLED','REJECTED'].includes(x.status);
  return x.status===f.status
 }
 function paintChips(){
  categoryBar.replaceChildren(...(kind==='agents'?cats:kind==='cases'?caseCats:[]).map(([id,name])=>{
   const active=(kind==='agents'?f.category:f.status)===id;
   const n=id==='all'?items.length:kind==='agents'?items.filter(x=>x.category===id).length:undefined;
   const b=mgEl('button',undefined,'mg-chip'+(active?' on':''));b.setAttribute('aria-pressed',String(active));
   if(kind==='agents'&&id!=='all')b.append(mgIcon(mgIcons[id]||'bot'));
   b.append(document.createTextNode(name+(n===undefined?'':' ('+n+')')));
   b.onclick=()=>{if(kind==='agents')f.category=id;else f.status=id;f.page=1;if(status)status.value=f.status;paintChips();paint()};
   return b
  }))
 }
 const opts=[...tagLawyers(data.lawyers.map(x=>x.id)),
   ...(kind==='cases'?[...tagCustomers([...new Set(items.map(x=>x.customer))]),...tagAgents(data.agents),...tagCases(items)]:kind==='agents'?tagAgents(items):[])];
 const q=tagSearch(f,opts,kind==='agents'?'Tìm Agent, luật sư…':kind==='lawyers'?'Tìm luật sư…':'Tìm luật sư, khách hàng, từ khóa…',()=>{f.page=1;paint()});
 const options=[['all','Mọi trạng thái'],...Object.entries(mgLabels).filter(([id])=>items.some(x=>x.status===id)||id===f.status)];
 const status=mgSelect(options,f.status,'Trạng thái');
 const owner=null; // Owner selection now uses stable entity tags.
 const toggles=['grid','list'].map(layout=>{const b=mgEl('button',undefined,'mg-toggle'+(f.layout===layout?' on':''));b.type='button';b.setAttribute('aria-label',layout==='grid'?'Dạng lưới':'Dạng danh sách');b.append(mgIcon(layout));b.onclick=()=>{f.layout=layout;toggles.forEach((x,i)=>{x.classList.toggle('on',['grid','list'][i]===layout);x.setAttribute('aria-pressed',String(['grid','list'][i]===layout))});paint()};return b});
 status.onchange=()=>{f.status=status.value;f.page=1;paintChips();paint()};
 if(owner)owner.onchange=()=>{f.owner=owner.value;f.page=1;paint()};
 function paint(){
  grid.classList.toggle('mg-list',f.layout==='list');grid.replaceChildren();
  const needle=tagFold(f.query);
  let rows=items.filter(x=>matchesStatus(x)
   &&(kind!=='agents'||f.category==='all'||x.category===f.category)
   &&tagFilter(f,kind==='cases'?{lawyer:x.lawyer,customer:x.customer,case:x.id,agent:[...(x.agents||[]),x.assistant_id]}:
      kind==='agents'?{lawyer:x.owner,agent:x.id}:{lawyer:x.id})
   &&tagFold([x.name,x.case_code,x.question,x.customer,mgCustomer(x.customer),x.owner,x.lawyer,
      kind==='lawyers'?lawyerLabel(x.id):lawyerLabel(x.lawyer||x.owner||'')].filter(Boolean).join(' ')).includes(needle));
  const size=9,max=Math.max(1,Math.ceil(rows.length/size));f.page=Math.min(max,f.page);
  const start=(f.page-1)*size,shown=rows.slice(start,start+size);
  for(const x of shown){
   let tile;
   if(kind==='agents'){
    const extra=[mgBetween(mgSub(mgOwner(x.owner)),mgSub(x.case_count+' hồ sơ')),mgProgress(x.done,x.task_count)];
    if(x.current)extra.push(mgSub(x.current.title+' · '+x.current.case_code));
    tile=mgTile(x.name,data.categories[x.category],x.fixed?'headset':'bot',x.status,()=>mgGo(page,x.id),extra,x.fixed);
   }else if(kind==='lawyers'){
    tile=mgTile(x.name,mgAssistantName(x.id)+' · cố định','user',x.status,()=>mgGo(page,x.id),[mgBetween(mgSub(x.cases+' hồ sơ'),mgSub(x.agents+' Agent được cấp'))]);
   }else{
    tile=mgTile(x.case_code,mgCustomer(x.customer)+' · '+lawyerLabel(x.lawyer),'folder',x.status,()=>mgGo(admin?page:'lawyer_workspace',x.id),[mgSub(x.question.slice(0,95)+(x.question.length>95?'…':'')),mgProgress(x.done,x.total),mgBetween(mgSub(x.agents.length+' Agent'),mgSub(mgTime(x.updated)))]);
   }
   tile.dataset.entityId=x.id;grid.append(tile)
  }
  if(!rows.length)grid.append(mgEmpty('Không có kết quả phù hợp.'));
  const prev=mgEl('button','‹'),next=mgEl('button','›');prev.disabled=f.page===1;next.disabled=f.page===max;prev.onclick=()=>{f.page--;paint()};next.onclick=()=>{f.page++;paint()};
  prev.setAttribute('aria-label','Trang trước');next.setAttribute('aria-label','Trang sau');
  foot.replaceChildren(mgSub(rows.length?'Hiển thị '+(start+1)+'–'+(start+shown.length)+' / '+rows.length:'0 kết quả'),mgRow(prev,mgSub(f.page+' / '+max),next))
 }
 paintChips();
 wrap.append(categoryBar,mgGroup('mg-filter',q,status,owner,...toggles,mgButton('Làm mới',mgRefresh,false,'refresh')),grid,foot);
 paint()
}
function mgTaskList(tasks,includeCase=true){
 if(!tasks.length)return mgEmpty('Chưa có nhiệm vụ.');
 return mgGroup('mg-timeline',...tasks.map(t=>{
  const dot=mgEl('span',undefined,'mg-dot'+(t.status==='COMPLETED'?' done':''));
  const desc=[t.agent,includeCase?t.case_code:null,t.elapsed_ms==null?null:(t.elapsed_ms/1000).toFixed(2)+' s',t.historical?'Lần trước':null].filter(Boolean).join(' · ');
  const info=mgGroup('mg-info',mgEl('strong',t.title),mgSub(desc));
  if(t.source_need&&t.source_need.kind!=='none')info.append(mgLookup(t.source_need));
  if(t.error)info.append(mgSub(t.error));
  return mgGroup('mg-line',dot,info,mgStatus(t.status))
 }))
}
function mgAgentDetail(wrap,data,a){
 const admin=prefs.role==='admin';
 wrap.append(mgBack(a.name,data.categories[a.category]+' · '+mgOwner(a.owner),a.fixed?'headset':'bot',()=>mgGo(currentPage)));
 const panel=mgCard(null,mgGroup('mg-profile',mgAvatar(a.fixed?'headset':'bot',a.fixed,true),mgEl('h2',a.name),mgStatus(a.status),a.fixed?mgSub('Trợ lý cố định · Không thể thu hồi'):null),mgLine('Model',a.model_profile.split('/').pop(),null,'code'),mgLine('Luật sư',mgOwner(a.owner),null,'user'),mgProgress(a.done,a.task_count));
 if(admin&&!a.fixed)panel.append(mgButton('Cấu hình & phân công',()=>mgConfigure(a,data),true,'pen'),mgButton('Xóa Agent',async()=>{if(!confirm('Ngừng sử dụng '+a.name+' và giữ toàn bộ lịch sử? Quyền và nhiệm vụ chưa hoàn tất sẽ bị thu hồi.'))return;await skillApi('agents/'+a.id+'/delete',{expected_epoch:a.epoch});mgSelected[currentPage]=null;await mgRefresh()},false,'trash'));
 const content=mgCard();
 const tabs=[['info','Thông tin'],['skills','Kỹ năng'],['permissions','Quyền truy cập'],['tasks','Nhiệm vụ'],['activity','Hoạt động']];
 const area=mgGroup('mg-stack');
 const tabHost=mgGroup('');
 function paint(){
  tabHost.replaceChildren(mgTabs(tabs,mgAgentTab,id=>{mgAgentTab=id;paint()}));area.replaceChildren();
  if(mgAgentTab==='info'){
   area.append(mgLine('Chuyên môn',data.categories[a.category],null,'layers'),mgLine('Hiện tại',a.current?a.current.title:'Không có bước đang thực thi',null,'audio'),mgLine('Hồ sơ',String(a.case_count),null,'folder'),mgLine('Nhiệm vụ',a.done+'/'+a.task_count+' đã hoàn thành',null,'check'));
  }else if(mgAgentTab==='skills'){
   if(admin&&!a.fixed)area.append(mgButton('Cấp Skill',()=>mgGrantSkill(a,data),true,'plus'),mgButton('Mở thư viện Skill',()=>mgGo('admin_skills')));
   if(!admin)area.append(mgSub('Skill do Quản lý cấp. Luật sư chỉ sử dụng, không chỉnh sửa hoặc tự cấp quyền.'));
   if(!a.skills.length)area.append(mgEmpty('Chưa có kỹ năng được cấp.'));
   for(const s of a.skills){
    const d=mgCard(s.name,mgSub('Phiên bản '+s.revision+' · Chỉ dẫn đã duyệt'),admin?mgEl('div',s.content,'mg-result'):null);
    if(admin&&!a.fixed)d.append(mgButton('Thu hồi skill',async()=>{if(!confirm('Thu hồi kỹ năng này?'))return;await mgApi('agents/'+a.id+'/grants',{expected_epoch:a.epoch,skill_id:s.id,enabled:false});await mgRefresh()}));
    area.append(d)
   }
  }else if(mgAgentTab==='permissions'){
   area.append(mgLine('Phạm vi hồ sơ',a.owner==='POOL'?'Không có quyền sử dụng':'Hồ sơ của '+mgOwner(a.owner),null,'lock'),mgLine('Kho pháp luật','Chưa được cấp quyền truy xuất',null,'folder'),mgLine('Công cụ bên ngoài','Chưa cấp',null,'shield'))
  }else{
   area.append(mgTaskList(mgAgentTab==='activity'?[...a.tasks].reverse():a.tasks.filter(t=>!t.historical)));
  }
 }
 content.append(tabHost,area);paint();wrap.append(mgGroup('mg-split',panel,content))
}
function mgLawyerDetail(wrap,data,l){
 wrap.append(mgBack(l.name,'Thông tin, đội ngũ AI và hồ sơ phụ trách.','users',()=>mgGo('admin_lawyers')));
 const team=data.agents.filter(a=>a.owner===l.id),cases=data.cases.filter(c=>c.lawyer===l.id);
 let selected=cases.find(c=>c.id===mgSelected.lawyerDetailCase)||cases[0];
 const profile=mgCard(null,mgGroup('mg-profile',mgAvatar('user',false,true),mgEl('h2',l.name),mgStatus(l.status)),mgStats([['Hồ sơ',l.cases,'folder'],['Agent',l.agents,'bot']]));
 profile.querySelector('.mg-stats').style.gridTemplateColumns='repeat(2,minmax(0,1fr))';
 const personnel=mgCard('Đội ngũ AI');
 for(const a of team)personnel.append(mgLine(a.name,data.categories[a.category],mgStatus(a.status),a.fixed?'headset':'bot'));
 const middle=mgCard('Hồ sơ phụ trách');
 const timeline=mgCard('Hoạt động hồ sơ');
 function paint(){
  timeline.replaceChildren(mgEl('h2','Hoạt động hồ sơ'));
  if(!selected){timeline.append(mgEmpty('Chưa có hồ sơ.'));return}
  timeline.append(mgSub(selected.case_code),mgProgress(selected.done,selected.total),mgTaskList(selected.steps,false),mgButton('Xem chi tiết hồ sơ',()=>mgGo('admin_desk',selected.id),false,'folder'));
 }
 for(const c of cases)middle.append(mgTile(c.case_code,mgCustomer(c.customer),'folder',c.status,()=>{selected=c;mgSelected.lawyerDetailCase=c.id;paint()},[mgProgress(c.done,c.total)]));
 if(!cases.length)middle.append(mgEmpty('Chưa có hồ sơ được giao.'));
 paint();wrap.append(mgGroup('mg-three',mgGroup('mg-stack',profile,personnel),middle,timeline))
}
const mgSourceLabels={official_web:'Nguồn chính thức bên ngoài',external_web:'Web bên ngoài',legal_corpus:'Kho pháp luật',user_document:'Tài liệu được cung cấp'};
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
   const key=(s.scope||'case')+'|'+(s.group||s.title||deskStages[s.stage]||s.stage);
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push(s)
  }
  const branch=mgGroup('mg-branches');
  for(const [key,assignments] of groups){
   const cut=key.indexOf('|'),scope=key.slice(0,cut),title=key.slice(cut+1);
   const box=mgGroup('mg-branch',mgBetween(mgEl('strong',title),mgSub(scope==='lawyer'?'Cho luật sư':'Cho hồ sơ')));
   box.dataset.scope=scope;
   box.dataset.agents=String(assignments.length);
   const workers=mgGroup('mg-wave-workers');
   for(const s of assignments){
    const agent=s.agent_name||s.agent||s.agent_id;
    const tile=mgGroup('mg-wave-worker',mgBetween(mgRow(mgAvatar((s.agent||s.agent_id||'').startsWith('assistant-')?'headset':'bot'),mgEl('strong',agent)),mgStatus(s.status)));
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
  const answer=wfText(artifact.reply,true),reason=wfText('',true);answer.style.minHeight='230px';reason.placeholder='Ví dụ: sửa văn phong, bổ sung điều kiện hoặc sửa thông tin sai';body.append(wfField('Nội dung khách sẽ nhận',answer),wfField('Ghi chú lý do sửa (không bắt buộc)',reason));
  return async()=>{await mgApi('cases/'+c.id+'/reply',{run_id:r.id,sha256:r.approval_hash,reply:answer.value,reason:reason.value});showToast('Đã lưu phiên bản mới và ghi chú')}
 },'Lưu phiên bản'),'','pen');
 card.append(mgRow(edit,mgButton('Duyệt và gửi khách',async()=>{if(!confirm('Gửi đúng nội dung trong bản xem trước cho khách?'))return;await deskApi('cases/'+c.id+'/decision',{run_id:r.id,sha256:r.approval_hash,action:'approve'});await reload()},true,'check'),
 mgButton('Yêu cầu làm lại',async()=>{if(!confirm('Từ chối bản hiện tại để giao việc lại?'))return;await deskApi('cases/'+c.id+'/decision',{run_id:r.id,sha256:r.approval_hash,action:'reject'});await reload()})));
 return card
}
function mgPlanCard(c,reload){
 const r=c.run,card=mgCard('Kế hoạch của trợ lý',mgEl('div',r.plan.summary,'mg-result'));
 if(r.plan_origin==='INSTRUCTION_REPAIR')card.append(mgSub('Bản hiệu chỉnh theo yêu cầu · Chưa thực thi'));
 if(r.plan.private_note)card.append(mgEl('p',r.plan.private_note,'mg-notice'));
 if(r.plan.requirements?.length){
  const exact=mgEl('details',undefined,'mg-detail');
  exact.append(mgEl('summary','Đối chiếu '+r.plan.requirements.length+' yêu cầu phân công'));
  for(const q of r.plan.requirements)exact.append(mgLine(q.text,'Đã ánh xạ: '+r.steps.filter(s=>s.covers?.includes(q.id)).map(s=>s.agent_name).join(', '),mgIcon('check')));
  card.append(exact)
 }
 if(!r.plan_schema||r.plan_schema<2)card.append(mgSub('Kế hoạch cũ · Chưa ghi nhận nhu cầu tra cứu theo từng nhiệm vụ.'));
 card.append(mgWaveGraph(r.steps));
 if(r.status==='WAITING_PLAN'){
  card.append(mgRow(mgButton('Xác nhận kế hoạch',async()=>{await mgApi('cases/'+c.id+'/plan',{run_id:r.id,sha256:r.plan_hash,action:'confirm'});await reload()},true,'check'),mgButton('Điều chỉnh',async()=>{await mgApi('cases/'+c.id+'/plan',{run_id:r.id,sha256:r.plan_hash,action:'reject'});await reload()})));
 }
 return card
}
function mgRunOutput(c,includeFinal=true){
 const r=c.run,host=mgGroup('mg-stack');
 if(!r)return host;
 for(const step of r.steps){
  if(!step.receipt&&!step.error)continue;
  const d=mgEl('details',undefined,'mg-detail');d.append(mgEl('summary',(step.agent_name||deskName(step.agent))+' · '+(step.title||deskStages[step.stage]||step.stage)+' · '+(mgLabels[step.status]||step.status)));
  if(step.scope==='lawyer')d.append(mgSub('Kết quả cho luật sư · Không gửi khách'));
  if(step.receipt&&!(r.plan&&step.stage==='PLAN'))d.append(mgEl('div',step.receipt.output,'mg-result'),mgSub(step.receipt.elapsed_ms==null?'':(step.receipt.elapsed_ms/1000).toFixed(2)+' s · Dahl'));
  if(step.error)d.append(mgEl('div',step.error,'mg-result'));
  host.append(d)
 }
 if(includeFinal&&r.status==='WAITING_APPROVAL')host.append(mgApproval(c,mgRefresh));
 if(r.status==='RELEASED'&&c.delivery){host.append(mgCard('Đã trả khách',mgEl('div',c.delivery.reply,'mg-result')));if(c.learning)host.append(skillCaseCard(c.learning))}
 return host
}
function mgIntakeAssign(c,data){
 if(prefs.role!=='admin')return null;
 const select=mgSelect([['','Chọn luật sư'],...data.lawyers.map(x=>[x.id,x.name])],'','Luật sư phụ trách');
 return mgGroup('mg-stack',select,mgButton('Phân công',async()=>{if(!select.value)throw Error('Chọn luật sư');await deskApi('cases/'+c.id+'/assign',{lawyer:select.value});showToast('Đã phân công');await mgRefresh()},true));
}
function mgIntakeBoard(wrap,data){
 if(prefs.role!=='admin'){wrap.append(mgEmpty('Không có quyền tiếp nhận hồ sơ'));return}
 wrap.append(mgHead('Tiếp nhận & phân công hồ sơ','Quản lý tiếp nhận yêu cầu và chỉ định luật sư phụ trách','folder'));
 wrap.append(mgRow(mgButton('Tạo hồ sơ',mgCreateCase,true,'plus'),mgButton('Danh sách / tìm kiếm',()=>{mgFilterState('admin_desk').layout='list';mgRefresh()}),mgButton('Làm mới',mgRefresh,false,'refresh')));
 const pending=data.cases.filter(c=>c.lawyer==='POOL');
 const assigned=data.cases.filter(c=>c.lawyer!=='POOL');
 const lanes=[['Chờ Quản lý phân công',pending],['Đã phân công',assigned.filter(c=>c.status==='RECEIVED')],
 ['Đang xử lý',assigned.filter(c=>['QUEUED','RUNNING','WAITING_PLAN'].includes(c.status))],
 ['Chờ duyệt',assigned.filter(c=>c.status==='WAITING_APPROVAL')],
 ['Hoàn thành',assigned.filter(c=>c.status==='RELEASED')],
 ['Cần xử lý lại',assigned.filter(c=>!['RECEIVED','QUEUED','RUNNING','WAITING_PLAN','WAITING_APPROVAL','RELEASED'].includes(c.status))]];
 const board=mgGroup('intake-board');
 for(const [title,cases] of lanes){
  const lane=mgGroup('intake-lane',mgBetween(mgEl('strong',title),mgSub(String(cases.length))));
  for(const c of cases){
   const waiting=c.status==='UNASSIGNED'||c.lawyer==='POOL';
   const item=mgGroup('intake-ticket',mgEl('strong',c.case_code||c.topic),mgSub(mgTime(c.created)));
   if(c.case_code)item.append(mgSub(mgCustomer(c.customer)),mgEl('div',c.question,'intake-question'));
   if(waiting){
    item.append(mgButton('Mở hồ sơ',()=>mgGo('admin_desk',c.id)),mgIntakeAssign(c,data));
   }else{
    item.append(mgSub(lawyerLabel(c.lawyer)));
    item.append(mgButton('Mở hồ sơ',()=>mgGo('admin_desk',c.id)))
   }
   lane.append(item)
  }
  if(!cases.length)lane.append(mgEmpty('Không có hồ sơ'));
  board.append(lane)
 }
 wrap.append(board)
}
function mgCaseDetail(wrap,data,c,full){
 const lawyer=prefs.role==='lawyer';
 if(c.lawyer==='POOL'){
  if(prefs.role!=='admin'){wrap.append(mgEmpty('Không tìm thấy hồ sơ trong không gian này'));return}
  wrap.append(mgBack(c.case_code,'Chờ Quản lý phân công','folder',()=>mgGo(currentPage)),mgCard('Yêu cầu mới',mgEl('div',c.question,'mg-result'),mgSub(mgCustomer(c.customer)),mgIntakeAssign(c,data)));return
 }
 wrap.append(mgBack(c.case_code,mgCustomer(c.customer)+' · '+lawyerLabel(c.lawyer),'folder',()=>mgGo(currentPage)));
 const overview=mgCard(null,mgRow(mgStatus(c.status),mgSub('Lần xử lý '+c.attempt_no)),mgEl('div',c.question,'mg-result'),mgProgress(c.done,c.total),mgLine('Trợ lý phụ trách',mgAssistantName(c.lawyer),null,'headset'),mgLine('Quy trình',c.orchestrator?'Trợ lý điều phối':'Quy trình cũ / chưa có lượt xử lý mới',null,'audio'),mgLine('Tạo lúc',mgTime(c.created),null,'file'));
 if(lawyer)overview.append(mgButton('Mở workspace',()=>{mgGo('lawyer_workspace',c.id)},true,'chat'));
 const content=mgCard('Nhiệm vụ',mgWaveGraph(c.steps));
 if(lawyer&&full?.run){
  if(full.run.plan&&full.run.status==='WAITING_PLAN')content.append(mgPlanCard(full,mgRefresh));
  content.append(mgRunOutput(full))
 }
 wrap.append(mgGroup('mg-split',overview,content))
}
function mgAssistant(wrap,data,full,workspace=null){
 const admin=prefs.role==='admin';
 const assistant=data.agents.find(a=>a.fixed&&a.owner===(admin?'ADMIN':demoId.slice(-1).toUpperCase()));
 if(!assistant){wrap.append(mgEmpty('Chưa có trợ lý.'));return}
 const current=workspace?data.cases.find(c=>c.id===workspace.workspace_id):null;
 if(workspace&&!current){wrap.append(mgEmpty('Không tìm thấy hồ sơ trong không gian này'));return}
 if(current){
  $('headerTitle').textContent=current.case_code;
  wrap.append(mgBack(current.case_code,mgCustomer(current.customer)+' · Workspace hồ sơ','folder',()=>mgGo('lawyer_queue')));
 }else wrap.append(mgHead(assistant.name,'Trợ lý cá nhân · '+demoAccount.name,'headset',mgButton('Làm mới',mgRefresh,false,'refresh')));
 const chat=mgCard(),info=mgCard(admin?'Công cụ quản trị':'Nhân sự được cấp');
 chat.append(mgBetween(mgRow(mgAvatar('headset',true),mgGroup('mg-info',mgEl('strong',assistant.name),mgSub('Orchestrator · Dahl')),mgIcon('lock')),mgStatus(assistant.status)));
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
 const turns=workspace?workspace.turns:(data.private_chat||[]);
 for(const t of turns){
  const reply=mgGroup('mg-reply',mgRow(mgIcon('headset'),mgEl('strong',assistant.name)));
  if(t.status==='COMPLETED'){reply.append(mgEl('p',t.answer));if(t.source==='LOCAL_REGISTRY')reply.append(mgSub('Dữ liệu hệ thống'));if(t.source==='TOOL_CALLING'&&t.tool_trace?.length)reply.append(mgGroup('mg-stack',...t.tool_trace.map(x=>mgRow(mgIcon('code'),mgSub(x.name),mgSub(({COMPLETED:'Đã truy xuất',PROPOSED:'Chờ xác nhận',DENIED:'Không có quyền',FAILED:'Lỗi'})[x.status]||x.status)))));for(const link of t.links||[])if(data.cases.some(c=>c.id===link.id))reply.append(mgButton('Mở '+link.label,()=>mgGo(admin?'admin_desk':'lawyer_workspace',link.id),false,'folder'))}
  else reply.append(mgStatus(t.status),mgSub(t.error||'Đang chờ kết quả từ mô hình…'));
  if(t.input_meta)reply.append(mgSub(v55InputLabel(t.input_meta)));
  for(const citation of t.citations||[])reply.append(mgSub(citation.display));
  entries.push({at:t.created,node:mgGroup('mg-stack',mgEl('div',t.question,'mg-bubble'),reply)})
 }
 const collab=workspace?{}:(data.collaboration||{});
 for(const j of collab.teams||[]){
  const detail=mgGroup('mg-stack',mgRow(mgIcon('bot'),mgEl('strong','Trao đổi Agent'),mgStatus(j.status)));
  if(j.seed)detail.append(mgSub('Bắt đầu: '+j.seed));
  for(const s of j.steps){const line=mgGroup('mg-reply',mgRow(mgIcon('bot'),mgEl('strong',s.agent_name),mgStatus(s.status)));if(s.output)line.append(mgEl('p',s.output));detail.append(line)}
  if(j.error)detail.append(mgSub(j.error));
  entries.push({at:j.created,node:mgGroup('mg-stack',mgEl('div',j.instruction,'mg-bubble'),detail)})
 }
 for(const m of collab.sent||[]){
  const detail=mgGroup('mg-reply',mgRow(mgIcon('bell'),mgEl('strong',assistant.name)),mgSub('Đã gửi đến '+mgAssistantName(m.recipient)+' · '+(m.read_at?'Đã đọc':'Chưa đọc')),mgEl('p',m.message));
  entries.push({at:m.created,node:detail})
 }
 for(const a of (workspace?workspace.actions:collab.actions)||[]){
  const detail=mgGroup('mg-reply',mgRow(mgIcon('headset'),mgEl('strong',assistant.name),mgStatus(a.status)),mgEl('p',a.title));
  if(a.status==='WAITING_CONFIRMATION')detail.append(mgRow(mgButton('Xác nhận thực hiện',async()=>{await mgApi('assistant/actions/'+a.id+'/confirm',{sha256:a.sha256});await mgRefresh()},true),mgButton('Từ chối',async()=>{await mgApi('assistant/actions/'+a.id+'/confirm',{sha256:a.sha256,decision:'reject'});await mgRefresh()})));
  if(a.origin==='MODEL_TOOL'&&a.result&&a.status==='COMPLETED')detail.append(mgSub(a.result.status==='QUEUED'?'Đã xếp hàng, chưa thực thi':'Thao tác đã hoàn thành'));
  if(a.origin==='MODEL_TOOL'&&a.status==='REJECTED')detail.append(mgSub('Đã từ chối; chưa thực hiện thay đổi'));
  if(a.error)detail.append(mgSub(a.error));
  entries.push({at:a.created,node:a.origin==='MODEL_TOOL'?detail:mgGroup('mg-stack',mgEl('div',a.instruction,'mg-bubble'),detail)})
 }
 if(!entries.length)transcript.append(mgGroup('mg-reply',mgEl('strong','Bạn muốn tôi làm gì?'),mgSub('Hỏi trực tiếp hoặc giao nhiệm vụ cho các Agent được cấp.')));
 for(const e of entries.sort((a,b)=>a.at-b.at))transcript.append(e.node);
 chat.append(transcript);
 if(workspace?.legacy_turns?.length){
  const archive=mgEl('details',undefined,'mg-legacy-chat');archive.append(mgEl('summary','Lịch sử cũ (chưa tách ngữ cảnh)'));
  archive.append(mgSub('Chỉ để đối chiếu, không đưa vào context mới.'));
  for(const t of workspace.legacy_turns)archive.append(mgGroup('mg-stack',mgEl('div',t.question,'mg-bubble'),mgEl('p',t.answer||t.error||mgLabels[t.status]||t.status)));
  chat.append(archive)
 }

 requestAnimationFrame(()=>{if(transcript.isConnected)transcript.scrollTop=transcript.scrollHeight});
 const busy=turns.some(t=>['QUEUED','RUNNING'].includes(t.status))||(collab.teams||[]).some(t=>['QUEUED','RUNNING'].includes(t.status));
 const input=mgEl('textarea');input.placeholder='Hỏi hoặc giao việc cho '+assistant.name+'…';input.maxLength=2000;input.setAttribute('aria-label','Yêu cầu cho trợ lý');input.disabled=busy;
 const ownAgents=admin?[]:data.agents.filter(x=>!x.fixed&&x.active);
 const target=mgSelect([['',assistant.name],...ownAgents.map(a=>[a.id,a.name])],workspace?'':storage.getItem('mg-direct-target')||'','Người nhận');target.onchange=()=>storage.setItem('mg-direct-target',target.value);
 if(!admin&&!workspace)chat.append(wfField('Trao đổi với',target));
 const draftKey=workspace?'mg-workspace-draft:'+workspace.workspace_id:'mg-unified-draft';input.value=storage.getItem(draftKey)||'';input.oninput=()=>storage.setItem(draftKey,input.value);
 const file=mgEl('input');file.type='file';file.accept='image/*,application/pdf,.docx';file.hidden=true;
 const fileButton=mgButton('Đính kèm',()=>file.click(),false,'file');fileButton.disabled=busy;
 const fileLabel=mgSub('');file.addEventListener('change',()=>{fileLabel.textContent=file.files[0]?.name||''});
 const mic=mgEl('button',undefined,'composer-btn mic-btn');
 let rid=crypto.randomUUID();
 const send=mgButton('Gửi',async()=>{
  if(v55StaffVoice?.busy)return;
  if(file.files.length){
   if(target.value)throw Error('Tra cứu tệp chỉ gửi cho trợ lý, không giao Agent.');
   const answer=await v55ResearchFile(file.files[0],input.value.trim());
   transcript.append(mgGroup('mg-reply',mgSub(v55InputLabel(answer)),mgEl('p',v55FileText(answer))));
   transcript.scrollTop=transcript.scrollHeight;
   file.value='';fileLabel.textContent='';return;
  }
  if(!input.value.trim())throw Error('Nhập yêu cầu');
  const result=await mgApi('assistant/message',{instruction:input.value,request_id:rid,input_source:v55VoiceDrafts.has(input)?'audio':'text',agent_id:workspace?null:target.value||null,case_id:workspace?.workspace_id||null,
   replace_plan_hash:workspace&&full?.status==='WAITING_PLAN'?full.run.plan_hash:null});
  if(result.kind==='inbox')mgOpenNotifications();
  if(result.kind==='notification')showToast('Đã gửi thông báo đến '+result.message.recipient_name);
  if(result.kind==='admin_action')showToast('Đã chuẩn bị thao tác quản trị');
  if(result.kind==='team')showToast('Đã giao '+result.job.steps.length+' lượt cho Agent');
  v55VoiceDrafts.delete(input);storage.removeItem(draftKey);input.value='';await mgRefresh()
 },true,'arrowup');send.disabled=busy;
 input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&!send.disabled){e.preventDefault();send.click()}});
 chat.append(mgGroup('mg-compose',input,file,fileLabel,mgBetween(admin?mgSub('Thao tác quản trị cần xác nhận'):workspace?mgEl('span'):mgSub('Hội thoại cá nhân'),mgRow(fileButton,mic,send))));
 v55StaffVoice?.destroy();v55StaffVoice=v55AttachVoice(input,mic);mic.hidden=!v55StaffVoice;mic.disabled=busy;

 if(admin){
  info.append(mgSub('Ví dụ: Tạo 3 Agent tra cứu cho '+lawyerLabel('A')),mgSub('Cấp skill <tên Skill> cho <tên Agent>'),mgSub('Phân công <tên Agent> cho '+lawyerLabel('B')),mgButton('Quản lý Agent',()=>mgGo('admin_workforce')),mgButton('Quản lý Skill',()=>switchPage('admin_skills')))
 }else{
  for(const a of ownAgents){
   const tail=workspace?mgStatus(a.status):mgButton('Nhắn',()=>{target.value=a.id;target.onchange();input.focus()});const line=mgLine(a.name,data.categories[a.category],tail,'bot');info.append(line)
  }
  if(!ownAgents.length)info.append(mgEmpty('Chưa được cấp Agent chuyên môn.'));
  info.append(mgSub(workspace?'Giao nhiệm vụ Agent qua kế hoạch của hồ sơ.':'Trao đổi theo nhóm: /nhom 1,2,3 | yêu cầu'));
 }
 if(!workspace)info.append(mgCard('Liên hệ trợ lý khác',mgButton('Gửi thông báo',()=>mgOpenNotifications(true)),mgSub('Chỉ gửi lời nhắn, không giao việc thay chủ sở hữu.')));
 if(current)info.append(mgCard('Tiến độ hồ sơ',mgProgress(current.done,current.total),mgTaskList(current.steps,false)));
 wrap.append(mgGroup('mg-chat-layout',chat,info))
}
function mgRecents(data){
 if(prefs.role==='lawyer'){mgPaintWorkspaces(data.cases);return}
 const r=$('recents');if(!r)return;r.replaceChildren();
 for(const c of [...data.cases].sort((a,b)=>b.created-a.created).slice(0,5)){
  const b=mgEl('button',c.case_code,'recent-link');
  b.title=c.case_code;b.onclick=()=>mgGo(prefs.role==='admin'?'admin_desk':'lawyer_assistant',c.id);r.append(b)
 }
}
let mgWorkspacePoll=null,mgWorkspaceSignature='';
function mgPaintWorkspaces(rows){
 if(prefs.role!=='lawyer')return;
 const r=$('recents');if(!r)return;
 $('recentsLabel').textContent='Workspace hồ sơ';
 const ordered=[...rows].sort((a,b)=>(b.assigned_at||b.created)-(a.assigned_at||a.created));
 const signature=JSON.stringify([ordered.map(c=>[c.id,c.case_code,c.status]),currentPage,mgSelected.lawyer_workspace]);
 if(signature===mgWorkspaceSignature&&r.childNodes.length)return;
 mgWorkspaceSignature=signature;r.replaceChildren();
 for(const c of ordered){
  const active=currentPage==='lawyer_workspace'&&mgSelected.lawyer_workspace===c.id;
  const b=mgEl('button',undefined,'recent-link mg-workspace-link'+(active?' active':''));
  b.title=c.case_code;b.dataset.workspaceId=c.id;b.setAttribute('aria-current',active?'page':'false');
  b.append(mgIcon('folder'),mgEl('span',c.case_code),mgEl('span',mgLabels[c.status]||c.status,'mg-workspace-status'));
  b.onclick=()=>mgGo('lawyer_workspace',c.id);r.append(b)
 }
 if(!ordered.length)r.append(mgSub('Chưa có hồ sơ được giao'))
}
function mgWorkspaceInit(){
 if(demoAccount.role!=='lawyer'||mgWorkspacePoll)return;
 const refresh=async()=>{try{const rows=await mgApi('workspaces');if(!Array.isArray(rows))return;mgPaintWorkspaces(rows)}catch(e){}};
 refresh();mgWorkspacePoll=setInterval(refresh,4000)
}
async function mgLoad(host,generation,force=false){
 if(!mgPageIds.includes(currentPage)||generation!==mgGeneration)return;
 if(mgLoading&&!force)return;
 if(!force&&(mgAction||document.querySelector('dialog.mg-dialog[open]')||['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName)))return;
 const page=currentPage;
 mgLoading=true;
 try{
  const data=await mgApi('state');
  if(generation!==mgGeneration||page!==currentPage)return;
  let full=null,workspace=null;
  if(page==='lawyer_workspace'){
   const cid=mgSelected.lawyer_workspace;
   if(!cid||!data.cases.some(c=>c.id===cid))throw Error('Không tìm thấy hồ sơ trong không gian này');
   workspace=await mgApi('cases/'+cid+'/workspace');full=workspace.case;
   if(workspace.workspace_id!==cid)throw Error('Sai định danh workspace');
   mgSyncUrl()
  }else if(['lawyer_queue','lawyer_case','lawyer_plan'].includes(page)&&mgSelected[page]){
   full=await deskApi('cases/'+mgSelected[page])
  }
  if(generation!==mgGeneration||page!==currentPage)return;
  mgEnsureStream(host,generation,full);
  const signature=JSON.stringify([data.agents,data.lawyers,data.cases,data.intake,full,page,mgSelected[page],workspace,data.private_chat,data.collaboration]);
  if(!force&&signature===mgSignature)return;
  mgSignature=signature;mgSnapshot=data;mgRecents(data);
  const wrap=mgGroup('mg-shell');wrap.dataset.mgPage=page;host.replaceChildren(wrap);
  if(['lawyer_assistant','admin_assistant','lawyer_workspace'].includes(page)){mgAssistant(wrap,data,full,workspace);return}
  if(page==='admin_desk'&&!mgSelected[page]&&mgFilterState(page).layout!=='list'){mgIntakeBoard(wrap,data);return}
  const kind=['admin_workforce','lawyer_bots'].includes(page)?'agents':page==='admin_lawyers'?'lawyers':'cases';
  const list=kind==='agents'?data.agents:kind==='lawyers'?data.lawyers:data.cases;
  const chosen=list.find(x=>x.id===mgSelected[page]);
  if(!chosen)mgOverview(wrap,data,kind);
  else if(kind==='agents')mgAgentDetail(wrap,data,chosen);
  else if(kind==='lawyers')mgLawyerDetail(wrap,data,chosen);
  else mgCaseDetail(wrap,data,chosen,full);
 }catch(e){
  if(generation===mgGeneration&&page===currentPage)host.replaceChildren(mgGroup('mg-shell',mgEmpty(e.message),mgButton('Thử lại',mgRefresh)))
 }finally{mgLoading=false}
}
function mgRender(p){
 const generation=++mgGeneration;
 clearInterval(mgTimer);mgSignature='';
 p.replaceChildren(mgGroup('mg-shell',mgSub('Đang tải...')));
 mgLoad(p,generation,true);
 mgTimer=setInterval(()=>mgLoad(p,generation),2500)
}

function mgEnsureStream(host,generation,full){
 const active=full?.run&&['QUEUED','RUNNING'].includes(full.status);
 const key=active?full.id+':'+full.run.id:null;
 if(key===mgStreamKey)return;
 mgStreamAbort?.abort();mgStreamAbort=null;mgStreamKey=key;
 if(!key)return;
 const abort=new AbortController();mgStreamAbort=abort;
 const watch=async()=>{
  let cursor=full.cursor||0;
  while(!abort.signal.aborted&&generation===mgGeneration){
   try{
    const response=await demoFetch('/api/desk-stream/'+full.id+'?after='+cursor,{signal:abort.signal});
    if(!response.ok||!response.body)break;
    const reader=response.body.getReader(),decoder=new TextDecoder();let buf='';
    for(;;){
     const {value,done}=await reader.read();if(done)break;
     if(abort.signal.aborted||generation!==mgGeneration){await reader.cancel();return}
     buf+=decoder.decode(value,{stream:true});let i,changed=false;
     while((i=buf.indexOf('\n\n'))>=0){
      const part=buf.slice(0,i);buf=buf.slice(i+2);
      const seq=Number((part.match(/^id: (\d+)$/m)||[])[1]);
      if(seq>cursor&&part.includes('data: ')){cursor=seq;changed=true}
     }
     if(changed)await mgLoad(host,generation);
    }
   }catch(e){if(abort.signal.aborted)return;break}
  }
  if(mgStreamAbort===abort){mgStreamAbort=null;mgStreamKey=null}
 };
 watch().catch(()=>{if(mgStreamAbort===abort){mgStreamAbort=null;mgStreamKey=null}})
}

let mgBell=null,mgBellCount=null,mgNotificationTimer=null;
async function mgBellRefresh(){
 if(!mgBell)return;
 try{const x=await mgApi('notifications');mgBellCount.textContent=x.unread?String(x.unread):'';mgBellCount.hidden=!x.unread;mgBell.setAttribute('aria-label','Thông báo'+(x.unread?' ('+x.unread+' chưa đọc)':''))}catch(e){mgBellCount.hidden=true}
}
function mgNotificationInit(){
 if(!['admin','lawyer'].includes(demoAccount.role)||mgBell)return;
 const actions=document.querySelector('.top-actions');if(!actions)return;
 mgBell=mgEl('button',undefined,'round-btn mg-notification-bell');mgBell.type='button';mgBell.title='Thông báo';mgBell.setAttribute('aria-label','Thông báo');
 mgBellCount=mgEl('span','','mg-notification-count');mgBellCount.hidden=true;mgBell.append(mgIcon('bell'),mgBellCount);
 mgBell.onclick=()=>mgOpenNotifications();actions.prepend(mgBell);
 mgBellRefresh();mgNotificationTimer=setInterval(mgBellRefresh,4000)
}
async function mgOpenNotifications(compose=false){
 if(!['admin','lawyer'].includes(demoAccount.role))return;
 if(document.querySelector('#mg-notification-dialog'))return;
 const dialog=mgEl('dialog',undefined,'mg-dialog mg-notification-dialog');dialog.id='mg-notification-dialog';
 dialog.append(mgBetween(mgEl('h2','Thông báo'),mgButton('Đóng',()=>dialog.close())));
 const host=mgGroup('mg-stack',mgSub('Đang tải…'));dialog.append(host);
 document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove(),{once:true});dialog.showModal();
 async function render(){
  try{
   const box=await mgApi('notifications');
   const state=await mgApi('state');
   const targets=state.collaboration.recipients;
   host.replaceChildren();
   const dest=mgSelect([['','Chọn người nhận'],...targets.map(r=>[r.id,r.name])],'','Người nhận thông báo');
   const msg=mgEl('textarea');msg.placeholder='Nội dung lời nhắn hoặc lời mời họp';msg.maxLength=1200;
   let rid=crypto.randomUUID();
   const form=mgCard('Gửi thông báo',wfField('Người nhận',dest),msg,mgButton('Gửi',async()=>{if(!dest.value||!msg.value.trim())throw Error('Chọn người nhận và nhập nội dung');await mgApi('assistant/notify',{recipient:dest.value,message:msg.value,request_id:rid});showToast('Đã gửi thông báo');await render();mgBellRefresh()},true));
   host.append(form);
   if(!box.items.length)host.append(mgEmpty('Chưa có thông báo'));
   for(const m of box.items){
    const card=mgCard(null,mgBetween(mgEl('strong',mgAssistantName(m.sender)),mgSub(mgTime(m.created))),mgEl('p',m.message));
    card.append(mgRow(m.read_at?mgSub('Đã đọc'):mgButton('Đánh dấu đã đọc',async()=>{await mgApi('notifications/'+m.id+'/read',{});await render();mgBellRefresh()}),mgButton('Trả lời',()=>{dest.value=m.sender==='ADMIN'?'admin':'lawyer-'+m.sender.toLowerCase();msg.focus()})));
    host.append(card)
   }
   if(compose)msg.focus()
  }catch(e){host.replaceChildren(mgEmpty(e.message),mgButton('Thử lại',render))}
 }
 await render()
}
