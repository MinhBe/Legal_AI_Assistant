/* B01 screens inside the existing V5.5 shell. Uses original design tokens. */
const wfDomains={general:'Agent đa dụng',labor:'Luật lao động',insurance:'BHXH và thai sản',contract:'Hợp đồng',review:'Kiểm định'};
const wfOwners={POOL:'Kho nhân sự AI',A:lawyerLabel('A'),B:lawyerLabel('B'),C:lawyerLabel('C')};
const wfActions={create:'Tạo Bot',transfer:'Phân công / điều chuyển',revoke:'Thu hồi',activate:'Kích hoạt'};
let wfGeneration=0,wfData=null,wfPoll=null;
function wfEl(t,text,cls){const e=document.createElement(t);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
function wfFlex(...children){const e=wfEl('div');Object.assign(e.style,{display:'flex',gap:'9px',alignItems:'center',flexWrap:'wrap'});e.append(...children);return e}
function wfButton(text,fn,primary=false){const b=wfEl('button',text,primary?'action-button':'ghost-button');b.onclick=async()=>{b.disabled=true;try{await fn()}catch(e){showToast(e.message)}finally{b.disabled=false}};return b}
function wfSelect(items,value){const e=wfEl('select');for(const [k,n] of items){const o=wfEl('option',n);o.value=k;e.append(o)}if(value!==undefined)e.value=value;return e}
function wfField(label,el){const d=wfEl('div',undefined,'field');d.append(wfEl('label',label),el);return d}
function wfText(value,area=false){const e=wfEl(area?'textarea':'input');e.value=value;return e}
function wfCard(title){const d=wfEl('section',undefined,'surface-card');d.style.marginBottom='14px';if(title)d.append(wfEl('h2',title));return d}
function wfTag(t){return wfEl('span',t,'tag')}
function wfDetails(t,x){const d=wfEl('details');const p=wfEl('pre',JSON.stringify(x,null,2));Object.assign(p.style,{whiteSpace:'pre-wrap',overflowWrap:'anywhere',fontSize:'12px',padding:'12px',background:'var(--soft)',borderRadius:'10px',maxHeight:'360px',overflow:'auto'});d.append(wfEl('summary',t),p);return d}
function wfCheck(text){const i=wfEl('input');i.type='checkbox';const l=wfEl('label');Object.assign(l.style,{display:'flex',alignItems:'flex-start',gap:'9px',color:'var(--muted)',fontSize:'13px',margin:'10px 0'});l.append(i,wfEl('span',text));return [l,i]}
async function wfApi(path,data){
 const r=await demoFetch('/api/workforce/'+path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const x=await r.json();if(!r.ok)throw Error(typeof x.detail==='string'?x.detail:JSON.stringify(x.detail||x));return x;
}
async function wfRefresh(){wfData=await wfApi('state');renderWorkforcePage($('workspacePage'),prefs.role==='admin',wfData)}
function wfProvider(data){
 const c=wfCard('Kết nối mô hình');
 c.append(wfFlex(wfTag(data.provider.configured?'Dahl · '+data.provider.key_count+' key được bật':'Dahl · cấu hình bị chặn'),wfTag('Demo local'),wfTag('1 lời gọi / thao tác')));
 if(data.provider.disabled_count!=null)c.append(wfEl('p','Tổng cấu hình: '+data.provider.configured_total+' · Đã vô hiệu hóa: '+data.provider.disabled_count+' · Chưa xác nhận inference hoàn chỉnh cho toàn bộ key.','role-muted'));
 c.append(wfEl('p','Pool key lưu ở server. Mỗi Agent dùng model Dahl. Nội dung gửi đi được lọc thông tin nhận dạng; không tự fallback.','role-muted'));
 if(data.provider.cooldown_s)c.append(wfEl('p','Đang cooldown '+data.provider.cooldown_s+' giây.','notice'));
 return c;
}
async function wfTransfer(b,owner){
 if(owner===b.owner)return;
 if(b.active_runs&&!confirm('Bot đang có công việc. Điều chuyển sẽ thu hồi quyền của run cũ. Tiếp tục?'))return;
 await wfApi('bots/'+b.id+'/change',{action:'transfer',owner,expected_epoch:b.epoch});showToast('Đã phân công Bot cho '+wfOwners[owner]);await wfRefresh()
}
function wfBot(b,admin,data){
 const d=wfEl('article',undefined,'surface-card');Object.assign(d.style,{padding:'14px',marginBottom:'10px',minWidth:'0'});
 d.dataset.botId=b.id;d.dataset.owner=b.owner;
 const title=wfEl('div',b.name);title.style.fontWeight='620';
 d.append(wfFlex(wfTag(b.active?(b.active_runs?'Đang làm việc':'Sẵn sàng'):'Đã thu hồi'),wfTag(wfDomains[b.domain]||b.domain)),title);
 const meta=wfEl('p',(b.model_profile||data.provider.default).split('/').pop()+' · '+b.active_runs+'/'+b.capacity+' công việc');
 meta.className='role-muted';d.append(meta,wfEl('div','Epoch '+b.epoch+' · Ngân sách mẫu '+(b.spent_units+b.reserved_units)+'/'+b.budget,'role-muted'));
 if(admin){
  d.draggable=true;d.ondragstart=e=>{e.dataTransfer.setData('text/plain',b.id);e.dataTransfer.effectAllowed='move'};
  const dest=wfSelect(Object.entries(wfOwners),b.owner);
  d.append(wfField('Phân công',dest),wfFlex(wfButton('Điều chuyển',()=>wfTransfer(b,dest.value)),wfButton(b.active?'Thu hồi':'Kích hoạt',async()=>{if(b.active&&!confirm('Thu hồi Bot và quyền của công việc đang chạy?'))return;await wfApi('bots/'+b.id+'/change',{action:b.active?'revoke':'activate',expected_epoch:b.epoch});await wfRefresh()})));
 }else if(b.active){
  d.append(wfButton('Giao việc',()=>{switchPage('lawyer_queue')},true));
 }
 return d
}
function wfBoard(data){
 const c=wfCard('Bảng phân công nhân sự');
 c.append(wfEl('p','Kéo Bot giữa các cột hoặc chọn luật sư nhận. Mỗi Bot chỉ thuộc một vị trí tại một thời điểm.','role-muted'));
 const board=wfEl('div');board.id='wfBoard';Object.assign(board.style,{display:'grid',gridTemplateColumns:'repeat(4,minmax(216px,1fr))',gap:'12px',overflowX:'auto',paddingBottom:'8px'});
 for(const [owner,label] of Object.entries(wfOwners)){
  const lane=wfEl('section');lane.dataset.lane=owner;Object.assign(lane.style,{border:'1px solid var(--line)',borderRadius:'14px',padding:'12px',background:'var(--panel)',minHeight:'230px'});
  const bots=data.bots.filter(b=>b.owner===owner);
  const heading=wfFlex(wfEl('strong',label),wfTag(String(bots.length)));heading.style.marginBottom='12px';lane.append(heading);
  if(!bots.length)lane.append(wfEl('p','Chưa có Bot','role-muted'));
  bots.forEach(b=>lane.append(wfBot(b,true,data)));
  lane.ondragover=e=>{e.preventDefault();e.dataTransfer.dropEffect='move';lane.style.outline='2px solid var(--muted)'};
  lane.ondragleave=()=>{lane.style.outline='none'};
  lane.ondrop=async e=>{e.preventDefault();lane.style.outline='none';const id=e.dataTransfer.getData('text/plain');const b=data.bots.find(x=>x.id===id);if(b)try{await wfTransfer(b,owner)}catch(err){showToast(err.message)}};
  board.append(lane)
 }
 c.append(board);return c
}
function wfProposal(p,data){
 const a=p.payload.action,bot=data.bots.find(x=>x.id===a.bot_id);
 const d=wfEl('div',undefined,'notice');d.style.marginTop='10px';
 d.append(wfFlex(wfTag(p.status),wfEl('strong',wfActions[a.action]||a.action)));
 d.append(wfEl('p',(a.name||bot?.name||a.bot_id||'')+(a.domain?' · '+wfDomains[a.domain]:'')+(a.owner?' → '+wfOwners[a.owner]:'')));
 if(a.reason)d.append(wfEl('p',a.reason));
 d.append(wfDetails('Nội dung và hash đề xuất',{payload:p.payload,sha256:p.sha256}));
 if(p.status==='PENDING'&&p.expires_at>Date.now()/1000)d.append(wfFlex(wfButton('Xác nhận thực hiện',async()=>{await wfApi('master/'+p.id+'/apply',{sha256:p.sha256});showToast('Đã áp dụng đề xuất');await wfRefresh()},true),wfButton('Từ chối',async()=>{await wfApi('master/'+p.id+'/reject',{sha256:p.sha256});await wfRefresh()})));
 return d;
}
function wfMaster(data){
 const c=wfCard('Master Agent');c.id='wfMaster';
 c.append(wfEl('p','Điều phối bằng ngôn ngữ tự nhiên. Master dùng Dahl để đề xuất, Quản lý duyệt từng hành động trước khi thay đổi registry.','role-muted'));
 const model=wfSelect(data.provider.models.map(m=>[m,m]),data.provider.default);
 const q=wfText('Tạo một Bot chuyên luật lao động, tên Bot Lao động, phân công cho '+lawyerLabel('C')+'.',true);q.id='wfMasterInput';
 const [consent,check]=wfCheck('Tôi xác nhận đây là lệnh thử nghiệm hư cấu, được gửi đến Dahl.');
 const result=wfEl('div');result.id='wfMasterResult';
 c.append(wfField('Model',model),wfField('Yêu cầu điều phối',q),consent,wfButton('Hỏi Master',async()=>{
  if(!check.checked)throw Error('Xác nhận dữ liệu thử nghiệm trước khi gửi.');
  result.replaceChildren(wfEl('p','Master đang phân tích yêu cầu…','role-muted'));
  try{
   const r=await wfApi('master',{instruction:q.value,model:model.value,synthetic_confirmed:true});
   wfData.proposals.push(...r.proposals);
   result.replaceChildren(wfEl('p',r.summary),wfTag(r.receipt.provider+' · '+r.receipt.elapsed_ms+' ms'),wfDetails('Biên nhận model thật',r.receipt));
   r.proposals.forEach(p=>result.append(wfProposal(p,wfData)));
   if(!r.proposals.length)result.append(wfEl('p','Không có hành động cần thực hiện.','role-muted'));
  }catch(e){result.replaceChildren(wfEl('p',e.message,'notice'));throw e}
 },true),result);
 const old=data.proposals.filter(p=>p.status==='PENDING'&&p.expires_at>Date.now()/1000);
 if(old.length){c.append(wfEl('h3','Đề xuất đang chờ duyệt'));old.forEach(p=>c.append(wfProposal(p,data)))}
 return c
}
function wfCreate(data){
 const c=wfCard('Đăng ký Bot mới');const name=wfText('Bot chuyên môn mới');name.id='wfNewName';
 const domain=wfSelect(Object.entries(wfDomains),'labor'),owner=wfSelect(Object.entries(wfOwners),'POOL'),model=wfSelect(data.provider.models.map(m=>[m,m]),data.provider.default);
 const grid=wfEl('div',undefined,'two-col');grid.append(wfField('Tên Bot',name),wfField('Chuyên môn',domain),wfField('Phân công ban đầu',owner),wfField('Model profile',model));c.append(grid,wfButton('Tạo Bot',async()=>{await wfApi('bots',{name:name.value,domain:domain.value,owner:owner.value,model:model.value});showToast('Đã đăng ký Bot');await wfRefresh()},true));
 return c
}
function wfTasks(data,admin){
 const c=wfCard('Công việc và kết quả');c.id='wfTaskList';
 wfFillTasks(c,data,admin);
 return c
}
function wfFillTasks(c,data,admin){
 c.replaceChildren(wfFlex(wfEl('h2','Công việc và kết quả'),wfTag(data.worker_auto?'Worker tự động':'Worker thủ công'),wfButton('Làm mới',async()=>{const s=await wfApi('state');wfData=s;wfFillTasks(c,s,admin)})));
 if(!data.tasks.length)c.append(wfEl('p','Chưa có công việc.','role-muted'));
 for(const t of [...data.tasks].reverse().slice(0,30)){
  const d=wfEl('article',undefined,'notice');d.style.marginTop='10px';
  const run=t.run||{},bot=data.bots.find(b=>b.id===t.agent),status=run.status||'NOT_ADMITTED';
  d.append(wfFlex(wfTag(status),wfTag(wfOwners[t.owner]||t.owner),wfEl('strong',bot?.name||t.agent)),wfEl('p',t.query||''));
  if(t.error)d.append(wfEl('p',t.error));
  if(t.output){
   const receipt=t.output.model_receipt;
   if(receipt){d.append(wfTag(receipt.provider+' · '+receipt.model+' · '+receipt.elapsed_ms+' ms'),wfEl('p',receipt.output),wfDetails('Biên nhận inference',receipt))}
   else d.append(wfEl('p','Thực thi fixture, chưa gọi mô hình.'));
   d.append(wfTag('Chưa phải tư vấn pháp lý'),wfDetails('Căn cứ mẫu và checkpoint',t.output.evidence));
  }
  if(!admin&&['QUEUED','RUNNING'].includes(status))d.append(wfButton('Hủy công việc',async()=>{await wfApi('tasks/'+t.run_id+'/cancel',{});await wfRefresh()}));
  d.append(wfDetails('Run và lịch sử',run));c.append(d)
 }
}
function wfLawyer(data){
 const c=wfCard('Nhân sự của tôi');const grid=wfEl('div',undefined,'two-col');
 data.bots.forEach(b=>grid.append(wfBot(b,false,data)));
 if(!data.bots.length)c.append(wfEl('p','Quản lý chưa cấp Agent cho bạn.','notice'));else c.append(grid);
 c.append(wfButton('Mở hàng đợi hồ sơ',()=>switchPage('lawyer_queue'),true));
 return [c]
}
function wfAudit(data){
 const c=wfCard('Nhật ký điều phối');if(!data.audit.length)c.append(wfEl('p','Chưa có thao tác điều phối mới.','role-muted'));
 [...data.audit].reverse().slice(0,12).forEach(a=>{const line=wfEl('div',undefined,'notice');line.style.marginTop='7px';line.append(wfFlex(wfTag(a.kind),wfEl('span',a.bot_id||''),wfEl('small',new Date(a.at*1000).toLocaleString('vi-VN'))));line.append(wfDetails('Biên nhận',a));c.append(line)});return c;
}
async function renderWorkforcePage(p,admin,prefetched=null){
 const token=++wfGeneration;clearInterval(wfPoll);
 p.replaceChildren();const wrap=wfEl('div',undefined,'content-wrap');wrap.style.maxWidth=admin?'1360px':'1050px';
 const head=wfEl('div',undefined,'page-head'),heading=wfEl('div');heading.append(wfEl('h1',admin?'Điều phối nhân sự AI':'Nhân sự AI của '+demoAccount.name),wfEl('p',admin?'Quản lý đội ngũ Bot, phân công cho luật sư và điều phối bằng Master Agent.':'Chỉ hiển thị Bot và công việc được phân công cho tài khoản demo này.'));
 head.append(heading,wfButton('Làm mới',wfRefresh));wrap.append(head,wfEl('div','Demo local · tài khoản mô phỏng, chưa phải SSO. Không nhập hồ sơ thật.','notice'));p.append(wrap);
 try{
  const data=prefetched||await wfApi('state');if(token!==wfGeneration||currentPage!==(admin?'admin_workforce':'lawyer_bots'))return;
  wfData=data;
  if(admin){wrap.append(wfBoard(data),wfProvider(data),wfCard('Điều phối hồ sơ'));wrap.lastElementChild.append(wfButton('Mở B02 — Hồ sơ & điều phối',()=>switchPage('admin_desk'),true));wrap.append(wfAudit(data))}
  else{wrap.append(...wfLawyer(data),wfProvider(data))}
  wfPoll=setInterval(async()=>{if(currentPage!==(admin?'admin_workforce':'lawyer_bots')||token!==wfGeneration){clearInterval(wfPoll);return}if(!wfData?.tasks.some(t=>['QUEUED','RUNNING'].includes(t.run?.status)))return;try{const latest=await wfApi('state');if(token!==wfGeneration)return;wfData=latest;const list=$('wfTaskList');if(list)wfFillTasks(list,latest,admin)}catch(e){}},1800)
 }catch(e){wrap.append(wfEl('p','Không tải được Workforce: '+e.message,'notice'))}
}
