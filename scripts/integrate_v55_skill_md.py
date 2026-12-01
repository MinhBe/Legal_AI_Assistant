"""Wire standalone SKILL.md import/export into V5.5 without a second registry."""
from pathlib import Path
import ast,shutil,time
root=Path("backend/app/legal_b")
backup=Path(r"E:\LawVN-Lab\backups")/("v55-skill-md-before-"+time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True,exist_ok=False)
changes={}
def load(name):
    p=root/name;shutil.copy2(p,backup/name);return p.read_text(encoding="utf-8")
def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError("Unexpected seam: "+a[:160]+" count="+str(s.count(a)))
    return s.replace(a,b,1)

s=load("local_skill_document.py")
s=s.replace('"markdown":original','"skill_file_text":original').replace('{"markdown","runtime_content","display_name"}','{"skill_file_text","runtime_content","display_name"}')
s=one(s,'''    for k in metadata:
        normalized=re.sub(r"[- ]","_",k.lower())
        if normalized in au.SECRET_FIELDS or normalized.startswith(("dahl_token_","api_key_")):
            raise ValueError("Không lưu trường thông tin xác thực trong metadata")''',
'''    def check_keys(node):
        if isinstance(node,dict):
            for k,v in node.items():
                normalized=re.sub(r"[- ]","_",str(k).lower())
                if normalized in au.SECRET_FIELDS or normalized.startswith(("dahl_token_","api_key_")):
                    raise ValueError("Không lưu trường thông tin xác thực trong YAML")
                check_keys(v)
        elif isinstance(node,list):
            for v in node:check_keys(v)
    check_keys(fm)''')
changes["local_skill_document.py"]=s

s=load("local_b03.py")
s=one(s,"from fastapi import HTTPException,Request","from fastapi import HTTPException,Request\nfrom fastapi.responses import Response\nfrom app.legal_b import local_skill_document as md")
s=one(s,'''    return dict(id=sid,name=au.safe(name.strip()),domain=category,content=au.safe(content.strip()),
                sha256=digest(au.safe(content.strip())),revision=1,approved=False,status="DRAFT",
                fixture=False,kind="PROMPT_INSTRUCTION",evaluation_status="NOT_EVALUATED",created_at=time.time(),version_history=[],**extra)''',
'''    s=dict(id=sid,name=au.safe(name.strip()),domain=category,content=au.safe(content.strip()),
                sha256=digest(au.safe(content.strip())),revision=1,approved=False,status="DRAFT",
                fixture=False,kind="PROMPT_INSTRUCTION",evaluation_status="NOT_EVALUATED",created_at=time.time(),version_history=[],**extra)
    s["document"]=md.generated_document(s)
    return s''')
s=one(s,'''                s.setdefault("version_history",[])
        for slug,cat,name,content,ref in SEEDS:''',
'''                s.setdefault("version_history",[])
                if not s.get("document"):
                    s["document"]=md.generated_document(s)
        for slug,cat,name,content,ref in SEEDS:''')
s=one(s,'''return {"skills":[deepcopy(s) for s in self.catalog.values() if not s.get("fixture")],''',
'''return {"skills":[md.public_skill(s) for s in self.catalog.values() if not s.get("fixture")],''')
s=one(s,'''    def check_revision(self,s,d):''','''    def import_document(self,raw,filename,category,file_sha256,sid=None,expected_revision=None,expected_sha256=None):
        doc=md.parse_document(raw,filename)
        if doc["file_sha256"]!=file_sha256:
            raise ValueError("Nội dung file đã thay đổi; hãy xem trước lại")
        slug=doc["frontmatter"]["name"]
        with self.l.lock:
            for other in self.catalog.values():
                if other.get("fixture") or other["id"]==sid:continue
                if (other.get("document") or md.generated_document(other))["frontmatter"]["name"]==slug:
                    raise ValueError("Skill name đã tồn tại; hãy mở Skill đó và tải phiên bản mới")
            content=doc.pop("runtime_content")
            title=doc.pop("display_name")
            if sid:
                s=self.skill(sid)
                if (s["status"]=="ARCHIVED" or s["revision"]!=expected_revision
                    or s["sha256"]!=expected_sha256):
                    raise ValueError("Skill đã thay đổi hoặc lưu trữ")
                current=s.get("document") or md.generated_document(s)
                if slug!=current["frontmatter"]["name"]:
                    raise ValueError("Phiên bản mới phải giữ nguyên name trong YAML")
                if current["file_sha256"]==file_sha256 and s["domain"]==category:
                    return md.public_skill(s)
                old=deepcopy({k:v for k,v in s.items() if k!="version_history"})
                s.setdefault("version_history",[]).append(old)
                s.update(name=title,domain=category,content=content,document=doc,
                         sha256=file_sha256,revision=s["revision"]+1,approved=False,
                         status="DRAFT",evaluation_status="NOT_EVALUATED",updated_at=time.time())
                s.pop("approved_by",None);s.pop("approved_at",None)
                # Existing authority fence invalidates pending work and grants.
                self.detach(sid)
            else:
                sid=uuid4().hex
                s=skill_row(sid,title,category,content,origin="UPLOADED_MD",
                            scope_owner=None,source={"method":"markdown_upload"})
                s.update(content=content,sha256=file_sha256,document=doc)
                self.catalog[sid]=s
            self.l.save()
            return md.public_skill(s)

    def document_bytes(self,sid,revision=None):
        with self.l.lock:
            s=self.skill(sid)
            if revision is not None and revision!=s["revision"]:
                s=next((x for x in s["version_history"] if x["revision"]==revision),None)
                if s is None:raise HTTPException(404,"Không tìm thấy phiên bản Skill")
            doc=s.get("document") or md.generated_document(s)
            raw=doc["skill_file_text"].encode("utf-8")
            if md.sha(raw)!=doc["file_sha256"]:
                raise HTTPException(409,"Hash file Skill không khớp")
            return raw,doc["file_sha256"]

    def check_revision(self,s,d):''')
