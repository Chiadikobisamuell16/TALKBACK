import json,re,sys,concurrent.futures as c
from collections import Counter,defaultdict
import os; A=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))+"/"; sys.path.insert(0,A); import server as s
k=json.load(open(A+"course.json"))
plain=lambda p:re.sub(r"\[([^\]|]+)\|[^\]]+\]",r"\1",p)
W=[w for u in k["units"] for w in u["words"]]+[w for v in k["more"].values() for w in v]; have={w["word"].lower() for w in W}
texts=[x for t in k["talks"].values() for x in [t["open"]]+[g["answer"] for s_ in t["steps"] for g in s_["good"]]]+[plain(p) for u in k["units"] for p in u["story"]]+[x for w in W for x in [w["example"]]+[m["text"] for m in w.get("more",[])]]+[x for u in k["units"] for x in u.get("steps",[])]+[q["ask"] for u in k["units"] for q in u["questions"]]
names=set("mara rosa tomas paul ines sam voss hale edith clara viktor linden aldmouth halo arthur finn kit pip nell bell lucia crane reyl duarte sunday monday tuesday wednesday thursday dolores benny gil gerald norwick greta anton rask wolf ilse brandt keller kellers august lind lind's vera holm casper friday saturday".split())
seen=defaultdict(str)
for t in texts:
    for sent in re.findall(r"[^.!?]+[.!?]?",t):
        for w in re.findall(r"[A-Za-z][A-Za-z'’-]+",sent):
            l=w.lower().replace("’","'").strip("'-")
            if len(l)>1 and l not in have and l not in names and l not in seen: seen[l]=sent.strip()[:140]
print("words",len(seen))
R='''You write a small dictionary for B1 to C2 learners of English. For each word, give its most common general meaning, in very simple English, without using the word itself. If the word has two very common meanings, give both, separated by a semicolon. For a past form, a plural or an -ing form, explain the basic word. For a small grammar word or a contraction, say simply what it does or which words it stands for. Answer with one JSON object: the key is the word exactly as given, the value is a list of three strings: ["the basic form", "a simple sound guide for the basic form, with the stressed part in CAPITALS", "a short meaning, at most fourteen words, starting with a small letter, no full stop"]. Include every word.'''
def ask(b,model="claude-haiku-5-5"):
    import subprocess,tempfile
    for _ in range(3):
        d=subprocess.run([s.CLAUDE,"-p","--model",model,"--tools","","--setting-sources","","--strict-mcp-config","--disable-slash-commands","--no-session-persistence","--system-prompt",R],input=json.dumps(list(b),ensure_ascii=False),capture_output=True,text=True,timeout=110,cwd=tempfile.gettempdir())
        try: return json.loads(re.search(r"\{.*\}",d.stdout,re.S)[0],strict=False)
        except Exception: pass
    return {}
out=json.load(open(A+"web/glossary.json")); todo={w:x for w,x in seen.items() if w not in out}; print("new",len(todo),flush=True)
for rnd in range(3):
    items=list(todo.items()); B=[dict(items[i:i+60]) for i in range(0,len(items),60)]
    with c.ThreadPoolExecutor(6) as p:
        for r in p.map(ask,B):
            for w,v in r.items():
                if w in todo and isinstance(v,list) and len(v)==3 and all(isinstance(x,str) and x for x in v): out[w]=[x[:140] for x in v]
    todo={w:x for w,x in seen.items() if w not in out}; print("round",rnd+1,"left",len(todo),flush=True)
    if not todo: break
json.dump(out,open(A+"web/glossary.json","w"),ensure_ascii=False,separators=(",",":")); print("done",len(out),"missing",list(todo)[:20])
