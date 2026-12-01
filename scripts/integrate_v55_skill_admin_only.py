"""Disable Skill file intake and centralize skill authority in the Admin registry."""
from pathlib import Path
import ast,shutil,time
root=Path("backend/app/legal_b")
backup=Path(r"E:\LawVN-Lab\backups")/("v55-skill-admin-only-before-"+time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True,exist_ok=False)
changes={}
def load(name):
    p=root/name;shutil.copy2(p,backup/name);return p.read_text(encoding="utf-8")
def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError("Unexpected seam: "+a[:120]+" count="+str(s.count(a)))
    return s.replace(a,b,1)
s=load("local_b03.py")
a=s.index("    async def read_md(req):")
b=s.index('    @app.get("/api/b03/skills/{sid}/document")',a)
s=s[:a]+'''    # Former file-intake endpoints are deliberately retired. Keep an explicit
    # response for cached clients, and retain the internal parser for existing
    # archived SKILL.md revisions. No file bytes enter the registry here.
    @app.post("/api/b03/skills/preview")
    @app.post("/api/b03/skills/import")
    @app.post("/api/b03/skills/{sid}/import")
    def intake_disabled(req:Request,sid:str|None=None):
        allowed(req,True)
        raise HTTPException(410,"Đã bỏ nhập file Skill. Admin quản lý thư viện trực tiếp.")

'''+s[b:]
# Existing imported revisions remain exportable. New edits are generated
# from the administrator's text; preserve the original document in history.
s=one(s,'''            if (s.get("document") or {}).get("source_kind")=="UPLOADED_MD":
                raise ValueError("Skill Markdown phải sửa bằng file SKILL.md đầy đủ")
''','')
s=one(s,'''            s["document"]=md.generated_document(s)
            self.detach(sid)''','''            s["document"]=md.generated_document(s)
            s.pop("approved_by",None);s.pop("approved_at",None)
            self.detach(sid)''')
changes["local_b03.py"]=s
s=load("local_v55.py")
s=one(s,'''    who=actor(req,{"admin","dev"})
    get_ok=req.method=="GET" and (rest=="state"''','''    who=actor(req,{"admin","dev"})
    if req.method=="POST" and re.fullmatch(r"skills/(?:preview|import|[A-Za-z0-9_-]+/import)",rest):
        if who!="admin":raise HTTPException(403,"Chỉ Admin quản trị Skill")
        raise HTTPException(410,"Đã bỏ nhập file Skill. Admin quản lý thư viện trực tiếp.")
    get_ok=req.method=="GET" and (rest=="state"''')
s=one(s,'''rest in {"skills","skills/preview","skills/import"}''','''rest=="skills"''')
s=one(s,'''(?:revise|approve|archive|import)|agents''','''(?:revise|approve|archive)|agents''')
s=one(s,'''    markdown=post_ok and bool(re.fullmatch(r"skills/(?:preview|import|[A-Za-z0-9_-]+/import)",rest))
    if len(body)>(65536 if markdown else 32768):raise HTTPException(413,"B03 request too large")''','''    if len(body)>32768:raise HTTPException(413,"B03 request too large")''')
s=one(s,'''req.headers.get("content-type","") if markdown else "application/json"''','''"application/json"''')
# Reject lawyer skill/agent mutations before proxying, in addition to the
# runtime's existing only_admin gate.
s=one(s,'''    if not allowed:raise HTTPException(404,"Không tìm thấy chức năng quản lý")
    body=await req.body()''','''    if not allowed:raise HTTPException(404,"Không tìm thấy chức năng quản lý")
    if req.method=="POST" and (rest=="agents" or rest=="cases" or rest.startswith("agents/")) and who!="admin":
        raise HTTPException(403,"Chỉ Admin quản trị và cấp quyền nhân sự")
    body=await req.body()''')
