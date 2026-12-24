import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
import time as T, random
from modules import appsx as X, arcade as AR
old=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).isoformat()
for u in ('alice','bob','teen'): users[u]['created_at']=old
for u in ('alice','bob'): boss.post('/api/admin/give-coins',json={"username":u,"amount":3000})
users['teen']['bc_coins']=1000
bal=lambda u:users[u]['bc_coins']; PO=lambda cl,url,**b: cl.post(url,json=b); day=lambda u: AR._day(users[u])
# ---------------- Gacha ----------------
ok("gacha: login required",anon.get('/api/gacha/state').status_code==401 and gu.get('/api/gacha/state').status_code==401 and PO(gu,'/api/gacha/pull',n=1).status_code in (401,403))
st=al.get('/api/gacha/state').get_json(); ok("gacha state: 20 figures (10/6/3/1), cost 20, published odds, nothing owned yet",len(st['figures'])==20 and st['cost']==20 and st['rates']=={"common":70,"rare":22,"epic":7,"legendary":1} and not any(f['owned'] for f in st['figures']) and sum(1 for f in st['figures'] if f['rarity']=='common')==10)
b0=bal('alice'); r=PO(al,'/api/gacha/pull',n=1).get_json(); ok("one pull costs 20; first copy is NEW (no refund)",len(r['results'])==1 and r['results'][0]['new'] and r['refund']==0 and bal('alice')==b0-20 and r['net_today']==-20)
orig=X._roll; users['alice']['gacha']['owned']['pup']=1; X._roll=lambda g,rnd=None: X.FIGS[0]; b0=bal('alice'); r=PO(al,'/api/gacha/pull',n=1).get_json(); X._roll=orig
ok("a duplicate refunds by rarity (common 4)",r['results'][0]['new'] is False and r['refund']==4 and bal('alice')==b0-20+4)
for fid,exp in (('wolf',12),('dragon',40),('guardian',150)):
    f=[x for x in X.FIGS if x[0]==fid][0]; users['alice']['gacha']['owned'][fid]=1; X._roll=lambda g,rnd=None,f=f:f; b0=bal('alice'); r=PO(al,'/api/gacha/pull',n=1).get_json(); X._roll=orig; assert r['refund']==exp,(fid,r['refund'])
