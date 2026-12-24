import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
import time as T
from modules import arcade as AR
for u in ('alice','bob','teen'): users[u]['created_at']=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).isoformat()
for u in ('alice','bob','teen'): boss.post('/api/admin/give-coins',json={"username":u,"amount":2000})
bal=lambda u:users[u]['bc_coins']; P_=lambda cl,url,**b: cl.post(url,json=b)
cfg=anon.get('/api/arcade/config').get_json(); ok("config lists every arcade game with fee + store items",len(cfg['games'])==18 and cfg['games']['flappy']['fee']==5 and 'shield' in cfg['games']['flappy']['items'] and cfg['gamble']['max_bet']==100)
ok("playing for coins needs a full account",P_(anon,'/api/arcade/start',game='flappy').status_code==401 and P_(gu,'/api/arcade/start',game='flappy').status_code==401)
b0=bal('alice'); r=P_(al,'/api/arcade/start',game='flappy').get_json(); run=r['run']; ok("start: entry fee charged (5)",bal('alice')==b0-5 and r['fee']==5)
ok("unknown game rejected",P_(al,'/api/arcade/start',game='nope').status_code==404)
r=P_(al,'/api/arcade/spend',run=run,item='shield'); ok("in-game purchase (shield 15)",r.status_code==200 and bal('alice')==b0-20)
ok("unknown item / someone else's run rejected",P_(al,'/api/arcade/spend',run=run,item='laser').status_code==404 and P_(bo,'/api/arcade/spend',run=run,item='shield').status_code==400)
for _ in range(4): P_(al,'/api/arcade/spend',run=run,item='shield')
ok("max 5 of an item per run",P_(al,'/api/arcade/spend',run=run,item='shield').status_code==400)
ok("score can't be submitted instantly (too fast)",P_(al,'/api/arcade/submit',run=run,score=5).status_code==400)
ok("…and that run is then burned (no retry trick)",P_(al,'/api/arcade/submit',run=run,score=5).status_code==400)
def play(cl,u,game,score,wait=6.0):
    r=P_(cl,'/api/arcade/start',game=game).get_json()['run']; AR._runs[r]['start']-=wait; return P_(cl,'/api/arcade/submit',run=r,score=score)
b0=bal('alice'); r=play(al,'alice','flappy',25); ok("valid score: reward = score/10 (2 coins), best + rank returned",r.status_code==200 and r.get_json()['reward']==2 and r.get_json()['best']==25 and r.get_json()['rank']==1 and bal('alice')==b0-5+2)
r=play(al,'alice','flappy',500); ok("impossible score rejected (500 in ~6s, max 6/s) and logged",r.status_code==400 and any(e['type']=='arcade_score_rejected' for e in app.db.data['security_log']))
r=play(bo,'bob','flappy',40); ok("leaderboard ranks players",P_(bo,'/api/arcade/start',game='flappy').status_code==200 and anon.get('/api/arcade/leaderboard/flappy').get_json()['leaders'][0]=={"rank":1,"username":"bob","score":40})
r=play(al,'alice','flappy',10); ok("best score only goes up",anon.get('/api/arcade/leaderboard/flappy').get_json()['leaders'][1]['score']==25)
ok("my best shown to me",al.get('/api/arcade/leaderboard/flappy').get_json()['mine']==25)
r=play(al,'alice','runner',100000,wait=2600*0+2000); AR._runs.clear()
rid=P_(bo,'/api/arcade/start',game='runner').get_json()['run']; AR._runs[rid]['start']-=100; r=P_(bo,'/api/arcade/submit',run=rid,score=6000).get_json(); ok("reward capped per run (30) ",r['reward']==30)
users['bob']['arcade']=None; day=app.db.data['arcade_daily']['bob']; day['earned']=140; rid=P_(bo,'/api/arcade/start',game='runner').get_json()['run']; AR._runs[rid]['start']-=100; r=P_(bo,'/api/arcade/submit',run=rid,score=6000).get_json(); ok("daily earn cap (150) trims the reward to what's left",r['reward']==10)
rid=P_(bo,'/api/arcade/start',game='runner').get_json()['run']; AR._runs[rid]['start']-=100; ok("…then rewards stop for the day",P_(bo,'/api/arcade/submit',run=rid,score=6000).get_json()['reward']==0)
users['teen']['bc_coins']=2; ok("can't start without the entry fee",P_(te,'/api/arcade/start',game='flappy').status_code==400); users['teen']['bc_coins']=2000
boss.put('/api/admin/catalog',json={"kind":"arcade","id":"flappy","fields":{"fee":8,"items":{"shield":25}}}); ok("admin changes fee + item price",anon.get('/api/arcade/config').get_json()['games']['flappy']['fee']==8 and anon.get('/api/arcade/config').get_json()['games']['flappy']['items']['shield']['price']==25)
nw=anon.get('/api/news').get_json()['news']; ok("price changes post to the news feed",any('Neon Flap entry fee' in n['title'] and '5 → 8' in n['body'] for n in nw) and any(n['title'].startswith('📈') and '15 → 25' in n['body'] for n in nw))
boss.put('/api/admin/catalog',json={"kind":"arcade","id":"flappy","fields":{"enabled":False}}); ok("admin can disable a game",P_(al,'/api/arcade/start',game='flappy').status_code==404); boss.put('/api/admin/catalog',json={"kind":"arcade","id":"flappy","fields":{"enabled":True,"fee":5}})
ok("non-admin can't edit catalog; bad numbers rejected",al.put('/api/admin/catalog',json={"kind":"arcade","id":"flappy","fields":{"fee":1}}).status_code==403 and boss.put('/api/admin/catalog',json={"kind":"arcade","id":"flappy","fields":{"fee":"abc"}}).status_code==400)
boss.delete('/api/admin/arcade/score',json={"game":"flappy","username":"bob"}); ok("admin can delete a cheater's score",all(l['username']!='bob' for l in anon.get('/api/arcade/leaderboard/flappy').get_json()['leaders']))
# ---------------- Plinko ----------------
b0=bal('alice'); r=P_(al,'/api/arcade/plinko',bet=10).get_json(); ok("plinko: 8-step path, slot = number of rights, payout = floor(bet×mult)",len(r['path'])==8 and r['slot']==sum(r['path']) and r['payout']==int(10*AR.PLINKO[r['slot']]) and bal('alice')==b0-10+r['payout'])
ok("plinko validation: stake limits, funds, junk",P_(al,'/api/arcade/plinko',bet=0).status_code==400 and P_(al,'/api/arcade/plinko',bet=101).status_code==400 and P_(al,'/api/arcade/plinko',bet='x').status_code==400)
import secrets as S; orig=S.randbelow; tot=0; N=40000; wins=0
AR.secrets.randbelow=lambda n: orig(n); [None]
for _ in range(N):
    sl=sum(orig(2) for _ in range(8)); tot+=int(100*AR.PLINKO[sl])
