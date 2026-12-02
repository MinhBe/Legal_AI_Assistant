"""LawVN V5.5 local management and persistent lawyer orchestrators.

Uses the existing Lab lock and PostgreSQL snapshot. No second registry,
no real-corpus admission, no provider calls from management actions.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import hashlib
import json
import re
import time
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.gateway.pii import mask
from app.legal_b import local_dahl as dahl
from app.legal_b.local_case_desk import actor, hash_of, LIVE
from app.legal_b.local_identity import LAWYER_NAMES
from app.legal_b.local_collaboration import Collaboration,TeamIn,MailIn,ConfirmIn,owner_of,label as assistant_label
from app.legal_b.local_plan_contract import requirements, validate_requirements, is_work_request
from app.legal_b.local_assistant_reads import resolve_read,prefer_model

CATEGORIES = {
    "general": "Chưa phân loại", "research": "Tra cứu",
    "writing": "Văn bản", "analysis": "Phân tích", "review": "Hậu kiểm",
    "assistant": "Trợ lý",
}
Category = Literal["general", "research", "writing", "analysis", "review"]
Owner = Literal["POOL", "A", "B", "C"]
LAWYERS = ("A", "B", "C")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateAgents(Strict):
    category: Category
    count: int = Field(default=1, ge=1, le=10)
    name: str = Field(default="", max_length=60)
    owner: Owner = "POOL"
    model: str = dahl.DEFAULT


class ConfigureAgent(Strict):
    expected_epoch: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=60)
    category: Category
    owner: Owner
    active: bool


class SkillCreate(Strict):
    expected_epoch: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=80)
    content: str = Field(min_length=1, max_length=1800)


class SkillGrant(Strict):
    expected_epoch: int = Field(ge=1)
    skill_id: str
    enabled: bool
    skill_revision: int | None = None
    skill_sha256: str | None = None


class CaseCreate(Strict):
    customer: Literal["customer-x", "customer-y", "customer-z"]
    lawyer: Literal["A", "B", "C"]
    question: str = Field(min_length=1, max_length=3000)
    request_id: str = Field(min_length=8, max_length=100)


class Command(Strict):
    instruction: str = Field(min_length=1, max_length=2000)
    request_id: str = Field(min_length=8, max_length=100)
    replace_plan_hash: str | None = None


class UnifiedCommand(Command):
    input_source: Literal['audio', 'text'] = 'text'
    case_id: str | None = None
    agent_id: str | None = None


class PlanDecision(Strict):
    run_id: str
    sha256: str
    action: Literal["confirm", "reject"]


class PlanTask(Strict):
    agent_id: str
    title: str = Field(min_length=1, max_length=100)
    instruction: str = Field(min_length=1, max_length=1200)
    wave: int | None = Field(default=None, ge=1, le=16)
    group: str = Field(default="", max_length=120)
    source: Literal["none", "official_web", "external_web", "legal_corpus", "user_document"] = "none"
    search_query: str = Field(default="", max_length=400)
    scope: Literal["case", "lawyer"] = "case"
    operation: Literal["task", "search", "synthesize", "review", "customer_reply"] = "task"
    covers: list[str] = Field(default_factory=list, max_length=8)


class ReplyEdit(Strict):
    run_id: str
    sha256: str
    reply: str = Field(min_length=1, max_length=12000)
    reason: str = Field(default="", max_length=1200)


class CustomerDraft(Strict):
    customer_reply: str = Field(min_length=1, max_length=8000)
    internal_note: str = Field(default="", max_length=2000)


def json_content(raw):
    raw = raw.strip()
    if raw.startswith(chr(96)*3):
        raw = raw.split("\n", 1)[-1].rsplit(chr(96)*3, 1)[0].strip()
    return raw


def customer_reply(text):
    # Limited deterministic gate for obvious wrong audience / internal
    # process leakage. Not a factual verifier or comprehensive DLP.
    text = mask(text.strip()).text
    if not text:
        raise ValueError("Câu trả lời trống")
    if re.search(r"\bagent\s*\d+\b|\borchestrator\b|\bplanner\b|\bexecutor\b|\breviewer\b|"
                 r"\bprompt\b|\bDahl\b|kính gửi luật sư|trình luật sư|hậu kiểm bản nháp|"
                 r"yêu cầu ngoài phạm vi|không thuộc phạm vi công việc|kho pháp luật được duyệt|"
                 r"bản ghi chú trình|kết quả cuối\s*[-–:]|\[chưa đối chiếu văn bản", text, re.I):
        raise ValueError("Bản trả khách còn nội dung điều phối nội bộ")
    return text


class Plan(Strict):
    summary: str = Field(min_length=1, max_length=1600)
    case_scope: str = Field(default="", max_length=1200)
    private_note: str = Field(default="", max_length=1000)
    lawyer_scope: str = Field(default="", max_length=1200)
    tasks: list[PlanTask] = Field(min_length=1, max_length=16)


class PlanRevision(Strict):
    run_id: str
    sha256: str
    plan: Plan


def assistant_id(owner):
    return "assistant-" + owner.lower()


def only_admin(req):
    if actor(req) != "admin":
        raise HTTPException(403, "Chỉ Quản lý được quản trị nhân sự")


def only_lawyer(req):
    a = actor(req)
    if not a.startswith("lawyer-"):
        raise HTTPException(403, "Chỉ luật sư được giao việc")
    return a


class Management:
    def __init__(self, lab):
        self.l = lab
        self.desk = lab.desk
        self.assistants = lab.meta.setdefault("lawyer_assistants", {})
        for owner in (*LAWYERS,"ADMIN"):
            aid = assistant_id(owner)
            self.assistants.setdefault(aid, {
                "id": aid, "name": assistant_label(owner), "owner": owner,
                "category": "assistant", "domain": "assistant",
                "active": True, "fixed": True, "epoch": 1,
                "model_profile": dahl.DEFAULT, "created": time.time(),
            })
            self.assistants[aid]["name"]=assistant_label(owner)
        # Existing Agent 1–10 retain identity and ownership. They have
        # no assigned specialty until Admin actually configures one.
        for a in lab.meta["agents"].values():
            a.setdefault("category", {
                "contract": "writing", "review": "review",
                "labor": "analysis", "insurance": "research",
            }.get(a.get("domain"), "general"))
            a.setdefault("skill_ids", [])
        self.audit_rows = lab.meta.setdefault("management_audit", [])
        from app.legal_b.local_assistant_chat import PrivateConversation
        self.collaboration=Collaboration(lab,self)
        self.private = PrivateConversation(lab)
        lab.save()

    def audit(self, kind, **payload):
        self.audit_rows.append({
            "id": uuid4().hex, "at": time.time(), "kind": kind, **payload,
        })
        # Legacy projection remains bounded; new PostgreSQL journal retains each appended event.
        del self.audit_rows[:-500]

    def resolve(self, aid):
        return self.assistants.get(aid) or self.l.meta["agents"].get(aid)

    def skills(self, a):
        catalog = self.l.meta["skills"]
        return [{k: deepcopy(v) for k,v in catalog[sid].items()
                 if k not in {"version_history","source","document"}} for sid in a.get("skill_ids", [])
                if sid in catalog and catalog[sid].get("approved")
                and catalog[sid].get("status","APPROVED")=="APPROVED"
                and not catalog[sid].get("fixture")
                and not a.get("deleted")
                and catalog[sid].get("scope_owner") in {None,a["owner"]}]

    def skill_snapshot(self, a):
        return [{"id": s["id"], "name": s["name"], "sha256": s["sha256"],
                 "revision": s["revision"], "content": s["content"]}
                for s in self.skills(a)]

    def get_worker(self, aid, expected_epoch):
        if aid in self.assistants:
            raise HTTPException(409, "Trợ lý cố định không thể điều chuyển, tắt hoặc thu hồi")
        a = self.l.meta["agents"].get(aid)
        if not a or a.get("deleted"):
            raise HTTPException(404, "Không tìm thấy Agent hoặc đã xóa")
        if a["epoch"] != expected_epoch:
            raise ValueError("Agent đã thay đổi. Hãy làm mới.")
        return a

    def create(self, d):
        dahl.validate_model(d.model)
        with self.l.lock:
            ids = []
            prefixes = {"general": "AG", "research": "TC", "writing": "VB",
                        "analysis": "PT", "review": "HK"}
            names = {a["name"] for a in self.l.meta["agents"].values()}
            for _ in range(d.count):
                prefix = prefixes[d.category]
                index = 1
                while f"{prefix}-{index:02d}" in names:
                    index += 1
                name = d.name.strip() if d.count == 1 and d.name.strip() else f"{prefix}-{index:02d}"
                if name in names:
                    raise ValueError("Tên Agent đã tồn tại")
                names.add(name)
                aid = uuid4().hex
                self.l.meta["agents"][aid] = {
                    "id": aid, "name": name, "category": d.category,
                    "domain": d.category, "owner": d.owner, "active": True,
                    "epoch": 1, "budget": 40, "capacity": 1,
                    "model_profile": d.model, "skill_ids": [],
                }
                ids.append(aid)
                self.audit("AGENT_CREATED", agent=aid, owner=d.owner, category=d.category)
            self.l.save()
            return ids

    def configure(self, aid, d):
        with self.l.lock:
            a = self.get_worker(aid, d.expected_epoch)
            name = d.name.strip()
            if not name:
                raise ValueError("Tên Agent không được trống")
            if any(b["id"] != aid and b["name"] == name for b in self.l.meta["agents"].values()):
                raise ValueError("Tên Agent đã tồn tại")
            changes = a["owner"] != d.owner or a["active"] != d.active or a["category"] != d.category
            # This invalidates pending execution/approval using the old grant.
            if changes:
                self.l.change_agent(aid, "transfer" if a["owner"] != d.owner
                                    else "activate" if d.active else "revoke", d.owner)
                a["active"] = d.active
            a.update(name=name, category=d.category, domain=d.category)
            self.desk.cancel_stale(aid)
            self.audit("AGENT_CONFIGURED", agent=aid, owner=a["owner"], epoch=a["epoch"])
            self.l.save()
            return a["id"]

    def add_skill(self, aid, d):
        with self.l.lock:
            a = self.get_worker(aid, d.expected_epoch)
            content = mask(d.content.strip()).text
            name = mask(d.name.strip()).text
            if not name or not content:
                raise ValueError("Cần tên và nội dung kỹ năng")
            if len(a["skill_ids"]) >= 8:
                raise ValueError("Tối đa 8 kỹ năng cho một Agent")
            sid = uuid4().hex
            self.l.meta["skills"][sid] = {
                "id": sid, "name": name, "domain": a["category"], "content": content,
                "sha256": hashlib.sha256(content.encode()).hexdigest(), "revision": 1,
                "approved": True, "approved_by": "admin", "approved_at": time.time(),
                "fixture": False, "kind": "PROMPT_INSTRUCTION", "status": "APPROVED",
                "origin": "ADMIN_INLINE", "version_history": [], "scope_owner": None,
            }
            a["skill_ids"].append(sid)
            self.l.change_agent(aid, "transfer", a["owner"])
            self.audit("SKILL_GRANTED", agent=aid, skill=sid, epoch=a["epoch"])
            self.l.save()
            return sid

    def grant(self, aid, d):
        with self.l.lock:
            a = self.get_worker(aid, d.expected_epoch)
            s = self.l.meta["skills"].get(d.skill_id)
            if not s or s.get("fixture"):
                raise ValueError("Không tìm thấy kỹ năng")
            if d.enabled and (not s.get("approved") or s.get("status","APPROVED")!="APPROVED"):
                raise ValueError("Kỹ năng chưa được duyệt")
            if d.enabled and s.get("scope_owner") not in {None,a["owner"]}:
                raise ValueError("Kỹ năng chỉ được cấp trong phạm vi luật sư đã học")
            if d.enabled and (s.get("origin") not in {None,"ADMIN_INLINE"} or s.get("revision",1)>1):
                if d.skill_revision!=s["revision"] or d.skill_sha256!=s["sha256"]:
                    raise ValueError("Phiên bản Skill đã thay đổi; hãy làm mới")
            if d.enabled and d.skill_revision is not None and (d.skill_revision!=s["revision"] or d.skill_sha256!=s["sha256"]):
                raise ValueError("Sai phiên bản Skill")
            ids = a["skill_ids"]
            if d.enabled and d.skill_id not in ids:
                if len(ids) >= 8:
                    raise ValueError("Tối đa 8 kỹ năng cho một Agent")
                from app.legal_b.local_skill_document import MAX_AGENT_BYTES
                total=sum(len(x["content"].encode("utf-8")) for x in self.skills(a))
                if total+len(s["content"].encode("utf-8"))>MAX_AGENT_BYTES:
                    raise ValueError("Tổng chỉ dẫn Skill của Agent vượt 96 KiB; hãy giảm số lượng hoặc độ dài")
                ids.append(d.skill_id)
            elif not d.enabled and d.skill_id in ids:
                ids.remove(d.skill_id)
            else:
                return
            self.l.change_agent(aid, "transfer", a["owner"])
            self.audit("SKILL_GRANTED" if d.enabled else "SKILL_REVOKED",
                       agent=aid, skill=d.skill_id, epoch=a["epoch"])
            self.l.save()

    def create_case(self, d):
        with self.l.lock:
            for c in self.desk.cases.values():
                if c.get("admin_request") == d.request_id:
                    if c["customer"] != d.customer or c["lawyer"] != d.lawyer or c["question"] != mask(d.question.strip()).text:
                        raise ValueError("Request ID đã được dùng cho hồ sơ khác")
                    return c["id"]
            if not d.question.strip():
                raise ValueError("Cần nội dung hồ sơ")
            cid = uuid4().hex
            c = {
                "id": cid, "customer": d.customer, "lawyer": d.lawyer,
                "question": mask(d.question.strip()).text,
                "thread_id": d.customer + "-" + uuid4().hex,
                "request_id": uuid4().hex, "request_hash": hash_of([d.customer, d.question]),
                "admin_request": d.request_id, "created": time.time(), "run": None,
                "history": [], "events": [], "delivery": None,
            }
            c["case_code"] = self.desk.case_code(c["customer"], c["created"])
            self.desk.cases[cid] = c
            self.desk.custom(c, "lawvn.case.received", {"lawyer": d.lawyer, "case_id": cid, "origin": "admin"})
            self.audit("CASE_CREATED", case=cid, owner=d.lawyer)
            self.l.save()
            return cid

    def step_view(self, c, r, step, historical=False):
        receipt = step.get("receipt") or {}
        a = self.resolve(step["agent"])
        return {
            "id": step["id"], "case_id": c["id"], "case_code": c["case_code"],
            "customer": c["customer"], "lawyer": c["lawyer"],
            "agent_id": step["agent"], "agent": (a["name"] if a and a.get("fixed") else step.get("agent_name") or (a or {}).get("name", step["agent"])),
            "stage": step["stage"], "title": step.get("title") or {
                "PLAN": "Lập kế hoạch", "EXECUTE": "Thực thi", "REVIEW": "Kiểm tra chéo",
                "SYNTHESIZE": "Tổng hợp",
            }.get(step["stage"], step["stage"]),
            "status": step["status"], "run_status": r["status"],
            "wave": step.get("wave"), "group": step.get("group"),
            "scope": step.get("scope", "case"), "operation": step.get("operation"),
            "covers": step.get("covers", []),
            "source_need": deepcopy(step.get("source_need")),
            "started": step.get("started"), "finished": step.get("finished"),
            "elapsed_ms": receipt.get("elapsed_ms"), "model": receipt.get("model") or r.get("profiles", {}).get(step["agent"]),
            "at": step.get("finished") or step.get("started") or r.get("created"),
            "historical": historical, "error": step.get("error"),
            "skill_names": [s["name"] for s in r.get("skill_snapshot", {}).get(step["agent"], [])],
        }

    def case_view(self, c):
        r = c.get("run")
        steps = [self.step_view(c, r, s) for s in r["steps"]] if r else []
        return {
            "id": c["id"], "case_code": c["case_code"], "customer": c["customer"],
            "lawyer": c["lawyer"], "assistant_id": assistant_id(c["lawyer"]) if c["lawyer"] in LAWYERS else None,
            "orchestrator": r.get("orchestrator") if r else None,
            "execution_mode": (r.get("execution_mode") or "SERIAL") if r else None,
            "question": c["question"], "status": r["status"] if r else ("UNASSIGNED" if c["lawyer"]=="POOL" else "RECEIVED"),
            "steps": steps, "done": sum(s["status"] == "COMPLETED" for s in steps),
            "total": len(steps), "created": c["created"], "assigned_at": c.get("assigned_at",c["created"]),
            "updated": c["events"][-1]["at"] if c["events"] else c["created"],
            "attempt_no": len(c["history"]) + bool(r),
            "agents": sorted({s["agent_id"] for s in steps if not s["agent_id"].startswith("assistant-")}),
        }

    def snapshot(self, who):
        if who != "admin" and not who.startswith("lawyer-"):
            raise HTTPException(403, "Không có quyền")
        owner = owner_of(who)
        with self.l.lock:
            cs = [c for c in self.desk.cases.values() if who == "admin" or c["lawyer"] == owner]
            cases = [self.case_view(c) for c in cs]
            rows = []
            agents = list(self.assistants.values()) + list(self.l.meta["agents"].values())
            for a in agents:
                if a.get("deleted"):
                    continue
                if who != "admin" and a["owner"] != owner:
                    continue
                # Historical assignments of a transferred Agent are only
                # shown within the currently authorized lawyer's cases.
                task_rows = []
                for c in cs:
                    for r in c["history"] + ([c["run"]] if c.get("run") else []):
                        for s in r["steps"]:
                            if s["agent"] == a["id"]:
                                task_rows.append(self.step_view(c, r, s, r is not c.get("run")))
                now = [s for s in task_rows if not s["historical"]]
                running = [s for s in now if s["status"] == "RUNNING" and s["run_status"] == "RUNNING"]
                queued = [s for s in now if s["status"] == "QUEUED" and s["run_status"] in {"QUEUED", "RUNNING", "WAITING_PLAN"}]
                pending = [s for s in now if s["run_status"] == "WAITING_APPROVAL"]
                state = ("OFF" if not a["active"] else "POOL" if a["owner"] == "POOL" else
                         "RUNNING" if running else "QUEUED" if queued else
                         "WAITING_APPROVAL" if a.get("fixed") and pending else "IDLE")
                if a.get("fixed"):
                    private_status = {t["status"] for t in self.private.threads.get(a["owner"], [])}
                    if state == "IDLE" and "RUNNING" in private_status:
                        state = "RUNNING"
                    elif state == "IDLE" and "QUEUED" in private_status:
                        state = "QUEUED"
                if not a.get("fixed") and state=="IDLE":state=self.collaboration.agent_status(a["id"]) or state
                current = running[0] if running else queued[0] if queued else None
                rows.append({
                    **deepcopy(a), "fixed": bool(a.get("fixed")), "category": a.get("category", "general"),
                    "model_profile": a.get("model_profile", dahl.DEFAULT), "status": state,
                    "current": current, "skills": (self.skills(a) if who=="admin" else
                        [{k:s[k] for k in ("id","name","revision","domain")} for s in self.skills(a)]),
                    "data_access": "NOT_ADMITTED",
                    "tasks": task_rows, "case_count": (sum(c["lawyer"]==a["owner"] for c in cases) if a.get("fixed") else len({s["case_id"] for s in now})),
                    "task_count": len(now), "done": sum(s["status"] == "COMPLETED" for s in now),
                    "running": len(running), "queued": len(queued),
                })
            lawyers = []
            for a in LAWYERS:
                if who != "admin" and a != owner:
                    continue
                assigned = [b for b in rows if b["owner"] == a]
                lc = [c for c in cases if c["lawyer"] == a]
                status = ("RUNNING" if any(c["status"] == "RUNNING" for c in lc) else
                          "WAITING_APPROVAL" if any(c["status"] == "WAITING_APPROVAL" for c in lc) else
                          "QUEUED" if any(c["status"] in {"QUEUED", "WAITING_PLAN", "RECEIVED"} for c in lc) else "IDLE")
                lawyers.append({"id": a, "name": LAWYER_NAMES[a], "assistant_id": assistant_id(a),
                                "status": status, "agents": len([b for b in assigned if not b["fixed"]]),
                                "cases": len(lc), "presence": "UNKNOWN"})
            return {"actor": who, "agents": rows, "lawyers": lawyers, "cases": cases, "intake": self.desk.intake(who) if who=="admin" else [],
                    "categories": CATEGORIES, "catalog": [{k:deepcopy(v) for k,v in s.items() if k not in {"version_history","source","document"}} for s in self.l.meta["skills"].values()
                    if s.get("approved") and not s.get("fixture") and s.get("status","APPROVED")=="APPROVED"
                    and who=="admin"],
                    "provider": dahl.info(), "corpus": "NOT_ADMITTED",
                    "capabilities": {"official_web": False, "legal_corpus": False, "user_document": False,
                                     "execution_mode": "SERIAL", "parallel_plan": True},
                    "private_chat": self.private.view(owner), "collaboration":self.collaboration.view(who)}

    def workspace_index(self,who):
        owner=owner_of(who)
        if owner not in LAWYERS:raise HTTPException(403,"Chỉ luật sư được mở workspace hồ sơ")
        with self.l.lock:
            rows=[]
            for c in self.desk.cases.values():
                if c["lawyer"]!=owner:continue
                rows.append({"id":c["id"],"workspace_id":c["id"],"case_code":c["case_code"],
                             "customer":c["customer"],"created":c["created"],
                             "assigned_at":c.get("assigned_at",c["created"]),
                             "status":(c.get("run") or {}).get("status","RECEIVED")})
            return sorted(rows,key=lambda c:c["assigned_at"],reverse=True)

    def workspace(self,cid,who):
        owner=owner_of(who)
        with self.l.lock:
            c=self.private.authorized_case(who,cid)
            turns=self.private.view(owner,cid)
            return {"workspace_id":cid,"case":self.desk.view(c,who),
                    "actions":[deepcopy(a) for a in self.collaboration.actions.values()
                               if a["owner"]==owner and a.get("context_case_id")==cid][-30:],
                    "turns":[t for t in turns if t.get("workspace_version")==1],
                    "legacy_turns":[t for t in turns if not t.get("workspace_version")]}

    def registry_reply(self,who,d,c=None):
        owner=owner_of(who)
        text=d.instruction.strip().casefold()
        if requirements(d.instruction) or prefer_model(d.instruction):return None
        if re.search(r"\b(?:sau đó|rồi hãy|đồng thời|vừa.+vừa|và gửi|và tạo|và phân công|và giao|và cấp)\b",text):return None
        read=resolve_read(self,who,d,c)
        if read is not None:return self.private.local_answer(who,d,read[0],read[1])
        # These bounded read intents are resolved from the authoritative
        # registry. No model invents identities, counts or case contents.
        if (re.search(r"\bagents?\b",text) and
            re.search(r"danh sách|hiện tại|đang có|những ai|bao nhiêu|được cấp|agent nào",text)
            and not re.search(r"\b(?:tạo|gọi|giao|cấp skill|phân công|chơi)\b",text)):
            agents=[a for a in self.l.meta["agents"].values() if not a.get("deleted") and (owner=="ADMIN" or a["owner"]==owner)]
            names=[a["name"]+" — "+CATEGORIES.get(a["category"],a["category"])+(" (đang tắt)" if not a["active"] else "") for a in agents]
            return self.private.local_answer(who,d,"Hiện có "+str(len(names))+" Agent"+(" được cấp cho bạn" if owner!="ADMIN" else " trong hệ thống")+(":\n"+"\n".join(names) if names else "."))
        if owner not in LAWYERS:return None
        read_intent=("hồ sơ" in text and bool(re.search(r"\b(?:xem|mở|đọc|tìm|liệt kê|nội dung|mới nhất|đã giao|được giao|tóm tắt)\b",text)))
        if not read_intent:return None
        rows=self.workspace_index(who)
        codes=re.findall(r"(?<!\d)\d{6}(?!\d)",text)
        customer=re.search(r"khách\s+([xyz])\b",text)
        if codes:rows=[r for r in rows if any("-"+code+"-" in r["case_code"] for code in codes)]
        if customer:rows=[r for r in rows if r["customer"]=="customer-"+customer[1]]
        if "mới nhất" in text:rows=sorted(rows,key=lambda r:r["created"],reverse=True)[:1]
        if c:
            if (codes or customer or "mới nhất" in text) and not any(r["id"]==c["id"] for r in rows):
                return self.private.local_answer(who,d,"Yêu cầu đang nhắc tới hồ sơ khác hoặc không thuộc quyền. Mở đúng workspace từ danh sách hồ sơ.")
            status=(c.get("run") or {}).get("status","RECEIVED")
            return self.private.local_answer(who,d,c["case_code"]+"\nTrạng thái: "+status+"\nNội dung khách gửi:\n"+c["question"])
        if not rows:return self.private.local_answer(who,d,"Không tìm thấy hồ sơ phù hợp trong phạm vi được giao.")
        links=[{"id":r["id"],"label":r["case_code"]} for r in rows[:20]]
        return self.private.local_answer(who,d,"Tìm thấy "+str(len(rows))+" hồ sơ trong phạm vi được giao. Mở workspace tương ứng để đọc và xử lý.",links)

    def command(self, cid, who, d):
        if not dahl.info()["configured"]:
            raise ValueError("Dahl chưa sẵn sàng")
        with self.l.lock:
            c = self.desk.get(cid, who)
            self.desk.lawyer(c, who)
            instruction = mask(d.instruction.strip()).text
            if not instruction:
                raise ValueError("Nhập yêu cầu cho trợ lý")
            fp = hash_of([cid, instruction, "assistant-v1"])
            for r in c["history"] + ([c["run"]] if c.get("run") else []):
                if r.get("request_id") == d.request_id:
                    if r.get("request_hash") != fp:
                        raise ValueError("Request ID đã thay đổi")
                    return self.desk.view(c, who)
            old = c.get("run")
            replacing = bool(old and old["status"] == "WAITING_PLAN" and d.replace_plan_hash
                             and d.replace_plan_hash == old.get("plan_hash"))
            if d.replace_plan_hash and not replacing:
                raise ValueError("Kế hoạch đã thay đổi; hãy làm mới")
            if c.get("delivery") or (old and old["status"] in LIVE and not replacing):
                raise ValueError("Hồ sơ đang xử lý hoặc đã phát hành. Không tự thay thế lượt hiện tại.")
            candidates = []
            for a in self.l.meta["agents"].values():
                if a.get("deleted") or a["owner"] != c["lawyer"] or not a["active"] or self.desk.busy(a["id"], exclude_case=cid if replacing else None):
                    continue
                if self.desk.units(a["id"]) >= a["budget"]:
                    continue
                candidates.append({"id": a["id"], "ref": "worker-"+str(len(candidates)+1), "name": a["name"], "category": a["category"],
                                   "epoch": a["epoch"], "skills": [s["name"] for s in self.skills(a)]})
            if not candidates:
                raise ValueError("Chưa có Agent được cấp và sẵn sàng")
            fixed = self.assistants[assistant_id(c["lawyer"])]
            aid = fixed["id"]
            if old:
                if replacing:
                    old["status"] = "REJECTED"
                    self.desk.skip_pending(old)
                    self.desk.custom(c, "lawvn.plan.superseded", {"run_id": old["id"], "sha256": old["plan_hash"]})
                c["history"].append(old)
            rid = uuid4().hex
            c["run"] = {
                "id": rid, "request_id": d.request_id, "request_hash": fp,
                "status": "QUEUED", "mode": "dahl", "orchestrator": aid,
                "plan_schema": 3, "execution_mode": "SERIAL", "plan_origin": "DAHL",
                "agents": [aid], "epochs": {aid: fixed["epoch"]},
                "profiles": {aid: fixed["model_profile"]}, "instruction": instruction,
                "candidates": candidates, "skill_snapshot": {}, "created": time.time(),
                "approval": None, "steps": [self.new_step(rid, aid, "PLAN", "Lập kế hoạch")],
            }
            self.desk.custom(c, "lawvn.assistant.command", {"assistant": aid, "run_id": rid})
            self.l.save()
            return self.desk.view(c, who)

    def new_step(self, rid, aid, stage, title, instruction=""):
        return {"id": uuid4().hex, "root_id": rid, "parent_id": rid,
                "stage": stage, "agent": aid, "agent_name": self.resolve(aid)["name"],
                "title": title, "instruction": instruction, "status": "QUEUED",
                "receipt": None, "attempt": 0}

    def message(self, who, d):
        """Personal collaboration and case workspaces are separate scopes."""
        owner_of(who)
        with self.l.lock:
            if d.case_id:
                c=self.private.authorized_case(who,d.case_id)
                if d.agent_id:raise ValueError("Giao Agent trong hồ sơ qua kế hoạch của workspace")
                local=self.registry_reply(who,d,c)
                if local:return {"kind":"answer","turn":local}
                if is_work_request(d.instruction) and (requirements(d.instruction) or not prefer_model(d.instruction)):
                    command=Command(instruction=d.instruction,request_id=d.request_id,replace_plan_hash=d.replace_plan_hash)
                    return {"kind":"plan","case":self.command(c["id"],who,command)}
                if d.instruction.lstrip().startswith("/nhom") or re.search(r"\bnối từ\b",d.instruction,re.I):
                    raise ValueError("Trao đổi nhóm độc lập trong Trợ lý cá nhân, không trộn với hồ sơ.")
                return {"kind":"answer","turn":self.private.enqueue(who,d)}
            if d.agent_id:
                if d.case_id:raise ValueError("Trao đổi riêng với Agent không gắn hồ sơ")
                return self.collaboration.enqueue(who,TeamIn(instruction=d.instruction,request_id=d.request_id,agent_ids=[d.agent_id]))
            if re.fullmatch(r"(?:đọc|xem|kiểm tra)\s+thông báo[.!]?|có\s+thông báo\s+gì\??",d.instruction.strip(),re.I):
                answer=self.registry_reply(who,d)
                return {"kind":"inbox","inbox":self.collaboration.inbox(who),"turn":answer}
            note=self.collaboration.mail_intent(who,d)
            if note:return note
            action=self.collaboration.admin_intent(who,d)
            if action:return action
            team=self.collaboration.team_intent(who,d)
            if team:return team
            local=self.registry_reply(who,d)
            if local:return {"kind":"answer","turn":local}
        if requirements(d.instruction):
            raise ValueError("Chọn Agent để trao đổi riêng, hoặc dùng /nhom 1,2,3 | yêu cầu; giao việc hồ sơ cần chọn hồ sơ.")
        return {"kind": "answer", "turn": self.private.enqueue(who, d)}

    def planner_messages(self, c, r):
        reqs = requirements(r["instruction"])
        scope_history=[{"question":t["question"][:1200],"answer":t["answer"][:1500]}
                       for t in self.private.view(c["lawyer"],c["id"])
                       if t.get("workspace_version")==1 and t["status"]=="COMPLETED" and t.get("source") not in {"LOCAL_REGISTRY","TOOL_CALLING"}][-4:]
        schema = {
            "summary": "Kế hoạch ngắn", "case_scope": "Phạm vi gửi khách",
            "lawyer_scope": "Đầu việc riêng cho luật sư, không gửi khách",
            "private_note": "",
            "tasks": [{"agent_id": "worker-1", "title": "Tên việc", "instruction": "Chỉ dẫn",
                       "wave": 1, "group": "Tên giai đoạn", "scope": "case",
                       "operation": "search", "covers": ["R1"],
                       "source": "official_web", "search_query": "Nội dung cần tìm"}],
        }
        return [
            {"role": "system", "content":
             "Bạn là trợ lý điều phối của luật sư. Chuyển đầy đủ yêu cầu thành kế hoạch, kể cả việc ngoài pháp lý. "
             "Không từ chối, bỏ bớt hoặc chuyển việc sang tab khác chỉ vì chủ đề không liên quan pháp luật. "
             "Trả JSON đúng schema: "+json.dumps(schema,ensure_ascii=False)+". "
             "Tối đa 16 nhiệm vụ, wave liên tục từ 1, mỗi Agent tối đa một nhiệm vụ trong một wave. "
             "Nếu luật sư chỉ định Agent, phải giữ đúng từng người, từng hành động và thứ tự, kể cả khi chuyên môn khác. "
             "Các yêu cầu rõ được cung cấp trong explicit_requirements: mỗi nhiệm vụ phải gắn covers bằng ID yêu cầu tương ứng; "
             "mỗi yêu cầu phải có đầy đủ Agent đã chỉ định, đúng operation và scope. "
             "scope=case cho nội dung phục vụ khách; scope=lawyer cho nội dung tìm cho luật sư. "
             "Yêu cầu scope=both phải tách thành hai nhiệm vụ độc lập theo scope; không chia sẻ kết quả giữa hai scope. "
             "operation chỉ nhận task,search,synthesize,review,customer_reply. "
             "Khi luật sư chỉ định Agent cuối gửi khách, giao customer_reply cho đúng Agent đó, đặt ở wave cuối, "
             "không thêm Trợ lý làm người tổng hợp thay. Chỉ tạo bản nháp, luật sư duyệt mới phát hành. "
             "Các nhiệm vụ không phụ thuộc nhau dùng cùng wave; nếu trùng Agent thì dời wave, không giao trùng. "
             "source: none,official_web,external_web,legal_corpus,user_document. "
             "Nguồn chưa kết nối phải ghi truy vấn dự kiến, không giả định đã tra cứu. "
             "Giữ nguyên chủ đề ngoài hồ sơ dưới scope=lawyer, không đưa vào bản trả khách. "
             "Không tự tăng quyền, không bịa Agent, không bỏ yêu cầu. Viết tiếng Việt ngắn gọn."},
            {"role": "user", "content": json.dumps({"question": c["question"], "request": r["instruction"],
                "explicit_requirements": reqs,"workspace_history":scope_history,
                "available_agents": [{"id": a["ref"], "name": a["name"], "category": a["category"],
                                      "skills": a["skills"]} for a in r["candidates"]]}, ensure_ascii=False)},
        ]

    def revise_plan(self, cid, who, d):
        """An explicit human/assistant correction of a pending plan, no new provider receipt."""
        with self.l.lock:
            c = self.desk.get(cid, who)
            self.desk.lawyer(c, who)
            r = c.get("run")
            if (not r or r["id"] != d.run_id or r["status"] != "WAITING_PLAN"
                    or r.get("plan_hash") != d.sha256 or not self.desk.valid(c, r)):
                raise ValueError("Kế hoạch không còn đúng phiên bản")
            if any(s["attempt"] for s in r["steps"] if s["stage"] != "PLAN"):
                raise ValueError("Không sửa kế hoạch đã bắt đầu thực thi")
            draft = deepcopy(r)
            draft.setdefault("plan_history", []).append({
                "plan": deepcopy(r["plan"]), "sha256": r["plan_hash"], "steps": deepcopy(r["steps"]),
                "schema": r.get("plan_schema"), "origin": r.get("plan_origin", "DAHL"), "at": time.time(),
            })
            aid = draft["orchestrator"]
            draft.update(plan_schema=3, plan_origin="INSTRUCTION_REPAIR",
                         steps=[s for s in draft["steps"] if s["stage"] == "PLAN"],
                         agents=[aid], epochs={aid: r["epochs"][aid]}, profiles={aid:r["profiles"][aid]},
                         skill_snapshot={})
            # Validation happens on a detached copy. Rejecting the change
            # leaves the existing plan and its reservations untouched.
            self.prepare_plan(c, draft, {"output": d.plan.model_dump_json()})
            c["run"] = draft
            self.desk.custom(c, "lawvn.plan.revised", {"run_id": r["id"], "previous_sha256": d.sha256,
                             "sha256": draft["plan_hash"], "origin": draft["plan_origin"]})
            self.l.save()
            return self.desk.view(c, who)

    def prepare_draft(self, receipt):
        draft = CustomerDraft.model_validate_json(json_content(receipt["output"]))
        return {"id": uuid4().hex, "reply": customer_reply(draft.customer_reply),
                "internal_note": mask(draft.internal_note).text, "source_status": "NOT_VERIFIED",
                "version": 1, "audience": "CUSTOMER"}

    def edit_reply(self, cid, who, d):
        with self.l.lock:
            c = self.desk.get(cid, who)
            self.desk.lawyer(c, who)
            r = c.get("run")
            if not r or r["id"] != d.run_id or r["status"] != "WAITING_APPROVAL" or c.get("delivery"):
                raise ValueError("Chỉ sửa bản nháp chưa phát hành")
            if not self.desk.valid(c, r) or r.get("approval_hash") != d.sha256:
                raise ValueError("Bản nháp hoặc quyền đã thay đổi")
            if hash_of([cid, r["id"], r["epochs"], r["artifact"]]) != d.sha256:
                raise ValueError("Bản nháp không còn đúng phiên bản")
            reply = customer_reply(d.reply)
            old = deepcopy(r["artifact"])
            if reply == old["reply"]:
                return self.desk.view(c, who)
            r.setdefault("artifact_history", []).append(old)
            r["artifact"] = {**old, "id": uuid4().hex, "reply": reply,
                             "version": old.get("version", 1)+1, "edited_by": who,
                             "edited_at": time.time(), "edit_reason": mask(d.reason.strip()).text,
                             "source_status": "NOT_VERIFIED", "audience": "CUSTOMER"}
            r["approval_hash"] = hash_of([cid, r["id"], r["epochs"], r["artifact"]])
            self.desk.custom(c, "lawvn.reply.edited", {"version": r["artifact"]["version"], "sha256": r["approval_hash"],"editor":who,"reason":r["artifact"]["edit_reason"]})
            self.l.save()
            return self.desk.view(c, who)

    def prepare_plan(self, c, r, receipt):
        # Only this validation function can expand the task graph.
        # The model cannot select its own tools, credentials or legal corpus.
        plan = Plan.model_validate_json(json_content(receipt["output"]))
        aliases = {a["ref"]: a["id"] for a in r["candidates"]}
        if any(t.agent_id not in aliases for t in plan.tasks):
            raise ValueError("Agent outside authorized roster")
        for t in plan.tasks:
            t.agent_id = aliases[t.agent_id]
        candidates = {a["id"]: a for a in r["candidates"]}
        # Missing wave is legacy sequential. Explicit waves must be
        # contiguous; group names never grant permission or imply actual concurrency.
        previous = 0
        used = set()
        candidates_for_source = {a["id"]: a["category"] for a in r["candidates"]}
        for i, t in enumerate(plan.tasks):
            wave = t.wave if t.wave is not None else previous + 1
            if wave < previous or wave > previous + 1 or (wave, t.agent_id) in used:
                raise ValueError("Invalid wave order or duplicate Agent in wave")
            t.wave = wave
            previous = wave
            used.add((wave, t.agent_id))
            # The planner may omit a source. Explicit search intent must
            # still remain visible, without claiming a retrieval happened.
            if t.source == "none" and candidates_for_source.get(t.agent_id) == "research" and re.search(
                r"tra cứu|tìm kiếm|tìm nguồn|văn bản.*hiệu lực|nguồn.*chính thức", t.title+" "+t.instruction, re.I
            ):
                t.source = "official_web"
            if t.source != "none" and not t.search_query.strip():
                t.search_query = t.title
        reqs = requirements(r["instruction"]) if r.get("plan_schema", 0) >= 3 else []
        validate_requirements(reqs, plan.tasks, r["candidates"])
        finals = [t for t in plan.tasks if t.operation == "customer_reply"]
        if len(finals) > 1 or (finals and (finals[0] is not plan.tasks[-1] or finals[0].scope != "case"
                                        or any(t.wave == finals[0].wave for t in plan.tasks[:-1]))):
            raise ValueError("Bản trả khách phải là nhiệm vụ cuối riêng, đúng người và phạm vi")
        counts = Counter(t.agent_id for t in plan.tasks)
        epochs = dict(r["epochs"])
        profiles = dict(r["profiles"])
        skills = {}
        for aid, count in counts.items():
            a = self.l.meta["agents"].get(aid)
            candidate = candidates.get(aid)
            if not a or not candidate or a["owner"] != c["lawyer"] or not a["active"] or a["epoch"] != candidate["epoch"]:
                raise ValueError("Agent ngoài quyền hoặc phân công đã thay đổi")
            if self.desk.busy(aid, exclude_case=c["id"]) or self.desk.units(aid) + count > a["budget"]:
                raise ValueError("Agent không còn rảnh hoặc hết ngân sách lượt gọi")
            epochs[aid] = a["epoch"]
            profiles[aid] = a.get("model_profile", dahl.DEFAULT)
            dahl.validate_model(profiles[aid])
            skills[aid] = self.skill_snapshot(a)
        steps = []
        for i, t in enumerate(plan.tasks):
            stage = "SYNTHESIZE" if t.operation == "customer_reply" else f"TASK_{i+1:02d}"
            step = self.new_step(r["id"], t.agent_id, stage,
                                 mask(t.title).text, mask(t.instruction).text)
            step.update(wave=t.wave, group=mask(t.group or t.title).text,
                        scope=t.scope, operation=t.operation, covers=list(t.covers),
                        source_need={"kind": t.source, "query": mask(t.search_query).text,
                                     "status": "NOT_REQUIRED" if t.source == "none" else "BLOCKED_NO_CONNECTOR",
                                     "evidence_count": 0})
            steps.append(step)
        if not finals:
            final = self.new_step(r["id"], r["orchestrator"], "SYNTHESIZE", "Tổng hợp & đề nghị duyệt")
            final.update(wave=previous+1, group="Tổng hợp & đề nghị duyệt",
                         scope="case", operation="customer_reply", covers=[],
                         source_need={"kind": "none", "query": "", "status": "NOT_REQUIRED", "evidence_count": 0})
            steps.append(final)
        payload = {"summary": mask(plan.summary).text, "case_scope": mask(plan.case_scope).text,
                   "lawyer_scope": mask(plan.lawyer_scope).text,
                   "private_note": mask(plan.private_note).text, "execution_mode": "SERIAL",
                   "requirements": reqs, "origin": r.get("plan_origin", "DAHL"),
                   "tasks": [dict(agent=s["agent"], title=s["title"], instruction=s["instruction"],
                                  wave=s["wave"], group=s["group"], scope=s["scope"], operation=s["operation"],
                                  covers=s["covers"], source_need=s["source_need"]) for s in steps],
                   "epochs": epochs, "skills": {k: [{"id": s["id"], "sha256": s["sha256"]} for s in v] for k, v in skills.items()}}
        r.update(epochs=epochs, profiles=profiles, skill_snapshot=skills,
                 agents=[r["orchestrator"], *counts.keys()], plan=payload,
                 plan_hash=hash_of([c["id"], r["id"], payload]))
        r["steps"].extend(steps)

    def decide_plan(self, cid, who, d):
        with self.l.lock:
            c = self.desk.get(cid, who)
            self.desk.lawyer(c, who)
            r = c.get("run")
            if not r or r["id"] != d.run_id or not r.get("orchestrator"):
                raise ValueError("Kế hoạch đã thay đổi")
            if r.get("plan_hash") != d.sha256 or hash_of([cid, r["id"], r.get("plan")]) != d.sha256:
                raise ValueError("Sai phiên bản kế hoạch")
            if d.action == "confirm" and r.get("plan_approved") and r["status"] in {"QUEUED", "RUNNING", "WAITING_APPROVAL", "RELEASED"}:
                return self.desk.view(c, who)
            if r["status"] != "WAITING_PLAN" or not self.desk.valid(c, r):
                raise ValueError("Kế hoạch không còn hiệu lực")
            if d.action == "confirm":
                r["plan_approved"] = {"actor": who, "sha256": d.sha256, "at": time.time()}
                r["status"] = "QUEUED"
                self.desk.custom(c, "lawvn.plan.confirmed", {"run_id": r["id"]})
            else:
                r["status"] = "REJECTED"
                self.desk.skip_pending(r)
                self.desk.emit(c, {"type":"RUN_ERROR","message":"Plan rejected by lawyer","code":"PLAN_REJECTED"})
                self.desk.custom(c, "lawvn.plan.rejected", {"run_id": r["id"]})
            self.l.save()
            return self.desk.view(c, who)


def register_management(app):
    def mg():
        return app.state.lab.management

    @app.get("/api/manage/state")
    def state(req: Request):
        return mg().snapshot(actor(req))

    @app.get("/api/manage/workspaces")
    def workspace_index(req:Request):return mg().workspace_index(only_lawyer(req))

    @app.get("/api/manage/cases/{cid}/workspace")
    def workspace(cid:str,req:Request):return mg().workspace(cid,only_lawyer(req))

    @app.post("/api/manage/agents")
    def create(d: CreateAgents, req: Request):
        only_admin(req)
        return {"ids": mg().create(d)}

    @app.post("/api/manage/agents/{aid}/configure")
    def configure(aid: str, d: ConfigureAgent, req: Request):
        only_admin(req)
        return {"id": mg().configure(aid, d)}

    @app.post("/api/manage/agents/{aid}/skills")
    def add_skill(aid: str, d: SkillCreate, req: Request):
        only_admin(req)
        raise HTTPException(410,"Tạo Skill trong thư viện Quản lý, duyệt rồi cấp cho Agent")

    @app.post("/api/manage/agents/{aid}/grants")
    def grant(aid: str, d: SkillGrant, req: Request):
        only_admin(req)
        mg().grant(aid, d)
        return {"ok": True}

    @app.post("/api/manage/cases")
    def create_case(d: CaseCreate, req: Request):
        only_admin(req)
        return {"id": mg().create_case(d)}

    @app.post("/api/manage/cases/{cid}/command")
    def command(cid: str, d: Command, req: Request):
        return mg().command(cid, only_lawyer(req), d)

    @app.post("/api/manage/cases/{cid}/plan")
    def plan(cid: str, d: PlanDecision, req: Request):
        return mg().decide_plan(cid, only_lawyer(req), d)

    @app.post("/api/manage/assistant/chat")
    def private_chat(d: Command, req: Request):
        return mg().private.enqueue(actor(req), d)

    @app.post("/api/manage/cases/{cid}/reply")
    def edit_reply(cid: str, d: ReplyEdit, req: Request):
        return mg().edit_reply(cid, only_lawyer(req), d)

    @app.post("/api/manage/assistant/message")
    def unified_message(d: UnifiedCommand, req: Request):
        return mg().message(actor(req), d)

    @app.post("/api/manage/assistant/team")
    def team(d:TeamIn,req:Request):return mg().collaboration.enqueue(actor(req),d)

    @app.post("/api/manage/assistant/notify")
    def notify(d:MailIn,req:Request):return mg().collaboration.send_mail(actor(req),d)

    @app.get("/api/manage/notifications")
    def notifications(req:Request):return mg().collaboration.inbox(actor(req))

    @app.post("/api/manage/notifications/{mid}/read")
    def notification_read(mid:str,req:Request):return mg().collaboration.read(actor(req),mid)

    @app.post("/api/manage/assistant/actions/{aid}/confirm")
    def confirm_action(aid:str,d:ConfirmIn,req:Request):return mg().collaboration.confirm(actor(req),aid,d)

    @app.post("/api/manage/cases/{cid}/revise")
    def revise(cid: str, d: PlanRevision, req: Request):
        return mg().revise_plan(cid, only_lawyer(req), d)
