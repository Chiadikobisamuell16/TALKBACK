"""Speaks with the Kokoro voices, on this Mac. server.py starts it and keeps it open.

It reads one JSON line at a time, {"text", "voice", "speed", "out"}, writes a WAV file, and answers with one line.
Kokoro-82M is free under the Apache 2.0 licence: https://github.com/hexgrad/kokoro
"""
import json
import os
import sys
import wave

import numpy as np
import onnxruntime
from kokoro_onnx import Kokoro


def main(folder):
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 4  # the fast cores: more threads are slower
    session = onnxruntime.InferenceSession(os.path.join(folder, "kokoro.onnx"), options, providers=["CPUExecutionProvider"])
    kokoro = Kokoro.from_session(session, os.path.join(folder, "voices.bin"))
    print("ready", flush=True)
    for line in sys.stdin:
        try:
            ask = json.loads(line)
            names = ask["voice"].split("+")
            voice = names[0] if len(names) == 1 else sum(kokoro.get_voice_style(n) for n in names) / len(names)
            sound, rate = kokoro.create(ask["text"], voice=voice, speed=ask["speed"],
                                        lang="en-gb" if ask["voice"].startswith("b") else "en-us")
            with wave.open(ask["out"], "wb") as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(rate)
                f.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
            print("ok", flush=True)
        except Exception as e:
            print("error " + str(e).replace("\n", " "), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
