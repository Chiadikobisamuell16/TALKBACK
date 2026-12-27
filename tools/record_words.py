"""Records every single word of the course with the full voice, and keeps the take that a speech recognizer understands best.

Run: data/voices/env/bin/python tools/record_words.py uk|us FOLDER [word ...]
It writes FOLDER/<accent>/<number>.wav and takes.json. It does not change the recordings of the app.
"""
import difflib, json, os, re, subprocess, sys, time, wave
import numpy as np, onnxruntime as o
from kokoro_onnx import Kokoro
A = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/"; D = A + "data/"
acc, T = sys.argv[1], os.path.join(sys.argv[2], sys.argv[1]) + "/"; os.makedirs(T, exist_ok=True)
VOICE, LANG, FIRST = ("bf_emma", "en-gb", 1.05) if acc == "uk" else ("af_bella", "en-us", .95)
FIRST = float(os.environ.get("SPEED", FIRST))  # SPEED=1.2 tries other speeds for words that are still not clear
so = o.SessionOptions(); so.intra_op_num_threads = 4
K = Kokoro.from_session(o.InferenceSession(D + "voices/kokoro.onnx", so, providers=["CPUExecutionProvider"]), D + "voices/voices.bin")
c = json.load(open(A + "course.json"))
words = sys.argv[3:] or list(dict.fromkeys([w["word"] for u in c["units"] for w in u["words"]] + [w["word"] for v in c["more"].values() for w in v]))
SR = 24000


def trim(a):
    loud = np.where(np.abs(a) > np.abs(a).max() * .02)[0]
    a = a[max(0, loud[0] - int(SR * .04)):loud[-1] + int(SR * .12)].copy()
    n = int(SR * .01); a[:n] *= np.linspace(0, 1, n); a[-n:] *= np.linspace(1, 0, n)
    return a


def last_part(a):  # what comes after the longest pause
    e = np.array([np.abs(a[i:i + 240]).max() for i in range(0, len(a) - 240, 240)]) > np.abs(a).max() * .03
    on = np.where(e)[0]; gaps = [(on[i + 1] - on[i], on[i + 1]) for i in range(len(on) - 1)]
    g = max(gaps, default=(0, 0))
    return a[max(0, g[1] * 240 - 960):] if g[0] >= 8 else None


def take(word, how, speed):
    text = {"stop": word + ".", "plain": word, "twice": f"{word}. {word}.", "say": f"The next word is: {word}."}[how]
    a, sr = K.create(text, voice=VOICE, speed=speed, lang=LANG); a = np.asarray(a, dtype=float).squeeze()
    if a.ndim != 1 or len(a) < SR * .2: return None
    if how in ("twice", "say"):
        a = last_part(a)
        if a is None: return None
    a = trim(a)
    return a * min(.095 / np.sqrt(np.mean(a[np.abs(a) > np.abs(a).max() * .02] ** 2)), .97 / np.abs(a).max())  # the same loudness for every word


def save(a, path, rate=SR):
    if rate != SR: a = np.interp(np.arange(int(len(a) * rate / SR)) * SR / rate, np.arange(len(a)), a)
    f = wave.open(path, "wb"); f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate); f.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes()); f.close()


def sounds(text):
    return re.sub(r"[^a-zæðŋɐɑɒɔəɚɛɜɡɪɹʃʊʌʒθɾᵻ]", "", K.tokenizer.phonemize(text.strip(" .!?\"'"), LANG).lower()) if re.search("[a-z]", text.lower()) else ""


def listen(paths):
    for i in range(0, len(paths), 100):
        subprocess.run(["/opt/homebrew/bin/whisper-cli", "-m", D + "whisper.bin", "-nt", "-np", "-l", "en", "-t", "4", "-otxt"] + paths[i:i + 100], capture_output=True)
    return [open(p + ".txt").read().strip() if os.path.exists(p + ".txt") else "" for p in paths]


best = {}; t0 = time.time(); silence = np.zeros(SR // 2)
rounds = [[("stop", FIRST)], [("stop", FIRST + .1), ("plain", FIRST)], [("say", FIRST), ("twice", FIRST)], [("stop", FIRST - .1), ("say", FIRST - .1), ("plain", FIRST + .1), ("twice", FIRST - .1)]]
for n, tries in enumerate(rounds):
    left = [w for w in words if w not in best or best[w]["match"] < .999]; made = []
    for w in left:
        for how, speed in tries:
            try: a = take(w, how, speed)
            except ValueError: a = None
            if a is None: continue
            p = f"{T}t{words.index(w):03}-{how}-{speed:.2f}.wav"; save(np.concatenate([silence, a, silence]), p, 16000); made.append((w, a, p, how, speed))
    for (w, a, p, how, speed), h in zip(made, listen([m[2] for m in made])):
        m = difflib.SequenceMatcher(None, sounds(w), sounds(h)).ratio()
        if w not in best or m > best[w]["match"]:
            best[w] = {"match": m, "heard": h, "how": how, "speed": round(speed, 2), "file": f"{words.index(w):03}.wav"}; save(a, T + best[w]["file"])
    json.dump(best, open(T + "takes.json", "w"), indent=1)
    print(acc, "round", n + 1, "tried", len(left), "still not clear", sum(b["match"] < .999 for b in best.values()), "after", round(time.time() - t0), "s", flush=True)
print("; ".join(f"{w} -> {b['heard']} ({b['match']:.2f})" for w, b in best.items() if b["match"] < .999))
