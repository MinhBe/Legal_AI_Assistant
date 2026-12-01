"""B03 local integration on real PostgreSQL, isolated schema, no real Dahl."""
import json,threading,time
from copy import deepcopy
from uuid import uuid4
from unittest.mock import patch
from pathlib import Path
import pytest
from fastapi import FastAPI,HTTPException
from fastapi.testclient import TestClient
from psycopg import sql
from app.legal_b import local_dahl as dahl, local_audit as au
from app.legal_b.local_preview import Lab,SCOPES,END
from app.legal_b.auth.policy import Authority,Grant,Matter,Membership,Op,Session
from app.legal_b.agent.a02_runtime import Runtime,b02_task_reader
from app.legal_b.local_preview_engine import PgStore
from app.legal_b.local_v55 import conn
from app.legal_b.local_case_desk import Desk,Decision,Submit
from app.legal_b.local_management import Management,CreateAgents,ConfigureAgent,SkillGrant,ReplyEdit,PlanDecision
from app.legal_b.local_b03 import B03,SkillInput,Revision,DeleteAgent,CoderDraft,LearningSelection,SourceSelection,prompt_view,register_b03
from test_local_v55_management import propose,receipt


@pytest.fixture
def pg():
    schema="b03_test_"+uuid4().hex[:12]
    with conn() as db:db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    def connect():
        db=conn();db.execute(sql.SQL("SET search_path TO {},pg_catalog").format(sql.Identifier(schema)))
        return db
    try:
        with patch.object(PgStore,"connect",lambda self:connect()):
            store=PgStore({})
            yield store
    finally:
        au.bind(None)
        with conn() as db:db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def build(store,reload=False):
    l=Lab.__new__(Lab)
    l.store=store;l.audit_fault=False;l.stop=threading.Event()
    l.lock=threading.RLock();l.model_lock=threading.Lock()
    l.meta=store.read("local_preview_meta") if reload else {"agents":{},"skills":{},"tasks":{}}
    l.clock=time.time
    ops=frozenset({Op.READ,Op.WRITE,Op.SEARCH,Op.OBJECT,Op.EVENT})
    l.acl=Authority(sessions={x:Session(x,"b01-fixture",END) for x in ("A","B","C")},
        members={("local_lab",x):Membership(frozenset({"assigned_lawyer"})) for x in ("A","B","C")},
        matters={s:Matter("OPEN",1,1,frozenset({"A","B","C"}),END) for s in SCOPES.values()},
        grants=[Grant("grant_"+x,s,x,ops,END) for x,s in SCOPES.items()],mandates={},clock=l.clock)
    l.runtime=Runtime(store,l.acl,b02_task_reader(store),[],clock=l.clock)
    l.desk=Desk(l);l.management=Management(l);l.b03=B03(l)
    return l

@pytest.fixture
def lab(pg):return build(pg)


def rev(s):return Revision(expected_revision=s["revision"],sha256=s["sha256"])
def grant(l,aid,s,enabled=True):
    a=l.meta["agents"][aid]
    return l.management.grant(aid,SkillGrant(expected_epoch=a["epoch"],skill_id=s["id"],
                        enabled=enabled,skill_revision=s["revision"],skill_sha256=s["sha256"]))
def new_case(l):
    cid=l.desk.submit("customer-x",Submit(question="Case workflow test: legal question",
                   thread_id="customer-x-"+uuid4().hex,request_id=uuid4().hex))["id"]
    return cid
def new_agent(l,owner="A"):
    return l.management.create(CreateAgents(category="research",owner=owner))[0]
def pending(l,aid):
    cid=new_case(l);r=propose(l,l.management,cid)
    assert r["status"]=="WAITING_PLAN" and aid in r["agents"]
    l.management.decide_plan(cid,"lawyer-a",PlanDecision(run_id=r["id"],sha256=r["plan_hash"],action="confirm"))
    with patch.object(dahl,"call_dahl",side_effect=[receipt("Evidence gap: no source"),receipt(json.dumps({"customer_reply":"Original model reply","internal_note":"Check sources"}))]):
        assert l.desk.tick();assert l.desk.tick()
    assert r["status"]=="WAITING_APPROVAL"
    return cid,r
