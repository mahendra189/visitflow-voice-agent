"""Loopback-only interactive UI for synthetic fixtures. No actual phone calls."""
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Lock
from collections import OrderedDict
from time import monotonic, perf_counter
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from urllib.parse import urlparse, parse_qs
from .fixtures import CASES, SUCCESS, BILINGUAL, BATCH, seed
from .main import run_case

WEB=Path(__file__).resolve().parent.parent/"web"
FREE_TEXT=[
 ("free_english","V01","1","My washing machine is leaking. I live by the red gate, and 09:00 works for me.","confirmed"),
 ("free_hindi","V04","3","मेरा फ्रिज ठंडा नहीं कर रहा है। नीले गेट के पास आइए, 16:00 बजे ठीक रहेगा।","rescheduled"),
]
PRESETS=[SUCCESS,BILINGUAL,*FREE_TEXT,*CASES]
NAMES={
 "success_cancel":"Explicit cancellation","success_hindi":"Hindi reschedule",
 "free_english":"Free-text English · compare engines","free_hindi":"Free-text Hindi · compare engines",
 "01_invalid":"Invalid key","02_no_answer":"No answer","03_contradiction":"Contradictory confirmation",
 "04_ambiguous":"Ambiguous time","05_full":"Slot already full","06_urgent":"Urgent safety concern",
 "07_unknown_price":"Unknown repair cost","08_optout":"Do not call again",
}
def state():
    visits,waiting=seed()
    benchmark=None
    try:
        artifact=WEB.parent/"artifacts"/"systemone-benchmark.json"
        if artifact.stat().st_size<500000:
            b=json.loads(artifact.read_text())["summary"]
            benchmark={k:b[k] for k in ("total","available","intent_correct","threshold","flags","warm_median_ms")}
    except (OSError,ValueError,KeyError,TypeError):pass
    return {"visits":visits,"waiting":waiting,"presets":[dict(id=c[0],name=NAMES[c[0]],visit_id=c[1],choice=c[2],reply=c[3],expected=c[4]) for c in PRESETS],"benchmark":benchmark}
