"""Local, bounded turn-based voice conversation around the verified LangGraph.
No real telephony, remote audio, or persistent customer records."""
from __future__ import annotations
import io,re,wave,difflib
from dataclasses import dataclass,field
from functools import lru_cache
from pathlib import Path
from time import monotonic,perf_counter
from uuid import uuid4
from .agents import guards,extract,customer_question,retrieve
from .fixtures import seed,SLOTS
from .main import run_case
from .speech import parse_wav,recognizer,available as asr_available,normalize_spoken_time
from .selective import suggest,UNCERTAIN
from .live_intent import classify_live_intent,THRESHOLD

ROOT=Path(__file__).resolve().parents[1]
WHISPER_DIR=ROOT/".local-models"/"whisper-base"
WHISPER_FILES=("base-encoder.int8.onnx","base-decoder.int8.onnx","base-tokens.txt")
TTS_DIR=ROOT/".local-models"/"kitten-micro-en-v0_8"
TTS_FILES=("model.onnx","voices.bin","tokens.txt","espeak-ng-data")
TTL=900
MAX_SESSIONS=4
MAX_TURNS=12
SESSIONS={}
EXACT={
 "confirm":"1","yes":"1","yes please":"1","confirm my visit":"1","please confirm":"1","one":"1","1":"1","हाँ":"1","हां":"1","पक्का":"1",
 "cancel":"2","cancel my visit":"2","please cancel":"2","two":"2","2":"2","रद्द":"2","रद्द कर दीजिए":"2",
 "reschedule":"3","please reschedule":"3","reschedule my visit":"3","three":"3","3":"3","समय बदल":"3","समय बदल दीजिए":"3",
}
YES={"yes","yes please","yes that's correct","yes that is correct","yes please confirm","yes i confirm","yes that's right","yes that is right","yes go ahead","yes absolutely","yes that works","yes that works for me","yeah","yep","yup","yeah that works","yeah that is correct","go ahead","that works","that works for me","that is fine","that's fine","confirm","correct","that's correct","that is correct","okay","ok","हाँ","हां","ठीक है","सही है","पक्का"}
NO={"no","no thanks","no thank you","नहीं","नही"}
PHASE_PROMPTS={
 "intent":"Confirm, cancel, or change the time?",
 "intent_check":"Please say yes or no.",
 "problem":"What is wrong with the appliance?",
 "landmark":"Any nearby landmark?",
 "slot":"What time works? Nine, eleven, two or four? Or the same time.",
 "approval":"Is that correct? Please say yes or no.",
}
ACTION_NAMES={"1":"confirm","2":"cancel","3":"reschedule"}

def clean(text):
    return " ".join(re.sub(r"[,.!?।:;]+"," ",text.casefold()).split())

def explicit_menu(text):
    t=clean(text)
    if UNCERTAIN.search(t) or re.search(r"\b(?:not|never|no|don't|can't|cannot)\b",t):return None
    direct=EXACT.get(t)
    if direct:return direct
    # Unambiguous customer first-person requests are equivalent to spoken keypad choices.
    verbs=set(re.findall(r"\b(confirm|cancel|reschedule)\b",t))
    if len(verbs)==1 and re.search(r"\b(?:(?:i|we) (?:want|would like|need|wish) to|(?:i|we) will|(?:i|we)'ll|please|can you|(?:i|we)'d like to)\b",t):
        return {"confirm":"1","cancel":"2","reschedule":"3"}[verbs.pop()]
    return None

def whisper_available():
    return all((WHISPER_DIR/f).is_file() for f in WHISPER_FILES)

def availability():
    return {"asr":asr_available() or whisper_available(),"whisper":whisper_available(),"tts":all((TTS_DIR/f).exists() for f in TTS_FILES),
            "asr_model":"Whisper base INT8 (English/Hindi)" if whisper_available() else "Qwen3-ASR 0.6B INT8","tts_model":"KittenTTS micro 0.8","intent_model":"Tev1 0.8B + Qwen3.5 2B fallback"}

@lru_cache(maxsize=2)
def language_recognizer(language):
    import sherpa_onnx as so
    return so.OfflineRecognizer.from_whisper(
        encoder=str(WHISPER_DIR/WHISPER_FILES[0]),decoder=str(WHISPER_DIR/WHISPER_FILES[1]),
        tokens=str(WHISPER_DIR/WHISPER_FILES[2]),language=language,task="transcribe",num_threads=3,provider="cpu")

