// Shared helpers: fetch that understands "needs a pass" (402) / "log in" (401), buy-a-pass cards, refunds, ad slots.
window.BChatPass=(function(){"use strict";
const esc=t=>{const d=document.createElement("div");d.textContent=t==null?"":t;return d.innerHTML};let cache=null;
async function passes(){if(!cache)cache=await (await fetch("/api/passes")).json();return cache}
function bust(){cache=null}
async function features(){try{return (await (await fetch("/api/me/features")).json()).features||[]}catch(e){return[]}}
async function lock(el,info){if(!el)return;if(info.login){el.innerHTML=`<div class="glass-panel card pass-lock"><h3>🔒 Log in to continue</h3><p class="form-note">This part of B-Chat1493 needs an account.</p><a class="btn btn--primary" href="/login">Log in</a> <a class="btn btn--ghost" href="/signup">Sign up</a></div>`;return}
 const d=await passes(),opts=(d.passes||[]).filter(p=>p.grants.includes(info.feature));
 el.innerHTML=`<div class="glass-panel card pass-lock"><h3>⭐ ${esc(d.labels[info.feature]||"Premium")} needs a pass</h3><p class="form-note">${esc(info.error||"")} Passes cost BC Coins (no real money) and last 30 days. First purchase can be refunded within 24 hours.</p>
  <div class="card-grid">${opts.map(p=>`<div class="glass-panel marketplace-item"><strong>${esc(p.name)}</strong><p class="form-note">${esc(p.description)}</p><span class="marketplace-item__price">🪙 ${p.price}</span>${p.owned_active?'<span class="tag tag--ok">Active</span>':`<button class="btn btn--gold btn--small" data-buy="${p.id}">Buy</button>`}</div>`).join("")||'<p class="form-note">No pass is available for this yet.</p>'}</div></div>`;
 el.querySelectorAll("[data-buy]").forEach(b=>b.onclick=async()=>{const r=await fetch("/api/marketplace/purchase",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({item_id:b.dataset.buy})});const j=await r.json();
  if(r.ok){bust();const h=document.getElementById("header-bc-coins");if(h)h.textContent=j.new_balance;el.dispatchEvent(new CustomEvent("pass-bought",{bubbles:true}));location.reload()}else alert(j.error||"Could not buy.")})}
async function api(url,opts,lockEl){const r=await fetch(url,opts);let j={};try{j=await r.json()}catch(e){}
 if(r.status===402||r.status===401){await lock(lockEl,j);return{locked:true,status:r.status,data:j}}return{ok:r.ok,status:r.status,data:j}}
async function refund(id,reason){const r=await fetch(`/api/passes/${id}/refund`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({reason})});const j=await r.json();return{ok:r.ok,data:j}}
async function adSlot(el){try{const c=await (await fetch("/api/ads/config")).json();if(!c.enabled||!el){if(el)el.hidden=true;return}
 if(!document.getElementById("adsense-js")){const s=document.createElement("script");s.id="adsense-js";s.async=true;s.crossOrigin="anonymous";s.src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client="+encodeURIComponent(c.client);document.head.appendChild(s)}
 el.innerHTML=`<span class="form-note">Advertisement — <a href="#" class="adfree-link">remove ads with a pass</a></span><ins class="adsbygoogle" style="display:block" data-ad-client="${esc(c.client)}" data-ad-slot="${esc(c.slot)}" data-ad-format="auto" data-full-width-responsive="true"></ins>`;
 try{(window.adsbygoogle=window.adsbygoogle||[]).push({})}catch(e){}el.hidden=false;el.querySelector(".adfree-link").onclick=e=>{e.preventDefault();lock(el,{feature:"ad_free",error:"Hide ads across StreamHub."})}}catch(e){if(el)el.hidden=true}}
return{passes,features,lock,api,refund,adSlot,bust,esc}})();
