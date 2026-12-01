"""Synthetic B01/B02 live HTTP test. Uses Z and Agents 8/9/10, not tester's X/1/2/3."""
import json,time,uuid,sys
from pathlib import Path
import httpx
from jsonschema import Draft202012Validator

ROOT=Path(r"E:\LawVN-Lab")
OUT=ROOT/"artifacts"/"b01-b02-live"
OUT.mkdir(parents=True,exist_ok=True)
schema=json.loads((ROOT/"source/lawvn-integrated/backend/app/legal_b/local_agui_subset.json").read_text(encoding="utf-8"))
validator=Draft202012Validator(schema)
client=httpx.Client(base_url="http://127.0.0.1:8766",timeout=70,trust_env=False)
checks=[]
receipt={"scope":"synthetic local; actual Dahl; no legal corpus","checks":checks,"calls":[]}
aidlist=["agent-08","agent-09","agent-10"]
leased={}
cid=None
def check(n,cond):
    checks.append({"name":n,"pass":bool(cond)})
    print("PASS" if cond else "FAIL",n,flush=True)
    if not cond:raise AssertionError(n)
def call(actor,path,body=None,expect=200):
    kwargs={"headers":{"X-LawVN-Demo-Account":actor}}
    if body is not None:kwargs["json"]=body
    r=client.request("POST" if body is not None else "GET",path,**kwargs)
    if r.status_code!=expect:
        raise AssertionError(f"{actor} {path} expected {expect}, got {r.status_code}: {r.text[:220]}")
    return r
def get(a,p):return call(a,p).json()
def post(a,p,b,expect=200):return call(a,p,b,expect).json()
def transfer(aid,owner,epoch):
    return post("admin","/api/workforce/bots/"+aid+"/change",{"action":"transfer","owner":owner,"expected_epoch":epoch})
