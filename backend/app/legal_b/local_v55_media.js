// Attach only at the existing V5.5 composers; keep account selection in demoFetch.
const v55VoiceDrafts = new WeakSet();
let v55StaffVoice;
function v55AttachVoice(field, button) {
 return window.attachVoice?.(field,{baseUrl:'/api/voice',button,
  headers:{'X-LawVN-Demo-Account':demoId},protocols:['lawvn-demo.'+demoId],
  onText:()=>v55VoiceDrafts.add(field),renderButton:(mic,recording)=>{
   mic.innerHTML=icon(recording?'stop':'mic');
  }});
}
function v55InputLabel(meta) {
 const source={audio:'Giọng nói',file:'Tệp',text:'Văn bản'}[meta?.source];
 return source ? `Nguồn: ${source} · ${meta.language==='en'?'Tiếng Anh':meta.language==='vi'?'Tiếng Việt':'Ngôn ngữ khác'}` : '';
}
async function v55ResearchFile(file, question) {
 const data=new FormData();data.append('file',file);if(question)data.append('question',question);
 const resp=await demoFetch('/api/assistant/research/file',{method:'POST',body:data});
 const result=await resp.json();
 if(!resp.ok)throw Error(typeof result.detail==='string'?result.detail:'Chưa đọc được tệp.');
 return result;
}
function v55FileText(result) {
 const refs=result.citations.map(c=>c.display);
 return [result.answer,refs.length?'Căn cứ: '+refs.join('; '):''].filter(Boolean).join('\n\n');
}
function v55FormsView(parent) {
 const heading=document.createElement('h2');heading.textContent='Biểu mẫu';
 const frame=document.createElement('iframe');frame.title='Biểu mẫu Word';frame.className='v55-forms';
 frame.src='/forms?account='+encodeURIComponent(demoId);
 parent.replaceChildren(heading,frame);
}
