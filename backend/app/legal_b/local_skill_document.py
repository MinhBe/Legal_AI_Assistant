"""Agent Skills SKILL.md format for LawVN's existing skill registry.

Only UTF-8 standalone Markdown is supported. YAML is data, never executable.
The original bytes round-trip through PostgreSQL JSONB as a UTF-8 string.
Metadata declares requirements; it does not authorize any tools.
"""
from __future__ import annotations

import hashlib
import re
from copy import deepcopy
import yaml

from app.legal_b import local_audit as au

MAX_BYTES=65536
MAX_FRONTMATTER=8192
MAX_AGENT_BYTES=98304
FORMAT="AGENT_SKILL_MD"
FIELDS={"name","description","license","compatibility","metadata","allowed-tools"}
CATEGORIES={"general","research","writing","analysis","review"}
SLUG=re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
FRONTMATTER=re.compile(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|\Z)",re.M|re.S)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate/non-string mapping keys, including nested mappings."""
    def construct_mapping(self,node,deep=False):
        mapping={}
        for k,v in node.value:
            key=self.construct_object(k,deep=deep)
            if not isinstance(key,str) or key in mapping:
                raise ValueError("YAML có khóa trùng hoặc không phải chuỗi")
            mapping[key]=self.construct_object(v,deep=deep)
        return mapping


def check_filename(filename):
    if (not isinstance(filename,str) or not 1<=len(filename)<=160
        or any(ch in filename for ch in ("/","\\",":","\x00"))
        or any(ord(ch)<32 or ord(ch)==127 for ch in filename)
        or not filename.lower().endswith(".md") or filename.startswith(".")):
        raise ValueError("Chỉ nhận tên file Markdown .md, không nhận đường dẫn")
    return filename


def parse_document(raw:bytes,filename="SKILL.md"):
    check_filename(filename)
    if not 0<len(raw)<=MAX_BYTES:
        raise ValueError("File SKILL.md phải có nội dung và không quá 64 KiB")
    try:
        original=raw.decode("utf-8",errors="strict")
    except UnicodeDecodeError:
        raise ValueError("File phải dùng UTF-8") from None
    if "\x00" in original or any(ord(c)<32 and c not in "\r\n\t" for c in original):
        raise ValueError("File có ký tự điều khiển không hợp lệ")
    # Known credentials are rejected, not persisted as source or transmitted.
    # This is a narrow detector, not a comprehensive secret/PII scanner.
    for hit in au.SECRET_TEXT.finditer(original):
        # Permit only the literal documentation placeholder used by qpdf.
        if (hit.group(0)=="password=mypassword"
            and original[max(0,hit.start()-7):hit.start()]=="qpdf --"
            and original[hit.end():hit.end()+10]==" --decrypt"):
            continue
        raise ValueError("File có chuỗi giống thông tin xác thực; hãy loại bỏ trước khi tải lên")
    text=original.removeprefix("\ufeff")
    m=FRONTMATTER.match(text)
    if not m:
        raise ValueError("Thiếu YAML frontmatter: bắt đầu và kết thúc bằng ---")
    head=m.group(1)
    if len(head.encode("utf-8"))>MAX_FRONTMATTER:
        raise ValueError("YAML frontmatter quá 8 KiB")
    try:
        # Bound complexity before constructing Python objects. No references,
        # explicit tags, anchors or multiple documents in the metadata.
        count=0
        depth=0
        for event in yaml.parse(head,Loader=UniqueLoader):
            count+=1
            if count>512 or getattr(event,"anchor",None) or getattr(event,"tag",None):
                raise ValueError("YAML không hỗ trợ anchor, alias, tag hoặc cấu trúc quá phức tạp")
            if isinstance(event,(yaml.MappingStartEvent,yaml.SequenceStartEvent)):
                depth+=1
            if isinstance(event,(yaml.MappingEndEvent,yaml.SequenceEndEvent)):
                depth-=1
            if depth>8:
                raise ValueError("YAML lồng quá sâu")
        fm=yaml.load(head,Loader=UniqueLoader)
    except (yaml.YAMLError,RecursionError):
        # Never return the source line or credential in parser exceptions.
        raise ValueError("YAML frontmatter không hợp lệ") from None
    if not isinstance(fm,dict):
        raise ValueError("YAML frontmatter phải là mapping")
    name=fm.get("name")
    desc=fm.get("description")
    if not isinstance(name,str) or len(name)>64 or not SLUG.fullmatch(name):
        raise ValueError("name phải dài 1-64 ký tự, a-z, 0-9 và dấu gạch ngang đơn")
    if not isinstance(desc,str) or not desc.strip() or len(desc)>1024:
        raise ValueError("description phải là chuỗi không rỗng, tối đa 1024 ký tự")
    for k,limit in (("license",1024),("compatibility",500),("allowed-tools",4096)):
        if k in fm and (not isinstance(fm[k],str) or not fm[k].strip() or len(fm[k])>limit):
            raise ValueError(f"{k} phải là chuỗi không rỗng, tối đa {limit} ký tự")
    metadata=fm.get("metadata",{})
    if not isinstance(metadata,dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in metadata.items()):
        raise ValueError("metadata phải là map string -> string (đặt version trong dấu nháy)")
    def check_keys(node):
        if isinstance(node,dict):
            for k,v in node.items():
                normalized=re.sub(r"[- ]","_",str(k).lower())
                if normalized in au.SECRET_FIELDS or normalized.startswith(("dahl_token_","api_key_")):
                    raise ValueError("Không lưu trường thông tin xác thực trong YAML")
                check_keys(v)
        elif isinstance(node,list):
            for v in node:check_keys(v)
    check_keys(fm)
    # Extensions are retained in the original bytes but never interpreted.
    # Avoid leaking unknown complex/typed values into runtime/API.
    warnings=[]
    unknown=sorted(set(fm)-FIELDS)
    if unknown:warnings.append("Trường mở rộng được giữ trong file gốc, không thực thi: "+", ".join(unknown))
    if fm.get("allowed-tools"):warnings.append("allowed-tools chỉ là khai báo; LawVN không cấp quyền tool từ file.")
    if fm.get("compatibility"):warnings.append("Yêu cầu môi trường chưa được tự động xác minh.")
    body=text[m.end():]
    if not body.strip():
        raise ValueError("Thiếu nội dung hướng dẫn Markdown sau frontmatter")
    if re.search(r"(?:scripts|references|assets)/",body):
        warnings.append("Có tham chiếu tài nguyên đi kèm; hiện chỉ nhập SKILL.md, chưa có các file đó.")
    if len(body.splitlines())>500:
        warnings.append("Hơn 500 dòng; nên tách tài nguyên chi tiết khi hỗ trợ skill package.")
    runtime=au.safe(body.strip())
    if runtime!=body.strip():
        warnings.append("Nội dung dùng khi thực thi đã được lọc nhạy cảm; file gốc được giữ riêng.")
    if not runtime.strip():
        raise ValueError("Không còn nội dung có thể dùng sau khi lọc")
    frontmatter={k:deepcopy(fm[k]) for k in FIELDS if k in fm}
    title=metadata.get("lawvn-title",name)
    if not title.strip() or len(title)>80:title=name
    return {
        "format":FORMAT,"filename":filename,"skill_file_text":original,
        "file_sha256":sha(raw),"bytes":len(raw),"frontmatter":frontmatter,
        "warnings":warnings,"runtime_sha256":sha(runtime.encode("utf-8")),
        "runtime_content":runtime,"display_name":au.safe(title.strip()),
        "source_kind":"UPLOADED_MD","tools_granted":False,
        "resources_available":False,"validation":"FORMAT_VALID",
    }