def decode_with(rec,samples):
    stream=rec.create_stream();stream.accept_waveform(16000,samples);rec.decode_stream(stream)
    return str(stream.result.text).strip()

@lru_cache(maxsize=1)
def narrator():
    import sherpa_onnx as so
    if not availability()["tts"]:raise RuntimeError("Local voice model missing.")
    cfg=so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
       kitten=so.OfflineTtsKittenModelConfig(model=str(TTS_DIR/"model.onnx"),voices=str(TTS_DIR/"voices.bin"),
            tokens=str(TTS_DIR/"tokens.txt"),data_dir=str(TTS_DIR/"espeak-ng-data")),num_threads=2),max_num_sentences=1)
    if not cfg.validate():raise RuntimeError("Local TTS unavailable.")
    return so.OfflineTts(cfg)

def grounded_intent_hint(text,choice):
    t=clean(text)
    if UNCERTAIN.search(t) or guards(text)["ambiguous"] or re.search(r"\b(?:not|never|don't|can't|cannot)\b",t):
        return False
    patterns={"1":r"\b(confirm|confirming|confirmed|yes|accept|available|keep the|be home|works for (?:me|us)|see you)\b|हाँ|ठीक है|पक्का",
              "2":r"\b(cancel|cancelled|call off)\b|रद्द|कैंसल",
              "3":r"\b(reschedule|later|earlier|another time|different time|change(?: the)? time|change to|move (?:it|the visit|the appointment))\b|समय बदल|बदल"}
    hits={k for k,pat in patterns.items() if re.search(pat,t,re.I)}
    # 'yes' in 'yes, cancel' is not evidence of confirming the original slot.
    if len(hits)>1:return False
    return choice in hits

def appointment_question(text):
    t=text.casefold()
    return bool(re.search(r"\b(confirm|cancel|reschedule|change|move|later|earlier|another time|different time)\b|रद्द|समय बदल",t,re.I)) and not bool(re.search(r"\b(cost|price|fee|charge|hours)\b|कीमत|शुल्क",t,re.I))

def spoken_time(slot):
    return {"09:00":"nine A M","11:00":"eleven A M","14:00":"two P M","16:00":"four P M"}.get(slot,slot)

@lru_cache(maxsize=24)
def synthesize(text):
    import numpy as np
    if not isinstance(text,str) or not 1<=len(text)<=700:raise ValueError("Voice prompt too long.")
    # English agent voice; the transcript preserves replies in Hindi or English.
    audio=narrator().generate(text,sid=0,speed=1.03)
    s=np.asarray(audio.samples,dtype=np.float32)
    if not len(s) or not np.isfinite(s).all() or len(s)>audio.sample_rate*45:raise ValueError("Invalid speech output.")
    b=io.BytesIO()
    with wave.open(b,"wb") as w:
        w.setparams((1,2,audio.sample_rate,0,"NONE","not compressed"))
        w.writeframes(np.clip(s*32767,-32768,32767).astype("<i2").tobytes())
    return b.getvalue()

def decode_audio(raw,language="en",phase="intent"):
    if language not in {"en","hi"}:raise ValueError("Unsupported recognition language.")
    import numpy as np
    pcm,seconds=parse_wav(raw)
    samples=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
    start=perf_counter()
    if float(np.sqrt(np.mean(samples*samples)))<.003:
        return "",0,seconds
    # Fixed language prevents short utterances jumping to unrelated scripts.
    # Add a small silence margin so initial/final consonants are not cut off.
    padded=np.pad(samples,(3200,3200))
    if whisper_available():
        text=decode_with(language_recognizer(language),padded)
    else:
        text=decode_with(recognizer(),padded)
    # Neither recognizer is allowed to silently substitute an unrelated language.
    if re.search(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af\u0600-\u06ff]",text):text=""
    if len(text)>2000:raise ValueError("Transcript too long.")
    return text,round((perf_counter()-start)*1000,1),seconds

