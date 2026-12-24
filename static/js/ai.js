// Floating site assistant — available to everyone, logged in or not.
(function(){"use strict";if(window.__bchatAI)return;window.__bchatAI=1;
const hist=[];const esc=t=>{const d=document.createElement("div");d.textContent=t;return d.innerHTML};
document.addEventListener("DOMContentLoaded",async()=>{
 try{const s=await (await fetch("/api/ai/status")).json();if(!s.enabled)return}catch(e){return}
 const fab=document.createElement("button");fab.id="ai-fab";fab.className="ai-fab";fab.title="Ask the B-Chat1493 assistant";fab.textContent="🤖";
 const pan=document.createElement("div");pan.id="ai-panel";pan.className="ai-panel glass-panel";pan.hidden=true;
 pan.innerHTML=`<div class="ai-head"><strong>🤖 B-Chat1493 Assistant</strong><button class="link-button ai-x">✕</button></div>
  <div class="ai-msgs" id="ai-msgs"><div class="ai-bot">Hi! I'm the built-in assistant — ask me about B-Chat1493: signing up, safety rules, BC Coins & gifts, music, reading, games, calls… No account needed. I only know what the owner has taught me.</div></div>
  <div class="ai-sugg" id="ai-sugg"></div>
  <label class="form-note ai-ctx" id="ai-ctx-wrap" hidden><input type="checkbox" id="ai-ctx" checked> Use what I'm reading / listening to</label>
  <form class="ai-form" id="ai-form"><input id="ai-in" placeholder="Type your question…" maxlength="500" autocomplete="off"><button class="btn btn--primary btn--small">Send</button></form>
  <p class="form-note" style="margin:4px 8px 8px">AI can make mistakes. Never share passwords or codes.</p>`;
 document.body.append(fab,pan);const $=i=>document.getElementById(i);
 ["How do I sign up?","What are BC Coins?","How does family linking work?","How do I send coins to a friend?","What games are there?"].forEach(t=>{const b=document.createElement("button");b.className="btn btn--ghost btn--small";b.textContent=t;b.onclick=()=>send(t);$("ai-sugg").appendChild(b)});
 const open=()=>{pan.hidden=false;fab.hidden=true;$("ai-ctx-wrap").hidden=!(window.BChatAIContext&&window.BCHAT&&BCHAT.loggedIn);$("ai-in").focus()};
 fab.onclick=open;pan.querySelector(".ai-x").onclick=()=>{pan.hidden=true;fab.hidden=false};
 const add=(cls,t)=>{const m=document.createElement("div");m.className=cls;m.textContent=t;$("ai-msgs").appendChild(m);$("ai-msgs").scrollTop=1e9;return m};
 async function send(text){text=(text||"").trim();if(!text)return;$("ai-sugg").hidden=true;add("ai-me",text);hist.push({role:"user",content:text});const wait=add("ai-bot","…");
  let ctx;try{if($("ai-ctx").checked&&window.BChatAIContext)ctx=window.BChatAIContext()}catch(e){}
  try{const r=await fetch("/api/ai/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({messages:hist.slice(-8),context:ctx})});const d=await r.json();
   const reply=r.ok?d.reply:(d.error||"Sorry, I couldn't answer that.");wait.textContent=reply;if(r.ok){hist.push({role:"assistant",content:reply});if(d.related&&d.related.length){const w=document.createElement("div");w.className="ai-sugg";d.related.forEach(t=>{const b=document.createElement("button");b.className="btn btn--ghost btn--small";b.textContent=t;b.onclick=()=>send(t);w.appendChild(b)});$("ai-msgs").appendChild(w);$("ai-msgs").scrollTop=1e9}}}
  catch(e){wait.textContent="I can't reach the server right now."}}
 $("ai-form").onsubmit=e=>{e.preventDefault();const v=$("ai-in").value;$("ai-in").value="";send(v)}})})();