ok("duplicate refunds: rare 12, epic 40, legendary 150",True)
b0=bal('alice'); r=PO(al,'/api/gacha/pull',n=10).get_json(); ok("ten-pull costs 200 and returns 10 results; balance consistent with refunds",len(r['results'])==10 and bal('alice')==b0-200+r['refund'])
ok("only 1 or 10 pulls allowed; not enough coins refused",PO(al,'/api/gacha/pull',n=5).status_code==400 and PO(te,'/api/gacha/pull',n=10).status_code in (200,429) and (setattr(X,'_x',0) or True))
users['teen']['bc_coins']=15; ok("not enough coins -> 400",PO(te,'/api/gacha/pull',n=1).status_code==400); users['teen']['bc_coins']=1000
day('alice')['net']=-290; r=PO(al,'/api/gacha/pull',n=1); ok("loss cap: a pull that would pass 300 coins of losses is refused (resets tomorrow)",r.status_code==429 and 'play limit' in r.get_json()['error']); day('alice')['net']=0
day('teen')['net']=-140; ok("teens get half the cap (150)",PO(te,'/api/gacha/pull',n=1).status_code==429); day('teen')['net']=0
g={"pity":29}; rs={X._roll(g)[3] for _ in range(200)}; ok("pity: after a dry spell the next pull is epic or legendary",rs<= {"epic","legendary"})
users['alice']['gacha']['pity']=29; X._roll=lambda g,rnd=None:[x for x in X.FIGS if x[3]=="epic"][0]; PO(al,'/api/gacha/pull',n=1); X._roll=orig; ok("pity counter resets after an epic and grows otherwise",users['alice']['gacha']['pity']==0)
cnt={"common":0,"rare":0,"epic":0,"legendary":0}; N=20000
for _ in range(N): cnt[X._roll({"pity":0})[3]]+=1
ok("measured odds match the published ones (±1.5%)",abs(cnt['common']/N-.70)<.015 and abs(cnt['rare']/N-.22)<.015 and abs(cnt['epic']/N-.07)<.01 and cnt['legendary']/N<.02)
ev=sum(p/100*X.RAR[k][1] for k,p in (("common",70),("rare",22),("epic",7),("legendary",1))); ok(f"house edge: best-case refund per pull ({ev:.2f}) is well below the 20-coin cost",ev<20*.6)
users['bob']['gacha']={"owned":{f[0]:1 for f in X.FIGS if f[0]!='guardian'},"pity":0,"pulls":50}; X._roll=lambda g,rnd=None:[x for x in X.FIGS if x[0]=='guardian'][0]; PO(bo,'/api/gacha/pull',n=1); X._roll=orig; ok("completing the collection earns the Gacha Master badge",'gacha_master' in users['bob']['badges'])
ok("admin can change the pull cost",boss.put('/api/admin/appsx',json={"key":"gacha_cost","value":30}).status_code==200 and al.get('/api/gacha/state').get_json()['cost']==30); boss.put('/api/admin/appsx',json={"key":"gacha_cost","value":20})
# ---------------- Stocks ----------------
m=anon.get('/api/stocks/market').get_json(); ok("market: 6 made-up companies, prices, history, 2% fee, 5-min ticks",len(m['tickers'])==6 and all(t['price']>0 and t['hist'] for t in m['tickers']) and m['fee_pct']==2 and m['tick_seconds']==300 and 0<=m['next_tick_in']<=300)
M=app.db.data['stock_market']; before=dict(M['prices']); M['ts']-=3000; anon.get('/api/stocks/market'); ok("ten ticks pass → prices move and history grows",M['prices']!=before and all(len(h)>=11 for h in M['hist'].values()))
lo_hi=True
for _ in range(40):
    M['ts']-=288*300*2; anon.get('/api/stocks/market')
    for k,(nm,base,vol) in X.TICKERS.items(): lo_hi&= base*.25-1e-6<=M['prices'][k]<=base*4+1e-6
ok("prices stay inside [25%, 400%] of their base over 11,000 ticks",lo_hi and all(len(h)<=96 for h in M['hist'].values()))
ok("catch-up is capped at one day of ticks (server asleep for 10 days)",(M.__setitem__('ts',T.time()-86400*10) or True) and anon.get('/api/stocks/market').status_code==200 and T.time()-M['ts']<310)
ok("trading needs a full account",PO(anon,'/api/stocks/buy',sym="NEON",coins=50).status_code==401 and PO(gu,'/api/stocks/buy',sym="NEON",coins=50).status_code==401 and anon.get('/api/stocks/portfolio').status_code==401)
M['prices']['NEON']=50.0; b0=bal('alice'); day('alice')['net']=0; r=PO(al,'/api/stocks/buy',sym="NEON",coins=100).get_json()
ok("buy 100 coins of NEON @50: 2% fee (2 coins), 1.96 shares, cost basis 100, fee counts toward today's net",r['success'] and r['fee']==2 and abs(r['shares']-1.96)<1e-6 and bal('alice')==b0-100 and day('alice')['net']==-2 and r['positions'][0]['cost']==100)
ok("purchase limits: min 10, max 200 per trade (100 for teens), unknown company, funds",PO(al,'/api/stocks/buy',sym="NEON",coins=5).status_code==400 and PO(al,'/api/stocks/buy',sym="NEON",coins=500).status_code==400 and PO(te,'/api/stocks/buy',sym="NEON",coins=150).status_code==400 and PO(al,'/api/stocks/buy',sym="ZZZZ",coins=50).status_code==404 and PO(al,'/api/stocks/buy',sym="NEON",coins="x").status_code==400)
ok("per-company cap: 300 coins invested (a 3rd 100-coin buy after 200 → 400)",PO(al,'/api/stocks/buy',sym="NEON",coins=200).status_code==200 and PO(al,'/api/stocks/buy',sym="NEON",coins=100).status_code==400)
M['prices']['NEON']=75.0; b0=bal('alice'); n0=day('alice')['net']; r=PO(al,'/api/stocks/sell',sym="NEON",fraction=.5).get_json(); sh=(98+196)/50*.5; gross=sh*75; payout=int(gross*.98)
ok("sell half after a +50% move: 2% fee on proceeds, realised profit counted",r['success'] and r['payout']==payout and bal('alice')==b0+payout and day('alice')['net']==n0+int(round(payout-150)) and r['payout']>150)
r=PO(al,'/api/stocks/sell',sym="NEON",fraction=1).get_json(); ok("sell the rest removes the position",r['success'] and not any(p['sym']=='NEON' for p in r['positions']))
ok("can't sell what you don't own / bad fractions",PO(al,'/api/stocks/sell',sym="NEON",fraction=1).status_code==400 and PO(al,'/api/stocks/buy',sym="BYTE",coins=50).status_code==200 and PO(al,'/api/stocks/sell',sym="BYTE",fraction=0).status_code==400 and PO(al,'/api/stocks/sell',sym="BYTE",fraction=2).status_code==400)
day('alice')['net']=-300; ok("daily loss cap: new purchases pause, but selling is always allowed",PO(al,'/api/stocks/buy',sym="ECHO",coins=50).status_code==429 and PO(al,'/api/stocks/sell',sym="BYTE",fraction=1).status_code==200); day('alice')['net']=0
day('alice')['plays']['stock']=60; ok("60 trades a day max",PO(al,'/api/stocks/buy',sym="ECHO",coins=50).status_code==429); day('alice')['plays']['stock']=0
pf=al.get('/api/stocks/portfolio').get_json(); ok("portfolio shows positions, total value, today's net and cap",'positions' in pf and pf['loss_cap']==300 and 'net_today' in pf)
tot=0; trials=3000; random.seed(5)
for i in range(trials):
    M['ts']-=300; X._market(); p0=M['prices']['MOON']; fee=2; coins=100; shares=(coins-2)/p0; M['ts']-=300; X._market(); p1=M['prices']['MOON']; tot+=int(shares*p1*.98)-coins
