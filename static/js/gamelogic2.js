// Pure rules/physics for Games Pack 2 (no DOM) so they can be unit-tested. UI lives in games4.js.
(function(root){"use strict";const L={};const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));L.clamp=clamp;
L.rng=seed=>{let s=seed>>>0||1;return()=>{s=(s*1664525+1013904223)>>>0;return s/4294967296}};
/* ---------- tiny circle physics (used by Fruit Merge + Ragdoll Hoops) ---------- */
L.Phys=function(o){const W=o.w,H=o.h,G=o.gravity==null?.35:o.gravity,B=[],S=[];let id=0;
 const P={bodies:B,springs:S,W,H,onContact:o.onContact||null,
  add(b){b.vx=b.vx||0;b.vy=b.vy||0;b.r=b.r||8;b.m=b.static?Infinity:(b.m||b.r*b.r);b.im=b.static?0:1/b.m;b.rest=b.rest==null?.25:b.rest;b.id=++id;B.push(b);return b},
  remove(b){const i=B.indexOf(b);if(i>=0)B.splice(i,1);for(let k=S.length-1;k>=0;k--)if(S[k].a===b||S[k].b===b)S.splice(k,1)},
  spring(a,b,len,k){S.push({a,b,len,k:k||.05})},
  step(sub){sub=sub||4;const dt=1/sub;for(let s=0;s<sub;s++){
   for(const sp of S){const dx=sp.b.x-sp.a.x,dy=sp.b.y-sp.a.y,d=Math.hypot(dx,dy)||1e-6,f=(d-sp.len)*sp.k,fx=dx/d*f,fy=dy/d*f,ia=sp.a.im,ib=sp.b.im,t=ia+ib||1;sp.a.vx+=fx*ia/t*dt*2;sp.a.vy+=fy*ia/t*dt*2;sp.b.vx-=fx*ib/t*dt*2;sp.b.vy-=fy*ib/t*dt*2}
   for(const b of B){if(b.static)continue;b.vy+=G*dt*(b.gscale==null?1:b.gscale);b.vx*=.9995;b.x+=b.vx*dt;b.y+=b.vy*dt}
   for(let i=0;i<B.length;i++)for(let j=i+1;j<B.length;j++){const a=B[i],c=B[j];if(a.static&&c.static)continue;if(a.group!=null&&a.group===c.group)continue;const dx=c.x-a.x,dy=c.y-a.y,rr=a.r+c.r;if(dx>rr||dx<-rr||dy>rr||dy<-rr)continue;const d2=dx*dx+dy*dy;if(d2>=rr*rr||d2===0)continue;
    const d=Math.sqrt(d2),nx=dx/d,ny=dy/d,ov=rr-d,t=a.im+c.im;a.x-=nx*ov*a.im/t;a.y-=ny*ov*a.im/t;c.x+=nx*ov*c.im/t;c.y+=ny*ov*c.im/t;
    const rv=(c.vx-a.vx)*nx+(c.vy-a.vy)*ny;if(rv<0){const e=Math.min(a.rest,c.rest),j2=-(1+e)*rv/t;a.vx-=j2*a.im*nx;a.vy-=j2*a.im*ny;c.vx+=j2*c.im*nx;c.vy+=j2*c.im*ny}
    if(P.onContact)P.onContact(a,c)}
   for(const b of B){if(b.static)continue;if(b.x<b.r){b.x=b.r;b.vx=Math.abs(b.vx)*b.rest}if(b.x>W-b.r){b.x=W-b.r;b.vx=-Math.abs(b.vx)*b.rest}
    if(b.y>H-b.r){b.y=H-b.r;if(b.vy>0)b.vy=-b.vy*b.rest;b.vx*=.97;b.onFloor=true}else b.onFloor=false;if(o.ceiling&&b.y<b.r){b.y=b.r;b.vy=Math.abs(b.vy)*b.rest}}}}};return P};
