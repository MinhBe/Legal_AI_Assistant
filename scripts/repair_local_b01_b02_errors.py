"""Repair local B01/B02 diagnostics, preserving case history and credentials."""
from pathlib import Path
import ast,json,hashlib,datetime,shutil
root=Path(r"E:\LawVN-Lab")
repo=root/"source"/"lawvn-integrated"
base=repo/"backend"/"app"/"legal_b"
backup=root/"backups"/("b01-b02-errors-"+datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True,exist_ok=False)
paths=["local_dahl.py","local_case_desk.py","local_v55_workforce.js","local_v55_case_desk.js"]
for f in paths:shutil.copy2(base/f,backup/f)
audit_path=root/"artifacts"/"dahl-key-audit"/"audit-20261130T165646Z.json"
audit=json.loads(audit_path.read_text(encoding="utf-8"))
bad=[r for r in audit["rows"] if r["http"]==402]
assert {r["fingerprint"] for r in bad}=={"82476f7b9b98","d38fcd0a4cd0"}
deny=root/"services"/"local-p0-b01"/"dahl-disabled.json"
if deny.exists():
    shutil.copy2(deny,backup/deny.name)
    policy=json.loads(deny.read_text(encoding="utf-8"))
else:policy={"version":1,"disabled":[]}
entries={r["fingerprint"]:r for r in policy["disabled"]}
for r in bad:
    entries[r["fingerprint"]]={"fingerprint":r["fingerprint"],"http":402,"reason":"PAYMENT_REQUIRED",
      "source":r["source"],"audit_timestamp_utc":audit["timestamp_utc"]}
policy["disabled"]=list(entries.values())
policy["source_audit"]=audit_path.name
changes={}
def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError("Unexpected source seam: "+a[:150])
    return s.replace(a,b,1)
s=(base/"local_dahl.py").read_text(encoding="utf-8")
s=one(s,"import threading\n","import threading\nimport hashlib\nimport json\n")
s=one(s,"class DahlUnavailable(ValueError):\n    pass",'''class DahlUnavailable(ValueError):
    def __init__(self,message,*,code="DAHL_UNAVAILABLE",http_status=None,model=None,elapsed_ms=None,unknown=False):
        super().__init__(message)
        self.details={"provider":"Dahl","code":code,"http_status":http_status,"model":model,
          "elapsed_ms":elapsed_ms,"message":message,"outcome_unknown":unknown,
          "retry":"MANUAL_AFTER_RESOLUTION","automatic_retry":False,"fallback":False}

def _disabled_fingerprints():
    # Explicit, local credential revocation policy. No automatic credential
    # switch or retry after an upstream quota/payment/rate-limit response.
    p=Path(r"E:\\LawVN-Lab\\services\\local-p0-b01\\dahl-disabled.json")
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
''')
a=s.index("def info():");b=s.index("\ndef validate_model(",a)
s=s[:a]+'''def info():
    problem=None
    try:
        total=len(_configured_keys())
        n=len(_active_keys())
    except (OSError,UnicodeError,DahlUnavailable):
        total=None;n=0;problem="DAHL_KEY_POLICY"
    return {"provider":"Dahl","configured":n>0,"key_count":n,"configured_total":total,
            "disabled_count":None if total is None else total-n,"health":"CONFIGURED_NOT_INFERENCE_VERIFIED" if n else "BLOCKED",
            "problem":problem,"models":list(MODELS),"default":DEFAULT,"fallback":False,
            "one_request_per_action":True,"synthetic_only":True,
            "cooldown_s":max(0,round(_COOLDOWN-time.monotonic()))}

'''+s[b:]
s=one(s,"        keys=_configured_keys()\n        if not keys:raise DahlUnavailable(\"Dahl chưa có key trong cấu hình local.\")",
        '        keys=_active_keys()\n        if not keys:raise DahlUnavailable("Không có key Dahl được bật. Kiểm tra cấu hình.",code="DAHL_NO_ACTIVE_KEY")')
s=one(s,'raise DahlUnavailable("Dahl HTTP "+str(r.status_code)+"; không tự retry hoặc fallback.")','raise _http_failure(r.status_code,model,round((time.perf_counter()-t)*1000,2))')
s=one(s,'raise DahlUnavailable("Dahl không trả nội dung sử dụng được.")',
        'raise DahlUnavailable("Dahl trả HTTP 200 nhưng chưa có nội dung cuối. Kiểm tra finish_reason và giới hạn token.",code="DAHL_EMPTY_CONTENT",http_status=r.status_code,model=model,elapsed_ms=round((time.perf_counter()-t)*1000,2))')
