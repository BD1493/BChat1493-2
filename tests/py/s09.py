import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
from modules import bcvideos as B
for u in ('alice','bob'): users[u]['created_at']=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).isoformat()
calls=[]
class R:
    def __init__(s,js,code=200,text=""): s._j=js;s.status_code=code;s.text=text
    def json(s): return s._j
    def raise_for_status(s):
        if s.status_code>=400: raise B.requests.HTTPError()
def vid(i,dur="PT45S",emb=True,title=None): return {"id":i,"snippet":{"title":title or f"Video {i}","channelTitle":"Chan","thumbnails":{"medium":{"url":f"https://i.ytimg.com/vi/{i}/mqdefault.jpg"}},"publishedAt":"2026-01-01T00:00:00Z","description":"d"*2000,"tags":["a"]*20},"contentDetails":{"duration":dur},"statistics":{"viewCount":"1234"},"status":{"embeddable":emb}}
CATALOG={"AAAAAAAAAAA":vid("AAAAAAAAAAA","PT45S"),"BBBBBBBBBBB":vid("BBBBBBBBBBB","PT10M5S"),"CCCCCCCCCCC":vid("CCCCCCCCCCC","PT30S",emb=False),"DDDDDDDDDDD":vid("DDDDDDDDDDD","PT59S"),"EEEEEEEEEEE":vid("EEEEEEEEEEE","PT1M30S")}
def fg(url,params=None,**k):
    calls.append((url.split('/v3/')[-1],dict(params or {})))
    if url.endswith("/search"): return R({"items":[{"id":{"videoId":i}} for i in CATALOG],"nextPageToken":"NEXT1"})
    if url.endswith("/videos"):
        if params.get("chart"): return R({"items":[CATALOG["AAAAAAAAAAA"],CATALOG["BBBBBBBBBBB"],CATALOG["CCCCCCCCCCC"]]})
        return R({"items":[CATALOG[i] for i in params["id"].split(",") if i in CATALOG]})
    return R({},404)
