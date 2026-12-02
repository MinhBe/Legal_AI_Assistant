/* Explicit report submission, not an escalation or a chat message. */
async function feedbackApi(options={},query=''){
 const r=await demoFetch('/api/feedback'+query,options);
 const x=await r.json();if(!r.ok)throw Error(typeof x.detail==='string'?x.detail:'Không gửi được phản hồi');return x
}
function feedbackInit(){
 if(!['customer','lawyer','admin'].includes(demoAccount.role)||document.getElementById('feedbackBtn'))return;
 const actions=document.querySelector('.top-actions');if(!actions)return;
 const b=mgEl('button',undefined,'round-btn feedback-button');b.id='feedbackBtn';b.type='button';
 b.title='Phản hồi';b.setAttribute('aria-label','Phản hồi');
 b.append(mgIcon('feedback-report'));b.onclick=feedbackOpen;
 if(mgBell)mgBell.after(b);else actions.prepend(b)
}
function feedbackOpen(){
 if(document.querySelector('#feedbackDialog'))return;
 const dialog=mgEl('dialog',undefined,'mg-dialog feedback-dialog');dialog.id='feedbackDialog';
 const input=mgEl('textarea');input.id='feedbackMessage';input.maxLength=2000;input.rows=5;
 input.placeholder='Mô tả lỗi hoặc vấn đề bạn gặp phải…';input.setAttribute('aria-label','Nội dung phản hồi');
 let rid=crypto.randomUUID();
 const error=mgEl('p','','feedback-error');error.hidden=true;error.setAttribute('role','status');
 const counter=mgSub('0/2000');
 const send=mgButton('Gửi phản hồi',async()=>{
  error.hidden=true;
  if(!input.value.trim()){error.textContent='Nhập nội dung phản hồi.';error.hidden=false;input.focus();return}
  input.disabled=true;
  try{
   await feedbackApi({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:input.value,request_id:rid})});
   dialog.close();showToast('Đã gửi phản hồi cho lập trình viên')
  }catch(e){error.textContent=e.message;error.hidden=false}
  finally{input.disabled=false}
 },true);
 send.disabled=true;
 input.addEventListener('input',()=>{rid=crypto.randomUUID();counter.textContent=input.value.length+'/2000';send.disabled=!input.value.trim();error.hidden=true});
 dialog.append(mgBetween(mgEl('h2','Phản hồi'),mgButton('Đóng',()=>dialog.close())),mgSub('Gửi vấn đề gặp phải cho lập trình viên.'),input,mgBetween(counter,send),error);
 document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove(),{once:true});dialog.showModal();input.focus()
}
function feedbackRender(host){
 host.replaceChildren();
 const list=mgGroup('mg-stack feedback-list'),wrap=mgGroup('mg-shell');
 let offset=0,seq=0;const limit=50;
 async function refresh(){
  const token=++seq;
  list.replaceChildren(mgEmpty('Đang tải…'));
  try{
   const result=await feedbackApi({},'?limit='+limit+'&offset='+offset);
   if(token!==seq||!host.contains(list)||currentPage!=='esc_queue'||prefs.role!=='dev')return;
   list.replaceChildren();
   if(!result.items.length)list.append(mgEmpty('Chưa có phản hồi.'));
   for(const row of result.items){
    const role={customer:'Khách hàng',lawyer:'Luật sư',admin:'Quản lý'}[row.role]||'Người dùng';
    const body=mgEl('p',row.message,'feedback-text');
    const card=mgCard(null,mgBetween(mgRow(mgIcon('user'),mgEl('strong',row.sender),mgSub(role)),mgSub(new Date(row.created_at).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'}))),body);
    card.dataset.reportId=row.id;list.append(card)
   }
   if(offset||result.has_more){
    const controls=mgRow();
    if(offset)controls.append(mgButton('Trang trước',()=>{offset=Math.max(0,offset-limit);return refresh()}));
    if(result.has_more)controls.append(mgButton('Trang sau',()=>{offset+=limit;return refresh()}));
    list.append(controls)
   }
  }catch(e){if(token===seq&&host.contains(list))list.replaceChildren(mgEmpty(e.message))}
 }
 wrap.append(mgHead('Vấn đề cần xử lý','Phản hồi do người dùng chủ động gửi.','feedback-report',mgButton('Làm mới',()=>{offset=0;return refresh()},false,'refresh')),list);
 host.append(wrap);refresh()
}
