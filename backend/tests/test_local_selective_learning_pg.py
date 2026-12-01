"""Selective learning: identity, selection integrity, persistence and scope tests."""
from copy import deepcopy
from uuid import uuid4
from unittest.mock import patch
import json
import pytest
from fastapi import FastAPI,HTTPException
from fastapi.testclient import TestClient
from app.legal_b import local_dahl as dahl,local_audit as au
from app.legal_b.local_b03 import LearningSelection,SourceSelection,CoderDraft,register_b03,prompt_view
from app.legal_b.local_case_desk import hash_of
from test_local_b03_pg import pg,lab,build,released,start_selected,analyze,rev,grant,new_agent,output_for
from test_local_v55_management import receipt

def new_source(lab,template,customer,owner,marker):
    """A separate synthetic delivered case, never written to product DB."""
    c=deepcopy(lab.desk.cases[template["case_id"]])
    cid=uuid4().hex
    c.update(id=cid,case_code="TestCase-"+cid,customer=customer,lawyer=owner,question=marker)
    c["delivery"]["id"]=uuid4().hex
    c["delivery"]["reply"]=marker
    c["run"]["id"]=uuid4().hex
    c["delivery"]["run_id"]=c["run"]["id"]
    lab.desk.cases[cid]=c
    out=lab.b03.enqueue(c)
    lab.save()
    return out

def selection(sources,owner="A",customer="customer-x",target="B",request_id=None):
    return LearningSelection(owner=owner,customer=customer,target_owner=target,
        request_id=request_id or uuid4().hex,sources=[
            SourceSelection(source_id=s["id"],evidence_hash=s["evidence_hash"]) for s in sources])

def test_select_only_chosen_histories_and_transfer(lab,pg):
    _,_,s1=released(lab)
    s2=new_source(lab,s1,"customer-x","A","SELECTED_SECOND_CASE_MARKER")
    omitted=new_source(lab,s1,"customer-x","A","UNSELECTED_CASE_MARKER")
    y=new_source(lab,s1,"customer-y","A","OTHER_CUSTOMER_MARKER")
    b=new_source(lab,s1,"customer-x","B","OTHER_LAWYER_MARKER")
    state=lab.b03.state("admin")
    assert len(state["learning_sources"])==5 and not state["learning"]
    with patch.object(dahl,"call_dahl") as call:
        assert lab.b03.tick() is False
        call.assert_not_called()
    d=selection([s1,s2])
    out=lab.b03.select_learning(d)
    assert out["source_owner"]=="A" and out["target_owner"]=="B"
    assert len(out["source_cases"])==2 and out["case_id"] is None
    j=lab.b03.jobs[out["id"]]
    assert out["evidence_count"]==len(j["evidence"])
    assert len(j["evidence"])==len(s1["evidence"])+len(s2["evidence"])
    assert len({r["id"] for r in j["evidence"]})==len(j["evidence"])
    assert {r["source_id"] for r in j["evidence"]}=={s1["id"],s2["id"]}
    assert hash_of(j["evidence"])==out["evidence_hash"]
    assert lab.b03.select_learning(d)["id"]==j["id"]
    assert lab.b03.select_learning(selection([s2,s1]))["id"]==j["id"]
    with pytest.raises(HTTPException):lab.b03.select_learning(selection([s1],request_id=d.request_id))
    for s in [s1,s2,omitted,y,b]:assert s["status"]=="READY_FOR_ANALYSIS"
    with patch.object(dahl,"call_dahl",return_value=receipt(output_for(j))) as call:
        assert lab.b03.tick()
        assert not lab.b03.tick()
        assert call.call_count==1
        prompt=str(call.call_args.args[1])
        assert all(m not in prompt for m in ["UNSELECTED_CASE_MARKER","OTHER_CUSTOMER_MARKER","OTHER_LAWYER_MARKER"])
    assert j["status"]=="COMPLETED"
    assert j["coverage"]["total"]==len(j["evidence"])
    restored=build(pg,True)
    k=restored.b03.jobs[j["id"]]
    assert k["evidence_hash"]==j["evidence_hash"] and k["status"]=="COMPLETED"
    assert restored.b03.tick() is False
    item=CoderDraft(pattern="DRAFT_EDIT",name="Transfer style",content="Review clarity and corrections.",
                    evidence_hash=k["evidence_hash"],review_ack=True)
    with pytest.raises(ValueError):
        restored.b03.propose_model_skill(k["id"],item.model_copy(update={"content":s2["case_code"]}))
    draft=restored.b03.propose_model_skill(k["id"],item)
    assert draft["scope_owner"]=="B" and draft["status"]=="DRAFT"
    a=new_agent(restored,"A");b_worker=new_agent(restored,"B")
    restored.b03.approve(draft["id"],rev(draft))
    with pytest.raises(ValueError):grant(restored,a,draft)
    grant(restored,b_worker,draft)
    assert draft["id"] in restored.meta["agents"][b_worker]["skill_ids"]

def test_selection_rejects_mixed_and_stale(lab):
    _,_,s=released(lab)
    y=new_source(lab,s,"customer-y","A","Y")
    b=new_source(lab,s,"customer-x","B","B")
    for d in [selection([s,y]),selection([s,b]),selection([s,s]),
              selection([s]).model_copy(update={"sources":[SourceSelection(source_id=s["id"],evidence_hash="0"*64)]})]:
        with pytest.raises(HTTPException):lab.b03.select_learning(d)
    assert not lab.b03.state("admin")["learning"]
    with patch.object(dahl,"call_dahl") as call:
        assert not lab.b03.tick()
        call.assert_not_called()

def test_selection_api_only_admin(lab):
    _,_,s=released(lab)
    app=FastAPI();app.state.lab=lab;register_b03(app)
    with TestClient(app) as c:
        path="/api/b03/learning/select"
        body=selection([s]).model_dump()
        for who in ["dev","lawyer-a","customer-x",""]:
            assert c.post(path,headers={"X-LawVN-Demo-Account":who},json=body).status_code==403
        h={"X-LawVN-Demo-Account":"admin"}
        assert c.post("/api/b03/learning/"+s["id"]+"/run",headers=h,json={}).status_code==410
        assert c.post(path,headers=h,json={**body,"sources":[]}).status_code==422
        r=c.post(path,headers=h,json=body)
        assert r.status_code==200,r.text
        assert r.json()["status"]=="QUEUED"
        assert c.post(path,headers=h,json=body).json()["id"]==r.json()["id"]
        assert len(lab.b03.state("admin")["learning"])==1

def test_large_selected_set_has_case_coverage():
    rows=[]
    for case_index in range(1,11):
        for _ in range(35):
            rows.append({"id":"E"+str(len(rows)+1).zfill(4),"kind":"HUMAN_CORRECTION","patterns":["DRAFT_EDIT"],
                         "case_index":case_index,"data":{"before":"A"*1000,"after":"B"*1000}})
    view=prompt_view(rows)
    assert {e["case_index"] for e in view["selected"]}==set(range(1,11))
    assert view["total"]==350
    assert not view["full_text_coverage"]
