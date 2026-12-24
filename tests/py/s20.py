import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
from modules import pricing as PR, rollout as RO
old=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).isoformat()
for u in ('alice','bob','teen'): users[u]['created_at']=old
for u in ('alice','bob'): boss.post('/api/admin/give-coins',json={"username":u,"amount":3000})
news=lambda: anon.get('/api/news').get_json()['news']; bal=lambda u:users[u]['bc_coins']
CAT=lambda key,iid,**f: boss.put('/api/admin/catalog',json={"kind":key,"id":iid,"fields":f})
def newest(sub): return next((n for n in news() if sub in n['title']),None)
ok("the first admin edit sets the baseline silently (nothing is announced for existing prices)",boss.put('/api/admin/economy-settings',json={"daily_cap":500}).status_code==200 and not any(n['title'].startswith(('📉','📈','🆕')) for n in news()))
r=boss.get('/api/admin/prices').get_json(); keys={x['key'] for x in r['rows']}; ok("the price desk lists every priced thing: shop items, upgrades, arcade fees, themes, avatar items, pet shop, fees & settings",len(r['rows'])>100 and {'item:pass_tv','unlock:video_pro','arcade:helix','theme:matrix','setting:gacha_cost','setting:stock_fee','pet:hat:crown'}<=keys and not any(x['value'] is None for x in r['rows']))
# --- purchases so we can test protection later ---
al.post('/api/apps/unlock',json={"item":"video_pro"}); paid=[e for e in app.db.data['coin_ledger'] if e['username']=='alice' and e['reason'].startswith('Unlocked:')][-1]['amount']*-1
al.post('/api/marketplace/purchase',json={"item_id":"pass_tv"}); pt=[p for p in app.db.data['pass_purchases'] if p['user']=='alice' and p['item_id']=='pass_tv'][0]['price']
# --- drops / rises ---
CAT('items','video_pro',price=60); n=newest('Price drop: Video Editor'); ok("an upgrade price DROP is announced: 📉 title, 'old → new BC Coins (−x%)'",n and n['title'].startswith('📉') and f"{paid} → 60 BC Coins" in n['body'] and '−' in n['body'].replace('-','−') and n['body'].endswith('%)'))
CAT('arcade','survivors',fee=15); n=newest('Horde Survivors'); ok("an arcade fee RISE is announced: 📈",n and n['title'].startswith('📈') and '10 → 15' in n['body'])
boss.put('/api/admin/engage',json={"kind":"themes","id":"matrix","value":250}); n=newest('Matrix'); ok("themes/avatar/pet edits are announced by the same watcher",n and n['title'].startswith('📉') and '300 → 250' in n['body'])
boss.put('/api/admin/appsx',json={"key":"stock_fee_percent","value":3}); n=newest('Stock market fee'); ok("percentage fees read naturally: 'Fee change … 2% → 3%'",n and n['title'].startswith('Fee change') and n['body']=='2% → 3%')
boss.put('/api/admin/appsx',json={"key":"gacha_cost","value":10}); ok("Gacha pull cost drop → announced",newest('Gacha pull cost')['body'].startswith('20 → 10'))
boss.put('/api/admin/marketplace-items/pass_movies',json={"price":120}); n=newest('Price drop: '+app.db.data['marketplace_items']['pass_movies']['name']); ok("shop items/passes edited in the Items tab are announced (and the old duplicate post is gone)",n and sum(1 for x in news() if x['title']==n['title'])==1)
r=boss.post('/api/admin/marketplace-items',json={"name":"Golden Cap","description":"x","price":40,"category":"cosmetic"}); ok("a brand-new shop item gets a 🆕 post",r.status_code in (200,201) and newest('New in the shop: Golden Cap') is not None)
n0=len(news()); boss.put('/api/admin/marketplace-items/pass_movies',json={"price":120}); ok("saving the same price again announces nothing",len(news())==n0)
# --- quick repeat edits are merged ---
CAT('items','dev_pro',price=45); CAT('items','dev_pro',price=40); posts=[x for x in news() if 'DevLab' in x['title'] and x['title'].startswith('📉')]; ok("two quick edits of one price make ONE post that shows first old → latest new",len(posts)==1 and posts[0]['body'].startswith('50 → 40'))
orig=app.db.data['app_catalog']['items'].get('dev_pro'); CAT('items','dev_pro',price=50); ok("changing it back to the original within minutes removes the post (no noise)",not [x for x in news() if 'DevLab' in x['title'] and x['title'].startswith('📉')])
# --- silent edits + switch ---
n0=len(news()); boss.put('/api/admin/catalog',json={"kind":"items","id":"graph_pro","fields":{"price":24}},headers={"X-Silent-Price":"1"}); ok("silent edits (typo fixes) post nothing but are still recorded",len(news())==n0 and any(h['silent'] for h in app.db.data['price_history']['unlock:graph_pro']) and any(x['action']=='price.change' and 'silent' in x['detail'] for x in boss.get('/api/admin/audit').get_json()['rows']))
ok("the news switch can be turned off (history continues)",boss.put('/api/admin/prices/settings',json={"price_news":0}).status_code==200 and (CAT('items','meme_pack',price=20) and len(news())==n0 and app.db.data['price_history']['unlock:meme_pack'][-1]['new']==20))
boss.put('/api/admin/prices/settings',json={"price_news":1})
ok("price desk: history per price, recent changes, validation, admin only",any(len(x['history'])>=1 for x in boss.get('/api/admin/prices').get_json()['rows'] if x['key']=='unlock:video_pro') and len(boss.get('/api/admin/prices').get_json()['changes'])>3 and boss.put('/api/admin/prices/settings',json={"protection_days":0}).status_code==400 and boss.put('/api/admin/prices/settings',json={"protection_days":"x"}).status_code==400 and al.get('/api/admin/prices').status_code in (401,403) and al.put('/api/admin/prices/settings',json={}).status_code in (401,403))
# --- price protection: starts in Admin preview = dry run only ---
ok("price protection starts as Admin preview",RO.cfg('price_protection')['state']=='preview')
b0=bal('alice'); CAT('items','video_pro',price=40); pr=boss.get('/api/admin/prices').get_json()['protection']
ok("in preview a drop only LOGS what would be refunded — nobody's coins move",bal('alice')==b0 and any(x['user']=='alice' and x['refund']==paid-40 and not x['applied'] for x in pr['log']) and pr['would_refund']>=paid-40)
ok("…and the drop news does not promise a refund yet",'difference back' not in newest('Price drop: Video').get('body',''))
boss.put('/api/admin/rollout/price_protection',json={"state":"live","announce":False}); b0=bal('alice'); CAT('items','video_pro',price=30); n=newest('Price drop: Video')
ok("once live, recent buyers are refunded the difference automatically (paid-or-effective price → new price)",bal('alice')==b0+(paid-30) and 'difference back' in n['body'])
b0=bal('alice'); CAT('items','video_pro',price=25); ok("a further drop refunds only the extra difference (never the same coins twice)",bal('alice')==b0+5)
b0=bal('alice'); CAT('items','video_pro',price=35); CAT('items','video_pro',price=35); ok("a price RISE refunds nothing",bal('alice')==b0)
b0=bal('alice'); boss.put('/api/admin/marketplace-items/pass_tv',json={"price":pt-100}); ok("passes are protected too (price paid vs new price)",bal('alice')==b0+100)
b0=bal('bob'); CAT('items','video_pro',price=10); ok("people who never bought it get nothing",bal('bob')==b0)
for p in app.db.data['pass_purchases']:
    if p['user']=='alice' and p['item_id']=='pass_tv': p['at']=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=30)).isoformat()
b0=bal('alice'); boss.put('/api/admin/marketplace-items/pass_tv',json={"price":pt-150}); ok("purchases older than the protection window (7 days) aren't refunded",bal('alice')==b0)
boss.put('/api/admin/rollout/price_protection',json={"state":"beta","beta_users":"bob","beta_percent":0,"announce":False}); bo.post('/api/apps/unlock',json={"item":"surv_hp"}); al.post('/api/apps/unlock',json={"item":"surv_hp"}); ba=bal('alice'); bb=bal('bob'); CAT('items','surv_hp',price=30)
ok("beta mode applies only to the beta users (bob yes, alice no — alice's shows as dry-run)",bal('bob')==bb+30 and bal('alice')==ba)
