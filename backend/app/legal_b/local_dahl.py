"""Bounded Dahl adapter for explicitly synthetic local workforce demos.

The existing LawVN cloud router is intentionally not used here: its fallback/
hedging behavior is not wanted for this one-call demo. No credentials in UI,
logs, receipts, or repo. Reuses the configured Dahl endpoint/model identifiers.
"""
from __future__ import annotations
import os
import re
import time
import threading
import hashlib
import json
from pathlib import Path
from uuid import uuid4
import httpx
from app.gateway.pii import mask
from app.legal_b.local_audit import observe_dahl
from app.legal_b.local_usage import provider_usage,prompt_fingerprint

from app.legal_b.local_model_catalog import DAHL_BASE, DAHL_MODELS, UNICORN_PROFILE, ModelId

BASE = DAHL_BASE
UNICORN = UNICORN_PROFILE
_KAGGLE = Path(r"E:\LawVN-Lab\source\lawvn-integrated\data\demo\kaggle")
DEFAULT = DAHL_MODELS[ModelId.GLM]
MODELS = (DEFAULT, DAHL_MODELS[ModelId.MINIMAX], UNICORN, DAHL_MODELS[ModelId.DEEPSEEK])
_LOCK = threading.Lock()
_CURSOR = 0
_COOLDOWN = 0.0

class DahlUnavailable(ValueError):
    def __init__(self,message,*,code="DAHL_UNAVAILABLE",http_status=None,model=None,elapsed_ms=None,unknown=False):
        super().__init__(message)
        self.details={"provider":"Dahl","code":code,"http_status":http_status,"model":model,
          "elapsed_ms":elapsed_ms,"message":message,"outcome_unknown":unknown,
          "retry":"MANUAL_AFTER_RESOLUTION","automatic_retry":False,"fallback":False}

def _disabled_fingerprints():
    # Explicit, local credential revocation policy. No automatic credential
    # switch or retry after an upstream quota/payment/rate-limit response.
    p=Path(r"E:\LawVN-Lab\services\local-p0-b01\dahl-disabled.json")
    try:
        doc=json.loads(p.read_text(encoding="utf-8"))
        rows=doc["disabled"]
        if doc["version"]!=1 or not isinstance(rows,list):raise ValueError("schema")
        ids={x["fingerprint"] for x in rows}
        if not all(isinstance(v,str) and re.fullmatch(r"[a-f0-9]{12}",v) for v in ids):
            raise ValueError("fingerprint")
        return ids
    except (OSError,ValueError,KeyError,TypeError):
        raise DahlUnavailable("Không đọc được chính sách key Dahl; đã chặn lời gọi.",code="DAHL_KEY_POLICY") from None

def _fingerprint(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]

def _active_keys():
    blocked=_disabled_fingerprints()
    return [k for k in _configured_keys() if _fingerprint(k) not in blocked]

def _http_failure(status,model,elapsed_ms):
    code,message={
      402:("DAHL_PAYMENT_REQUIRED","Dahl HTTP 402: yêu cầu thanh toán hoặc quota/tín dụng không đủ. Kiểm tra tài khoản Dahl trước khi chạy lại."),
      401:("DAHL_UNAUTHORIZED","Dahl HTTP 401: thông tin xác thực không hợp lệ."),
      403:("DAHL_FORBIDDEN","Dahl HTTP 403: tài khoản hoặc model không được cấp quyền."),
      429:("DAHL_RATE_LIMITED","Dahl HTTP 429: bị giới hạn lượt gọi. Dừng và chờ theo giới hạn nhà cung cấp."),
      400:("DAHL_BAD_REQUEST","Dahl HTTP 400: model hoặc định dạng request không hợp lệ."),
      404:("DAHL_NOT_FOUND","Dahl HTTP 404: không tìm thấy endpoint hoặc model."),
      422:("DAHL_BAD_REQUEST","Dahl HTTP 422: request không đạt yêu cầu.")
    }.get(status,("DAHL_HTTP_ERROR","Dahl trả HTTP "+str(status)+". Kiểm tra tình trạng nhà cung cấp."))
    return DahlUnavailable(message,code=code,http_status=status,model=model,elapsed_ms=elapsed_ms,unknown=status>=500)


