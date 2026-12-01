"""Offline exploratory semantic-cache benchmark; no product mutations."""
from pathlib import Path
import sys,time,json
import numpy as np
from app.legal_b.local_semantic_cache import embed,VERSION,THRESHOLD

reference="Người lao động xin nghỉ việc có phải báo trước không?"
pairs=[
("Khi muốn chấm dứt hợp đồng lao động, tôi cần báo trước không?",True),
("Người lao động nghỉ việc không cần báo trước trong trường hợp nào?",False),
("Tôi bị sa thải trái pháp luật thì cần làm gì?",False),
("GTA 6 có những thành phố nào?",False),
]
assert "Người" in reference and len(reference.encode("utf-8"))>len(reference)
t=time.perf_counter();v=embed(reference);cold=round((time.perf_counter()-t)*1000,2)
results=[]
for q,expected in pairs:
 t=time.perf_counter();w=embed(q);lat=round((time.perf_counter()-t)*1000,2)
 score=float(np.dot(v,w))
 results.append({"question":q,"expected_reuse_candidate":expected,"cosine":round(score,6),
                 "candidate":score>=THRESHOLD,"elapsed_ms":lat})
tp=sum(r["candidate"] and r["expected_reuse_candidate"] for r in results)
fp=sum(r["candidate"] and not r["expected_reuse_candidate"] for r in results)
fn=sum(not r["candidate"] and r["expected_reuse_candidate"] for r in results)
report={"model":VERSION,"threshold":THRESHOLD,"reference":reference,"cold_ms":cold,"dimension":len(v),
        "results":results,"tp":tp,"fp":fp,"fn":fn,"precision":tp/(tp+fp) if tp+fp else None,
        "recall":tp/(tp+fn) if tp+fn else None,
        "limitations":"Four illustrative comparisons only; labels are workflow assumptions, not legal evaluation. No cached answer served."}
p=Path(r"E:\LawVN-Lab\artifacts\v55-semantic-cache-exploratory.json")
p.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(report,ensure_ascii=False))
