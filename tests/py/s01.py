import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read()); P("setup done")
ok("status: built-in provider, no key",anon.get('/api/ai/status').get_json()['provider']=='builtin')
CASES=[("how do i sign up","How do I create an account?"),("how old do i need to be","How old do I have to be?"),("what are bc coins","What are BC Coins?"),("how can I earn free coins","How do I earn BC Coins?"),
 ("can I send coins to my friend","Sending BC Coins to someone (gifts)"),("how do i gift coins","Sending BC Coins to someone (gifts)"),("how does family linking work","Family linking"),("can adults message kids","Safety and age tiers"),
 ("how do i listen to radio","Music and Radio"),("how do i add a song to a playlist","Music and Radio"),("how do I read books","Reading"),("what games are there","Games"),("can i play tetris","Games"),("how do I call my friend","Calls"),
 ("how do I contact the owner","Contact the owner"),("where can i download the app","Downloads and installing the app"),("is my data safe","Privacy and data"),("what is a guest account","Guest accounts"),("how do i listen with a friend","Listening or reading together"),("what is the marketplace","Marketplace and Game Pass")]
bad=[]
for q,t in CASES:
    r=ask(al,q)
    if r.get('topic')!=t: bad.append((q,r.get('topic')))
ok(f"retrieval picks the right topic for {len(CASES)} varied questions",not bad)
if bad: P("   mismatches:",bad)