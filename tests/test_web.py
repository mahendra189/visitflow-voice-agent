from src.web import simulate, state

def test_cancel_and_batch():
    p=state()["presets"][0]
    result=simulate({"preset":p["id"],"visit_id":p["visit_id"],"choice":p["choice"],"reply":p["reply"],"mode":"baseline"})
    assert result["result"]["decision"]=="cancelled"
    assert any(v["id"]=="WL-W01" for v in result["result"]["visits"])
    results=simulate({"action":"batch"})["results"]
    assert len(results)==10 and all(r["pass"] for r in results)

def test_web_hindi_and_required_cases():
    p=state()["presets"][1]
    result=simulate({"preset":p["id"],"visit_id":p["visit_id"],"choice":p["choice"],"reply":p["reply"]})["result"]
    assert result["decision"]=="rescheduled"
    assert result["details"]["requested_slot"]=="16:00"
    results=simulate({"action":"tests"})["results"]
    assert len(results)==8 and all(r["pass"] and r["human"] for r in results)

def test_comparison_runs_same_input(monkeypatch):
    import src.web as w
    calls=[]
    def fake(case,model=None,*args):
        calls.append((case,model))
        return {"decision":"human" if model is None else "confirmed","duration_ms":1,"events":[]}
    monkeypatch.setattr(w,"run_case",fake)
    p=next(p for p in w.state()["presets"] if p["id"]=="free_english")
    c=w.simulate({"action":"compare","preset":p["id"],"visit_id":p["visit_id"],"choice":p["choice"],"reply":p["reply"]})["comparison"]
    assert calls[0][0]==calls[1][0] and calls[0][1] is None and calls[1][1]=="qwen3.5:2b"
    assert c["baseline"]["decision"]=="human" and c["model"]["decision"]=="confirmed"

def test_graph_timing():
    from src.main import run_case
    from src.fixtures import SUCCESS
    r=run_case(SUCCESS)
    assert r["duration_ms"]>=0 and all(e["duration_ms"]>=0 for e in r["events"])
