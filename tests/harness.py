# Shared test harness: builds an isolated app instance (temp data dir) with an admin, 3 normal users (adult, adult, teen), a guest and an anonymous client.
# Suites do:  import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
import re, json, datetime, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # suites live in tests/py/
for k in ("ANTHROPIC_API_KEY", "AI_API_KEY"): os.environ.pop(k, None)
os.environ.update(FLASK_SECRET_KEY="test", ADMIN_SIGNUP_KEY="adminkey", DATA_DIR=os.environ.get("BCHAT_TEST_DATA", "/tmp/bchat_test_data"), STORAGE_BACKEND="file", ROLLOUT_DEFAULT="live", BCHAT_NO_RATELIMIT="1")   # tests start with every feature Live; s17 tests the real default (off)
sys.path.insert(0, ROOT); os.chdir(ROOT)
import app
from modules import assistant as A, media
P = lambda *a: print(*a, flush=True)
ok = lambda l, c: P(("PASS " if c else "FAIL ") + l)
def cap(cl):
    d = cl.get('/api/captcha/challenge').get_json(); m = re.match(r'(-?\d+) ([+-]) (-?\d+) = \?', d['question']); a, o, b = int(m[1]), m[2], int(m[3]); return d['token'], (a + b if o == '+' else a - b)
def signup(cl, **kw):
    t, a = cap(cl); base = dict(first_name='A', last_name='B', email='', username='u', birthdate='1985-01-01', password='password123', confirm_password='password123', recovery_phrase='r', captcha_token=t, captcha_answer=a); base.update(kw); return cl.post('/api/signup', json=base)
boss, al, bo, te, gu, anon = [app.app.test_client() for _ in range(6)]
signup(boss, username='boss', email='boss@x.com', admin_key='adminkey'); signup(al, username='alice', email='a@x.com'); signup(bo, username='bob', email='b@x.com'); signup(te, username='teen', birthdate='2011-01-01'); gu.post('/api/temp-account', json={'display_name': 'G', 'username': 'guest1', 'is_adult_declared': False})
users = app.db.data['users']

def ask(cl, q, ctx=None):
    A._hits.clear(); return cl.post('/api/ai/chat', json={"messages": [{"role": "user", "content": q}], **({"context": ctx} if ctx else {})}).get_json()
