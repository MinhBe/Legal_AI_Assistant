"""Cache meter v2: Dahl created_cache_tokens, coverage and isolated benchmark ledger."""
from pathlib import Path
import ast,shutil,time
root=Path("backend/app/legal_b")
backup=Path(r"E:\LawVN-Lab\backups")/("v55-cache-meter-before-"+time.strftime("%Y%m%d-%H%M%S"))
backup.mkdir(parents=True,exist_ok=False)
changes={}
def load(f):
    p=root/f;shutil.copy2(p,backup/f);return p.read_text(encoding="utf-8")
def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError("Unexpected seam "+a[:100]+" count="+str(s.count(a)))
    return s.replace(a,b,1)
s=load("local_usage.py")
a=s.index("def provider_usage(");b=s.index("def normalize(",a)
s=s[:a]+'''def provider_usage(usage):
    """Allowlisted numeric usage; retain distinct aliases to detect conflicts.
    Dahl GLM returns prompt_tokens_details.created_cache_tokens in live traffic.
    Responses-style usage has input_tokens_details instead.
    """
    if not isinstance(usage,dict):usage={}
    def sub(key):
        v=usage.get(key)
        return v if isinstance(v,dict) else {}
    p=sub("prompt_tokens_details");i=sub("input_tokens_details")
    c=sub("completion_tokens_details");o=sub("output_tokens_details")
    fields={k:number(usage.get(k)) for k in ("prompt_tokens","completion_tokens","total_tokens","input_tokens","output_tokens",
        "prompt_cache_hit_tokens","prompt_cache_miss_tokens","cache_read_input_tokens","cache_creation_input_tokens")}
    for k in ("cached_tokens","cache_write_tokens","created_cache_tokens"):
        fields[k]=number(p.get(k))
        fields["input_details_"+k]=number(i.get(k))
        fields["top_level_"+k]=number(usage.get(k))
    fields["reasoning_tokens"]=number(c.get("reasoning_tokens"))
    fields["output_details_reasoning_tokens"]=number(o.get("reasoning_tokens"))
    return {k:v for k,v in fields.items() if v is not None}

'''+s[b:]
s=one(s,'''    if inp is None:inp=number(raw.get("prompt_tokens"))
    if out is None:out=number(raw.get("completion_tokens"))''','''    if inp is None:inp=number(raw.get("prompt_tokens"))
    if inp is None:inp=number(raw.get("input_tokens"))
    if out is None:out=number(raw.get("completion_tokens"))
    if out is None:out=number(raw.get("output_tokens"))''')
s=one(s,'''    if reason is None:reason=number(raw.get("reasoning_tokens"))''','''    if reason is None:reason=number(raw.get("reasoning_tokens"))
    if reason is None:reason=number(raw.get("output_details_reasoning_tokens"))''')
s=one(s,'''    candidates=[number(raw.get(k)) for k in ("cached_tokens","prompt_cache_hit_tokens")]''','''    read_fields=("cached_tokens","prompt_cache_hit_tokens","input_details_cached_tokens","top_level_cached_tokens")
    candidates=[number(raw.get(k)) for k in read_fields]''')
s=one(s,'''    write=number(raw.get("cache_write_tokens"))
    if write is None:write=number(raw.get("cache_creation_input_tokens"))''','''    write_fields=("created_cache_tokens","cache_write_tokens","input_details_created_cache_tokens",
                  "input_details_cache_write_tokens","top_level_created_cache_tokens","top_level_cache_write_tokens",
                  "cache_creation_input_tokens")
    writes=[number(raw.get(k)) for k in write_fields]
    writes=[v for v in writes if v is not None]
    write=writes[0] if writes and len(set(writes))==1 else None
    if len(set(writes))>1:issues.append("CACHE_WRITE_CONFLICT")
    if write is not None and inp is not None and write>inp and any(number(raw.get(k)) is not None for k in write_fields[:-1]):
        issues.append("CACHE_WRITE_RANGE");write=None''')
