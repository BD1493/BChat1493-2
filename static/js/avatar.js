// SVG avatar + profile banner renderer. The server only stores ids; every look is drawn here.
window.BChatAvatar=(function(){"use strict";
const SKIN={s1:"#ffe0c7",s2:"#f1c9a5",s3:"#d9a066",s4:"#a56a3f",s5:"#6b4226",s6:"#8fe388"};
function bg(id){switch(id){case"b2":return'<defs><linearGradient id="gb" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#4cf3ff"/><stop offset="1" stop-color="#ff3dbb"/></linearGradient></defs><rect width="100" height="100" fill="url(#gb)"/>';
 case"b3":return'<rect width="100" height="100" fill="#070a18"/>'+Array.from({length:22},(_,i)=>`<circle cx="${(i*37)%100}" cy="${(i*53)%70}" r="${i%3?.6:1.1}" fill="#fff" opacity="${.4+(i%4)*.15}"/>`).join("");
 case"b4":return'<defs><linearGradient id="ga" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#04121f"/><stop offset=".5" stop-color="#0f6f6a"><animate attributeName="stop-color" values="#0f6f6a;#6a2fb8;#0f6f6a" dur="6s" repeatCount="indefinite"/></stop><stop offset="1" stop-color="#04121f"/></linearGradient></defs><rect width="100" height="100" fill="url(#ga)"/>';
 case"b5":return'<rect width="100" height="100" fill="#000"/>'+Array.from({length:10},(_,i)=>`<text x="${i*10+2}" y="12" font-size="9" fill="#39ff14" font-family="monospace">0<animate attributeName="y" values="-10;110" dur="${2+(i%4)*.7}s" repeatCount="indefinite"/></text>`).join("");
 default:return'<rect width="100" height="100" fill="#1b2540"/>'}}
function outfit(id){switch(id){case"o2":return'<path d="M12 100 Q14 72 50 70 Q86 72 88 100Z" fill="#7c4dff"/><path d="M36 72 Q50 84 64 72" fill="none" stroke="#5b34c4" stroke-width="3"/>';
 case"o3":return'<path d="M12 100 Q14 72 50 70 Q86 72 88 100Z" fill="#222"/><path d="M42 71 L50 90 L58 71Z" fill="#fff"/><path d="M48 76 L52 76 L53 92 L50 96 L47 92Z" fill="#c62828"/>';
 case"o4":return'<path d="M12 100 Q14 72 50 70 Q86 72 88 100Z" fill="#12172b"/><path d="M30 74 L30 100 M70 74 L70 100 M50 72 L50 100" stroke="#4cf3ff" stroke-width="1.6"/><path d="M36 71 L50 80 L64 71" fill="none" stroke="#ff3dbb" stroke-width="2"/>';
 case"o5":return'<path d="M12 100 Q14 72 50 70 Q86 72 88 100Z" fill="#eef2f7"/><ellipse cx="50" cy="72" rx="16" ry="5" fill="none" stroke="#9aa7b8" stroke-width="3"/><rect x="40" y="84" width="20" height="8" rx="2" fill="#4cf3ff"/>';
 default:return'<path d="M12 100 Q14 72 50 70 Q86 72 88 100Z" fill="#4cf3ff"/>'}}
function hairBack(id,c){return id==="h2"?`<path d="M26 44 Q22 80 34 84 L36 50Z M74 44 Q78 80 66 84 L64 50Z" fill="${c}"/>`:""}
function hairFront(id,c){switch(id){case"h1":return`<path d="M27 42 Q28 20 50 20 Q72 20 73 42 Q62 32 50 32 Q38 32 27 42Z" fill="${c}"/>`;
 case"h2":return`<path d="M26 44 Q26 18 50 18 Q74 18 74 44 Q64 30 50 30 Q36 30 26 44Z" fill="${c}"/>`;
 case"h3":return`<path d="M27 42 L30 22 L38 32 L44 16 L50 30 L58 14 L62 32 L70 22 L73 42 Q62 34 50 34 Q38 34 27 42Z" fill="${c}"/>`;
 case"h4":return[[32,28],[42,22],[54,21],[65,26],[72,36],[27,38]].map(p=>`<circle cx="${p[0]}" cy="${p[1]}" r="9" fill="${c}"/>`).join("");
 case"h5":return`<path d="M29 40 Q30 24 50 24 Q70 24 71 40 Q60 34 50 34 Q40 34 29 40Z" fill="${c}" opacity=".85"/>`;default:return""}}
function eyes(id){switch(id){case"e2":return'<path d="M37 46 Q41 41 45 46 M55 46 Q59 41 63 46" fill="none" stroke="#222" stroke-width="2.4" stroke-linecap="round"/>';
 case"e3":return'<rect x="35" y="43" width="12" height="7" rx="3" fill="#111"/><rect x="53" y="43" width="12" height="7" rx="3" fill="#111"/><rect x="37" y="44" width="4" height="2" fill="#fff" opacity=".6"/><rect x="55" y="44" width="4" height="2" fill="#fff" opacity=".6"/>';
 case"e4":return'<circle cx="41" cy="46" r="3.6" fill="#ff1744"><animate attributeName="r" values="3.2;4.4;3.2" dur="1.2s" repeatCount="indefinite"/></circle><circle cx="59" cy="46" r="3.6" fill="#ff1744"><animate attributeName="r" values="3.2;4.4;3.2" dur="1.2s" repeatCount="indefinite"/></circle><path d="M37 46 L6 40 M63 46 L94 40" stroke="#ff1744" stroke-width="1.4" opacity=".8"/>';
 default:return'<circle cx="41" cy="46" r="2.8" fill="#222"/><circle cx="59" cy="46" r="2.8" fill="#222"/>'}}
function glasses(id){switch(id){case"g1":return'<g fill="none" stroke="#222" stroke-width="1.8"><circle cx="41" cy="46" r="7"/><circle cx="59" cy="46" r="7"/><path d="M48 46 L52 46"/></g>';
 case"g2":return'<path d="M32 42 H68 V50 Q66 54 60 54 Q54 54 52 49 H48 Q46 54 40 54 Q34 54 32 50Z" fill="#111"/>';
 case"g3":return'<rect x="30" y="41" width="40" height="9" rx="4" fill="#4cf3ff" opacity=".85" style="filter:drop-shadow(0 0 3px #4cf3ff)"/>';default:return""}}
function hat(id){switch(id){case"t1":return'<path d="M27 32 Q50 6 73 32Z" fill="#d32f2f"/><rect x="24" y="30" width="34" height="5" rx="2" fill="#b71c1c"/>';
 case"t2":return'<path d="M30 30 L50 -2 L70 30Z" fill="#6a1b9a"/><rect x="24" y="28" width="52" height="5" rx="2" fill="#4a148c"/><circle cx="50" cy="14" r="2" fill="#ffd700"/>';
 case"t3":return'<path d="M26 46 Q26 14 50 14 Q74 14 74 46" fill="none" stroke="#333" stroke-width="4"/><rect x="21" y="40" width="9" height="16" rx="4" fill="#ff3dbb"/><rect x="70" y="40" width="9" height="16" rx="4" fill="#ff3dbb"/>';
 case"t4":return'<ellipse cx="50" cy="12" rx="17" ry="4.5" fill="none" stroke="#ffd700" stroke-width="3" style="filter:drop-shadow(0 0 3px #ffd700)"/>';
 case"t5":return'<path d="M28 30 L30 12 L40 22 L50 8 L60 22 L70 12 L72 30Z" fill="#ffd700" stroke="#b8860b" stroke-width="1.5"/><circle cx="50" cy="12" r="2" fill="#ff1744"/>';default:return""}}
function svg(c,size){c=c||{};size=size||96;const sk=SKIN[c.skin]||SKIN.s1,hc=c.hairColor||"#2b1b12";
 return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="${size}" height="${size}" style="border-radius:50%;display:block"><clipPath id="av-c"><circle cx="50" cy="50" r="50"/></clipPath><g clip-path="url(#av-c)">${bg(c.bg)}${hairBack(c.hair,hc)}${outfit(c.outfit)}<rect x="43" y="60" width="14" height="14" fill="${sk}"/><circle cx="50" cy="44" r="22" fill="${sk}"/><circle cx="28" cy="46" r="4" fill="${sk}"/><circle cx="72" cy="46" r="4" fill="${sk}"/>${eyes(c.eyes)}<path d="M43 56 Q50 62 57 56" fill="none" stroke="#7a3b2e" stroke-width="2" stroke-linecap="round"/>${glasses(c.glasses)}${hairFront(c.hair,hc)}${hat(c.hat)}</g></svg>`}
const BN={n1:"linear-gradient(135deg,#12213d,#05060a)",n2:"linear-gradient(90deg,#ff5e62,#ff9966,#ffd166)",n3:"repeating-linear-gradient(90deg,rgba(76,243,255,.35) 0 2px,transparent 2px 22px),repeating-linear-gradient(0deg,rgba(76,243,255,.25) 0 2px,transparent 2px 22px),#06121f",
 n4:"radial-gradient(circle at 20% 30%,#7c4dff 0,transparent 40%),radial-gradient(circle at 75% 60%,#ff3dbb 0,transparent 45%),#05060a",n5:"linear-gradient(120deg,#8a6d1d,#ffd700 25%,#fff3b0 50%,#ffd700 75%,#8a6d1d)"};
return{svg,banner:id=>BN[id]||BN.n1,SKIN}})();
