from datetime import date
from unittest.mock import patch
import pytest
from app.agent import qa
from app.rag import bm25
from app.eval import gate
from app.legal_b.local_preview_engine import retrieve,benchmark

def test_verifier_exception_fails_closed():
    with patch.object(qa,"SessionLocal",side_effect=RuntimeError("test")):
        v=qa._run_verify({},[{"node_id":"x"}],date(2026,11,30))
    assert not v["ok"] and v["status"]=="UNAVAILABLE" and v["dropped"]==["x"]

def test_zero_checked_not_verified():
    with patch.object(qa,"SessionLocal"),patch.object(qa,"verify",return_value={"ok":True,"checked":0,"problems":[],"dropped":[]}):
        v=qa._run_verify({},[],date(2026,11,30))
    assert not v["ok"] and v["status"]=="NO_EVIDENCE"

def test_split_passes_event_date():
    d=date(2020,1,1)
    with patch.object(qa,"search_nodes",return_value=[]) as m:
        qa._issue_hits(None,["test"],[],as_of=d)
    assert m.call_args.kwargs["as_of"]==d

def test_cache_detects_equal_count_change():
    assert bm25._content_fingerprint([("a","old")])!=bm25._content_fingerprint([("a","new")])

def test_missing_gate_metrics_fail():
    assert gate.compare({},None)
    assert gate.compare({"upload_isolation":{"value":True,"n":1}},None)

@pytest.mark.parametrize("profile",["bm25","bm25-fold","tfidf","rrf-lexical","exact"])
def test_future_exact_never_falls_back(profile):
    assert retrieve("LAB-FUTURE","labor","2026-11-30",profile)["status"]=="NO_EVIDENCE"

def test_temporal_boundary():
    assert retrieve("LAB-L01","labor","2024-12-31","exact")["hits"]
    assert not retrieve("LAB-L01","labor","2025-01-01","exact")["hits"]

def test_no_cross_domain_exact():
    assert not retrieve("LAB-I01","labor","2026-11-30","bm25")["hits"]

def test_fixture_benchmark_labels():
    v=benchmark()
    assert v["fixture_only"] and not v["independent_gold"] and len(v["results"])==5