def released(l):
    aid=new_agent(l);cid,r=pending(l,aid)
    d=ReplyEdit(run_id=r["id"],sha256=r["approval_hash"],reply="Human corrected answer",reason="Tone and clarity")
    l.management.edit_reply(cid,"lawyer-a",d)
    assert r["artifact"]["edit_reason"]=="Tone and clarity"
    assert not l.b03.jobs
    decision=Decision(run_id=r["id"],sha256=r["approval_hash"],action="approve")
    l.desk.decide(cid,"lawyer-a",decision)
    l.desk.decide(cid,"lawyer-a",decision)
    assert len(l.b03.jobs)==1
    return cid,r,next(iter(l.b03.jobs.values()))
def output_for(j,pattern="DRAFT_EDIT"):
    ids=j["signals"][pattern]
    return json.dumps({"summary":"Review correction pattern","items":[{"pattern":pattern,"evidence_ids":ids[:1],
                   "priority":"high","rationale":"Human correction is recorded, not proof of law.",
                   "proposed_instruction":"Check audience and style before drafting."}]})
def start_selected(l,source,target=None,request_id=None):
    d=LearningSelection(owner=source["source_owner"],customer=source["source_customer"],
        target_owner=target or source["source_owner"],request_id=request_id or uuid4().hex,
        sources=[SourceSelection(source_id=source["id"],evidence_hash=source["evidence_hash"])])
    return l.b03.jobs[l.b03.select_learning(d)["id"]]

def analyze(l,j):
    if j.get("kind")=="SOURCE":
        j=start_selected(l,j)
    with patch.object(dahl,"call_dahl",return_value=receipt(output_for(j))) as call:
        assert l.b03.tick();assert call.call_count==1
    assert j["status"]=="COMPLETED"
    return j


def test_seed_idempotency_and_source(lab,pg):
    s=lab.b03.state("admin")
    assert len(s["skills"])==8 and all(x["status"]=="DRAFT" for x in s["skills"])
    assert all(x["source"]["blob_sha"] and x["evaluation_status"]=="NOT_EVALUATED" for x in s["skills"])
    again=build(pg,True)
    assert len(again.b03.state("admin")["skills"])==8
    assert again.b03.jobs=={}


def test_versioned_grant_and_actual_prompt(lab):
    l=lab;aid=new_agent(l);s=l.b03.catalog["b03-source-verification"]
    with pytest.raises(ValueError):grant(l,aid,s)
    l.b03.approve(s["id"],rev(s))
    with pytest.raises(ValueError):l.management.grant(aid,SkillGrant(expected_epoch=l.meta["agents"][aid]["epoch"],skill_id=s["id"],enabled=True))
    grant(l,aid,s)
    cid=new_case(l);r=propose(l,l.management,cid)
    assert r["skill_snapshot"][aid][0]["sha256"]==s["sha256"]
    l.management.decide_plan(cid,"lawyer-a",PlanDecision(run_id=r["id"],sha256=r["plan_hash"],action="confirm"))
    with patch.object(dahl,"call_dahl",return_value=receipt("Task result")) as call:
        assert l.desk.tick()
    assert s["content"] in str(call.call_args.args[1])
    assert s["id"] in l.meta["agents"][aid]["skill_ids"]
    grant(l,aid,s,False)
    assert r["status"]=="CANCELLED"
    assert not l.management.skills(l.meta["agents"][aid])


def test_revision_archival_and_no_old_grant(lab,pg):
    l=lab;aid=new_agent(l)
    s=l.b03.create_skill(SkillInput(name="Versioned test",category="review",content="Review v1"))
    l.b03.approve(s["id"],rev(s));s=l.b03.skill(s["id"]);grant(l,aid,s)
    old=deepcopy(s)
    new=l.b03.revise(s["id"],SkillInput(name=s["name"],category="review",content="Review v2",expected_revision=1))
    assert new["revision"]==2 and new["status"]=="DRAFT"
    assert new["version_history"][0]["content"]=="Review v1"
    assert s["id"] not in l.meta["agents"][aid]["skill_ids"]
    with pytest.raises(ValueError):l.b03.approve(s["id"],rev(old))
    l.b03.approve(s["id"],rev(new));grant(l,aid,l.b03.skill(s["id"]))
    l.b03.archive(s["id"],rev(new))
    assert l.b03.skill(s["id"])["status"]=="ARCHIVED"
    assert not l.management.skills(l.meta["agents"][aid])
    assert pg.read("local_preview_meta")["skills"][s["id"]]["version_history"]


