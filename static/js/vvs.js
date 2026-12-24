// Zoom-style group video/voice/screenshare rooms.
window.BChatVVS=(function(){"use strict";const ICE=[{urls:"stun:stun.l.google.com:19302"}];let socket,roomId,local,screen,box;const peers={};const el=id=>document.getElementById(id);
function tile(u,stream,isLocal){let t=el("vvs-tile-"+u);if(!t){t=document.createElement("div");t.id="vvs-tile-"+u;t.className="vvs-tile";t.innerHTML=`<video autoplay playsinline ${isLocal?"muted":""}></video><div class="vvs-tile__label">${u}${isLocal?" (you)":""}</div>`;box.appendChild(t)}t.querySelector("video").srcObject=stream}
const untile=u=>{const t=el("vvs-tile-"+u);if(t)t.remove()};
function mk(u){const pc=new RTCPeerConnection({iceServers:ICE});if(local)local.getTracks().forEach(t=>pc.addTrack(t,local));
 pc.onicecandidate=e=>{if(e.candidate)socket.emit("vvs_signal",{room_id:roomId,target:u,payload:{type:"ice",candidate:e.candidate}})};pc.ontrack=e=>tile(u,e.streams[0],false);
 pc.onconnectionstatechange=()=>{if(["disconnected","failed","closed"].includes(pc.connectionState)){untile(u);delete peers[u]}};peers[u]=pc;return pc}
async function call(u){const pc=mk(u),o=await pc.createOffer();await pc.setLocalDescription(o);socket.emit("vvs_signal",{room_id:roomId,target:u,payload:{type:"offer",sdp:o}})}
async function onSignal(d){const f=d.from,p=d.payload;if(!p||!f)return;
 if(p.type==="offer"){const pc=peers[f]||mk(f);await pc.setRemoteDescription(new RTCSessionDescription(p.sdp));const a=await pc.createAnswer();await pc.setLocalDescription(a);socket.emit("vvs_signal",{room_id:roomId,target:f,payload:{type:"answer",sdp:a}})}
 else if(p.type==="answer"){if(peers[f])await peers[f].setRemoteDescription(new RTCSessionDescription(p.sdp))}
 else if(p.type==="ice"&&peers[f]){try{await peers[f].addIceCandidate(new RTCIceCandidate(p.candidate))}catch(e){}}}
const swap=track=>Object.values(peers).forEach(pc=>{const s=pc.getSenders().find(x=>x.track&&x.track.kind==="video");if(s&&track)s.replaceTrack(track)});
return{async join(rid,o){roomId=rid;socket=window.socket;box=el(o.videoContainerId);if(!socket||!box)return;
  try{local=await navigator.mediaDevices.getUserMedia({video:true,audio:true});tile(window.BCHAT.username,local,true)}catch(e){alert("Camera/microphone access is required for VVS rooms.");return}
  ["vvs_peer_joined","vvs_signal","vvs_participants","vvs_peer_left"].forEach(n=>socket.off(n));
  socket.on("vvs_peer_joined",d=>call(d.username));socket.on("vvs_signal",onSignal);
  socket.on("vvs_participants",d=>(d.participants||[]).forEach(u=>{if(u!==window.BCHAT.username&&!peers[u])call(u)}));
  socket.on("vvs_peer_left",d=>{untile(d.username);if(peers[d.username]){peers[d.username].close();delete peers[d.username]}});socket.emit("vvs_join",{room_id:roomId})},
 async toggleScreenShare(){if(screen){screen.getTracks().forEach(t=>t.stop());screen=null;swap(local&&local.getVideoTracks()[0]);return}
  try{screen=await navigator.mediaDevices.getDisplayMedia({video:true});const t=screen.getVideoTracks()[0];swap(t);t.onended=()=>window.BChatVVS.toggleScreenShare()}catch(e){}},
 toggleMute(){const t=local&&local.getAudioTracks()[0];if(!t)return false;t.enabled=!t.enabled;return!t.enabled},
 toggleCamera(){const t=local&&local.getVideoTracks()[0];if(!t)return false;t.enabled=!t.enabled;return!t.enabled},
 leave(){if(socket&&roomId)socket.emit("vvs_leave",{room_id:roomId});Object.values(peers).forEach(p=>p.close());Object.keys(peers).forEach(k=>delete peers[k]);
  if(local)local.getTracks().forEach(t=>t.stop());if(screen)screen.getTracks().forEach(t=>t.stop());if(box)box.innerHTML="";local=screen=roomId=null}}})();
