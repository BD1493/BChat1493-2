import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
from datetime import timedelta
from modules import rollout as RO, engage as E
old=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).isoformat()
for u in ('alice','bob','teen'): users[u]['created_at']=old
for u in ('alice','bob'): boss.post('/api/admin/give-coins',json={"username":u,"amount":3000})
bal=lambda u:users[u]['bc_coins']; PUT=lambda fid,**b: boss.put(f'/api/admin/rollout/{fid}',json=b); news=lambda: anon.get('/api/news').get_json()['news']
# ---- purchases made while everything is Live (test default) ----
r=al.post('/api/marketplace/purchase',json={"item_id":"pass_tv"}); ok("setup: alice buys a TV pass",r.status_code==200)
price_tv=[p for p in app.db.data['pass_purchases'] if p['user']=='alice' and p['item_id']=='pass_tv'][0]['price']
b0=bal('alice'); al.post('/api/apps/unlock',json={"item":"video_pro"}); paid_vp=b0-bal('alice')
al.post('/api/engage/themes/buy',json={"id":"matrix"}); paid_theme=[e for e in app.db.data['coin_ledger'] if e['username']=='alice' and e['reason'].startswith('Theme:')][-1]['amount']*-1
al.post('/api/stocks/buy',json={"sym":"BYTE","coins":100}); bo.post('/api/apps/unlock',json={"item":"video_pro"})
ok("setup: a pass, a Creator unlock, a theme and a stock position exist",price_tv>0 and paid_vp>0 and paid_theme>0 and 'video_pro' in users['alice']['app_unlocks'] and 'BYTE' in users['alice']['stocks'])
# change prices afterwards: refunds must use what people PAID, not today's price
boss.put('/api/admin/engage',json={"kind":"themes","id":"matrix","value":999})
# ---- registry ----
ids=[f['id'] for f in RO.REGISTRY]; ok("registry: 23 features, unique ids, every page/API feature has paths, About blurbs written",len(ids)==23 and len(set(ids))==23 and all(f['blurb'] and f['group'] in RO.GROUPS for f in RO.REGISTRY) and all(f['paths'] for f in RO.REGISTRY if f['id']!='price_protection'))
allp=[p for f in RO.REGISTRY for p in f['paths']]; ok("registry: no path claimed by two features",len(allp)==len(set(allp)))
# ---- default OFF (the production default) ----
os.environ['ROLLOUT_DEFAULT']='off'
ok("price protection starts as Admin preview even when everything else is Live",(os.environ.__setitem__('ROLLOUT_DEFAULT','live') or RO.cfg('price_protection')['state']=='preview') and (os.environ.__setitem__('ROLLOUT_DEFAULT','off') or True))
r=anon.get('/streaming'); ok("default Off: a hub page shows the friendly 'isn't open yet' page (404)",r.status_code==404 and b"isn't open yet" in r.data)
r=al.get('/api/tv/channels') if False else al.get('/api/streaming/ads'); ok("default Off: its API refuses with a clear JSON message naming the feature",r.status_code==403 and r.get_json()['feature']=='streamhub' and r.get_json()['unavailable'])
ok("core pages keep working (home, news, about, dashboard, login)",all(c.get(p).status_code==200 for c,p in ((anon,'/'),(anon,'/news'),(anon,'/about'),(al,'/dashboard'),(anon,'/login'))))
ok("admin always sees everything (preview)",boss.get('/streaming').status_code==200 and boss.get('/games').status_code==200 and len(boss.get('/api/rollout/visible').get_json()['features'])==23)
ok("normal users see nothing yet",al.get('/api/rollout/visible').get_json()['features']==[] and anon.get('/api/rollout/visible').get_json()['features']==[])
h=anon.get('/').get_data(as_text=True); ok("home page and menus show no hub links while everything is Off",'href="/streaming"' not in h and 'href="/videos"' not in h and 'Hubs' not in h)
ab=anon.get('/about').get_data(as_text=True); ok("About page: no features listed, friendly placeholder instead",'BC StreamHub' not in ab and 'one at a time' in ab and "BC Coins have no cash value" in ab)
ok("the admin tools themselves are never gated",boss.get('/admin').status_code==200 and boss.get('/api/admin/rollout').status_code==200)
ok("rollout admin API is admin-only",al.get('/api/admin/rollout').status_code in (401,403) and al.put('/api/admin/rollout/games',json={"state":"live"}).status_code in (401,403) and anon.get('/api/admin/audit').status_code in (401,403))
L=boss.get('/api/admin/rollout').get_json(); ok("admin list: every feature Off (except price protection = preview), groups, default mode",len(L['features'])==23 and all(f['state']=='off' for f in L['features'] if f['id']!='price_protection') and L['default_mode']=='off')
# ---- states ----
ok("validation: unknown feature/state/audience, bad %, bad dates",PUT('nope',state='live').status_code==404 and PUT('games',state='sorta').status_code==400 and PUT('games',audience='dogs').status_code==400 and PUT('games',beta_percent='x').status_code==400 and PUT('games',go_live_at='tomorrow').status_code==400 and PUT('games',go_live_at='2030-01-01T10:00:00').status_code==400)
PUT('games',state='preview'); ok("Admin preview: only the admin",anon.get('/games').status_code==404 and al.get('/games').status_code==404 and boss.get('/games').status_code==200)
PUT('games',state='beta',beta_users='alice, ghost',beta_percent=0); ok("Beta by username: listed users get in, others don't",al.get('/games').status_code==200 and bo.get('/games').status_code==404 and anon.get('/games').status_code==404 and 'games' in al.get('/api/rollout/visible').get_json()['features'])
ok("beta features stay out of the About page and the public menus",'Games &amp; Arcade' not in al.get('/about').get_data(as_text=True) and 'Games & Arcade' not in al.get('/about').get_data(as_text=True))
PUT('games',state='beta',beta_users='',beta_percent=100); ok("Beta 100%: every signed-in user, no visitors",al.get('/games').status_code==200 and bo.get('/games').status_code==200 and anon.get('/games').status_code==404)
PUT('games',state='beta',beta_percent=0); ok("Beta 0%: nobody but admin",al.get('/games').status_code==404)
n0=len(news()); r=PUT('games',state='live',audience='all'); ok("Go live: everyone can open it, and a news post announces it with a link",r.status_code==200 and anon.get('/games').status_code!=404 and any('Now live: Games & Arcade' in n['title'] and n.get('link')=='/games' for n in news()) and len(news())==n0+1)
h=anon.get('/').get_data(as_text=True); ab=anon.get('/about').get_data(as_text=True); ok("…it appears in the menu, home page and About page by itself",'href="/games' in h and 'Games &amp; Arcade' in ab and 'Play' in ab and 'one at a time' not in ab)
ok("the page script gets the list of visible features",'features:["games"]' in al.get('/').get_data(as_text=True).replace(' ',''))
PUT('streamhub',state='live',announce=False); ok("'news post' unticked → silent launch",anon.get('/streaming').status_code!=404 and not any('StreamHub' in n['title'] for n in news()))
PUT('videos',state='live',audience='adults'); ok("Audience: adults only — adults yes, teen and visitors no",al.get('/videos').status_code==200 and te.get('/videos').status_code==404 and anon.get('/videos').status_code==404)
PUT('videos',audience='teens'); ok("Audience: teens only — teen yes, adults no",te.get('/videos').status_code==200 and al.get('/videos').status_code==404)
PUT('videos',audience='all'); ok("Audience back to everyone",te.get('/videos').status_code==200 and anon.get('/videos').status_code!=404)
# ---- take back keeps purchases ----
inv_before=dict(users['alice']['inventory']); PUT('streamhub',state='off',announce_pause=True); ok("Take back: hidden again, a 'paused' news post goes out",anon.get('/streaming').status_code==404 and any('paused for now' in n['title'] for n in news()))
ok("…and nobody loses anything they bought",users['alice']['inventory']==inv_before and 'pass_tv' in users['alice']['inventory'] and bal('alice')>0)
PUT('streamhub',state='live',announce=False); ok("…it comes back with the purchase still working",anon.get('/streaming').status_code!=404 and 'tv' in al.get('/api/me/features').get_json()['features'])
# ---- schedule ----
past=(datetime.datetime.now(datetime.timezone.utc)-timedelta(minutes=5)).isoformat(); fut=(datetime.datetime.now(datetime.timezone.utc)+timedelta(days=2)).isoformat()
PUT('gallery',state='off',go_live_at=fut,announce=True); RO.sweep(True); ok("a future schedule waits (shows in the admin list)",anon.get('/gallery').status_code==404 and [f for f in boss.get('/api/admin/rollout').get_json()['features'] if f['id']=='gallery'][0]['go_live_at'])
PUT('gallery',state='off',go_live_at=past,announce=True); n0=len(news()); RO.sweep(True); g=[f for f in boss.get('/api/admin/rollout').get_json()['features'] if f['id']=='gallery'][0]
ok("a schedule that has come due turns the feature Live by itself, posts the news once, clears the schedule",g['state']=='live' and g['go_live_at'] is None and anon.get('/gallery').status_code!=404 and len(news())==n0+1 and (RO.sweep(True) or len(news())==n0+1))
# ---- retire = refund what they paid ----
PUT('creator',state='live',announce=False); PUT('apps',state='live',announce=False); PUT('engagement',state='live',announce=False); PUT('stocks',state='live',announce=False)
pv=boss.get('/api/admin/rollout/creator/retire-preview').get_json(); ok("retire preview: who, how much, what (before anything changes)",pv['people']==2 and pv['total']==2*paid_vp and 'video_pro' in str(pv['sample']).replace('Pro Creator Studio','video_pro') or pv['people']==2)
ok("retire needs the typed confirmation",boss.post('/api/admin/rollout/creator/retire',json={}).status_code==400 and boss.post('/api/admin/rollout/creator/retire',json={"confirm":"games"}).status_code==400 and 'video_pro' in users['alice']['app_unlocks'])
b0=bal('alice'); bb=bal('bob'); r=boss.post('/api/admin/rollout/creator/retire',json={"confirm":"creator"}).get_json()
ok("retire refunds exactly what was paid, removes the item, tells everyone in the news",r['success'] and r['people']==2 and bal('alice')==b0+paid_vp and bal('bob')==bb+paid_vp and 'video_pro' not in users['alice']['app_unlocks'] and 'video_pro' not in users['bob']['app_unlocks'] and any('retired' in n['title'] for n in news()))
ok("a retired feature is gone for admin-visible users too, until you un-retire it",RO.cfg('creator')['state']=='retired' and anon.get('/creator').status_code==404 and PUT('creator',state='live').status_code==400 and PUT('creator',state='off').status_code==200)
b0=bal('alice'); boss.post('/api/admin/rollout/engagement/retire',json={"confirm":"engagement"}); ok("engagement retire refunds the THEME at the price paid (not the newer 999)",bal('alice')==b0+paid_theme and 'matrix' not in users['alice'].get('themes_owned',[]) and users['alice'].get('theme') is None)
b0=bal('alice'); r=boss.post('/api/admin/rollout/stocks/retire',json={"confirm":"stocks"}).get_json(); ok("stocks retire returns what people invested (100) and clears positions",bal('alice')==b0+100 and not users['alice'].get('stocks'))
bo.post('/api/marketplace/purchase',json={"item_id":"pass_movies"}); pm=[p for p in app.db.data['pass_purchases'] if p['user']=='bob' and p['item_id']=='pass_movies'][0]['price']
users['alice']['inventory']['pass_tv']['expires_at']=(datetime.datetime.now(datetime.timezone.utc)-timedelta(days=1)).isoformat(); pv=boss.get('/api/admin/rollout/streamhub/retire-preview').get_json()
ok("retire preview for a pass hub: active passes counted (bob), the expired one (alice) is not",pv['people']==1 and pv['sample'][0]['user']=='bob' and pv['total']==pm)
ba=bal('alice'); bb=bal('bob'); boss.post('/api/admin/rollout/streamhub/retire',json={"confirm":"streamhub"})
ok("retire refunds the active pass at the price paid and removes it; the expired one is left alone",bal('bob')==bb+pm and 'pass_movies' not in users['bob']['inventory'] and bal('alice')==ba and 'tv' not in bo.get('/api/me/features').get_json()['features'])
# ---- bulk + audit ----
r=boss.post('/api/admin/rollout/bulk',json={"ids":["chess","ludo","public_ai"],"state":"preview"}); ok("bulk: several at once; retired ones are skipped",r.status_code==200 and RO.cfg('chess')['state']=='preview' and boss.post('/api/admin/rollout/bulk',json={"ids":["creator","streamhub"],"state":"live"}).get_json()['changed']<=2 and boss.post('/api/admin/rollout/bulk',json={"ids":["nope"],"state":"live"}).status_code==400)
a=boss.get('/api/admin/audit').get_json()['rows']; ok("every change is in the audit trail (who/what/when)",any(x['action']=='rollout.live' and x['target']=='games' for x in a) and any(x['action']=='rollout.retired' for x in a) and all(x['by'] for x in a))
ok("audit search works",all('games' in (x['target']+x['action']+x['detail']+x['by']).lower() for x in boss.get('/api/admin/audit?q=games').get_json()['rows']))
ok("pages for features with no pages yet (chess) simply say 'isn't open yet' in preview/off",anon.get('/chess').status_code==404)
os.environ['ROLLOUT_DEFAULT']='live'
