"""Records what is new in the course, in both accents. Sound that already exists is used again."""
import json,re,sys,time,wave,os,numpy as np,onnxruntime as o
from kokoro_onnx import Kokoro
A=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))+"/"; D=A+"data/"
so=o.SessionOptions(); so.intra_op_num_threads=2
K=Kokoro.from_session(o.InferenceSession(D+"voices/int8.onnx",so,providers=["CPUExecutionProvider"]),D+"voices/voices.bin"); F=[]; A_=A; 
def make(x,us):
    one=" " not in x; v,l=("af_bella","en-us") if us else ("bf_emma","en-gb")
    for full in ((True,) if one else (False,True)): # the small voice adds extra sounds to single words
        if full and not F: F.append(Kokoro.from_session(o.InferenceSession(D+"voices/kokoro.onnx",so,providers=["CPUExecutionProvider"]),D+"voices/voices.bin"))
        for t in ((x+".",x) if one else (x,)):
            try:
                a,sr=(F[0] if full else K).create(t,voice=v,speed=(.95 if us else 1.05) if one else .92,lang=l); a=np.asarray(a).squeeze()
                if a.ndim==1 and len(a)>sr*.25 and np.abs(a).max()>.02:
                    if one: # no long silence at the end
                        loud=np.where(np.abs(a)>np.abs(a).max()*.02)[0]; a=a[max(0,loud[0]-int(sr*.04)):loud[-1]+int(sr*.12)]
                    return a,sr
            except ValueError: pass
    raise SystemExit("no sound for "+x)

c=json.load(open(A+"course.json")); pack={}
story=lambda u:"".join(re.sub(r"\[([^\]|]+)\|[^\]]+\]",r"\1",p)+" " for p in u["story"])
for u in c["units"]: pack[u["id"]]=[story(u)]+[x for w in u["words"] for x in (w["word"],w["example"])]
E=[x["text"] for u in c["units"] for w in u["words"] for x in w.get("more",[])]+[x["text"] for v in c["more"].values() for w in v for x in w.get("more",[])]
for i in range(0,len(E),40): pack[f"again-{i//40+1:02}"]=E[i:i+40]
t0=time.time(); part,parts=int(sys.argv[1]),int(sys.argv[2])
jobs=[(us,n) for n in pack for us in (False,True)][part::parts]
for us,n in jobs:
    out_dir=D+("recordings-us/" if us else "recordings-uk/"); have={}
    if os.path.exists(out_dir+n+".json"):
        old=json.load(open(out_dir+n+".json"))
        if [x[0] for x in old]==pack[n]: continue
        w=wave.open(out_dir+n+".wav"); y0=np.frombuffer(w.readframes(w.getnframes()),"<i2")/32767; w.close(); have={x:y0[int(s*24000):int((s+l)*24000)] for x,s,l in old}
    out=[];idx=[];pos=0
    for x in pack[n]:
        a=have[x] if x in have else make(x,us)[0]
        idx.append([x,round(pos/24000,3),round(len(a)/24000,3)]); gap=np.zeros(2880); out+=[a,gap]; pos+=len(a)+2880
    y=np.concatenate(out); w=wave.open(out_dir+n+".wav","wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes((np.clip(y,-1,1)*32767).astype("<i2").tobytes()); w.close()
    json.dump(idx,open(out_dir+n+".json","w"),ensure_ascii=False); print("US" if us else "UK",n,round(len(y)/24000),"s of speech after",round(time.time()-t0),"s",flush=True)
print("part",part,"done")
