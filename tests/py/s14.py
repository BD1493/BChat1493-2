import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
import io, zipfile, hashlib, json as J, re as RE
from modules import sb3 as S
users['alice']['created_at']=users['bob']['created_at']=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).isoformat()
def mk(proj=None,extra=None,name="project.json",big=0):
    svg=b'<svg version="1.1" width="2" height="2" viewBox="-1 -1 2 2" xmlns="http://www.w3.org/2000/svg"></svg>'; md5=hashlib.md5(svg).hexdigest()
    pj=proj if proj is not None else {"targets":[{"isStage":True,"name":"Stage","variables":{},"lists":{},"broadcasts":{},"blocks":{},"comments":{},"currentCostume":0,"costumes":[{"assetId":md5,"name":"b","md5ext":md5+".svg","dataFormat":"svg","rotationCenterX":0,"rotationCenterY":0}],"sounds":[],"volume":100,"layerOrder":0,"tempo":60,"videoTransparency":50,"videoState":"on","textToSpeechLanguage":None}],"monitors":[],"extensions":[],"meta":{"semver":"3.0.0","vm":"0.2.0","agent":""}}
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr(name,J.dumps(pj)); z.writestr(md5+".svg",svg)
        if big: z.writestr("big.bin",b"\0"*big)
        if extra: z.writestr(extra,b"x")
    return b.getvalue()
up=lambda cl,data,**form: cl.post('/api/devlab/sb3/package',data={"file":(io.BytesIO(data),"My Game.sb3"),**form},content_type="multipart/form-data")
st=al.get('/api/devlab/sb3/status').get_json(); ok("status: Node + packager installed -> available",st['available'] is True and st['turbo'] is False and st['export'] is False)
ok("login required; guests refused",up(anon,mk()).status_code==401 and up(gu,mk()).status_code==403)
ok("rejects: not a zip / no project.json / not Scratch 3 / unsafe path",up(al,b"hello world").status_code==400 and up(al,mk(name="other.json")).status_code==400 and up(al,mk(proj={"x":1})).status_code==400 and up(al,mk(extra="../evil.txt")).status_code==400)
r=up(al,mk(big=70*1024*1024)); ok("rejects zip bombs (70 MB unzipped)",r.status_code==400 and 'too big' in r.get_json()['error'])
ok("rejects files over 8 MB",up(al,b"PK\x03\x04"+b"0"*(9*1024*1024)).status_code==400)
r=up(al,mk(),title="Neon <Test> & Co",fps="60",turbo="1",accent="#12ab34",loadingText="Loading neon…"); h=r.data
ok("free user: a valid project becomes ONE html file (real TurboWarp packager)",r.status_code==200 and r.mimetype=="text/html" and len(h)>1_000_000 and b"<html" in h[:3000].lower() and r.headers['Content-Disposition'].startswith('attachment; filename="My_Game.html"'))
ok("free user: gated options are ignored and reported",set(r.headers['X-Locked-Options'].split(','))>={'fps','turbo','accent','title','loadingText'} and b'Neon &lt;Test&gt;' not in h and b'#12ab34' not in h)
users['alice']['app_unlocks']=['sb3_turbo']; r=up(al,mk(),title="Neon <Test> & Co",fps="60",turbo="1",accent="#12ab34",loadingText="Loading neon",stageWidth="640",stageHeight="360",cloudLocal="1")
ok("Turbo & Widescreen pass: accent + loading text apply; the title still needs the Exporter pass",r.status_code==200 and b'#12ab34' in r.data and b'Loading neon' in r.data and b'Neon &lt;Test&gt;' not in r.data and r.headers['X-Locked-Options']=='title')
users['alice']['app_unlocks']=['sb3_turbo','sb3_export']; png=b"\x89PNG\r\n\x1a\n"+b"\0"*200
r=al.post('/api/devlab/sb3/package',data={"file":(io.BytesIO(mk()),"g.sb3"),"icon":(io.BytesIO(png),"i.png"),"title":"Neon <Test> & Co","pointerLock":"1","fullscreenButton":"1","autoplay":"1"},content_type="multipart/form-data")
exp=RE.sub(r"[^A-Za-z0-9._-]","_","Neon <Test> & Co")
ok("Exporter pass: title (HTML-escaped), pointer lock, fullscreen, autoplay and icon all accepted",r.status_code==200 and b'Neon &lt;Test&gt; &amp; Co' in r.data and r.headers['X-Locked-Options']=="" and r.headers['Content-Disposition']==f'attachment; filename="{exp}.html"')
ok("the packaged page is standalone (no external script/CDN needed)",b'<script src="http' not in r.data and b'cdn.jsdelivr' not in r.data)
ok("nothing is kept on the server (temp folders cleaned)",not [d for d in os.listdir(__import__('tempfile').gettempdir()) if d.startswith('sb3_')])
ok("packaging counts toward DevLab trophies/quests",users['alice']['counts'].get('ran_code',0)>=3)
o,l=S.build_options({"fps":"999","stageWidth":"99999","stageHeight":"1","accent":"red","loadingText":"a\nb<","title":"x\ny"},{"sb3_turbo","sb3_export"}); ok("option whitelist: clamps numbers, rejects bad colours, strips newlines/angle brackets",o["fps"]==60 and o["stageWidth"]==1920 and o["stageHeight"]==90 and "accent" not in o and o["loadingText"]=="a b " and o["title"]=="x y" and l==[])
n=0
for i in range(10): n+=up(bo,mk()).status_code==429
ok("rate limit: 8 packages an hour per user",n>=2)
orig=S.available; S.available=lambda:(False,"Node.js isn't installed on this server."); r=up(al,mk()); S.available=orig; ok("no Node on the server -> clear 503 message (site keeps working)",r.status_code==503 and 'Node' in r.get_json()['error'])
ok("catalogue has the six new Creator/DevLab unlocks at the requested prices",{i['id']:i['price'] for i in anon.get('/api/apps/catalog').get_json()['items'] if i['id'] in ('video_pro','wb_pro','poster_pro','voxel_pro','sb3_turbo','sb3_export')}=={'video_pro':75,'wb_pro':20,'poster_pro':30,'voxel_pro':40,'sb3_turbo':35,'sb3_export':50})
boss.post('/api/admin/give-coins',json={"username":"bob","amount":500})
sa=app.socketio.test_client(app.app,flask_test_client=bo); sa.get_received(); sa.emit('collab_start',{"kind":"board","text":"{}"}); st_=[e['args'][0] for e in sa.get_received() if e['name']=='collab_started']; ok("collab: a 'board' (whiteboard) session starts — host pays the fee",bool(st_) and st_[0]['kind']=='board')