def slug_for(sid):
    return ("lawvn-"+re.sub(r"[^a-z0-9]+","-",sid.lower()).strip("-"))[:64].rstrip("-")


def generated_document(s):
    """Convert legacy/learning rows into a portable document without changing grants."""
    name=(s.get("document") or {}).get("frontmatter",{}).get("name") or slug_for(s["id"])
    body=s["content"]
    frontmatter={
        "name":name,
        "description":s["name"]+". "+body[:600],
        "metadata":{"lawvn-title":s["name"],"lawvn-category":s["domain"],
                    "version":str(s.get("revision",1))},
    }
    original="---\n"+yaml.safe_dump(frontmatter,allow_unicode=True,sort_keys=False,width=1000)+"---\n\n"+body+"\n"
    # Legacy content was already filtered and may contain harmless placeholder
    # markers; generation preserves the existing runtime instructions exactly.
    return {"format":FORMAT,"filename":"SKILL.md","skill_file_text":original,
            "file_sha256":sha(original.encode("utf-8")),"bytes":len(original.encode("utf-8")),
            "frontmatter":frontmatter,"warnings":[],"runtime_sha256":sha(body.encode("utf-8")),
            "source_kind":"GENERATED_MD","tools_granted":False,
            "resources_available":False,"validation":"GENERATED_FROM_REGISTRY"}


def public_document(doc):
    return {k:deepcopy(v) for k,v in doc.items() if k not in {"skill_file_text","runtime_content","display_name"}}


def public_skill(s):
    # Existing registry retains the body for viewing/assignment. Original
    # files are read on demand via authenticated versioned endpoint.
    out={k:deepcopy(v) for k,v in s.items() if k not in {"document","version_history"}}
    out["document"]=public_document(s.get("document") or generated_document(s))
    out["version_history"]=[
        {**{k:deepcopy(v) for k,v in old.items() if k not in {"document","version_history","content"}},
         "document":public_document(old.get("document") or generated_document(old))}
        for old in s.get("version_history",[])
    ]
    return out
