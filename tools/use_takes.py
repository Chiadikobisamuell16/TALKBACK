"""Puts new takes into the app's recordings. Run: use_takes.py uk|us FOLDER (from record_words.py). All other sound stays the same."""
import glob, json, os, sys, wave
import numpy as np
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/data/"
acc, T = sys.argv[1], os.path.join(sys.argv[2], sys.argv[1]) + "/"
takes = json.load(open(T + "takes.json")); used = set()


def read(path):
    w = wave.open(path); y = np.frombuffer(w.readframes(w.getnframes()), "<i2"); w.close(); return y


for f in sorted(glob.glob(D + f"recordings-{acc}/*.json")):
    old = json.load(open(f))
    if not any(x[0] in takes for x in old): continue
    y = read(f[:-4] + "wav"); out, index, pos = [], [], 0
    for text, start, length in old:
        a = read(T + takes[text]["file"]) if text in takes else y[int(start * 24000):int((start + length) * 24000)]
        used.add(text); index.append([text, round(pos / 24000, 3), round(len(a) / 24000, 3)]); out += [a, np.zeros(2880, "<i2")]; pos += len(a) + 2880
    w = wave.open(f[:-4] + "new", "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(np.concatenate(out).astype("<i2").tobytes()); w.close()
    json.dump(index, open(f + ".new", "w"), ensure_ascii=False)
    os.replace(f[:-4] + "new", f[:-4] + "wav"); os.replace(f + ".new", f)
print(acc, "takes used", len(used & set(takes)), "of", len(takes))
