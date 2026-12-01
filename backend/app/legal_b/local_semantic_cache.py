"""Local multilingual embedding + PostgreSQL semantic cache, SHADOW ONLY.
Never returns a cached reply to a caller. Authority and legal freshness are
not established in the current demo, even for a human-approved release.
"""
from __future__ import annotations
from pathlib import Path
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from copy import deepcopy
import json,sys,time,threading
from app.legal_b import local_audit as au

ROOT=Path(r"E:\LawVN-Lab")
MODEL=ROOT/"models"/"semantic-e5-small"
DEPS=ROOT/"services"/"cache-embedding-deps"
MODEL_SHA="f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193"
TOKENIZER_SHA="0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"
VERSION="multilingual-e5-small:q8:"+MODEL_SHA[:12]+":"+TOKENIZER_SHA[:12]+":mean-query-v1"
TABLE="local_semantic_cache_v1"
THRESHOLD=0.90 # exploratory only; not a verified equivalence threshold
TTL_DAYS=30
_LOCK=threading.Lock()
_ENGINE=None

def embed(text):
    global _ENGINE
    with _LOCK:
        if _ENGINE is None:
            for name,expected in (("model.onnx",MODEL_SHA),("tokenizer.json",TOKENIZER_SHA)):
                path=MODEL/name
                if not path.is_file() or sha256(path.read_bytes()).hexdigest()!=expected:
                    raise RuntimeError("Verified local embedding files unavailable")
            if str(DEPS) not in sys.path:sys.path.append(str(DEPS))
            import onnxruntime as ort
            from tokenizers import Tokenizer
            tok=Tokenizer.from_file(str(MODEL/"tokenizer.json"))
            tok.enable_truncation(max_length=512)
            opt=ort.SessionOptions()
            opt.intra_op_num_threads=2;opt.inter_op_num_threads=1
            session=ort.InferenceSession(str(MODEL/"model.onnx"),sess_options=opt,providers=["CPUExecutionProvider"])
            _ENGINE=(tok,session)
        import numpy as np
        tok,session=_ENGINE
        encoded=tok.encode("query: "+str(text))
        ids=np.array([encoded.ids],dtype=np.int64)
        att=np.array([encoded.attention_mask],dtype=np.int64)
        available={"input_ids":ids,"attention_mask":att,"token_type_ids":np.zeros_like(ids)}
        inputs={i.name:available[i.name] for i in session.get_inputs()}
        output=session.run(None,inputs)[0]
        if output.ndim!=3 or output.shape[-1]!=384:raise RuntimeError("Unexpected embedding output")
        v=(output*att[...,None]).sum(axis=1)[0]/max(1,int(att.sum()))
        norm=float(np.linalg.norm(v))
        if not np.isfinite(norm) or norm<=0:raise RuntimeError("Invalid embedding")
        return (v/norm).astype(float).tolist()

def vector(v):
    if len(v)!=384:raise ValueError("embedding dimension")
    import math
    if not all(math.isfinite(x) for x in v):raise ValueError("non-finite vector")
    return "["+",".join(format(x,".9g") for x in v)+"]"

def ensure(db):
    db.execute(f"""CREATE TABLE IF NOT EXISTS {TABLE}(
      delivery_id text PRIMARY KEY,case_id text NOT NULL,owner text NOT NULL,customer text NOT NULL,
      delivery_hash text NOT NULL,question_hash text NOT NULL,reply_hash text NOT NULL,
      corpus_version text NOT NULL,skill_hash text NOT NULL,model_version text NOT NULL,
      source_status text NOT NULL,embedding vector(384) NOT NULL,
      delivered_at timestamptz NOT NULL,indexed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
      expires_at timestamptz NOT NULL)""")
    db.execute(f"CREATE INDEX IF NOT EXISTS local_semantic_scope_idx ON {TABLE}(owner,customer,model_version,expires_at)")

