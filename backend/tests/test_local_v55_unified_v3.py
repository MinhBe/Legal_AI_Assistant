"""Explicit assignment, audience separation and unified composer regression."""
from copy import deepcopy
import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.legal_b import local_dahl as dahl
from app.legal_b.local_case_desk import Submit
from app.legal_b.local_management import Command, UnifiedCommand, PlanDecision, PlanRevision
from app.legal_b.local_plan_contract import requirements
from test_local_v55_management import MemoryLab, receipt
from revise_pending_mixed_plan import REQUEST, corrected_plan


def setup():
    lab=MemoryLab()
    mg=lab.management
    for n,cat in [(1,"research"),(2,"writing"),(3,"review")]:
        a=lab.meta["agents"][f"agent-{n:02d}"]
        a.update(owner="A",category=cat,domain=cat)
    cid=lab.desk.submit("customer-x",Submit(question="CASE_ONLY: quy định lao động 2026",
        thread_id="customer-x-"+uuid4().hex,request_id=uuid4().hex))["id"]
    return lab,mg,cid


def queue(lab,mg,cid,old_schema=False):
    with patch.object(dahl,"info",return_value={"configured":True}):
        mg.command(cid,"lawyer-a",Command(instruction=REQUEST,request_id=uuid4().hex))
    r=lab.desk.cases[cid]["run"]
    if old_schema:r["plan_schema"]=2
    return r,corrected_plan({int(a["id"].split("-")[-1]):a["ref"] for a in r["candidates"]})


def plan(lab,p):
    with patch.object(dahl,"call_dahl",return_value=receipt(json.dumps(p,ensure_ascii=False))) as m:
        assert lab.desk.tick()
        assert m.call_count==1


def test_parse_exact_assignments():
    reqs=requirements(REQUEST)
    assert [(r["numbers"],r["operation"],r["scope"]) for r in reqs]==[
        ([1,3],"search","case"),([2],"synthesize","case"),([1,3],"search","lawyer"),
        ([2],"review","both"),([3],"customer_reply","case")]
    assert reqs[0]["source"]=="official_web" and reqs[2]["source"]=="external_web"


def test_mixed_plan_exact_execution_and_scope():
    lab,mg,cid=setup()
    r,p=queue(lab,mg,cid)
    plan(lab,p)
    assert r["status"]=="WAITING_PLAN"
    assert len(r["steps"])==10 and r["steps"][-1]["agent"]=="agent-03"
    assert r["steps"][-1]["stage"]=="SYNTHESIZE"
    assert len({(s["wave"],s["agent"]) for s in r["steps"][1:]})==9
    assert len([s for s in r["steps"] if s.get("scope")=="lawyer"])==4
    assert all(s["source_need"]["status"]=="BLOCKED_NO_CONNECTOR" for s in r["steps"][1:] if s.get("operation")=="search")
    mg.decide_plan(cid,"lawyer-a",PlanDecision(run_id=r["id"],sha256=r["plan_hash"],action="confirm"))
    messages=[]
    index=0
    def provider(model,ms,**kwargs):
        nonlocal index
        step=r["steps"][index+1]
        messages.append((step,deepcopy(ms)))
        index+=1
        if step["stage"]=="SYNTHESIZE":
            return receipt(json.dumps({"customer_reply":"Chào anh/chị, tôi cần xác minh văn bản chính thức trước khi kết luận.",
                                      "internal_note":"Chưa có nguồn được kiểm chứng."},ensure_ascii=False))
        return receipt(("LAWYER_ONLY_RESULT_" if step["scope"]=="lawyer" else "CASE_ONLY_RESULT_")+str(index))
    with patch.object(dahl,"call_dahl",side_effect=provider):
        for _ in range(9):assert lab.desk.tick()
    assert r["status"]=="WAITING_APPROVAL" and len(messages)==9
    assert not any("LAWYER_ONLY_RESULT_" in str(ms) or "GTA 6" in str(ms) or "Leonida" in str(ms)
                   for step,ms in messages if step["scope"]=="case" and step["stage"]=="SYNTHESIZE")
    assert not any("CASE_ONLY:" in str(ms) or "CASE_ONLY_RESULT_" in str(ms)
                   for step,ms in messages if step["scope"]=="lawyer")
    assert lab.desk.public(lab.desk.cases[cid])["reply"] is None


@pytest.mark.parametrize("fault",["drop_game","wrong_final","collision","review_early"])
def test_inaccurate_plan_rejected(fault):
    lab,mg,cid=setup()
    r,p=queue(lab,mg,cid)
    if fault=="drop_game":
        p["tasks"]=[t for t in p["tasks"] if t["scope"]=="case"]
        p["tasks"][-1]["wave"]=4
    elif fault=="wrong_final":
        p["tasks"][-1]["agent_id"]="worker-1"
    elif fault=="collision":
        p["tasks"][3]["agent_id"]="worker-2"
    else:
        p["tasks"][-1]["wave"]=4
    plan(lab,p)
    assert r["status"]=="FAILED" and r["diagnostic"]["code"]=="PLAN_REJECTED"
    assert len(r["steps"])==1


def test_revision_atomic_and_preserves_old_planner_receipt():
    lab,mg,cid=setup()
    old,p=queue(lab,mg,cid,True)
    legacy={"summary":"Old incomplete plan","tasks":[{"agent_id":"worker-1","title":"Tra cứu","instruction":"Tra cứu"}]}
    plan(lab,legacy)
    assert old["status"]=="WAITING_PLAN"
    original=deepcopy(old)
    bad=deepcopy(p);bad["tasks"][-1]["agent_id"]="worker-1"
    with pytest.raises(ValueError):
        mg.revise_plan(cid,"lawyer-a",PlanRevision(run_id=old["id"],sha256=old["plan_hash"],plan=bad))
    assert lab.desk.cases[cid]["run"]==original
    mg.revise_plan(cid,"lawyer-a",PlanRevision(run_id=old["id"],sha256=old["plan_hash"],plan=p))
    r=lab.desk.cases[cid]["run"]
    assert r["plan_origin"]=="INSTRUCTION_REPAIR" and r["status"]=="WAITING_PLAN"
    assert r["steps"][0]["receipt"]==original["steps"][0]["receipt"]
    assert r["plan_history"][-1]["sha256"]==original["plan_hash"]
    assert r["plan_hash"]!=original["plan_hash"]
    with pytest.raises(ValueError):
        mg.decide_plan(cid,"lawyer-a",PlanDecision(run_id=r["id"],sha256=original["plan_hash"],action="confirm"))


def test_unified_composer_preserves_pending_plan_and_revises_on_command():
    lab,mg,cid=setup()
    r,p=queue(lab,mg,cid)
    plan(lab,p)
    before=deepcopy(r)
    with patch.object(dahl,"info",return_value={"configured":True}):
        answer=mg.message("lawyer-a",UnifiedCommand(case_id=cid,instruction="GTA 6 là game gì?",request_id=uuid4().hex,replace_plan_hash=r["plan_hash"]))
        assert answer["kind"]=="answer" and lab.desk.cases[cid]["run"]==before
        with pytest.raises(HTTPException):
            mg.message("lawyer-b",UnifiedCommand(case_id=cid,instruction="Hello",request_id=uuid4().hex))
        replacement=mg.message("lawyer-a",UnifiedCommand(case_id=cid,instruction=REQUEST,request_id=uuid4().hex,replace_plan_hash=r["plan_hash"]))
    assert replacement["kind"]=="plan" and replacement["case"]["run"]["id"]!=before["id"]
    assert lab.desk.cases[cid]["history"][-1]["status"]=="REJECTED"