def test_delete_keeps_tombstone_and_fixed_assistant(lab,pg):
    l=lab;aid=new_agent(l)
    cid=new_case(l);r=propose(l,l.management,cid)
    l.b03.delete_agent(aid,DeleteAgent(expected_epoch=l.meta["agents"][aid]["epoch"]))
    assert r["status"]=="CANCELLED" and l.meta["agents"][aid]["deleted"]
    assert pg.read("local_preview_meta")["agents"][aid]["deleted"]
    assert aid in l.desk.cases[cid]["run"]["agents"]
    with patch.object(dahl,"info",return_value={}):
        assert aid not in {a["id"] for a in l.management.snapshot("admin")["agents"]}
    with pytest.raises(ValueError):l.change_agent(aid,"activate")
    with pytest.raises(HTTPException):l.b03.delete_agent("assistant-a",DeleteAgent(expected_epoch=1))


def test_release_learning_atomic_lineage(lab,pg):
    l=lab;cid,r,j=released(l)
    assert j["kind"]=="SOURCE" and j["status"]=="READY_FOR_ANALYSIS"
    with patch.object(dahl,"call_dahl") as call:
        assert l.b03.tick() is False
        call.assert_not_called()
    corrections=[e for e in j["evidence"] if e["kind"]=="HUMAN_CORRECTION"]
    assert len(corrections)==1
    assert corrections[0]["data"]["before"]=="Original model reply"
    assert corrections[0]["data"]["after"]=="Human corrected answer"
    assert corrections[0]["data"]["reason"]=="Tone and clarity"
    data=pg.read("local_preview_meta")
    assert data["b02_cases"][cid]["delivery"]["id"]==j["id"] and j["id"] in data["b03_learning"]
    j=analyze(l,j)
    assert l.b03.tick() is False
    assert l.b03.case_summary(l.desk.cases[cid])["human_edits"]==1
    assert j["analysis"]["items"][0]["pattern"]=="DRAFT_EDIT"
    assert not j["drafts"] and all(s["status"]=="DRAFT" for s in l.b03.catalog.values())
    again=build(pg,True);assert again.b03.jobs[j["id"]]["status"]=="COMPLETED"


def test_model_draft_requires_coder_review_then_admin_approval(lab):
    l=lab;cid,r,j=released(l);j=analyze(l,j)
    before=set(l.b03.catalog)
    bad=CoderDraft(pattern="DRAFT_EDIT",name="Revision",content=j["case_code"],evidence_hash=j["evidence_hash"],review_ack=True)
    with pytest.raises(ValueError):l.b03.propose_model_skill(j["id"],bad)
    d=bad.model_copy(update={"content":"Check tone against the corrected draft; no customer data."})
    s=l.b03.propose_model_skill(j["id"],d)
    assert set(l.b03.catalog)-before=={s["id"]}
    assert s["status"]=="DRAFT" and s["scope_owner"]=="A"
    assert s["source"]["method"]=="model_proposal_coder_reviewed"
    aid=next(a for a,x in l.meta["agents"].items() if x["owner"]=="A")
    with pytest.raises(ValueError):grant(l,aid,s)
    l.b03.approve(s["id"],rev(s));grant(l,aid,l.b03.skill(s["id"]))
    other=new_agent(l,"B")
    with pytest.raises(ValueError):grant(l,other,l.b03.skill(s["id"]))
    l.change_agent(aid,"transfer","B");assert s["id"] not in l.meta["agents"][aid]["skill_ids"]
    l.change_agent(aid,"transfer","A");assert s["id"] not in l.meta["agents"][aid]["skill_ids"]


def test_historical_no_auto_inference_and_draft_dedup(lab,pg):
    l=lab;cid,r,j=released(l)
    del l.b03.jobs[j["id"]];l.save()
    restored=build(pg,True);k=restored.b03.jobs[j["id"]]
    assert k["status"]=="READY_FOR_ANALYSIS" and k["historical"] and restored.b03.tick() is False
    with pytest.raises(HTTPException):restored.b03.draft(k["id"],"DRAFT_EDIT")
    with pytest.raises(HTTPException):restored.b03.request_learning(k["id"])
    rid=uuid4().hex
    selected=start_selected(restored,k,request_id=rid)
    assert start_selected(restored,k,request_id=rid)["id"]==selected["id"]
    selected=analyze(restored,selected)
    s=restored.b03.draft(selected["id"],"DRAFT_EDIT")
    assert restored.b03.draft(selected["id"],"DRAFT_EDIT")["id"]==s["id"]