changes["local_v55.py"]=s
s=load("local_management.py")
s=one(s,'''                    "current": current, "skills": self.skills(a), "data_access": "NOT_ADMITTED",''','''                    "current": current, "skills": (self.skills(a) if who=="admin" else
                        [{k:s[k] for k in ("id","name","revision","domain")} for s in self.skills(a)]),
                    "data_access": "NOT_ADMITTED",''')
s=one(s,'''                    and (who == "admin" or any(s["id"] in {x["id"] for x in b["skills"]} for b in rows))],''','''                    and who=="admin"],''')
# The old inline endpoint bypassed the library draft/review cycle. Keep the
# method for historical/internal fixtures, but retire the public shortcut.
s=one(s,'''        only_admin(req)
        return {"id": mg().add_skill(aid, d)}''','''        only_admin(req)
        raise HTTPException(410,"Tạo Skill trong thư viện Admin, duyệt rồi cấp cho Agent")''')
changes["local_management.py"]=s
s=load("local_v55_b03.js")
a=s.index("async function skillMdApi(");b=s.index("function skillAssign(",a)
s=s[:a]+'''function skillEditor(data,s=null){
 if(demoId!=='admin')return;
 skillDialog(s?'Chỉnh sửa Skill':'Tạo Skill',body=>{
  const name=wfText(s?.name||''),content=wfText(s?.content||'',true);
  const category=mgSelect(Object.entries(data.categories),s?.domain||'research','Chuyên môn');
  content.style.minHeight='200px';
  body.append(wfField('Tên Skill',name),wfField('Chuyên môn',category),wfField('Chỉ dẫn Markdown',content),
   mgSub(s?'Lưu phiên bản mới sẽ thu hồi quyền phiên bản cũ. Duyệt lại trước khi cấp.':'Admin tạo nháp, duyệt và cấp từ thư viện. Backend lưu theo định dạng SKILL.md.'));
  return async()=>{const x=await skillApi(s?'skills/'+s.id+'/revise':'skills',{name:name.value,content:content.value,category:category.value,expected_revision:s?.revision??null});skillSelection=x.id;showToast('Đã lưu bản nháp')}
 },'Lưu nháp')
}
'''+s[b:]
s=one(s,'''admin?mgButton('Upload Skill',()=>skillEditor(data,null,true),true,'file'):null,admin?mgButton('Tạo Skill',()=>skillEditor(data),false,'plus'):null''','''admin?mgButton('Tạo Skill',()=>skillEditor(data),true,'plus'):null''')
s=one(s,'''mgButton('Tải phiên bản mới',()=>skillEditor(data,s,true),false,'file'),''','')
changes["local_v55_b03.js"]=s
s=load("local_v55_management.js")
a=s.index("function mgCreateSkill(");b=s.index("function mgGrantSkill(",a)
s=s[:a]+s[b:]
s=one(s,'''   if(admin&&!a.fixed)area.append(mgRow(mgButton('Upload Skill',()=>mgCreateSkill(a),true,'plus'),mgButton('Cấp skill đã có',()=>mgGrantSkill(a,data))));''','''   if(admin&&!a.fixed)area.append(mgButton('Cấp Skill',()=>mgGrantSkill(a,data),true,'plus'),mgButton('Mở thư viện Skill',()=>mgGo('admin_skills')));
   if(!admin)area.append(mgSub('Skill do Admin cấp. Luật sư chỉ sử dụng, không chỉnh sửa hoặc tự cấp quyền.'));''')
s=one(s,'''mgEl('div',s.content,'mg-result'));''','''admin?mgEl('div',s.content,'mg-result'):null);''')
changes["local_v55_management.js"]=s
s=load("local_v55_management.css")
if "/* Standalone Agent Skills documents" in s:
    s=s.split("/* Standalone Agent Skills documents",1)[0].rstrip()+"\n"
changes["local_v55_management.css"]=s
for name,s in changes.items():
    if name.endswith(".py"):ast.parse(s)
for name,s in changes.items():(root/name).write_text(s,encoding="utf-8")
print("ADMIN_SKILL_ONLY",str(backup),list(changes))