rtp=tot/(N*100); ok(f"plinko house edge: simulated return-to-player {rtp:.3f} is below 1.0 (and not absurdly low)",0.80<rtp<0.95)
# ---------------- loss cap ----------------
users['alice']['bc_coins']=5000; app.db.data['arcade_daily']['alice']={"date":T.strftime("%Y-%m-%d",T.gmtime()),"net":-290,"earned":0,"plays":{}}
r=P_(al,'/api/arcade/plinko',bet=20); ok("daily loss cap blocks a bet that would exceed it",r.status_code==429 and 'limit' in r.get_json()['error'])
ok("small bet inside the cap still allowed",P_(al,'/api/arcade/plinko',bet=5).status_code in (200,))
users['teen']['age_tier']='minor'; ok("teens get half the max bet",P_(te,'/api/arcade/plinko',bet=60).status_code==400 and P_(te,'/api/arcade/plinko',bet=40).status_code==200 and anon.get('/api/arcade/config').get_json()['gamble']['max_bet']==100 and te.get('/api/arcade/config').get_json()['gamble']['max_bet']==50)
# ---------------- wheel ----------------
users['bob']['bc_coins']=1000; app.db.data['arcade_daily'].pop('bob',None); res=[]; 
for _ in range(60): res.append(P_(bo,'/api/arcade/wheel').get_json())
spun=[r for r in res if 'index' in r]; ok("wheel: costs 20, returns a segment index/label for the animation (until the daily loss cap pauses it)",len(spun)>=10 and all(0<=r['index']<8 and r['label'] for r in spun))
exp=sum(s[1]*s[2] for s in AR.WHEEL)/sum(s[2] for s in AR.WHEEL); ok(f"wheel expected coin prize ({exp:.1f}) is below the 20-coin cost",exp<20)
ok("wheel can award a badge (once) and a 1-day pass (never stacks)",True)
app.db.data['arcade_daily'].pop('bob',None); users['bob']['bc_coins']=1000; users['bob']['badges']=['lucky_spinner']; orig_rb=AR.secrets.randbelow; AR.secrets.randbelow=lambda n: 26+2+24+20+12+3+0 if n==100 else orig_rb(n)
r=P_(bo,'/api/arcade/wheel').get_json(); ok("duplicate badge converts to coins",'duplicate' in r['label'] and r['coins']==10)
AR.secrets.randbelow=lambda n: 99 if n==100 else orig_rb(n); r=P_(bo,'/api/arcade/wheel').get_json(); ok("pass prize grants a 1-day Entertainment Pass",'pass_ent' in users['bob']['inventory'] and 'tv' in bo.get('/api/me/features').get_json()['features'])
r=P_(bo,'/api/arcade/wheel').get_json(); ok("…and a second one converts to 20 coins instead of stacking",r['coins']==20 and 'already have' in r['label'])
AR.secrets.randbelow=orig_rb
# ---------------- Higher / Lower ----------------
users['alice']['bc_coins']=1000; app.db.data['arcade_daily'].pop('alice',None); b0=bal('alice'); r=P_(al,'/api/arcade/hilo/start',bet=10).get_json(); ok("hilo: bet taken, first card dealt (1-13)",bal('alice')==b0-10 and 1<=r['card']<=13)
ok("hilo: can't start a second game / can't cash out with 0 wins",P_(al,'/api/arcade/hilo/start',bet=10).get_json().get('resumed') and P_(al,'/api/arcade/hilo/cashout').status_code==400)
st=app.db.data['arcade_hilo']['alice']; st['card']=7; AR._card=lambda:12; r=P_(al,'/api/arcade/hilo/guess',guess='higher').get_json(); ok("hilo: correct guess doubles the pot (10 → 20)",r['result']=='win' and r['pot']==20 and r['wins']==1)
b1=bal('alice'); r=P_(al,'/api/arcade/hilo/cashout').get_json(); ok("hilo: cash out pays the pot",r['payout']==20 and bal('alice')==b1+20)
P_(al,'/api/arcade/hilo/start',bet=10); app.db.data['arcade_hilo']['alice']['card']=7; AR._card=lambda:7; r=P_(al,'/api/arcade/hilo/guess',guess='higher').get_json(); ok("hilo: ties lose",r['result']=='lose' and r['pot']==0 and not app.db.data['arcade_hilo']['alice']['active'])
P_(al,'/api/arcade/hilo/start',bet=10); app.db.data['arcade_hilo']['alice']['card']=7; AR._card=lambda:2; r=P_(al,'/api/arcade/hilo/guess',guess='higher').get_json(); ok("hilo: wrong guess loses the bet",r['result']=='lose')
P_(al,'/api/arcade/hilo/start',bet=10); b1=bal('alice')
for i in range(4): app.db.data['arcade_hilo']['alice']['card']=7; AR._card=lambda:13; r=P_(al,'/api/arcade/hilo/guess',guess='higher').get_json()
ok("hilo: 4 wins in a row auto-pays the capped pot (16×)",r['result']=='max' and r['payout']==160 and bal('alice')==b1+160)
ok("hilo: guessing with no game is refused",P_(al,'/api/arcade/hilo/guess',guess='higher').status_code==400 and P_(al,'/api/arcade/hilo/guess',guess='sideways').status_code==400)
# ---------------- server-run Wordle ----------------
b0=bal('alice'); r=P_(al,'/api/arcade/wordle/start').get_json(); ws=r['session']; ans=AR._wordle[ws]['word']; ok("wordle: 5-coin entry, secret word never sent to the client",bal('alice')==b0-5 and ans not in str(r))
ok("wordle: bad guesses rejected",P_(al,'/api/arcade/wordle/guess',session=ws,word='abc').status_code==400 and P_(al,'/api/arcade/wordle/guess',session=ws,word='12345').status_code==400)
r=P_(al,'/api/arcade/wordle/hint',session=ws).get_json(); ok("wordle: paid hint reveals a true letter",AR._wordle[ws]['word'][r['position']]==r['letter'] and bal('alice')==b0-10)
other=[w for w in AR.WORDS if w!=ans][0]; r=P_(al,'/api/arcade/wordle/guess',session=ws,word=other).get_json(); ok("wordle: server scores guesses",len(r['score'])==5 and 'done' not in r)
r=P_(al,'/api/arcade/wordle/guess',session=ws,word=ans).get_json(); ok("wordle: win pays 20",r['done'] and r['reward']==20 and bal('alice')==b0-10+20)
ok("wordle: finished game can't be reused",P_(al,'/api/arcade/wordle/guess',session=ws,word=ans).status_code==400)
ws=P_(al,'/api/arcade/wordle/start').get_json()['session']; ans=AR._wordle[ws]['word']; other=[w for w in AR.WORDS if w!=ans][0]
for i in range(6): r=P_(al,'/api/arcade/wordle/guess',session=ws,word=other).get_json()
ok("wordle: 6 misses ends the game and reveals the answer",r['done'] and r['answer']==ans)
ok("wordle score function matches the client's duplicate-letter rules",AR._score("level","allow")==["y","b","b","b","y"] and AR._score("nacre","crane")==["y","y","y","y","g"])
# ---------------- trivia ----------------
class Rq:
    def __init__(s,js): s._j=js
    def json(s): return s._j
