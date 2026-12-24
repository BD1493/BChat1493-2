// Futuristic neon particle network behind the whole site. Cheap, pauses when hidden, respects reduced-motion.
(function(){"use strict";if(window.__fx||matchMedia("(prefers-reduced-motion: reduce)").matches)return;window.__fx=1;
const c=document.createElement("canvas");c.id="fx-canvas";document.addEventListener("DOMContentLoaded",()=>document.body.prepend(c));
const x=c.getContext("2d");let W,H,P=[],mx=-999,my=-999,raf;const N=()=>Math.min(70,Math.floor(innerWidth*innerHeight/22000));
function size(){W=c.width=innerWidth;H=c.height=innerHeight;P=Array.from({length:N()},()=>({x:Math.random()*W,y:Math.random()*H,vx:(Math.random()-.5)*.35,vy:(Math.random()-.5)*.35,r:Math.random()*1.6+.6,h:Math.random()<.3?320:185}))}
addEventListener("resize",size);addEventListener("mousemove",e=>{mx=e.clientX;my=e.clientY},{passive:true});addEventListener("touchmove",e=>{mx=e.touches[0].clientX;my=e.touches[0].clientY},{passive:true});
function tick(){x.clearRect(0,0,W,H);for(const p of P){p.x+=p.vx;p.y+=p.vy;if(p.x<0||p.x>W)p.vx*=-1;if(p.y<0||p.y>H)p.vy*=-1;const dm=Math.hypot(p.x-mx,p.y-my);if(dm<140){p.x+=(p.x-mx)/dm*.8;p.y+=(p.y-my)/dm*.8}
  x.fillStyle=`hsla(${p.h},100%,65%,.85)`;x.shadowBlur=8;x.shadowColor=`hsl(${p.h},100%,60%)`;x.beginPath();x.arc(p.x,p.y,p.r,0,6.3);x.fill()}
 x.shadowBlur=0;for(let i=0;i<P.length;i++)for(let j=i+1;j<P.length;j++){const a=P[i],b=P[j],d=Math.hypot(a.x-b.x,a.y-b.y);if(d<120){x.strokeStyle=`rgba(76,243,255,${(1-d/120)*.22})`;x.lineWidth=1;x.beginPath();x.moveTo(a.x,a.y);x.lineTo(b.x,b.y);x.stroke()}}
 raf=requestAnimationFrame(tick)}
document.addEventListener("visibilitychange",()=>{if(document.hidden)cancelAnimationFrame(raf);else tick()});size();tick()})();
