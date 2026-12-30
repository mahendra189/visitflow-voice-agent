"""Fast contextual System One intent review, never booking authority.

Tev1 raw scores are not calibrated probabilities. A confident result can guide
a conversation or trigger a read-back; only explicit final consent plus the
existing scheduling policy can modify a mock booking.
"""
import json,math,time
from urllib.request import Request, build_opener, ProxyHandler
from .reviewer import NoRedirect

MODEL="tev1:0.8b"
URL="http://127.0.0.1:11434/v1/systemone"
CRITERIA={
 "confirm":"Customer accepts or clearly intends to keep the original visit, including we will confirm it, yes, available, see you tomorrow.",
 "cancel":"Customer explicitly requests cancellation of the visit itself.",
 "reschedule":"Customer explicitly requests another time or moves the appointment, including can we do a little later.",
 "unclear":"Uncertain, unrelated, incomplete, contradictory, or unclear response; no action can be inferred.",
 "do_not_call":"Customer asks not to be contacted again.",
 "safety":"Urgent hazard or emergency description.",
}
QUESTION={"intent":{"type":"choice","instructions":"Interpret only customer_reply as the answer to the current repair appointment question. Use context to resolve natural replies, not to guess. Select unclear for uncertainty, conflicts, negation or unrelated replies.","criteria":CRITERIA}}
THRESHOLD=.80

def classify_live_intent(text):
    if not isinstance(text,str) or not text.strip() or len(text)>2000:return {"status":"unavailable"}
    body={"model":MODEL,"state":{"agent_question":"Do you want to confirm tomorrow's repair visit, cancel it, or change the time?","customer_reply":text},"questions":QUESTION,"keep_alive":"3m"}
    started=time.perf_counter()
    try:
        p=build_opener(ProxyHandler({}),NoRedirect()).open(Request(URL,data=json.dumps(body,ensure_ascii=False).encode(),headers={"Content-Type":"application/json"}),timeout=12)
        with p:raw=p.read(65537)
        if len(raw)>65536:raise ValueError
        result=json.loads(raw)["answers"]["intent"]
        label=result["choice"];probs=result["probabilities"]
        if result["type"]!="choice" or label not in CRITERIA or set(probs)!=set(CRITERIA):raise ValueError
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1 for v in probs.values()):raise ValueError
        if abs(sum(probs.values())-1)>.03 or probs[label]<max(probs.values())-1e-6:raise ValueError
        return {"status":"available","label":label,"score":probs[label],"scores":probs,"duration_ms":round((time.perf_counter()-started)*1000,1),"advisory_only":True}
    except Exception:return {"status":"unavailable","duration_ms":round((time.perf_counter()-started)*1000,1),"advisory_only":True}
