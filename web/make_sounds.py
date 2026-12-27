"""Makes the recordings for the Sounds page with the teacher's voice: each word, the word slowly, and each sound alone.

First record the words (see HANDOFF.md): tools/record_words.py writes the takes to data/sounds/clean.
Then run this with the voices' Python. It writes sounds/uk.mp4, sounds/us.mp4 and sounds/index.json.
"""
import json
import os
import subprocess
import wave

import numpy as np
import onnxruntime
from kokoro_onnx import Kokoro

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLEAN, OUT, RATE = os.path.join(APP, "data/sounds/clean"), os.path.join(APP, "sounds"), 24000
VOICE = {"uk": ("bf_emma", "en-gb", .7), "us": ("af_bella", "en-us", .85)}  # the voice, its English, and the speed for the cuts
# Each sound alone is cut from the word on its card: sound, word, start and end in seconds.
# Said slowly, this voice puts a short "uh" before the word. The cut leaves it out.
CUTS = {
    "uk": """iː see .53 .84|ɪ ship .505 .70|e bed .425 .755|æ cat .475 .69|ʌ sun .477 .69|ɑː part .49 .78|ɒ hot .47 .68|ɔː sport .575 .885|ʊ book .42 .65|uː shoe .535 .83
        ɜː bird .43 .85|ə about .42 .505|eɪ day .455 .82|aɪ my .505 .90|ɔɪ boy .435 .79|aʊ now .487 .87|əʊ go .437 .84|ɪə near .52 .85|eə hair .49 .84
        θ think .385 .465|ð mother .617 .683|ʃ shoe .405 .52|ʒ vision .668 .748|tʃ chair .415 .54|dʒ job .41 .53|ŋ sing .738 .855|v very .413 .468|w west .375 .515|r red .39 .505
        l light .40 .495|h hand .405 .47|j yes .37 .515|s see .412 .52|z zoo .388 .468|f food .382 .468|p pen .403 .49|b bed .415 .51|t tea .40 .483|d dog .412 .51|k key .398 .475
        g good .408 .50|m my .415 .495|n nose .39 .485""",
    "us": """i see .60 .86|ɪ ship .585 .745|ɛ bed .515 .79|æ hat .53 .745|ʌ sun .59 .75|ɑ hot .53 .79|ʊ book .53 .74|u shoe .595 .80
        ɝ bird .53 .85|ə about .44 .545|eɪ day .53 .89|aɪ my .567 .91|ɔɪ boy .53 .93|aʊ now .555 .89|oʊ go .53 .90|ɔr door .54 .92|ɪr near .565 .89|ɛr hair .54 .90|ɑr car .56 .96
        θ think .425 .525|ð mother .632 .686|ʃ shoe .43 .575|ʒ vision .678 .768|tʃ chair .485 .588|dʒ job .50 .61|ŋ sing .757 .87|v very .43 .55|w west .43 .60|r red .43 .615
        l light .43 .555|h hat .42 .52|j yes .44 .60|s see .455 .583|z zoo .455 .578|f food .455 .56|p pen .49 .58|b bed .495 .595|t tea .505 .58|d dog .513 .61|k key .50 .60
        g good .505 .60|m man .492 .56|n nose .43 .56""",
}
NOISE = {"θ": .3, "f": .3, "ʃ": .32, "s": .32, "h": .2}  # air without voice: how long it becomes
LONGER = {"ð": .22, "z": .26, "ʒ": .24, "v": .22, "m": .26, "n": .26, "ŋ": .28, "l": .22, "w": .17, "r": .2, "j": .17}
LEVEL = {**dict.fromkeys("θfhptk", .045), **dict.fromkeys(["ʃ", "s", "tʃ"], .06), **dict.fromkeys(["z", "ʒ", "ð", "v", "b", "d", "g", "dʒ"], .08)}
SPELL = {("us", "boy"): "bˈY.", ("uk", "boy"): "bˈY."}  # the usual letters sound like "bye"
SUDDEN = {"p", "t", "k", "b", "d", "g", "tʃ", "dʒ"}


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