class SimulationRequest(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    action: Literal["single","batch","tests","compare"]="single"
    mode: Literal["baseline","model"]="baseline"
    reviewer: bool=False
    preset: str | None=None
    visit_id: str | None=None
    choice: str | None=Field(default=None,max_length=3)
    reply: str=Field(default="",max_length=2000)

RUN_LOCK=BoundedSemaphore(1)
REVIEW_LOCK=BoundedSemaphore(1)
PREVIEW_LOCK=Lock()
PREVIEWS=OrderedDict()
class ReviewRequest(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    run_id: str=Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

def register_preview(result,enabled):
    if not enabled:return result
    with PREVIEW_LOCK:
        PREVIEWS[result["run_id"]]=(monotonic(),dict(result))
        while len(PREVIEWS)>24:PREVIEWS.popitem(last=False)
    return {**result,"review_pending":True}

def review_preview(run_id):
    with PREVIEW_LOCK:
        entry=PREVIEWS.pop(run_id,None)
    if not entry or monotonic()-entry[0]>180:
        raise ValueError("Preview expired; rerun the scenario.")
    from .reviewer import review_result
    start=perf_counter();result=review_result(entry[1])
    event={"node":"system_one_review","status":result["status"],"advisory_only":True,
           "disagreements":result.get("disagreements",[]),"duration_ms":round((perf_counter()-start)*1000,3)}
    return {"run_id":run_id,"reviewer":result,"event":event}

STATIC_FILES={"/index.html":"index.html","/style.css":"style.css","/app.js":"app.js","/favicon.svg":"favicon.svg"}
STATIC_FILES.update({"/live":"live.html","/live.html":"live.html","/live.css":"live.css","/live.js":"live.js"})
STATIC_FILES.update({f"/audio/{name}.m4a":f"audio/{name}.m4a" for name in ("greeting","confirm","cancel","reschedule","invalid","no_answer","handoff")})

def simulate(payload):
    payload=SimulationRequest.model_validate(payload).model_dump()
    model="qwen3.5:2b" if payload.get("mode")=="model" else None
    action=payload.get("action","single")
    review=payload.get("reviewer",False)
    if action=="batch":
        schedule=None; results=[]
        for c in BATCH:
            result=run_case(c,model,False,schedule)
            schedule=(result["visits"],result["waiting"]);results.append(result)
        return {"result":register_preview(results[-1],review),"results":results,"mode":"model" if model else "baseline"}
    if action=="tests":
        results=[run_case(c,model) for c in CASES]
        return {"result":register_preview(results[-1],review),"results":results,"mode":"model" if model else "baseline"}
    preset=next((c for c in PRESETS if c[0]==payload.get("preset")),None)
    visit=payload.get("visit_id");choice=payload.get("choice");reply=payload.get("reply","")
    if visit not in {f"V{i:02}" for i in range(1,11)}:raise ValueError("Choose a demo visit.")
    if choice is not None and (not isinstance(choice,str) or len(choice)>3):raise ValueError("Invalid keypad response.")
    if not isinstance(reply,str) or len(reply)>2000:raise ValueError("Reply must be under 2,000 characters.")
    expected=preset[4] if preset and (visit,choice,reply)==preset[1:4] else None
    case=("interactive",visit,choice,reply,expected)
    if action=="compare":
        # Same mock input and fresh schedule, two actual independent executions.
        baseline=run_case(case)
        qwen=register_preview(run_case(case,"qwen3.5:2b"),review)
        return {"result":qwen,"results":[qwen],"mode":"comparison","comparison":{"baseline":baseline,"model":qwen}}
    result=register_preview(run_case(case,model),review)
    return {"result":result,"results":[result],"mode":"model" if model else "baseline"}

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)
    def security_headers(self):
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        live_page=urlparse(self.path).path in {"/live","/live.html"}
        self.send_header("Permissions-Policy","camera=(), microphone=(self), geolocation=()" if live_page else "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; media-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    def response(self,data,code,mime):
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.security_headers()
        self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass
    def send_json(self,value,code=200):
        self.response(json.dumps(value,ensure_ascii=False).encode(),code,"application/json; charset=utf-8")
    def allowed(self,landing=False):
        port=self.server.server_port
        hosts={f"127.0.0.1:{port}",f"localhost:{port}"}
        origins={"http://"+host for host in hosts}
        if self.headers.get("Host","") not in hosts or (self.headers.get("Origin") and self.headers["Origin"] not in origins):return False
        if self.headers.get("Sec-Fetch-Site") not in {"cross-site","same-site"}:return True
        return landing and self.headers.get("Sec-Fetch-Mode")=="navigate" and self.headers.get("Sec-Fetch-Dest")=="document" and self.headers.get("Sec-Fetch-User")=="?1"
    def do_GET(self):
        parsed=urlparse(self.path);path=parsed.path
        if not self.allowed(landing=path in {"/","/index.html","/live","/live.html"}):return self.send_json({"error":"Local access only."},403)
        if path=="/api/live/state":
            from .live import availability
            v,w=seed()
            return self.send_json({"visits":v,"waiting":w,"availability":availability()})
        if path=="/api/live/audio":
            from .live import get_call,synthesize
            if not RUN_LOCK.acquire(blocking=False):return self.send_json({"error":"Local model busy."},429)
            try:
                query=parse_qs(parsed.query,strict_parsing=True)
                if set(query)!={"id","seq"} or any(len(v)!=1 for v in query.values()):raise ValueError
                call=get_call(query["id"][0],int(query["seq"][0]))
                if call.audio is None:call.audio=synthesize(call.prompt)
                return self.response(call.audio,200,"audio/wav")
            except (ValueError,TypeError):return self.send_json({"error":"Invalid voice turn."},400)
            except Exception:return self.send_json({"error":"Local voice output unavailable."},503)
            finally:RUN_LOCK.release()
        if path=="/api/state":return self.send_json(state())
        if path=="/":path="/index.html"
        name=STATIC_FILES.get(path)
        if name is None:return self.send_json({"error":"Not found."},404)
        f=(WEB/name).resolve()
        if not f.is_relative_to(WEB.resolve()) or not f.is_file():return self.send_json({"error":"Not found."},404)
        mime=mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        self.response(f.read_bytes(),200,mime)
    def live_post(self,path):
        from .live import new_call,get_call,end_call,decode_audio
        from .speech import MAX_BYTES
        media=self.headers.get("Content-Type","").split(";")[0].strip().lower()
        if not RUN_LOCK.acquire(blocking=False):return self.send_json({"error":"Local model busy. Retry this turn."},429)
        try:
            if self.headers.get("Transfer-Encoding"):raise ValueError
            n=int(self.headers.get("Content-Length","0"))
            if path=="/api/live/turn":
                if media not in {"audio/wav","audio/x-wav"}:return self.send_json({"error":"PCM WAV required."},415)
                if not 44<=n<=MAX_BYTES:raise ValueError
                call=get_call(self.headers.get("X-VisitFlow-Session"),int(self.headers.get("X-VisitFlow-Turn","-1")))
                raw=self.rfile.read(n)
                if len(raw)!=n:raise ValueError
                text,ms,seconds=decode_audio(raw,call.language,call.phase)
                call.receive(text,"microphone/WAV",ms,seconds,interrupted=self.headers.get("X-VisitFlow-Interrupted")=="1")
                return self.send_json(call.public())
            if media!="application/json":return self.send_json({"error":"JSON body required."},415)
            if not 1<=n<=9000:raise ValueError
            raw=self.rfile.read(n)
            if len(raw)!=n:raise ValueError
            payload=json.loads(raw)
            if type(payload) is not dict:raise ValueError
            if path=="/api/live/start":
                if set(payload) not in ({"visit_id"},{"visit_id","language"}) or type(payload["visit_id"]) is not str:raise ValueError
                return self.send_json(new_call(payload["visit_id"],payload.get("language","en")).public())
            fields={"id","seq","reply"} if path=="/api/live/text" else {"id","seq"}
            if set(payload)!=fields or type(payload["id"]) is not str or type(payload["seq"]) is not int:raise ValueError
            if path=="/api/live/end":return self.send_json(end_call(payload["id"],payload["seq"]))
            if type(payload["reply"]) is not str or len(payload["reply"])>2000:raise ValueError
            call=get_call(payload["id"],payload["seq"]);call.receive(payload["reply"],"typed")
            return self.send_json(call.public())
        except (ValueError,TypeError,KeyError,TimeoutError):return self.send_json({"error":"Invalid or expired voice turn. Start a new call if needed."},400)
        except Exception:return self.send_json({"error":"Local speech session unavailable. No additional booking change was authorized."},503)
        finally:RUN_LOCK.release()
    def do_POST(self):
        if not self.allowed():return self.send_json({"error":"Local access only."},403)
        if self.path in {"/api/live/start","/api/live/turn","/api/live/text","/api/live/end"}:return self.live_post(self.path)
        if self.path not in {"/api/run","/api/review"}:return self.send_json({"error":"Not found."},404)
        if self.headers.get("Content-Type","").split(";")[0].strip().lower()!="application/json":return self.send_json({"error":"JSON body required."},415)
        try:
            n=int(self.headers.get("Content-Length","0"))
            if n<1 or n>12000:return self.send_json({"error":"Invalid request size."},400)
            raw=json.loads(self.rfile.read(n))
            payload=(ReviewRequest if self.path=="/api/review" else SimulationRequest).model_validate(raw).model_dump()
        except (ValueError,TypeError,TimeoutError):
            return self.send_json({"error":"Invalid simulation request."},400)
        if self.path=="/api/review":
            if not REVIEW_LOCK.acquire(blocking=False):return self.send_json({"error":"Reviewer busy; try another simulation when it is finished."},429)
            try:return self.send_json(review_preview(payload["run_id"]))
            except ValueError:return self.send_json({"error":"Preview expired; rerun the scenario."},400)
            except Exception:return self.send_json({"error":"Reviewer unavailable."},503)
            finally:REVIEW_LOCK.release()
        if not RUN_LOCK.acquire(blocking=False):
            return self.send_json({"error":"A simulation is already running. Try again shortly."},429)
        try:
            return self.send_json(simulate(payload))
        except (ValidationError,ValueError,TypeError,KeyError):
            return self.send_json({"error":"Choose a valid scenario and mock reply."},400)
        except Exception:
            return self.send_json({"error":"Simulation failed. Try the baseline or check the local model."},500)
        finally:RUN_LOCK.release()

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--port",type=int,default=8766);args=p.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    print(f"Shramii workbench: http://127.0.0.1:{args.port}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=="__main__":main()
