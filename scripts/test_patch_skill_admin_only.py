from pathlib import Path
import shutil,time,ast
p=Path("backend/app/legal_b/local_b03.py")
s=p.read_text(encoding="utf-8")
s=s.replace('    @app.post("/api/b03/skills/{sid}/import")\n    def intake_disabled(req:Request,sid:str|None=None):','    def intake_disabled(req:Request):')
needle='    @app.get("/api/b03/skills/{sid}/document")'
assert s.count(needle)==1
s=s.replace(needle,'''    @app.post("/api/b03/skills/{sid}/import")
    def intake_revision_disabled(sid:str,req:Request):
        return intake_disabled(req)

'''+needle)
ast.parse(s);p.write_text(s,encoding="utf-8")
p=Path("backend/tests/test_local_skill_document_pg.py")
backup=Path(r"E:\LawVN-Lab\backups")/("test_local_skill_document_pg-before-"+time.strftime("%Y%m%d-%H%M%S")+".py")
shutil.copy2(p,backup)
s=p.read_text(encoding="utf-8")
s=s.replace("from app.legal_b.local_management import PlanDecision","from app.legal_b.local_management import PlanDecision,register_management")
s=s.replace("app.state.lab=l;register_b03(app)","app.state.lab=l;register_b03(app);register_management(app)")
a=s.index("def test_preview_import_exact_bytes_and_reload(")
b=s.index("def test_uploaded_body_reaches_worker_without_tool_grants(",a)
s=s[:a]+'''def test_retired_upload_keeps_historical_bytes(lab,pg):
    raw=b"\\xef\\xbb\\xbf"+raw_skill(body="# Hậu kiểm\\n\\nKiểm tra bằng chứng.\\n").replace(b"\\n",b"\\r\\n")
    c=client(lab)
    before=set(lab.b03.catalog)
    assert preview(c,raw).status_code==410
    assert upload(c,raw).status_code==410
    assert set(lab.b03.catalog)==before
    s=lab.b03.import_document(raw,"SKILL.md","review",md.sha(raw))
    sid=s["id"]
    again=build(pg,True);cc=client(again)
    rr=cc.get(f"/api/b03/skills/{sid}/document",headers=h("dev"))
    assert rr.status_code==200 and rr.content==raw and rr.headers["X-Skill-SHA256"]==md.sha(raw)
    assert "skill_file_text" not in cc.get("/api/b03/state",headers=h()).text

def test_only_admin_controls_skills(lab):
    c=client(lab);raw=raw_skill();aid=new_agent(lab)
    payload={"name":"Admin skill","category":"review","content":"# Review evidence"}
    r=c.post("/api/b03/skills",headers=h(),json=payload)
    assert r.status_code==200,r.text
    s=r.json();sid=s["id"];path=f"/api/b03/skills/{sid}"
    approve={"expected_revision":s["revision"],"sha256":s["sha256"]}
    assert c.post(path+"/approve",headers=h(),json=approve).status_code==200
    a=lab.meta["agents"][aid]
    gp={"expected_epoch":a["epoch"],"skill_id":sid,"enabled":True,
        "skill_revision":s["revision"],"skill_sha256":s["sha256"]}
    grant_path=f"/api/manage/agents/{aid}/grants"
    for who in ["dev","lawyer-a","lawyer-b","customer-x",""]:
        assert preview(c,raw,who).status_code==403
        assert upload(c,raw,who).status_code==403
        assert c.post("/api/b03/skills",headers=h(who),json=payload).status_code==403
        assert c.post(path+"/approve",headers=h(who),json=approve).status_code==403
        assert c.post(grant_path,headers=h(who),json=gp).status_code==403
    assert c.post(path+"/import",headers=h(markdown=True),content=raw).status_code==410
    assert c.post(grant_path,headers=h(),json=gp).status_code==200
    with patch.object(dahl,"info",return_value={}):
        view=lab.management.snapshot("lawyer-a")
    assigned=next(x for x in view["agents"] if x["id"]==aid)
    assert view["catalog"]==[] and assigned["skills"][0]["id"]==sid
    assert "content" not in assigned["skills"][0]
    assert c.get(path+"/document",headers=h("lawyer-a")).status_code==403
    assert c.get(path+"/document",headers=h("dev")).status_code==200
    gp.update(expected_epoch=a["epoch"],enabled=False)
    assert c.post(grant_path,headers=h("lawyer-a"),json=gp).status_code==403
    assert c.post(grant_path,headers=h(),json=gp).status_code==200
    assert not lab.management.skills(a)

def test_admin_revision_retains_old_source_and_revokes_grant(lab,pg):
    c=client(lab);raw=raw_skill();aid=new_agent(lab)
    s=lab.b03.import_document(raw,"SKILL.md","review",md.sha(raw));sid=s["id"]
    lab.b03.approve(sid,rev(s));grant(lab,aid,lab.b03.skill(sid))
    cid=new_case(lab);run=propose(lab,lab.management,cid)
    path=f"/api/b03/skills/{sid}"
    rr=c.post(path+"/revise",headers=h(),json={"name":"Review v2","category":"review",
        "content":"# Review v2\\nCheck citations and dates.","expected_revision":1})
    assert rr.status_code==200,rr.text
    latest=rr.json()
    assert latest["revision"]==2 and latest["status"]=="DRAFT"
    assert run["status"]=="CANCELLED" and sid not in lab.meta["agents"][aid]["skill_ids"]
    assert c.get(path+"/document?revision=1",headers=h()).content==raw
    assert md.parse_document(c.get(path+"/document",headers=h()).content)["runtime_content"]==latest["content"]
    with pytest.raises(ValueError):lab.b03.approve(sid,rev(s))
    lab.b03.approve(sid,rev(latest))
    grant(lab,aid,lab.b03.skill(sid))
    assert pg.read("local_preview_meta")["skills"][sid]["revision"]==2

'''+s[b:]
s=s.replace('s=upload(c,raw).json()\n    lab.b03.approve','s=lab.b03.import_document(raw,"SKILL.md","review",md.sha(raw))\n    lab.b03.approve')
ast.parse(s);p.write_text(s,encoding="utf-8")
print("POLICY_TESTS_UPDATED",str(backup))
