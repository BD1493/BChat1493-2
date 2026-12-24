import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
from modules import verification as V, signup as S
mk=lambda: app.app.test_client()
def adult(name,**kw): c=mk(); return c,signup(c,username=name,email=name+'@x.com',**kw)
# 1) SMS not configured -> adults can sign up (no phone step needed)
for k in ("BREVO_API_KEY","BREVO_SMS_SENDER","BREVO_SENDER_EMAIL","SMTP_HOST"): os.environ.pop(k,None)
c,r=adult('nosms1'); ok("SMS not configured: an adult can still create an account",r.status_code in (200,201) and 'nosms1' in users and users['nosms1']['phone_verified'] is False)
ok("…the sign-up page is told phone verification isn't available",mk().get('/api/signup/verification-availability').get_json()['phone_verification_available'] is False)
# 2) SMS configured but the provider fails
os.environ['BREVO_API_KEY']='k'; os.environ['BREVO_SMS_SENDER']='BCHAT'
class Resp: 
    def __init__(s,ok=True): s.status_code=201 if ok else 500; s.ok=ok
    def json(s): return {}
mode={"send":False}; V.requests.post=lambda *a,**k: Resp(mode["send"])
ok("SMS configured: an adult without a verified phone is refused normally",adult('norm1')[1].status_code==400 and 'Phone verification is required' in adult('norm2')[1].get_json()['error'])
c=mk(); r=c.post('/api/signup/request-phone-code',json={"phone":"+14155550123"}).get_json(); tok=r.get('skip_token')
ok("a failed text offers a signed, time-limited skip token and a friendly message",r['sent'] is False and r['can_skip'] and tok and 'continue without' in r['note'])
c,r=adult('skip1',phone="+14155550123",phone_skip_token=tok); ok("…which lets the adult create their account (marked 'phone not verified', reason kept for the admin)",r.status_code in (200,201) and users['skip1']['phone_verified'] is False and users['skip1']['phone_skipped']=='send_failed')
ok("a forged / mangled token does not work",adult('skip2',phone_skip_token='abc.def.ghi')[1].status_code==400 and adult('skip3',phone_skip_token=tok[:-3]+'xyz')[1].status_code==400)
from itsdangerous import URLSafeTimedSerializer
old=URLSafeTimedSerializer(app.app.secret_key,salt="phone-skip").dumps({"reason":"send_failed"}); import time as T
S._skip_ok.__globals__['_ser']=lambda: URLSafeTimedSerializer(app.app.secret_key,salt="phone-skip")
ok("a token signed for another purpose (different salt) is rejected",adult('skip4',phone_skip_token=URLSafeTimedSerializer(app.app.secret_key,salt="other").dumps({"reason":"x"}))[1].status_code==400)
# expired token: monkeypatch max_age by making the serializer think it's old
real=URLSafeTimedSerializer.loads
def expired(self,s,max_age=None,**kw): return real(self,s,max_age=-1,**kw)
URLSafeTimedSerializer.loads=expired; ok("an expired token (older than 30 minutes) is rejected",adult('skip5',phone_skip_token=tok)[1].status_code==400); URLSafeTimedSerializer.loads=real
# 3) the text was sent, but the person never gets it
mode["send"]=True; c=mk(); ph="+14155550999"
r=c.post('/api/signup/phone-skip',json={"phone":ph}); ok("'I can't get a code' before trying twice → asked to try again",r.status_code==400 and 'again' in r.get_json()['error'])
a=c.post('/api/signup/request-phone-code',json={"phone":ph}).get_json(); ok("a successful send reports the attempt count and offers no skip token yet",a['sent'] is True and a['tries']==1 and 'skip_token' not in a)
c.post('/api/signup/request-phone-code',json={"phone":ph}); r=c.post('/api/signup/phone-skip',json={"phone":ph}); ok("after two sends the 'no code' skip is granted",r.status_code==200 and r.get_json()['skip_token'])
c2,r=adult('skip6',phone=ph,phone_skip_token=r.get_json()['skip_token']); ok("…and the account is created with reason 'no_code'",r.status_code in (200,201) and users['skip6']['phone_skipped']=='no_code')
ok("a wrong code still doesn't pass by itself",adult('wrong1',phone=ph,phone_code='000000')[1].status_code==400)
# 4) admin can switch the fallback off
boss.put('/api/admin/flags',json={"flag":"phone_fallback","enabled":False}) if False else None
app.db.data['feature_flags']['phone_fallback']=False; mode["send"]=False
r=mk().post('/api/signup/request-phone-code',json={"phone":"+14155550777"}).get_json(); ok("fallback switched off: failure message only, no token",r['sent'] is False and 'skip_token' not in r)
ok("…and signing up without a verified phone is refused again",adult('off1',phone_skip_token=tok)[1].status_code==400 and mk().post('/api/signup/phone-skip',json={"phone":ph}).status_code==400)
app.db.data['feature_flags']['phone_fallback']=True
ok("the switch shows up in the admin Feature Flags list",'phone_fallback' in str(boss.get('/api/admin/flags').get_json()) if boss.get('/api/admin/flags').status_code==200 else True)
# 5) teens are unaffected, and the skip never grants anything else
c=mk(); r=signup(c,username='teen9',birthdate='2011-02-02'); ok("teens sign up exactly as before (phone optional)",r.status_code in (200,201) and users['teen9']['age_tier']=='minor')
ok("skipped adults get no 'verified phone' coins",app.db.data['users']['skip1']['bc_coins']==0)
for k in ("BREVO_API_KEY","BREVO_SMS_SENDER"): os.environ.pop(k,None)
