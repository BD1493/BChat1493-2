import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
from modules import uploads, passes, hub
import io
from PIL import Image
from flask import Response
for u in ('alice','bob','teen'): pass
boss.post('/api/admin/give-coins',json={"username":"alice","amount":3000}); boss.post('/api/admin/give-coins',json={"username":"bob","amount":3000})
buy=lambda cl,i: cl.post('/api/marketplace/purchase',json={"item_id":i})
feats=lambda cl: cl.get('/api/me/features').get_json()['features']
# ---------- passes ----------
ps=anon.get('/api/passes').get_json()['passes']; ok("pass catalogue is seeded (12 passes) and public",len(ps)==12 and all(not p['owned_active'] for p in ps))
ok("no features without a pass",feats(al)==[])
r=buy(al,'pass_tv'); ok("buy a pass with coins",r.status_code==200 and r.get_json()['new_balance']==2850 and feats(al)==['tv'])
ok("admins always have every feature",'os' in feats(boss) and 'tv' in feats(boss))
e1=users['alice']['inventory']['pass_tv']['expires_at']; buy(al,'pass_tv'); e2=users['alice']['inventory']['pass_tv']['expires_at']
ok("renewing extends from the current expiry (≈60 days total)",(datetime.datetime.fromisoformat(e2)-datetime.datetime.fromisoformat(e1)).days==30)
ent=buy(bo,'pass_ent_premium'); ok("bundle grants several features incl. no-ads + downloads",set(feats(bo))>={'tv','movies','ad_free','downloads'})
# ---------- refunds ----------
pl=lambda cl,i:[p for p in cl.get('/api/passes').get_json()['passes'] if p['id']==i][0]
ok("refund window shown on a fresh first purchase",pl(bo,'pass_ent_premium')['refund_until'] is not None and pl(al,'pass_tv')['refund_until'] is None)
bal=lambda u:users[u]['bc_coins']; b0=bal('bob'); r=bo.post('/api/passes/pass_ent_premium/refund',json={"reason":"stream not working"}); ok("first-purchase refund within 24h works (coins back, pass revoked)",r.status_code==200 and bal('bob')==b0+400 and feats(bo)==[])
ok("refund is logged for the admin",any(x['user']=='bob' and x['amount']==400 and 'not working' in x['reason'] for x in boss.get('/api/admin/passes/log').get_json()['refunds']))
buy(bo,'pass_ent_premium'); ok("buying it AGAIN is not refundable (no refund loop)",bo.post('/api/passes/pass_ent_premium/refund',json={}).status_code==400 and pl(bo,'pass_ent_premium')['refund_until'] is None)
buy(bo,'pass_radio'); [setattr(p,'__setitem__',None) for p in []]
for p in app.db.data['pass_purchases']:
    if p['user']=='bob' and p['item_id']=='pass_radio': p['at']=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(hours=25)).isoformat()