/* ---------- Fruit Merge (Suika-style) ---------- */
L.SUIKA_R=[10,14,19,25,31,38,46,55,65];L.SUIKA_PTS=l=>(l+1)*(l+2)/2;
L.Suika=function(rnd){rnd=rnd||Math.random;const g={score:0,over:false,W:320,H:440,line:70,pending:[],next:Math.floor(rnd()*3),cool:0,t:0};
 g.phys=L.Phys({w:320,h:440,gravity:.5,onContact(a,b){if(a.level!=null&&a.level===b.level&&!a.dead&&!b.dead&&a.level<8){a.dead=b.dead=true;g.pending.push({x:(a.x+b.x)/2,y:(a.y+b.y)/2,level:a.level+1})}}});
 g.drop=x=>{if(g.over||g.cool>0)return null;const l=g.next;g.next=Math.floor(rnd()*3);g.cool=25;return g.phys.add({x:clamp(x,L.SUIKA_R[l],g.W-L.SUIKA_R[l]),y:30,r:L.SUIKA_R[l],level:l,rest:.1,age:0})};
 g.step=()=>{g.t++;if(g.cool>0)g.cool--;g.phys.step(5);for(const b of g.phys.bodies.slice())if(b.dead)g.phys.remove(b);for(const m of g.pending){g.phys.add({x:m.x,y:m.y,r:L.SUIKA_R[m.level],level:m.level,rest:.1,age:0});g.score+=L.SUIKA_PTS(m.level)}g.pending.length=0;
  for(const b of g.phys.bodies){b.age=(b.age||0)+1;if(b.y-b.r<g.line&&b.age>80&&Math.abs(b.vy)<.6){b.over=(b.over||0)+1;if(b.over>90)g.over=true}else b.over=0}};
 g.shake=()=>g.phys.bodies.forEach(b=>{b.vx+=(rnd()-.5)*6;b.vy-=rnd()*5});g.removeSmallest=()=>{let s=null;g.phys.bodies.forEach(b=>{if(!s||b.level<s.level)s=b});if(s)g.phys.remove(s);return !!s};return g};
/* ---------- Ragdoll Hoops ---------- */
L.makeRagdoll=(ph,x,group,dir)=>{const torso=ph.add({x,y:262,r:16,group,rest:.1,m:900}),head=ph.add({x,y:232,r:10,group,m:150,rest:.1}),hl=ph.add({x:x-24,y:252,r:7,group,m:60,rest:.3}),hr=ph.add({x:x+24,y:252,r:7,group,m:60,rest:.3});ph.spring(torso,head,28,.12);ph.spring(torso,hl,26,.06);ph.spring(torso,hr,26,.06);return{torso,head,hl,hr,group,dir}};
L.ragJump=(r,ball)=>{if(r.torso.onFloor||r.torso.y>258){r.torso.vy=-7.5;r.head.vy-=3;r.torso.vx+=clamp((ball.x-r.torso.x)*.03,-2.2,2.2)}[r.hl,r.hr].forEach(h=>{h.vx+=clamp((ball.x-h.x)*.08,-4,4);h.vy+=clamp((ball.y-h.y)*.08,-5,2)})};
L.Hoops=function(rnd,difficulty){rnd=rnd||Math.random;const hard=difficulty==null?.14:difficulty,g={t:0,limit:3600,me:0,ai:0,over:false,hy:120,hx:[40,440]};const ph=g.phys=L.Phys({w:480,h:290,gravity:.35});
 g.ball=ph.add({x:240,y:60,r:9,rest:.72,m:40});g.ball.prevY=60;g.p1=L.makeRagdoll(ph,110,1,1);g.p2=L.makeRagdoll(ph,370,2,-1);g.hx.forEach(x=>[-15,15].forEach(d=>ph.add({x:x+d,y:g.hy,r:3,static:true,rest:.5})));
 g.reset=()=>{g.ball.x=240;g.ball.y=60;g.ball.vx=(rnd()-.5)*3;g.ball.vy=0;g.ball.prevY=60};g.jump=()=>L.ragJump(g.p1,g.ball);
 g.step=()=>{if(g.over)return;g.t++;const b=g.ball;b.prevY=b.y;
  const ai=g.p2.torso;if(Math.abs(b.x-ai.x)<95&&rnd()<hard)L.ragJump(g.p2,b);if(ai.onFloor)ai.vx+=clamp((b.x-ai.x)*.004,-.25,.25);
  ph.step(4);for(const [i,x] of g.hx.entries()){if(b.prevY<g.hy&&b.y>=g.hy&&b.vy>0&&Math.abs(b.x-x)<13){if(i===1)g.me++;else g.ai++;g.reset()}}
  if(g.t>=g.limit)g.over=true};
 g.score=()=>Math.max(0,10*g.me-5*g.ai);return g};