@pytest.mark.parametrize("mode",["bad_evidence","unknown","interrupted"])
def test_no_false_learning_success_or_replay(lab,pg,mode):
    l=lab;cid,r,j=released(l);j=start_selected(l,j)
    if mode=="interrupted":
        j["status"]="RUNNING";j["attempt"]=1;l.save()
        restored=build(pg,True);assert restored.b03.jobs[j["id"]]["status"]=="UNKNOWN"
        with patch.object(dahl,"call_dahl") as call:
            assert restored.b03.tick() is False;call.assert_not_called()
        return
    if mode=="bad_evidence":
        bad=json.loads(output_for(j));bad["items"][0]["evidence_ids"]=["not-real"]
        kwargs={"return_value":receipt(json.dumps(bad))}
    else:
        kwargs={"side_effect":dahl.DahlUnavailable("Transport unknown",code="DAHL_TRANSPORT_UNKNOWN",unknown=True)}
    with patch.object(dahl,"call_dahl",**kwargs) as call:
        assert l.b03.tick();assert l.b03.tick() is False;assert call.call_count==1
    assert j["status"]==("UNKNOWN" if mode=="unknown" else "FAILED")
    assert j["analysis"] is None


def test_learning_excludes_other_scope_and_records_linked_chat(lab):
    l=lab;aid=new_agent(l);cid,r=pending(l,aid)
    l.management.private.threads["A"].append({"id":"private1","question":"PRIVATE_SENTINEL","answer":"SECRET_PERSONAL_RESULT","status":"COMPLETED","context_case_id":cid})
    l.management.private.threads["B"].append({"id":"other","question":"OTHER_LAWYER_SENTINEL","answer":"Other","status":"COMPLETED","context_case_id":cid})
    r["steps"].append({"id":"scope-step","scope":"lawyer","status":"COMPLETED","receipt":{"output":"UNRELATED_WORK_RESULT"}})
    l.desk.decide(cid,"lawyer-a",Decision(run_id=r["id"],sha256=r["approval_hash"],action="approve"))
    j=next(iter(l.b03.jobs.values()))
    raw=json.dumps(j["evidence"]);prompt=json.dumps(prompt_view(j["evidence"]))
    assert "PRIVATE_SENTINEL" in raw
    assert "OTHER_LAWYER_SENTINEL" not in raw and "UNRELATED_WORK_RESULT" not in raw
    assert "PRIVATE_SENTINEL" not in prompt and "SECRET_PERSONAL_RESULT" not in prompt


def test_permissions_real_routes(lab):
    l=lab;cid,r,j=released(l);j=analyze(l,j)
    app=FastAPI();app.state.lab=l;register_b03(app)
    with TestClient(app) as c:
        def h(a):return {"X-LawVN-Demo-Account":a}
        for a in ["lawyer-a","customer-x",""]:
            assert c.get("/api/b03/state",headers=h(a)).status_code==403
        admin=c.get("/api/b03/state",headers=h("admin")).json()
        assert "evidence" not in admin["learning"][0] and "analysis" not in admin["learning"][0]
        assert c.get("/api/b03/learning/"+j["id"],headers=h("admin")).status_code==403
        assert c.get("/api/b03/learning/"+j["id"],headers=h("dev")).json()["evidence"]
        s=l.b03.catalog["b03-source-verification"]
        assert c.post("/api/b03/skills/"+s["id"]+"/approve",headers=h("dev"),json=rev(s).model_dump()).status_code==403
        assert c.post("/api/b03/agents/agent-01/delete",headers=h("dev"),json={"expected_epoch":1}).status_code==403
        d={"pattern":"DRAFT_EDIT","name":"Test","content":"General review","review_ack":True,"evidence_hash":j["evidence_hash"]}
        assert c.post("/api/b03/learning/"+j["id"]+"/propose",headers=h("admin"),json=d).status_code==403
        assert c.post("/api/b03/learning/"+j["id"]+"/propose",headers=h("dev"),json=d).status_code==200


def test_audit_contains_learning_and_skill_changes(lab,pg):
    l=lab;cid,r,j=released(l);j=analyze(l,j)
    with au.scope(actor="admin",request_id="b03-audit"):
        l.b03.draft(j["id"],"DRAFT_EDIT")
    with pg.connect() as db:
        assert db.execute(f"SELECT count(*) FROM {au.TABLE} WHERE subject_type='learning_job' AND case_id=%s",(cid,)).fetchone()[0]>=2
        assert db.execute(f"SELECT count(*) FROM {au.TABLE} WHERE subject_type='skill' AND actor='admin' AND request_id='b03-audit'").fetchone()[0]>=1
