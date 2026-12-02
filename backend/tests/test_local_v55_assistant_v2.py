"""Regression tests for isolated chat, wave planning, and customer draft versions."""
from copy import deepcopy
import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.legal_b import local_dahl as dahl
from app.legal_b.local_management import (
    Command, CreateAgents, PlanDecision, ReplyEdit, customer_reply, Management,
)
from app.legal_b.local_case_desk import Decision
from test_local_v55_management import MemoryLab, setup_case, receipt


def queue_plan(lab, mg, cid, tasks, instruction="Nội dung liên quan. PRIVATE_TOKEN ngoài hồ sơ."):
    with patch.object(dahl, "info", return_value={"configured": True}):
        mg.command(cid, "lawyer-a", Command(instruction=instruction, request_id=uuid4().hex))
    raw = json.dumps({
        "summary": "Xác định nguồn và phân tích",
        "case_scope": "Phạm vi liên quan đến khách",
        "private_note": "PRIVATE_TOKEN",
        "tasks": tasks,
    }, ensure_ascii=False)
    with patch.object(dahl, "call_dahl", return_value=receipt(raw)):
        assert lab.desk.tick()
    return lab.desk.cases[cid]["run"]


def task(ref, title="Tra cứu", wave=1, group="Tra cứu và đối chiếu", source="official_web"):
    return {"agent_id": ref, "title": title, "instruction": "Xác định tài liệu cần kiểm tra",
            "wave": wave, "group": group, "source": source,
            "search_query": "Văn bản lao động có hiệu lực năm 2026" if source!="none" else ""}


def confirm(lab, mg, cid, r):
    mg.decide_plan(cid, "lawyer-a", PlanDecision(run_id=r["id"], sha256=r["plan_hash"], action="confirm"))


def draft_receipt(reply="Chào anh/chị, tôi cần đối chiếu văn bản chính thức trước khi xác nhận thay đổi cụ thể.",
                  note="Kiểm tra nguồn chính thức."):
    return receipt(json.dumps({"customer_reply": reply, "internal_note": note}, ensure_ascii=False))


def test_wave_groups_sources_and_dependency_isolation():
    lab = MemoryLab()
    mg,cid,aid,other = setup_case(lab)
    second=mg.create(CreateAgents(category="research",owner="A"))[0]
    r=queue_plan(lab,mg,cid,[task("worker-1"),task("worker-2","Đối chiếu nguồn")])
    assert r["status"]=="WAITING_PLAN"
    s1,s2,final=r["steps"][1:]
    assert (s1["wave"],s2["wave"],final["wave"])==(1,1,2)
    assert s1["group"]==s2["group"]
    assert s1["agent"]!=s2["agent"]
    assert r["execution_mode"]=="SERIAL"
    assert s1["source_need"]["status"]=="BLOCKED_NO_CONNECTOR"
    assert s1["source_need"]["evidence_count"]==0
    confirm(lab,mg,cid,r)
    with patch.object(dahl,"call_dahl",side_effect=[receipt("FIRST_TASK_RESULT"),receipt("SECOND_TASK_RESULT"),draft_receipt()]) as call:
        assert lab.desk.tick()
        assert lab.desk.tick()
        assert lab.desk.tick()
    assert call.call_count==3
    p1,p2,p3=[call_arg.args[1] for call_arg in call.call_args_list]
    assert "PRIVATE_TOKEN" not in str(p1) and "PRIVATE_TOKEN" not in str(p2) and "PRIVATE_TOKEN" not in str(p3)
    assert "FIRST_TASK_RESULT" not in str(p2)
    assert "FIRST_TASK_RESULT" in str(p3) and "SECOND_TASK_RESULT" in str(p3)
    assert r["status"]=="WAITING_APPROVAL"
    assert s1["source_need"]["status"]=="BLOCKED_NO_CONNECTOR"
    assert r["artifact"]["audience"]=="CUSTOMER"
    assert r["artifact"]["source_status"]=="NOT_VERIFIED"
    assert "Kiểm tra nguồn chính thức."==r["artifact"]["internal_note"]
    assert lab.desk.public(lab.desk.cases[cid])["reply"] is None