s=one(s,'raise DahlUnavailable("Dahl chưa trả kết quả cuối.")','raise DahlUnavailable("Dahl chưa trả kết quả cuối.",code="DAHL_EMPTY_CONTENT",http_status=r.status_code,model=model,elapsed_ms=round((time.perf_counter()-t)*1000,2))')
s=one(s,'''    except (httpx.HTTPError,ValueError,KeyError,IndexError,TypeError):
        raise DahlUnavailable("Dahl không khả dụng hoặc response không đúng contract; không retry.") from None''',
'''    except httpx.HTTPError:
        raise DahlUnavailable("Không nhận được kết quả xác định từ Dahl. Kiểm tra mạng/timeout; không tự gửi lại.",code="DAHL_TRANSPORT_UNKNOWN",model=model,elapsed_ms=round((time.perf_counter()-t)*1000,2),unknown=True) from None
    except (ValueError,KeyError,IndexError,TypeError):
        raise DahlUnavailable("Dahl trả response không đúng cấu trúc yêu cầu.",code="DAHL_INVALID_RESPONSE",model=model,elapsed_ms=round((time.perf_counter()-t)*1000,2)) from None''')
changes["local_dahl.py"]=s
s=(base/"local_case_desk.py").read_text(encoding="utf-8")
s=one(s,'        l.save()\n    def emit(self,c,e):','''        # Preserve original terminal results, repair only steps never started.
        for c in self.cases.values():
            for r in c["history"]+([c["run"]] if c.get("run") else []):
                if r["status"] not in {"FAILED","UNKNOWN","CANCELLED","REJECTED"}:continue
                changed=self.skip_pending(r)
                if changed:self.custom(c,"lawvn.status.reconciled",{"target_run_id":r["id"],"skipped_steps":changed})
        l.save()
    @staticmethod
    def skip_pending(r):
        changed=[]
        for step in r["steps"]:
            if step["status"]=="QUEUED" and step.get("attempt",0)==0:
                step["status"]="SKIPPED"
                step["reason"]="Bước trước thất bại hoặc lượt chạy đã dừng; chưa gọi mô hình."
                changed.append(step["stage"])
            elif step["status"]=="RUNNING" and r["status"] in {"UNKNOWN","CANCELLED"}:
                step["status"]="UNKNOWN" if r["status"]=="UNKNOWN" else "CANCELLED"
                step["reason"]="Lượt chạy đã dừng; không phát hành kết quả."
                changed.append(step["stage"])
        return changed
    def emit(self,c,e):''')
s=one(s,'n+=sum(1 for x in r["steps"] if r.get("mode","dahl")=="dahl" and x["agent"]==aid and x["status"]!="QUEUED")','n+=sum(x.get("attempt",0) for x in r["steps"] if r.get("mode","dahl")=="dahl" and x["agent"]==aid)')
s=one(s,'r["status"]="CANCELLED";r["error"]="Assignment revoked or epoch changed"','r["status"]="CANCELLED";r["error"]="Assignment revoked or epoch changed"\n                self.skip_pending(r)')
s=one(s,'        receipt=None;error=None','        receipt=None;error=None;diagnostic=None')
s=one(s,'''        except Exception as e:
            error=str(e)[:180] if isinstance(e,(dahl.DahlUnavailable,ValueError)) else "Provider outcome unknown"''',
'''        except Exception as e:
            if isinstance(e,dahl.DahlUnavailable):
                diagnostic=deepcopy(e.details);error=str(e)
            elif isinstance(e,ValueError):
                error="Kết quả model chưa hoàn chỉnh."
                diagnostic={"provider":"Dahl","code":"DAHL_INCOMPLETE","model":model,"http_status":None,"message":error,"outcome_unknown":False,"automatic_retry":False,"fallback":False}
            else:
                error="Chưa xác định được kết quả thực thi."
                diagnostic={"provider":"Dahl","code":"EXECUTION_UNKNOWN","model":model,"http_status":None,"message":error,"outcome_unknown":True,"automatic_retry":False,"fallback":False}''')
s=one(s,'''                r["status"]="UNKNOWN" if "unknown" in step["error"].lower() or "không khả dụng" in step["error"].lower() else "FAILED";r["error"]=step["error"]
                self.emit(c,dict(type="RUN_ERROR",message=r["error"],code="PROVIDER_ERROR"))''',
'''                r["status"]="UNKNOWN" if (diagnostic or {}).get("outcome_unknown") else "FAILED";r["error"]=step["error"]
                step["diagnostic"]=diagnostic
                r["diagnostic"]=diagnostic
                self.skip_pending(r)
                self.emit(c,dict(type="RUN_ERROR",message=r["error"],code=(diagnostic or {}).get("code","PROVIDER_ERROR")))
                self.custom(c,"lawvn.run.stopped",{"stage":step["stage"],"skipped_steps":[x["stage"] for x in r["steps"] if x["status"]=="SKIPPED"],"diagnostic":diagnostic})''')