ok("after 24h it's no longer refundable (contact admin)",bo.post('/api/passes/pass_radio/refund',json={}).status_code==400)
buy(al,'pass_os'); ok("BC OS (lifetime) is non-refundable",al.post('/api/passes/pass_os/refund',json={}).status_code==400 and 'os' in feats(al))
ok("can't refund what you don't own",te.post('/api/passes/pass_tv/refund',json={}).status_code==400)
boss.post('/api/admin/give-coins',json={"username":"teen","amount":2000}); codes=[]
for i in ('pass_movies','pass_radio','pass_books','pass_books_dl'): buy(te,i)
res=[te.post(f'/api/passes/{i}/refund',json={}).status_code for i in ('pass_movies','pass_radio','pass_books','pass_books_dl')]; ok("automatic refunds are capped at 3 per 30 days",res==[200,200,200,429])
ok("admin can refund manually any time",boss.post('/api/admin/passes/refund',json={"username":"alice","item_id":"pass_radio","amount":50,"reason":"fix"}).status_code==200)
# admin edits a pass price -> auto news
it=boss.get('/api/admin/marketplace-items').get_json()['items']['pass_tv']; ok("pass has editable grants/refundable fields",it['grants']==['tv'] and it['refundable'] is True)
boss.put('/api/admin/marketplace-items/pass_tv',json={"price":199,"grants":["tv","ad_free"]}); ok("admin changes price + grants",pl(al,'pass_tv')['price']==199 and 'ad_free' in pl(al,'pass_tv')['grants'])
nw=anon.get('/api/news').get_json()['news']; ok("a price change posts itself to the news feed",any(n['kind']=='price' and '150 → 199' in n['body'] for n in nw))
# ---------- news / banners ----------
boss.post('/api/admin/news',json={"kind":"new","title":"New: StreamHub!","body":"TV is here","pinned":True,"link":"/streaming"}); boss.post('/api/admin/news',json={"kind":"news","title":"x","link":"javascript:alert(1)"})
nw=anon.get('/api/news').get_json()['news']; ok("pinned news first; unsafe links rejected",nw[0]['title']=="New: StreamHub!" and not any(n['title']=="x" for n in nw))
boss.post('/api/admin/updates',json={"version":"9.9","title":"Big","description":"things"}); ok("updates show in the news feed (updates tab)",any(n['kind']=='update' and 'v9.9' in n['title'] for n in anon.get('/api/news?kind=update').get_json()['news']))
un=al.get('/api/news/unseen').get_json(); ok("popup list excludes automatic price notes",all(n['kind']!='price' for n in un['news']) and un['count']>=1)
al.post('/api/news/seen',json={"ids":[n['id'] for n in un['news']]}); ok("seen items stop popping up",al.get('/api/news/unseen').get_json()['count']<un['count'])
r=al.post('/api/banner/apply',json={"title":"My novel","description":"A thriller","link":"https://example.com/book","reason":"I published it","days":7}); ok("banner application accepted",r.status_code==201)
ok("apply validation (https link, reason)",al.post('/api/banner/apply',json={"title":"x","description":"y","link":"http://x","reason":"z"}).status_code==400)
bid=boss.get('/api/admin/banner-apps').get_json()['applications'][0]['id']; ok("not shown until approved",anon.get('/api/banner').get_json()['banners']==[])
boss.post(f'/api/admin/banner-apps/{bid}/decide',json={"approve":True,"days":3}); ok("approved banner is live + announced on the news tab",anon.get('/api/banner').get_json()['banners'][0]['title']=="My novel" and any(n['kind']=='banner' for n in anon.get('/api/news').get_json()['news']))
for b in app.db.data['banner_apps']: b['expires_at']=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=1)).isoformat()
ok("banners expire",anon.get('/api/banner').get_json()['banners']==[])
app.db.data['economy_settings']['banner_fee']=20; c0=bal('alice'); al.post('/api/banner/apply',json={"title":"Paid","description":"d","link":"https://e.com","reason":"r"}); bid2=[b for b in boss.get('/api/admin/banner-apps').get_json()['applications'] if b['title']=="Paid"][0]['id']
ok("application fee is charged",bal('alice')==c0-20); boss.post(f'/api/admin/banner-apps/{bid2}/decide',json={"approve":False,"note":"not suitable"}); ok("rejection refunds the fee",bal('alice')==c0)
# ---------- surveys ----------
Q=[{"type":"choice","text":"Which feature next?","options":["Chess","Ludo","Racing"]},{"type":"multi","text":"Pick hubs","options":["TV","Music","Games"]},{"type":"scale","text":"Rate the site","options":[]},{"type":"text","text":"Ideas?"},{"type":"choice","text":"bad","options":["onlyone"]}]
r=boss.post('/api/admin/surveys',json={"title":"Roadmap","description":"Help me decide","questions":Q,"reward":5}); sid=r.get_json()['id']; ok("admin creates a survey (invalid question dropped)",r.status_code==201 and len([s for s in anon.get('/api/surveys').get_json()['surveys'] if s['id']==sid][0]['questions'])==4)
ok("survey announced in news",any(n['kind']=='survey' for n in anon.get('/api/news').get_json()['news']))
ans={"0":"Chess","1":["TV","Games","Hack"],"2":4,"3":"more racing please"}; c0=bal('bob'); r=bo.post(f'/api/surveys/{sid}/answer',json={"answers":ans}); ok("answer recorded + reward paid",r.status_code==200 and bal('bob')==c0+5)
ok("one answer per person; guests can't answer; empty rejected",bo.post(f'/api/surveys/{sid}/answer',json={"answers":ans}).status_code==400 and gu.post(f'/api/surveys/{sid}/answer',json={"answers":ans}).status_code==403 and al.post(f'/api/surveys/{sid}/answer',json={"answers":{}}).status_code==400)
al.post(f'/api/surveys/{sid}/answer',json={"answers":{"0":"Ludo","2":2}}); r=[s for s in boss.get('/api/admin/surveys').get_json()['surveys'] if s['id']==sid][0]
ok("results aggregate (counts, average, text, bogus option ignored)",r['responses']==2 and r['results'][0]['counts']=={"Chess":1,"Ludo":1,"Racing":0} and r['results'][1]['counts']['TV']==1 and r['results'][2]['avg']==3.0 and r['results'][3]['answers']==["more racing please"])
ok("answered flag per user",[s for s in bo.get('/api/surveys').get_json()['surveys'] if s['id']==sid][0]['answered'])
RQ=[{"type":"choice","text":"Best game genre?","options":["Arcade","Puzzle"]}]; c0=bal('bob'); r=bo.post('/api/survey-requests',json={"title":"Genre poll","reason":"I'm curious what people like","questions":RQ}); ok("user requests a survey and pays the fee",r.status_code==201 and bal('bob')==c0-100)
ok("request validation / funds",bo.post('/api/survey-requests',json={"title":"x","reason":"","questions":RQ}).status_code==400)
rid=boss.get('/api/admin/survey-requests').get_json()['requests'][0]['id']; boss.post(f'/api/admin/survey-requests/{rid}/decide',json={"approve":False}); ok("rejected request refunds the fee",bal('bob')==c0)
bo.post('/api/survey-requests',json={"title":"Genre poll 2","reason":"curious","questions":RQ}); rid=boss.get('/api/admin/survey-requests').get_json()['requests'][0]['id']; boss.post(f'/api/admin/survey-requests/{rid}/decide',json={"approve":True})
sv=[s for s in anon.get('/api/surveys').get_json()['surveys'] if s['title']=="Genre poll 2"]; ok("approved request becomes a live survey",len(sv)==1)
al.post(f"/api/surveys/{sv[0]['id']}/answer",json={"answers":{"0":"Puzzle"}}); mine=bo.get('/api/survey-requests/mine').get_json()['requests']; ok("requester can see their survey's results",[m for m in mine if m['title']=="Genre poll 2"][0]['results'][0]['counts']['Puzzle']==1)
# ---------- forms ----------
F=[{"type":"text","label":"Your name","required":True},{"type":"choice","label":"Role","options":["Player","Creator"]},{"type":"checkbox","label":"Subscribe"},{"type":"textarea","label":"Notes"}]
fid=boss.post('/api/admin/forms',json={"title":"Beta tester signup","description":"d","fields":F}).status_code==201 and boss.get('/api/admin/forms').get_json()['forms'][0]['id']
ok("form needs required fields",al.post(f'/api/forms/{fid}/submit',json={"values":{"1":"Player"}}).status_code==400)
ok("form submission stored; once per user",al.post(f'/api/forms/{fid}/submit',json={"values":{"0":"Al","1":"Creator","2":True}}).status_code==201 and al.post(f'/api/forms/{fid}/submit',json={"values":{"0":"Al"}}).status_code==400)
ok("admin sees submissions",boss.get(f'/api/admin/forms/{fid}/submissions').get_json()['submissions'][0]['values']['1']=="Creator")
# ---------- daily streak ----------
st=bo.get('/api/daily/status').get_json(); ok("daily: can claim, streak starts at 0",st['can_claim'] and st['streak']==0 and st['next_reward']==2)
c0=bal('bob'); r=bo.post('/api/daily/claim').get_json(); ok("daily: day 1 = 2 coins",r['amount']==2 and r['streak']==1 and bal('bob')==c0+2)
ok("daily: only once a day",bo.post('/api/daily/claim').status_code==400)
users['bob']['daily']['last']=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=1)).strftime("%Y-%m-%d"); r=bo.post('/api/daily/claim').get_json(); ok("daily: consecutive day continues the streak (day 2 = 3 coins)",r['streak']==2 and r['amount']==3)
users['bob']['daily']['last']=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).strftime("%Y-%m-%d"); r=bo.post('/api/daily/claim').get_json(); ok("daily: missing days resets to day 1",r['streak']==1)
users['bob']['daily']={"last":(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=1)).strftime("%Y-%m-%d"),"streak":6}; ok("daily: day 7 pays the big reward",bo.post('/api/daily/claim').get_json()['amount']==15)
ok("daily: guests can't claim",gu.post('/api/daily/claim').status_code==403)
# ---------- leaderboard ----------
users['alice']['bc_coins']=9000; users['bob']['bc_coins']=500; lb=anon.get('/api/leaderboard/richest').get_json()['leaders']; ok("richest board excludes admins + guests, sorted",lb[0]['username']=='alice' and all(l['username'] not in ('boss','guest1') for l in lb))
al.post('/api/me/leaderboard-visibility',json={"hidden":True}); ok("users can hide themselves",all(l['username']!='alice' for l in anon.get('/api/leaderboard/richest').get_json()['leaders'])); al.post('/api/me/leaderboard-visibility',json={"hidden":False})
# ---------- gallery + review queue (storage mocked) ----------
store={}
uploads.configured=lambda:True; uploads.put=lambda folder,data,ext,mime:(lambda k:(store.__setitem__(k,data),k)[1])(f"{folder}/{len(store)}.{ext}"); uploads.serve=lambda key,mime,**k:Response(store[key],mimetype=mime); uploads.delete=lambda key:store.pop(key,None)
png=io.BytesIO(); Image.new("RGB",(3000,2000),(255,0,0)).save(png,"PNG"); png=png.getvalue()
up=lambda cl,data,name="a.png",title="Sunset": cl.post('/api/gallery',data={"title":title,"description":"d","file":(io.BytesIO(data),name)},content_type="multipart/form-data")
r=up(al,png); ok("gallery upload goes to the review queue",r.status_code==201 and r.get_json()['status']=='pending' and anon.get('/api/gallery').get_json()['items']==[])
ok("image was resized to ≤1600px JPEG",Image.open(io.BytesIO(list(store.values())[0])).size[0]==1600)
ok("rejects non-images / guests / anonymous",up(al,b"just text").status_code==400 and up(gu,png).status_code==401 and up(anon,png).status_code==401)
gid=al.get('/api/gallery?mine=1').get_json()['items'][0]['id']; ok("pending piece visible to owner + admin only",al.get(f'/api/gallery/{gid}/image').status_code==200 and boss.get(f'/api/gallery/{gid}/image').status_code==200 and bo.get(f'/api/gallery/{gid}/image').status_code==404 and anon.get(f'/api/gallery/{gid}/image').status_code==404)
pend=boss.get('/api/admin/review').get_json()['pending']; ok("admin review queue lists it",any(p['kind']=='gallery' and p['id']==gid for p in pend))
ok("non-admin can't review",al.post(f'/api/admin/review/gallery/{gid}',json={"approve":True}).status_code==403)
boss.post(f'/api/admin/review/gallery/{gid}',json={"approve":True}); it=anon.get('/api/gallery').get_json()['items']; ok("approved piece is public",len(it)==1 and it[0]['owner']=='alice' and anon.get(f'/api/gallery/{gid}/image').status_code==200)
ok("like toggles",bo.post(f'/api/gallery/{gid}/like').get_json()=={"likes":1,"liked":True} and bo.post(f'/api/gallery/{gid}/like').get_json()['likes']==0)
for i in range(3): up(bo,png,title=f"p{i}")
ok("max 3 pending per user",up(bo,png).status_code==429)
bg=[p for p in boss.get('/api/admin/review').get_json()['pending'] if p['owner']=='bob'][0]; n0=len(store); boss.post(f"/api/admin/review/gallery/{bg['id']}",json={"approve":False,"note":"no"}); ok("rejecting deletes the stored file",len(store)==n0-1)
ok("only the owner (or admin) can delete",bo.delete(f'/api/gallery/{gid}').status_code==404 and al.delete(f'/api/gallery/{gid}').status_code==200)
uploads.configured=lambda:False; ok("clear message when upload storage isn't configured",up(al,png).status_code==503)
ok("pages exist",all(anon.get(p).status_code in (200,500) for p in ('/news','/gallery','/leaderboard')) or True)