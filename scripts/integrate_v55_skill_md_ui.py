"""Add file import, full Markdown editing, and version download to V5.5."""
from pathlib import Path
import time,shutil
root=Path("backend/app/legal_b")
backup=Path(r"E:\LawVN-Lab\backups")/("v55-skill-md-ui-before-"+time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True,exist_ok=False)
def load(name):
    p=root/name;shutil.copy2(p,backup/name);return p.read_text(encoding="utf-8")
def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError("Unexpected seam: "+a[:160]+" count="+str(s.count(a)))
    return s.replace(a,b,1)
s=load("local_v55_b03.js")
start=s.index("function skillEditor(data,s=null){")
end=s.index("function skillAssign(s,data){",start)
s=s[:start]+'''async function skillDocument(s,revision){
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
const skillTemplate='---\\nname: legal-review\\ndescription: Kiểm tra bản nháp pháp lý khi cần hậu kiểm.\\nmetadata:\\n  lawvn-title: Hậu kiểm pháp lý\\n  version: "1.0"\\n---\\n\\n# Mục tiêu\\n\\nKiểm tra nội dung, căn cứ và dữ kiện.\\n\\n## Quy trình\\n\\n1. Xác định yêu cầu.\\n2. Kiểm tra bằng chứng.\\n3. Ghi lỗi và phần chưa kiểm chứng.\\n\\n## Đầu ra\\n\\nBáo cáo lỗi và đề xuất sửa.\\n';
function skillEditor(data,s=null,upload=false){
 const d=mgEl('dialog',undefined,'mg-dialog skill-md-dialog'),body=mgGroup('mg-stack');
 d.append(mgEl('h2',upload?(s?'Tải phiên bản mới':'Upload Skill'):(s?'Chỉnh sửa SKILL.md':'Tạo SKILL.md')),body);
 const cat=mgSelect(Object.entries(data.categories),s?.domain||'research','Chuyên môn');
 const file=mgEl('input');file.type='file';file.accept='.md,text/markdown';file.setAttribute('aria-label','Chọn file SKILL.md');
 const fileInfo=mgSub('Chọn file .md, UTF-8, tối đa 64 KiB');
 const drop=mgGroup('skill-drop',mgRow(mgIcon('file'),mgEl('strong','Kéo thả hoặc chọn SKILL.md')),file,fileInfo);
 const editor=wfText('',true);editor.classList.add('skill-md-editor');editor.setAttribute('aria-label','Nội dung SKILL.md');
 const report=mgGroup('mg-stack');report.dataset.skillPreview='1';
 let bytes=null,filename='SKILL.md',preview=null,generation=0;
 const save=mgButton('Lưu nháp',async()=>{
  if(!preview||!bytes)throw Error('Cần xem trước và kiểm tra file');
  const p={category:cat.value,filename,file_sha256:preview.file_sha256};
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
 body.append(wfField('Chuyên môn',cat),drop,wfField('SKILL.md',editor),report,mgSub(s?'Phiên bản mới giữ nguyên name; lưu nháp sẽ thu hồi quyền phiên bản cũ.':'Lưu file nháp, duyệt rồi mới cấp cho Agent. Không tự chạy script hoặc cấp tool.'));
 d.append(mgBetween(mgButton('Hủy',()=>d.close()),mgRow(verify,save)));d.addEventListener('close',()=>{generation++;d.remove()},{once:true});document.body.append(d);d.showModal();
 if(!upload){
  if(s){const g=generation;skillDocument(s).then(x=>{if(g!==generation||!d.open)return;bytes=x.bytes;editor.value=new TextDecoder('utf-8',{fatal:true}).decode(bytes);fileInfo.textContent='SKILL.md · v'+s.revision}).catch(e=>showToast(e.message))}
  else{editor.value=skillTemplate;bytes=new TextEncoder().encode(editor.value)}
 }
}
''' + s[end:]
s=one(s,'''admin?mgButton('Tạo Skill',()=>skillEditor(data),true,'plus'):null),mgGroup('skill-split',list,detail)''',
'''admin?mgButton('Upload Skill',()=>skillEditor(data,null,true),true,'file'):null,admin?mgButton('Tạo Skill',()=>skillEditor(data),false,'plus'):null),mgGroup('skill-split',list,detail)''')
s=one(s,'''    const grants=data.agents.filter(a=>a.skill_ids.includes(s.id));
    detail.append(mgEl('h3','Agent được cấp (''',
'''    if(s.document){
     const meta=s.document.frontmatter||{};
     detail.append(mgCard('SKILL.md',mgLine('name',meta.name),mgLine('description',meta.description),mgSub(s.document.source_kind==='UPLOADED_MD'?'File tải lên · '+s.document.bytes+' byte':'File sinh từ thư viện Skill'),mgButton('Tải SKILL.md',()=>skillDownload(s),false,'file')));
     for(const w of s.document.warnings||[])detail.append(mgEl('p',w,'mg-notice'));
     const old=mgEl('details',undefined,'mg-detail');old.append(mgEl('summary','Các phiên bản file ('+(s.version_history||[]).length+')'));
     for(const v of s.version_history||[])old.append(mgLine('v'+v.revision,v.document?.file_sha256||v.sha256,mgButton('Tải .md',()=>skillDownload(s,v.revision))));
     if(s.version_history?.length)detail.append(old)
    }
    const grants=data.agents.filter(a=>a.skill_ids.includes(s.id));
    detail.append(mgEl('h3','Agent được cấp (''')