s=one(s,'''            if s.get("status")=="ARCHIVED" or s["revision"]!=d.expected_revision:
                raise ValueError("Skill đã thay đổi hoặc lưu trữ")''',
'''            if s.get("status")=="ARCHIVED" or s["revision"]!=d.expected_revision:
                raise ValueError("Skill đã thay đổi hoặc lưu trữ")
            if (s.get("document") or {}).get("source_kind")=="UPLOADED_MD":
                raise ValueError("Skill Markdown phải sửa bằng file SKILL.md đầy đủ")''')
s=one(s,'''            s["sha256"]=digest(s["content"])
            self.detach(sid)''',
'''            s["sha256"]=digest(s["content"])
            s["document"]=md.generated_document(s)
            self.detach(sid)''')
s=one(s,'''            if s.get("status")!="DRAFT":raise ValueError("Chỉ duyệt Skill nháp")
            s.update(approved=True''',
'''            if s.get("status")!="DRAFT":raise ValueError("Chỉ duyệt Skill nháp")
            doc=s.get("document") or md.generated_document(s)
            if md.sha(doc["skill_file_text"].encode("utf-8"))!=doc["file_sha256"] or md.sha(s["content"].encode("utf-8"))!=doc["runtime_sha256"]:
                raise ValueError("Hash file hoặc chỉ dẫn Skill không khớp")
            s.update(approved=True''')
s=one(s,'''    @app.post("/api/b03/skills")
    def create''',
'''    async def read_md(req):
        if req.headers.get("content-type","").split(";",1)[0].strip().lower()!="text/markdown":
            raise HTTPException(415,"Chỉ nhận text/markdown UTF-8")
        raw=await req.body()
        if len(raw)>md.MAX_BYTES:
            raise HTTPException(413,"File tối đa 64 KiB")
        return raw

    def document_error(exc):
        return HTTPException(422,str(exc))

    @app.post("/api/b03/skills/preview")
    async def preview(req:Request,filename:str="SKILL.md"):
        allowed(req,True)
        raw=await read_md(req)
        try:
            doc=md.parse_document(raw,filename)
            return {**md.public_document(doc),"content":doc["runtime_content"],"display_name":doc["display_name"]}
        except ValueError as exc:raise document_error(exc) from None

    @app.post("/api/b03/skills/import")
    async def import_new(req:Request,category:Literal["research","writing","analysis","review","general"],
                         file_sha256:str,filename:str="SKILL.md"):
        allowed(req,True)
        raw=await read_md(req)
        try:return b().import_document(raw,filename,category,file_sha256)
        except ValueError as exc:raise document_error(exc) from None

    @app.post("/api/b03/skills/{sid}/import")
    async def import_revision(sid:str,req:Request,category:Literal["research","writing","analysis","review","general"],
                              file_sha256:str,expected_revision:int,expected_sha256:str,filename:str="SKILL.md"):
        allowed(req,True)
        raw=await read_md(req)
        try:return b().import_document(raw,filename,category,file_sha256,sid,expected_revision,expected_sha256)
        except ValueError as exc:raise document_error(exc) from None

    @app.get("/api/b03/skills/{sid}/document")
    def get_document(sid:str,req:Request,revision:int|None=None):
        allowed(req)
        raw,sha=b().document_bytes(sid,revision)
        return Response(raw,media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition":'attachment; filename="SKILL.md"',"X-Skill-SHA256":sha})

    @app.post("/api/b03/skills")
    def create''')
changes["local_b03.py"]=s

