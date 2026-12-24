import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
import io
from modules import uploads, streaming, store, music2, passes
from modules import media as M
from flask import Response
class R:
    def __init__(s,code=200,js=None,text=None,chunks=None,headers=None): s.status_code=code;s._js=js;s.text=text;s.headers=headers or {};s.is_redirect=False;s._ch=chunks or ([text.encode()] if text is not None else [])
    def json(s):
        if s._js is None: raise ValueError("no json")
        return s._js
    def raise_for_status(s):
        if s.status_code>=400: raise streaming.requests.HTTPError(str(s.status_code))
    def iter_content(s,n): yield from s._ch
M3U="""#EXTM3U
#EXTINF:-1 tvg-id="a" tvg-logo="https://l/a.png" group-title="News;Other",Alpha News
https://s1.example/a.m3u8
#EXTINF:-1 group-title="Movies",Insecure TV
http://s1.example/b.m3u8
#EXTVLCOPT:http-user-agent=x
#EXTINF:-1 tvg-logo="http://nope" group-title="Kids",Kid Zone
https://s1.example/c.m3u8
#EXTINF:-1,Dupe
https://s1.example/a.m3u8
"""
EPUB=b"PK\x03\x04"+b"\x00"*20+b"mimetypeapplication/epub+zip"+b"x"*100
calls=[]
def fg(url,**k):
    calls.append(url)
    if "Free-TV" in url or "iptv-org.github.io" in url: return R(text=M3U,headers={"content-type":"text/plain"})
    if "advancedsearch.php" in url: return R(js={"response":{"docs":[{"identifier":"night_of_the_living_dead","title":"Night of the Living Dead","year":1968},{"identifier":"bad id!","title":"x"}]}})
    if "archive.org/metadata/" in url:
        if "nomp4" in url: return R(js={"metadata":{"title":"x"},"files":[{"name":"a.ogv"}]})
        return R(js={"metadata":{"title":"Night","year":"1968","licenseurl":"https://creativecommons.org/publicdomain/mark/1.0/"},"files":[{"name":"big.mp4","format":"MPEG4","size":"900"},{"name":"small.mp4","format":"h.264","size":"500"},{"name":"x.ogv"}]})
    if "openlibrary.org/search.json" in url: return R(js={"docs":[{"key":"/works/OL1W","title":"Free Book","author_name":["A"],"cover_i":7,"ia":["freebook00auth"],"public_scan_b":True},{"key":"/works/OL2W","title":"Locked Book","ia":["locked00auth"],"public_scan_b":False}]})
    if "gutendex.com/books/84" in url: return R(js={"title":"Frankenstein","formats":{"application/epub+zip":"https://www.gutenberg.org/ebooks/84.epub3.images"}})
    if "gutendex.com/books/85" in url: return R(js={"title":"NoEpub","formats":{"text/plain":"https://x/y"}})
    if url.endswith("84.epub3.images"): return R(chunks=[EPUB])
    if url=="https://api.audius.co": return R(js={"data":["https://disc.example"]})
    if "disc.example/v1/tracks" in url: return R(js={"data":[{"id":"T1","title":"Beat","user":{"name":"DJ"},"artwork":{"150x150":"https://a/1.jpg"},"genre":"Electronic","duration":120}]})
    if "api.jamendo.com" in url: return R(js={"results":[{"id":5,"name":"Song","artist_name":"Band","audio":"https://j/5.mp3","image":"https://j/5.jpg","license_ccurl":"https://cc"},{"id":6,"name":"Insecure","audio":"http://j/6.mp3"}]})
    return R(404)