/* ---------- Poker roguelike (Balatro-style) ---------- */
L.CARD_V=r=>r===14?11:r>=11?10:r;
L.BAL_TYPES={high:["High Card",5,1],pair:["Pair",10,2],two:["Two Pair",20,2],three:["Three of a Kind",30,3],straight:["Straight",30,4],flush:["Flush",35,4],full:["Full House",40,4],four:["Four of a Kind",60,7],sflush:["Straight Flush",100,8]};
L.balEval=cards=>{const n=cards.length;if(!n)return null;const rs=cards.map(c=>c.r),cnt={};rs.forEach(r=>cnt[r]=(cnt[r]||0)+1);const groups=Object.entries(cnt).map(([r,c])=>({r:+r,c})).sort((a,b)=>b.c-a.c||b.r-a.r);
 const flush=n===5&&cards.every(c=>c.s===cards[0].s),sr=[...new Set(rs)].sort((a,b)=>a-b),straight=n===5&&sr.length===5&&(sr[4]-sr[0]===4||sr.join()==="2,3,4,5,14");let type,scoring;
 if(straight&&flush){type="sflush";scoring=cards}else if(groups[0].c===4){type="four";scoring=cards.filter(c=>c.r===groups[0].r)}else if(groups[0].c===3&&groups[1]&&groups[1].c===2){type="full";scoring=cards}else if(flush){type="flush";scoring=cards}else if(straight){type="straight";scoring=cards}
 else if(groups[0].c===3){type="three";scoring=cards.filter(c=>c.r===groups[0].r)}else if(groups[0].c===2&&groups[1]&&groups[1].c===2){type="two";scoring=cards.filter(c=>cnt[c.r]===2)}else if(groups[0].c===2){type="pair";scoring=cards.filter(c=>c.r===groups[0].r)}else{type="high";scoring=[cards.slice().sort((a,b)=>b.r-a.r)[0]]}
 const t=L.BAL_TYPES[type];return{type,name:t[0],chips:t[1],mult:t[2],scoring}};
const hasPair=t=>["pair","two","full","three","four"].includes(t);
L.JOKERS=[{id:"j_mult",name:"Joker",cost:3,desc:"+4 Mult",f:()=>({mult:4})},{id:"j_chips",name:"Chip Collector",cost:3,desc:"+30 Chips",f:()=>({chips:30})},{id:"j_pair",name:"Pair Fan",cost:4,desc:"+8 Mult on any hand with a pair",f:c=>hasPair(c.type)?{mult:8}:{}},
 {id:"j_heart",name:"Heartbreaker",cost:4,desc:"+2 Mult per scoring ♥",f:c=>({mult:2*c.scoring.filter(x=>x.s===1).length})},{id:"j_flush",name:"Flush Master",cost:6,desc:"×1.5 Mult on Flush",f:c=>c.type==="flush"||c.type==="sflush"?{xmult:1.5}:{}},
 {id:"j_straight",name:"Straight Shooter",cost:4,desc:"+50 Chips on Straight",f:c=>c.type==="straight"||c.type==="sflush"?{chips:50}:{}},{id:"j_face",name:"Face Painter",cost:4,desc:"+10 Chips per scoring face card",f:c=>({chips:10*c.scoring.filter(x=>x.r>=11&&x.r<=13).length})},
 {id:"j_stack",name:"Fat Stack",cost:7,desc:"×1.3 Mult always",f:()=>({xmult:1.3})},{id:"j_greedy",name:"Greedy Joker",cost:5,desc:"+$1 per hand played",f:()=>({gold:1})},{id:"j_seven",name:"Lucky Seven",cost:4,desc:"+7 Mult if a 7 scores",f:c=>c.scoring.some(x=>x.r===7)?{mult:7}:{}}];
