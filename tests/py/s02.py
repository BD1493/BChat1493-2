import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","harness.py")).read())
for q in ("what is the weather today","give me a pizza recipe","who won the football match"):
    r=ask(al,q); ok(f"unknown handled honestly: '{q}'",r['known'] is False and "don't know" in r['reply'])
un=boss.get('/api/admin/assistant').get_json()['unanswered']; ok("unknown questions are saved for the admin",{u['q'] for u in un}>={"what is the weather today","give me a pizza recipe"})
ask(al,"what is the weather today"); ok("repeat question is deduped and counted",[u for u in boss.get('/api/admin/assistant').get_json()['unanswered'] if u['q']=="what is the weather today"][0]['count']==2)
ok("greeting/thanks/bye",all(ask(al,x)['known'] for x in ("hi","hello there","thanks!","bye")))
ok("non-admin can't teach",al.post('/api/admin/assistant/qa',json={"title":"x","answer":"y"}).status_code==403)
ok("admin teaches a new answer (resolves unanswered)",boss.post('/api/admin/assistant/qa',json={"title":"What is the weather like?","keywords":"weather, rain, forecast","answer":"We live in the cloud, so it's always sunny here ☀","resolve":"what is the weather today"}).status_code==201)
r=ask(al,"what is the weather today"); ok("it now answers the taught question",r['known'] and 'sunny' in r['reply'])
ok("resolved question left the unanswered list",all(u['q']!="what is the weather today" for u in boss.get('/api/admin/assistant').get_json()['unanswered']))
qid=[e['id'] for e in boss.get('/api/admin/assistant').get_json()['qa'] if e['title']=="What is the weather like?"][0]
boss.put(f'/api/admin/assistant/qa/{qid}',json={"answer":"Updated: mostly digital clouds."}); ok("edit works",'digital clouds' in ask(al,"weather forecast please")['reply'])
boss.delete(f'/api/admin/assistant/qa/{qid}'); ok("delete works (back to unknown)",ask(al,"weather forecast please")['known'] is False)
ok("validation: needs title+answer",boss.post('/api/admin/assistant/qa',json={"title":"only title"}).status_code==400)
boss.post('/api/admin/assistant/reset'); ok("reset restores the built-in answers",len(boss.get('/api/admin/assistant').get_json()['qa'])>=30)
PAGE=("Captain Ahab stood upon the deck of the Pequod, scanning the horizon for the white whale. Ishmael watched him in silence, for the old man's obsession was a terrible thing to witness. "
      "The crew whispered of Moby Dick, the enormous whale that had taken the captain's leg. Starbuck, the first mate, feared that the voyage would end in catastrophe. "
      "Every sailor aboard the Pequod knew the legend, and every sailor trembled. The ocean stretched endlessly, indifferent to the captain's fury and the crew's anxiety.")
rc={"kind":"reading","title":"Moby Dick","text":PAGE}
r=ask(al,"Summarize this page",rc); ok("reading: extractive summary built from the page's own sentences",r['mode']=='builtin' and r['reply'].startswith("Key points") and any(w in r['reply'] for w in ("Ahab","Pequod","whale")))
kw=ask(al,"Key words",rc)['reply'].lower(); ok("reading: key words",'whale' in kw or 'captain' in kw or 'pequod' in kw)
ok("reading: names",all(n in ask(al,"Names on this page",rc)['reply'] for n in ("Ahab","Ishmael","Pequod")))
ok("reading: hard words + reading time",'catastrophe' in ask(al,"Hard words",rc)['reply'] and 'min' in ask(al,"Reading time",rc)['reply'])
class Resp:
    def __init__(s,code,js): s.status_code=code;s._j=js
    def json(s): return s._j
    def raise_for_status(s):
        if s.status_code>=400: raise A.requests.HTTPError()
A.requests.get=lambda url,**k: Resp(200,[{"meanings":[{"partOfSpeech":"noun","definitions":[{"definition":"a sudden great disaster"}]}]}]) if url.endswith("/catastrophe") else Resp(404,{})
ok("reading: 'define X' and 'what does X mean?' use the dictionary","sudden great disaster" in ask(al,"define catastrophe",rc)['reply'] and "disaster" in ask(al,"what does catastrophe mean?",rc)['reply'])
ok("reading: unknown word handled",'couldn\'t find' in ask(al,"define zzxxqq",rc)['reply'])
ok("reading context is ignored for logged-out users",'Key points' not in ask(anon,"Summarize this page",rc)['reply'])
boss.post('/api/admin/songs',json={"title":"Drift King","kind":"stream","url":"https://x.example/a","tags":"phonk,drift"}); boss.post('/api/admin/songs',json={"title":"Cowbell Night","kind":"stream","url":"https://x.example/b","tags":"phonk"})
media._rb=lambda path,params=None:[{"name":"Phonk Radio","url_resolved":"https://r.example/p","country":"Brazil"},{"name":"Insecure","url_resolved":"http://r.example/i"}]
mc={"kind":"music","title":"Drift King","tags":["phonk","drift"],"info":"stream","text":"Now playing"}
r=ask(al,"Suggest similar music",mc)['reply']; ok("music: similar = library songs + https radio, excluding itself",'Cowbell Night' in r and 'Phonk Radio' in r and 'Insecure' not in r and '• Drift King' not in r)
ok("music: about this track / genre",'Drift King' in ask(al,"Tell me about this song",mc)['reply'] and 'phonk' in ask(al,"What genre is this?",mc)['reply'])
ok("music: no tags -> helpful fallback",'genre chip' in ask(al,"Suggest similar music",{"kind":"music","title":"x","tags":[]})['reply'])
os.environ['ANTHROPIC_API_KEY']='k'; seen={}; A._call_llm=lambda system,msgs:(seen.update(s=system),"LLM says hi")[1]
r=ask(anon,"hello world question"); ok("optional key mode: LLM gets the taught Q&A as its facts",r['mode']=='ai' and 'Q: What are BC Coins?' in seen['s'])
A._call_llm=lambda s,m:(_ for _ in ()).throw(A.requests.RequestException()); r=ask(anon,"how do i sign up"); ok("LLM failure falls back to the built-in answer",r['mode']=='builtin' and r['known'])
os.environ.pop('ANTHROPIC_API_KEY'); A._hits.clear()
n=sum(anon.post('/api/ai/chat',json={"messages":[{"role":"user","content":"hi"}]}).status_code==429 for _ in range(15)); ok("anonymous rate limit kicks in",n>0)