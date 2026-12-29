from src.fixtures import CASES,SUCCESS,BILINGUAL,seed
from src.main import run_case
from src.agents import retrieve,extract
import pytest

@pytest.mark.parametrize("case",CASES+[SUCCESS,BILINGUAL],ids=lambda c:c[0])
def test_cases(case):
    r=run_case(case)
    assert r["pass"],r
    active=[(v["technician"],v["day"],v["slot"]) for v in r["visits"] if v["status"]!="cancelled"]
    assert len(active)==len(set(active))
    if case[-1]=="human":
        assert r["human"] and r["events"][-1]["node"]=="human_handoff"
        assert len(r["waiting"])==4
        assert r["visits"][int(case[1][1:])-1]["status"]=="held"
    if case==SUCCESS:
        assert len(r["waiting"])==3
        assert next(v for v in r["visits"] if v["id"]=="WL-W01")["slot"]=="09:00"
    if case==BILINGUAL:
        assert r["details"]["problem"]=="फ्रिज ठंडा नहीं"
        assert r["details"]["requested_slot"]=="16:00"
def test_rag():
    assert retrieve("What is your inspection fee?")[0]=="F1"
    assert retrieve("How much will the repair cost?")[0] is None
def test_optout():
    assert run_case(CASES[-1])["opt_out"]
def test_confirm():
    r=run_case(("ok","V01","1","Problem: washer leaking; landmark: Red Gate; time: 09:00","confirmed"))
    assert r["pass"] and len(r["waiting"])==4

def test_batch():
    from src.fixtures import BATCH
    schedule=None
    for case in BATCH:
        r=run_case(case,schedule=schedule)
        assert r["pass"],r["reason"]
        schedule=(r["visits"],r["waiting"])
        active=[(v["technician"],v["day"],v["slot"]) for v in r["visits"] if v["status"]!="cancelled"]
        assert len(active)==len(set(active))
    assert len(r["waiting"])==2