@dataclass
class Call:
    visit: dict
    visits: list
    waiting: list
    language: str="en"
    id: str=field(default_factory=lambda:str(uuid4()))
    phase: str="intent"
    seq: int=0
    prompt: str=""
    choice: str|None=None
    proposal: str|None=None
    intent_source: str=""
    facts: dict=field(default_factory=dict)
    transcript: list=field(default_factory=list)
    activity: list=field(default_factory=list)
    result: dict|None=None
    retries: int=0
    touched: float=field(default_factory=monotonic)
    audio: bytes|None=field(default=None,repr=False)
    def say(self,prompt):
        self.prompt=prompt;self.audio=None;self.transcript.append({"speaker":"agent","text":prompt})
    def log(self,stage,detail,ms=None):
        self.activity.append({"stage":stage,"detail":detail,"duration_ms":ms})
    def public(self):
        return {"id":self.id,"seq":self.seq,"phase":self.phase,"prompt":self.prompt,
                "visit":self.visit,"language":self.language,"choice":self.choice,"proposed_choice":self.proposal,"facts":self.facts,"transcript":self.transcript,
                "activity":self.activity,"result":self.result,"visits":self.result["visits"] if self.result else self.visits,
                "waiting":self.result["waiting"] if self.result else self.waiting}
    def next(self,phase,prompt=None):
        self.phase=phase;self.retries=0;self.say(prompt or PHASE_PROMPTS[phase])
    def finish(self,choice,reply,prompt=None):
        # The LangGraph uses the verified deterministic scheduling policy. A language
        # model never writes a visit; the operator's summary approval precedes this call.
        self.result=run_case(("live_"+self.id,self.visit["id"],choice,reply,None),schedule=(self.visits,self.waiting))
        self.phase="done"
        self.log("LangGraph",self.result["decision"]+" — "+self.result["reason"],self.result["duration_ms"])
        friendly={"confirmed":"Your visit is confirmed. Thank you.","cancelled":"Your visit is cancelled. Thank you.",
                  "rescheduled":"Your visit is rescheduled. Thank you.","human":"A human will review your request. We have not dispatched a technician."}
        self.say(prompt or friendly[self.result["decision"]])
    def handoff(self,reply,prompt="I'll ask a human to review this. Your existing reservation is held."):
        self.finish(None,reply,prompt)
    def retry(self,why):
        self.retries+=1
        if self.retries>=3:self.handoff("maybe", "I couldn't confirm your request safely. A human will follow up.")
        elif self.phase=="intent":self.say(why+" Confirm, cancel, or change the time?")
        else:self.say(why+" "+PHASE_PROMPTS[self.phase])
    def ask_missing(self):
        if self.choice=="2":self.summary();return
        for key,phase in (("problem","problem"),("landmark","landmark"),("requested_slot","slot")):
            if not self.facts.get(key):self.next(phase);return
        self.summary()
    def absorb_details(self,text,asked=None):
        # A complete customer sentence may fill several fields. Keep only source-grounded
        # values and exact supported slots, never the model's invented facts.
        st=perf_counter();normalized,_=normalize_spoken_time(text)
        # A direct answer to one explicitly asked field does not need a slow
        # generative model round trip. Use Qwen for compound replies.
        simple=asked in {"problem","landmark"} and len(text.split())<=12 and not re.search(r"[;\n]|\b(?:and|also|time|at [0-9])\b",text,re.I) and not (asked=="problem" and re.search(r"\b(?:landmark|near)\b",text,re.I))
        if simple:
            self.facts[asked]=text;self.log("Detail","Direct answer captured",round((perf_counter()-st)*1000,1));return
        try:
            obj=extract(normalized,model="qwen3.5:2b")
            for key in ("problem","landmark","requested_slot"):
                value=getattr(obj,key)
                if value and key not in self.facts:self.facts[key]=value
            via="Qwen grounded details"
        except Exception:via="Qwen unavailable"
        if asked in {"problem","landmark"} and not self.facts.get(asked):
            # This is a direct response to a single explicit question, not an inferred field.
            self.facts[asked]=text;via+="; literal answer captured"
        self.log("Detail",via,round((perf_counter()-st)*1000,1))
    def accept_intent(self,choice,text):
        self.choice=choice;self.proposal=None
        if choice=="2":self.summary();return
        # Long natural replies can already contain the issue, landmark and slot.
        if len(text.split())>=7 and re.search(r"\b(?:issue|problem|fridge|washer|machine|appliance|landmark|near|at [0-9]|AM|PM)\b|समस्या|समय",text,re.I):self.absorb_details(text)
        self.ask_missing()
    def summary(self):
        action=ACTION_NAMES[self.choice]
        if self.choice=="2":
            self.next("approval","Cancel tomorrow’s repair visit? Please say yes or no.")
        else:
            time=spoken_time(self.facts["requested_slot"])
            # Read English details aloud. Hindi text remains visible in the transcript.
            issue=self.facts["problem"]; place=self.facts["landmark"]
            details=("The issue is "+issue+". The landmark is "+place+". ") if issue.isascii() and place.isascii() else "I have recorded your appliance issue and landmark in the transcript. "
            if self.choice=="1" and self.facts["requested_slot"]!=self.visit["slot"]:
                self.choice="3";action="reschedule"
            self.next("approval",details+"You want to "+action+" the visit for "+time+". "+PHASE_PROMPTS["approval"])
    def receive(self,text,source="typed",asr_ms=None,seconds=None,interrupted=False):
        if self.phase=="done":raise ValueError("This call is already complete.")
        if not isinstance(text,str) or len(text)>2000:raise ValueError("Reply too long.")
        text=text.strip();self.seq+=1;self.touched=monotonic()
        self.transcript.append({"speaker":"customer","text":text or "(No audible reply)","source":source})
        if asr_ms is not None:self.log("Speech recognition",f"{seconds:.1f}s local audio transcribed",asr_ms)
        if self.seq>=MAX_TURNS:self.handoff(text,"We have reached the turn limit. A human will follow up.");return
        if not text:self.retry("I didn't catch that clearly.");return
        if re.search(r"[\u3400-\u9fff]",text):
            self.retry("I couldn't recognize that in the selected language.");return
        flags=guards(text); normalized=clean(text)
        if flags["urgent"]:
            self.log("Safety","Urgent appliance signal");self.handoff(text,"That may be a safety concern. I will pass this to a human.");return
        if flags["opt_out"]:
            self.log("Safety","Do-not-call request");self.handoff(text,"Understood. Automated follow-up is stopped. A human will review the visit.");return
        if flags["contradiction"] and (self.phase!="intent" or not re.search(r"\\bcancel\\b|रद्द",text,re.I)):
            self.log("Safety","Conflicting availability or changed intent");self.handoff(text);return
        question=None if normalized in YES or normalized in NO or normalized in EXACT else customer_question(text)
        if question and not (self.phase=="intent" and appointment_question(text)):
            faq_id,answer=retrieve(question)
            self.log("FAQ",("Approved "+faq_id) if faq_id else "No approved answer")
            if not faq_id:
                # The graph's actual FAQ route is used when a customer asks an unknown question.
                self.finish("1",question,"I don't have an approved answer to that question. A human will follow up.");return
            self.say(answer+" "+PHASE_PROMPTS[self.phase]);return
        if self.phase=="intent":
            started=perf_counter();explicit=explicit_menu(text)
            # Fast contextual classifier interprets natural phrases; its result is advisory.
            # Exact short menu responses need no model switch. Guards ran before any model.
            sys=classify_live_intent(text) if clean(text) not in EXACT else {"status":"skipped","duration_ms":0}
            sys_action={"confirm":"1","cancel":"2","reschedule":"3"}.get(sys.get("label"))
            if sys.get("status")=="available":
                self.log("System One (Tev1)",sys["label"].replace("_"," ")+" · raw score "+f"{sys['score']:.2f} (advisory)",sys["duration_ms"])
            elif sys.get("status")!="skipped":self.log("System One (Tev1)","Unavailable; deterministic/LLM fallback",sys.get("duration_ms"))
            uncertain=UNCERTAIN.search(text) or flags["ambiguous"]
            if explicit and not uncertain:
                self.log("Intent","Explicit command: "+ACTION_NAMES[explicit],round((perf_counter()-started)*1000,1))
                self.accept_intent(explicit,text);return
            if sys_action and sys.get("score",0)>=THRESHOLD and not uncertain and grounded_intent_hint(text,sys_action):
                self.log("Intent","System One proposal agrees with spoken context: "+ACTION_NAMES[sys_action],round((perf_counter()-started)*1000,1))
                self.accept_intent(sys_action,text);return
            # A model-only/fuzzy interpretation can at most ask a read-back. Do not
            # treat raw model concentration as a probability of scheduling correctness.
            candidate=sys_action if sys.get("score",0)>=THRESHOLD else None
            if not candidate and not uncertain and re.fullmatch(r"[a-z ]{4,18}",normalized):
                joined=normalized.replace(" ","")
                near=difflib.get_close_matches(joined,["confirm","cancel","reschedule"],n=1,cutoff=.80)
                if not near and joined.startswith("res") and difflib.SequenceMatcher(None,joined,"reschedule").ratio()>=.62:near=["reschedule"]
                if near:candidate={"confirm":"1","cancel":"2","reschedule":"3"}[near[0]]
            if not candidate and not uncertain:
                # Deeper model fallback only when the fast layer cannot make a usable proposal.
                proposal=suggest(text)
                if proposal.get("choice") and grounded_intent_hint(text,proposal["choice"]):
                    self.log("Intent","Grounded Qwen fallback: "+ACTION_NAMES[proposal["choice"]],round((perf_counter()-started)*1000,1))
                    self.accept_intent(proposal["choice"],text);return
                candidate=proposal.get("model_choice") if proposal.get("evidence_score",0)>=.5 else None
            if candidate and not uncertain:
                self.proposal=candidate;self.intent_source=text
                self.log("Intent","Possible "+ACTION_NAMES[candidate]+"; clarification required",round((perf_counter()-started)*1000,1))
                self.next("intent_check","I may have heard "+ACTION_NAMES[candidate]+". Did you mean you want to "+ACTION_NAMES[candidate]+" the visit? Please say yes or no.");return
            self.log("Intent","Uncertain speech; no schedule change",round((perf_counter()-started)*1000,1))
            self.retry("I couldn't determine your choice.");return
        if self.phase=="intent_check":
            if normalized in YES:self.accept_intent(self.proposal,self.intent_source);return
            if normalized in NO:self.proposal=None;self.next("intent","No problem. "+PHASE_PROMPTS["intent"]);return
            self.retry("I need an explicit yes or no.");return
        if self.phase in {"problem","landmark"}:
            if flags["ambiguous"] or normalized in YES|NO or len(text)>150 or UNCERTAIN.search(text):
                self.retry("I need a specific answer.");return
            asked=self.phase;self.absorb_details(text,asked);self.ask_missing();return
        if self.phase=="slot":
            norm,_=normalize_spoken_time(text);slots=[s for s in SLOTS if s in norm]
            if normalized in {"same time","same","as scheduled","same slot","वही समय"}:slots=[self.visit["slot"]]
            if flags["ambiguous"] or UNCERTAIN.search(text) or len(slots)!=1:
                self.retry("I need one exact time.");return
            self.facts["requested_slot"]=slots[0];self.log("Detail: time","Explicit slot "+slots[0]);self.summary();return
        if self.phase=="approval":
            if interrupted and normalized in YES:
                self.log("Confirmation","Approval was spoken over an incomplete summary; asking again.")
                self.summary();return
            if normalized in NO:
                self.handoff(text,"I won't apply that request. A human will follow up.");return
            if normalized not in YES:
                self.retry("I need an explicit yes or no.");return
            self.log("Confirmation","Customer explicitly approved the spoken summary.")
            if self.choice=="2":self.finish("2","");return
            details="Problem: "+self.facts["problem"]+"; landmark: "+self.facts["landmark"]+"; time: "+self.facts["requested_slot"]
            self.finish(self.choice,details);return
        raise ValueError("Unknown call stage.")

