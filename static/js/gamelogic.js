// Pure game rules (no DOM) so they can be unit-tested. UI lives in games2.js.
(function(root){"use strict";const L={};
L.shuffle=(a,rnd=Math.random)=>{a=a.slice();for(let i=a.length-1;i>0;i--){const j=Math.floor(rnd()*(i+1));[a[i],a[j]]=[a[j],a[i]]}return a};
/* ---------- Connect Four (rows 0=top, players 1/2, winner 3 = draw) ---------- */
L.c4New=()=>Array.from({length:6},()=>Array(7).fill(0));
L.c4Drop=(b,c,p)=>{for(let r=5;r>=0;r--)if(!b[r][c]){b[r][c]=p;return r}return -1};
L.c4Winner=b=>{const D=[[0,1],[1,0],[1,1],[1,-1]];for(let r=0;r<6;r++)for(let c=0;c<7;c++){const p=b[r][c];if(!p)continue;for(const[dr,dc]of D){let k=1;while(k<4){const rr=r+dr*k,cc=c+dc*k;if(rr<0||rr>5||cc<0||cc>6||b[rr][cc]!==p)break;k++}if(k===4)return p}}return b[0].every(x=>x)?3:0};
const win=(w,p)=>{const o=3-p,a=w.filter(x=>x===p).length,e=w.filter(x=>x===0).length,b=w.filter(x=>x===o).length;return a===4?100:a===3&&e===1?5:a===2&&e===2?2:b===3&&e===1?-4:0};
L.c4Eval=(b,p)=>{let s=0;for(let r=0;r<6;r++)if(b[r][3]===p)s+=3;for(let r=0;r<6;r++)for(let c=0;c<7;c++){if(c<=3)s+=win([0,1,2,3].map(k=>b[r][c+k]),p);if(r<=2)s+=win([0,1,2,3].map(k=>b[r+k][c]),p);if(r<=2&&c<=3)s+=win([0,1,2,3].map(k=>b[r+k][c+k]),p);if(r<=2&&c>=3)s+=win([0,1,2,3].map(k=>b[r+k][c-k]),p)}return s};
const cp=b=>b.map(r=>r.slice());
function mm(b,d,al,be,max,me){const w=L.c4Winner(b);if(w===me)return 1e6+d;if(w===3-me)return -1e6-d;if(w===3)return 0;if(d===0)return L.c4Eval(b,me);
 const cols=[3,2,4,1,5,0,6].filter(c=>!b[0][c]);if(max){let v=-Infinity;for(const c of cols){const n=cp(b);L.c4Drop(n,c,me);v=Math.max(v,mm(n,d-1,al,be,false,me));al=Math.max(al,v);if(al>=be)break}return v}
 let v=Infinity;for(const c of cols){const n=cp(b);L.c4Drop(n,c,3-me);v=Math.min(v,mm(n,d-1,al,be,true,me));be=Math.min(be,v);if(al>=be)break}return v}
L.c4Best=(b,p,depth=4)=>{const cols=[3,2,4,1,5,0,6].filter(c=>!b[0][c]);let best=cols[0],bs=-Infinity;for(const c of cols){const n=cp(b);L.c4Drop(n,c,p);const s=mm(n,depth-1,-Infinity,Infinity,false,p);if(s>bs){bs=s;best=c}}return best};
/* ---------- 2048 (dir 0 left,1 up,2 right,3 down) ---------- */
L.g2Spawn=(b,rnd=Math.random)=>{const e=[];b.forEach((r,i)=>r.forEach((v,j)=>{if(!v)e.push([i,j])}));if(!e.length)return false;const[i,j]=e[Math.floor(rnd()*e.length)];b[i][j]=rnd()<.9?2:4;return true};
L.g2New=(rnd)=>{const b=Array.from({length:4},()=>Array(4).fill(0));L.g2Spawn(b,rnd);L.g2Spawn(b,rnd);return b};
L.g2Slide=row=>{const a=row.filter(x=>x);let gained=0;for(let i=0;i<a.length-1;i++)if(a[i]===a[i+1]){a[i]*=2;gained+=a[i];a.splice(i+1,1)}while(a.length<4)a.push(0);return{row:a,gained}};
L.g2Move=(b,dir)=>{const n=b.map(r=>r.slice());let gained=0;for(let i=0;i<4;i++){let line=dir===0?b[i].slice():dir===2?b[i].slice().reverse():dir===1?b.map(r=>r[i]):b.map(r=>r[i]).reverse();const s=L.g2Slide(line);gained+=s.gained;let out=s.row;if(dir===2||dir===3)out=out.slice().reverse();for(let j=0;j<4;j++){if(dir<2&&dir===0)n[i][j]=out[j];else if(dir===2)n[i][j]=out[j];else n[j][i]=out[j]}}
 return{board:n,gained,moved:JSON.stringify(n)!==JSON.stringify(b)}};
L.g2Can=b=>{for(let i=0;i<4;i++)for(let j=0;j<4;j++){if(!b[i][j])return true;if(j<3&&b[i][j]===b[i][j+1])return true;if(i<3&&b[i][j]===b[i+1][j])return true}return false};
/* ---------- Minesweeper ---------- */
L.msNew=(w,h,m,sr,sc,rnd=Math.random)=>{const safe=new Set();for(let dr=-1;dr<=1;dr++)for(let dc=-1;dc<=1;dc++)safe.add((sr+dr)+","+(sc+dc));
 let cells=[];for(let r=0;r<h;r++)for(let c=0;c<w;c++)cells.push([r,c]);let pool=cells.filter(([r,c])=>!safe.has(r+","+c));if(pool.length<m)pool=cells.filter(([r,c])=>!(r===sr&&c===sc));
 pool=L.shuffle(pool,rnd).slice(0,m);const mines=Array.from({length:h},()=>Array(w).fill(false));pool.forEach(([r,c])=>mines[r][c]=true);
 const adj=Array.from({length:h},(_,r)=>Array.from({length:w},(_,c)=>{let n=0;for(let dr=-1;dr<=1;dr++)for(let dc=-1;dc<=1;dc++){const rr=r+dr,cc=c+dc;if((dr||dc)&&rr>=0&&rr<h&&cc>=0&&cc<w&&mines[rr][cc])n++}return n}));
 return{w,h,m,mines,adj,open:Array.from({length:h},()=>Array(w).fill(false)),flag:Array.from({length:h},()=>Array(w).fill(false))}};
L.msReveal=(s,r,c)=>{if(s.flag[r][c]||s.open[r][c])return 0;if(s.mines[r][c]){s.open[r][c]=true;return -1}let n=0;const st=[[r,c]];while(st.length){const[y,x]=st.pop();if(y<0||x<0||y>=s.h||x>=s.w||s.open[y][x]||s.flag[y][x])continue;s.open[y][x]=true;n++;if(s.adj[y][x]===0)for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++)if(dy||dx)st.push([y+dy,x+dx])}return n};
L.msWon=s=>{for(let r=0;r<s.h;r++)for(let c=0;c<s.w;c++)if(!s.mines[r][c]&&!s.open[r][c])return false;return true};
/* ---------- Word games ---------- */
L.WORDS5=("about above actor adult after again agree ahead alarm album alert alike alive allow alone along alter among angel anger angle angry apart apple apply arena argue arise armed aside asset avoid awake award aware badly baker basic beach began begin being below bench birth black blame blank blast blind block blood board boost bound brain brand brave bread break brick brief bring broad brown build burst buyer cabin candy carry catch cause chain chair chart chase cheap check chest chief child chose civil claim class clean clear click climb clock close cloud coach coast could count court cover craft crash crazy cream crime cross crowd crown curve cycle daily dance death delay depth dirty doubt dozen draft drama dream dress drink drive earth eight elite empty enemy enjoy enter equal error event every exact exist extra faith false fault field fifth fight final first flame fleet floor focus force frame fresh front fruit fully funny ghost giant given glass globe glory grace grade grain grand grant grass great green gross group grown guard guess guest guide happy heart heavy honey horse hotel house human ideal image index inner input issue joint judge juice knife known label large laser later laugh layer learn least leave legal level light limit lunch magic major maker march match maybe mayor medal media metal might minor mixed model money month moral motor mount mouse mouth movie music nerve never newly night noise north novel nurse ocean offer often order other ought paint panel paper party peace phase phone photo piano piece pilot pitch place plain plane plant plate point pound power press price pride prime print prize proof proud queen quick quiet radio raise range rapid ratio reach ready right river robot rough round route royal rural scale scene scope score sense serve seven shade shape share sharp sheet shelf shell shift shine shirt shock shoot short shown sight sixth skill sleep slide small smart smile smoke solid solve sorry sound south space spare speak speed spend split sport staff stage stand start state steam steel stick still stock stone store storm story strip study stuff style sugar suite super sweet table taste teach thank their theme there thick thing think third those three throw tight title today topic total touch tough tower track trade trail train treat trend trial tribe trick truly trust truth twice uncle under union unity until upper upset urban usual valid value video virus visit vital voice waste watch water wheel where which while white whole whose woman world worry worse worth would wound write wrong young youth").split(" ").filter(w=>w.length===5);
L.wgScore=(guess,answer)=>{guess=guess.toLowerCase();answer=answer.toLowerCase();const res=Array(5).fill("b"),left={};for(let i=0;i<5;i++){if(guess[i]===answer[i])res[i]="g";else left[answer[i]]=(left[answer[i]]||0)+1}for(let i=0;i<5;i++)if(res[i]==="b"&&left[guess[i]]>0){res[i]="y";left[guess[i]]--}return res};
L.wgDaily=(d=new Date())=>{const n=d.getUTCFullYear()*10000+(d.getUTCMonth()+1)*100+d.getUTCDate();return L.WORDS5[(n*2654435761>>>0)%L.WORDS5.length]};
L.HANGMAN={animals:"elephant giraffe penguin dolphin kangaroo butterfly crocodile squirrel hedgehog octopus".split(" "),food:"pizza burger spaghetti pancake chocolate sandwich avocado popcorn broccoli noodles".split(" "),places:"mountain volcano library stadium airport museum island desert jungle harbor".split(" "),tech:"keyboard internet browser network password battery pixel server website chatroom".split(" ")};
L.hmMask=(word,guessed)=>word.split("").map(ch=>guessed.includes(ch)?ch:"_").join(" ");
/* ---------- Tetris ---------- */
L.TETS={I:[[0,0,0,0],[1,1,1,1],[0,0,0,0],[0,0,0,0]],O:[[1,1],[1,1]],T:[[0,1,0],[1,1,1],[0,0,0]],S:[[0,1,1],[1,1,0],[0,0,0]],Z:[[1,1,0],[0,1,1],[0,0,0]],J:[[1,0,0],[1,1,1],[0,0,0]],L:[[0,0,1],[1,1,1],[0,0,0]]};
L.tRotate=m=>m[0].map((_,i)=>m.map(r=>r[i]).reverse());
L.tNew=()=>Array.from({length:20},()=>Array(10).fill(0));
L.tCollide=(bd,m,x,y)=>m.some((row,r)=>row.some((v,c)=>v&&(x+c<0||x+c>=10||y+r>=20||(y+r>=0&&bd[y+r][x+c]))));
L.tMerge=(bd,m,x,y,color)=>{m.forEach((row,r)=>row.forEach((v,c)=>{if(v&&y+r>=0)bd[y+r][x+c]=color}))};
L.tClear=bd=>{let n=0;for(let r=19;r>=0;r--)if(bd[r].every(v=>v)){bd.splice(r,1);bd.unshift(Array(10).fill(0));n++;r++}return n};
L.tScore=(lines,level)=>[0,100,300,500,800][lines]*(level+1);
/* ---------- Video poker (Jacks or Better) ---------- */
L.deck=(rnd)=>{const d=[];for(let s=0;s<4;s++)for(let r=2;r<=14;r++)d.push({r,s});return L.shuffle(d,rnd)};
L.pokerEval=h=>{const rs=h.map(c=>c.r).sort((a,b)=>a-b),flush=h.every(c=>c.s===h[0].s),cnt={};rs.forEach(r=>cnt[r]=(cnt[r]||0)+1);const g=Object.values(cnt).sort((a,b)=>b-a);
 const straight=new Set(rs).size===5&&(rs[4]-rs[0]===4||rs.join()==="2,3,4,5,14");
 if(straight&&flush)return rs[0]===10?{name:"Royal Flush",mult:250}:{name:"Straight Flush",mult:50};
 if(g[0]===4)return{name:"Four of a Kind",mult:25};if(g[0]===3&&g[1]===2)return{name:"Full House",mult:9};if(flush)return{name:"Flush",mult:6};if(straight)return{name:"Straight",mult:4};
 if(g[0]===3)return{name:"Three of a Kind",mult:3};if(g[0]===2&&g[1]===2)return{name:"Two Pair",mult:2};
 if(g[0]===2&&Object.keys(cnt).some(r=>cnt[r]===2&&+r>=11))return{name:"Jacks or Better",mult:1};return{name:"No win",mult:0}};
if(typeof module!=="undefined"&&module.exports)module.exports=L;else root.BChatGameLogic=L})(typeof window!=="undefined"?window:globalThis);
