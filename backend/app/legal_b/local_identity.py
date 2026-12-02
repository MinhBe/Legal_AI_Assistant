"""Stable local demo identities; human labels are not authorization."""
from typing import Literal
import re
LAWYER_NAMES={"A":"Trần Văn Phượng","B":"Lý Văn Sắc","C":"Phan Huyền Mây"}
LawyerCode=Literal["A","B","C"]

def lawyer_label(code):
    return LAWYER_NAMES[code]

def route_question(message,selected=None):
    """Customer command carries intent only, never an internal assignee."""
    if selected is not None:
        raise ValueError("Khách hàng không chọn luật sư nội bộ.")
    question=message.strip()
    match=re.search(r"(?:^|\s)/luatsu(?=\s|$)",question,re.I)
    if match:
        if re.search(r"(?:^|\s)/luatsu(?=\s|$)",question[match.end():],re.I):
            raise ValueError("Chỉ dùng một lệnh /luatsu.")
        suffix=question[match.end():].strip()
        prefix=question[:match.start()].strip()
        if prefix and suffix:
            raise ValueError("Dùng /luatsu ở đầu hoặc cuối câu hỏi; không chọn tên.")
        question=prefix or suffix
        if not question or question.upper() in {"A","B","C"} or question in LAWYER_NAMES.values():
            raise ValueError("Cần nhập câu hỏi, không chọn tên luật sư.")
        return question,"POOL"
    if not question:
        raise ValueError("Cần nhập câu hỏi.")
    return question,None
