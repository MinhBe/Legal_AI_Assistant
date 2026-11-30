from pathlib import Path
import ast
root=Path.cwd()
p=root/"backend/app/agent/qa.py"
s=p.read_text(encoding="utf-8")
old='domains: list[str] | None = None,\n) -> list[dict]:'
assert s.count(old)==1
s=s.replace(old,'domains: list[str] | None = None, as_of: date | None = None,\n) -> list[dict]:',1)
old='search_nodes(db, q, top_k=_HITS_PER_ISSUE, **extra) for q in issues'
assert old in s
s=s.replace(old,'search_nodes(db, q, top_k=_HITS_PER_ISSUE, as_of=as_of, **extra) for q in issues',1)
old='hits = _issue_hits(db, issues.result(), hits, include_uploads=use_uploads,\n                               domains=domains)'
assert old in s
s=s.replace(old,old[:-1]+', as_of=event or today)',1)
a=s.index('def _run_verify(')
b=s.index('\n\ndef _retry_answer',a)
s=s[:a]+'''def _run_verify(result: dict, hits: list[dict], as_of: date) -> dict:
    """Unavailable verification must not be represented as a verified answer."""
    db = None
    try:
        db = SessionLocal()
        v = verify(db, result, hits, as_of)
        if not v.get("checked"):
            v.update(ok=False, status="NO_EVIDENCE")
        else:
            v["status"] = "VERIFIED" if v.get("ok") else "REJECTED"
        return v
    except Exception:  # do not log raw provider/database content
        logger.warning("Verifier unavailable")
        return {"ok": False, "status": "UNAVAILABLE", "checked": 0,
                "problems": [{"check": "availability", "message": "Verifier unavailable"}],
                "dropped": [h["node_id"] for h in hits if "node_id" in h]}
    finally:
        if db is not None:
            db.close()
'''+s[b:]
s=s.replace('if not v["ok"] and get_data_class() == "C":','if not v["ok"] and v.get("status") not in {"UNAVAILABLE", "NO_EVIDENCE"} and get_data_class() == "C":',1)
marker='    # Hỗ trợ cả schema cũ (answer) lẫn schema mới (summary + sections)'
assert marker in s
s=s.replace(marker,'''    # Local candidate fix: do not disclose unverified legal answer text.
    if not v.get("ok") or not v.get("checked"):
        yield ("verifier", v)
        yield ("token", {"text": REFUSAL})
        yield ("done", {"uses_uploads": bool(upload_titles), "language": get_answer_lang()})
        return

'''+marker,1)
ast.parse(s);p.write_text(s,encoding="utf-8")
p=root/"backend/app/rag/bm25.py";s=p.read_text(encoding="utf-8")
s=s.replace('import math\n','import math\nimport hashlib\nimport json\n',1)
a=s.index('def _doc_tokens(');b=s.index('\n    if key in _TOKENS:',a)
s=s[:a]+'''def _content_rows(db):
    return db.execute(text(
        "SELECT node_id, coalesce(heading,'') || ' ' || text FROM legal_node ORDER BY node_id")).all()


def _content_fingerprint(rows):
    payload = json.dumps([(str(r[0]), r[1]) for r in rows],
                         ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _doc_tokens(db, tokenizer: str, rows=None) -> tuple[list[str], list[list[str]]]:
    """Cache identity includes node IDs and content; equal counts are insufficient."""
    rows = _content_rows(db) if rows is None else rows
    key = f"tok_{tokenizer}_{_content_fingerprint(rows)}"'''+s[b:]
s=s.replace('def _build(db, tokenizer: str) -> _Bm25:\n    ids, docs = _doc_tokens(db, tokenizer)','def _build(db, tokenizer: str, rows=None) -> _Bm25:\n    ids, docs = _doc_tokens(db, tokenizer, rows)',1)
old='n = db.execute(text("SELECT count(*) FROM legal_node")).scalar() or 0\n    cache_key = f"{tok}:{n}:{settings.bm25_k1}:{settings.bm25_b}"'
assert old in s
s=s.replace(old,'rows = _content_rows(db)\n    cache_key = f"{tok}:{_content_fingerprint(rows)}:{settings.bm25_k1}:{settings.bm25_b}"',1)
s=s.replace('_build(db, tok)','_build(db, tok, rows)',1)
ast.parse(s);p.write_text(s,encoding="utf-8")
p=root/"backend/app/eval/gate.py";s=p.read_text(encoding="utf-8")
s=s.replace('import subprocess\n','import subprocess\nimport math\n',1)
marker='    for name in ("recall@5", "recall@8", "mrr"):'
assert marker in s
s=s.replace(marker,'''    # Required measurements cannot silently disappear from the comparator.
    for label, source, names in (
        ("current", current, ("recall@5", "recall@8", "mrr", "version_correct",
                              "injection_block", "pii_leak", "upload_isolation")),
        ("baseline", base, ("recall@5", "recall@8", "mrr", "injection_block")),
    ):
        for name in names:
            row = source.get(name) or {}
            val = row.get("value")
            n = row.get("n")
            if not isinstance(val, (int, float)) or not math.isfinite(val) or not isinstance(n, int) or n <= 0:
                fails.append(f"INCOMPLETE {label}.{name}")
    if fails:
        return fails

'''+marker,1)
ast.parse(s);p.write_text(s,encoding="utf-8")
print("PATCHED: temporal child queries, fail-closed QA verifier, BM25 content cache, G4 completeness")
