"""SKILL.md format and PostgreSQL lifecycle tests; no real Dahl or live registry changes."""
from copy import deepcopy
from unittest.mock import patch
import hashlib
import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.legal_b import local_skill_document as md,local_audit as au,local_dahl as dahl
from app.legal_b.local_b03 import register_b03,Revision
from app.legal_b.local_management import PlanDecision,register_management
from test_local_b03_pg import pg,lab,build,grant,new_agent,new_case,rev
from test_local_v55_management import propose,receipt

def raw_skill(name="legal-review",body="# Review\n\nCheck original evidence and recipient.\n",extra=""):
    return ("---\nname: "+name+"\ndescription: Review legal drafts.\n"+extra+"---\n"+body).encode("utf-8")
def h(actor="admin",markdown=False):
    out={"X-LawVN-Demo-Account":actor}
    if markdown:out["Content-Type"]="text/markdown;charset=utf-8"
    return out
def client(l):
    app=FastAPI();app.state.lab=l;register_b03(app);register_management(app)
    return TestClient(app)
def preview(c,raw,actor="admin",filename="SKILL.md"):
    return c.post("/api/b03/skills/preview",params={"filename":filename},headers=h(actor,True),content=raw)
def upload(c,raw,actor="admin",**kw):
    opts={"filename":"SKILL.md","category":"review","file_sha256":md.sha(raw),**kw}
    return c.post("/api/b03/skills/import",params=opts,headers=h(actor,True),content=raw)

@pytest.mark.parametrize("raw",[
    b"# No YAML",
    b"---\nname: UPPER\n description: x\n---\nBody",
    raw_skill("-invalid"),
    raw_skill("double--hyphen"),
    b"---\nname: test\ndescription: \"\"\n---\nBody",
    b"---\nname: test\nname: test2\ndescription: x\n---\nBody",
    b"---\nname: test\ndescription: &a x\nmetadata: *a\n---\nBody",
    b"---\nname: test\ndescription: !thing x\n---\nBody",
    raw_skill(extra='metadata:\n  version: 1.0\n'),
    raw_skill(body=""),
    raw_skill(body="a"*65536),
    raw_skill(body="bad \x00"),
    raw_skill(body="api_key=EXAMPLE_SECRET"),
    raw_skill(extra='metadata:\n  password: "private"\n'),
    b"\xff",
],ids=["no-frontmatter","invalid-yaml","leading-hyphen","double-hyphen","empty-description","duplicate-key","alias","tag","numeric-version","empty-body","oversize","nul","credential","secret-field","invalid-utf8"])
def test_reject_bad_files(raw):
    with pytest.raises(ValueError):md.parse_document(raw)

@pytest.mark.parametrize("name",["../SKILL.md","C:\\SKILL.md","SKILL.zip","/SKILL.md","bad\n.md"])
def test_filename_bound(name):
    with pytest.raises(ValueError):md.parse_document(raw_skill(),name)

def test_realistic_metadata_and_no_tool_authority():
    d=md.parse_document(raw_skill(extra='license: Apache-2.0\ncompatibility: Requires Python\nallowed-tools: Bash Read\nmetadata:\n  version: "1.0"\n  lawvn-title: "Hậu kiểm"\ncustom-field: example\n',body="# Hậu kiểm\nUse references/check.md and scripts/check.py.\n"))
    assert d["frontmatter"]["name"]=="legal-review"
    assert d["display_name"]=="Hậu kiểm"
    assert d["tools_granted"] is False and d["resources_available"] is False
    assert len(d["warnings"])==4
    assert "custom-field" in d["skill_file_text"] and "custom-field" not in d["frontmatter"]

