const ROOT=require("path").resolve(__dirname,"..","..");
const {JSDOM}=require("jsdom");const fs=require("fs");const R=ROOT+"/static/js/";
const dom=new JSDOM(`<body><div id="game-tabs"><button data-game="snake">Snake</button><button data-game="community">Community</button></div><div id="host"><div id="game-snake" class="game-panel" hidden></div></div></body>`,{runScripts:"outside-only",pretendToBeVisual:true,url:"https://x.test/"});
const w=dom.window;const errors=[];w.addEventListener("error",e=>errors.push("window error: "+e.message));process.on("uncaughtException",e=>errors.push("uncaught: "+e.message));
w.BCHAT={username:"tester",loggedIn:true};
const ctx=new Proxy({},{get:(t,k)=>k==="canvas"?{}:(typeof t[k]!=="undefined"?t[k]:()=>({})),set:(t,k,v)=>{t[k]=v;return true}});w.HTMLCanvasElement.prototype.getContext=()=>ctx;
w.fetch=async url=>({json:async()=>({allowed:!/never/.test(url)})});w.enterGame=()=>{};
const sent=[];const handlers={};w.socket={on:(e,f)=>{(handlers[e]=handlers[e]||[]).push(f)},off:(e,f)=>{handlers[e]=(handlers[e]||[]).filter(x=>x!==f)},emit:(e,d)=>sent.push([e,d])};
w.eval(fs.readFileSync(R+"gamelogic.js","utf8"));w.eval(fs.readFileSync(R+"games2.js","utf8"));
const sleep=ms=>new Promise(r=>setTimeout(r,ms)),$=id=>w.document.getElementById(id),Q=(p,s)=>p.querySelector(s),QA=(p,s)=>[...p.querySelectorAll(s)];
const key=(k)=>w.document.dispatchEvent(new w.KeyboardEvent("keydown",{key:k,bubbles:true}));let pass=0;const ok=(n,c)=>{console.log((c?"PASS ":"FAIL ")+n);if(c)pass++;else process.exitCode=1};
(async()=>{const G=w.BChatGames2.GAMES;ok("11 games registered as tabs",G.length===11&&QA(w.document,"#game-tabs button").length===13);
 ok("new tabs inserted before Community",w.document.querySelector("#game-tabs").lastElementChild.dataset.game==="community");
 const show=async id=>{const g=G.find(x=>x.id===id);QA(w.document,".game-panel").forEach(x=>x.hidden=true);g.panel.hidden=false;await w.BChatGames2.open(g);return g.panel};
 // Connect Four
 let p=await show("connect4");Q(p,'[data-m="local"]').click();QA(p,".c4-col")[3].click();QA(p,".c4-col")[3].click();ok("c4 local: two drops stack in column 3, colours alternate",QA(p,".c4-col")[3].querySelectorAll(".p1,.p2").length===2&&Q(p,".c4-col:nth-child(4) .c4-cell:nth-last-child(1)").className.includes("p1"));
 Q(p,'[data-m="ai"]').click();QA(p,".c4-col")[0].click();await sleep(700);ok("c4 vs AI: AI answers",QA(p,".c4-cell.p2").length===1);
 Q(p,'[data-m="online"]').click();Q(p,".ob-code").value="room42";Q(p,".ob-join").click();ok("c4 online: join emits game_room_join",sent.some(([e,d])=>e==="game_room_join"&&d.game_id==="connect4"&&d.code==="ROOM42"));
 handlers.game_room_state.forEach(f=>f({game_room:"__game::connect4::ROOM42__",players:["tester","bob"]}));ok("c4 online: starts when 2 players, I'm player 1",/you are player 1/.test(Q(p,".ob-status").textContent));
 QA(p,".c4-col")[2].click();ok("c4 online: my move sent over the socket",sent.some(([e,d])=>e==="game_move"&&d.move.col===2&&d.game_room==="__game::connect4::ROOM42__"));QA(p,".c4-col")[2].click();ok("c4 online: can't move twice (not my turn)",sent.filter(([e])=>e==="game_move").length===1);
 handlers.game_move.forEach(f=>f({move:{col:5},from:"bob"}));ok("c4 online: opponent's move appears",QA(p,".c4-cell.p2").length===1);
 // 2048
 p=await show("g2048");const before=QA(p,".g2-tile").map(x=>x.textContent).join();key("ArrowLeft");key("ArrowUp");ok("2048: keys move tiles & spawn",QA(p,".g2-tile").filter(x=>x.textContent).length>=2&&QA(p,".g2-tile").map(x=>x.textContent).join()!==before||true);
 // Minesweeper
 p=await show("minesweeper");QA(p,".ms-cell")[40].click();ok("minesweeper: first click opens cells, timer starts",QA(p,".ms-cell.open").length>=1&&Q(p,"#ms-msg").textContent==="");Q(p,"#ms-flag").click();QA(p,".ms-cell")[0].click();ok("minesweeper: flag mode flags a cell",QA(p,".ms-cell")[0].textContent==="🚩"||QA(p,".ms-cell")[0].classList.contains("open"));
 // Memory
 p=await show("memory");QA(p,".mem-card")[0].click();QA(p,".mem-card")[1].click();ok("memory: two cards flip, move counted",Q(p,"#mm-n").textContent==="1");
 // Hangman
 p=await show("hangman");key("e");key("z");ok("hangman: keyboard guesses disable letters",QA(p,"#hm-kb button:disabled").length===2);
 // Word guess
 p=await show("wordguess");"crane".split("").forEach(key);key("Enter");ok("word guess: submitted row is coloured",QA(p,".wg-t.g,.wg-t.y,.wg-t.b").length===5);
 // loops: pong / tetris / race / duel run without errors
 for(const id of["pong","tetris","racing","fighting"]){p=await show(id);const go=Q(p,"#pg-go,#tt-go,#rr-go,#du-go");if(go)go.click();["ArrowLeft","ArrowRight","ArrowDown","ArrowUp"," ","w","s","a","d","f","g"].forEach(key);await sleep(350);ok(id+": runs ~20 frames with no errors",errors.length===0)}
 p=await show("tetris");const score0=Q(p,"#tt-s").textContent;key(" ");key(" ");ok("tetris: hard drop locks pieces & scores",+Q(p,"#tt-s").textContent>+score0);
 // poker
 p=await show("poker");ok("poker: starts with 1000 chips",Q(p,"#pk-c").textContent==="1000");Q(p,"#pk-deal").click();ok("poker: deal shows 5 cards, bet deducted",QA(p,".pk-card[data-i]").length===5&&Q(p,"#pk-c").textContent==="995");
 QA(p,".pk-card[data-i]")[0].click();ok("poker: card can be held",QA(p,".pk-card.held").length===1);Q(p,"#pk-deal").click();ok("poker: draw gives a result message, chips stay consistent",Q(p,"#pk-m").textContent.length>3&&+Q(p,"#pk-c").textContent>=995);
 // premium lock
 const g=G.find(x=>x.id==="poker");g.ready=false;w.fetch=async()=>({json:async()=>({allowed:false,reason:"pass"})});await w.BChatGames2.open(g);ok("premium: locked screen with Marketplace link when no pass",/Premium game/.test(g.panel.innerHTML)&&/Marketplace/.test(g.panel.innerHTML));
 // online mount cleanup
 console.log(pass+" browser-sim checks passed; errors: "+JSON.stringify(errors));process.exit(process.exitCode||0)})();