try:
    roster=get("admin","/api/workforce/state")
    check("exactly_10_numbered_agents",len(roster["bots"])==10)
    byid={a["id"]:a for a in roster["bots"]}
    check("test_agents_free",all(byid[a]["owner"]=="POOL" and byid[a]["active"] for a in aidlist))
    for aid in aidlist:
        x=transfer(aid,"A",byid[aid]["epoch"])
        leased[aid]=x["epoch"]
    check("assigned_to_A",set(aidlist)<={b["id"] for b in get("lawyer-a","/api/workforce/state")["bots"]})
    check("not_visible_to_B",not set(aidlist)&{b["id"] for b in get("lawyer-b","/api/workforce/state")["bots"]})
    question="[TEST B01/B02] Tình huống hư cấu: một doanh nghiệp muốn lập danh sách dữ kiện cần thu thập trước khi rà soát việc kết thúc hợp đồng lao động. Chưa có ngày tháng, hồ sơ hay nguồn luật. Hãy xác định các thông tin còn thiếu, không kết luận pháp lý."
    req={"message":question,"thread_id":"customer-z-"+uuid.uuid4().hex,"request_id":uuid.uuid4().hex}
    def ticket():
        r=call("customer-z","/api/chat",req)
        for block in r.text.split("\n\n"):
            if block.startswith("event: case_received\n"):
                return json.loads(block.split("data: ",1)[1])["case_id"]
        raise AssertionError("missing durable intake event")
    cid=ticket();receipt["case_id"]=cid
    check("chat_receipt_persisted",cid==ticket())
    cp="/api/desk/cases/"+cid
    c=get("lawyer-a",cp)
    check("intake_to_A",c["lawyer"]=="A" and c["status"]=="RECEIVED")
    call("lawyer-b",cp,expect=404)
    call("customer-x",cp,expect=404)
    call("customer-z",cp+"/events",expect=403)
    check("cross_workspace_denied",True)
    check("customer_cannot_see_internal",get("customer-z",cp)["reply"] is None and "run" not in get("customer-z",cp))
    b={"planner":aidlist[0],"executor":aidlist[1],"reviewer":aidlist[2],"instruction":"Lập kế hoạch, phân tích nháp, phản biện độc lập, tổng hợp và chờ luật sư duyệt.","request_id":uuid.uuid4().hex,"synthetic_confirmed":True}
    call("lawyer-a",cp+"/start",dict(b,synthetic_confirmed=False),expect=409)
    check("explicit_cloud_confirmation_required",True)
    r=post("lawyer-a",cp+"/start",b)
    rid=r["run"]["id"];receipt["run_id"]=rid
    check("idempotent_start",post("lawyer-a",cp+"/start",b)["run"]["id"]==rid)
    print("ACTUAL DAHL STARTED",rid,flush=True)
    seen=None
    for _ in range(125):
        c=get("lawyer-a",cp)
        progress=[s["stage"]+":"+s["status"] for s in c["run"]["steps"]]
        if progress!=seen:print(c["status"]," ".join(progress),flush=True);seen=progress
        if c["status"] not in {"QUEUED","RUNNING"}:break
        time.sleep(1.8)
    r=c["run"]
    receipt["terminal_before_approval"]=c["status"]
    receipt["calls"]=[dict(stage=s["stage"],agent=s["agent"],status=s["status"],receipt={k:v for k,v in (s.get("receipt") or {}).items() if k!="output"},error=s.get("error")) for s in r["steps"]]
    ev=get("lawyer-a",cp+"/events?after=0")
    for e in ev["events"]:validator.validate(e["event"])
    check("agui_subset_schema_all_events",len(ev["events"])>=3)
    check("event_cursor_order", [x["seq"] for x in ev["events"]]==list(range(1,len(ev["events"])+1)))
    cut=min(3,ev["cursor"])
    check("cursor_replay",get("lawyer-a",cp+"/events?after="+str(cut))["events"]==ev["events"][cut:])
    with client.stream("GET","/api/desk-stream/"+cid+"?after="+str(max(0,ev["cursor"]-2)),headers={"X-LawVN-Demo-Account":"lawyer-a"}) as response:
        response.raise_for_status()
        lines=[]
        for line in response.iter_lines():
            lines.append(line)
            if line.startswith("data: "):validator.validate(json.loads(line[6:]));break
        check("sse_network_actual_event",any(x.startswith("id: ") for x in lines) and any(x.startswith("data: ") for x in lines))
    check("customer_hidden_before_approval",get("customer-z",cp)["reply"] is None)
    if c["status"]!="WAITING_APPROVAL":
        print("DAHL WORKFLOW BLOCKED",r.get("error"),flush=True)
        receipt["blocker"]=r.get("error") or c["status"]
    else:
        check("four_distinct_stage_receipts",len({s["receipt"]["id"] for s in r["steps"]})==4 and all(s["receipt"]["provider"]=="Dahl" and s["status"]=="COMPLETED" for s in r["steps"]))
        check("planner_return_after_reviewer",[s["agent"] for s in r["steps"]]==[aidlist[0],aidlist[1],aidlist[2],aidlist[0]])
        d={"run_id":rid,"sha256":r["approval_hash"],"action":"approve"}
        call("lawyer-b",cp+"/decision",d,expect=404)
        call("lawyer-a",cp+"/decision",dict(d,sha256="0"*64),expect=409)
        check("reject_wrong_owner_and_hash",True)
        check("still_hidden_after_rejected_approval",get("customer-z",cp)["reply"] is None)
        done=post("lawyer-a",cp+"/decision",d)
        cust=get("customer-z",cp)
        check("approved_result_only",cust["status"]=="RELEASED" and cust["reply"]==r["artifact"]["reply"] and "run" not in cust)
        check("release_idempotent",post("lawyer-a",cp+"/decision",d)["delivery"]["id"]==done["delivery"]["id"])
        receipt["delivery_id"]=done["delivery"]["id"]
    (OUT/"case-internal.json").write_text(json.dumps(get("lawyer-a",cp),ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"events.json").write_text(json.dumps(ev,ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"customer-projection.json").write_text(json.dumps(get("customer-z",cp),ensure_ascii=False,indent=2),encoding="utf-8")
except Exception as e:
    receipt["exception"]=str(e)
    print("ERROR",e,flush=True)
finally:
    # Only return leases that this test acquired and that remain unchanged.
    try:
        state={a["id"]:a for a in get("admin","/api/workforce/state")["bots"]}
        if cid:
            c=get("lawyer-a","/api/desk/cases/"+cid)
            receipt["final_status"]=c["status"]
        if not cid or c["status"] not in {"RUNNING","QUEUED","WAITING_APPROVAL"}:
            for aid,epoch in leased.items():
                if state[aid]["owner"]=="A" and state[aid]["epoch"]==epoch:
                    transfer(aid,"POOL",epoch)
            print("TEST AGENTS RETURNED TO POOL",flush=True)
        else:print("ACTIVE TEST RUN: assignments retained",flush=True)
    except Exception as e:receipt["cleanup_error"]=str(e);print("CLEANUP",e,flush=True)
    receipt["pass_count"]=sum(x["pass"] for x in checks)
    receipt["total"]=len(checks)
    (OUT/"receipt.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding="utf-8")
    print("RECEIPT",json.dumps({k:v for k,v in receipt.items() if k not in ("checks","calls")},ensure_ascii=False),flush=True)
    client.close()
if receipt.get("exception"):sys.exit(1)