s=one(s,'''        estimated_usd=est,actual_usd=None,price=rate,issues=issues,usage_report=raw)''','''        cache_read_fields=[k for k in read_fields if number(raw.get(k)) is not None],
        cache_write_fields=[k for k in write_fields if number(raw.get(k)) is not None],
        estimated_usd=est,actual_usd=None,price=rate,issues=issues,usage_report=raw)''')
s=one(s,'''        "cache_hits":sum(r["cache_read_tokens"]>0 for r in cache),
        "request_hit_rate":''','''        "cache_hits":sum(r["cache_read_tokens"]>0 for r in cache),
        "cache_no_reads":sum(r["cache_read_tokens"]==0 for r in cache),
        "cache_unknown":n-len(cache),
        "cache_read_coverage":len(cache)/n if n else None,
        "cache_write_measured":known["cache_write_tokens"],
        "cache_write_requests":sum(r["cache_write_tokens"] is not None and r["cache_write_tokens"]>0 for r in rows),
        "cache_write_coverage":known["cache_write_tokens"]/n if n else None,
        "request_hit_rate":''')
s=one(s,'''            cache=stats(db)
        return''','''            cache=stats(db)
            from app.legal_b.local_cache_benchmark import read_benchmarks
            benchmark=read_benchmarks(db,include_fields=who=="dev")
        return''')
s=one(s,'''                "pricing":[PRICE],"semantic":cache,"identity_mode"''','''                "pricing":[PRICE],"semantic":cache,"benchmark":benchmark,"identity_mode"''')
changes["local_usage.py"]=s

s=load("local_v55_usage.js")
s=one(s,'''  const prompt=mgCard('Prompt Cache',mgStats([['Cache read',usageN(s.cache_read_tokens),'layers'],['Cache write (reported)',usageN(s.cache_write_tokens),'file'],['Hit rate',usagePct(s.request_hit_rate),'bars']]),
    mgSub('Cache read ratio: '+usagePct(s.cache_read_ratio)+' · '+s.cache_measured+'/'+s.attempts+' lượt có dữ liệu cache'),
    mgSub('Cache write chưa có quy ước billing riêng. Prefix trùng không đồng nghĩa provider cache hit.'));''',
'''  const prompt=mgCard('Prompt Cache',mgStats([['Cache read',usageN(s.cache_read_tokens),'layers'],['Cache write',usageN(s.cache_write_tokens),'file'],['Hit rate',usagePct(s.request_hit_rate),'bars']]),
    mgSub('Hit: '+(s.cache_measured?usageN(s.cache_hits):'N/A')+' · Read = 0: '+(s.cache_measured?usageN(s.cache_no_reads):'N/A')+' · Chưa rõ: '+s.cache_unknown),
    mgSub('Read coverage: '+s.cache_measured+'/'+s.attempts+' · Read ratio: '+usagePct(s.cache_read_ratio)),
    mgSub('Write coverage: '+s.cache_write_measured+'/'+s.attempts+' · Lượt ghi cache: '+(s.cache_write_measured?usageN(s.cache_write_requests):'N/A')),
    mgSub('Dahl: cached_tokens / created_cache_tokens. Không suy ra hit từ prefix trùng; chưa xác nhận chiết khấu.'));''')
s=one(s,'''      usageN(x.total_tokens),usageN(x.cache_read_tokens),usageN(x.cache_write_tokens),usagePct(x.request_hit_rate),''','''      usageN(x.total_tokens),usageMetric(x.cache_read_tokens,x.cache_measured,x.attempts),usageMetric(x.cache_write_tokens,x.cache_write_measured,x.attempts),usageMetric(x.request_hit_rate,x.cache_measured,x.attempts,usagePct),''')
s=one(s,'''     mgLine('Cache read / write',usageN(x.cache_read_tokens)+' / '+usageN(x.cache_write_tokens)),''','''     mgLine('Cache read / write',usageN(x.cache_read_tokens)+' / '+usageN(x.cache_write_tokens)),
     mgLine('Trường provider read / write', (x.cache_read_fields||[]).join(', ')+' / '+(x.cache_write_fields||[]).join(', ')),
     mgLine('Cảnh báo dữ liệu', (x.issues||[]).join(', ')||'Không phát hiện mâu thuẫn'),''')