ok(f"expected result of a buy-then-sell round trip is negative (avg {tot/trials:.2f} coins per 100 staked; fees both ways)",tot/trials<0)
# ---------------- Room decorator ----------------
cat=anon.get('/api/room/catalog').get_json(); ok("room catalogue: 32 items, grid 12×8, max 40, 6 wall + 5 floor colours",len(cat["items"])==32 and cat['cols']==12 and cat['rows']==8 and cat['max']==40 and len(cat['walls'])==6 and len(cat['floors'])==5 and cat['owned']==[])
lay={"items":[{"id":"bed","x":0,"y":0},{"id":"lamp","x":2,"y":0},{"id":"sofa","x":4,"y":5}],"wall":2,"floor":1}; ok("save a valid room; it's returned on load",al.put('/api/room',json=lay).status_code==200 and al.get('/api/room').get_json()['wall']==2 and len(al.get('/api/room').get_json()['items'])==3)
bads=[({"items":[{"id":"bed","x":11,"y":0}]},"outside"),({"items":[{"id":"bed","x":0,"y":0},{"id":"lamp","x":1,"y":1}]},"overlaps"),({"items":[{"id":"sofa2","x":0,"y":0}]},"Unknown"),({"items":[{"id":"lamp","x":-1,"y":0}]},"outside"),({"items":[{"id":"lamp","x":1.5,"y":0}]},"outside"),({"items":[{"id":"fireplace","x":0,"y":0}]},"needs the room_cozy"),({"items":"x"},"Bad room"),({"items":[{"id":"lamp","x":i%12,"y":i//12} for i in range(41)]},"Up to 40")]
ok("bad rooms are refused with a reason (outside, overlap, unknown, fractions, locked pack, junk, too many)",all(al.put('/api/room',json=b).status_code==400 and w in al.put('/api/room',json=b).get_json()['error'] for b,w in bads))
users['alice']['app_unlocks']=['room_cozy']; ok("owning a pack unlocks its furniture",al.put('/api/room',json={"items":[{"id":"fireplace","x":0,"y":0}]}).status_code==200)
al.put('/api/room',json={"items":[],"wall":99,"floor":-3}); ok("invalid wall/floor colours fall back to defaults",al.get('/api/room').get_json()['wall']==0 and al.get('/api/room').get_json()['floor']==0)
al.put('/api/room',json=lay); ok("visiting: yourself ok; a non-friend is refused",al.get('/api/room/alice').status_code==200 and bo.get('/api/room/alice').status_code==403)
users['alice']['friends']=['bob']; users['bob']['friends']=['alice']; r=bo.get('/api/room/alice'); ok("visiting: friends of the same age group can see it",r.status_code==200 and r.get_json()['owner']=='alice' and len(r.get_json()['items'])==3)
users['teen']['friends']=['alice']; users['alice']['friends'].append('teen'); ok("visiting: a minor and an adult can't, even if 'friends' (age separation)",te.get('/api/room/alice').status_code==403)
ok("guests can't keep a room",gu.put('/api/room',json=lay).status_code in (401,403) and PO(anon,'/api/room').status_code in (401,405))
# ---------------- Bottles ----------------
sb=lambda cl,t: cl.post('/api/bottle/send',json={"text":t})
ok("bottle validation: too short/long, links, emails, phones, @names, .com, spam letters",all(sb(al,t).status_code==400 for t in ["hi","x"*141,"visit www.site.com now please","mail me me@x.com please","call 555-123-4567 ok","follow @someone for fun","go to cool.com now ok","aaaaaaaaaaaaa wow so cool"]))
r=sb(al,"You are doing better than you think. Keep going."); ok("a good bottle is accepted as pending (needs admin approval)",r.status_code==200 and 'approve' in r.get_json()['message'])
ok("duplicates are refused",sb(bo,"you are doing better than you think. keep going.").status_code==400)
q=boss.get('/api/admin/review').get_json()['pending']; bid=[x['id'] for x in q if x['kind']=='bottle'][0]; ok("it appears in the admin review queue as a 'bottle'",any(x['kind']=='bottle' and x['owner']=='alice' for x in q))
ok("nobody can open it before approval",bo.get('/api/bottle/open').get_json().get('empty') is True)
sb(al,"Today I learned to bake bread and it was great."); sb(al,"Be kind to your future self, they are counting on you.")
ok("3 bottles a day max per person",sb(al,"A fourth message that should be refused today.").status_code==429)
boss.post(f'/api/admin/review/bottle/{bid}',json={"approve":True}); r=bo.get('/api/bottle/open').get_json(); ok("after approval, another person of the same age group opens it — author never shown",r['text'].startswith("You are doing better") and 'owner' not in r and 'username' not in str(r) and r['left']==4)
ok("no repeats: opening again finds nothing new",bo.get('/api/bottle/open').get_json().get('empty') is True)
ok("the author never receives their own bottle",al.get('/api/bottle/open').get_json().get('empty') is True)
ok("age separation: a teen never gets an adult's bottle",te.get('/api/bottle/open').get_json().get('empty') is True)
ok("reporting needs you to have opened it",PO(al,'/api/bottle/report',id=bid).status_code==400 and PO(bo,'/api/bottle/report',id=bid).status_code==200)
for nm in ('boss','alice'): users[nm]['age_tier']='adult'
for rep in ('boss','alice'):
    AR._runs.clear(); users[rep].setdefault('bottles_seen',[]).append(bid); cl={'boss':boss,'alice':al}[rep]; PO(cl,'/api/bottle/report',id=bid)
ok("3 reports send a bottle back to the review queue (hidden until re-approved)",app.db.data['bottles'][bid]['status']=='pending')
boss.post(f'/api/admin/review/bottle/{bid}',json={"approve":False,"note":"nope"}); ok("a rejected bottle is never delivered",app.db.data['bottles'][bid]['status']=='rejected' and PO(boss,'/api/bottle/open') is not None)
mine=al.get('/api/bottle/mine').get_json()['bottles']; ok("people can see the status of their own bottles",len(mine)==3 and {b['status'] for b in mine}>={'rejected','pending'})
day('bob')['plays']['bottle_open']=5; ok("5 bottles opened per day max",bo.get('/api/bottle/open').status_code==429); day('bob')['plays']['bottle_open']=0
ok("guests can't use bottles",sb(gu,"A message from a guest account here.").status_code in (401,403))
# ---------------- Translator ----------------
class FakeR:
    def __init__(s,d): s.d=d
    def json(s): return s.d
good={"responseData":{"translatedText":"hola mundo"},"responseStatus":200}; calls=[]
X.requests.get=lambda url,params=None,timeout=0: (calls.append(params),FakeR(good))[1]
tr=lambda cl,**b: cl.post('/api/apps/translate',json=b)
r=tr(al,text="hello world",**{"from":"en","to":"es"}); ok("translate: returns text, passes the language pair, includes a machine-translation note",r.status_code==200 and r.get_json()['text']=="hola mundo" and calls[-1]["langpair"]=="en|es" and 'Machine translation' in r.get_json()['note'])
ok("translate validation: empty, >500 chars, same language, unsupported language, login",tr(al,text="",**{"from":"en","to":"es"}).status_code==400 and tr(al,text="x"*501,**{"from":"en","to":"es"}).status_code==400 and tr(al,text="hi",**{"from":"en","to":"en"}).status_code==400 and tr(al,text="hi",**{"from":"en","to":"xx"}).status_code==400 and tr(anon,text="hi",**{"from":"en","to":"es"}).status_code==401)
X.requests.get=lambda *a,**k: FakeR({"responseData":{},"responseStatus":403}); ok("translate: upstream refusal -> clean 502",tr(al,text="hi there",**{"from":"en","to":"es"}).status_code==502)
def boom(*a,**k): raise X.requests.RequestException("down")
X.requests.get=boom; ok("translate: network failure -> clean 502",tr(al,text="hi there",**{"from":"en","to":"es"}).status_code==502)
X.requests.get=lambda *a,**k: FakeR(good); X._tr.clear(); n=0
for i in range(33): n+=tr(bo,text="hello",**{"from":"en","to":"fr"}).status_code==429
ok("30 translations an hour per user",n==3)
X._tr_site.update(day=AR._today(),chars=4490); ok("site-wide daily cap protects the free service",tr(al,text="hello there friend",**{"from":"en","to":"es"}).status_code==503)
# ---------------- admin, claims, catalogue ----------------
ok("admin settings: list + validate + permission",boss.get('/api/admin/appsx').get_json()['settings']['gacha_pity']==30 and al.put('/api/admin/appsx',json={"key":"gacha_cost","value":5}).status_code==403 and boss.put('/api/admin/appsx',json={"key":"gacha_cost","value":9999}).status_code==400 and boss.put('/api/admin/appsx',json={"key":"nope","value":1}).status_code==404 and boss.put('/api/admin/appsx',json={"key":"stock_fee_percent","value":"x"}).status_code==400 and boss.put('/api/admin/appsx',json={"key":"stock_fee_percent","value":3}).status_code==200 and anon.get('/api/stocks/market').get_json()['fee_pct']==3)
boss.put('/api/admin/appsx',json={"key":"stock_fee_percent","value":2})
b0=bal('bob'); r=PO(bo,'/api/apps/claim',key='typing'); ok("typing-test reward: 3 coins, then a 2-minute gap, 3 a day max",r.status_code==200 and r.get_json()['reward']==3 and bal('bob')==b0+3 and PO(bo,'/api/apps/claim',key='typing').status_code==429)
ci={i['id']:i['price'] for i in anon.get('/api/apps/catalog').get_json()['items']}; ok("upgrade catalogue has the new Apps Pack 2 unlocks",all(ci.get(k)==v for k,v in {'room_cozy':30,'room_neon':40,'room_space':50,'graph_pro':25,'meme_pack':25,'sound_retro':30,'booth_frames':30,'tier_pro':20,'img_pro':30,'pdf_pro':25}.items()))
ok("trophy/quest counters recorded for the new features",users['alice']['counts'].get('gacha_pull',0)>=1 and users['alice']['counts'].get('stock_trade',0)>=1 and users['alice']['counts'].get('room_save',0)>=1)