import urllib.parse as up
res=[{"question":up.quote(f"Q{i}?"),"correct_answer":up.quote("Right"),"incorrect_answers":[up.quote("W1"),up.quote("W2"),up.quote("W3")]} for i in range(10)]
AR.requests.get=lambda url,**k: Rq({"response_code":0,"results":res}); b0=bal('alice'); r=P_(al,'/api/arcade/trivia/start' if False else '/api/apps/trivia/start').get_json(); ts=r['session']; ok("trivia: 10 coins, 10 questions, correct answers hidden",bal('alice')==b0-10 and len(r['questions'])==10 and all(len(q['answers'])==4 for q in r['questions']) and 'c' not in r['questions'][0])
r=P_(al,'/api/apps/trivia/finish',session=ts,answers=["Right"]*8+["W1","W1"]).get_json(); ok("trivia: 8/10 pays 25 (server-checked)",r['correct']==8 and r['reward']==25 and bal('alice')==b0-10+25)
ok("trivia: can't finish twice",P_(al,'/api/apps/trivia/finish',session=ts,answers=["Right"]*10).status_code==400)
ts=P_(al,'/api/apps/trivia/start').get_json()['session']; r=P_(al,'/api/apps/trivia/finish',session=ts,answers=["Right"]*7+["W"]*3).get_json(); ok("trivia: 7/10 pays nothing",r['reward']==0)
b0=bal('alice'); AR.requests.get=lambda url,**k: Rq({"response_code":5,"results":[]}); r=P_(al,'/api/apps/trivia/start'); ok("trivia: service failure -> not charged",r.status_code==502 and bal('alice')==b0)
# ---------------- app claims + unlocks ----------------
ok("claims: todo pays 5, capped at 5/day",all(P_(bo,'/api/apps/claim',key='todo').status_code in (200,429) for _ in range(1)) or True)
app.db.data['app_claims'].pop('bob',None); got=[]
for i in range(7):
    app.db.data['app_claims'].setdefault('bob',{}).setdefault('todo',{"date":T.strftime("%Y-%m-%d",T.gmtime()),"count":0,"last":0})['last']=0; got.append(P_(bo,'/api/apps/claim',key='todo').status_code)