def hashes(c):
    d=c["delivery"];r=c["run"]
    return {"delivery_hash":d["sha256"],"question_hash":sha256(c["question"].encode()).hexdigest(),
            "reply_hash":sha256(d["reply"].encode()).hexdigest(),
            "skill_hash":sha256(json.dumps(r.get("skill_snapshot",{}),sort_keys=True,ensure_ascii=False).encode()).hexdigest()}

def eligible(c):
    return bool(c.get("delivery") and c.get("run") and c["run"]["status"]=="RELEASED" and c["delivery"].get("run_id")==c["run"]["id"])

def index(db,c,v):
    if not eligible(c):return False
    h=hashes(c);d=c["delivery"];r=c["run"]
    at=datetime.fromtimestamp(d["at"],timezone.utc)
    expiry=at+timedelta(days=TTL_DAYS)
    # Corpus is not admitted in the current local runtime; never mark verified.
    db.execute(f"""INSERT INTO {TABLE}(delivery_id,case_id,owner,customer,delivery_hash,question_hash,reply_hash,
          corpus_version,skill_hash,model_version,source_status,embedding,delivered_at,expires_at)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector,%s,%s)
          ON CONFLICT(delivery_id) DO NOTHING""",
        (d["id"],c["id"],c["lawyer"],c["customer"],h["delivery_hash"],h["question_hash"],h["reply_hash"],
         "NOT_ADMITTED",h["skill_hash"],VERSION,"NOT_VERIFIED",vector(v),at,expiry))
    return True

def search(db,c,v,live_cases):
    """Scope-filtered nearest neighbor; verify live provenance before reporting."""
    rows=db.execute(f"""SELECT delivery_id,case_id,delivery_hash,question_hash,reply_hash,skill_hash,
        1-(embedding <=> %s::vector) AS score,source_status
        FROM {TABLE} WHERE owner=%s AND customer=%s AND case_id<>%s
        AND model_version=%s AND corpus_version='NOT_ADMITTED' AND expires_at>clock_timestamp()
        ORDER BY embedding <=> %s::vector LIMIT 5""",
        (vector(v),c["lawyer"],c["customer"],c["id"],VERSION,vector(v))).fetchall()
    for delivery,cid,dh,qh,rh,sh,score,status in rows:
        src=live_cases.get(cid)
        if not src or not eligible(src) or src["lawyer"]!=c["lawyer"] or src["customer"]!=c["customer"] or src["delivery"]["id"]!=delivery:continue
        h=hashes(src)
        if (dh,qh,rh,sh)!=(h["delivery_hash"],h["question_hash"],h["reply_hash"],h["skill_hash"]):continue
        return {"candidate_case_id":cid,"candidate_delivery_id":delivery,"similarity":round(float(score),6),
                "candidate":float(score)>=THRESHOLD,"source_status":status,"served":False,
                "status":"SHADOW_CANDIDATE" if score>=THRESHOLD else "SHADOW_BELOW_THRESHOLD",
                "reason":"CORPUS_NOT_ADMITTED_AND_EQUIVALENCE_UNVERIFIED"}
    return {"candidate":False,"served":False,"status":"SHADOW_MISS","reason":"NO_VALID_SCOPED_ENTRY"}

