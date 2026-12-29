"""Three-minute review video showing actual browser screenshots and local evidence."""
from pathlib import Path
import json, subprocess
from PIL import Image, ImageDraw, ImageFont, ImageOps
A=Path("artifacts"); OUT=A/"video-review";OUT.mkdir(exist_ok=True)
FONT="/System/Library/Fonts/Supplemental/Arial.ttf";BOLD="/System/Library/Fonts/Supplemental/Arial Bold.ttf"
def font(n,bold=False):return ImageFont.truetype(BOLD if bold else FONT,n)
scenes=[
(20,"Shramii dispatch workbench","10 mock visits · 3 technicians · 4 waiting customers","Shramii_Workbench_Desktop.png",(242,145,1406,980),
 "This is the local repair visit confirmation assignment. It uses a text simulation of ten mock visits, three technicians and four waiting customers. The interactive frontend calls the actual LangGraph engine. No real customer calls, private customer data or cloud services are involved."),
(25,"Calling → Detail → Decision","Actual execution, structured output, and human handoff","Shramii_Workbench_Qwen.png",(242,242,1407,1047),
 "The three agent nodes share state. Calling interprets the keypad choice; detail uses a LangChain prompt and validated structured output; decision alone can modify the schedule. The graph skips detail for explicit cancel or invalid keys, while urgent and opt-out signals route to review. The screenshot shows all three nodes executing for a reschedule."),
(30,"Hindi and English extraction","Local Qwen 3.5 2B · source evidence and exact slot","Shramii_Workbench_Qwen.png",(240,241,1406,1050),
 "This actual browser run sends a Hindi reply to the preinstalled local Qwen model. The displayed JSON contains the problem, landmark and preferred slot. In independent free-text tests, both Hindi and English passed. The model cannot invent missing fields or book an unsupported slot. Retrieval limits answers to approved FAQ text, including a mock inspection fee of 299 rupees. Unknown repair prices go to a human."),
(25,"Tomorrow’s schedule","Actual ten-call batch · two FIFO waitlist allocations","Shramii_Workbench_Schedule.png",None,
 "The initial cancellation releases technician one's nine o'clock reservation to the first ready waiting customer. The reschedule releases the original eleven o'clock slot to the second waiting customer. Held bookings are clearly marked and reserve capacity, but are not ready for dispatch. The database unique index rejects duplicate technician, date and time reservations."),
(30,"Eight required edge cases","Actual browser test panel · all eight expected handoffs","Shramii_Workbench_Tests.png",None,
 "All eight required scenarios passed: wrong key, no answer, contradictory availability, vague timing, full slot, urgent appliance issue, missing repair-price knowledge and do not call again. Each preserves the original booking pending human review. Opt-out prevents autonomous follow-up. The browser also verified reset, mobile layout and local inference. A repeat cancellation cannot release a second slot."),
(30,"Database integrity and recovery","Real PostgreSQL and MongoDB evidence",None,None,
 "PostgreSQL is the authoritative schedule with a unique active slot index, immutable call events and a durable outbox. During an actual test we stopped MongoDB. PostgreSQL committed the schedule and kept the audit event pending. Restarting Mongo delivered it once. Replaying the event added zero additional records, and replaying an old event could not overwrite a newer schedule. This is a small isolated prototype, not a production reservation service."),
(20,"Ready for candidate review","39 tests · 44 runtime packages audited · local-only prototype",None,None,
 "The source, README, integration design, threat model, flow and ten labeled training examples are in the repository. Thirty-nine automated tests passed. A dependency audit found no known advisory matches in 44 runtime packages. Hosted LangSmith traces require a privately configured key and are not claimed uploaded. The repository and submission still require candidate review.")
]
db=json.loads((A/"db-hardening-checks.json").read_text())
def frame(i,scene):
    duration,title,sub,source,crop,_=scene
    im=Image.new("RGB",(1280,720),"#102126");d=ImageDraw.Draw(im)
    d.text((38,22),title,font=font(43,True),fill="#edf8f5")
    d.text((40,81),sub,font=font(22),fill="#9dcec0")
    if source:
        shot=Image.open(A/source).convert("RGB")
        if crop:shot=shot.crop(crop)
        shot=ImageOps.contain(shot,(1206,545),Image.Resampling.LANCZOS)
        x=(1280-shot.width)//2;y=124+(545-shot.height)//2
        im.paste(shot,(x,y))
    else:
        lines=(["PostgreSQL: actual duplicate slot rejected","MongoDB stopped: SQL committed, audit event pending",f"MongoDB restarted: {db['recovered_events']} event delivered","Replay: no additional event; newer schedule preserved"] if i==5 else ["39 / 39 automated tests passed","8 / 8 required cases · 10 / 10 batch outcomes","44 runtime packages audited; no known matches","Pending: two hosted LangSmith trace links + approved repo submission"])
        d.rounded_rectangle((40,145,1240,655),radius=16,fill="#1b3739")
        for j,line in enumerate(lines):
            d.text((72,198+j*103),line,font=font(30,True),fill="#b9e9cb")
    d.text((40,685),"Actual mock-data run · Local prototype  |  "+f"{i+1}/7",font=font(16),fill="#a8bcb9")
    path=OUT/f"shot{i}.png";im.save(path);return path
parts=[]
for i,s in enumerate(scenes):
    img=frame(i,s);audio=OUT/f"voice{i}.aiff";vid=OUT/f"part{i}.mp4"
    subprocess.run(["say","-v","Samantha","-r","164","-o",str(audio),s[-1]],check=True)
    length=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(audio)]))
    tempo=max(1,length/(s[0]-.4))
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-loop","1","-framerate","24","-i",str(img),"-i",str(audio),"-af",f"atempo={tempo:.4f},apad","-t",str(s[0]),"-c:v","libx264","-preset","fast","-crf","21","-pix_fmt","yuv420p","-c:a","aac","-ar","48000","-b:a","128k",str(vid)],check=True);parts.append(vid)
concat=OUT/"concat.txt";concat.write_text("".join(f"file '{p.name}'\n" for p in parts))
subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(A/"Shramii_Assignment_Demo_v2.mp4")],check=True)