L.balScore=(cards,jokers)=>{const e=L.balEval(cards);if(!e)return null;let chips=e.chips+e.scoring.reduce((a,c)=>a+L.CARD_V(c.r),0),mult=e.mult,x=1,gold=0;for(const j of jokers||[]){const r=j.f(e)||{};chips+=r.chips||0;mult+=r.mult||0;x*=r.xmult||1;gold+=r.gold||0}return{...e,chips,mult,xmult:x,gold,total:Math.floor(chips*mult*x)}};
L.BAL_TARGETS=[300,450,600,800,1100,1500,2000,2800];
L.Bal=function(rnd){rnd=rnd||Math.random;const mk=()=>{const d=[];for(let s=0;s<4;s++)for(let r=2;r<=14;r++)d.push({r,s});for(let i=d.length-1;i>0;i--){const j=Math.floor(rnd()*(i+1));[d[i],d[j]]=[d[j],d[i]]}return d};
 const g={round:0,deck:mk(),hand:[],hands:4,discards:3,score:0,gold:0,jokers:[],phase:"play",shop:[],cleared:0,lastPlay:null,rnd};g.target=()=>L.BAL_TARGETS[g.round];
 g.draw=()=>{while(g.hand.length<8&&g.deck.length)g.hand.push(g.deck.pop())};g.draw();
 g.play=idx=>{if(g.phase!=="play"||!idx.length||idx.length>5||g.hands<=0)return null;const cards=[...new Set(idx)].sort((a,b)=>a-b).map(i=>g.hand[i]);if(cards.some(c=>!c))return null;const r=L.balScore(cards,g.jokers);g.score+=r.total;g.gold+=r.gold;g.hand=g.hand.filter((_,i)=>!idx.includes(i));g.hands--;g.draw();g.lastPlay=r;
  if(g.score>=g.target()){g.cleared++;g.gold+=4+g.hands;if(g.round>=7){g.phase="won"}else{g.phase="shop";g.shop=L.JOKERS.slice().sort(()=>rnd()-.5).slice(0,3)}}else if(g.hands<=0)g.phase="over";return r};
 g.discard=idx=>{if(g.phase!=="play"||g.discards<=0||!idx.length||idx.length>5)return false;g.hand=g.hand.filter((_,i)=>!idx.includes(i));g.discards--;g.draw();return true};
 g.buy=i=>{const j=g.shop[i];if(g.phase!=="shop"||!j||g.gold<j.cost||g.jokers.length>=5||g.jokers.some(x=>x.id===j.id))return false;g.gold-=j.cost;g.jokers.push(j);g.shop.splice(i,1);return true};
 g.nextRound=()=>{if(g.phase!=="shop")return false;g.round++;g.score=0;g.hands=4;g.discards=3;g.deck=mk();g.hand=[];g.draw();g.phase="play";return true};g.finalScore=()=>g.cleared*100;return g};
