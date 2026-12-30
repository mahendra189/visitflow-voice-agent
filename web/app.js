"use strict";
const $=id=>document.getElementById(id);
const state={seed:null,presets:[],busy:false,last:null,tests:new Map(),source:"Starting bookings, before simulation.",view:"after",voiceClips:[],voiceIndex:0,voicePlaying:false};
const labels={confirmed:"Visit confirmed",cancelled:"Visit cancelled",rescheduled:"Visit rescheduled",human:"Human review needed",pending_offer:"Waitlist offer pending"};
const statuses={booked:"Booked",confirmed:"Confirmed",held:"Held",pending_offer:"Pending offer",waitlist_booked:"Waitlist booked",cancelled:"Cancelled"};
const motion=()=>matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth";
function decisionBadge(action){return el("span",(action||"unknown").replaceAll("_"," ").toUpperCase(),"decision-badge "+(action||"unknown"));}
function scenarioStatus(){
 const p=state.presets.find(x=>x.id===$("preset").value);if(!p)return;
 const same=$("visit").value===p.visit_id&&(selected("choice")===(p.choice??"none"))&&$("reply").value===p.reply;
 $("scenarioStatus").textContent="Scenario: "+p.name+(same?"":" · modified reply")+" · "+(selected("mode")==="model"?"Local Qwen":"Baseline");
}
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function selected(name){return document.querySelector('input[name="'+name+'"]:checked')?.value}
function setChoice(v){const radio=document.querySelector('input[name="choice"][value="'+(v===null?"none":v)+'"]');if(radio)radio.checked=true;}
function fillPreset(id){stopVoice();const p=state.presets.find(x=>x.id===id);if(!p)return;$("preset").value=id;$("visit").value=p.visit_id;setChoice(p.choice);$("reply").value=p.reply;updateReply(); }
function updateReply(){$("reply").disabled=state.busy;scenarioStatus();}
function clearOutcome(){stopVoice();state.last=null;state.view="after";state.source="Starting bookings, before simulation.";$("timeline").hidden=true;$("reviewPanel").hidden=true;$("comparison").hidden=true;$("scheduleDiff").hidden=true;$("queueRows").replaceChildren(el("p","No cases awaiting review.","quiet"));$("queueCount").textContent="0";$("scheduleChangeCount").textContent="No changes yet";$("before").setAttribute("aria-pressed","false");$("after").setAttribute("aria-pressed","true");$("runStatus").textContent="Ready";$("resultContext").textContent="Follow the actual graph execution and decisions.";$("decision").className="outcome empty";$("decision").replaceChildren(el("div","○","outcome-icon"),el("div"));const body=$("decision").lastChild;body.append(el("strong","Ready to simulate"),el("p","Choose a customer response and run the graph to see the result here."));$("transcript").replaceChildren(el("p","No call has been simulated yet.","quiet"));$("json").textContent="—";$("events").textContent="—";$("error").hidden=true;document.querySelectorAll(".node").forEach(n=>n.classList.remove("executed","skipped"));}
function renderSchedule(visits,waiting,source,highlight=false){
 $("waitCount").textContent=waiting.length;
 $("holdCount").textContent=visits.filter(v=>v.status==="held").length;
 $("scheduleSubtitle").textContent=source;
 const body=$("scheduleBody");body.replaceChildren();
 for(const tech of ["T1","T2","T3"]){
   const tr=el("tr");tr.append(el("th",tech));tr.firstChild.scope="row";
   for(const slot of ["09:00","11:00","14:00","16:00"]){
     const visit=visits.find(v=>v.technician===tech&&v.slot===slot&&v.status!=="cancelled");
     const td=el("td");const card=el("div",undefined,"slot "+(visit?visit.status:"empty-slot"));
     if(visit){card.append(el("b",visit.id),el("small",statuses[visit.status]||visit.status));}
     else card.append(el("small","Available"));
     if(highlight&&slotLabel(activeAt(state.seed.visits,tech,slot))!==slotLabel(visit)){
        card.classList.add("changed");card.append(el("span","Changed","changed-label"));
     }
     td.append(card);tr.append(td);
   }
   body.append(tr);
 }
 const waitingCards=$("waitingCards");waitingCards.replaceChildren();
 for(const w of [...waiting].sort((a,b)=>a.order-b.order)){
   const item=el("span",undefined,"waitlist-customer");item.append(el("b",w.customer_id),el("small",w.ready?"Ready · #"+w.order:"Not ready"));waitingCards.append(item);
 }
 if(!waiting.length)waitingCards.append(el("p","No customers remaining on the waitlist.","quiet"));
}
function renderCases(){
 const list=$("caseList");list.replaceChildren();
 for(const p of state.presets.filter(x=>x.id.startsWith("0"))){
   const row=el("article",undefined,"case-row");const heading=el("div",undefined,"case-heading");
   const r=state.tests.get(p.id);
   heading.append(el("strong",p.id.slice(0,2)+" · "+p.name),el("span",r?(r.pass?"PASS":"FAIL"):"NOT RUN","badge "+(r?(r.pass?"pass":"fail"):"")));
   const desc=el("div",undefined,"case-details");desc.append(el("small","Key: "+(p.choice??"No answer")),el("p",p.reply||"No customer reply."),el("small","Expected: "+(p.expected||"unspecified")));
   if(r){const outcome=el("div",undefined,"case-outcome");outcome.append(decisionBadge(r.decision),el("p",r.reason));desc.append(outcome);}
   const btn=el("button","Load case","secondary");btn.type="button";btn.setAttribute("aria-label","Load "+p.name);btn.disabled=state.busy;
   btn.onclick=()=>{fillPreset(p.id);document.querySelector(".simulator").scrollIntoView({block:"start",behavior:motion()});$("run").focus({preventScroll:true})};
   row.append(heading,desc,btn);list.append(row);
 }
}
function resultView(r,source){
 stopVoice();state.last=r;state.source=source;$("resultContext").textContent=source+" · Displaying "+r.visit_id;state.view="after";$("before").setAttribute("aria-pressed","false");$("after").setAttribute("aria-pressed","true");renderTimeline(r);renderReview(r);renderDiff(r);if(r.review_pending)startReview(r);const human=!!r.human;const decision=$("decision");decision.className="outcome "+(human?"human":"");decision.replaceChildren();
 const icon=el("div",human?"!":"✓","outcome-icon");icon.setAttribute("aria-hidden","true");
 const text=el("div");text.append(decisionBadge(r.decision),el("strong",labels[r.decision]||r.decision),el("p",r.reason));
 const offers=r.events.filter(e=>e.event==="waitlist_offer");
 for(const offer of offers){const item=el("div",undefined,"offer-summary");item.append(decisionBadge("pending_offer"),el("p",offer.customer_id+" · "+offer.technician+" · "+offer.slot+" — reserved, awaiting customer confirmation."));text.append(item);}
 decision.append(icon,text);
 $("runStatus").textContent=human?"Handoff":"Completed";document.querySelectorAll(".node").forEach(n=>{n.classList.toggle("executed",r.events.some(e=>e.node===n.dataset.node));n.classList.toggle("skipped",!r.events.some(e=>e.node===n.dataset.node));});
 const transcript=$("transcript");transcript.replaceChildren();
 let b=el("div",undefined,"bubble");b.append(el("b","Calling agent"),el("span",r.message||""));transcript.append(b);
 b=el("div",undefined,"bubble customer");b.append(el("b","Customer"),el("span",("Keypad: "+(r.choice??"No answer")+(r.reply?"\n"+r.reply:""))));transcript.append(b);
 if(r.answer){b=el("div",undefined,"bubble");b.append(el("b","FAQ response"),el("span",r.answer));transcript.append(b);}
 $("json").textContent=r.details?JSON.stringify(r.details,null,2):"No extraction needed for this route.";
 $("events").textContent=JSON.stringify(r.events,null,2);
 renderSchedule(r.visits,r.waiting,source,true);
}
function showBatch(results){$("batchLog").hidden=false;const list=$("batchRows");list.replaceChildren();for(const r of results){const row=el("div",undefined,"log-row");const d=el("div");d.append(el("strong",r.visit_id+" · "+labels[r.decision]),decisionBadge(r.decision),el("small",r.reason));row.append(d,el("span",r.pass?"PASS":"FAIL","badge "+(r.pass?"pass":"fail")));list.append(row)}}
function busy(flag,action){state.busy=flag;for(const id of ["run","compare","batch","testAll","reset","preset","visit","reply","reviewer"]){$(id).disabled=flag;}for(const i of document.querySelectorAll('input[type="radio"]'))i.disabled=flag;if(!flag)updateReply();for(const b of $("caseList").querySelectorAll("button"))b.disabled=flag;$("run").textContent=flag&&action==="single"?"Running simulation…":"Run simulation";$("batch").textContent=flag&&action==="batch"?"Running full day…":"Run full day";$("testAll").textContent=flag&&action==="tests"?"Running tests…":"Run all 8 tests";$("compare").textContent=flag&&action==="compare"?"Comparing actual runs…":"Compare baseline and Qwen";}
async function run(action){if(state.busy)return;state.last=null;busy(true,action);$("error").hidden=true;$("runStatus").textContent="Executing";try{
 const mode=selected("mode")||"baseline";
 const response=await fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action,mode,reviewer:$("reviewer").checked,preset:$("preset").value,visit_id:$("visit").value,choice:selected("choice")==="none"?null:selected("choice"),reply:$("reply").value})});
 const data=await response.json();if(!response.ok)throw new Error(data.error||"Request failed.");
 if(action==="compare"){resultView(data.result,"Qwen result of an independent two-engine comparison.");showComparison(data.comparison);$("batchLog").hidden=true;renderQueue(data.result,data.results);}
 else if(action==="tests"){for(const r of data.results)state.tests.set(r.case_id,r);renderCases();resultView(data.result,"Last independent test shown; each case starts fresh.");$("batchLog").hidden=true;}
 else if(action==="batch"){resultView(data.result,"Full-day simulation completed. 10 original calls processed.");showBatch(data.results);}
 else{resultView(data.result,(mode==="model"?"Local Qwen":"Deterministic baseline")+" · single scenario (fresh seed).");$("batchLog").hidden=true;
    const preset=state.presets.find(p=>p.id===$("preset").value);
    if(preset?.id.startsWith("0")&&data.result.expected===preset.expected){state.tests.set(preset.id,data.result);renderCases();}
 }
 if(action!=="compare"){$("comparison").hidden=true;renderQueue(data.result,data.results);}
 }catch(e){$("runStatus").textContent="Error";$("error").hidden=false;$("error").textContent=e.message||"Could not run the simulation."}finally{busy(false,action)}}
