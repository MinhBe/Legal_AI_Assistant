"""Read-only, owner-scoped assistant queries. No provider or side effects.

All selection is based on the authenticated caller, never a model-proposed
owner or a name in the user's text. Management has business-state access,
not another person's inbox, chat, or independent team conversations.
"""
from collections import Counter
import re,unicodedata
from app.legal_b.local_collaboration import owner_of,label
from app.legal_b.local_identity import LAWYER_NAMES

STATUS={
 "UNASSIGNED":"Chờ phân công","RECEIVED":"Chưa bắt đầu xử lý",
 "WAITING_PLAN":"Chờ xác nhận kế hoạch","WAITING_APPROVAL":"Chờ luật sư duyệt",
 "QUEUED":"Chờ thực thi","RUNNING":"Đang thực thi",
 "REJECTED":"Cần làm lại","FAILED":"Lỗi","UNKNOWN":"Chưa rõ kết quả",
 "CANCELLED":"Đã hủy","RELEASED":"Đã trả khách","COMPLETED":"Hoàn thành",
}
OPEN=("UNASSIGNED","RECEIVED","WAITING_PLAN","WAITING_APPROVAL","QUEUED","RUNNING","REJECTED","FAILED","UNKNOWN")
ATTENTION=("WAITING_CONFIRMATION","QUEUED","RUNNING","FAILED","UNKNOWN")

def normalized(s):
    return "".join(ch for ch in unicodedata.normalize("NFD",s.casefold().replace("đ","d")) if not unicodedata.combining(ch))

def case_rows(mg,owner,case=None):
    rows=[]
    for c in mg.desk.cases.values():
        if owner!="ADMIN" and c["lawyer"]!=owner:continue
        if case is not None and c["id"]!=case["id"]:continue
        rows.append((c,(c.get("run") or {}).get("status") or ("UNASSIGNED" if c["lawyer"]=="POOL" else "RECEIVED")))
    return sorted(rows,key=lambda r:r[0]["created"],reverse=True)

def own_unread(mg,owner):
    return [m for m in mg.collaboration.mail.values() if m["recipient"]==owner and m["read_at"] is None]

def other_private_target(text,owner):
    # This is only a helpful refusal for explicitly named foreign owners.
    # The actual data boundary is the owner equality in every query.
    if re.search(r"\b(?:cua|ho|cho)\s+(?:tat ca|nguoi khac|cac luat su|luat su khac)\b",text):return True
    for code,name in LAWYER_NAMES.items():
        if code!=owner and (normalized(name) in text or re.search(r"\bluat su "+code.lower()+r"\b",text)):return True
    return owner!="ADMIN" and bool(re.search(r"\b(?:cua|cho|ho)\s+(?:tro ly )?(?:quan ly|admin)\b",text))

