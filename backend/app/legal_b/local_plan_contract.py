"""Bounded explicit-assignment contract for numbered LawVN workers.

This is not a general natural-language parser. It detects common Vietnamese
explicit Agent instructions and validates the planner against them; ambiguous
instructions remain visible for lawyer confirmation. No external tool access.
"""
import re

ASSIGNMENT = re.compile(
    r"\bagent\s*\d+(?:\s*(?:và|,|&|\+)\s*(?:agent\s*)?\d+)*\s+"
    r"(?:tra cứu|tìm kiếm|tìm|tổng hợp|hậu kiểm|kiểm tra|đối chiếu|soạn|phân tích|thực thi|rà soát)\b",
    re.I,
)
NUMBERS = re.compile(r"\d+")
VERB = re.compile(r"(tra cứu|tìm kiếm|tìm|tổng hợp|hậu kiểm|kiểm tra|đối chiếu|soạn|phân tích|thực thi|rà soát)\b", re.I)


def requirements(text):
    rows = []
    personal_seen = False
    for match in ASSIGNMENT.finditer(text):
        verb = VERB.search(match.group())
        if not verb:
            continue
        # Stop at clause punctuation, not at commas in a roster list.
        tail = text[match.end():]
        tail = re.split(r"[,;\n]|\.\s", tail, maxsplit=1)[0]
        phrase = (match.group() + tail).strip()
        numbers = list(dict.fromkeys(int(n) for n in NUMBERS.findall(match.group()[:verb.start()])))
        v = verb.group().lower()
        op = "search" if v in {"tra cứu", "tìm kiếm", "tìm"} else (
            "review" if v in {"hậu kiểm", "kiểm tra", "rà soát", "đối chiếu"} else
            "synthesize" if v == "tổng hợp" else "task")
        scope = "lawyer" if re.search(r"\bcho tôi\b|\bcá nhân\b|\briêng tôi\b", phrase, re.I) else "case"
        if re.search(r"\b(?:gửi|trả|chuyển tiếp)\s+(?:cho\s+)?khách\b", phrase, re.I):
            op = "customer_reply"
            scope = "case"
        if op == "review" and personal_seen and scope == "case":
            # A generic review following both audiences is conservatively
            # split; no sharing of private results into customer work.
            scope = "both"
        personal_seen |= scope == "lawyer"
        source = "none"
        if op == "search":
            source = "official_web" if re.search(r"chính phủ|chính thống|chính thức|công báo", phrase, re.I) and scope == "case" else "external_web" if scope == "lawyer" else "any"
        rows.append({"id": "R" + str(len(rows)+1), "text": phrase, "numbers": numbers,
                     "operation": op, "scope": scope, "source": source})
    return rows


def validate_requirements(reqs, tasks, candidates):
    if not reqs:
        return
    ids = {r["id"] for r in reqs}
    number_to_agent = {}
    for a in candidates:
        # Existing registry ID is stable across display-name changes.
        m = re.fullmatch(r"agent-(\d+)", a["id"])
        if m:
            number_to_agent[int(m.group(1))] = a["id"]
        else:
            m = re.fullmatch(r"Agent\s*(\d+)", a["name"], re.I)
            if m:
                number_to_agent.setdefault(int(m.group(1)), a["id"])
    for t in tasks:
        if set(t.covers) - ids:
            raise ValueError("Unknown explicit requirement reference")
    last = {}
    for r in reqs:
        if any(n not in number_to_agent for n in r["numbers"]):
            raise ValueError("Agent được chỉ định không có quyền hoặc chưa sẵn sàng: " + r["text"])
        expected = {number_to_agent[n] for n in r["numbers"]}
        rows = [t for t in tasks if r["id"] in t.covers]
        scopes = ["case", "lawyer"] if r["scope"] == "both" else [r["scope"]]
        if not rows or any(t.scope not in scopes or t.operation != r["operation"] for t in rows):
            raise ValueError("Sai hoặc thiếu nhiệm vụ: " + r["text"])
        for scope in scopes:
            ss = [t for t in rows if t.scope == scope]
            if {t.agent_id for t in ss} != expected:
                raise ValueError("Không đúng Agent đã chỉ định: " + r["text"])
            if r["source"] not in {"none", "any"} and any(t.source != r["source"] for t in ss):
                raise ValueError("Sai nguồn tra cứu: " + r["text"])
            if r["source"] == "any" and any(t.source == "none" for t in ss):
                raise ValueError("Thiếu nhu cầu tra cứu: " + r["text"])
            if r["operation"] in {"synthesize", "review", "customer_reply"} and min(t.wave for t in ss) <= last.get(scope, 0):
                raise ValueError("Sai thứ tự phụ thuộc: " + r["text"])
            last[scope] = max(last.get(scope, 0), *(t.wave for t in ss))


def is_work_request(text):
    return bool(requirements(text) or re.search(
        r"\b(?:giao việc|phân công|lập kế hoạch|xử lý hồ sơ|điều chỉnh kế hoạch|làm lại kế hoạch|"
        r"tra cứu|soạn thảo|hậu kiểm|tổng hợp|tìm thông tin|kiểm tra chéo)\b", text, re.I))
