"""Makes the recordings for the Sounds page: real people from Wikimedia Commons, slowly and at normal speed.

Run it with the voices' Python (it has numpy). It reads data/sounds and writes sounds/uk.mp4, sounds/us.mp4 and sounds/index.json.
"""
import json
import os
import subprocess
import wave

import numpy as np

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW, OUT, RATE = os.path.join(APP, "data/sounds/raw"), os.path.join(APP, "sounds"), 32000
SLOW = .78  # slower than this, the voice stops sounding like a person
START = {"uk-dog": .165}  # this person says "a dog": leave out the "a"
# The vowel alone comes from the same person who says the word: where it is steady, in seconds, and how long it becomes.
VOWELS = {
    "uk": {"ii": ("tea", .14, .28, .5), "ih": ("big", .08, .18, .22), "e": ("bed", .05, .19, .25), "ae": ("hat", .13, .20, .2), "A": ("sun", .20, .31, .24),
           "aa": ("heart", .14, .30, .5), "o": ("hot", .25, .35, .22), "oo": ("door", .32, .54, .55), "ouh": ("book", .06, .14, .2), "uu": ("moon", .09, .23, .45), "er": ("work", .14, .27, .45)},
    "us": {"ii": ("sheep", .23, .32, .26), "ih": ("ship", .19, .27, .2), "e": ("bed", .07, .19, .24), "ae": ("cat", .10, .18, .2), "A": ("cup", .11, .20, .2),
           "aa": ("hot", .10, .20, .24), "ouh": ("book", .06, .15, .2), "uu": ("shoe", .30, .45, .4)}}


def read(name):
    tmp = os.path.join(RAW, "now.wav")
    subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{RATE}", "-c", "1", os.path.join(RAW, name.replace(" ", "_") + ".mp3"), tmp], check=True)
    with wave.open(tmp) as f:
        a = np.frombuffer(f.readframes(f.getnframes()), "<i2") / 32768
    os.unlink(tmp)
    a = a - a.mean()
    step = RATE // 100
    loud = np.array([np.sqrt((a[i:i + step] ** 2).mean()) for i in range(0, len(a) - step, step)])
    on = np.where(loud > max(loud.max() * .025, np.percentile(loud, 5) * 2.5))[0]  # leave out the silence around the word
    a = a[max(0, (on[0] - 4) * step):(on[-1] + 9) * step].copy()
    edge = int(RATE * .012)
    a[:edge] *= np.linspace(0, 1, edge)
    a[-edge * 3:] *= np.linspace(1, 0, edge * 3)
    voiced = np.sqrt((a[np.abs(a) > np.abs(a).max() * .1] ** 2).mean())
    return a * min(.13 / voiced, .92 / np.abs(a).max())


def slower(a, by):
    """The same voice at the same height, but slower (WSOLA)."""
    size, hop, look = int(RATE * .04), int(RATE * .02), int(RATE * .012)
    window, out = np.hanning(size), np.zeros(int(len(a) / by) + size * 2)
    total, x = np.zeros_like(out), np.concatenate([np.zeros(look), a, np.zeros(size * 2 + look)])
    at, pos = look, 0
    while pos * by < len(a):
        out[pos:pos + size] += x[at:at + size] * window
        total[pos:pos + size] += window
        want = x[at + hop:at + hop + size]
        pos += hop
        mid = min(int(pos * by) + look, len(x) - size - look)
        area = x[mid - look:mid + look + size]
        if len(want) < size:
            break
        score = np.correlate(area, want, "valid") / (np.sqrt(np.convolve(area ** 2, np.ones(size), "valid")) + 1e-6)
        at = mid - look + int(score.argmax())
    out = out[:pos] / np.maximum(total[:pos], .3)
    return out * min(1, .92 / np.abs(out).max())


def main():
    os.makedirs(OUT, exist_ok=True)
    index = {}
    for accent in ("uk", "us"):
        parts, pos = [], 0
        for f in sorted(os.listdir(RAW)):
            name = f[:-4].replace("_", " ")
            if not f.endswith(".mp3") or not name.startswith(accent + "-"):
                continue
            a = read(name)
            if name in START:
                a = a[int(RATE * START[name]):].copy()
                a[:int(RATE * .01)] *= np.linspace(0, 1, int(RATE * .01))
            sounds = [(name, a), (name + " slow", slower(a, SLOW))]
            for vowel, (word, start, end, long) in VOWELS[accent].items():
                if name == f"{accent}-{word}":
                    v = slower(a[int(RATE * start):int(RATE * end)], min(1, (end - start) / long))
                    fade = int(RATE * .025)
                    v[:fade] *= np.linspace(0, 1, fade)
                    v[-fade * 2:] *= np.linspace(1, 0, fade * 2)
                    v *= min(.13 / np.sqrt((v ** 2).mean()), .92 / np.abs(v).max())
                    sounds.append((f"{accent}-vowel-{vowel}", v))
            for key, sound in sounds:
                index[key] = [round(pos / RATE, 3), round(len(sound) / RATE, 3)]
                parts += [sound, np.zeros(RATE // 5)]
                pos += len(sound) + RATE // 5
        with wave.open(os.path.join(OUT, accent + ".wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes((np.clip(np.concatenate(parts), -1, 1) * 32767).astype("<i2").tobytes())
        subprocess.run(["afconvert", "-f", "mp4f", "-d", "aac", "-b", "64000", os.path.join(OUT, accent + ".wav"), os.path.join(OUT, accent + ".mp4")], check=True)
        os.unlink(os.path.join(OUT, accent + ".wav"))
    with open(os.path.join(OUT, "index.json"), "w") as f:
        json.dump(index, f, separators=(",", ":"))
    print(len(index), "sounds")


if __name__ == "__main__":
    main()
