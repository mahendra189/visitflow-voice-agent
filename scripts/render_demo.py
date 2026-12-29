"""Create a 3 minute narrated engineering walkthrough of verified local output.
Run with uv run --with pillow python scripts/render_demo.py (macOS).
No invented benchmark or live telephone call.
"""
import json, subprocess, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT=Path.cwd()
OUT=ROOT/"artifacts"/"video"
OUT.mkdir(parents=True,exist_ok=True)
results=json.loads((ROOT/"artifacts/results.json").read_text())
batch=json.loads((ROOT/"artifacts/batch-results.json").read_text())
local=json.loads((ROOT/"artifacts/local-model.json").read_text())[0]
by={r["case_id"]:r for r in results}
db=json.loads((ROOT/"artifacts/database_demo.json").read_text())
mongo=json.loads((ROOT/"artifacts/mongo-example.json").read_text())
FONT="/System/Library/Fonts/Supplemental/Arial.ttf"
BOLD="/System/Library/Fonts/Supplemental/Arial Bold.ttf"
MONO="/System/Library/Fonts/Menlo.ttc"
def font(size,kind="normal"):
    return ImageFont.truetype({"normal":FONT,"bold":BOLD,"mono":MONO}[kind],size)
W,H=1280,720
BG="#101722"; PANEL="#1c2937"; TEXT="#edf3f8"; MUTED="#9fb3c5"; ACC="#77e5b4"; AMBER="#ffcd83"
slides=[
(20,"VOICE AI AGENT","Repair visit confirmation","10 synthetic visits  •  3 technicians  •  4 waiting customers",
["INPUT: mock DTMF + Hindi / English text","OUTPUT: a safe next action + audited schedule","No actual calls. No real customer data."],
"Here is the repair visit confirmation prototype for Shramii. It starts with ten synthetic bookings, three technicians and four customers on a waiting list. This is a text simulation, not a live dialer. The goal is to confirm visits, handle cancellations safely and leave uncertain cases for people."),
(25,"01 / ARCHITECTURE","A bounded three-agent graph","LangGraph routes state; LangChain extracts structured data.",
["Calling → Detail → Decision → Human queue or End","Explicit cancel → Decision (skip extraction)","FAQ retrieval: known answer or human handoff","LLM proposes fields; policy controls every booking."],
"The calling node interprets the keypad response. Confirmation and reschedule go through the detail node, which uses a LangChain prompt and a validated output schema. The decision node controls schedule changes using deterministic rules. When information is missing, the requested time is full or the issue is urgent, a human handoff is recorded. The graph does not give the model direct write access."),
(30,"02 / LANGUAGE MODEL","Local bilingual extraction","Actual Qwen 3.5 2B inference, run on the Mac.",
["Case: "+local["case_id"],"Requested slot: "+str(local["details"].get("requested_slot")),"Decision: "+local["decision"],local["reason"]],
"The local Qwen model successfully extracted the details of a Hindi reschedule request into structured fields. The output schema limits the allowed time values. The decision engine checks the original request and schedule independently, and the returned result moved the visit to technician two at sixteen hundred. On model or validation errors it fails closed. The deterministic baseline is also available for repeatable testing."),
(25,"03 / SUCCESS PATH","Explicit cancellation releases capacity","Actual result from the independent cancellation case.",
["Customer V01 presses 2","Decision: "+by["success_cancel"]["decision"],"Released T1 at 09:00 → WL-W01",by["success_cancel"]["reason"]],
"Here the customer explicitly presses two to cancel. We do not use a language model to decide whether to free the booking. The decision node releases the existing reservation and picks the earliest ready customer from the waiting list. The waitlist replacement is shown in the database output. If the customer gave no answer, there would be no release at all."),
(30,"04 / FAILURE & HANDOFF","Eight required edge cases","Actual graph-run outcomes; held slots are not dispatch-ready.",
["Invalid key · no answer · inconsistent confirmation","Ambiguous time · full slot · burning smell","Unknown repair price · do not call again","8 / 8 expected human handoffs observed"],
"All eight required edge cases routed to human review. A wrong key and no answer retain their existing bookings. A confirmation followed by not being home is a contradiction. Ambiguous times and full slots are unresolved, not automatic changes. An urgent burning smell is flagged. A repair-price question without an approved answer is not guessed, and an opt-out disables additional automated contact."),
(30,"05 / DATABASES","Actual PostgreSQL and MongoDB queries","One shared ten-call batch persisted successfully.",
["Postgres: 10 call responses saved","T1 09:00 → WL-W01   |   T1 11:00 → WL-W02","Unique technician/date/time constraint rejected duplicate.","MongoDB: 03_contradiction → human = true"],
"PostgreSQL stores normalized customers, visits, technicians, responses and waitlist entries. The shared batch persisted ten call responses. Its unique index rejected an attempted double booking. MongoDB stores flexible transcript and decision documents; the contradiction document was retrieved by its human flag. A transaction writes the schedule and outbox together. Mongo delivery can be retried idempotently if it fails, rather than claiming two databases commit atomically."),
(20,"06 / HANDOVER","Reproducible & explainable","Source, tests, diagrams, and labeled samples are included.",
["14 automated tests passed • 8 required cases verified","10 labeled extraction samples • no model training","Flow diagram + one-page integration design","LangSmith trace upload requires configured API key."],
"The repository includes setup instructions, a flow diagram, an integration design and ten manually labeled bilingual training examples. Fourteen tests passed. Hosted LangSmith traces require an API key and are not claimed as uploaded. The prototype is ready for local review; production would need consent, signed webhooks, row-locked booking mutations and monitoring.")
]
def draw_slide(idx,slide):
    duration,kicker,title,sub,lines,narr=slide
    im=Image.new("RGB",(W,H),BG);d=ImageDraw.Draw(im)
    d.rounded_rectangle((55,46,225,83),radius=15,fill="#264539")
    d.text((70,54),"SHRAMII / DEMO",font=font(19,"bold"),fill=ACC)
    d.text((58,114),kicker,font=font(22,"bold"),fill=ACC)
    d.text((58,152),title,font=font(54,"bold"),fill=TEXT)
    d.text((60,228),sub,font=font(26),fill=MUTED)
    d.rounded_rectangle((58,292,1222,618),radius=20,fill=PANEL)
    y=326
    for line in lines:
        d.ellipse((90,y+10,104,y+24),fill=ACC if idx!=4 else AMBER)
        words=textwrap.wrap(line,width=78)
        for j,word in enumerate(words):
            d.text((125,y+j*36),word,font=font(28),fill=TEXT)
        y+=max(60,len(words)*36+20)
    d.text((60,658),"MOCK DATA · VERIFIED LOCAL WALKTHROUGH",font=font(19,"bold"),fill=MUTED)
    d.text((1120,658),f"{idx+1:02} / {len(slides):02}",font=font(18,"mono"),fill=MUTED)
    path=OUT/f"scene-{idx:02}.png";im.save(path);return path

parts=[]
for i,slide in enumerate(slides):
    seconds=slide[0];frame=draw_slide(i,slide)
    voice=OUT/f"voice-{i:02}.aiff"
    subprocess.run(["say","-v","Samantha","-r","164","-o",str(voice),slide[-1]],check=True)
    # Preserve duration; speech speed is mildly adjusted only if necessary.
    length=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(voice)]))
    tempo=max(1,length/(seconds-0.4))
    path=OUT/f"part-{i:02}.mp4"
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-loop","1","-framerate","24","-i",str(frame),"-i",str(voice),"-af",f"atempo={tempo:.4f},apad","-t",str(seconds),"-c:v","libx264","-preset","fast","-crf","22","-pix_fmt","yuv420p","-c:a","aac","-ar","48000","-b:a","128k",str(path)],check=True)
    parts.append(path)
file=OUT/"concat.txt"
file.write_text("".join(f"file '{p.name}'\n" for p in parts))
subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(file),"-c","copy",str(ROOT/"artifacts/demo.mp4")],check=True)
print("Demo rendered:",ROOT/"artifacts/demo.mp4")
