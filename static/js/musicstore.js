// Favorites + playlists, stored in THIS browser only (localStorage, per account name). Local files can't be saved
// (browsers don't keep file access between visits) so they only live in the current queue.
window.BChatStore=(function(){"use strict";
const u=(window.BCHAT&&BCHAT.username)||"guest",K=n=>`bchat_${n}_${u}`;
const load=(n,d)=>{try{return JSON.parse(localStorage.getItem(K(n)))||d}catch(e){return d}},save=(n,v)=>{try{localStorage.setItem(K(n),JSON.stringify(v))}catch(e){}};
const key=s=>s.kind+":"+(s.id||s.videoId||s.listId||s.url||s.title);
const strip=s=>({kind:s.kind,id:s.id,url:s.url,videoId:s.videoId,listId:s.listId,title:s.title,sub:s.sub,favicon:s.favicon,tags:s.tags});
return{key,strip,
 favs:()=>load("favs",[]),isFav:s=>load("favs",[]).some(f=>key(f)===key(s)),
 toggleFav(s){if(s.kind==="local")return null;const f=load("favs",[]),k=key(s),i=f.findIndex(x=>key(x)===k);if(i>=0)f.splice(i,1);else if(f.length<500)f.push(strip(s));save("favs",f);return i<0},
 playlists:()=>load("lists",{}),
 createPlaylist(n){n=(n||"").trim().slice(0,40);const l=load("lists",{});if(!n||l[n]||Object.keys(l).length>=50)return false;l[n]=[];save("lists",l);return true},
 deletePlaylist(n){const l=load("lists",{});delete l[n];save("lists",l)},
 addToPlaylist(n,s){if(s.kind==="local")return false;const l=load("lists",{});if(!l[n]||l[n].length>=200)return false;if(!l[n].some(x=>key(x)===key(s)))l[n].push(strip(s));save("lists",l);return true},
 removeFromPlaylist(n,i){const l=load("lists",{});if(l[n]){l[n].splice(i,1);save("lists",l)}}}})();