def pending_report(mg,who,case=None):
    owner=owner_of(who)
    rows=case_rows(mg,owner,case)
    counts=Counter(s for _,s in rows)
    opened=[(c,s) for c,s in rows if s in OPEN]
    lines=["Hiện có "+str(len(opened))+" hồ sơ chưa hoàn tất"+(" trong hệ thống." if owner=="ADMIN" else " thuộc phạm vi của bạn.")]
    for status in OPEN:
        if counts[status]:lines.append(f"- {STATUS[status]}: {counts[status]}")
    if not opened:lines.append("Không có hồ sơ cần xử lý.")
    if counts["RELEASED"]:lines.append(f"Đã trả khách: {counts['RELEASED']}.")
    links=[]
    for c,status in opened[:20]:
        assignee="Chưa phân công" if c["lawyer"]=="POOL" else LAWYER_NAMES.get(c["lawyer"],"Chưa rõ")
        lines.append(c["case_code"]+" — "+STATUS[status]+(" · "+assignee if owner=="ADMIN" and status!="UNASSIGNED" else ""))
        links.append({"id":c["id"],"label":c["case_code"]})
    if len(opened)>20:lines.append(f"Còn {len(opened)-20} hồ sơ chưa liệt kê. Mở Quản lý hồ sơ hoặc Hồ sơ của tôi để xem toàn bộ.")
    if case is not None:
        waiting=sum(a["owner"]==owner and a.get("context_case_id")==case["id"] and a["status"]=="WAITING_CONFIRMATION" for a in mg.collaboration.actions.values())
        lines.append(f"Thao tác chờ xác nhận trong hồ sơ: {waiting}.")
        return "\n".join(lines),links
    lines.append(f"Thông báo chưa đọc của bạn: {len(own_unread(mg,owner))}.")
    teams=Counter(j["status"] for j in mg.collaboration.jobs.values() if j["owner"]==owner)
    if any(teams[s] for s in ATTENTION):
        lines.append("Trao đổi Agent của bạn: "+", ".join(f"{STATUS.get(s,s)} {teams[s]}" for s in ATTENTION if teams[s])+".")
    actions=Counter(a["status"] for a in mg.collaboration.actions.values() if a["owner"]==owner)
    lines.append(f"Thao tác chờ xác nhận: {actions['WAITING_CONFIRMATION']}.")
    if actions["FAILED"] or actions["UNKNOWN"]:lines.append(f"Thao tác lỗi/chưa rõ: {actions['FAILED']+actions['UNKNOWN']}.")
    if owner=="ADMIN":
        skills=mg.l.meta["skills"].values()
        drafts=sum(not s.get("fixture") and s.get("status")=="DRAFT" for s in skills)
        lines.append(f"Skill nháp: {drafts}.")
        learning=Counter(j["status"] for j in mg.l.meta.get("b03_learning",{}).values() if j.get("kind")=="SESSION")
        lines.append(f"Lượt học chờ hoặc đang thực thi: {learning['QUEUED']+learning['RUNNING']}.")
        if learning["FAILED"] or learning["UNKNOWN"]:lines.append(f"Lượt học lỗi/chưa rõ: {learning['FAILED']+learning['UNKNOWN']}.")
        free=sum(a["owner"]=="POOL" and not a.get("deleted") for a in mg.l.meta["agents"].values())
        lines.append(f"Agent trong kho chưa phân công: {free}.")
    return "\n".join(lines),links

def inbox_report(mg,who,text):
    owner=owner_of(who)
    if other_private_target(text,owner):
        return "Chỉ có thể đọc thông báo thuộc hộp thư của bạn.",[]
    unread=own_unread(mg,owner)
    rows=unread if not re.search(r"\b(?:tat ca|lich su|da doc|toan bo)\b",text) else [m for m in mg.collaboration.mail.values() if m["recipient"]==owner]
    lines=[f"Hộp thư nội bộ của bạn có {len(unread)} thông báo chưa đọc."]
    for m in sorted(rows,key=lambda x:x["created"],reverse=True)[:10]:
        lines.append(label(m["sender"])+": "+m["message"][:1200])
    if len(rows)>10:lines.append(f"Còn {len(rows)-10} thông báo. Mở chuông để xem tiếp.")
    # Merely reading a summary never marks a notification read.
    return "\n".join(lines),[]

def skill_report(mg,who,text):
    owner=owner_of(who)
    if owner=="ADMIN":
        skills=[s for s in mg.l.meta["skills"].values() if not s.get("fixture")]
        rows=[s["name"]+" — "+({"APPROVED":"Đã duyệt","DRAFT":"Bản nháp","REVOKED":"Đã thu hồi"}.get(s.get("status"),"Đã duyệt" if s.get("approved") else "Chưa duyệt")) for s in skills]
        return f"Thư viện có {len(rows)} Skill.\n"+"\n".join(rows[:30]),[]
    rows=[]
    for a in mg.l.meta["agents"].values():
        if a["owner"]!=owner or a.get("deleted"):continue
        names=[s["name"] for s in mg.skills(a)]
        rows.append(a["name"]+": "+(", ".join(names) if names else "Chưa được cấp Skill"))
    return "Skill được cấp cho nhân sự của bạn:\n"+("\n".join(rows[:30]) if rows else "Chưa được cấp Agent."),[]