def test_admin_upload_no_category_keeps_historical_bytes(lab,pg):
    raw=b"\xef\xbb\xbf"+raw_skill(body="# Hậu kiểm\n\nKiểm tra bằng chứng.\n").replace(b"\n",b"\r\n")
    c=client(lab)
    before=set(lab.b03.catalog)
    assert preview(c,raw).status_code==200
    assert set(lab.b03.catalog)==before
    response=c.post("/api/b03/skills/import",params={"file_sha256":md.sha(raw),"filename":"SKILL.md"},headers=h(markdown=True),content=raw)
    assert response.status_code==200,response.text
    s=response.json()
    assert s["domain"]=="general"
    assert upload(c,raw).status_code==422
    sid=s["id"]
    again=build(pg,True);cc=client(again)
    rr=cc.get(f"/api/b03/skills/{sid}/document",headers=h("dev"))
    assert rr.status_code==200 and rr.content==raw and rr.headers["X-Skill-SHA256"]==md.sha(raw)
    assert "skill_file_text" not in cc.get("/api/b03/state",headers=h()).text

def test_only_admin_controls_skills(lab):
    c=client(lab);raw=raw_skill();aid=new_agent(lab)
    payload={"name":"Admin skill","content":"# Review evidence"}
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
    assert c.post(path+"/import",headers=h(markdown=True),content=raw).status_code==422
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
        "content":"# Review v2\nCheck citations and dates.","expected_revision":1})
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

def test_uploaded_body_reaches_worker_without_tool_grants(lab):
    c=client(lab);aid=new_agent(lab)
    raw=raw_skill(body="# Verify\nSKILL_TEST_MARKER check the evidence.\n",extra="allowed-tools: Bash Read\n")
    s=lab.b03.import_document(raw,"SKILL.md","review",md.sha(raw))
    lab.b03.approve(s["id"],rev(s));grant(lab,aid,lab.b03.skill(s["id"]))
    cid=new_case(lab);r=propose(lab,lab.management,cid)
    lab.management.decide_plan(cid,"lawyer-a",PlanDecision(run_id=r["id"],sha256=r["plan_hash"],action="confirm"))
    with patch.object(dahl,"call_dahl",return_value=receipt("Checked evidence")) as mock:
        assert lab.desk.tick()
    assert "SKILL_TEST_MARKER" in str(mock.call_args.args[1])
    assert "allowed-tools" not in str(mock.call_args.args[1])
    assert r["skill_snapshot"][aid][0]["sha256"]==md.sha(raw)

def test_generated_skills_portable_and_audited(lab,pg):
    c=client(lab)
    for s in lab.b03.state("admin")["skills"]:
        r=c.get("/api/b03/skills/"+s["id"]+"/document",headers=h())
        assert r.status_code==200
        doc=md.parse_document(r.content)
        assert doc["file_sha256"]==s["document"]["file_sha256"]
        assert doc["runtime_content"]==s["content"]
    raw=raw_skill(body="# Exact source\nSAMPLE_CONTENT_MARKER\n")
    with au.scope(actor="admin",request_id="md-audit"):
        s=lab.b03.import_document(raw,"SKILL.md","review",md.sha(raw))
    with pg.connect() as db:
        payload=db.execute(f"SELECT payload FROM {au.TABLE} WHERE subject_id=%s AND action='SKILL_CREATED' ORDER BY seq DESC LIMIT 1",(s["id"],)).fetchone()[0]
    serialized=json.dumps(payload)
    assert "skill_registry_revision" in serialized and md.sha(raw) in serialized
    assert "SAMPLE_CONTENT_MARKER" in serialized # sanitized runtime body remains searchable
    assert "name: legal-review\\n" not in serialized # raw source is not copied into audit

def test_public_qpdf_example_not_general_password_bypass():
    doc=md.parse_document(raw_skill(body="Example: qpdf --password=mypassword --decrypt sample.pdf output.pdf"))
    assert "mypassword" in doc["skill_file_text"]
    assert "mypassword" not in doc["runtime_content"]
    with pytest.raises(ValueError):
        md.parse_document(raw_skill(body="qpdf --password=real-password-example --decrypt a.pdf b.pdf"))
    with pytest.raises(ValueError):
        md.parse_document(raw_skill(body="password=mypassword"))