def new_call(visit_id,language="en"):
    if language not in {"en","hi"}:raise ValueError("Unsupported recognition language.")
    # The HTTP handler serializes calls with its existing run lock.
    now=monotonic()
    for sid,c in list(SESSIONS.items()):
        if now-c.touched>TTL:SESSIONS.pop(sid,None)
    if len(SESSIONS)>=MAX_SESSIONS:raise RuntimeError("Too many active voice demos; end a call and retry.")
    visits,waiting=seed();visit=next((v for v in visits if v["id"]==visit_id),None)
    if visit is None:raise ValueError("Select a mock booking.")
    call=Call(visit,visits,waiting,language=language)
    call.say("Hi. Your repair visit is tomorrow at "+spoken_time(visit["slot"])+". "+PHASE_PROMPTS["intent"])
    call.log("Call studio","Mock booking loaded; no phone call placed.")
    SESSIONS[call.id]=call
    return call

def get_call(sid,seq=None):
    if not isinstance(sid,str) or len(sid)!=36:raise ValueError("Invalid session.")
    call=SESSIONS.get(sid)
    if not call or monotonic()-call.touched>TTL:SESSIONS.pop(sid,None);raise ValueError("Call expired; start again.")
    if seq is not None and seq!=call.seq:raise ValueError("Inactive turn; refresh the call.")
    return call

def end_call(sid,seq):
    call=get_call(sid,seq);SESSIONS.pop(sid,None)
    return {"ended":True,"decision":call.result["decision"] if call.result else None}
