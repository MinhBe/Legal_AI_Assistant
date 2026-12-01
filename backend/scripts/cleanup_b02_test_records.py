"""Remove explicitly identified synthetic smoke records, retaining user's case and history.
Run only with local services stopped, after pg_dump has been saved.
"""
from app.legal_b.local_v55 import conn
from psycopg.types.json import Jsonb
from pathlib import Path
import json,time
root=Path(r"E:\LawVN-Lab")
with conn() as db:
    assert db.execute("SELECT current_database()").fetchone()[0]=="lawvn_lab"
    rows=dict(db.execute("SELECT partition,payload FROM local_lab_snapshots FOR UPDATE").fetchall())
    m=rows["local_preview_meta"]
    cases=m["b02_cases"]
    user_id="e44eae3bbddd4f9887092e82afb11700"
    test_id="1e590b991b3e46709bffdfe8011038b7"
    assert set(cases)=={user_id,test_id}, "Unexpected cases: no cleanup"
    assert cases[test_id]["question"].startswith("[TEST")
    assert cases[user_id]["customer"]=="customer-x" and "2026" in cases[user_id]["question"]
    assert all(not c.get("delivery") and c["run"]["status"] in {"FAILED","UNKNOWN","CANCELLED","REJECTED"} for c in cases.values())
    test_agents={aid for aid,a in m["agents"].items() if a["name"].startswith("[TEST]")}
    assert test_agents=={"09fc51c1c628"}
    assert all(t["agent"] in test_agents for t in m["tasks"].values())
    assert set(rows["a02-fixture"])=={t["run_id"] for t in m["tasks"].values()}
    assert set(rows["local_lab:matter_b"]["tasks"])==set(m["tasks"])
    assert not rows["local_lab:matter_b"].get("artifacts")
    assert all(x["content"].startswith("[TEST]") for x in m["skills"].values())
    assert all(x["feature"].startswith("[TEST]") for x in m["feedback"])
    assert not m["master_proposals"] and not m["b02_suggestions"]
    # Legacy model smoke output is not part of the case desk.
    assert all(x.get("provider")=="local Ollama" for x in m["model_runs"])
    counts={"test_cases_removed":1,"legacy_test_tasks_removed":len(m["tasks"]),
       "test_skills_removed":len(m["skills"]),"test_feedback_removed":len(m["feedback"]),
       "legacy_model_smoke_removed":len(m["model_runs"])}
    del cases[test_id]
    m["tasks"]={}
    m["skills"]={}
    m["feedback"]=[]
    m["model_runs"]=[]
    # Old pre-B01 seeded demo agents and the test-created agent are no
    # longer active roster members. Keep all ten numbered agents.
    numbered={f"agent-{i:02d}" for i in range(1,11)}
    assert set(m["agents"])-numbered==test_agents|{"a1","a2","a3","a4"}
    m["agents"]={k:v for k,v in m["agents"].items() if k in numbered}
    assert all(m["agents"][f"agent-{i:02d}"]["owner"]=="A" for i in (1,2,3))
    assert len(m["agents"])==10
    # Retain user assignment and error audit history; do not fabricate deletion.
    m["workforce_events"]=[e for e in m["workforce_events"] if e.get("bot_id") not in test_agents|{"a1","a2","a3","a4"}]
    db.execute("UPDATE local_lab_snapshots SET payload=%s WHERE partition='local_preview_meta'",(Jsonb(m),))
    db.execute("DELETE FROM local_lab_snapshots WHERE partition IN ('a02-fixture','local_lab:matter_b')")
    db.commit()
    result={"status":"CLEANED","kept_case":user_id,"kept_customer":"customer-x","kept_attempt_history":len(cases[user_id]["history"])+1,
         "active_cases":len(cases),"agents":len(m["agents"]),**counts}
    (root/"artifacts"/"b02-user-case-cleanup.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result))