@pytest.mark.parametrize("tasks",[
    [task("worker-1",wave=2)],
    [task("worker-1"),task("worker-1")],
    [task("worker-1"),task("worker-1",wave=3)],
])
def test_invalid_wave_rejected(tasks):
    lab=MemoryLab()
    mg,cid,aid,other=setup_case(lab)
    r=queue_plan(lab,mg,cid,tasks)
    assert r["status"]=="FAILED" and r["diagnostic"]["code"]=="PLAN_REJECTED"


def test_private_chat_isolated_and_idempotent():
    lab=MemoryLab()
    mg,cid,aid,other=setup_case(lab)
    case=deepcopy(lab.desk.cases[cid])
    d=Command(instruction="Tôi hỏi chuyện riêng, PRIVATE_QUESTION",request_id=uuid4().hex)
    with patch.object(dahl,"info",return_value={"configured":True}):
        a=mg.private.enqueue("lawyer-a",d)
        b=mg.private.enqueue("lawyer-a",d)
        assert a["id"]==b["id"]
        with pytest.raises(HTTPException):mg.private.enqueue("customer-x",d)
        with patch.object(dahl,"call_dahl",return_value=receipt("Trả lời riêng")) as call:
            assert mg.private.tick()
        assert call.call_count==1
        assert "PRIVATE_QUESTION" in str(call.call_args.args[1])
        assert case["question"] not in str(call.call_args.args[1])
        assert mg.snapshot("admin")["private_chat"]==[]
        assert mg.snapshot("lawyer-b")["private_chat"]==[]
        assert mg.snapshot("lawyer-a")["private_chat"][0]["answer"]=="Trả lời riêng"
    assert lab.desk.cases[cid]==case


def test_interrupted_private_chat_is_unknown_not_replayed():
    lab=MemoryLab()
    mg=lab.management
    with patch.object(dahl,"info",return_value={"configured":True}):
        mg.private.enqueue("lawyer-a",Command(instruction="Câu hỏi",request_id=uuid4().hex))
    mg.private.threads["A"][0]["status"]="RUNNING"
    restored=Management(lab)
    assert restored.private.view("A")[0]["status"]=="UNKNOWN"
    assert restored.private.tick() is False


def test_customer_draft_edit_and_release_exact_text():
    lab=MemoryLab()
    mg,cid,aid,other=setup_case(lab)
    r=queue_plan(lab,mg,cid,[task("worker-1")])
    confirm(lab,mg,cid,r)
    with patch.object(dahl,"call_dahl",side_effect=[receipt("Task"),draft_receipt()]):
        lab.desk.tick();lab.desk.tick()
    old=r["approval_hash"]
    edit=ReplyEdit(run_id=r["id"],sha256=old,reply="Chào anh/chị, tôi sẽ kiểm tra thêm văn bản có hiệu lực trước khi xác nhận.")
    with pytest.raises(HTTPException):mg.edit_reply(cid,"admin",edit)
    mg.edit_reply(cid,"lawyer-a",edit)
    assert r["artifact"]["version"]==2 and r["approval_hash"]!=old
    assert len(r["artifact_history"])==1
    with pytest.raises(ValueError):lab.desk.decide(cid,"lawyer-a",Decision(run_id=r["id"],sha256=old,action="approve"))
    lab.desk.decide(cid,"lawyer-a",Decision(run_id=r["id"],sha256=r["approval_hash"],action="approve"))
    assert lab.desk.public(lab.desk.cases[cid])["reply"]==edit.reply
    with pytest.raises(ValueError):mg.edit_reply(cid,"lawyer-a",edit)


def test_obvious_internal_reply_fails_closed():
    lab=MemoryLab()
    mg,cid,aid,other=setup_case(lab)
    r=queue_plan(lab,mg,cid,[task("worker-1")])
    confirm(lab,mg,cid,r)
    with patch.object(dahl,"call_dahl",side_effect=[receipt("Task"),draft_receipt("Kính gửi luật sư A, Agent 2 đã xử lý.")]):
        lab.desk.tick();lab.desk.tick()
    assert r["status"]=="FAILED"
    assert r["diagnostic"]["code"]=="CUSTOMER_DRAFT_REJECTED"
    assert not r.get("artifact") and lab.desk.public(lab.desk.cases[cid])["reply"] is None

@pytest.fixture(autouse=True)
def _mock_native_protocol():
    # These existing test providers return a normal final text response.
    with patch("app.legal_b.local_tools.mode_for",return_value="native"):
        yield
