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
        offer=next(v for v in r["visits"] if v["id"]=="WL-W01")
        assert offer["slot"]=="09:00" and offer["status"]=="pending_offer"
        assert any(e.get("event")=="waitlist_offer" and e["visit_id"]=="WL-W01" for e in r["events"])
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


@pytest.mark.parametrize("reply",[
    "Problem: sparks from plug; landmark: Park; time: 09:00",
    "No burning smell, all good; landmark Blue Gate; time: 09:00",
    "Problem: short circuit; landmark: Park; time: 09:00",
    "Problem: gas smell; landmark: Park; time: 09:00",
    "Problem: smell of gas; landmark: Park; time: 09:00",
    "Problem: burnt smell; landmark: Park; time: 09:00",
])
def test_expanded_urgent_guard(reply):
    r=run_case(("urgent_expanded","V01","1",reply,"human"))
    assert r["pass"] and r["human"] and "safety" in r["reason"].lower()

@pytest.mark.parametrize("reply",["I am not home today","Actually not home","I won't be home"])
def test_expanded_contradiction_guard(reply):
    r=run_case(("contradiction_expanded","V01","1",reply,"human"))
    assert r["pass"] and any(k in r["reason"].lower() for k in ("conflict","clarify","contradiction"))

@pytest.mark.parametrize("choice,reply",[
    ("2","Actually I want to reschedule"),("2","I want to change time"),
    ("2","Please arrange another time"),("2","I need a different time"),
    ("3","Actually cancel"),("3","रद्द"),
])
def test_keypad_text_conflict(choice,reply):
    r=run_case(("keypad_conflict","V01",choice,reply,"human"))
    assert r["pass"] and r["human"] and len(r["waiting"])==4
    assert not any(e.get("event")=="waitlist_offer" for e in r["events"])

def test_offer_reserved_until_confirmed():
    first=run_case(SUCCESS)
    offered=next(v for v in first["visits"] if v["id"]=="WL-W01")
    assert offered["status"]=="pending_offer"
    assert all(v["status"]!="waitlist_booked" for v in first["visits"])
    # Pending slot remains occupied: all three 09:00 slots are still active.
    full=run_case(("full_with_offer","V04","3","Problem: noisy fan; landmark: Park; time: 09:00","human"),schedule=(first["visits"],first["waiting"]))
    assert full["pass"] and "full" in full["reason"]
    assert next(v for v in full["visits"] if v["id"]=="WL-W01")["status"]=="pending_offer"
    confirmed=run_case(("offer_confirmed","WL-W01","1","Problem: noisy fan; landmark: Park; time: 09:00","confirmed"),schedule=(first["visits"],first["waiting"]))
    assert confirmed["pass"] and next(v for v in confirmed["visits"] if v["id"]=="WL-W01")["status"]=="confirmed"

def test_retrieve_uses_customer_question_only(monkeypatch):
    import src.agents as agents
    seen=[]
    original=agents.retrieve
    def capture(question,model=None):
        seen.append(question)
        return original(question,model)
    monkeypatch.setattr(agents,"retrieve",capture)
    r=run_case(("faq_question_only","V01","1","Problem: repair cost discussion; landmark: Park; time: 09:00; What is your inspection fee?","confirmed"))
    assert r["pass"] and r["faq_id"]=="F1"
    assert seen==["What is your inspection fee?"]
