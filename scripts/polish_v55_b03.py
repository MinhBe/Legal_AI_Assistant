"""B03 UI wiring and version/approval safeguards."""
from pathlib import Path
import ast,shutil,time
root=Path("backend/app/legal_b")
backup=Path(r"E:\LawVN-Lab\backups")/("v55-b03-polish-before-"+time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True,exist_ok=False)
changes={}
def load(name):
    p=root/name;shutil.copy2(p,backup/name);return p.read_text(encoding="utf-8")
def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError("Unexpected seam: "+a[:160]+" count="+str(s.count(a)))
    return s.replace(a,b,1)

s=load("local_management.py")
s=one(s,'''    skill_id: str
    enabled: bool''','''    skill_id: str
    enabled: bool
    skill_revision: int | None = None
    skill_sha256: str | None = None''')
s=one(s,'''            if d.enabled and s.get("scope_owner") not in {None,a["owner"]}:
                raise ValueError("Kỹ năng chỉ được cấp trong phạm vi luật sư đã học")
            ids = a["skill_ids"]''',
'''            if d.enabled and s.get("scope_owner") not in {None,a["owner"]}:
                raise ValueError("Kỹ năng chỉ được cấp trong phạm vi luật sư đã học")
            if d.enabled and (s.get("origin") not in {None,"ADMIN_INLINE"} or s.get("revision",1)>1):
                if d.skill_revision!=s["revision"] or d.skill_sha256!=s["sha256"]:
                    raise ValueError("Phiên bản Skill đã thay đổi; hãy làm mới")
            if d.enabled and d.skill_revision is not None and (d.skill_revision!=s["revision"] or d.skill_sha256!=s["sha256"]):
                raise ValueError("Sai phiên bản Skill")
            ids = a["skill_ids"]''')
changes["local_management.py"]=s

s=load("local_v55_management.js")
s=one(s,"const available=data.catalog.filter(s=>!a.skill_ids?.includes(s.id));",
        "const available=data.catalog.filter(s=>!a.skill_ids?.includes(s.id)&&(!s.scope_owner||s.scope_owner===a.owner));")
s=one(s,'''return async()=>{if(!select.value)throw Error('Chưa có kỹ năng khả dụng');await mgApi('agents/'+a.id+'/grants',{expected_epoch:a.epoch,skill_id:select.value,enabled:true})}''',
'''return async()=>{const s=available.find(s=>s.id===select.value);if(!s)throw Error('Chưa có kỹ năng khả dụng');await mgApi('agents/'+a.id+'/grants',{expected_epoch:a.epoch,skill_id:s.id,enabled:true,skill_revision:s.revision,skill_sha256:s.sha256})}''')
s=one(s,''' if(admin&&!a.fixed)panel.append(mgButton('Cấu hình & phân công',()=>mgConfigure(a,data),true,'pen'));''',
''' if(admin&&!a.fixed)panel.append(mgButton('Cấu hình & phân công',()=>mgConfigure(a,data),true,'pen'),mgButton('Xóa Agent',async()=>{if(!confirm('Ngừng sử dụng '+a.name+' và giữ toàn bộ lịch sử? Quyền và nhiệm vụ chưa hoàn tất sẽ bị thu hồi.'))return;await skillApi('agents/'+a.id+'/delete',{expected_epoch:a.epoch});mgSelected[currentPage]=null;await mgRefresh()},false,'trash'));''')
s=one(s,''' const answer=wfText(artifact.reply,true);answer.style.minHeight='230px';body.append(wfField('Nội dung khách sẽ nhận',answer));
  return async()=>{await mgApi('cases/'+c.id+'/reply',{run_id:r.id,sha256:r.approval_hash,reply:answer.value});showToast('Đã lưu phiên bản mới')}''',
''' const answer=wfText(artifact.reply,true),reason=wfText('',true);answer.style.minHeight='230px';reason.placeholder='Ví dụ: sửa văn phong, bổ sung điều kiện hoặc sửa thông tin sai';body.append(wfField('Nội dung khách sẽ nhận',answer),wfField('Ghi chú lý do sửa (không bắt buộc)',reason));
  return async()=>{await mgApi('cases/'+c.id+'/reply',{run_id:r.id,sha256:r.approval_hash,reply:answer.value,reason:reason.value});showToast('Đã lưu phiên bản mới và ghi chú')}''')
