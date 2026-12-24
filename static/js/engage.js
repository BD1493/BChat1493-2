// Site-wide engagement layer: equipped theme, page-visit trophies, toasts, and the walking desktop pet.
window.BChatEngage=(function(){"use strict";const logged=()=>window.BCHAT&&BCHAT.loggedIn;
function toast(html,ms){const t=document.createElement("div");t.className="glass-panel";t.style.cssText="position:fixed;right:16px;bottom:78px;z-index:900;padding:12px 16px;max-width:300px;border-color:var(--gold);animation:fadein .3s";t.innerHTML=html;document.body.appendChild(t);setTimeout(()=>t.remove(),ms||5000)}
function showNew(list){(list||[]).forEach((n,i)=>setTimeout(()=>toast(`🏅 <strong>Trophy unlocked!</strong><br>${n.icon||""} ${n.name} <span style="color:var(--gold)">+${n.reward} 🪙</span><br><a href="/engage#trophies">View trophies</a>`,6000),i*900))}
async function event(key){if(!logged())return;try{const r=await fetch("/api/engage/event",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({key})});const d=await r.json();showNew(d.new)}catch(e){}}
// ---- theme ----
function applyTheme(t){let s=document.getElementById("user-theme");if(!t||!t.vars){if(s)s.remove();return}if(!s){s=document.createElement("style");s.id="user-theme";document.head.appendChild(s)}
 s.textContent=`:root{${Object.entries(t.vars).map(([k,v])=>`${k}:${v}`).join(";")}}${t.bg?`body{background:${t.bg} !important;background-attachment:fixed !important}`:""}`}
function theme(){try{const c=sessionStorage.getItem("bchat_theme");if(c)applyTheme(JSON.parse(c))}catch(e){}
 if(!logged())return;fetch("/api/me/theme").then(r=>r.json()).then(t=>{try{sessionStorage.setItem("bchat_theme",JSON.stringify(t))}catch(e){}applyTheme(t)}).catch(()=>{})}
// ---- visit trophies ----
const PATH={"/streaming":"visit_streaming","/videos":"visit_videos","/music":"visit_music","/reading":"visit_reading","/bookstore":"visit_bookstore","/creator":"visit_creator","/devlab":"visit_devlab","/games":"visit_games","/apps":"visit_apps","/gallery":"visit_gallery","/news":"visit_news"};
function visit(){if(!logged())return;const k=PATH[location.pathname];if(!k||new URLSearchParams(location.search).get("embed"))return;const f="bchat_v_"+k;if(sessionStorage.getItem(f))return;sessionStorage.setItem(f,"1");event(k)}
// ---- walking pet ----
async function pet(){if(!logged()||localStorage.getItem("bchat_pet_overlay")==="off"||new URLSearchParams(location.search).get("embed")||document.getElementById("pet-walker"))return;
 let d;try{d=await (await fetch("/api/pet")).json()}catch(e){return}if(!d.pet)return;const p=d.pet,w=document.createElement("div");w.id="pet-walker";
 w.style.cssText="position:fixed;bottom:8px;left:0;z-index:650;font-size:2rem;cursor:pointer;animation:petwalk 38s linear infinite;user-select:none";w.title=`${p.name} — click to say hi`;
 w.innerHTML=`<span style="position:relative;display:inline-block">${p.hat_emoji?`<span style="position:absolute;top:-.7em;left:.2em;font-size:.8em">${p.hat_emoji}</span>`:""}${p.emoji}${p.mood==="hungry"||p.mood==="sad"?'<span style="position:absolute;top:-1em;right:-.4em;font-size:.55em">💭</span>':""}</span>`;
 const st=document.createElement("style");st.textContent="@keyframes petwalk{0%{transform:translateX(-60px) scaleX(1)}49%{transform:translateX(calc(100vw - 20px)) scaleX(1)}50%{transform:translateX(calc(100vw - 20px)) scaleX(-1)}99%{transform:translateX(-60px) scaleX(-1)}100%{transform:translateX(-60px) scaleX(1)}}@keyframes fadein{from{opacity:0;transform:translateY(8px)}to{opacity:1}}";document.head.appendChild(st);
 w.onclick=()=>toast(`<strong>${p.emoji} ${p.name}</strong> feels <em>${p.mood}</em><br>🍖 ${p.full}% · 😊 ${p.happy}% · ⚡ ${p.energy}%<br><a href="/engage#pet">Look after ${p.name}</a> · <a href="#" id="pet-hide">hide pet</a>`,7000);document.body.appendChild(w);
 document.addEventListener("click",e=>{if(e.target&&e.target.id==="pet-hide"){e.preventDefault();localStorage.setItem("bchat_pet_overlay","off");w.remove()}})}
document.addEventListener("DOMContentLoaded",()=>{theme();visit();setTimeout(pet,1200)});
return{toast,event,showNew,applyTheme}})();
