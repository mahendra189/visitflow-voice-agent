"use strict";
const $=id=>document.getElementById(id);
const S={seed:null,selected:null,call:null,busy:false,speaking:false,listening:false,voice:false,stream:null,ctx:null,processor:null,chunks:[],frames:0,firstSpeech:null,lastSpeech:null,started:0,generation:0,clock:null,recordTimer:null,opened:0,playbackToken:0,stopPlayback:null,bargeFrames:0,interrupted:false,playing:false,approvalHeard:false};
const phases=[["intent","Confirm, cancel or reschedule"],["problem","Appliance issue"],["landmark","Address landmark"],["slot","Preferred time"],["approval","Explicit confirmation"]];
const names={"1":"Confirm","2":"Cancel","3":"Reschedule",booked:"Booked",confirmed:"Confirmed",held:"Held",pending_offer:"Pending offer",waitlist_booked:"Waitlist booked",cancelled:"Cancelled"};
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function fmtms(ms){return Number.isFinite(ms)?ms>=1000?(ms/1000).toFixed(2)+" s":ms.toFixed(1)+" ms":"";}
function status(s,hint){$("status").lastElementChild.textContent=s;if(hint)$("callHint").textContent=hint;}
function error(s=""){$("error").hidden=!s;$("error").textContent=s;}
async function request(path,body,headers={}){const opt=body===undefined?{}:{method:"POST",headers,body};const r=await fetch(path,opt);const data=await r.json();if(!r.ok)throw Error(data.error||"Request failed.");return data;}
function json(path,payload){return request(path,JSON.stringify(payload),{"Content-Type":"application/json"});}
const active=()=>!!S.call&&S.call.phase!=="done"&&!S.call.closed;
function controls(){
 const running=active();
 $("start").hidden=running;$("startText").hidden=running;$("end").hidden=!running;
 $("start").disabled=S.busy||S.speaking||!S.seed?.availability.asr||!S.seed?.availability.tts;
 $("startText").disabled=S.busy||S.speaking||!S.seed;
 $("end").disabled=S.busy;$("language").disabled=running||S.busy||S.speaking;
 $("replay").hidden=!S.call||!!S.call.closed;$("replay").disabled=S.busy||S.speaking;
 $("replyNow").hidden=!S.listening;$("replyNow").disabled=!S.listening||S.busy;$("replyNow").textContent=S.speaking?"Interrupt agent":"Finish my reply";
 $("inputPanel").hidden=!running;
 for(const id of ["typed","send","wavFile"])$(id).disabled=!running||S.busy||S.speaking;
 for(const b of $("bookings").querySelectorAll("button"))b.disabled=running||S.busy||S.speaking;
}
function slotAt(visits,t,slot){return visits.find(v=>v.technician===t&&v.slot===slot&&v.status!=="cancelled");}
function slots(visits,waiting,changed=false){
 $("slots").replaceChildren();$("waitCount").textContent=waiting.length+" waiting";
 let diffs=0;
 for(const t of ["T1","T2","T3"]){const tr=el("tr");const th=el("th",t);th.scope="row";tr.append(th);
 for(const slot of ["09:00","11:00","14:00","16:00"]){
 const v=slotAt(visits,t,slot),before=slotAt(S.seed.visits,t,slot);const td=el("td");const box=el("div",undefined,"slot "+(v?v.status:"empty"));
 if(v){box.append(el("b",v.id),el("small",names[v.status]||v.status));}else box.append(el("small","Free"));
 if(changed&&(v?.id!==before?.id||v?.status!==before?.status)){box.classList.add("changed");diffs++;}
 td.append(box);tr.append(td);}
 $("slots").append(tr);}
 $("slotHint").textContent=changed?(diffs?diffs+" slot"+(diffs===1?"":"s")+" updated from starting schedule. Pending offers are not bookings.":"No slot changes."):"Schedule unchanged until a safe decision.";
}
function bookingList(){
 $("bookings").replaceChildren();
 for(const v of S.seed.visits){const b=el("button",undefined,"booking");b.type="button";b.setAttribute("aria-pressed",String(S.selected?.id===v.id));b.setAttribute("aria-label","Booking "+v.id+", customer "+v.customer_id+", "+v.technician+" "+v.slot);b.append(el("b",v.id+" · "+v.customer_id),el("small",v.technician+" · Booked"),el("span",v.slot));b.onclick=()=>{if(active())return;S.selected=v;bookingList();if(!S.call||S.call.closed||S.call.phase==="done"){$("callTitle").textContent="Customer "+v.customer_id;$("callMeta").textContent=v.id+" · "+v.technician+" · tomorrow at "+v.slot;}controls();};$("bookings").append(b);}
 $("bookingCount").textContent=S.seed.visits.length;
}
function render(){
 if(!S.seed)return;
 const c=S.call;
 if(c){
 $("callTitle").textContent="Customer "+c.visit.customer_id;$("callMeta").textContent=c.visit.id+" · "+c.visit.technician+" · tomorrow at "+c.visit.slot;
 $("prompt").textContent=c.prompt;$("turnCount").textContent=c.seq+" turn"+(c.seq===1?"":"s");$("transcript").replaceChildren();
 for(const m of c.transcript){const b=el("div",undefined,"bubble "+(m.speaker==="customer"?"customer":""));b.append(el("b",m.speaker==="agent"?"Repair agent":m.source==="typed"?"Customer · typed":"Customer · transcribed"),el("p",m.text));$("transcript").append(b);}
 $("transcript").scrollTop=$("transcript").scrollHeight;
 $("phaseTag").textContent=c.closed?"Ended":c.phase==="done"?"Complete":c.phase==="approval"?"Approval":c.phase==="intent_check"?"Clarifying intent":c.phase[0].toUpperCase()+c.phase.slice(1);
 const facts=$("facts");facts.replaceChildren();
 for(const [label,val] of [["Intent",names[c.choice]||(c.proposed_choice?"Proposed: "+names[c.proposed_choice]:null)],[ "Appliance issue",c.facts.problem],["Landmark",c.facts.landmark],["Preferred slot",c.facts.requested_slot]])facts.append(el("dt",label),el("dd",val||"Not collected"));
 $("activity").replaceChildren();$("eventCount").textContent=c.activity.length;
 for(const e of c.activity){const li=el("li");li.append(el("b",e.stage),el("small",e.detail));if(e.duration_ms!==null&&Number.isFinite(e.duration_ms))li.append(el("time",fmtms(e.duration_ms)));$("activity").append(li);}
 $("activity").scrollTop=$("activity").scrollHeight;
 const result=c.result, o=$("outcome");o.className="outcome "+(result?result.decision:"idle");o.replaceChildren(el("b",result?(result.decision==="human"?"Human review":names[result.decision]||result.decision):"Awaiting explicit confirmation"),el("p",result?result.reason:"No booking has changed."));
 if(result){
 for(const event of result.events.filter(e=>e.event==="waitlist_offer"))o.append(el("p","Pending offer: "+event.customer_id+" · "+event.technician+" · "+event.slot));
 $("graphDetails").hidden=false;$("graphJSON").textContent=JSON.stringify(result.events,null,2);
 }else{$("graphDetails").hidden=true;$("graphJSON").textContent="";}
 slots(c.visits,c.waiting,!!result);
 }else slots(S.seed.visits,S.seed.waiting);
 const steps=$("steps");steps.replaceChildren();const phase=c?.phase||"ready";
 for(const [key,label] of phases){
 let done=false;
 if(c){done=key==="intent"?!!c.choice:key==="approval"?!!c.result&&c.result.decision!=="human":key==="slot"?!!c.facts.requested_slot:!!c.facts[key];}
 const current=(phase===key||phase==="intent_check"&&key==="intent")&&!c?.closed;
 const skipped=c?.choice==="2"&&["problem","landmark","slot"].includes(key);
 const li=el("li",undefined,done?"done":current?"active":"");li.append(el("i"),el("span",label),el("span",skipped?"Not needed":done?"Done":current?"Current":""));steps.append(li);
 }
 controls();
}
function tick(){const seconds=Math.max(0,Math.floor((Date.now()-S.opened)/1000));$("timer").textContent=String(Math.floor(seconds/60)).padStart(2,"0")+":"+String(seconds%60).padStart(2,"0");}
function clearCapture(){S.listening=false;clearTimeout(S.recordTimer);S.chunks=[];S.frames=0;S.firstSpeech=null;S.lastSpeech=null;$("micLevel").value=0;}
async function releaseMic(){clearCapture();S.processor?.disconnect();S.processor=null;S.stream?.getTracks().forEach(t=>t.stop());S.stream=null;if(S.ctx){await S.ctx.close().catch(()=>{});S.ctx=null;}}
async function setupMic(){
 S.stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
 S.ctx=new AudioContext();await S.ctx.resume();const source=S.ctx.createMediaStreamSource(S.stream);
 S.processor=S.ctx.createScriptProcessor(2048,1,1);source.connect(S.processor);S.processor.connect(S.ctx.destination);
 S.processor.onaudioprocess=e=>{
  e.outputBuffer.getChannelData(0).fill(0);if(!S.listening||!S.ctx)return;
  const raw=e.inputBuffer.getChannelData(0),rate=S.ctx.sampleRate;
  let sum=0;for(const x of raw)sum+=x*x;const rms=Math.sqrt(sum/raw.length);$("micLevel").value=Math.min(1,rms*7);
  // Keep a bounded pre-roll while the prompt plays. Browser echo cancellation
  // suppresses speaker audio; sustained input is required to interrupt.
  if(S.speaking){
    if(!S.playing)return;
    S.chunks.push(raw.slice());S.frames+=raw.length;
    while(S.frames>rate*.8&&S.chunks.length>1)S.frames-=S.chunks.shift().length;
    S.bargeFrames=rms>.017?S.bargeFrames+raw.length:Math.max(0,S.bargeFrames-raw.length);
    if(S.bargeFrames>=rate*.22){
      interruptPrompt(true);
      S.firstSpeech=Math.max(0,S.frames-S.bargeFrames);S.lastSpeech=S.frames;
      status("Hearing you","Agent interrupted. Keep speaking.");
    }
    return;
  }
  const count=Math.min(raw.length,Math.max(0,Math.floor(rate*19)-S.frames));
  if(count>0){S.chunks.push(raw.slice(0,count));S.frames+=count;
    if(rms>.008){if(S.firstSpeech===null){S.firstSpeech=S.frames-count;status("Hearing you","Keep speaking, then pause.");}S.lastSpeech=S.frames;}
  }
  if(S.firstSpeech!==null&&S.frames-S.lastSpeech>rate*.95&&S.frames-S.firstSpeech>rate*.25)finishReply();
  else if(S.frames>=rate*18||S.firstSpeech===null&&S.frames>rate*11)finishReply();
 };
}
function encode(samples,rate){
 const n=Math.min(320000,Math.floor(samples.length*16000/rate)),b=new ArrayBuffer(44+n*2),v=new DataView(b);
 function str(at,s){for(let i=0;i<s.length;i++)v.setUint8(at+i,s.charCodeAt(i));}
 str(0,"RIFF");v.setUint32(4,36+n*2,true);str(8,"WAVE");str(12,"fmt ");v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);v.setUint32(28,32000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);str(36,"data");v.setUint32(40,n*2,true);
 for(let i=0;i<n;i++){const a=Math.floor(i*rate/16000),z=Math.min(samples.length,Math.max(a+1,Math.floor((i+1)*rate/16000)));let sum=0;for(let j=a;j<z;j++)sum+=samples[j];const x=Math.max(-1,Math.min(1,sum/(z-a)));v.setInt16(44+i*2,x<0?x*32768:x*32767,true);}
 return new Blob([b],{type:"audio/wav"});
}
function listen(preserve=false){
 if(!active())return;
 if(!S.voice||!S.stream){status("Waiting for your reply","Type a reply or select a PCM WAV file. No microphone is active.");controls();return;}
 if(!preserve)clearCapture();S.listening=true;clearTimeout(S.recordTimer);S.recordTimer=setTimeout(()=>finishReply(),18000);
 status("Listening","Speak naturally. A short pause sends your reply.");
 controls();
}
function finishReply(){
 if(!S.listening||!S.ctx)return;
 if(S.speaking){interruptPrompt(false);return;}
 const rate=S.ctx.sampleRate,samples=new Float32Array(Math.max(S.frames,Math.floor(rate*.2)));let p=0;
 for(const a of S.chunks){samples.set(a,p);p+=a.length;}
 const start=S.firstSpeech===null?0:Math.max(0,S.firstSpeech-Math.floor(rate*.7));
 const end=S.lastSpeech===null?samples.length:Math.min(samples.length,S.lastSpeech+Math.floor(rate*.65));
 let clip=samples.subarray(start,end);if(clip.length<rate*.1)clip=new Float32Array(Math.floor(rate*.2));
 const interrupted=S.interrupted||S.call.phase==="approval"&&!S.approvalHeard;
 clearCapture();sendWave(encode(clip,rate),interrupted);
}
function interruptPrompt(keepPreRoll=false){
 if(!S.speaking||!active())return;
 S.interrupted=true;S.playbackToken++;S.stopPlayback?.();S.stopPlayback=null;
 $("agentAudio").pause();S.speaking=false;S.playing=false;
 if(!keepPreRoll){clearCapture();S.bargeFrames=0;}
 listen(keepPreRoll);
 status("Listening","Speak now. The agent has stopped speaking.");controls();
}
async function playPrompt(){
 if(!S.call||S.call.closed)return;
 const generation=S.generation,id=S.call.id,seq=S.call.seq,player=$("agentAudio"),token=++S.playbackToken;
 const stillCurrent=()=>generation===S.generation&&S.call?.id===id&&token===S.playbackToken;
 clearCapture();S.bargeFrames=0;S.interrupted=false;S.approvalHeard=false;S.playing=false;S.speaking=true;
 // No capture before playback actually starts; barge-in is available while it plays.
 status("Preparing voice","Loading the next short response.");controls();
 if(S.seed.availability.tts){
  try{
    player.src="/api/live/audio?id="+encodeURIComponent(id)+"&seq="+seq;
    player.playbackRate=1.23;player.preservesPitch=true;
    await new Promise((resolve,reject)=>{
      let timer;const cleanup=()=>{clearTimeout(timer);player.removeEventListener("ended",ok);player.removeEventListener("error",fail);player.removeEventListener("playing",playing);if(S.stopPlayback===stop)S.stopPlayback=null;};
      const ok=()=>{cleanup();resolve();},fail=()=>{cleanup();reject(Error("Local audio unavailable."));};
      const stop=()=>{cleanup();resolve();};
      const playing=()=>{if(!stillCurrent())return;S.playing=true;S.listening=active()&&S.voice&&!!S.stream;status("Agent speaking",S.listening?"You can speak to interrupt, or click Interrupt agent.":"Read or listen to the prompt.");controls();};
      S.stopPlayback=stop;player.addEventListener("ended",ok,{once:true});player.addEventListener("error",fail,{once:true});player.addEventListener("playing",playing,{once:true});timer=setTimeout(fail,30000);
      player.play().catch(fail);
    });
    if(stillCurrent())S.approvalHeard=player.ended;
  }catch(e){if(stillCurrent())error("Voice playback unavailable. Read the prompt or click Replay prompt.");}
 }else error("Local speech model unavailable. You can read and respond to the prompt.");
 if(!stillCurrent())return;
 S.speaking=false;S.playing=false;S.bargeFrames=0;
 // Don't retain the agent's audio tail in the next capture.
 if(S.call.phase==="done"){await releaseMic();clearInterval(S.clock);status("Call completed","The mock scheduling decision is recorded below. No real customer was contacted.");controls();}
 else listen();
}
async function start(voice){
 if(S.busy||S.speaking||active())return;
 S.generation++;S.busy=true;S.speaking=false;clearCapture();error();controls();status("Preparing call","Loading the selected mock appointment.");
 try{
  await releaseMic();
  if(S.call&&!S.call.closed){await json("/api/live/end",{id:S.call.id,seq:S.call.seq}).catch(()=>{});}
  S.voice=voice;
  if(voice){try{await setupMic();}catch(e){S.voice=false;await releaseMic();error("Microphone permission unavailable. Use text or WAV for this demo.");}}
  S.call=await json("/api/live/start",{visit_id:S.selected.id,language:$("language").value});S.opened=Date.now();clearInterval(S.clock);tick();S.clock=setInterval(tick,1000);
  S.busy=false;render();await playPrompt();
 }catch(e){S.busy=false;await releaseMic();status("Could not start","Select a booking and retry.");error(e.message);controls();}
}
async function sendWave(blob,interrupted=false){
 if(!active()||S.busy||S.speaking)return;
 clearCapture();if(blob.size>644096){error("Use mono 16 kHz PCM WAV, at most 20 seconds.");listen();return;}
 S.busy=true;error();status("Transcribing and understanding","Recognizing speech in your selected language; no booking has changed yet.");controls();
 try{
  S.call=await request("/api/live/turn",blob,{"Content-Type":"audio/wav","X-VisitFlow-Session":S.call.id,"X-VisitFlow-Turn":String(S.call.seq),"X-VisitFlow-Interrupted":interrupted?"1":"0"});
  S.busy=false;render();await playPrompt();
 }catch(e){S.busy=false;error(e.message);listen();}
}
async function sendText(){
 if(!active()||S.busy||S.speaking)return;
 const reply=$("typed").value.trim();if(!reply)return;S.busy=true;S.voice=false;await releaseMic();error();status("Understanding reply","Processing the typed turn locally.");controls();
 try{S.call=await json("/api/live/text",{id:S.call.id,seq:S.call.seq,reply});$("typed").value="";S.busy=false;render();await playPrompt();}
 catch(e){S.busy=false;error(e.message);listen();}
}
async function endCall(){
 if(S.busy||!S.call||S.call.closed)return;
 S.generation++;S.playbackToken++;S.stopPlayback?.();S.stopPlayback=null;$("agentAudio").pause();S.speaking=false;S.playing=false;S.busy=true;await releaseMic();clearInterval(S.clock);
 try{await json("/api/live/end",{id:S.call.id,seq:S.call.seq});}catch(e){error(e.message);}
 S.call.closed=true;S.busy=false;status("Call ended","No unapproved scheduling request was applied.");render();
}
$("start").onclick=()=>start(true);$("startText").onclick=()=>start(false);$("replyNow").onclick=finishReply;$("replay").onclick=()=>{if(!S.busy&&!S.speaking)playPrompt();};$("end").onclick=endCall;$("send").onclick=sendText;
$("typed").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();sendText();}});
$("wavFile").onchange=async e=>{const file=e.target.files?.[0];e.target.value="";if(file){S.voice=false;await releaseMic();sendWave(file);}};
window.addEventListener("pagehide",()=>{S.generation++;S.playbackToken++;S.stopPlayback?.();clearCapture();S.stream?.getTracks().forEach(t=>t.stop());$("agentAudio").pause();});
async function init(){try{S.seed=await request("/api/live/state");S.selected=S.seed.visits[0];$("modelHealth").textContent=(S.seed.availability.asr?S.seed.availability.asr_model+" ready":"ASR missing")+" · "+(S.seed.availability.tts?"Local narrator ready":"TTS missing")+" · System One / Qwen local";bookingList();$("callTitle").textContent="Customer "+S.selected.customer_id;$("callMeta").textContent=S.selected.id+" · "+S.selected.technician+" · tomorrow at "+S.selected.slot;render();}catch(e){error(e.message);status("Unavailable");controls();}}
init();