s=one(s,''' if(r.status==='RELEASED'&&c.delivery)host.append(mgCard('Đã trả khách',mgEl('div',c.delivery.reply,'mg-result')));''',
''' if(r.status==='RELEASED'&&c.delivery){host.append(mgCard('Đã trả khách',mgEl('div',c.delivery.reply,'mg-result')));if(c.learning)host.append(skillCaseCard(c.learning))}''')
# Admin's bottom navigation remains compact, with four primary tabs.
s=one(s,"['admin_desk','folder','Hồ sơ']]:prefs.role", "['admin_desk','folder','Hồ sơ'],['admin_skills','layers','Skill']]:prefs.role")
changes["local_v55_management.js"]=s
s=load("local_v55_management.css")
s+="""
/* Skill library and review workbench: V5.5 light/dark, mobile detail flow. */
.skill-split{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(260px,1fr);gap:14px;align-items:start}
.skill-split>.mg-grid{grid-template-columns:repeat(auto-fill,minmax(min(100%,205px),1fr))}
.skill-split>.mg-card{overflow-wrap:anywhere}
.skill-split .mg-result{white-space:pre-wrap}
.skill-split a{color:var(--text);text-decoration:underline}
@media(max-width:840px){.skill-split{grid-template-columns:minmax(0,1fr)}.skill-split>.mg-grid{grid-template-columns:1fr}.skill-split .mg-tile{padding:12px}.skill-split>.mg-card{scroll-margin-top:65px}}
"""
changes["local_v55_management.css"]=s

s=load("local_b03.py")
s=one(s,'''class LearnItem(Strict):''','''class CoderDraft(Strict):
    pattern:str
    name:str=Field(min_length=1,max_length=80)
    content:str=Field(min_length=1,max_length=4000)
    evidence_hash:str
    review_ack:Literal[True]

class LearnItem(Strict):''')
s=one(s,'''    def delete_agent(self,aid,d):''','''    def propose_model_skill(self,jid,d):
        with self.l.lock:
            j=self.get_job(jid)
            if j["status"]!="COMPLETED" or j["evidence_hash"]!=d.evidence_hash:
                raise ValueError("Chưa có kết quả học đúng phiên bản")
            item=next((x for x in j["analysis"]["items"] if x["pattern"]==d.pattern),None)
            if not item:raise ValueError("Đề xuất AI không tồn tại")
            if d.pattern in j["drafts"]:
                raise ValueError("Đề xuất đã có Skill nháp; Admin có thể chỉnh sửa phiên bản đó")
            if not d.name.strip() or not d.content.strip():
                raise ValueError("Thiếu chỉ dẫn đã được Coder rà soát")
            if j["case_code"] in d.content or j["case_id"] in d.content:
                raise ValueError("Không đưa định danh hồ sơ vào Skill")
            sid=uuid4().hex
            s=skill_row(sid,d.name,PATTERNS[d.pattern][0],d.content,
                         origin="CASE_LEARNING",scope_owner=j["owner"],
                         source={"learning_id":jid,"pattern":d.pattern,"evidence_ids":item["evidence_ids"],
                                 "evidence_hash":j["evidence_hash"],"method":"model_proposal_coder_reviewed",
                                 "reviewed_by":"dev","reviewed_at":time.time()})
            self.catalog[sid]=s;j["drafts"][d.pattern]=sid
            self.l.save()
            return deepcopy(s)

    def delete_agent(self,aid,d):''')
