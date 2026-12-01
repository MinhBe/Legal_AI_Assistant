"""Algorithms and PostgreSQL adapter for the synthetic local P0+B01 preview."""
from copy import deepcopy
from collections import Counter
from datetime import date
from uuid import uuid4
import hashlib
import math
import time
import re
import unicodedata

import httpx
import psycopg
from psycopg.types.json import Jsonb
from app.rag.bm25 import _Bm25
from app.legal_b import local_audit

MODEL_URL = "http://127.0.0.1:11434"
DOMAINS = ("labor", "insurance", "contract", "review")
PROFILES = ("bm25", "bm25-fold", "tfidf", "rrf-lexical", "exact")

# Fictional test records, NOT laws, not part of the approved corpus.
DOCS = [
    dict(id="LAB-L01", domain="labor", start="2020-01-01", end="2025-01-01", text="Quy trình mẫu cũ: nghỉ việc, kiểm tra thông báo chấm dứt, hồ sơ hợp đồng."),
    dict(id="LAB-L02", domain="labor", start="2025-01-01", end=None, text="Quy trình mẫu: chấm dứt hợp đồng lao động, xác nhận ngày nghỉ việc và thông báo."),
    dict(id="LAB-L03", domain="labor", start="2020-01-01", end=None, text="Hồ sơ mẫu tranh chấp tiền lương, bảng công, bảng lương, chứng từ thanh toán."),
    dict(id="LAB-I01", domain="insurance", start="2020-01-01", end=None, text="Hồ sơ mẫu bảo hiểm xã hội, quá trình đóng BHXH, xác nhận thời gian tham gia."),
    dict(id="LAB-I02", domain="insurance", start="2020-01-01", end=None, text="Hồ sơ mẫu thai sản, giấy chứng sinh, thời gian đóng bảo hiểm, chứng từ."),
    dict(id="LAB-C01", domain="contract", start="2020-01-01", end=None, text="Rà soát hợp đồng dịch vụ: các bên, phạm vi công việc, phí, bàn giao."),
    dict(id="LAB-C02", domain="contract", start="2020-01-01", end=None, text="Kiểm tra mẫu điều khoản bảo mật, trách nhiệm, chấm dứt và tranh chấp hợp đồng."),
    dict(id="LAB-R01", domain="review", start="2020-01-01", end=None, text="Kiểm định nội bộ: kiểm tra nguồn, ngày hiệu lực, phiên bản và người phê duyệt."),
    dict(id="LAB-FUTURE", domain="labor", start="2099-01-01", end=None, text="Quy trình tương lai, không được dùng ở thời điểm hiện tại."),
]

def words(s, fold=False):
    s = unicodedata.normalize("NFC", s).casefold()
    if fold:
        s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).replace("đ","d")
    return re.findall(r"[^\W_]+", s, re.UNICODE)

def retrieve(query, domain, as_of, profile, k=5):
    t = time.perf_counter()
    as_of = date.fromisoformat(as_of).isoformat()
    eligible = [d for d in DOCS if (domain=="all" or d["domain"]==domain) and d["start"]<=as_of and (d["end"] is None or as_of<d["end"])]
    exact = re.findall(r"LAB-[A-Z0-9]+", query.upper())
    hits = []
    by_id = {d["id"]: d for d in eligible}
    if exact:
        if all(i in by_id for i in exact) and len(set(exact))<=k:
            hits = [(by_id[i], 1.0) for i in dict.fromkeys(exact)]
    elif profile != "exact":
        fold = profile == "bm25-fold"
        q = words(query, fold)
        toks = [words(d["text"], fold) for d in eligible]
        if q and toks and any(toks):
            idx = _Bm25([d["id"] for d in eligible], toks, 1.5, .75)
            scores = idx.top(q, len(eligible), None)
            if profile in ("tfidf","rrf-lexical"):
                df = Counter(w for ts in toks for w in set(ts))
                def vector(ts):
                    return {w:n*(math.log((len(toks)+1)/(df[w]+1))+1) for w,n in Counter(ts).items()}
                qv=vector(q)
                def cosine(dv):
                    n=math.sqrt(sum(x*x for x in qv.values())*sum(x*x for x in dv.values()))
                    return sum(v*dv.get(w,0) for w,v in qv.items())/n if n else 0
                tf=sorted([(d["id"],cosine(vector(ts))) for d,ts in zip(eligible,toks)],key=lambda x:-x[1])
                tf=[x for x in tf if x[1]>0]
                if profile=="tfidf":
                    scores=tf
                else:
                    merged=Counter()
                    for branch in (scores,tf):
                        for rank,(i,_) in enumerate(branch,1):
                            merged[i]+=1/(60+rank)
                    scores=merged.most_common()
            stop=set(words("mẫu hồ sơ có là của và nào gì theo cho kiểm tra",fold))
            meaningful=set(q)-stop
            for i,s in scores:
                if s>0 and len(meaningful.intersection(words(by_id[i]["text"],fold)))>=2:
                    hits.append((by_id[i],s))
                if len(hits)>=k: break
    return dict(status="EVIDENCE_CANDIDATES" if hits else "NO_EVIDENCE",profile=profile,as_of=as_of,
        eligible=len(eligible),elapsed_ms=round((time.perf_counter()-t)*1000,3),snapshot="synthetic-v1",
        legal_authority=False,hits=[dict(d,score=round(s,6),sha256=hashlib.sha256(d["text"].encode()).hexdigest()) for d,s in hits])