/* ---------- rope swinging (Rocket Hook Climber + Cyber Ninja Rope) ---------- */
L.rope={attach(s,p,pull){const d=Math.hypot(s.x-p.x,s.y-p.y)||1,k=pull==null?5.5:pull;s.vx+=(p.x-s.x)/d*k;s.vy+=(p.y-s.y)/d*k;s.rope={px:p.x,py:p.y,len:Math.max(50,d*.92)}},release(s){s.rope=null},
 nearest(s,pegs,maxD,ok){let b=null,bd=maxD;for(const p of pegs){if(ok&&!ok(p))continue;const d=Math.hypot(p.x-s.x,p.y-s.y);if(d<bd){bd=d;b=p}}return b},
 step(s,grav){s.vy+=grav;s.x+=s.vx;s.y+=s.vy;if(s.rope){const r=s.rope,dx=s.x-r.px,dy=s.y-r.py,d=Math.hypot(dx,dy);if(d>r.len){const nx=dx/d,ny=dy/d;s.x=r.px+nx*r.len;s.y=r.py+ny*r.len;const vn=s.vx*nx+s.vy*ny;if(vn>0){s.vx-=vn*nx;s.vy-=vn*ny}}s.vx*=.999;s.vy*=.999}else{s.vx*=.995}}};
L.Hook=function(rnd){rnd=rnd||Math.random;const g={x:180,y:400,vx:0,vy:0,rope:null,pegs:[],cam:140,height:0,score:0,over:false,t:0,boost:0};
 for(let i=0;i<8;i++)g.pegs.push({x:60+rnd()*240,y:300-i*115});const gen=()=>{while(g.pegs[g.pegs.length-1].y>g.cam-700){const l=g.pegs[g.pegs.length-1];g.pegs.push({x:50+rnd()*260,y:l.y-(90+rnd()*55)})}};
 g.tap=()=>{if(g.over)return;if(g.rope){L.rope.release(g);return}const p=L.rope.nearest(g,g.pegs,240,p=>p.y<g.y-15)||L.rope.nearest(g,g.pegs,240,p=>p.y<g.y+30);if(p)L.rope.attach(g,p)};
 g.item=k=>{if(k==="boost")g.boost++};
 g.step=()=>{if(g.over)return;g.t++;L.rope.step(g,.32);if(g.x<10){g.x=10;g.vx=Math.abs(g.vx)*.5}if(g.x>350){g.x=350;g.vx=-Math.abs(g.vx)*.5}
  g.height=Math.max(g.height,(400-g.y)/10);g.score=Math.floor(g.height);g.cam=Math.min(g.cam,g.y-250);gen();g.pegs=g.pegs.filter(p=>p.y<g.cam+700);
  if(g.y>g.cam+560){if(g.boost>0){g.boost--;g.vy=-13;g.rope=null;g.y=g.cam+520}else g.over=true}};return g};
L.Ninja=function(rnd){rnd=rnd||Math.random;const g={x:30,y:240,vx:1.6,vy:0,rope:null,anchors:[],time:0,finishX:3000,over:false,win:false,score:0};for(let x=140;x<g.finishX+300;x+=120+rnd()*70)g.anchors.push({x,y:30+rnd()*50});
 g.tap=()=>{if(g.over)return;if(g.rope){L.rope.release(g);return}const a=L.rope.nearest(g,g.anchors,280,a=>a.x>g.x-30);if(a)L.rope.attach(g,a)};
 g.step=()=>{if(g.over)return;g.time++;if(g.x<80&&g.y>=240&&!g.rope){g.y=240;g.vy=0;g.x+=g.vx}else L.rope.step(g,.3);
  if(g.y<10){g.y=10;g.vy=Math.abs(g.vy)*.5}if(g.x>=g.finishX){g.win=true;g.over=true}else if(g.y>300){g.over=true}
  g.score=g.win?500+Math.max(0,500-Math.floor(g.time/60*5)):Math.floor(g.x/10)};return g};