def prefer_model(text):
    """Keep the cheap path for simple lookups; filters/combined reads need selection."""
    q=normalized(text)
    data=bool(re.search(r"\b(?:ho so|agent|nhan su|skill|thong bao|hop thu|inbox|pending|cong viec|tien do)\b",q))
    if not data:return False
    if re.search(r"\b(?:loc|gioi han|sap xep|phan loai|nhom theo|thong ke theo|doi chieu|top\s+\d+|\d+\s+(?:ho so|agents?))\b",q):
        return True
    if "ho so" in q and re.search(r"\bkhach\s+[xyz]\b",q) and re.search(r"\b(?:chua (?:phan cong|xu ly|duyet|hoan tat)|cho (?:phan cong|xu ly|duyet|luat su duyet|xac nhan)|dang xu ly|da tra khach|loi|pending)\b",q):
        return True
    if re.search(r"\bagents?\b|nhan su ai",q) and (
       re.search(r"\b(?:tra cuu|hau kiem|van ban|phan tich|dang tat|dang chay|dang thuc thi|san sang|chua phan cong)\b",q)
       or any(normalized(n) in q for n in LAWYER_NAMES.values())):
        return True
    if re.search(r"\b(?:va|kem theo|dong thoi|cung voi)\b",q):
        domains=sum(bool(re.search(p,q)) for p in (r"\b(?:ho so|pending|cong viec|tien do)\b",r"\b(?:agent|nhan su)\b",r"\bskill\b",r"\b(?:thong bao|hop thu|inbox)\b"))
        if domains>1:return True
    return False

def resolve_read(mg,who,d,case=None):
    """Return (answer, case links) or None; explicit writes are routed first."""
    owner_of(who)
    t=normalized(d.instruction.strip())
    inquiry=bool(re.search(r"\b(?:xem|kiem tra|doc|bao cao|tong hop|liet ke|cho (?:toi|minh) biet|cho (?:toi|minh) xem|co|con|bao nhieu|nao|gi|danh sach|tinh trang|trang thai|cap nhat)\b",t))
    pending=bool(re.search(r"\bpending\b|chua (?:phan cong|xu ly|hoan tat|hoan thanh|duyet|giai quyet|bat dau)|(?:dang |can )?cho (?:xu ly|phan cong|duyet|xac nhan|giai quyet|thuc thi)|viec (?:ton dong|can lam|can xu ly)|(?:con|co) (?:viec |cai )?gi (?:moi|can|dang cho|chua)|tien do|cong viec (?:hien tai|hom nay)",t))
    inbox=bool(re.search(r"\b(?:thong bao|hop thu|tin nhan|inbox|loi moi)\b",t))
    if case is not None:
        # A workspace query never opens a personal mailbox or another case.
        if inbox and inquiry:
            return "Mở Trợ lý cá nhân hoặc chuông thông báo để xem hộp thư riêng.",[]
        if pending and inquiry:return pending_report(mg,who,case)
        return None
    if inbox and (inquiry or t in {"thong bao","hop thu","inbox"}):
        return inbox_report(mg,who,t)
    if pending and (inquiry or t=="pending"):
        return pending_report(mg,who)
    if inquiry and re.search(r"\bskills?\b",t):
        return skill_report(mg,who,t)
    if inquiry and re.search(r"\bho so\b",t) and owner_of(who)=="ADMIN":
        rows=case_rows(mg,"ADMIN")
        codes=re.findall(r"(?<!\d)\d{6}(?!\d)",t)
        customer=re.search(r"khach\s+([xyz])\b",t)
        if codes:rows=[r for r in rows if any("-"+code+"-" in r[0]["case_code"] for code in codes)]
        if customer:rows=[r for r in rows if r[0]["customer"]=="customer-"+customer[1]]
        if "moi nhat" in t:rows=rows[:1]
        lines=[f"Tìm thấy {len(rows)} hồ sơ trong phạm vi quản lý."]
        links=[]
        for c,status in rows[:20]:
            lines.append(c["case_code"]+" — "+STATUS.get(status,status)+" · "+("Chưa phân công" if c["lawyer"]=="POOL" else LAWYER_NAMES.get(c["lawyer"],"Chưa rõ")))
            links.append({"id":c["id"],"label":c["case_code"]})
        return "\n".join(lines),links
    return None
