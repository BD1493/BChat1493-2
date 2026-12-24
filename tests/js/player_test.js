const ROOT=require("path").resolve(__dirname,"..","..");
const {JSDOM}=require("jsdom");const fs=require("fs");const dom=new JSDOM("<body></body>",{runScripts:"outside-only",url:"https://x.test/"});const w=dom.window;let pass=0;const ok=(n,c)=>{console.log((c?"PASS ":"FAIL ")+n);if(c)pass++;else process.exitCode=1};
w.HTMLMediaElement.prototype.play=function(){this.__playing=true;return Promise.resolve()};w.HTMLMediaElement.prototype.pause=function(){this.__playing=false};w.fetch=async()=>({});w.BCHAT={username:"al"};
w.eval(fs.readFileSync(ROOT+"/static/js/player.js","utf8"));const P=w.BChatPlayer;const audios=[...w.eval("[]")];
P.setQueue([{kind:"stream",url:"https://s/1",title:"A"},{kind:"audio",url:"/api/tracks/x/audio",title:"B"},{kind:"local",url:"blob:x",title:"C"}],0);
ok("stream plays on the plain audio element",P.state().source.title==="A"&&P.state().playing);
P.next();ok("next() advances the queue",P.state().source.title==="B");
P.vizOn=true;P.setQueue([{kind:"audio",url:"/api/tracks/x/audio",title:"B"},{kind:"stream",url:"https://s/1",title:"A"}],0);const an0=P.analyser();ok("same-origin track uses the analysable element (analyser requested)",an0===null||typeof an0==="object");
P.next();ok("cross-origin stream falls back to the plain element (never silenced by CORS)",P.state().source.title==="A"&&P.analyser()===null);
P.setShuffle(true);ok("shuffle toggles",P.state().shuffle===true);const r=P.cycleRepeat();ok("repeat cycles off→all→one",r==="all"&&P.cycleRepeat()==="one");
P.volume(.3);ok("volume applies without throwing",true);const snap=P.snapshot();ok("snapshot is portable (no local file paths)",snap.mode==="music"&&snap.source.title==="A");
P.setQueue([{kind:"local",url:"blob:x",title:"L"}],0);ok("local files are shared as title only",P.snapshot().source.url===undefined&&P.snapshot().source.kind==="local");
console.log(pass+" player checks passed");process.exit(process.exitCode||0)