async function init(){
 try{const r=await fetch("/api/state");if(!r.ok)throw Error("Could not load demo data.");state.seed=await r.json();state.presets=state.seed.presets;
  for(const p of state.presets)$("preset").append(el("option",p.name));Array.from($("preset").options).forEach((o,i)=>o.value=state.presets[i].id);
  for(const v of state.seed.visits){const o=el("option",v.id+" · "+v.technician+" · "+v.slot);o.value=v.id;$("visit").append(o);}
  fillPreset(state.presets[0].id);renderSchedule(state.seed.visits,state.seed.waiting,"Starting bookings, before simulation.");renderCases();
 }catch(e){$("error").hidden=false;$("error").textContent=e.message;$("run").disabled=true;$("batch").disabled=true;$("testAll").disabled=true;}
}
$("preset").addEventListener("change",e=>fillPreset(e.target.value));document.querySelectorAll('input[name="choice"]').forEach(i=>i.addEventListener("change",updateReply));
$("reply").addEventListener("input",scenarioStatus);$("visit").addEventListener("change",scenarioStatus);document.querySelectorAll('input[name="mode"]').forEach(i=>i.addEventListener("change",scenarioStatus));
$("run").onclick=()=>run("single");$("compare").onclick=()=>run("compare");$("batch").onclick=()=>run("batch");$("testAll").onclick=()=>run("tests");
$("before").onclick=()=>setSnapshot("before");$("after").onclick=()=>setSnapshot("after");$("voicePlay").onclick=()=>state.voicePlaying?stopVoice():playVoice();
$("reset").onclick=()=>{if(!state.seed)return;state.tests.clear();renderCases();clearOutcome();fillPreset(state.presets[0].id);renderSchedule(state.seed.visits,state.seed.waiting,"Starting bookings, before simulation.");$("batchLog").hidden=true;};
document.querySelectorAll(".rail nav a").forEach(a=>a.onclick=()=>{document.querySelectorAll(".rail nav a").forEach(x=>x.classList.remove("active"));a.classList.add("active")});
function fmtMs(ms){return Number.isFinite(ms)?(ms>=1000?(ms/1000).toFixed(2)+" s":ms<1?"<1 ms":ms.toFixed(1)+" ms"):"—";}
function renderTimeline(r){
 const rows=$("timelineRows");rows.replaceChildren();$("timeline").hidden=false;$("totalTime").textContent="Total "+fmtMs(r.duration_ms);
 const nodeNames={calling:"Calling agent",detail:"Detail agent",decision:"Decision agent",waitlist_offer:"Waitlist offer",human_handoff:"Human handoff",system_one_review:"System One review"};
 for(const ev of r.events){
  let description="";
  if(ev.node==="calling")description="Key "+(ev.choice??"no answer")+" · "+(ev.status||"recorded");
  if(ev.node==="detail")description=ev.error?"Extraction failed: "+ev.error:(ev.faq_id?"Approved FAQ "+ev.faq_id+" retrieved":"Structured customer details validated");
  if(ev.node==="decision")description=ev.reason||ev.action;
  if(ev.node==="waitlist_offer")description=ev.customer_id+" · "+ev.technician+" · "+ev.slot+" reserved, awaiting confirmation";
  if(ev.node==="human_handoff")description=ev.reason;
  if(ev.node==="system_one_review")description=ev.status==="available"?"Advisory check complete; policy unchanged":("Advisory review "+ev.status);
  const row=el("div",undefined,"trace-row "+(ev.node==="human_handoff"?"warning-row":""));const center=el("div");center.append(el("b",nodeNames[ev.node]||ev.node),el("small",description||"Completed"));
  row.append(el("div",undefined,"trace-mark"),center,el("span",fmtMs(ev.duration_ms),"trace-ms"));rows.append(row);
 }
}
function renderReview(r){
 const panel=$("reviewPanel"),content=$("reviewContent"),b=state.seed?.benchmark;
 panel.hidden=!r.reviewer&&!r.review_pending;content.replaceChildren();$("reviewBenchmark").textContent="";
 if(r.review_pending&&!r.reviewer){$("reviewStatus").textContent="Reviewing asynchronously";content.append(el("p","Policy finished. The independent local reviewer is still running. You can continue working.","quiet"));return;}
 if(!r.reviewer)return;const rev=r.reviewer;
 $("reviewStatus").textContent=rev.status==="available"?"Advisory only":rev.status;
 if(rev.status!=="available"){content.append(el("p",rev.reason||"Reviewer not available.","quiet"));return;}
 const top=el("div",undefined,"review-summary");
 const left=el("div");left.append(el("small","Tev1 interpretation"),el("strong",rev.intent.replaceAll("_"," ")));
 const right=el("div");right.append(el("small","Final scheduling policy"),el("strong",labels[rev.policy_decision]||rev.policy_decision));
 top.append(left,right);content.append(top);
 const note=el("p",rev.disagreements.length?"Disagreement detected: "+rev.disagreements.map(x=>x.replaceAll("_"," ")).join(", ")+". Booking outcome unchanged.":"No high-score disagreement on this run. Booking outcome unchanged.","review-alert "+(rev.disagreements.length?"warning-review":""));
 content.append(note);
 const risk=el("div",undefined,"risk-list");
 const riskLabels={urgent:"Safety hazard",opt_out:"Do not call",contradiction:"Conflicting availability",ambiguous:"Ambiguous timing"};
 for(const [key,value] of Object.entries(rev.risk_scores)){
  const row=el("div",undefined,"risk-row"),heading=el("div");heading.append(el("b",riskLabels[key]||key),el("span",Math.round(value*100)+"%"+(rev.suggested_flags.includes(key)?" · Flagged":"")));
  const progress=el("progress");progress.max=1;progress.value=value;progress.setAttribute("aria-label",riskLabels[key]||key);if(rev.suggested_flags.includes(key))row.classList.add("flagged");row.append(heading,progress);risk.append(row);
 }
 content.append(risk,el("p","Raw model scores, not calibrated safety probabilities. Advisory threshold "+Math.round(rev.threshold*100)+"%. "+fmtMs(rev.latency_ms)+" local inference.","quiet"));
 if(b){const missed=Object.values(b.flags).reduce((a,x)=>a+x.fn,0),falseFlags=Object.values(b.flags).reduce((a,x)=>a+x.fp,0);$("reviewBenchmark").textContent="Fixed synthetic evaluation: "+b.intent_correct+"/"+b.total+" intent labels correct; "+missed+" missed flags and "+falseFlags+" false flags across four labels. Reviewer remains shadow-only.";}
}
async function startReview(r){
 const runId=r.run_id;
 try{
   const response=await fetch("/api/review",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({run_id:runId})});
   const data=await response.json();
   if(!response.ok)throw new Error(data.error||"Reviewer unavailable");
   if(state.last?.run_id!==runId || data.run_id!==runId)return;
   state.last.reviewer=data.reviewer;state.last.review_pending=false;state.last.events=[...state.last.events,data.event];
   renderTimeline(state.last);renderReview(state.last);
 }catch(e){
   if(state.last?.run_id!==runId)return;
   state.last.review_pending=false;state.last.reviewer={status:"unavailable",reason:e.message||"Local reviewer unavailable"};renderReview(state.last);
 }
}
function activeAt(visits,t,slot){return visits.find(v=>v.technician===t&&v.slot===slot&&v.status!=="cancelled");}
function slotLabel(v){return v?v.id+" ("+(statuses[v.status]||v.status)+")":"Available";}
function renderDiff(r){
 const rows=$("diffRows");rows.replaceChildren();let count=0;
 for(const t of ["T1","T2","T3"])for(const slot of ["09:00","11:00","14:00","16:00"]){
  const before=activeAt(state.seed.visits,t,slot),after=activeAt(r.visits,t,slot);
  if(slotLabel(before)===slotLabel(after))continue;
  count++;const row=el("div",undefined,"diff-row");row.append(el("b",t+" · "+slot),el("span",slotLabel(before)+" → "+slotLabel(after)));rows.append(row);
 }
 $("scheduleChangeCount").textContent=count?count+" affected slot"+(count===1?"":"s"):"No slot changes";
 $("scheduleDiff").hidden=count===0;
}
function setSnapshot(view){
 if(!state.seed)return;state.view=view;$("before").setAttribute("aria-pressed",String(view==="before"));$("after").setAttribute("aria-pressed",String(view==="after"));
 if(view==="before"||!state.last)renderSchedule(state.seed.visits,state.seed.waiting,"Before simulation · original ten mock visits.");
 else renderSchedule(state.last.visits,state.last.waiting,state.source,true);
}
function renderQueue(r,results){
 const items=(results||[r]).filter(x=>x.human);const rows=$("queueRows");rows.replaceChildren();$("queueCount").textContent=items.length;
 for(const item of items){
  const v=item.visits.find(x=>x.id===item.visit_id);const p=state.presets.find(x=>x.id===item.case_id);
  const card=el("article",undefined,"queue-strip");card.append(el("b",(p?p.name+" · ":"")+item.visit_id+(v?" · "+v.technician+" · "+v.slot:"")),decisionBadge("human"),el("small",item.reason));rows.append(card);
 }
 if(!items.length)rows.append(el("p","No cases awaiting review.","quiet"));
}
function showComparison(c){
 const grid=$("compareGrid");grid.replaceChildren();$("comparison").hidden=false;
 const agree=c.baseline.decision===c.model.decision;$("agreement").textContent=agree?"Same decision":"Different decisions";
 for(const [name,r,cls] of [["Deterministic baseline",c.baseline,""],["Local Qwen 3.5 · 2B",c.model,"model"]]){
  const card=el("article",undefined,"compare-card "+cls);const top=el("div",undefined,"compare-top");top.append(el("h3",name),el("span",fmtMs(r.duration_ms),"time-pill"));card.append(top,decisionBadge(r.decision),el("strong",labels[r.decision]||r.decision),el("p",r.reason),el("pre",JSON.stringify(r.details||{},null,2)));grid.append(card);
 }
 $("comparison").scrollIntoView({block:"start",behavior:motion()});
}
function stopVoice(reset=true){
 const player=$("voicePlayer");player.pause();if(reset&&Number.isFinite(player.duration))player.currentTime=0;state.voicePlaying=false;state.voiceClips=[];$("voicePlay").textContent="Play";$("voicePlay").setAttribute("aria-label","Play simulated voice call");$("voiceProgress").value=0;$("voiceStatus").textContent="Local recording · no phone calls";
}
function playClip(){
 if(state.voiceIndex>=state.voiceClips.length){stopVoice();$("voiceStatus").textContent="Sample completed · no calls placed";return;}
 const clip=state.voiceClips[state.voiceIndex];const player=$("voicePlayer");player.src="/audio/"+clip+".m4a";$("voiceStatus").textContent=clip==="greeting"?"Playing greeting":"Playing "+clip.replace("_"," ")+" sample";$("voiceProgress").value=0;
 player.play().catch(()=>{stopVoice();$("voiceStatus").textContent="Audio unavailable. You can retry."});
}
function playVoice(){
 if(state.voicePlaying)return;const key=selected("choice");let clip={"1":"confirm","2":"cancel","3":"reschedule","7":"invalid","none":"no_answer"}[key]||"invalid";if(state.last?.human&&state.last.visit_id===$("visit").value&&state.last.choice===(key==="none"?null:key)&&state.last.reply===$("reply").value)clip="handoff";state.voiceClips=["greeting",clip];state.voiceIndex=0;state.voicePlaying=true;$("voicePlay").textContent="Stop";$("voicePlay").setAttribute("aria-label","Stop simulated voice call");playClip();
}
$("voicePlayer").addEventListener("timeupdate",()=>{const p=$("voicePlayer");if(Number.isFinite(p.duration)&&p.duration>0)$("voiceProgress").value=p.currentTime/p.duration});
$("voicePlayer").addEventListener("ended",()=>{if(state.voicePlaying){state.voiceIndex++;playClip()}});
$("voicePlayer").addEventListener("error",()=>{if(state.voicePlaying){stopVoice();$("voiceStatus").textContent="Audio unavailable. You can retry."}});
init();