def _configured_keys():
    env = {k.upper():v.strip() for k,v in os.environ.items() if k.upper().startswith("DAHL_")}
    out = []
    def add(s):
        s = s.strip().strip("\"'")
        if s and not s.startswith("#") and len(s) >= 12 and not any(c.isspace() for c in s):
            out.append(s)
    for k,v in env.items():
        if k in {"DAHL_API_KEY","DAHL_TOKEN"} or re.fullmatch(r"DAHL_TOKEN_\d+", k):
            add(v)
    for line in env.get("DAHL_TOKENS","").replace(",","\n").splitlines():
        add(line.split("=",1)[-1])
    original = Path.home()/"Documents"/"RAG"/"RAG"
    for p in (original/".env",Path(os.environ.get("LAWVN_LAB_DB_ENV","")).parent/".env"):
        if not p.is_file(): continue
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            m=re.match(r"^\s*(?:export\s+)?(DAHL_API_KEY|DAHL_TOKEN_\d+)\s*=\s*(.+?)\s*$",line,re.I)
            if m:add(m.group(2))
    for directory in (original/"keys",Path(r"E:\LawVN-Lab\keys"),Path(os.environ.get("LAWVN_LAB_DB_ENV","")).parent/"keys"):
        if not directory.is_dir():continue
        for p in sorted(directory.glob("dahl*.keys")):
            if not p.is_file():continue
            for line in p.read_text(encoding="utf-8-sig").splitlines():
                line=line.strip()
                if not line or line.startswith("#"):continue
                m=re.match(r"^(?:export\s+)?[A-Za-z_][A-Za-z0-9_.-]*\s*[=:]\s*(.+)$",line)
                add(m.group(1) if m else line)
    return list(dict.fromkeys(out))

def info():
    problem=None
    try:
        total=len(_configured_keys())
        n=len(_active_keys())
    except (OSError,UnicodeError,DahlUnavailable):
        total=None;n=0;problem="DAHL_KEY_POLICY"
    return {"provider":"Dahl","configured":n>0,"key_count":n,"configured_total":total,
            "disabled_count":None if total is None else total-n,"health":"CONFIGURED_NOT_INFERENCE_VERIFIED" if n else "BLOCKED",
            "problem":problem,"models":list(MODELS),"default":DEFAULT,"fallback":False,
            "one_request_per_action":True,"case_text_only":True,"reasoning_effort":"low","max_completion_tokens":8192,"timeout_s":180,
            "cooldown_s":max(0,round(_COOLDOWN-time.monotonic()))}


def _unicorn_route():
    """URL/model đọc từ endpoint.env (do scripts/demo/use_unicorn.ps1 ghi), khoá từ biến môi trường
    hoặc file khoá local; không log khoá. URL tunnel đổi mỗi lần bật kernel nên đọc lại mỗi lần gọi."""
    try:
        conf=dict(l.split("=",1) for l in (_KAGGLE/"endpoint.env").read_text(encoding="utf-8").splitlines() if "=" in l)
        key=os.environ.get("LAWVN_UNICORN_KEY") or (_KAGGLE/"keyds"/"lawvn_unicorn.key").read_text(encoding="utf-8").strip()
        url=conf["DEMO_PRIMARY_LLM_URL"].rstrip("/")
        return (url if url.endswith("/v1") else url+"/v1"),conf.get("DEMO_PRIMARY_LLM_MODEL","unicorn-r3"),key
    except (OSError,KeyError,ValueError):
        raise DahlUnavailable("Chưa có endpoint Unicorn trên Kaggle; bật kernel rồi chạy scripts/demo/use_unicorn.ps1.",
                              code="UNICORN_NOT_CONFIGURED",model=UNICORN) from None


def validate_model(model):
    if model not in MODELS:
        raise DahlUnavailable("Dahl model outside configured allowlist")