s=one(s,'        if st in {"FAILED","UNKNOWN","CANCELLED","REJECTED"}:return ["Kiểm tra lỗi và phân công lại trước khi tạo lượt mới."]',
'''        if st in {"FAILED","UNKNOWN","CANCELLED","REJECTED"}:
            if r.get("diagnostic",{}).get("http_status")==402 or "HTTP 402" in r.get("error",""):
                return ["Kiểm tra quota hoặc thanh toán Dahl. Không cần phân công lại Agent nếu quyền phân công vẫn hợp lệ.","Sau khi khắc phục, chủ động tạo lượt mới; lượt cũ không tự chạy lại."]
            return ["Kiểm tra chi tiết lỗi. Chỉ tạo lượt mới sau khi nguyên nhân đã được xử lý."]'''.replace('r.get("diagnostic",{}).get','(r.get("diagnostic") or {}).get'))
changes["local_case_desk.py"]=s
s=(base/"local_v55_workforce.js").read_text(encoding="utf-8")
for a,b in {
"Agent ?a d?ng":"Agent đa dụng",
"Nh?n s? c?a t?i":"Nhân sự của tôi",
"Admin ch?a c?p Agent cho b?n.":"Admin chưa cấp Agent cho bạn.",
"M? h?ng ??i h? s?":"Mở hàng đợi hồ sơ",
"?i?u ph?i h? s?":"Điều phối hồ sơ",
"M? B02 ? H? s? & ?i?u ph?i":"Mở B02 — Hồ sơ & điều phối"
}.items():s=one(s,a,b)
s=one(s,"wfTag(data.provider.configured?'Dahl · đã cấu hình':'Dahl · chưa có key')","wfTag(data.provider.configured?'Dahl · '+data.provider.key_count+' key được bật':'Dahl · cấu hình bị chặn')")
s=one(s," c.append(wfEl('p','Pool key lưu ở server."," if(data.provider.disabled_count!=null)c.append(wfEl('p','Tổng cấu hình: '+data.provider.configured_total+' · Đã vô hiệu hóa: '+data.provider.disabled_count+' · Chưa xác nhận inference hoàn chỉnh cho toàn bộ key.','role-muted'));\n c.append(wfEl('p','Pool key lưu ở server.")
changes["local_v55_workforce.js"]=s
s=(base/"local_v55_case_desk.js").read_text(encoding="utf-8")
s=one(s,"const deskLabel=x=>deskStates[x]||x;","const deskLabel=x=>deskStates[x]||x;\nconst deskStepLabel=x=>({QUEUED:'Chờ chạy',RUNNING:'Đang chạy',COMPLETED:'Hoàn thành',FAILED:'Thất bại',SKIPPED:'Bỏ qua — chưa chạy',CANCELLED:'Đã hủy',UNKNOWN:'Chưa rõ kết quả'}[x]||x);")
s=s.replace("wfTag(step.status)","wfTag(deskStepLabel(step.status))")
s=one(s,"   if(step.status==='QUEUED')continue;","   if(step.status==='QUEUED'||step.status==='SKIPPED')continue;") if "   if(step.status==='QUEUED')continue;" in s else one(s,"  if(step.status==='QUEUED')continue;","  if(step.status==='QUEUED'||step.status==='SKIPPED')continue;")
s=one(s,"  if(step.error)card.append(wfEl('p',step.error,'notice'));","""  if(step.error){
   const detail=step.diagnostic||r.diagnostic;
   const payment=detail?.http_status===402||step.error.includes('HTTP 402');
   card.append(wfEl('p',payment?'Dahl HTTP 402 — quota hoặc thanh toán chưa đáp ứng.':step.error,'notice'));
   card.append(wfEl('p','Lỗi tại '+deskStages[step.stage]+' · '+deskName(step.agent)+' · Lần thử '+step.attempt+'. Các bước phụ thuộc chưa được thực hiện.','role-muted'));
   card.append(wfDetails('Chi tiết kỹ thuật',{run_id:r.id,assignment_id:step.id,stage:step.stage,agent:step.agent,attempt:step.attempt,provider:'Dahl',model:r.profiles?.[step.agent]||null,http_status:detail?.http_status??(payment?402:null),code:detail?.code||(payment?'DAHL_PAYMENT_REQUIRED':'HISTORICAL_ERROR'),elapsed_ms:detail?.elapsed_ms??null,original_error:step.error,automatic_retry:false,fallback:false}));
  }""")
s=one(s," if(r.error)host.append(wfEl('p',r.error,'notice'));"," if(r.error&&!r.steps.some(step=>step.error))host.append(wfEl('p',r.error,'notice'));")
changes["local_v55_case_desk.js"]=s
for f,s in changes.items():
    if f.endswith(".py"):ast.parse(s)
# All source replacements validated before writing.
tmp=deny.with_suffix(".tmp")
tmp.write_text(json.dumps(policy,ensure_ascii=False,indent=2),encoding="utf-8")
tmp.replace(deny)
for f,s in changes.items():
    p=base/f; p.write_text(s,encoding="utf-8")
print("PATCH_OK",list(changes),"DISABLED",len(policy["disabled"]),"BACKUP",str(backup))
