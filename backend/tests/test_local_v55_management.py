"""Management contract regression: isolated memory, no DB rows or provider quota."""
from collections import Counter
import json
from threading import RLock, Lock
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.legal_b.local_case_desk import Desk, Submit, Decision
from app.legal_b.local_management import (
    Management, CreateAgents, ConfigureAgent, SkillCreate, SkillGrant,
    Command, PlanDecision,
)
from app.legal_b import local_dahl as dahl


class MemoryLab:
    def __init__(self):
        self.meta = {"agents": {}, "skills": {}}
        self.lock = RLock()
        self.model_lock = Lock()
        self.desk = Desk(self)
        self.management = Management(self)

    def save(self):
        pass

    def change_agent(self, aid, action, owner=None):
        a = self.meta["agents"][aid]
        a["epoch"] += 1
        if action == "transfer":
            a["owner"] = owner
        if action in {"activate", "revoke"}:
            a["active"] = action == "activate"
        self.desk.cancel_stale(aid)
        return a


@pytest.fixture
def lab():
    return MemoryLab()


def setup_case(lab):
    mg = lab.management
    aid = mg.create(CreateAgents(category="research", owner="A"))[0]
    other = mg.create(CreateAgents(category="review", owner="B"))[0]
    cid = lab.desk.submit("customer-x", Submit(question="Danh sach du kien can xac minh",
        thread_id="customer-x-"+uuid4().hex, request_id=uuid4().hex))["id"]
    return mg, cid, aid, other


def receipt(output):
    return {"id": uuid4().hex, "provider": "mock-test-only", "output": output,
            "finish_reason": "stop", "elapsed_ms": 1, "requests": 0}


def propose(lab, mg, cid, target="worker-1"):
    with patch.object(dahl, "info", return_value={"configured": True}):
        mg.command(cid, "lawyer-a", Command(instruction="Lap ke hoach", request_id=uuid4().hex))
    raw = json.dumps({"summary": "Ke hoach", "tasks": [
        {"agent_id": target, "title": "Tra cuu", "instruction": "Xac dinh du kien can kiem chung"}]})
    with patch.object(dahl, "call_dahl", return_value=receipt(raw)) as m:
        assert lab.desk.tick()
        assert m.call_count == 1
    return lab.desk.cases[cid]["run"]


def test_assistant_fixed_and_idempotent(lab):
    mg = lab.management
    ids = list(mg.assistants)
    assert len(ids) == 3
    Management(lab)
    assert list(mg.assistants) == ids
    with pytest.raises(HTTPException) as e:
        mg.get_worker("assistant-a", 1)
    assert e.value.status_code == 409


def test_create_specialized_and_assign(lab):
    mg = lab.management
    a, b = mg.create(CreateAgents(category="research", count=2))
    assert lab.meta["agents"][a]["name"] == "TC-01"
    assert lab.meta["agents"][b]["name"] == "TC-02"
    mg.configure(a, ConfigureAgent(expected_epoch=1,name="TC-01",category="research",owner="A",active=True))
    assert lab.meta["agents"][a]["owner"] == "A"
    assert lab.meta["agents"][a]["epoch"] == 2


def test_scoped_snapshot(lab):
    mg,cid,aid,other=setup_case(lab)
    with patch.object(dahl,"info",return_value={}):
        a=mg.snapshot("lawyer-a")
        b=mg.snapshot("lawyer-b")
    assert {x["id"] for x in a["agents"]} == {aid,"assistant-a"}
    assert {x["id"] for x in b["agents"]} == {other,"assistant-b"}
    assert len(a["cases"]) == 1 and not b["cases"]


def test_plan_validate_and_real_pipeline_contract(lab):
    mg,cid,aid,other=setup_case(lab)
    r=propose(lab,mg,cid)
    assert r["status"]=="WAITING_PLAN" and r["orchestrator"]=="assistant-a"
    assert [s["agent"] for s in r["steps"]]==["assistant-a",aid,"assistant-a"]
    assert lab.desk.tick() is False
    assert r["steps"][0]["status"]=="COMPLETED"
    decision=PlanDecision(run_id=r["id"],sha256=r["plan_hash"],action="confirm")
    with pytest.raises(HTTPException):
        mg.decide_plan(cid,"admin",decision)
    with pytest.raises(ValueError):
        mg.decide_plan(cid,"lawyer-a",decision.model_copy(update={"sha256":"x"}))
    mg.decide_plan(cid,"lawyer-a",decision)
    with patch.object(dahl,"call_dahl",side_effect=[receipt("Task result"),receipt(json.dumps({"customer_reply":"Final answer","internal_note":"Verify sources"}))]) as m:
        assert lab.desk.tick()
        assert lab.desk.tick()
        assert m.call_count==2
        assert "Task result" in m.call_args.args[1][1]["content"]
    assert r["status"]=="WAITING_APPROVAL"
    assert lab.desk.busy(aid)==0
    assert lab.desk.public(lab.desk.cases[cid])["reply"] is None
    d=Decision(run_id=r["id"],sha256=r["approval_hash"],action="approve")
    with pytest.raises(HTTPException):
        lab.desk.decide(cid,"admin",d)
    lab.desk.decide(cid,"lawyer-a",d)
    assert lab.desk.public(lab.desk.cases[cid])["status"]=="RELEASED"


def test_plan_ref_outside_roster_fails(lab):
    mg,cid,aid,other=setup_case(lab)
    r=propose(lab,mg,cid,"worker-99")
    assert r["status"]=="FAILED"
    assert r["diagnostic"]["code"]=="PLAN_REJECTED"
    assert len(r["steps"])==1


def test_grant_revocation_fences_plan(lab):
    mg,cid,aid,other=setup_case(lab)
    sid=mg.add_skill(aid,SkillCreate(expected_epoch=1,name="Checklist",content="Kiem tra ngay"))
    r=propose(lab,mg,cid)
    assert r["skill_snapshot"][aid][0]["id"]==sid
    mg.grant(aid,SkillGrant(expected_epoch=2,skill_id=sid,enabled=False))
    assert r["status"]=="CANCELLED"
    assert not lab.desk.valid(lab.desk.cases[cid],r)
    assert all(s["status"]=="SKIPPED" for s in r["steps"][1:])


def test_skill_used_only_by_assigned_worker(lab):
    mg,cid,aid,other=setup_case(lab)
    mg.add_skill(aid,SkillCreate(expected_epoch=1,name="Skill",content="UNIQUE_WORKER_INSTRUCTION"))
    mg.add_skill(other,SkillCreate(expected_epoch=1,name="Other",content="OTHER_LAWYER_INSTRUCTION"))
    r=propose(lab,mg,cid)
    mg.decide_plan(cid,"lawyer-a",PlanDecision(run_id=r["id"],sha256=r["plan_hash"],action="confirm"))
    with patch.object(dahl,"call_dahl",return_value=receipt("Worker result")) as m:
        lab.desk.tick()
        content=m.call_args.args[1][1]["content"]
    assert "UNIQUE_WORKER_INSTRUCTION" in content
    assert "OTHER_LAWYER_INSTRUCTION" not in content


def test_duplicate_command_not_new_run(lab):
    mg,cid,aid,other=setup_case(lab)
    d=Command(instruction="Lap ke hoach",request_id=uuid4().hex)
    with patch.object(dahl,"info",return_value={"configured":True}):
        a=mg.command(cid,"lawyer-a",d)
        b=mg.command(cid,"lawyer-a",d)
    assert a["run"]["id"]==b["run"]["id"]
    assert not lab.desk.cases[cid]["history"]
