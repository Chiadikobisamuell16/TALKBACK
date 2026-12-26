"""Builds the web version of Talkback in web/site: one page, the course, the small dictionary and the recorded voice.

It never reads the learner's own files: no words, mistakes, points or chapters written for them.
Usage: make_web.py   (it always includes the sound, and converts only recordings that changed)
"""
import json
import os
import re
import shutil
import subprocess
import sys

WEB = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(WEB)
SITE = os.path.join(WEB, "site")
sys.path.insert(0, APP)
sys.dont_write_bytecode = True
from server import PEOPLE  # noqa: E402


def text(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def save(name, value):
    with open(os.path.join(SITE, name), "w", encoding="utf-8") as f:
        f.write(value)


def swap(page, old, new):
    assert page.count(old) == 1, (page.count(old), old[:80])
    return page.replace(old, new)


def main():
    os.makedirs(os.path.join(SITE, "audio"), exist_ok=True)
    page = text(APP, "index.html")
    course = json.loads(text(APP, "course.json"))
    assert all(int(u["id"][7:]) <= 1000 for u in course["units"])  # nothing written for one learner
    save("course.json", json.dumps(course, ensure_ascii=False, indent=0))
    save("glossary.json", text(WEB, "glossary.json"))

    style = re.search(r"<style>(.*?)</style>", page, re.S)[1]
    body = re.search(r"<body>(.*?)<script>\n", page, re.S)[1]
    code = re.search(r"<script>\n(.*)</script>", page, re.S)[1]
    body, n = re.subn(r'    <button data-page="today">.*?</button>\n', "", body)  # the daily practice is only on the Mac
    assert n == 1
    code = code.replace("fetch(", "askServer(")
    code = swap(code, "\nload();\n", "\n" + text(WEB, "pages.js") + "darkNow.addEventListener(\"change\", () => applySettings());\nopenTalkback();\n")
    people = json.dumps(PEOPLE, ensure_ascii=False)
    code = text(WEB, "local.js") + swap(text(WEB, "claude.js"), "__PEOPLE__", people) + text(WEB, "voice.js") + code
    style = re.sub(r"@font-face \{.*?\}\n", "", style)  # the fonts come from Google Fonts here
    save("index.html", f'''<title>Talkback</title>
<meta name="claude:search" content="An interactive English course from B1 to C2. You light up the city of Aldmouth: every house is a chapter of a story, and every lesson lights a window. It has vocabulary games, spaced repetition, a notebook for favourite words and mistakes, writing practice, and conversations with the characters.">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Figtree:wght@400..600&family=Newsreader:opsz,wght@6..72,400..600&display=swap">
<style>{style}</style>
{body.strip()}
<script>
{code}</script>
''')

    os.makedirs(os.path.join(SITE, "sounds"), exist_ok=True)
    for f in ("index.json", "uk.mp4", "us.mp4"):  # the real voices of the Sounds page
        shutil.copy(os.path.join(APP, "sounds", f), os.path.join(SITE, "sounds", f))

    # The recorded stories and words: a WAV and a JSON list for each pack
    folders = [os.path.join(APP, "data", "recordings-" + x) for x in ("uk", "us")]
    for folder, before, where in zip(folders, ("", "us-"), ("audio-index.json", "audio-index-us.json")):
        index = {}
        for name in sorted(f[:-5] for f in os.listdir(folder) if f.endswith(".json")):
            wav, mp4 = os.path.join(folder, name + ".wav"), os.path.join(SITE, "audio", before + name + ".mp4")
            if not os.path.exists(mp4) or os.path.getmtime(mp4) <= os.path.getmtime(wav):
                subprocess.run(["afconvert", "-f", "mp4f", "-d", "aac", "-b", "40000", wav, mp4], check=True)
            for words, start, length in json.loads(text(folder, name + ".json")):
                index.setdefault(words, [before + name, start, length])
        save(where, json.dumps(index, ensure_ascii=False, separators=(",", ":")))
        print(len(index), "recordings in", where)
    total = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(SITE) for f in fs)
    print("page", round(os.path.getsize(os.path.join(SITE, "index.html")) / 1e3), "KB, all files", round(total / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