/* ---------- Helix Smash ---------- */
L.Helix=function(rnd){rnd=rnd||Math.random;const SEG=12,SA=2*Math.PI/SEG,LH=2,BR=.35,BOUNCE=.2,G=.011,g={score:0,over:false,angle:0,y:0,vy:0,combo:0,levels:[],cleared:0,deadAt:null,t:0,SEG,LH,BR};
 const gen=i=>{const s=Array(SEG).fill(1),gaps=1+Math.floor(rnd()*3),st=Math.floor(rnd()*SEG);for(let k=0;k<gaps;k++)s[(st+k)%SEG]=0;let d=Math.min(4,Math.floor(i/5));for(let tries=0;d>0&&tries<30;tries++){const k=Math.floor(rnd()*SEG);if(s[k]===1){s[k]=2;d--}}return{i,y:-(i+1)*LH,seg:s}};
 const ensure=()=>{while(g.levels.length<g.cleared+12)g.levels.push(gen(g.levels.length))};ensure();
 g.smashing=()=>g.combo>=3;g.turn=d=>{g.angle+=d};g.under=()=>Math.floor((((-g.angle)%(2*Math.PI))+2*Math.PI)%(2*Math.PI)/SA)%SEG;
 g.step=()=>{if(g.over)return;g.t++;const prev=g.y-BR;g.vy=Math.max(-.33,g.vy-G);g.y+=g.vy;const lv=g.levels[g.cleared];if(!lv)return;
  if(prev>=lv.y&&g.y-BR<lv.y){const k=g.under(),v=lv.seg[k];
   if(v===0){g.cleared++;g.combo++;g.score+=1;ensure()}
   else if(g.smashing()){lv.seg[k]=0;g.cleared++;g.combo++;g.score+=3;ensure()}
   else if(v===1){g.y=lv.y+BR;g.vy=BOUNCE;g.combo=0}
   else{g.over=true;g.deadAt=lv.i}}};
 g.revive=()=>{if(g.deadAt==null)return false;const lv=g.levels[g.cleared];lv.seg[g.under()]=0;g.over=false;g.deadAt=null;g.y=lv.y+BR+.5;g.vy=BOUNCE;return true};return g};
/* ---------- Neon Parkour ---------- */
L.Parkour=function(rnd,opts){rnd=rnd||Math.random;opts=opts||{};const g={x:0,y:1,z:0,vy:0,onGround:false,coyote:0,platforms:[{x:0,y:0,z:0,w:6,d:6}],last:0,over:false,win:false,score:0,lowgrav:!!opts.lowgrav,cp:!!opts.checkpoint,cpUsed:false,t:0,resp:null,N:24,speed:.16};
 for(let i=1;i<g.N;i++){const p=g.platforms[i-1],gap=2+Math.min(2.6,i*.1)+rnd()*1.0,w=3+rnd()*2,d=3+rnd()*2;g.platforms.push({x:clamp(p.x+(rnd()-.5)*5,-6,6),y:clamp(p.y+(rnd()-.5)*1.6,-1.5,2.5),z:p.z-(p.d/2+gap+d/2),w,d})}
 g.resp=g.platforms[0];g.finishZ=g.platforms[g.N-1].z;g.steer=0;g.jump=()=>{if(g.onGround||g.coyote>0){g.vy=.25;g.onGround=false;g.coyote=0}};g.item=k=>{if(k==="lowgrav")g.lowgrav=true;if(k==="checkpoint")g.cp=true};
 g.step=()=>{if(g.over)return;g.t++;g.z-=g.speed;g.x=clamp(g.x+g.steer*.13,-9,9);g.vy-=.012*(g.lowgrav?.5:1);const pb=g.y-.5;g.y+=g.vy;g.onGround=false;
  for(let i=0;i<g.platforms.length;i++){const p=g.platforms[i];if(Math.abs(g.x-p.x)<p.w/2+.3&&Math.abs(g.z-p.z)<p.d/2+.3&&g.vy<=0&&pb>=p.y-.05&&g.y-.5<=p.y+.02){g.y=p.y+.5;g.vy=0;g.onGround=true;g.coyote=6;if(i>g.last){g.last=i;g.resp=p}}}
  if(!g.onGround&&g.coyote>0)g.coyote--;
  if(g.y<-12){if(g.cp&&!g.cpUsed&&g.resp){g.cpUsed=true;g.x=g.resp.x;g.z=g.resp.z;g.y=g.resp.y+1;g.vy=0}else g.over=true}
  g.score=Math.floor(-g.z/2);if(g.last===g.N-1&&g.onGround){g.win=true;g.over=true;g.score+=150}};return g};