def hold(a, long):
    """Holds a short voiced sound. Each new piece starts where the wave fits best, and always comes from inside the sound."""
    size, hop, look = int(RATE * .024), int(RATE * .012), int(RATE * .011)
    last, steps = len(a) - size - hop, int(RATE * long) // hop
    if last <= 0:
        return a
    out, window, at = np.zeros((steps + 2) * hop), np.hanning(size + 1)[:-1], 0
    for i in range(steps):
        out[i * hop:i * hop + size] += a[at:at + size] * window
        want, middle = a[at + hop:at + hop + size], int(last * (i + 1) / steps)
        tries = range(max(0, middle - look), min(last, middle + look) + 1)
        at = max(tries, key=lambda t: np.dot(a[t:t + size], want) / (np.linalg.norm(a[t:t + size]) + 1e-6))
    return out[hop:steps * hop]


def longer_air(a, long):
    """Air has no pitch, so small pieces of its middle are mixed in a random order. Repeating them in order would buzz."""
    a = a[int(len(a) * .15):int(len(a) * .85)]
    size, chance = min(int(RATE * .03), len(a) - 1), np.random.default_rng(1)
    out, window = np.zeros(int(RATE * long) + size), np.sqrt(np.hanning(size))
    for at in range(0, len(out) - size, size // 2):
        i = chance.integers(0, len(a) - size)
        out[at:at + size] += a[i:i + size] * window
    return out[size // 2:-size // 2]


def alone(a, sound, start, end):
    v = a[int(RATE * start):int(RATE * end)].copy()
    if sound in NOISE:
        v = longer_air(v, NOISE[sound])
    elif sound in LONGER:
        v = hold(v, LONGER[sound])
    fade, last = int(RATE * (.002 if sound in SUDDEN else .02)), int(min(RATE * .06, len(v) / 3))
    v[:fade] *= np.linspace(0, 1, fade)
    v[-last:] *= np.cos(np.linspace(0, np.pi / 2, last)) ** 2
    return v * min(LEVEL.get(sound, .1) / np.sqrt((v ** 2).mean()), .8 / np.abs(v).max())


def say(kokoro, sounds, voice, speed):
    """The voice says these phonetic letters. Nothing is trimmed, so the times in CUTS stay right."""
    ids = [0, *kokoro.tokenizer.tokenize(sounds), 0]
    style = kokoro.get_voice_style(voice)[len(ids) - 2]
    out = kokoro.sess.run(None, {"input_ids": np.array([ids], dtype=np.int64), "style": np.asarray(style, dtype=np.float32).reshape(1, 256),
                                 "speed": np.array([speed], dtype=np.float32)})
    return np.asarray(out[0], dtype=float).ravel()


def main():
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 4
    voices = os.path.join(APP, "data/voices")
    kokoro = Kokoro.from_session(onnxruntime.InferenceSession(os.path.join(voices, "kokoro.onnx"), options, providers=["CPUExecutionProvider"]),
                                 os.path.join(voices, "voices.bin"))
    index = {}
    for accent, (voice, lang, speed) in VOICE.items():
        sounds = []
        with open(os.path.join(CLEAN, accent, "takes.json")) as f:
            takes = json.load(f)
        for word, take in takes.items():
            if (accent, word) in SPELL and take["match"] < .999:
                a = say(kokoro, SPELL[accent, word], voice, .95)
                loud = np.where(np.abs(a) > np.abs(a).max() * .02)[0]
                a = a[max(0, loud[0] - 960):loud[-1] + 2880]
                a *= .095 / np.sqrt(np.mean(a[np.abs(a) > np.abs(a).max() * .02] ** 2))
                sounds += [(word, a), (word + " slow", slower(a, .78))]
                continue
            with wave.open(os.path.join(CLEAN, accent, take["file"])) as f:
                a = np.frombuffer(f.readframes(f.getnframes()), "<i2") / 32768
            sounds += [(word, a), (word + " slow", slower(a, .78))]
        said = {}
        for line in CUTS[accent].replace("\n", "|").split("|"):
            sound, word, start, end = line.split()
            if word not in said:
                said[word] = say(kokoro, SPELL.get((accent, word)) or kokoro.tokenizer.phonemize(word + ".", lang), voice, speed)
            sounds.append(("alone-" + sound, alone(said[word], sound, float(start), float(end))))
        parts, pos = [], 0
        for key, a in sounds:
            index[f"{accent}-{key}"] = [round(pos / RATE, 3), round(len(a) / RATE, 3)]
            parts += [a, np.zeros(RATE // 5)]
            pos += len(a) + RATE // 5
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