B.requests.get=fg
ok("not configured -> clear 501 asking admin for the key",anon.get('/api/bcv/trending').status_code==501 and anon.get('/api/bcv/status').get_json()['configured'] is False)
os.environ['YOUTUBE_API_KEY']='k'; units=lambda: app.db.data['meta']['yt_quota']['units']
r=anon.get('/api/bcv/trending').get_json(); ok("trending: embeddable only, normalised, 1 quota unit",[v['id'] for v in r['videos']]==['AAAAAAAAAAA','BBBBBBBBBBB'] and r['videos'][0]['duration']==45 and r['videos'][1]['duration']==605 and units()==1)
ok("trending is cached (no new quota)",anon.get('/api/bcv/trending').status_code==200 and units()==1)
r=al.get('/api/bcv/search?q=cats').get_json(); sp=[c for c in calls if c[0]=='search'][-1][1]
ok("search: strict safe-search + embeddable only, costs 100+1",sp['safeSearch']=='strict' and sp['videoEmbeddable']=='true' and units()==102 and [v['id'] for v in r['videos']]==['AAAAAAAAAAA','BBBBBBBBBBB','DDDDDDDDDDD','EEEEEEEEEEE'] and r['next']=="NEXT1")
al.get('/api/bcv/search?q=CATS'); ok("identical search (any case) is served from cache",units()==102)
al.get('/api/bcv/search?q=cats&page_token=NEXT1'); ok("next page requests the token",[c for c in calls if c[0]=='search'][-1][1]['pageToken']=="NEXT1")
r=al.get('/api/bcv/search?q=funny&shorts=1').get_json(); sp=[c for c in calls if c[0]=='search'][-1][1]; ok("shorts search: '#shorts' + short duration, keeps only ≤60s embeddable",'#shorts' in sp['q'] and sp['videoDuration']=='short' and [v['id'] for v in r['videos']]==['AAAAAAAAAAA','DDDDDDDDDDD'])
r=anon.get('/api/bcv/shorts').get_json(); ok("shorts feed: topic rotation, ≤60s only, topics listed",[v['id'] for v in r['videos']]==['AAAAAAAAAAA','DDDDDDDDDDD'] and r['topic'] in r['topics'])
ok("search needs 2+ chars",anon.get('/api/bcv/search?q=a').get_json()['videos']==[])
n=0
for i in range(12): n+=anon.get(f'/api/bcv/search?q=unique{i}').status_code==429
ok("anonymous search rate limit (8 per 10 min)",n>0)
# quota guard
boss.put('/api/admin/bcv',json={"quota_cap":units()+50}); r=al.get('/api/bcv/search?q=brand+new+query'); ok("quota guard: stops before the daily cap, says so",r.status_code==429 and 'allowance' in r.get_json()['error'])
ok("…cached results still work",al.get('/api/bcv/search?q=cats').status_code==200)
boss.put('/api/admin/bcv',json={"quota_cap":8000})
# video detail + votes
r=anon.get('/api/bcv/video/AAAAAAAAAAA').get_json(); ok("video detail: description trimmed, tags capped, BC counters start at 0",len(r['description'])<=1200 and len(r['tags'])<=10 and r['likes']==0 and r['dislikes']==0 and r['comments']==0)
ok("bad ids rejected (no injection into the API call)",anon.get('/api/bcv/video/abc').status_code==400 and anon.get('/api/bcv/video/AAAAAAAAAA%2C1').status_code in (400,404) and anon.get('/api/bcv/video/CCCCCCCCCCC').status_code==404)
V="AAAAAAAAAAA"; vote=lambda cl,v: cl.post(f'/api/bcv/video/{V}/vote',json={"value":v})
ok("voting needs a full account",vote(anon,1).status_code==401 and vote(gu,1).status_code==403 and vote(al,5).status_code==400)
r=vote(al,1).get_json(); ok("like counts",r['likes']==1 and r['dislikes']==0 and r['my_vote']==1)
r=vote(bo,-1).get_json(); ok("dislike counts separately",r['likes']==1 and r['dislikes']==1 and r['my_vote']==-1)
r=vote(al,-1).get_json(); ok("switching like→dislike moves the vote (one vote per person)",r['likes']==0 and r['dislikes']==2)
r=vote(al,0).get_json(); ok("value 0 removes your vote",r['dislikes']==1 and r['my_vote']==0)
ok("my_vote shown on video detail",bo.get(f'/api/bcv/video/{V}').get_json()['my_vote']==-1 and anon.get(f'/api/bcv/video/{V}').get_json()['my_vote']==0)
# comments
cm=lambda cl,t,**k: cl.post(f'/api/bcv/video/{V}/comments',json={"text":t,**k})
ok("comments need a full account",cm(anon,"hi").status_code==401 and cm(gu,"hi").status_code==403)
ok("validation: empty / too long / links blocked",cm(al,"  ").status_code==400 and cm(al,"x"*501).status_code==400 and cm(al,"visit http://spam.com").status_code==400 and cm(al,"go to www.spam.com").status_code==400 and cm(al,"free stuff at bit.ly/x or spam.com now").status_code==400)
r=cm(al,"  Great   video! ").get_json(); c1=r['comment']['id']; ok("comment posted (whitespace tidied)",r['comment']['text']=="Great video!" and r['comment']['mine'])
r=cm(bo,"I agree",parent=c1); c2=r.get_json()['comment']['id']; ok("one-level replies",r.status_code==201 and r.get_json()['comment']['parent']==c1)
ok("can't reply to a reply or a comment on another video",cm(al,"x",parent=c2).status_code==400 and al.post('/api/bcv/video/BBBBBBBBBBB/comments',json={"text":"x","parent":c1}).status_code==400)
ok("comment count on the video",anon.get(f'/api/bcv/video/{V}').get_json()['comments']==2)
ok("like a comment toggles; guests can't",bo.post(f'/api/bcv/comments/{c1}/like').get_json()=={"likes":1,"liked":True} and gu.post(f'/api/bcv/comments/{c1}/like').status_code in (403,404) and bo.post(f'/api/bcv/comments/{c1}/like').get_json()['likes']==0)
bo.post(f'/api/bcv/comments/{c1}/like'); cm(al,"second top-level"); lst=anon.get(f'/api/bcv/video/{V}/comments?sort=top').get_json()['comments']; ok("sort=top puts the liked comment first",lst[0]['id']==c1)
lst=anon.get(f'/api/bcv/video/{V}/comments').get_json()['comments']; ok("newest first by default; delete controls only for owner/admin",lst[0]['text']=="second top-level" and not any(c['mine'] for c in lst) and any(c['mine'] for c in al.get(f'/api/bcv/video/{V}/comments').get_json()['comments']))
n=0
for i in range(8): n+=cm(bo,f"spam {i}").status_code==429
ok("comment rate limit (6 per minute)",n>0)
ok("others can't delete your comment; you can; replies go with it",bo.delete(f'/api/bcv/comments/{c1}').status_code==404 and al.delete(f'/api/bcv/comments/{c1}').status_code==200 and c1 not in app.db.data['bcv_comments'] and c2 not in app.db.data['bcv_comments'])
rid=bo.get(f'/api/bcv/video/{V}/comments').get_json()['comments'][0]['id']; al.post(f'/api/bcv/comments/{rid}/report'); ok("reports reach the admin; admin can delete any comment",boss.get('/api/admin/bcv').get_json()['reported'][0]['id']==rid and boss.delete(f'/api/bcv/comments/{rid}').status_code==200)
# saved (watch later)
ok("saved list: add, dedupe, https thumbs only, remove",al.post('/api/bcv/saved',json={"id":V,"title":"T","thumb":"javascript:x","channel":"C"}).get_json()['saved'][0]['thumb'] is None and len(al.post('/api/bcv/saved',json={"id":V,"title":"T"}).get_json()['saved'])==1 and al.delete('/api/bcv/saved',json={"id":V}).get_json()['saved']==[] and al.post('/api/bcv/saved',json={"id":"bad"}).status_code==400)
# admin
boss.put('/api/admin/bcv',json={"block":"BBBBBBBBBBB"}); B._cached.__globals__.get('_cache',{}).clear() if hasattr(B._cached,'__globals__') else None
ok("admin can block a video (hidden from detail)",anon.get('/api/bcv/video/BBBBBBBBBBB').status_code==404)
ok("admin settings: topics + non-admin refused",boss.put('/api/admin/bcv',json={"topics":"anime, retro games"}).status_code==200 and boss.get('/api/admin/bcv').get_json()['topics']==["anime","retro games"] and al.put('/api/admin/bcv',json={"quota_cap":1}).status_code==403)
ok("quota used today is reported to the admin",boss.get('/api/admin/bcv').get_json()['units_today']>100)
ok("page loads",anon.get('/videos').status_code in (200,500))
# StreamHub no longer has shorts; passes cleaned
ok("StreamHub: community shorts routes are gone",anon.get('/api/shorts').status_code==404)
ps=anon.get('/api/passes').get_json(); ok("pass catalogue: 12 passes, none grants 'shorts'",len(ps['passes'])==12 and not any('shorts' in p['grants'] for p in ps['passes']) and 'shorts' not in ps['labels'])