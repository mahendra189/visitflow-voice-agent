import copy
import pytest
from src.reviewer import parse_answers, INTENTS, QUESTIONS
from src.main import run_case
from src.fixtures import SUCCESS, CASES

def response():
    a={"intent":{"type":"choice","choice":"cancel","probabilities":{k:1.0 if k=="cancel" else 0.0 for k in INTENTS},"confidence":1.0}}
    for k in QUESTIONS:
        if k!="intent":a[k]={"type":"noul","noul":0.99}
    return {"answers":a}

def test_full_response_validation():
    r=parse_answers(response())
    assert r["intent"]=="cancel" and r["risk_scores"]["urgent"]==.99

@pytest.mark.parametrize("bad",[float("nan"),float("inf"),-0.1,1.1,"0.5",True])
def test_malformed_score_rejected(bad):
    p=response();p["answers"]["urgent"]["noul"]=bad
    with pytest.raises(ValueError):parse_answers(p)

def test_incomplete_and_bad_distribution():
    p=response();del p["answers"]["urgent"]
    with pytest.raises(ValueError):parse_answers(p)
    p=response();p["answers"]["intent"]["probabilities"]["confirm"]=0.6
    with pytest.raises(ValueError):parse_answers(p)

def test_reviewer_never_mutates_policy(monkeypatch):
    import src.reviewer as rev
    monkeypatch.setattr(rev,"assess_reply",lambda *_:{"status":"available","model":"tev1:0.8b","latency_ms":5,**parse_answers(response())})
    for case in [SUCCESS,*CASES]:
        a=run_case(case);b=run_case(case,reviewer=True)
        assert all(a[k]==b[k] for k in ("decision","visits","waiting","human","opt_out"))
        assert b["reviewer"]["advisory_only"] and b["events"][-1]["node"]=="system_one_review"
    assert b["reviewer"]["risk_scores"]["urgent"]==.99

def test_missing_reviewer_does_not_block(monkeypatch):
    import src.reviewer as rev
    monkeypatch.setattr(rev,"assess_reply",lambda *_:{"status":"unavailable","reason":"test"})
    result=run_case(SUCCESS,reviewer=True)
    assert result["decision"]=="cancelled" and result["reviewer"]["status"]=="unavailable"

def test_async_review_cannot_change_booking(monkeypatch):
    import src.web as web
    import src.reviewer as rev
    monkeypatch.setattr(rev,"assess_reply",lambda *_:{"status":"available","model":"tev1:0.8b","latency_ms":5,**parse_answers(response())})
    r=web.simulate({"reviewer":True,"visit_id":"V01","choice":"1","reply":"Problem: washer leaking; landmark: red gate; time: 09:00"})["result"]
    assert r["decision"]=="confirmed" and r["review_pending"] is True and "reviewer" not in r
    reviewed=web.review_preview(r["run_id"])
    assert reviewed["reviewer"]["advisory_only"] and reviewed["reviewer"]["policy_decision"]=="confirmed"
    assert "visits" not in reviewed and "decision" not in reviewed
    with pytest.raises(ValueError):web.review_preview(r["run_id"])
