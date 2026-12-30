"""Live demo safety: local session state, explicit confirmation, no external calls."""
import pytest
from src import live
from src.agents import extract
from src.fixtures import seed

@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    live.SESSIONS.clear()
    monkeypatch.setattr(live,"suggest",lambda text:{"choice":None})
    monkeypatch.setattr(live,"classify_live_intent",lambda text:{"status":"unavailable"})
    monkeypatch.setattr(live,"extract",lambda text,model=None:extract(text))
    yield
    live.SESSIONS.clear()

def test_cancel_requires_approval_and_reserves_slot():
    call=live.new_call("V01")
    original=call.public()["visits"]
    call.receive("cancel")
    assert call.phase=="approval" and call.result is None and call.public()["visits"]==original
    call.receive("yes")
    assert call.result["decision"]=="cancelled"
    offer=next(v for v in call.result["visits"] if v["id"]=="WL-W01")
    assert offer["status"]=="pending_offer"
    with pytest.raises(ValueError):call.receive("yes")

def test_confirm_with_separate_facts():
    call=live.new_call("V01")
    for text,phase in [("confirm","problem"),("washer leaking","landmark"),("red gate","slot"),("nine A M","approval")]:
        call.receive(text);assert call.phase==phase and call.result is None
    call.receive("yes")
    assert call.result["decision"]=="confirmed"
    assert call.result["details"]["requested_slot"]=="09:00"
    assert len(call.result["waiting"])==4

def test_reschedule_full_slot_preserved():
    c=live.new_call("V04")
    for t in ["reschedule","fridge not cooling","blue gate","nine in the morning","yes"]:c.receive(t)
    assert c.result["decision"]=="human" and "full" in c.result["reason"]
    assert len(c.result["waiting"])==4

@pytest.mark.parametrize("reply",["burning smell","sparks from plug","Do not call me again","I am not home today"])
def test_safety_handoff_before_approval(reply):
    c=live.new_call("V01");c.receive("confirm");c.receive(reply)
    assert c.result["human"] and len(c.result["waiting"])==4
    assert not any(v["status"]=="pending_offer" for v in c.result["visits"])

def test_unknown_faq_and_known_faq():
    c=live.new_call("V01");c.receive("What is your inspection fee?")
    assert c.phase=="intent" and "299" in c.prompt and c.result is None
    c.receive("How much will the repair cost?")
    assert c.result["decision"]=="human" and "not covered" in c.result["reason"]

def test_repeated_silence_handoff():
    c=live.new_call("V02");c.receive("");assert c.result is None;c.receive("");assert c.result is None;c.receive("")
    assert c.result["human"]

def test_end_before_approval():
    c=live.new_call("V05");c.receive("cancel")
    with pytest.raises(ValueError):live.get_call(c.id,0)
    assert live.end_call(c.id,c.seq)["decision"] is None
    with pytest.raises(ValueError):live.get_call(c.id,1)

def test_offered_waitlist_not_booked_until_yes():
    c=live.new_call("V04")
    for t in ("reschedule","fridge warm","park","four P M"):c.receive(t)
    assert c.phase=="approval" and c.result is None
    c.receive("no")
    assert c.result["human"] and not any(v["status"]=="pending_offer" for v in c.result["visits"])

def test_invalid_audio_rejected():
    with pytest.raises(ValueError):live.decode_audio(b"not wav")

def test_qwen_suggestion_advisory(monkeypatch):
    monkeypatch.setattr(live,"suggest",lambda text:{"choice":"3","model_choice":"3","evidence_score":.5})
    c=live.new_call("V01");c.receive("I want to change the appointment")
    assert c.phase=="intent_check" and c.result is None


def test_misheard_cancel_requires_clarification_then_approval():
    c=live.new_call("V01");c.receive("Cancer.")
    assert c.phase=="intent_check" and c.proposal=="2" and c.result is None
    c.receive("yes")
    assert c.phase=="approval" and c.result is None
    c.receive("yes?")
    assert c.result["decision"]=="cancelled"

def test_wrong_language_does_not_guess():
    c=live.new_call("V01");c.receive("肯森，肯森。")
    assert c.phase=="intent" and c.result is None and c.choice is None

def test_natural_cancel_and_punctuated_yes():
    c=live.new_call("V01");c.receive("I would like to cancel my repair visit.")
    assert c.phase=="approval" and c.result is None
    c.receive("Yes, that is correct.")
    assert c.result["decision"]=="cancelled"

def test_misheard_reschedule_only_proposed():
    c=live.new_call("V01");c.receive("Rescade on.")
    assert c.phase=="intent_check" and c.proposal=="3" and c.result is None
    c.receive("no")
    assert c.phase=="intent" and c.result is None


def test_real_screenshot_we_will_confirm():
    c=live.new_call("V01");c.receive("We will confirm it.")
    assert c.phase=="problem" and c.choice=="1" and c.result is None

@pytest.mark.parametrize("reply,label,choice",[
    ("We'll be home tomorrow.","confirm","1"),
    ("Can we do a little later?","reschedule","3"),
    ("I want another time.","reschedule","3")
])
def test_system_one_contextual_agreement(monkeypatch,reply,label,choice):
    monkeypatch.setattr(live,"classify_live_intent",lambda text:{"status":"available","label":label,"score":.98,"duration_ms":100})
    c=live.new_call("V01");c.receive(reply)
    assert c.phase=="problem" and c.choice==choice and c.result is None
    assert any(e["stage"]=="System One (Tev1)" for e in c.activity)

def test_untrusted_system_one_proposal_only(monkeypatch):
    monkeypatch.setattr(live,"classify_live_intent",lambda text:{"status":"available","label":"cancel","score":.99,"duration_ms":100})
    c=live.new_call("V01");c.receive("The fridge isn't cold.")
    assert c.phase=="intent_check" and c.result is None
    c.receive("no");assert c.result is None and c.phase=="intent"

def test_system_one_cannot_override_uncertainty(monkeypatch):
    monkeypatch.setattr(live,"classify_live_intent",lambda text:{"status":"available","label":"cancel","score":.99,"duration_ms":100})
    c=live.new_call("V01");c.receive("Maybe cancel, I am not sure.")
    assert c.phase=="intent" and c.result is None


def test_interrupted_summary_never_authorizes_booking():
    c=live.new_call("V01");c.receive("cancel")
    c.receive("yes", "microphone/WAV", interrupted=True)
    assert c.phase=="approval" and c.result is None
    assert any(e["stage"]=="Confirmation" and "incomplete summary" in e["detail"] for e in c.activity)
    c.receive("yes","microphone/WAV")
    assert c.result["decision"]=="cancelled"

def test_direct_question_avoids_slow_model(monkeypatch):
    c=live.new_call("V01");c.receive("confirm")
    def unexpected(*args,**kwargs):
        pytest.fail("A single directly asked detail should not invoke a generative model.")
    monkeypatch.setattr(live,"extract",unexpected)
    c.receive("fridge not cooling")
    c.receive("near the blue gate")
    assert c.phase=="slot" and c.facts["problem"]=="fridge not cooling"
    assert c.facts["landmark"]=="near the blue gate" and c.result is None

def test_barge_in_intent_does_not_change_booking():
    c=live.new_call("V01")
    c.receive("Please cancel", "microphone/WAV", interrupted=True)
    assert c.phase=="approval" and c.result is None
