// Shared music engine: HTML5 audio (radio / Icecast / audio files / local files) + YouTube iframe, with a queue,
// shuffle, repeat, and sync helpers for "Together" sessions.
window.BChatPlayer=(function(){"use strict";
const audioP=new Audio(),audioV=new Audio();audioP.preload=audioV.preload="none";audioV.crossOrigin="anonymous";let audio=audioP;
let yt=null,cur=null,queue=[],order=[],oi=-1,qi=-1,shuffle=false,repeat="off",playing=false,ytBox=null;const ls=[];
const P={onUser:null,shouldAdvance:()=>true,onEnded:null};
const keyOf=s=>s.kind+":"+(s.id||s.videoId||s.listId||s.url||s.title);
const strip=s=>({kind:s.kind,id:s.id,url:s.url,videoId:s.videoId,listId:s.listId,title:s.title,sub:s.sub,favicon:s.favicon,tags:s.tags});
const notify=()=>ls.forEach(f=>{try{f(P.state())}catch(e){}});
const user=(t)=>{if(P.onUser)P.onUser({type:t})};
P.onChange=f=>ls.push(f);
P.state=()=>({source:cur,playing,shuffle,repeat,index:qi,length:queue.length});
function box(){ytBox=ytBox||document.getElementById("yt-box");if(!ytBox){ytBox=document.createElement("div");ytBox.id="yt-box";ytBox.className="yt-box yt-box--float";document.body.appendChild(ytBox)}
 if(!document.getElementById("yt-inner")){const d=document.createElement("div");d.id="yt-inner";ytBox.appendChild(d)}return ytBox}
function ensureYT(cb){box();if(yt)return cb();
 if(!document.querySelector('script[src*="youtube.com/iframe_api"]')){const s=document.createElement("script");s.src="https://www.youtube.com/iframe_api";document.head.appendChild(s)}
 (function w(){if(window.YT&&YT.Player){if(yt)return cb();yt=new YT.Player("yt-inner",{width:"320",height:"180",host:"https://www.youtube-nocookie.com",playerVars:{playsinline:1,rel:0},
  events:{onReady:()=>cb(),onStateChange:e=>{if(e.data===0)advance();else if(e.data===1){playing=true;notify()}else if(e.data===2){playing=false;notify()}}}})}else setTimeout(w,300)})()}
function showYT(on){box().hidden=!on}
function stopAll(){try{audioP.pause();audioV.pause()}catch(e){}if(yt&&yt.pauseVideo){try{yt.pauseVideo()}catch(e){}}}
P.play=(src,o)=>{o=o||{};stopAll();cur=src;playing=true;
 if(src.kind==="youtube"){showYT(true);ensureYT(()=>{try{if(src.videoId)yt.loadVideoById(src.videoId,o.time||0);else yt.loadPlaylist({list:src.listId,listType:"playlist"})}catch(e){playing=false;notify()}})}
 else{showYT(false);audio=P.vizOn&&(src.kind==="local"||String(src.url||"").startsWith("/"))?audioV:audioP;audio.src=src.url;if(o.time>2)audio.addEventListener("loadedmetadata",()=>{if(isFinite(audio.duration))audio.currentTime=o.time},{once:true});
  audio.play().catch(()=>{playing=false;notify()});if(src.kind==="radio"&&src.id)fetch("/api/radio/click/"+src.id,{method:"POST"}).catch(()=>{})}
 notify();if(!o.silent)user("play")};
P.pause=s=>{if(cur&&cur.kind==="youtube"&&yt&&yt.pauseVideo)yt.pauseVideo();else audio.pause();playing=false;notify();if(!s)user("pause")};
P.resume=s=>{if(!cur)return;if(cur.kind==="youtube"&&yt&&yt.playVideo)yt.playVideo();else audio.play().catch(()=>{});playing=true;notify();if(!s)user("resume")};
P.toggle=()=>playing?P.pause():P.resume();
P.time=()=>cur&&cur.kind==="youtube"?(yt&&yt.getCurrentTime?yt.getCurrentTime():0):audio.currentTime||0;
P.duration=()=>{const d=cur&&cur.kind==="youtube"?(yt&&yt.getDuration?yt.getDuration():0):audio.duration;return isFinite(d)&&d>0?d:null};
P.seek=t=>{if(cur&&cur.kind==="youtube"&&yt&&yt.seekTo)yt.seekTo(t,true);else if(isFinite(audio.duration))audio.currentTime=t;user("seek")};
P.volume=v=>{audioP.volume=audioV.volume=v;if(yt&&yt.setVolume)yt.setVolume(v*100)};
function rebuild(){order=queue.map((_,i)=>i);oi=qi;if(shuffle&&order.length){for(let i=order.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[order[i],order[j]]=[order[j],order[i]]}
 const k=order.indexOf(qi);if(k>0)[order[0],order[k]]=[order[k],order[0]];oi=0}}
function playIndex(i){qi=i;oi=order.indexOf(i);P.play(queue[i])}
P.setQueue=(list,start,go)=>{queue=list.slice();qi=start||0;rebuild();if(go!==false&&queue.length)playIndex(qi);else notify()};
P.queue=()=>queue.slice();P.playSingle=s=>P.setQueue([s],0);
P.next=()=>{if(!queue.length)return;let n=oi+1;if(n>=order.length){if(repeat==="all")n=0;else{playing=false;notify();return}}playIndex(order[n])};
P.prev=()=>{if(!queue.length)return;if(P.time()>5&&cur&&cur.kind!=="youtube"){audio.currentTime=0;return}let n=oi-1;if(n<0)n=repeat==="all"?order.length-1:0;playIndex(order[n])};
P.setShuffle=b=>{shuffle=!!b;rebuild();notify()};P.toggleShuffle=()=>P.setShuffle(!shuffle);
P.cycleRepeat=()=>{repeat=repeat==="off"?"all":repeat==="all"?"one":"off";notify();return repeat};
function advance(){if(repeat==="one"&&cur){P.play(cur,{silent:false});return}if(P.shouldAdvance())P.next();else{playing=false;notify()}}
[audioP,audioV].forEach(a=>{a.addEventListener("ended",advance);a.addEventListener("pause",()=>{if(a===audio&&cur&&cur.kind!=="youtube"){playing=false;notify()}});a.addEventListener("playing",()=>{if(a===audio){playing=true;notify()}});a.addEventListener("error",()=>{if(a===audio){playing=false;notify()}})});
let actx=null,an=null;P.vizOn=false;P.analyser=()=>{if(audio!==audioV)return null;try{if(!actx){actx=new (window.AudioContext||window.webkitAudioContext)();const s=actx.createMediaElementSource(audioV);an=actx.createAnalyser();an.fftSize=128;s.connect(an);an.connect(actx.destination)}if(actx.state==="suspended")actx.resume();return an}catch(e){return null}};
P.snapshot=()=>({mode:"music",source:cur?(cur.kind==="local"?{kind:"local",title:cur.title}:strip(cur)):null,playing,time:P.time()});
P.applyRemote=(st,note)=>{if(!st||st.mode!=="music"||!st.source)return;const s=st.source;
 if(s.kind==="local"){if(note)note(`${st.by||"Your friend"} is playing “${s.title}” from their own device (only they can hear it).`);return}
 if(!cur||keyOf(cur)!==keyOf(s))P.play(s,{silent:true,time:st.time||0});
 else if(s.kind==="youtube"&&yt&&yt.getCurrentTime&&Math.abs(yt.getCurrentTime()-(st.time||0))>4)yt.seekTo(st.time||0,true);
 st.playing?P.resume(true):P.pause(true)};
return P})();