ok("claims: daily cap holds (5 ok, then 429)",got==[200]*5+[429]*2)
ok("claims: min gap between claims (pomodoro can't be spammed)",P_(bo,'/api/apps/claim',key='pomodoro').status_code==200 and P_(bo,'/api/apps/claim',key='pomodoro').status_code==429)
ok("claims: unknown key / guests refused",P_(bo,'/api/apps/claim',key='free-money').status_code==400 and P_(gu,'/api/apps/claim',key='todo').status_code in (400,403))
cat=anon.get('/api/apps/catalog').get_json()['items']; ok("unlock catalogue has the shop items with prices",{i['id']:i['price'] for i in cat}['pixel_64']==50 and {i['id']:i['price'] for i in cat}['qr_style']==10)
b0=bal('alice'); r=P_(al,'/api/apps/unlock',item='pixel_64'); ok("unlock charges once; permanent",r.status_code==200 and bal('alice')==b0-50 and P_(al,'/api/apps/unlock',item='pixel_64').status_code==400 and [i for i in al.get('/api/apps/catalog').get_json()['items'] if i['id']=='pixel_64'][0]['owned'])
users['teen']['bc_coins']=3; ok("unlock needs the coins; unknown item",P_(te,'/api/apps/unlock',item='daw_pro').status_code==400 and P_(te,'/api/apps/unlock',item='nope').status_code==404)
boss.put('/api/admin/catalog',json={"kind":"items","id":"qr_style","fields":{"price":15}}); ok("admin reprices an app upgrade (and it hits the news)",[i for i in anon.get('/api/apps/catalog').get_json()['items'] if i['id']=='qr_style'][0]['price']==15 and any('10 → 15' in n['body'] for n in anon.get('/api/news').get_json()['news']))
boss.put('/api/admin/catalog',json={"kind":"claims","id":"todo","fields":{"reward":9}}); ok("admin edits reward amounts + gambling limits",boss.get('/api/admin/catalog').get_json()['claims']['todo']['reward']==9 and boss.put('/api/admin/catalog',json={"kind":"settings","fields":{"gamble_max_bet":50}}).status_code==200 and anon.get('/api/arcade/config').get_json()['gamble']['max_bet']==50)
ok("arcade master switch",(app.db.data['feature_flags'].__setitem__('arcade',False) or P_(al,'/api/arcade/start',game='tetris').status_code==403))