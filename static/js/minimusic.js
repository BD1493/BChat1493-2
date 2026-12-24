// Compact music player for VVS rooms: library songs, favorites, playlists, shuffle/repeat, synced for everyone in the room.
window.BChatMini=(function(){"use strict";const P=window.BChatPlayer,S=window.BChatStore;let cur=null;
const esc=t=>{const d=document.createElement("div");d.textContent=t==null?"":t;return d.innerHTML};
function ytParse(u){try{const x=new URL(u),h=x.hostname.replace(/^www\./,"");let v=null;if(h==="youtu.be")v=x.pathname.slice(1,12);else if(x.searchParams.get("v"))v=x.searchParams.get("v");else{const m=x.pathname.match(/^\/(embed|shorts|live)\/([\w-]{11})/);if(m)v=m[2]}
 const l=x.searchParams.get("list");if(!/(youtube\.com|youtu\.be|youtube-nocookie\.com)$/.test(h))return null;if(v&&/^[\w-]{11}$/.test(v))return{kind:"youtube",videoId:v,listId:l,title:"YouTube track"};if(l)return{kind:"youtube",videoId:null,listId:l,title:"YouTube playlist"}}catch(e){}return null}
async function mount(el,rid){unmount();const key="room::"+rid;
 el.innerHTML=`<div class="glass-panel card mini-music"><h4>🎧 Listen together in this room</h4>
  <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px"><input id="mm-url" placeholder="Paste a YouTube / YouTube Music / https stream link" style="flex:1;min-width:180px"><button class="btn btn--primary btn--small" id="mm-go">Play</button></div>
  <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px"><select id="mm-lib"><option value="">Library songs…</option></select><select id="mm-fav"><option value="">Favorites…</option></select><select id="mm-list"><option value="">Playlists…</option></select></div>
  <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap"><button class="btn btn--ghost btn--small" id="mm-prev">⏮</button><button class="btn btn--primary btn--small" id="mm-pp">▶</button><button class="btn btn--ghost btn--small" id="mm-next">⏭</button>
   <button class="btn btn--ghost btn--small" id="mm-shuf" title="Shuffle">🔀</button><button class="btn btn--ghost btn--small" id="mm-rep" title="Repeat">🔁</button><span id="mm-now" class="form-note" style="flex:1"></span></div>
  <div id="yt-box" class="yt-box" hidden></div><div id="mm-together" style="margin-top:8px"></div>
  <a class="form-note" href="/reading?together=${encodeURIComponent(key)}" target="_blank">📖 Read together with this room (opens a new tab)</a></div>`;
 const $=i=>el.querySelector("#"+i),tg=window.BChatTogether;cur=key;
 const lib=((await (await fetch("/api/library/songs")).json()).songs||[]).map(s=>({kind:s.kind,id:s.id,url:s.url,videoId:s.videoId,listId:s.listId,title:s.title,sub:s.artist,tags:s.tags}));
 $("mm-lib").innerHTML+=lib.map((s,i)=>`<option value="${i}">${esc(s.title)}</option>`).join("");
 const favs=S.favs();$("mm-fav").innerHTML+=favs.map((s,i)=>`<option value="${i}">${esc(s.title)}</option>`).join("");
 const lists=S.playlists();$("mm-list").innerHTML+=Object.keys(lists).map(n=>`<option value="${esc(n)}">${esc(n)} (${lists[n].length})</option>`).join("");
 P.onUser=()=>tg.broadcast(P.snapshot());P.shouldAdvance=()=>tg.isController();
 $("mm-go").onclick=()=>{const v=$("mm-url").value.trim();if(!v)return;const y=ytParse(v);if(y)P.playSingle(y);else if(v.startsWith("https://"))P.playSingle({kind:"stream",url:v,title:v.slice(0,50)});else alert("Paste a YouTube link or an https:// stream URL.")};
 $("mm-lib").onchange=e=>{if(e.target.value!=="")P.setQueue(lib,+e.target.value)};$("mm-fav").onchange=e=>{if(e.target.value!=="")P.setQueue(favs,+e.target.value)};
 $("mm-list").onchange=e=>{const n=e.target.value;if(n&&lists[n]&&lists[n].length)P.setQueue(lists[n],0)};
 $("mm-pp").onclick=()=>P.toggle();$("mm-prev").onclick=()=>P.prev();$("mm-next").onclick=()=>P.next();$("mm-shuf").onclick=()=>P.toggleShuffle();$("mm-rep").onclick=()=>P.cycleRepeat();
 P.onChange(st=>{if(!el.isConnected)return;$("mm-pp").textContent=st.playing?"⏸":"▶";$("mm-now").textContent=st.source?"Now: "+st.source.title:"";$("mm-shuf").style.opacity=st.shuffle?1:.45;$("mm-rep").textContent=st.repeat==="one"?"🔂":"🔁";$("mm-rep").style.opacity=st.repeat==="off"?.45:1});
 tg.mount($("mm-together"),{page:"music",fixedKey:key,apply:st=>P.applyRemote(st,t=>$("mm-now").textContent=t),context:()=>({kind:"music",tags:(P.state().source&&P.state().source.tags)||[],info:(P.state().source&&P.state().source.sub)||"",title:P.state().source?P.state().source.title:"nothing yet",text:P.state().source?`Now playing: ${P.state().source.title}${P.state().source.sub?" — "+P.state().source.sub:""}`:"Nothing is playing yet."}),quick:["Tell me about this song","Suggest similar music"]})}
function unmount(){if(cur&&window.BChatTogether)BChatTogether.leave();P.onUser=null;P.shouldAdvance=()=>true;cur=null}
return{mount,unmount}})();