s=load("local_management.py")
s=one(s,'''if k not in {"version_history","source"}} for sid in a.get("skill_ids", [])''',
'''if k not in {"version_history","source","document"}} for sid in a.get("skill_ids", [])''')
# Existing management state must not include original source bytes for all skills.
s=one(s,'''if k not in {"version_history","source"}} for s in self.l.meta["skills"].values()''',
'''if k not in {"version_history","source","document"}} for s in self.l.meta["skills"].values()''')
s=one(s,'''                if len(ids) >= 8:
                    raise ValueError("Tối đa 8 kỹ năng cho một Agent")
                ids.append(d.skill_id)''',
'''                if len(ids) >= 8:
                    raise ValueError("Tối đa 8 kỹ năng cho một Agent")
                from app.legal_b.local_skill_document import MAX_AGENT_BYTES
                total=sum(len(x["content"].encode("utf-8")) for x in self.skills(a))
                if total+len(s["content"].encode("utf-8"))>MAX_AGENT_BYTES:
                    raise ValueError("Tổng chỉ dẫn Skill của Agent vượt 96 KiB; hãy giảm số lượng hoặc độ dài")
                ids.append(d.skill_id)''')
# Preserve the existing legacy inline creation API for old clients, but
# new UI routes creation through a Markdown document with an explicit review.
changes["local_management.py"]=s

s=load("local_audit.py")
s=one(s,'''    normalized = re.sub(r"[- ]", "_", str(key).lower())
    if normalized in SECRET_FIELDS''',
'''    normalized = re.sub(r"[- ]", "_", str(key).lower())
    if normalized=="skill_file_text" and isinstance(value,str):
        raw=value.encode("utf-8")
        return {"format":"markdown","bytes":len(raw),"sha256":sha256(raw).hexdigest(),
                "storage":"skill_registry_revision"}
    if normalized in SECRET_FIELDS''')
# Explicitly keep body receipt only (raw source can contain invalid/rejected data).
s=one(s,'''        if len(raw)<=131072:
            try:
                base["body"]=json.loads(raw) if raw else None''',
'''        if re.fullmatch(r"/api/b03/skills/(?:preview|import|[A-Za-z0-9_-]+/import)",path):
            base["body"]={"format":"markdown","bytes":len(raw),"sha256":sha256(raw).hexdigest()}
        elif len(raw)<=131072:
            try:
                base["body"]=json.loads(raw) if raw else None''')
changes["local_audit.py"]=s

s=load("local_preview.py")
# Keep legacy fixture endpoint from approving real B03 rows.
s=one(s,'''            if not s or s["sha256"]!=digest:raise ValueError("Stale approval")''',
'''            if not s or not s.get("fixture") or s["sha256"]!=digest:raise ValueError("Stale or non-fixture approval")''')
changes["local_preview.py"]=s

s=load("local_v55.py")
s=one(s,'''    get_ok=req.method=="GET" and (rest=="state" or re.fullmatch(r"learning/[a-f0-9]{32}",rest))''',
'''    get_ok=req.method=="GET" and (rest=="state" or re.fullmatch(r"learning/[a-f0-9]{32}|skills/[A-Za-z0-9_-]+/document",rest))''')
s=one(s,'''    post_ok=req.method=="POST" and (rest=="skills" or re.fullmatch(
        r"skills/[A-Za-z0-9_-]+/(?:revise|approve|archive)|''',
'''    post_ok=req.method=="POST" and (rest in {"skills","skills/preview","skills/import"} or re.fullmatch(
        r"skills/[A-Za-z0-9_-]+/(?:revise|approve|archive|import)|''')
s=one(s,'''    if len(body)>32768:raise HTTPException(413,"B03 request too large")''',
'''    markdown=post_ok and bool(re.fullmatch(r"skills/(?:preview|import|[A-Za-z0-9_-]+/import)",rest))
    if len(body)>(65536 if markdown else 32768):raise HTTPException(413,"B03 request too large")''')
s=one(s,'''                headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who,"Content-Type":"application/json",**local_audit.forwarded()},
                content=body)
        return Response(r.content,status_code=r.status_code,media_type="application/json")
    except httpx.HTTPError:
        raise HTTPException(503,"Runtime B03 chưa sẵn sàng") from None''',
'''                headers={"X-LawVN-Lab":"1","X-LawVN-Demo-Account":who,"Content-Type":req.headers.get("content-type","") if markdown else "application/json",**local_audit.forwarded()},
                params=list(req.query_params.multi_items()),content=body)
        result_headers={k:r.headers[k] for k in ("content-type","content-disposition","x-skill-sha256") if k in r.headers}
        return Response(r.content,status_code=r.status_code,headers=result_headers)
    except httpx.HTTPError:
        raise HTTPException(503,"Runtime B03 chưa sẵn sàng") from None''')
changes["local_v55.py"]=s

for name,s in changes.items():ast.parse(s)
for name,s in changes.items():(root/name).write_text(s,encoding="utf-8")
p=Path("backend/requirements-local.txt")
shutil.copy2(p,backup/"requirements-local.txt")
s=p.read_text(encoding="utf-8")
if "pyyaml" not in s.lower():p.write_text(s.rstrip()+"\nPyYAML==6.0.3\n",encoding="utf-8")
print("SKILL_MD_INTEGRATED",backup,list(changes))
