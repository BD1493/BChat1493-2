// "Together" panel: listen/read in sync with a friend (or everyone in a VVS/chat room), shared chat, and an AI buddy.
window.BChatTogether=(function(){"use strict";
let socket,key=null,O={},root,lastBy=null,wired=false;const me=()=>window.BCHAT&&BCHAT.username;
const esc=t=>{const d=document.createElement("div");d.textContent=t==null?"":t;return d.innerHTML};
const q=s=>root.querySelector(s);
function log(h){const l=q(".tg-log");if(!l)return;l.insertAdjacentHTML("beforeend",`<div>${h}</div>`);l.scrollTop=l.scrollHeight}
function status(){const s=q(".tg-status");if(s)s.textContent=key?(key.startsWith("room::")?"🟢 Synced with everyone in this room":"🟢 In a shared session"):"Not in a shared session";
 const l=q(".tg-leave");if(l)l.hidden=!key||!!O.fixedKey}
function join(k){key=k;socket.emit("together_join",{key:k});status()}
function leave(){if(key&&socket)socket.emit("together_leave",{key});key=null;lastBy=null;status()}
function wire(){if(wired)return;wired=true;
 socket.on("together_state",st=>{if(!st||!st.mode)return;lastBy=st.by||null;O.apply&&O.apply(st)});
 socket.on("together_chat",m=>log(m.system?`<i class="form-note">${esc(m.text)}</i>`:`<b>${m.ai?"🤖 AI":esc(m.username)}</b>${m.ai&&m.username?` <span class="form-note">(asked by ${esc(m.username)})</span>`:""}: ${esc(m.text)}`));
 socket.on("together_key",d=>join(d.key));socket.on("error_message",d=>{if(root&&root.isConnected)log(`<span class="form-error">${esc(d.error)}</span>`)})}
async function askAI(question){
 const ctx=O.context?O.context():null;
 if(key)socket.emit("together_chat",{key,text:"❓ "+question.slice(0,500)});else log(`<b>You</b>: ❓ ${esc(question)}`);
 try{const r=await fetch("/api/ai/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({messages:[{role:"user",content:question}],context:ctx})});const d=await r.json();
  const reply=r.ok?d.reply:(d.error||"The AI couldn't answer right now.");
  if(key&&r.ok){for(let i=0;i<3&&i*580<reply.length;i++)socket.emit("together_chat",{key,text:reply.slice(i*580,(i+1)*580),ai:true})}
  else log(`<b>🤖 AI</b>: ${esc(reply)}`)}catch(e){log('<span class="form-error">The AI is unreachable.</span>')}}
async function mount(el,o){O=o||{};root=el;
 if(!window.BCHAT||!BCHAT.loggedIn){el.innerHTML='<div class="glass-panel card"><h3>👥 Together</h3><p class="form-note">Log in to listen or read with a friend, and to use the AI buddy with what you\'re reading or hearing.</p></div>';return}
 el.innerHTML=`<div class="glass-panel card tg"><h3>👥 ${O.page==="reading"?"Read":"Listen"} together</h3>
  ${O.fixedKey?"":`<div class="tg-invite" style="display:flex;gap:8px;flex-wrap:wrap"><select class="tg-friend" style="flex:1;min-width:140px"><option value="">Pick a friend…</option></select><button class="btn btn--primary btn--small tg-go">Invite</button></div>`}
  <p class="form-note tg-status"></p><button class="btn btn--ghost btn--small tg-leave" hidden>Leave session</button>
  <div class="tg-log chat-messages" style="max-height:160px;min-height:60px;margin:8px 0"></div>
  <form class="tg-form" style="display:flex;gap:6px"><input class="tg-text" placeholder="Chat with your partner…" style="flex:1"><button class="btn btn--ghost btn--small">Send</button></form>
  <div style="margin-top:8px"><div style="display:flex;gap:6px;flex-wrap:wrap"><input class="tg-ai-q" placeholder="Ask the AI buddy about this ${O.page==="reading"?"page":"track"}…" style="flex:1;min-width:160px"><button class="btn btn--gold btn--small tg-ai">🤖 Ask AI</button></div>
  <div class="tg-quick" style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap">${(O.quick||[]).map(t=>`<button class="btn btn--ghost btn--small tg-q">${esc(t)}</button>`).join("")}</div></div></div>`;
 const boot=async()=>{socket=window.socket;wire();
  if(!O.fixedKey){try{const d=await (await fetch("/api/friends")).json();q(".tg-friend").innerHTML='<option value="">Pick a friend…</option>'+(d.friends||[]).map(f=>`<option value="${esc(f.username)}">${esc(f.username)} ${f.online?"●":"○"}</option>`).join("")}catch(e){}
   q(".tg-go").onclick=()=>{const t=q(".tg-friend").value;if(t)socket.emit("together_invite",{target:t,page:O.page})}}
  q(".tg-leave").onclick=leave;
  q(".tg-form").onsubmit=e=>{e.preventDefault();const i=q(".tg-text");if(!i.value.trim())return;if(key)socket.emit("together_chat",{key,text:i.value});else log('<i class="form-note">Join a session first to chat with a partner.</i>');i.value=""};
  const ask=t=>{t=(t||"").trim();if(t)askAI(t)};q(".tg-ai").onclick=()=>{ask(q(".tg-ai-q").value);q(".tg-ai-q").value=""};q(".tg-ai-q").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();q(".tg-ai").click()}};
  root.querySelectorAll(".tg-q").forEach(b=>b.onclick=()=>ask(b.textContent));
  const k=O.fixedKey||new URLSearchParams(location.search).get("together");if(k)join(k);status()};
 window.socket?boot():document.addEventListener("bchat-socket-ready",boot)}
return{mount,leave,join,broadcast:st=>{if(key&&socket){socket.emit("together_state",{key,state:st});lastBy=me()}},active:()=>!!key,isController:()=>!key||lastBy===null||lastBy===me(),askAI}})();