@observe_dahl
def call_dahl(model, messages, *, json_mode=False, max_tokens=768, tools=None, tool_choice=None, tool_routing=False):
    global _CURSOR,_COOLDOWN
    validate_model(model)
    base,wire_model=BASE,model
    if model==UNICORN:
        base,wire_model,key=_unicorn_route()
    else:
      with _LOCK:
        if time.monotonic()<_COOLDOWN:
            raise DahlUnavailable("Dahl đang nghỉ sau lỗi giới hạn lượt gọi; thử lại sau.")
        keys=_active_keys()
        if not keys:raise DahlUnavailable("Không có key Dahl được bật. Kiểm tra cấu hình.",code="DAHL_NO_ACTIVE_KEY")
        key=keys[_CURSOR % len(keys)]
        _CURSOR+=1
    # Never forward history, corpus, file contents or internal state other
    # than the caller's deliberately constructed synthetic messages.
    clean=[{"role":m["role"],"content":mask(str(m["content"])).text} for m in messages]
    body={"model":wire_model,"messages":clean,"temperature":0,"stream":False,
          "max_tokens":8192,"reasoning_effort":"low"}
    if tool_routing:
        body["max_tokens"]=min(8192,max(256,int(max_tokens)))
    if tools is not None:
        if json_mode or not tool_routing:raise ValueError("Invalid tool protocol")
        body["tools"]=tools
        body["tool_choice"]=tool_choice or "auto"
    elif json_mode:
        body["response_format"]={"type":"json_object"}
    profile=prompt_fingerprint(clean)
    t=time.perf_counter()
    try:
        with httpx.Client(trust_env=False, timeout=httpx.Timeout(180,connect=8)) as client:
            r=client.post(base+"/chat/completions",headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},json=body)
        if r.status_code==429:
            with _LOCK:_COOLDOWN=time.monotonic()+60
        if not 200<=r.status_code<300:
            raise _http_failure(r.status_code,model,round((time.perf_counter()-t)*1000,2))
        data=r.json()
        choice=data["choices"][0]
        msg=choice["message"]
        usage=data.get("usage") or {}
        def count(k):
            v=usage.get(k)
            return v if type(v) is int and v>=0 else None
        rt=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
        rt=rt if type(rt) is int and rt>=0 else None
        raw=msg.get("content")
        text=raw if isinstance(raw,str) else ""
        reasoning=msg.get("reasoning_content")
        # Never return reasoning as final answer. Unclosed thinking blocks
        # cannot be treated as a completed response.
        text=re.sub(r"<think>.*?</think>","",text,flags=re.S|re.I)
        text=re.sub(r"<think>.*$","",text,flags=re.S|re.I).strip()
        finish=choice.get("finish_reason")
        elapsed=round((time.perf_counter()-t)*1000,2)
        meta={"provider":"Dahl","model":model,"elapsed_ms":elapsed,"http_status":r.status_code,
              "finish_reason":finish,"requested_max_tokens":body["max_tokens"],"reasoning_effort":body["reasoning_effort"],
              "prompt_tokens":count("prompt_tokens"),"completion_tokens":count("completion_tokens"),
              "output_tokens":count("completion_tokens"),"reasoning_tokens":rt,"total_tokens":count("total_tokens"),
              "reasoning_present":bool(reasoning) or (isinstance(raw,str) and "<think>" in raw.lower()),
              "final_content_chars":len(text),"requests":1,
              "usage_report":provider_usage(usage),"prompt_profile":profile}
        native_calls=msg.get("tool_calls")
        if tools is not None and native_calls:
            if finish not in ("tool_calls","stop",None) or not isinstance(native_calls,list) or len(native_calls)>3:
                raise DahlUnavailable("Dahl trả tool call không hoàn chỉnh.",code="DAHL_INVALID_TOOL_CALL",http_status=r.status_code,model=model,elapsed_ms=elapsed)
            return {"id":uuid4().hex,**meta,"output":"","tool_calls":native_calls,
                    "ttft_ms":None,"provider_cost":None,"review_required":True,
                    "legal_authority":False,"at":time.time()}
        if not text or finish not in ("stop",None):
            code="DAHL_TOKEN_LIMIT" if finish=="length" else "DAHL_EMPTY_CONTENT" if not text else "DAHL_INCOMPLETE"
            message=("Dahl đã hết ngân sách sinh token trước khi hoàn thành câu trả lời." if finish=="length" else
                     "Dahl trả HTTP 200 nhưng không có văn bản cuối." if not text else "Dahl chưa hoàn thành câu trả lời.")
            e=DahlUnavailable(message,code=code,http_status=r.status_code,model=model,elapsed_ms=elapsed)
            e.details.update(meta)
            raise e
        return {"id":uuid4().hex,**meta,"output":text[:12000],"ttft_ms":None,"provider_cost":None,
                "review_required":True,"legal_authority":False,"at":time.time()}
    except DahlUnavailable as exc:
        exc.details.setdefault("prompt_profile",profile)
        raise
    except httpx.HTTPError:
        raise DahlUnavailable("Không nhận được kết quả xác định từ Dahl. Kiểm tra mạng/timeout; không tự gửi lại.",code="DAHL_TRANSPORT_UNKNOWN",model=model,elapsed_ms=round((time.perf_counter()-t)*1000,2),unknown=True) from None
    except (ValueError,KeyError,IndexError,TypeError):
        raise DahlUnavailable("Dahl trả response không đúng cấu trúc yêu cầu.",code="DAHL_INVALID_RESPONSE",model=model,elapsed_ms=round((time.perf_counter()-t)*1000,2)) from None

def infer_dahl(model,prompt):
    return call_dahl(model,[
        {"role":"system","content":"Bạn là bot kiểm thử trên dữ liệu hư cấu. Tóm tắt công việc ngắn, không tư vấn pháp luật, không tự tạo điều luật, không thực hiện tác động bên ngoài."},
        {"role":"user","content":prompt[:1800]}],max_tokens=768)
