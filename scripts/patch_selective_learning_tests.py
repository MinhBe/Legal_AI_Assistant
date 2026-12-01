"""Regression adjustments for the explicit source -> selected learning session flow."""
from pathlib import Path
import ast,shutil,time
base=Path(r"E:\LawVN-Lab\backups")
backup=base/("v55-selective-learning-tests-before-"+time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True)
def load(p):
    shutil.copy2(p,backup/p.name)
    return p.read_text(encoding="utf-8")
def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError("Unexpected test seam: "+a[:100]+" count="+str(s.count(a)))
    return s.replace(a,b,1)
p=Path("backend/tests/test_local_b03_pg.py");s=load(p)
s=s.replace("DeleteAgent,CoderDraft,prompt_view,register_b03","DeleteAgent,CoderDraft,LearningSelection,SourceSelection,prompt_view,register_b03")
s=one(s,'''def analyze(l,j):
    with patch.object''','''def start_selected(l,source,target=None,request_id=None):
    d=LearningSelection(owner=source["source_owner"],customer=source["source_customer"],
        target_owner=target or source["source_owner"],request_id=request_id or uuid4().hex,
        sources=[SourceSelection(source_id=source["id"],evidence_hash=source["evidence_hash"])])
    return l.b03.jobs[l.b03.select_learning(d)["id"]]

def analyze(l,j):
    if j.get("kind")=="SOURCE":
        j=start_selected(l,j)
    with patch.object''')
s=one(s,'''    assert j["status"]=="QUEUED"
    corrections=''', '''    assert j["kind"]=="SOURCE" and j["status"]=="READY_FOR_ANALYSIS"
    with patch.object(dahl,"call_dahl") as call:
        assert l.b03.tick() is False
        call.assert_not_called()
    corrections=''')
s=s.replace("    analyze(l,j)\n", "    j=analyze(l,j)\n").replace(";analyze(l,j)", ";j=analyze(l,j)")
s=one(s,'''    s=restored.b03.draft(k["id"],"DRAFT_EDIT")
    assert restored.b03.draft(k["id"],"DRAFT_EDIT")["id"]==s["id"]
    restored.b03.request_learning(k["id"])
    with pytest.raises(ValueError):restored.b03.request_learning(k["id"])''',
'''    with pytest.raises(HTTPException):restored.b03.draft(k["id"],"DRAFT_EDIT")
    with pytest.raises(HTTPException):restored.b03.request_learning(k["id"])
    rid=uuid4().hex
    selected=start_selected(restored,k,request_id=rid)
    assert start_selected(restored,k,request_id=rid)["id"]==selected["id"]
    selected=analyze(restored,selected)
    s=restored.b03.draft(selected["id"],"DRAFT_EDIT")
    assert restored.b03.draft(selected["id"],"DRAFT_EDIT")["id"]==s["id"]''')
s=one(s,'''    l=lab;cid,r,j=released(l)
    if mode=="interrupted":''','''    l=lab;cid,r,j=released(l);j=start_selected(l,j)
    if mode=="interrupted":''')
s=one(s,'''    l=lab;cid,r,j=released(l)
    with au.scope(actor="admin",request_id="b03-audit"):''','''    l=lab;cid,r,j=released(l);j=analyze(l,j)
    with au.scope(actor="admin",request_id="b03-audit"):''')
ast.parse(s);p.write_text(s,encoding="utf-8")

p=Path("backend/tests/test_local_skill_document_pg.py")
s=load(p)
s=one(s,'''    assert preview(c,raw).status_code==410
    assert upload(c,raw).status_code==410
    assert set(lab.b03.catalog)==before
    s=lab.b03.import_document(raw,"SKILL.md","review",md.sha(raw))''',
'''    assert preview(c,raw).status_code==200
    assert set(lab.b03.catalog)==before
    response=c.post("/api/b03/skills/import",params={"file_sha256":md.sha(raw),"filename":"SKILL.md"},headers=h(markdown=True),content=raw)
    assert response.status_code==200,response.text
    s=response.json()
    assert s["domain"]=="general"
    assert upload(c,raw).status_code==422''')
s=one(s,'''    payload={"name":"Admin skill","category":"review","content":"# Review evidence"}''','''    payload={"name":"Admin skill","content":"# Review evidence"}''')
s=one(s,'''    assert c.post(path+"/import",headers=h(markdown=True),content=raw).status_code==410''','''    assert c.post(path+"/import",headers=h(markdown=True),content=raw).status_code==422''')
s=s.replace("def test_retired_upload_keeps_historical_bytes","def test_admin_upload_no_category_keeps_historical_bytes")
ast.parse(s);p.write_text(s,encoding="utf-8")
print("SELECTIVE_LEARNING_TEST_PATCH_OK",backup)