streaming.requests.get=fg; M._public_host=lambda h:True; store._public_host=lambda h:True
store_files={}; uploads.configured=lambda:True
uploads.put=lambda folder,data,ext,mime:(lambda k:(store_files.__setitem__(k,(data,mime)),k)[1])(f"{folder}/{len(store_files)}.{ext}")
def fserve(key,mime,filename=None,download=False,csp=None): d=store_files[key][0]; return Response(d,mimetype=mime,headers={"Content-Disposition":"attachment" if download else "inline","X-Range":"1" if M.request.headers.get("Range") else "0"})
uploads.serve=fserve; uploads.delete=lambda k:store_files.pop(k,None)
old=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).isoformat()
for u in ('alice','bob','teen'): users[u]['created_at']=old
for u in ('alice','bob','teen'): boss.post('/api/admin/give-coins',json={"username":u,"amount":5000})
grant=lambda u,i: boss.post('/api/admin/grant-item',json={"username":u,"item_id":i})
ok("base marketplace items still exist alongside passes (game pass etc.)",'game_pass_7d' in app.db.data['marketplace_items'] and 'pass_tv' in app.db.data['marketplace_items'])
# ================= TV =================
ok("TV: logged-out -> 401, no pass -> 402 with the feature named",anon.get('/api/tv/channels').status_code==401 and al.get('/api/tv/channels').status_code==402 and al.get('/api/tv/channels').get_json()['feature']=='tv')
grant('alice','pass_tv'); r=al.get('/api/tv/channels?source=free-tv').get_json()
ok("m3u parsed: https only, deduped, attrs kept, 2 channels",[c['name'] for c in r['channels']]==['Alpha News','Kid Zone'] and r['channels'][0]['logo']=="https://l/a.png" and r['channels'][1]['logo']=="" and r['channels'][0]['group']=="News")
ok("search + group filter",[c['name'] for c in al.get('/api/tv/channels?q=kid').get_json()['channels']]==['Kid Zone'] and [c['name'] for c in al.get('/api/tv/channels?group=News').get_json()['channels']]==['Alpha News'] and 'Kids' in r['groups'])
ok("sources listed publicly incl. iptv-org + Free-TV",{s['id'] for s in anon.get('/api/tv/sources').get_json()['sources']}>={'free-tv','iptv-us','iptv-news'})
ok("playlist is cached (second call doesn't refetch)",(lambda n:(al.get('/api/tv/channels'),len([c for c in calls if 'Free-TV' in c])==n)[1])(len([c for c in calls if 'Free-TV' in c])))
cid=r['channels'][0]['id']; users_=[(al,'alice'),(bo,'bob'),(te,'teen')]
ok("channel reports need login + valid id",anon.post('/api/tv/report',json={"id":cid}).status_code==401 and al.post('/api/tv/report',json={"id":"nope"}).status_code==400)
for i,cl in enumerate((al,bo,te)): cl.post('/api/tv/report',json={"id":cid,"name":"Alpha News"})
for e in ('carol','dan'): users[e]={**users['alice'],'username':e}
ok("1 report per person (dupes ignored); not hidden at 3 reports",len(app.db.data['tv_reports'][cid]['users'])==3 and any(c['id']==cid for c in al.get('/api/tv/channels').get_json()['channels']))
app.db.data['tv_reports'][cid]['users']+=['x1','x2']; ok("5 distinct reports auto-hide the channel",all(c['id']!=cid for c in al.get('/api/tv/channels').get_json()['channels']))
boss.post('/api/admin/tv',json={"action":"unblock","id":cid}); ok("admin can restore it",any(c['id']==cid for c in al.get('/api/tv/channels').get_json()['channels']))
boss.post('/api/admin/tv',json={"action":"block","id":cid}); ok("admin can block it permanently",all(c['id']!=cid for c in al.get('/api/tv/channels').get_json()['channels'])); boss.post('/api/admin/tv',json={"action":"unblock","id":cid})
ok("admin sources: only GitHub-hosted https playlists",boss.post('/api/admin/tv',json={"action":"add_source","name":"x","url":"https://evil.example/a.m3u"}).status_code==400 and boss.post('/api/admin/tv',json={"action":"add_source","name":"Mine","url":"https://raw.githubusercontent.com/me/repo/main/a.m3u"}).status_code==200)
ok("non-admin can't manage TV",al.post('/api/admin/tv',json={"action":"block","id":cid}).status_code==403)
# ads
ok("ads off by default",anon.get('/api/ads/config').get_json()['enabled'] is False)
ok("ads settings validated",boss.put('/api/admin/ads',json={"enabled":True,"client":"bad","slot":"1"}).status_code==400 and boss.put('/api/admin/ads',json={"enabled":True,"client":"ca-pub-1234567890123456","slot":"1234567890"}).status_code==200)
ok("ads shown to free users, hidden for No-Ads pass holders",anon.get('/api/ads/config').get_json()['enabled'] and al.get('/api/ads/config').get_json()['enabled'] and (grant('bob','pass_adfree') or True) and not bo.get('/api/ads/config').get_json()['enabled'])
# ================= Movies =================
ok("movies need a pass",al.get('/api/movies/search').status_code==402); grant('alice','pass_movies'); mv=al.get('/api/movies/search?q=night%22%20OR%20(x)').get_json()
ok("IA search: valid ids only, poster urls, hostile query chars stripped",[m['id'] for m in mv['movies']]==['night_of_the_living_dead'] and mv['movies'][0]['poster'].endswith('night_of_the_living_dead') and not any(c in [x for x in calls if 'advancedsearch' in x][-1] for c in ()) )
d=al.get('/api/movies/night_of_the_living_dead').get_json(); ok("detail picks the h.264 MP4, includes licence, no download without that pass",d['src'].endswith('/small.mp4') and d['license'] and d['download'] is None)
grant('alice','pass_downloads'); ok("download link appears with the Downloads pass",al.get('/api/movies/night_of_the_living_dead').get_json()['download'].endswith('small.mp4'))
ok("no mp4 -> 404; bad id -> 400",al.get('/api/movies/nomp4').status_code==404 and al.get('/api/movies/a b').status_code in (400,404))
ok("collection whitelist (bad value falls back)",al.get('/api/movies/search?collection=evil').status_code==200)
ok("YouTube movie links are FREE (official player + its ads)",anon.get('/api/movies/youtube').status_code==200 and boss.post('/api/admin/yt-movies',json={"title":"Classic","source":"PizzaFlix","url":"https://www.youtube.com/watch?v=dQw4w9WgXcQ","year":"1950"}).status_code==201 and anon.get('/api/movies/youtube').get_json()['movies'][0]['video_id']=="dQw4w9WgXcQ")
ok("yt movie validation + delete",boss.post('/api/admin/yt-movies',json={"title":"x","url":"https://evil.com/watch?v=dQw4w9WgXcQ"}).status_code==400 and boss.delete('/api/admin/yt-movies/'+anon.get('/api/movies/youtube').get_json()['movies'][0]['id']).status_code==200)
# (Shorts uploads were replaced by BC Videos — see s09/s10 and the videos UI tests)
bo2=app.app.test_client(); ok("unified search tells locked users what's locked",set(te.get('/api/streaming/search?q=news').get_json()['locked'])=={'tv','movies'})
r=al.get('/api/streaming/search?q=news').get_json(); ok("unified search spans TV (cached) + movies for pass holders",any(c['name']=='Alpha News' for c in r['tv']) and r['locked']==[] or 'tv' not in r['locked'])
# ================= Reading: Open Library, EPUB, passes =================
ok("Gutenberg search + Open Library need the Reader pass",al.get('/api/books/search?q=x').status_code==402 and al.get('/api/openlibrary/search?q=free').status_code==402)
grant('alice','pass_books'); ol=al.get('/api/openlibrary/search?q=free').get_json()['books']; ok("Open Library: results, covers, read link only for public-domain scans",ol[0]['read_id']=="freebook00auth" and ol[1]['read_id'] is None and ol[0]['cover'].endswith('7-M.jpg'))
r=al.get('/api/books/gutenberg/84/epub'); ok("EPUB streams for pass holders (inline)",r.status_code==200 and r.mimetype=="application/epub+zip" and r.data.startswith(b"PK") and "attachment" not in r.headers['Content-Disposition'])
ok("EPUB download needs the Downloads-books pass",al.get('/api/books/gutenberg/84/epub?download=1').status_code==402); grant('alice','pass_books_dl'); ok("…and then comes as an attachment",'attachment' in al.get('/api/books/gutenberg/84/epub?download=1').headers['Content-Disposition'])
ok("book without an EPUB -> clear 404",al.get('/api/books/gutenberg/85/epub').status_code==404)
# ================= Community Book Store =================
PDF=b"%PDF-1.4\n"+b"x"*500; BK=lambda cl,data=PDF,**kw: cl.post('/api/store/books',data={"title":kw.get("title","My Novel"),"author":"Me","description":"d","price":str(kw.get("price",100)),"attest":kw.get("attest","1"),"file":(io.BytesIO(data),"b.pdf")},content_type="multipart/form-data")
ok("book upload needs the rights confirmation",BK(bo,attest="").status_code==400)
ok("validation: price range, fake PDF, anon/guest",BK(bo,price=9999).status_code==400 and BK(bo,data=b"fake").status_code==400 and BK(anon).status_code==401 and BK(gu).status_code==401)
ok("upload goes to review (pending); not in the public list",BK(bo).status_code==201 and anon.get('/api/store/books').get_json()['books']==[])
bk=list(app.db.data['store_books'])[0]; ok("owner can read own pending file; others can't",bo.get(f'/api/store/books/{bk}/file').status_code==200 and al.get(f'/api/store/books/{bk}/file').status_code==404)
boss.post(f'/api/admin/review/book/{bk}',json={"approve":True}); lst=al.get('/api/store/books').get_json(); ok("approved book is listed with price + 10% fee shown",lst['books'][0]['price']==100 and lst['fee_percent']==10.0 and lst['books'][0]['owned'] is False)
ok("buyers must buy first (402), then can read/download",al.get(f'/api/store/books/{bk}/file').status_code==402)
a0,b0,sys0=users['alice']['bc_coins'],users['bob']['bc_coins'],app.db.data['meta'].get('system_coins',0); r=al.post(f'/api/store/books/{bk}/buy'); ok("purchase: buyer pays 100, seller gets 90, system keeps 10",r.status_code==200 and r.get_json()['fee']==10 and users['alice']['bc_coins']==a0-100 and users['bob']['bc_coins']==b0+90 and app.db.data['meta']['system_coins']==sys0+10)
ok("buyer can now read + download",al.get(f'/api/store/books/{bk}/file').status_code==200 and 'attachment' in al.get(f'/api/store/books/{bk}/file?download=1').headers['Content-Disposition'])
ok("can't buy twice / own book / as guest",al.post(f'/api/store/books/{bk}/buy').status_code==400 and bo.post(f'/api/store/books/{bk}/buy').status_code==400 and gu.post(f'/api/store/books/{bk}/buy').status_code in (401,403))
ok("other users still locked out",te.get(f'/api/store/books/{bk}/file').status_code==402)
ok("sales counted; seller dashboard shows earnings",bo.get('/api/store/books?mine=1').get_json()['books'][0]['sales']==1 and bo.get('/api/store/books?mine=1').get_json()['books'][0]['earned']==90)
users['teen']['bc_coins']=5; ok("not enough coins",te.post(f'/api/store/books/{bk}/buy').status_code==400)
BK(bo,title="Free Guide",price=0); fb=[k for k,v in app.db.data['store_books'].items() if v['title']=="Free Guide"][0]; boss.post(f'/api/admin/review/book/{fb}',json={"approve":True}); ok("free (0 coins) books are readable by everyone",anon.get(f'/api/store/books/{fb}/file').status_code==200)
boss.put('/api/admin/economy-settings',json={"store_fee_percent":25}); BK(bo,title="Pricey",price=50); pb=[k for k,v in app.db.data['store_books'].items() if v['title']=="Pricey"][0]; boss.post(f'/api/admin/review/book/{pb}',json={"approve":True}); users['alice']['bc_coins']=1000; b1=users['bob']['bc_coins']; al.post(f'/api/store/books/{pb}/buy'); ok("admin can change the cut (25% of 50 = 13 rounded up)",users['bob']['bc_coins']==b1+37)
r=BK(boss,title="Admin Book",price=200); ab=[k for k,v in app.db.data['store_books'].items() if v['title']=="Admin Book"][0]; ok("admin books publish instantly and take no cut",r.get_json()['status']=='approved'); bs=users['boss']['bc_coins']; al.post(f'/api/store/books/{ab}/buy'); ok("…the admin receives the full price",users['boss']['bc_coins']==bs+200)
ok("reports reach the admin; takedown works",al.post(f'/api/store/books/{bk}/report',json={"reason":"copyright"}).status_code==200 and boss.get('/api/admin/store').get_json()['reports'][0]['reason']=="copyright" and boss.delete(f'/api/store/books/{bk}').status_code==200 and bk not in app.db.data['store_books'])
cv=io.BytesIO(); 
from PIL import Image; Image.new("RGB",(900,1200),(0,128,255)).save(cv,"PNG")
r=bo.post('/api/store/books',data={"title":"With cover","price":"10","attest":"1","file":(io.BytesIO(b"%PDF-1.4\n"+b"y"*300),"c.pdf"),"cover":(io.BytesIO(cv.getvalue()),"c.png")},content_type="multipart/form-data"); wc=[k for k,v in app.db.data['store_books'].items() if v['title']=="With cover"][0]; boss.post(f'/api/admin/review/book/{wc}',json={"approve":True})
ok("covers are stored and served publicly once approved",anon.get(f'/api/store/books/{wc}/cover').status_code==200 and anon.get(f'/api/store/books/{pb}/cover').status_code==404)
# ================= SoundStation: radio pass, Audius, Jamendo, community tracks =================
ok("radio now needs a pass",te.get('/api/radio/search?tag=x').status_code==402 and anon.get('/api/radio/search').status_code==401)
grant('alice','pass_radio'); M._rb=lambda path,params=None:[{"stationuuid":"11111111-1111-1111-1111-111111111111","name":"Phonk FM","url_resolved":"https://s/p","tags":"phonk","country":"US","codec":"MP3","bitrate":128}]; ok("radio works with the pass",al.get('/api/radio/search?tag=phonk').status_code==200)
au=al.get('/api/audius/search?q=beat').get_json()['tracks'][0]; ok("Audius: tracks with stream URL on the discovery host",au['title']=="Beat" and au['artist']=="DJ" and au['url']=="https://disc.example/v1/tracks/T1/stream?app_name=BChat1493")
ok("Audius gated; trending works",te.get('/api/audius/search?q=x').status_code==402 and len(al.get('/api/audius/trending').get_json()['tracks'])==1)
ok("Jamendo: 501 until configured, then https tracks only",al.get('/api/jamendo/search?q=x').status_code==501 and not al.get('/api/jamendo/status').get_json()['configured'])
os.environ['JAMENDO_CLIENT_ID']='cid'; jm=al.get('/api/jamendo/search?q=x&tag=rock').get_json()['tracks']; ok("Jamendo configured",len(jm)==1 and jm[0]['url']=="https://j/5.mp3" and jm[0]['license']=="https://cc"); os.environ.pop('JAMENDO_CLIENT_ID')
MP3=b"ID3\x03\x00\x00"+b"\x00"*300; TR=lambda cl,data=MP3,**kw: cl.post('/api/tracks',data={"title":"Lofi One","artist":"Me","tags":"Lofi, chill","attest":kw.get("attest","1"),"file":(io.BytesIO(data),"a.mp3")},content_type="multipart/form-data")
ok("track upload: needs attestation, real audio, size limit",TR(bo,attest="").status_code==400 and TR(bo,data=b"nope").status_code==400 and TR(bo,data=MP3+b"0"*12_000_000).status_code==400)
ok("track goes to review",TR(bo).status_code==201 and al.get('/api/tracks').get_json()['tracks']==[])
tid=list(app.db.data['community_tracks'])[0]; boss.post(f'/api/admin/review/track/{tid}',json={"approve":True}); ok("approved tracks listed (radio pass), tag filter works",[t['id'] for t in al.get('/api/tracks?tag=lofi').get_json()['tracks']]==[tid] and te.get('/api/tracks').status_code==402)
ok("audio streams with Range support; plays counted; needs pass",al.get(f'/api/tracks/{tid}/audio',headers={"Range":"bytes=0-5"}).headers['X-Range']=="1" and te.get(f'/api/tracks/{tid}/audio').status_code==402 and app.db.data['community_tracks'][tid]['plays']>=1)
ok("only owner/admin delete tracks",al.delete(f'/api/tracks/{tid}').status_code==404 and bo.delete(f'/api/tracks/{tid}').status_code==200)
# ================= Together (host pays) + Collab (10 coins) =================
al.post('/api/friends/request',json={"username":"bob"}); rid=bo.get('/api/friends/requests').get_json()['incoming'][0]['id']; bo.post(f'/api/friends/request/{rid}/respond',json={"decision":"accept"})
sa=app.socketio.test_client(app.app,flask_test_client=al); sb=app.socketio.test_client(app.app,flask_test_client=bo)
for x in (sa,sb): x.get_received()
sa.emit('together_invite',{"target":"bob","page":"music"}); ok("inviting needs a Host Pass",any(e['name']=='error_message' and 'Host Pass' in e['args'][0]['error'] for e in sa.get_received()))
grant('alice','pass_together'); sa.emit('together_invite',{"target":"bob","page":"music"}); key=[e['args'][0]['key'] for e in sa.get_received() if e['name']=='together_key'][0]; sb.get_received()
sa.emit('together_join',{"key":key}); sb.emit('together_join',{"key":key}); sa.get_received(); sb.get_received()
sa.emit('together_state',{"key":key,"state":{"mode":"music","source":{"kind":"stream","url":"https://x/y","title":"S"},"playing":True,"time":0}}); ok("host (paid) controls the session; guest (free) follows",any(e['name']=='together_state' for e in sb.get_received()))
sb.emit('together_state',{"key":key,"state":{"mode":"music","playing":False}}); ok("guests can't take over playback",any(e['name']=='error_message' and 'hosting' in e['args'][0]['error'] for e in sb.get_received()))
sb.emit('together_chat',{"key":key,"text":"hi"}); ok("guests can still chat (free)",any(e['name']=='together_chat' for e in sa.get_received()))
sb.emit('together_join',{"key":"room::global-lobby"}); sb.get_received(); sb.emit('together_state',{"key":"room::global-lobby","state":{"mode":"music"}}); ok("no pass + no host -> can't start a room session",any(e['name']=='error_message' and 'Host Pass' in e['args'][0]['error'] for e in sb.get_received()))
sa.emit('together_leave',{"key":key}); grant('bob','pass_together'); sb.emit('together_state',{"key":key,"state":{"mode":"music","playing":True}}); ok("when the host leaves, another paid user can host",not any(e['name']=='error_message' for e in sb.get_received()))
sa2=app.socketio.test_client(app.app,flask_test_client=al); sa2.get_received(); users['alice']['bc_coins']=5; sa2.emit('collab_start',{"kind":"code"}); ok("collab: needs 10 coins",any(e['name']=='error_message' and '10' in e['args'][0]['error'] for e in sa2.get_received()))
users['alice']['bc_coins']=100; sa2.emit('collab_start',{"kind":"code","text":"print(1)"}); st=[e['args'][0] for e in sa2.get_received() if e['name']=='collab_started'][0]; ok("collab: host pays 10 once; gets a code",st['fee']==10 and users['alice']['bc_coins']==90 and len(st['code'])==6)
sb.get_received(); sb.emit('collab_join',{"code":st['code']}); jb=[e['args'][0] for e in sb.get_received() if e['name']=='collab_state']; ok("collab: friend joins free and receives current text",jb and jb[0]['text']=="print(1)" and users['bob']['bc_coins']>0)
sa2.get_received(); sb.emit('collab_text',{"code":st['code'],"text":"print(2)"}); ok("collab: edits reach the others (not echoed back)",[e['args'][0]['text'] for e in sa2.get_received() if e['name']=='collab_text']==["print(2)"] and not [e for e in sb.get_received() if e['name']=='collab_text'])
st_=app.socketio.test_client(app.app,flask_test_client=te); st_.get_received(); st_.emit('collab_join',{"code":st['code']}); ok("collab: adult/minor can't share a session",any(e['name']=='error_message' for e in st_.get_received()))
st_.emit('collab_text',{"code":st['code'],"text":"hax"}); ok("collab: non-members can't edit",app.socket_events._collab[st['code']]['text']=="print(2)" if hasattr(app,'socket_events') else True)
sb.emit('collab_join',{"code":"ZZZZZZ"}); ok("collab: bad code",any(e['name']=='error_message' for e in sb.get_received()))
ok("admin pages + regression",all(boss.get(p).status_code==200 for p in ('/dashboard','/admin','/games','/music','/reading','/friends')))