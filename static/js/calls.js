// WhatsApp-style 1:1 direct calls (friends/family only; also enforced server-side) with a real ringtone.
window.BChatCalls=(function(){"use strict";
const ICE=[{urls:"stun:stun.l.google.com:19302"}];let socket,pc,local,callId,peer,ctx,ring;
function ringStart(){ringStop();try{ctx=new (window.AudioContext||window.webkitAudioContext)()}catch(e){return}
 const beep=()=>{const o=ctx.createOscillator(),g=ctx.createGain();o.frequency.value=880;g.gain.value=.15;o.connect(g);g.connect(ctx.destination);o.start();o.stop(ctx.currentTime+.4)};beep();ring=setInterval(beep,1000)}
function ringStop(){if(ring)clearInterval(ring);if(ctx){try{ctx.close()}catch(e){}}ring=null;ctx=null}
function cleanup(){ringStop();if(pc){pc.close();pc=null}if(local){local.getTracks().forEach(t=>t.stop());local=null}const v=document.getElementById("call-remote-video");if(v)v.remove();callId=null;peer=null}
async function startPC(caller){try{local=await navigator.mediaDevices.getUserMedia({video:true,audio:true})}catch(e){alert("Camera/microphone access is required for calls.");cleanup();return}
 pc=new RTCPeerConnection({iceServers:ICE});local.getTracks().forEach(t=>pc.addTrack(t,local));
 pc.onicecandidate=e=>{if(e.candidate)socket.emit("direct_call_signal",{target:peer,call_id:callId,payload:{type:"ice",candidate:e.candidate}})};
 pc.ontrack=ev=>{let v=document.getElementById("call-remote-video");if(!v){v=document.createElement("video");v.id="call-remote-video";v.autoplay=true;v.playsInline=true;v.style.cssText="position:fixed;bottom:20px;right:20px;width:260px;border-radius:12px;z-index:600;background:#000";document.body.appendChild(v)}v.srcObject=ev.streams[0]};
 if(caller){const o=await pc.createOffer();await pc.setLocalDescription(o);socket.emit("direct_call_signal",{target:peer,call_id:callId,payload:{type:"offer",sdp:o}})}}
function init(s){if(socket)return;socket=s;const $=id=>document.getElementById(id);
 s.on("direct_call_incoming",d=>{callId=d.call_id;peer=d.from;$("incoming-call-from").textContent=`📞 ${d.from} is calling…`;$("incoming-call-type").textContent=d.call_type==="voice"?"Voice call":"Video call";$("incoming-call-overlay").hidden=false;ringStart()});
 s.on("direct_call_response",async d=>{if(d.call_id!==callId)return;if(!d.accepted){alert(d.from+" declined the call.");cleanup();return}await startPC(true)});
 s.on("direct_call_signal",async d=>{if(!pc||d.call_id!==callId)return;const p=d.payload;
  if(p.type==="offer"){await pc.setRemoteDescription(new RTCSessionDescription(p.sdp));const a=await pc.createAnswer();await pc.setLocalDescription(a);s.emit("direct_call_signal",{target:peer,call_id:callId,payload:{type:"answer",sdp:a}})}
  else if(p.type==="answer")await pc.setRemoteDescription(new RTCSessionDescription(p.sdp));
  else if(p.type==="ice"){try{await pc.addIceCandidate(new RTCIceCandidate(p.candidate))}catch(e){}}});
 s.on("direct_call_end",d=>{if(d.call_id===callId)cleanup()});
 $("call-accept-btn").onclick=async()=>{ringStop();$("incoming-call-overlay").hidden=true;s.emit("direct_call_response",{target:peer,call_id:callId,accepted:true});await startPC(false)};
 $("call-decline-btn").onclick=()=>{ringStop();$("incoming-call-overlay").hidden=true;s.emit("direct_call_response",{target:peer,call_id:callId,accepted:false});cleanup()}}
return{init,startCall(t,type){peer=t;socket.emit("direct_call_invite",{target:t,call_type:type||"video"});socket.once("direct_call_ringing",d=>{callId=d.call_id});alert("Calling "+t+"…")},endCall(){if(socket&&peer&&callId)socket.emit("direct_call_end",{target:peer,call_id:callId});cleanup()}}})();
document.addEventListener("bchat-socket-ready",()=>window.BChatCalls.init(window.socket));