/* ---------- Retro Drift Racer ---------- */
L.driftTrack=()=>{const pts=[],x0=70,x1=290,y0=70,y1=470,r=70;const arc=(cx,cy,a0)=>{for(let i=0;i<=8;i++){const a=a0+i/8*Math.PI/2;pts.push({x:cx+Math.cos(a)*r,y:cy+Math.sin(a)*r})}};
 for(let x=x0+r;x<=x1-r;x+=20)pts.push({x,y:y0});arc(x1-r,y0+r,-Math.PI/2);for(let y=y0+r;y<=y1-r;y+=20)pts.push({x:x1,y});arc(x1-r,y1-r,0);for(let x=x1-r;x>=x0+r;x-=20)pts.push({x,y:y1});arc(x0+r,y1-r,Math.PI/2);for(let y=y1-r;y>=y0+r;y-=20)pts.push({x:x0,y});arc(x0+r,y0+r,Math.PI);return pts};
L.Drift=function(rnd,mods){mods=mods||{};const track=L.driftTrack(),N=track.length,half=(mods.wide?58:46),maxS=3.3*(mods.fast?1.15:1)*(mods.truck?.9:1),gripT=mods.ice?.025:(mods.truck?.07:.05),gripS=mods.ice?.1:.2;
 const g={x:track[0].x,y:track[0].y,a:0,vx:maxS,vy:0,hold:false,over:false,t:0,limit:3600,cp:0,next:1,cpPassed:0,laps:0,crashes:0,score:0,track,N};const cps=[Math.floor(N*.25),Math.floor(N*.5),Math.floor(N*.75),0];
 g.nearest=()=>{let bi=0,bd=1e9;for(let i=0;i<N;i++){const d=(track[i].x-g.x)**2+(track[i].y-g.y)**2;if(d<bd){bd=d;bi=i}}return{i:bi,d:Math.sqrt(bd)}};
 g.tangent=i=>{const a=track[i],b=track[(i+1)%N];return Math.atan2(b.y-a.y,b.x-a.x)};
 g.step=()=>{if(g.over)return;g.t++;if(g.hold)g.a+=.05;const tx=Math.cos(g.a)*maxS,ty=Math.sin(g.a)*maxS,gr=g.hold?gripT:gripS;g.vx+=(tx-g.vx)*gr;g.vy+=(ty-g.vy)*gr;g.x+=g.vx;g.y+=g.vy;const n=g.nearest();
  if(n.d>half){const tr=track[n.i],dx=tr.x-g.x,dy=tr.y-g.y,d=Math.hypot(dx,dy)||1;g.x=tr.x-dx/d*half;g.y=tr.y-dy/d*half;g.vx*=.45;g.vy*=.45;g.crashes++}
  const target=cps[g.next-1<0?3:g.next-1],ci=n.i;if(Math.min(Math.abs(ci-target),N-Math.abs(ci-target))<=2){g.cpPassed++;g.next=g.next%4+1;if(g.next===1)g.laps++}
  g.score=g.cpPassed*25;if(g.t>=g.limit)g.over=true};return g};