def benchmark():
    qs=[("LAB-L02","labor","LAB-L02"),("tranh chấp tiền lương","labor","LAB-L03"),
        ("thai sản bảo hiểm","insurance","LAB-I02"),("hợp đồng dịch vụ bàn giao","contract","LAB-C01"),
        ("LAB-FUTURE","labor",None),("địa chất thiên văn","all",None)]
    results=[]
    for p in PROFILES:
        res=[retrieve(q,d,"2026-11-30",p) for q,d,_ in qs]
        pos=[(r,e) for r,(_,_,e) in zip(res,qs) if e]
        neg=[r for r,(_,_,e) in zip(res,qs) if not e]
        results.append(dict(profile=p,recall_at_5=sum(e in {h["id"] for h in r["hits"]} for r,e in pos)/len(pos),
            false_evidence=sum(bool(r["hits"]) for r in neg),negative_n=len(neg),
            mean_ms=round(sum(r["elapsed_ms"] for r in res)/len(res),3),queries=len(qs)))
    return dict(fixture_only=True,independent_gold=False,results=results)

class PgStore:
    """Snapshot compatibility adapter for existing A02/B02 stores.
    Atomic row mutations; one Runtime process, NOT distributed scheduler."""
    def __init__(self, config):
        self.config=config
        with self.connect() as c:
            c.execute("CREATE TABLE IF NOT EXISTS local_lab_snapshots (partition text PRIMARY KEY, payload jsonb)")
            local_audit.ensure_schema(c)
    def connect(self):
        return psycopg.connect(host="127.0.0.1",port=55432,dbname=self.config["POSTGRES_DB"],
            user=self.config["POSTGRES_USER"],password=self.config["POSTGRES_PASSWORD"],connect_timeout=5)
    def read(self, partition):
        with self.connect() as c:
            row=c.execute("SELECT payload FROM local_lab_snapshots WHERE partition=%s",(partition,)).fetchone()
            return deepcopy(row[0]) if row else None
    def transact(self, partition, effect):
        with self.connect() as c:
            c.execute("INSERT INTO local_lab_snapshots VALUES (%s,NULL) ON CONFLICT DO NOTHING",(partition,))
            old=c.execute("SELECT payload FROM local_lab_snapshots WHERE partition=%s FOR UPDATE",(partition,)).fetchone()[0]
            row,result,changed=effect(deepcopy(old))
            if changed:
                # Both changes are committed together or rolled back together.
                local_audit.journal_snapshot(c,partition,old,row)
                c.execute("UPDATE local_lab_snapshots SET payload=%s WHERE partition=%s",(Jsonb(row),partition))
            return deepcopy(result)

def tags():
    try:
        with httpx.Client(trust_env=False,timeout=3) as c:
            r=c.get(MODEL_URL+"/api/tags")
            r.raise_for_status()
            return [dict(name=m["name"],size=m.get("size"),digest=m.get("digest"),
                details={k:m.get("details",{}).get(k) for k in ("family","parameter_size","quantization_level")})
                for m in r.json().get("models",[]) if m.get("name")]
    except Exception:
        return []

def infer(model,prompt):
    if model not in {m["name"] for m in tags()}:
        raise ValueError("Model not installed on local Ollama")
    start=time.perf_counter()
    with httpx.Client(trust_env=False,timeout=httpx.Timeout(90,connect=3)) as c:
        r=c.post(MODEL_URL+"/api/generate",json=dict(model=model,prompt=prompt[:1500],stream=False,keep_alive=0,
            options=dict(temperature=0,num_ctx=1024,num_predict=64)))
        r.raise_for_status()
        d=r.json()
    if not d.get("done"): raise ValueError("Incomplete model response")
    count=d.get("eval_count")
    duration=d.get("eval_duration")
    return dict(id=uuid4().hex,model=model,output=d.get("response",""),elapsed_ms=round((time.perf_counter()-start)*1000,2),
        load_ms=d["load_duration"]/1e6 if isinstance(d.get("load_duration"),(int,float)) else None,
        prompt_tokens=d.get("prompt_eval_count"),output_tokens=count,decode_tps=round(count*1e9/duration,2) if count is not None and duration else None,
        ttft_ms=None,provider_cost=None,provider="local Ollama",at=time.time(),review_required=True,legal_authority=False)