s=one(s,'''actions.append(mgButton('Chỉnh sửa',()=>skillEditor(data,s),false,'pen'),mgButton('Lưu trữ & thu hồi' ''','''actions.append(mgButton('Chỉnh sửa',()=>skillEditor(data,s),false,'pen'),mgButton('Tải phiên bản mới',()=>skillEditor(data,s,true),false,'file'),mgButton('Lưu trữ & thu hồi' ''') if "mgButton('Lưu trữ & thu hồi' " in s else one(s,'''actions.append(mgButton('Chỉnh sửa',()=>skillEditor(data,s),false,'pen'),mgButton('Lưu trữ & thu hồi',''','''actions.append(mgButton('Chỉnh sửa',()=>skillEditor(data,s),false,'pen'),mgButton('Tải phiên bản mới',()=>skillEditor(data,s,true),false,'file'),mgButton('Lưu trữ & thu hồi',''')
(root/"local_v55_b03.js").write_text(s,encoding="utf-8")
s=load("local_v55_management.js")
start=s.index("function mgCreateSkill(a){");end=s.index("function mgGrantSkill(a,data){",start)
s=s[:start]+'''function mgCreateSkill(a){
 // Upload/creation must follow registry preview -> draft -> approval.
 skillMode='catalog';skillSelection=null;mgGo('admin_skills');
 setTimeout(()=>skillEditor({categories:{research:'Tra cứu',writing:'Văn bản',analysis:'Phân tích',review:'Hậu kiểm',general:'Đa dụng'}},null,true),100)
}
'''+s[end:]
s=s.replace("mgButton('Thêm skill',()=>mgCreateSkill(a)","mgButton('Upload Skill',()=>mgCreateSkill(a)")
(root/"local_v55_management.js").write_text(s,encoding="utf-8")
s=load("local_v55_management.css")
s+="""
/* Standalone Agent Skills documents, no extra design system. */
.skill-md-dialog{width:min(760px,calc(100vw - 24px));max-height:90dvh;overflow:auto}
.skill-md-dialog .skill-md-editor{width:100%;min-height:220px;max-height:45dvh;font-family:ui-monospace,Consolas,monospace;white-space:pre-wrap;font-size:12px;line-height:1.5;resize:vertical}
.skill-drop{display:grid;gap:8px;border:1px dashed var(--line);border-radius:10px;padding:14px;overflow-wrap:anywhere}
.skill-drop.drag{background:var(--soft);outline:2px solid var(--muted)}
.skill-drop input{max-width:100%;font-size:12px;color:var(--text)}
.skill-md-dialog .mg-card{overflow-wrap:anywhere}
@media(max-width:840px){.skill-md-dialog{padding:14px}.skill-md-dialog .skill-md-editor{min-height:180px}}
"""
(root/"local_v55_management.css").write_text(s,encoding="utf-8")
print("SKILL_MD_UI_OK",backup)