/* ---------- Horde Survivors ---------- */
L.Surv=function(rnd,mods){rnd=rnd||Math.random;mods=mods||{};const W=360,H=480,g={W,H,x:180,y:240,hp:100+(mods.hp||0),maxhp:100+(mods.hp||0),enemies:[],gems:[],arrows:[],t:0,kills:0,xp:0,lvl:1,orbs:1,orbAng:0,fireRate:50,dmg:1*(mods.dmg||1),speed:2.2*(mods.speed||1),over:false,score:0,invuln:0,tx:180,ty:240};
 g.move=(x,y)=>{g.tx=x;g.ty=y};const up=()=>{const k=g.lvl%4;if(k===0)g.orbs=Math.min(6,g.orbs+1);else if(k===1)g.fireRate=Math.max(12,Math.floor(g.fireRate*.82));else if(k===2)g.dmg+=.3;else g.speed*=1.05};
 g.step=()=>{if(g.over)return;g.t++;const dx=g.tx-g.x,dy=g.ty-g.y,d=Math.hypot(dx,dy);if(d>3){g.x=clamp(g.x+dx/d*Math.min(g.speed,d),8,W-8);g.y=clamp(g.y+dy/d*Math.min(g.speed,d),8,H-8)}if(g.invuln>0)g.invuln--;
  if(g.t%Math.max(7,38-Math.floor(g.t/150))===0){const e=Math.floor(rnd()*4);g.enemies.push({x:e===0?0:e===1?W:rnd()*W,y:e===2?0:e===3?H:rnd()*H,hp:1+Math.floor(g.t/1800),sp:.55+rnd()*.35+Math.min(.7,g.t/7200),cd:0})}
  for(const e of g.enemies){const ex=g.x-e.x,ey=g.y-e.y,ed=Math.hypot(ex,ey)||1;e.x+=ex/ed*e.sp;e.y+=ey/ed*e.sp;if(e.cd>0)e.cd--;if(ed<14&&!g.invuln){g.hp-=8;g.invuln=22;if(g.hp<=0)g.over=true}}
  g.orbAng+=.08;for(let k=0;k<g.orbs;k++){const a=g.orbAng+k*2*Math.PI/g.orbs,ox=g.x+Math.cos(a)*44,oy=g.y+Math.sin(a)*44;for(const e of g.enemies)if(!e.cd&&Math.hypot(e.x-ox,e.y-oy)<15){e.hp-=g.dmg;e.cd=10}}
  if(g.t%g.fireRate===0){let b=null,bd=230;for(const e of g.enemies){const dd=Math.hypot(e.x-g.x,e.y-g.y);if(dd<bd){bd=dd;b=e}}if(b){const a=Math.atan2(b.y-g.y,b.x-g.x);g.arrows.push({x:g.x,y:g.y,vx:Math.cos(a)*5,vy:Math.sin(a)*5,l:60})}}
  for(const a of g.arrows){a.x+=a.vx;a.y+=a.vy;a.l--;for(const e of g.enemies)if(a.l>0&&Math.hypot(e.x-a.x,e.y-a.y)<9){e.hp-=g.dmg;a.l=0}}g.arrows=g.arrows.filter(a=>a.l>0);
  const dead=g.enemies.filter(e=>e.hp<=0);dead.forEach(e=>{g.kills++;g.gems.push({x:e.x,y:e.y})});g.enemies=g.enemies.filter(e=>e.hp>0);
  g.gems=g.gems.filter(m=>{const dd=Math.hypot(m.x-g.x,m.y-g.y);if(dd<55){m.x+=(g.x-m.x)*.15;m.y+=(g.y-m.y)*.15}if(dd<16){g.xp++;if(g.xp>=g.lvl*5){g.xp=0;g.lvl++;up()}return false}return true});
  g.score=Math.floor(g.t/60*2)+g.kills};return g};
if(typeof module!=="undefined"&&module.exports)module.exports=L;else root.BChatGameLogic2=L})(typeof window!=="undefined"?window:globalThis);
