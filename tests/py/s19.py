import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
import time as T
from modules import security as SEC
old=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).isoformat()
for u in ('alice','bob','teen'): users[u]['created_at']=old
os.environ.pop('BCHAT_NO_RATELIMIT',None)                          # these tests exercise the real protection
H=lambda ip,**k: {"X-Forwarded-For":ip,**k}
def login(ident,pw,ip,totp=None):
    c=app.app.test_client(); t,a=cap(c); b={"identifier":ident,"password":pw,"captcha_token":t,"captcha_answer":a}
    if totp: b["totp"]=totp
    return c,c.post('/api/login',json=b,headers=H(ip))
S=lambda **b: boss.put('/api/admin/security/settings',json=b)
ok("settings defaults are sensible and shown to the admin",boss.get('/api/admin/security/overview').get_json()['settings']['rate_per_min']==240 and boss.get('/api/admin/security/overview').get_json()['settings']['lockdown']=='off')
ok("security admin API is admin-only",al.get('/api/admin/security/overview').status_code in (401,403) and al.put('/api/admin/security/settings',json={}).status_code in (401,403) and anon.post('/api/admin/security/logout-everyone').status_code in (401,403) and al.post('/api/admin/security/2fa/setup').status_code in (401,403))
ok("settings are validated (range, unknown key, bad lockdown, bad allow-list)",S(rate_per_min=5).status_code==400 and S(rate_per_min='x').status_code==400 and S(nope=1).status_code==400 and S(lockdown='panic').status_code==400 and S(allowlist=['x'*80]).status_code==400)
S(rate_per_min=30,auth_per_min=5)
# ---- rate limiting ----
codes=[anon.get('/api/news',headers=H('198.51.100.7')).status_code for _ in range(34)]
ok("rate limit: the first 30 requests in a minute pass, the rest get a polite 429",codes[:30]==[200]*30 and set(codes[30:])=={429})
r=anon.get('/api/news',headers=H('198.51.100.7')); ok("…with a friendly message the page can show",r.get_json()['rate_limited'] is True and 'slow down' in r.get_json()['error'])
ok("…other visitors are unaffected, static files and admins are exempt",anon.get('/api/news',headers=H('198.51.100.8')).status_code==200 and anon.get('/static/js/fx.js',headers=H('198.51.100.7')).status_code==200 and boss.get('/api/news',headers=H('198.51.100.7')).status_code==200)
cc=[anon.get('/api/captcha/challenge',headers=H('198.51.100.9')).status_code for _ in range(7)]; ok("login/sign-up endpoints have a stricter limit (5 a minute)",cc[:5]==[200]*5 and 429 in cc[5:])
S(allowlist='198.51.100.50, 203.0.113.99'); ok("allow-listed IPs are never rate-limited",all(anon.get('/api/news',headers=H('198.51.100.50')).status_code==200 for _ in range(40)))
ok("sustained flooding gets the IP auto-banned for an hour (and logged)",(lambda: [anon.get('/api/news',headers=H('198.51.100.60')) for _ in range(75)] and app.db.is_ip_banned('198.51.100.60'))() and app.db.data['banned_ips']['198.51.100.60']['banned_by']=='system-auto-flood' and any(e['type']=='auto_banned_flood' for e in app.db.data['security_log']))
S(rate_per_min=240,auth_per_min=30)
# ---- automatic escalation for attack-style traffic ----
ip='192.0.2.10'
for q in ("' OR 1=1--","union select password from users","1; drop table users"): anon.get('/api/news?q='+q,headers=H(ip))
ok("three injection attempts from one IP → automatic temporary ban (6 h), logged as automatic",app.db.is_ip_banned(ip) and app.db.data['banned_ips'][ip]['banned_by']=='system-auto-threats')
ok("…and the banned IP is turned away from then on",anon.get('/api/news',headers=H(ip)).status_code==403 and anon.get('/',headers=H(ip)).status_code==302 and anon.get('/banip',headers=H(ip)).status_code==200)
app.db.data['banned_ips'].pop(ip); 
for q in ("' OR 1=1--","union select 1","1; drop table x"): anon.get('/api/news?q='+q,headers=H(ip))
h=T.time(); exp=datetime.datetime.fromisoformat(app.db.data['banned_ips'][ip]['expires_at']); left=(exp-datetime.datetime.now(datetime.timezone.utc)).total_seconds()/3600
ok("repeat offenders get longer bans (second offence = 24 h)",22<left<=24.1)
r=anon.get('/',headers=H('192.0.2.11',**{"User-Agent":"sqlmap/1.7.2#stable (https://sqlmap.org)"})); ok("a known hacking tool is banned straight away",app.db.is_ip_banned('192.0.2.11'))
for q in ("' OR 1=1--","union select 1","1; drop table x"): anon.get('/api/news?q='+q,headers=H('203.0.113.99'))
ok("allow-listed IPs are logged but never auto-banned",not app.db.is_ip_banned('203.0.113.99'))
for _ in range(4): al.post('/api/engage/event',json={"key":"visit_news","note":"<script>alert(1)</script> union select 1 drop table x"},headers=H('192.0.2.13'))
ok("code or SQL that people type/upload (request BODIES) is logged but never causes a ban — developers and students are safe",not app.db.is_ip_banned('192.0.2.13') and any(e['ip']=='192.0.2.13' and e['type'].endswith('_attempt') for e in app.db.data['security_log']))
anon.get('/api/news?x=<script>alert(1)</script>',headers=H('192.0.2.12')); anon.get('/api/news?x=../../etc/passwd',headers=H('192.0.2.12')); ok("one stray odd request does not ban anybody (below the threshold)",not app.db.is_ip_banned('192.0.2.12'))
# ---- per-account login lock ----
S(login_lock_after=3,login_lock_minutes=10); SEC.unlock_all()
for i in range(3): login('alice','wrong-password',f'192.0.2.{20+i}')
c,r=login('alice','password123','192.0.2.30'); ok("after 3 wrong passwords (from 3 different IPs) the account locks — even the right password is refused for now",r.status_code==429 and r.get_json()['locked'] and 'minute' in r.get_json()['error'])
ok("a different account is not affected",login('bob','password123','192.0.2.31')[1].status_code==200)
ok("the admin sees the locked account and can unlock it",'alice' in boss.get('/api/admin/security/overview').get_json()['locked_accounts'] and boss.post('/api/admin/security/unlock-accounts').status_code==200 and login('alice','password123','192.0.2.32')[1].status_code==200)
ok("a locked-account event is in the security log",any(e['type']=='account_locked' for e in app.db.data['security_log']))
S(login_lock_after=8,login_lock_minutes=15)
# ---- admin two-factor ----
r=boss.post('/api/admin/security/2fa/setup').get_json(); sec=r['secret']; ok("2FA setup returns a key and an otpauth link",len(sec)>=16 and r['uri'].startswith('otpauth://totp/B-Chat1493:boss?secret='))
ok("a wrong code doesn't turn it on",boss.post('/api/admin/security/2fa/enable',json={"code":"000000"}).status_code==400 and not users['boss'].get('totp_enabled'))
code=SEC._totp(sec); e=boss.post('/api/admin/security/2fa/enable',json={"code":code}).get_json(); backups=e['backup_codes']; ok("the right code turns it on and shows 8 one-time backup codes",e['success'] and len(backups)==8 and users['boss']['totp_enabled'] and all(len(b)==8 for b in backups) and backups[0] not in str(users['boss']['totp_backup']))
c,r=login('boss','password123','192.0.2.40'); ok("admin login now asks for the authenticator code",r.status_code==401 and r.get_json()['needs_totp'])
c,r=login('boss','password123','192.0.2.40',totp='123456'); ok("a wrong code is refused",r.status_code==401 and 'isn\'t right' in r.get_json()['error'])
users['boss']['totp_last']=0; c,r=login('boss','password123','192.0.2.40',totp=SEC._totp(sec)); ok("the right code logs in",r.status_code==200)
c,r=login('boss','password123','192.0.2.40',totp=SEC._totp(sec)); ok("the same code can't be used twice (no replay)",r.status_code==401)
c,r=login('boss','password123','192.0.2.41',totp=backups[0]); ok("a backup code works once…",r.status_code==200); c,r=login('boss','password123','192.0.2.41',totp=backups[0]); ok("…and not again",r.status_code==401)
ok("ordinary users never see a code prompt",login('bob','password123','192.0.2.42')[1].status_code==200)
ok("turning it off needs a current code",boss.post('/api/admin/security/2fa/disable',json={"code":"000000"}).status_code==400)
users['boss']['totp_last']=0; ok("…and then login is back to normal",boss.post('/api/admin/security/2fa/disable',json={"code":SEC._totp(sec)}).status_code==200 and not users['boss'].get('totp_enabled') and login('boss','password123','192.0.2.43')[1].status_code==200)
# ---- lockdown + log everyone out ----
S(lockdown='signups'); ok("lockdown 'signups': new accounts and uploads are paused (503), everything else works",anon.post('/api/signup',json={}).status_code==503 and al.post('/api/engage/event',json={"key":"visit_news"}).status_code!=503 and anon.get('/').status_code==200)
S(lockdown='readonly'); ok("lockdown 'readonly': writes are paused for normal users; reading, login and admins still work",al.get('/api/news').status_code==200 and al.get('/').status_code==200)
r=al.post('/api/bottle/send',json={"text":"hello there friend"}); ok("…a normal user's write is refused with a clear message",r.status_code==503 and r.get_json()['lockdown'])
ok("…admins and the login page are unaffected",boss.post('/api/admin/rollout/bulk',json={"ids":["games"],"state":"live"}).status_code==200 and login('bob','password123','192.0.2.44')[1].status_code==200 and al.get('/api/news').status_code==200)
S(lockdown='off'); ok("lockdown off → back to normal",al.post('/api/bottle/send',json={"text":"hello there friend 2"}).status_code!=503)
ok("every admin security action is in the audit trail",all(any(x['action']==a for x in boss.get('/api/admin/audit').get_json()['rows']) for a in ('security.lockdown','security.2fa_enabled','security.2fa_disabled','security.settings')))
ac,_=login('alice','password123','192.0.2.45'); ok("(setup) alice is logged in",ac.get('/api/me/features').status_code==200 and ac.get('/dashboard').status_code==200)
r=boss.post('/api/admin/security/logout-everyone'); ok("'Log everyone out' signs out every normal session, but not the admin who pressed it",r.status_code==200 and ac.get('/dashboard').status_code in (302,401) and boss.get('/admin').status_code==200)
ok("people can simply log in again afterwards",login('alice','password123','192.0.2.46')[1].status_code==200)
# ---- overview, headers ----
o=boss.get('/api/admin/security/overview').get_json(); ok("overview: counters, event types, top offenders, active (automatic) bans, check-up list",o['counters']['rate_limited']>0 and o['counters']['auto_bans']>=3 and 'sql_injection_attempt' in o['by_type'] and any(t[0]==ip for t in o['top_ips']) and any(b['auto'] for b in o['bans']) and len(o['checkup'])>=8)
ok("check-up flags the things that matter (default admin key, no 2FA)",any(c['name'].startswith('Admin sign-up key') and not c['ok'] for c in o['checkup']) and any('two-factor' in c['name'] and not c['ok'] for c in o['checkup']))
r=anon.get('/'); ok("security headers: nosniff, frame protection, referrer policy, permissions policy (camera/mic only for us)",r.headers['X-Content-Type-Options']=='nosniff' and r.headers['X-Frame-Options']=='SAMEORIGIN' and r.headers['Referrer-Policy']=='strict-origin-when-cross-origin' and 'camera=(self)' in r.headers['Permissions-Policy'] and 'Strict-Transport-Security' not in r.headers)
os.environ['FLASK_ENV']='production'; ok("HSTS is added in production",'max-age=31536000' in anon.get('/').headers.get('Strict-Transport-Security','')); os.environ.pop('FLASK_ENV')
os.environ['BCHAT_NO_RATELIMIT']='1'
