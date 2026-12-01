"""Private assistant conversation, isolated from case instructions and delivery."""
from copy import deepcopy
import time
from uuid import uuid4
from fastapi import HTTPException
from app.gateway.pii import mask
from app.legal_b import local_dahl as dahl, local_audit
from app.legal_b.local_case_desk import hash_of


class PrivateConversation:
    def __init__(self, lab):
        self.l = lab
        self.threads = lab.meta.setdefault("assistant_private_threads", {})
        for owner in ("A", "B", "C"):
            self.threads.setdefault(owner, [])
        for turns in self.threads.values():
            for t in turns:
                if t["status"] == "RUNNING":
                    t["status"] = "UNKNOWN"
                    t["error"] = "Phiên trước bị gián đoạn; chưa rõ kết quả Dahl."
        lab.save()

    def view(self, owner):
        return deepcopy(self.threads.get(owner, [])[-30:])

    def enqueue(self, who, d):
        if who not in ("lawyer-a", "lawyer-b", "lawyer-c"):
            raise HTTPException(403, "Chỉ luật sư được trao đổi riêng")
        owner = who[-1].upper()
        q = mask(d.instruction.strip()).text
        if not q:
            raise ValueError("Nhập câu hỏi")
        context_case_id=getattr(d,"case_id",None)
        digest = hash_of([owner, q, "private-chat-v1"]) if not context_case_id else hash_of([owner,q,"private-chat-v2",context_case_id])
        with self.l.lock:
            turns = self.threads[owner]
            for t in turns:
                if t["request_id"] == d.request_id:
                    if t["request_hash"] != digest:
                        raise ValueError("Request ID đã thay đổi")
                    return deepcopy(t)
            if any(t["status"] in {"QUEUED", "RUNNING"} for t in turns):
                raise ValueError("Trợ lý đang trả lời câu hỏi trước")
            if not dahl.info()["configured"]:
                raise ValueError("Dahl chưa sẵn sàng")
            t = {"id": uuid4().hex, "request_id": d.request_id, "request_hash": digest,
                 "question": q, "context_case_id":context_case_id, "status": "QUEUED", "created": time.time(),
                 "answer": None, "receipt": None, "error": None}
            turns.append(t)
            self.l.save()
            return deepcopy(t)

    def tick(self):
        l = self.l
        with l.lock:
            item = next(((owner, t) for owner, ts in self.threads.items()
                         for t in ts if t["status"] == "QUEUED"), None)
            if not item:
                return False
            owner, turn = item
            turn["status"] = "RUNNING"
            turn["started"] = time.time()
            assistant = l.management.assistants["assistant-" + owner.lower()]
            model = assistant["model_profile"]
            history = [t for t in self.threads[owner] if t["status"] == "COMPLETED"][-4:]
            messages = [{"role": "system", "content":
                         "Bạn là trợ lý cá nhân của luật sư. Đây là hội thoại riêng, không thuộc hồ sơ khách hàng. "
                         "Trả lời câu hỏi thông thường trực tiếp bằng tiếng Việt tự nhiên, đúng trọng tâm. "
                         "Không đưa nội dung vào hồ sơ, không giao Agent hoặc tự thao tác. "
                         "Bạn không có công cụ tìm kiếm web hay kho luật được duyệt. Nếu cần dữ liệu mới, nói rõ chưa kiểm chứng; "
                         "không giả vờ đã tra cứu, không bịa nguồn, không yêu cầu dữ liệu nhạy cảm."}]
            for h in history:
                messages.extend([{"role": "user", "content": h["question"][:1500]},
                                 {"role": "assistant", "content": h["answer"][:1500]}])
            messages.append({"role": "user", "content": turn["question"]})
            with local_audit.scope(actor=assistant["id"],source="runtime",step_id=turn["id"],request_id=turn["request_id"]):
                l.save()
        rec = None
        error = None
        unknown = False
        try:
            with l.model_lock, local_audit.scope(actor=assistant["id"],step_id=turn["id"],
                                                  request_id=turn["request_id"],owner=owner,stage="CHAT",
                                                  case_id=turn.get("context_case_id")):
                rec = dahl.call_dahl(model, messages, max_tokens=8192)
        except dahl.DahlUnavailable as e:
            error = str(e)
            unknown = bool(e.details.get("outcome_unknown"))
        except Exception:
            error = "Chưa xác định được kết quả trả lời"
            unknown = True
        with l.lock:
            if turn["status"] != "RUNNING":
                return True
            if rec and rec.get("output") and not error:
                turn["status"] = "COMPLETED"
                turn["answer"] = mask(rec["output"]).text
                turn["receipt"] = {k: v for k, v in rec.items() if k != "output"}
            else:
                turn["status"] = "UNKNOWN" if unknown else "FAILED"
                turn["error"] = error or "Dahl không có nội dung cuối"
            turn["finished"] = time.time()
            with local_audit.scope(actor=assistant["id"],source="runtime",step_id=turn["id"],request_id=turn["request_id"]):
                l.save()
        return True