s=one(s,'''    @app.get("/api/b03/learning/{jid}")
    def detail''','''    @app.post("/api/b03/learning/{jid}/propose")
    def propose(jid:str,d:CoderDraft,req:Request):
        if allowed(req)!="dev":raise HTTPException(403,"Chỉ Coder chuyển đề xuất AI đã rà soát")
        return b().propose_model_skill(jid,d)
    @app.get("/api/b03/learning/{jid}")
    def detail''')
# Store claim actor and never queue on a historical row automatically.
s=one(s,'''            self.l.save()
            # The model cannot invent a scope, grant a tool, or create a skill.''',
'''            with au.scope(actor="learning-agent",source="learning",case_id=j["case_id"],run_id=j["run_id"]):
                self.l.save()
            # The model cannot invent a scope, grant a tool, or create a skill.''')
changes["local_b03.py"]=s
s=load("local_v55.py")
s=one(s,'''learning/[a-f0-9]{32}/(?:run|draft)",rest))''',
'''learning/[a-f0-9]{32}/(?:run|draft|propose)",rest))''')
s=one(s,'''    if post_ok and who!="admin":raise HTTPException(403,"Chỉ Admin được thay đổi Skill và Agent")''',
'''    if post_ok and rest.endswith("/propose"):
        if who!="dev":raise HTTPException(403,"Chỉ Coder chuyển đề xuất AI đã rà soát")
    elif post_ok and who!="admin":
        raise HTTPException(403,"Chỉ Admin được thay đổi Skill và Agent")''')
changes["local_v55.py"]=s

s=load("local_v55_b03.js")
s=one(s,'''raw.replaceChildren(mgEl('summary','Bằng chứng học & kết quả AI'),mgEl('pre',JSON.stringify({analysis:x.analysis,coverage:x.coverage,evidence:x.evidence,receipt:x.receipt},null,2),'audit-json'))''',
'''raw.replaceChildren(mgEl('summary','Bằng chứng học & kết quả AI'),mgEl('pre',JSON.stringify({analysis:x.analysis,coverage:x.coverage,evidence:x.evidence,receipt:x.receipt},null,2),'audit-json'));
      if(x.analysis?.items?.length){
       const panel=mgCard('Đề xuất AI cần rà soát',mgSub('Không đưa chi tiết khách hàng vào thư viện chung. Coder chỉ gửi nháp; Admin duyệt và cấp.'));
       for(const item of x.analysis.items){
        const p=j.proposals.find(p=>p.pattern===item.pattern);
        if(!p)continue;
        const entry=mgCard(p.name,mgSub('Ưu tiên '+item.priority+' · '+item.evidence_ids.join(', ')),mgEl('div',item.rationale,'mg-result'),mgEl('div',item.proposed_instruction,'mg-result'));
        if(!p.draft_id)entry.append(mgButton('Rà soát và gửi Skill nháp',()=>skillDialog('Khái quát hóa chỉ dẫn',body=>{
         const n=wfText(p.name),c=wfText(item.proposed_instruction,true);c.style.minHeight='200px';
         const ack=mgEl('input');ack.type='checkbox';body.append(wfField('Tên Skill',n),wfField('Chỉ dẫn đã loại dữ liệu hồ sơ',c),mgRow(ack,mgSub('Tôi đã kiểm tra và loại thông tin khách hàng, dữ liệu riêng và chỉ dẫn vượt quyền.')));
         return async()=>{if(!ack.checked)throw Error('Cần rà soát trước khi gửi');await skillApi('learning/'+j.id+'/propose',{pattern:item.pattern,name:n.value,content:c.value,evidence_hash:x.evidence_hash,review_ack:true});showToast('Đã gửi bản nháp cho Admin')}
        },'Gửi nháp'),true,'plus'));
        panel.append(entry)
       }
       detail.insertBefore(panel,raw)
      }''')
changes["local_v55_b03.js"]=s

for name,s in changes.items():
    if name.endswith(".py"):ast.parse(s)
for name,s in changes.items():(root/name).write_text(s,encoding="utf-8")
print("B03_POLISH_OK",backup,list(changes))