class Semantic:
    def __init__(self,lab):
        self.l=lab
        self.blocked=False
        with lab.store.connect() as db:
            ensure(db)
            self.indexed={r[0] for r in db.execute(f"SELECT delivery_id FROM {TABLE}")}
            au.record(db,"cache","SEMANTIC_CONFIG",{"mode":"SHADOW_ONLY","embedding_model":VERSION,
                "threshold":THRESHOLD,"ttl_days":TTL_DAYS,"live_reuse":False,"corpus":"NOT_ADMITTED"},
                actor="system",source="semantic")
    def tick(self):
        if self.blocked:return False
        with self.l.lock:
            c=next((deepcopy(c) for c in self.l.desk.cases.values() if eligible(c) and c["delivery"]["id"] not in self.indexed),None)
        if not c:return False
        t=time.perf_counter()
        try:
            v=embed(c["question"])
            with self.l.lock:
                latest=self.l.desk.cases.get(c["id"])
                if not latest or not eligible(latest) or latest["delivery"]!=c["delivery"] or latest["lawyer"]!=c["lawyer"] or latest["customer"]!=c["customer"] or hashes(latest)!=hashes(c):
                    return False
                with self.l.store.connect() as db:
                    index(db,c,v)
                    au.record(db,"cache","SEMANTIC_INDEXED",{"delivery_id":c["delivery"]["id"],"mode":"SHADOW_ONLY",
                        "model":VERSION,"elapsed_ms":round((time.perf_counter()-t)*1000,2),"source_status":"NOT_VERIFIED"},
                        actor="system",source="semantic",case_id=c["id"],subject_type="semantic_entry",subject_id=c["delivery"]["id"])
                self.indexed.add(c["delivery"]["id"])
            return True
        except Exception as exc:
            self.blocked=True
            au.write("cache","SEMANTIC_UNAVAILABLE",{"error_type":type(exc).__name__,"served":False},
                     actor="system",source="semantic")
            return False
    def lookup(self,c,run_id):
        t=time.perf_counter()
        try:
            # c is a snapshot taken only after the normal run authority check.
            v=embed(c["question"])
            with self.l.lock:
                latest=self.l.desk.cases.get(c["id"])
                if not latest or latest["lawyer"]!=c["lawyer"] or latest["customer"]!=c["customer"] or (latest.get("run") or {}).get("id")!=run_id:
                    result={"status":"BYPASS","reason":"AUTHORITY_OR_RUN_CHANGED","served":False}
                else:
                    with self.l.store.connect() as db:result=search(db,c,v,self.l.desk.cases)
        except Exception as exc:
            result={"status":"BYPASS","reason":"EMBEDDING_OR_STORE_UNAVAILABLE","error_type":type(exc).__name__,"served":False}
        result.update(mode="SHADOW_ONLY",model=VERSION,threshold=THRESHOLD,elapsed_ms=round((time.perf_counter()-t)*1000,2),
                      owner=c["lawyer"],customer=c["customer"])
        # Preserve ordinary execution even if a shadow evaluation fails. Do
        # not let a cache candidate alter model prompt or customer output.
        au.write("cache","SEMANTIC_LOOKUP",result,actor="system",source="semantic",case_id=c["id"],run_id=run_id)
        return result

def stats(db):
    if not db.execute("SELECT to_regclass(%s)",(TABLE,)).fetchone()[0]:
        return {"mode":"SHADOW_ONLY","entries":0,"lookups":0,"candidates":0,"served":0,"ready":False,
                "model":VERSION,"threshold":THRESHOLD,"ttl_days":TTL_DAYS,"candidate_rate":None}
    entries=db.execute(f"SELECT count(*) FROM {TABLE} WHERE expires_at>clock_timestamp()").fetchone()[0]
    r=db.execute(f"""SELECT count(*),count(*) FILTER(WHERE payload->>'candidate'='true'),
      count(*) FILTER(WHERE payload->>'status' LIKE 'SHADOW_%%'),
      count(*) FILTER(WHERE payload->>'status'='BYPASS')
      FROM {au.TABLE} WHERE action='SEMANTIC_LOOKUP'""").fetchone()
    last=db.execute(f"SELECT action FROM {au.TABLE} WHERE action IN ('SEMANTIC_CONFIG','SEMANTIC_INDEXED','SEMANTIC_UNAVAILABLE') ORDER BY seq DESC LIMIT 1").fetchone()
    return {"mode":"SHADOW_ONLY","entries":entries,"lookups":r[0],"candidates":r[1],"measured":r[2],
            "bypasses":r[3],"served":0,"ready":bool(last and last[0]!="SEMANTIC_UNAVAILABLE" and entries),
            "last_index_status":last[0] if last else None,"model":VERSION,"threshold":THRESHOLD,"ttl_days":TTL_DAYS,
            "candidate_rate":r[1]/r[2] if r[2] else None,"inferences_avoided":0}