s=one(s,'''   usageMoney(r.estimated_usd),r.elapsed_ms''','''   mgSub(usageState[r.cache_status]||'N/A'),usageMoney(r.estimated_usd),r.elapsed_ms''')
s=one(s,'''['Agent','Model / thời gian','In','Out','Total','Read','Write','USD ước tính','Latency','Trạng thái','']''','''['Agent','Model / thời gian','In','Out','Total','Read','Write','Cache hit','USD ước tính','Latency','Trạng thái','']''')
s=one(s,'''  const pricing=d.pricing.map(p=>{''','''  const bench=d.benchmark;
  if(bench?.reports?.length){
   const m=bench.summary;
   const b=mgCard('Cache Benchmark · Dahl',mgSub('Thử nghiệm riêng, không cộng vào thống kê Agent. Toàn bộ benchmark đã nhập, không áp dụng bộ lọc ở trên.'),
    mgStats([['Request thử nghiệm',usageN(m.attempts),'activity'],['Cache read',usageN(m.cache_read_tokens),'layers'],['Cache write',usageN(m.cache_write_tokens),'file'],['Hit rate (đã đo)',usagePct(m.request_hit_rate),'bars']]),
    mgSub('Read: '+m.cache_measured+'/'+m.attempts+' lượt · Hit '+m.cache_hits+' · Read = 0 '+m.cache_no_reads+' · N/A '+m.cache_unknown),
    mgSub('Write: '+m.cache_write_measured+'/'+m.attempts+' lượt · Ghi cache '+m.cache_write_requests+' lượt'),
    mgSub('Tổng token báo cáo: '+usageN(m.total_tokens)+' · Delta số dư quan sát: '+usageN(bench.observed_balance_delta)+' · Ước tính: '+usageMoney(m.estimated_usd)),
    usageTable(['Model','Lượt','Read','Write','Hit rate','Read coverage','Write coverage'],bench.by_model.map(x=>[x.key,x.attempts,usageN(x.cache_read_tokens),usageN(x.cache_write_tokens),usagePct(x.request_hit_rate),x.cache_measured+'/'+x.attempts,x.cache_write_measured+'/'+x.attempts])),
    mgSub('Không có metadata không đồng nghĩa cache miss. Delta số dư là quan sát ở tài khoản dùng thử, không phải hóa đơn.'));
   b.dataset.cacheBenchmark='1';
   const trace=mgEl('details',undefined,'mg-detail');trace.append(mgEl('summary','Chi tiết '+m.attempts+' request benchmark'));
   trace.append(usageTable(['Request','Endpoint','Input','Output','Read','Write','Cache hit','Token trừ quan sát','Latency'],bench.calls.map(r=>[r.name,r.endpoint,usageN(r.input_tokens),usageN(r.output_tokens),usageN(r.cache_read_tokens),usageN(r.cache_write_tokens),usageState[r.cache_status]||'N/A',usageN(r.balance_delta),r.elapsed_ms==null?'N/A':(r.elapsed_ms/1000).toFixed(3)+' s']),'usage-benchmark-calls'));
   if(dev){const raw=mgEl('details',undefined,'mg-detail');raw.append(mgEl('summary','Usage fields và nguồn báo cáo đã lưu'),mgEl('pre',JSON.stringify({reports:bench.reports,calls:bench.calls},null,2),'audit-json'));trace.append(raw)}
   b.append(trace);content.append(b)
  }
  const pricing=d.pricing.map(p=>{''')
changes["local_v55_usage.js"]=s
for name,s in changes.items():
    if name.endswith(".py"):ast.parse(s)
for name,s in changes.items():(root/name).write_text(s,encoding="utf-8")
print("CACHE_METER_V2_PATCH",str(backup))
