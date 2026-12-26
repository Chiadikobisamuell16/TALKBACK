"""Talkback local server: reads the practice files, saves word reviews and points,
looks words up in WordNet and turns speech into text with Whisper.

Only this Mac can reach it. Usage: server.py FOLDER [--port N] [--with-parent]
"""
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
WAIT_DAYS = {1: 1, 2: 6, 3: 14, 4: 30, 5: 60}  # same steps as CLAUDE.md
LOCK = threading.Lock()


def read(folder, name):
    try:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return ""


def write(folder, name, text):
    """Replace the file in one move, so it is never left half written."""
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".talkback-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o644)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def table(text, first_header):
    """Rows of the table whose first column is first_header and second matches."""
    rows, head = [], None
    for number, line in enumerate(text.split("\n")):
        if not line.strip().startswith("|"):
            head = None
            continue
        c = cells(line)
        if head is None:
            head = c
        elif not all(re.fullmatch(r":?-+:?", x) for x in c) or len(c) == 1:
            if head[: len(first_header)] == first_header and len(c) >= len(head):
                rows.append((number, dict(zip(head, c))))
    return rows


def todays_words(text):
    lines = [x.strip() for x in text.split("\n") if x.strip()]
    date, words = "", []
    for i, line in enumerate(lines):
        m = re.match(r"\d+\.\s+\*\*(.+?)\*\*\s*\((.+?)\):\s*(.+)", line)
        if m:
            after = lines[i + 1] if i + 1 < len(lines) else ""
            words.append({"word": m[1], "say": m[2], "meaning": m[3],
                          "example": after.strip('"“”') if after[:1] in '"“' else ""})
        elif not words and re.search(r"\d{4}$", line):
            date = line
    return date, words


def date_text(day):
    return f"{day:%A}, {day.day} {day:%B} {day.year}"


GAME = "app/game.json"  # points for each day, and lessons done for each set of words


def game(folder):
    saved = json.loads(read(folder, GAME) or "{}")
    return {"points": saved.get("points", {}), "done": saved.get("done", {}),
            "weak": saved.get("weak", {}), "best": saved.get("best", 0),
            "memory": saved.get("memory", {}), "own": saved.get("own", [])}


def streak(points):
    day, count = dt.date.today(), 0
    if not points.get(day.isoformat()):
        day -= dt.timedelta(days=1)  # today can still be saved
    while points.get(day.isoformat()):
        count, day = count + 1, day - dt.timedelta(days=1)
    return count


def play(folder):
    g = game(folder)
    return {"today": g["points"].get(dt.date.today().isoformat(), 0),
            "total": sum(g["points"].values()), "streak": streak(g["points"]), "done": g["done"],
            "weak": g["weak"], "best": g["best"], "memory": g["memory"], "own": g["own"]}


def remember(memory, word, right):
    """Spaced repetition for the story words, with the same steps as the reviews."""
    today = dt.date.today()
    old = memory.get(word, {"step": 0, "last": "", "next": ""})
    if right and (old["last"] == today.isoformat() or old["next"] > today.isoformat()):
        return  # it only counts when the word is due, and once a day
    step = min(5, old["step"] + 1) if right else 0
    after = today + dt.timedelta(days=WAIT_DAYS[step] if right else 1)
    memory[word] = {"step": step, "last": today.isoformat(), "next": after.isoformat()}


def story_words():
    with open(os.path.join(HERE, "course.json"), encoding="utf-8") as f:
        course = json.load(f)
    return {w["word"] for part in [u["words"] for u in course["units"]] + list(course["more"].values()) for w in part}


def save_lesson(folder, unit, number, points, missed=(), known=(), rush=0):
    g = game(folder)
    today = dt.date.today().isoformat()
    if number == 6 and g["done"].get(unit, 0) >= 6:
        points = 0  # a chest opens only once
    g["points"][today] = g["points"].get(today, 0) + points
    for word in known:  # words you missed come back more often until you know them
        if g["weak"].get(word, 0) > 1:
            g["weak"][word] -= 1
        else:
            g["weak"].pop(word, None)
    for word in missed:
        g["weak"][word] = min(5, g["weak"].get(word, 0) + 2)
    story = story_words() | {w["word"] for w in g["own"]}
    for word in set(missed) & story:
        remember(g["memory"], word, False)
    for word in (set(known) - set(missed)) & story:
        remember(g["memory"], word, True)
    g["best"] = max(g["best"], rush)
    if unit:
        g["done"][unit] = max(g["done"].get(unit, 0), number)
    write(folder, GAME, json.dumps(g, indent=1) + "\n")
    return play(folder)


def change_own(folder, word, meaning, example, keep):
    """Words the user adds from the dictionary."""
    g = game(folder)
    g["own"] = [w for w in g["own"] if w["word"] != word]
    if keep:
        g["own"].append({"word": word, "say": "", "meaning": meaning, "example": example})
    write(folder, GAME, json.dumps(g, indent=1, ensure_ascii=False) + "\n")
    return play(folder)


def look_up(folder, text):
    """Meanings from WordNet, the most common first."""
    path = os.path.join(folder, "app/data/wordnet.db")
    if not os.path.exists(path):
        return []
    text = " ".join(text.lower().split())[:60]
    tries = [text]
    for end, new in (("ies", "y"), ("es", ""), ("s", ""), ("ied", "y"), ("ed", ""), ("ed", "e"),
                     ("ing", ""), ("ing", "e"), ("er", ""), ("est", "")):
        if text.endswith(end) and len(text) > len(end) + 2:
            tries.append(text[: -len(end)] + new)
    for a, b in (("ise", "ize"), ("isation", "ization"), ("our", "or")):  # British spelling
        if text.endswith(a):
            tries.append(text[: -len(a)] + b)
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        tries[1:1] = [w for (w,) in db.execute("select word from form where form = ?", (text,))]
        for word in tries:
            rows = db.execute("select kind, meaning, examples, same from sense where word = ? "
                              "order by used desc, place, kind limit 8", (word,)).fetchall()
            if rows:
                return [{"word": word, "kind": k, "meaning": m, "examples": [e for e in x.split("\n") if word[:4] in e.lower()],
                         "same": [w for w in s.split("\n") if w.lower() != word][:5]} for k, m, x, s in rows]
    finally:
        db.close()
    return []


WHISPER = shutil.which("whisper-cli") or "/opt/homebrew/bin/whisper-cli"


def can_listen(folder):
    return os.path.exists(WHISPER) and os.path.exists(os.path.join(folder, "app/data/whisper.bin"))


def listen(folder, sound):
    """Turns a recording into text with Whisper, on this Mac. The recording is deleted right after."""
    fd, path = tempfile.mkstemp(suffix=".wav")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(sound)
        done = subprocess.run([WHISPER, "-m", os.path.join(folder, "app/data/whisper.bin"), "-f", path,
                               "-l", "en", "-nt", "-np"], capture_output=True, text=True, timeout=90)
        if done.returncode:
            raise RuntimeError("Whisper stopped")
        return " ".join(re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", done.stdout).split())
    finally:
        os.unlink(path)


def data(folder):
    today = dt.date.today()
    known, units = {}, {}
    for name in ("words.md", "new-words/all-words.md"):
        for _, r in table(read(folder, name), ["Date", "Word"]):
            known[r["Word"].lower()] = r
            if name != "words.md":
                units.setdefault(r["Date"], []).append({
                    "word": r["Word"], "say": r.get("Say it", ""),
                    "meaning": r["Meaning"], "example": r["Example"]})
    reviews = []
    for _, r in table(read(folder, "new-words/reviews.md"), ["Word", "Step"]):
        k = known.get(r["Word"].lower(), {})
        reviews.append({
            "word": r["Word"], "step": int(r["Step"]) if r["Step"].isdigit() else 0,
            "next": r["Next review"], "say": k.get("Say it", ""),
            "meaning": k.get("Meaning", ""), "example": k.get("Example", ""),
            "due": bool(k) and r["Next review"] <= today.isoformat()
            and r["Last review"] != today.isoformat(),
        })
    progress = read(folder, "progress.md")
    step = re.search(r"\*\*Current step:\*\*\s*(\d)", progress)
    date, words = todays_words(read(folder, "new-words/today.md"))
    return {
        "today": date_text(today), "wordsDate": date, "words": words, "reviews": reviews,
        "units": [{"date": d, "words": units[d]} for d in sorted(units, reverse=True)],
        "play": play(folder), "canListen": can_listen(folder),
        "mistakes": [r for _, r in table(read(folder, "mistakes.md"), ["Last seen", "I said"])],
        "step": int(step[1]) if step else None,
        "days": [r for _, r in table(progress, ["Date", "Step"])],
        "sundays": [r for _, r in table(progress, ["Date", "Getting better"])],
    }


def save_review(folder, word, right):
    today = dt.date.today()
    text = read(folder, "new-words/reviews.md")
    found = [(n, r) for n, r in table(text, ["Word", "Step"]) if r["Word"] == word]
    if not found:
        return 404, "This word is not in your review list."
    number, row = found[0]
    if row["Last review"] == today.isoformat():
        return 409, "You already reviewed this word today."
    if row["Next review"] > today.isoformat():
        return 409, "This word is not due yet."
    old = int(row["Step"]) if row["Step"].isdigit() else 0
    step = min(5, old + 1) if right else 0
    after = today + dt.timedelta(days=WAIT_DAYS[step] if right else 1)
    lines = text.split("\n")
    lines[number] = f"| {word} | {step} | {today} | {after} |"

    progress = read(folder, "progress.md")
    plines = progress.split("\n")
    days = table(progress, ["Date", "Step"])
    now = [(n, r) for n, r in days if r["Date"] == today.isoformat()]
    if now:
        n, r = now[0]
        c = cells(plines[n])
        c[2] = str(int(c[2] or 0) + (1 if right else 0))
        c[3] = str(int(c[3] or 0) + 1)
        plines[n] = "| " + " | ".join(c) + " |"
    elif days:
        level = re.search(r"\*\*Current step:\*\*\s*(\d)", progress)
        plines.insert(days[-1][0] + 1, f"| {today} | {level[1] if level else '-'} | "
                      f"{1 if right else 0} | 1 | - | Reviews in the app |")
    write(folder, "new-words/reviews.md", "\n".join(lines))
    if days:
        write(folder, "progress.md", "\n".join(plines))
    return 200, {"step": step, "next": date_text(after)}


class Handler(BaseHTTPRequestHandler):
    folder = ""

    def log_message(self, *args):
        pass

    def send(self, code, body, kind="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def allowed(self):
        """Refuse requests that other websites could send to this server."""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (
            origin is None or origin in {"http://" + h for h in hosts})

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {"error": "Not allowed."})
        if self.path == "/":
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                return self.send(200, f.read(), "text/html")
        if self.path == "/api/course":
            with open(os.path.join(HERE, "course.json"), "rb") as f:
                return self.send(200, f.read())
        if self.path.startswith("/api/word?"):
            q = urllib.parse.parse_qs(self.path.split("?", 1)[1]).get("q", [""])[0]
            return self.send(200, look_up(self.folder, q))
        if self.path == "/api/data":
            try:
                with LOCK:
                    return self.send(200, data(self.folder))
            except Exception as e:
                return self.send(500, {"error": f"Talkback could not read your files: {e}"})
        self.send(404, {"error": "Not found."})

    def do_POST(self):
        if self.allowed() and self.path == "/api/speech" and self.headers.get("Content-Type") == "audio/wav":
            size = int(self.headers.get("Content-Length", 0))
            if not 44 < size < 5_000_000:
                return self.send(400, {"error": "The recording is empty or too long."})
            try:
                return self.send(200, {"text": listen(self.folder, self.rfile.read(size))})
            except Exception:
                return self.send(500, {"error": "Talkback could not understand the recording. Try again."})
        if not self.allowed() or self.headers.get("Content-Type") != "application/json":
            return self.send(403, {"error": "Not allowed."})
        if self.path not in ("/api/review", "/api/lesson", "/api/own"):
            return self.send(404, {"error": "Not found."})
        try:
            size = min(int(self.headers.get("Content-Length", 0)), 10000)
            body = json.loads(self.rfile.read(size))
            if self.path == "/api/lesson":
                unit, number, points = body["unit"], body["number"], body["points"]
                missed, known = body.get("missed", []), body.get("known", [])
                rush = body.get("rush", 0)
                if not (unit is None or re.fullmatch(r"\d{4}-\d\d-\d\d|course-(\d\d|jump)", unit)) \
                        or type(number) is not int or not 0 <= number <= 99 \
                        or type(points) is not int or not 0 <= points <= 40 \
                        or type(rush) is not int or not 0 <= rush <= 999 \
                        or not all(isinstance(w, str) and len(w) < 60 for w in missed + known):
                    raise ValueError
            elif self.path == "/api/own":
                word, meaning, example, keep = (body[k] for k in ("word", "meaning", "example", "keep"))
                if not all(isinstance(x, str) and len(x) < 600 for x in (word, meaning, example)) \
                        or not word or not isinstance(keep, bool):
                    raise ValueError
            else:
                word, right = body["word"], body["right"]
                if not isinstance(word, str) or not isinstance(right, bool):
                    raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.send(400, {"error": "The answer was not complete."})
        try:
            with LOCK:
                if self.path == "/api/lesson":
                    code, result = 200, save_lesson(
                        self.folder, unit, number, points, missed, known, rush)
                elif self.path == "/api/own":
                    code, result = 200, change_own(self.folder, word, meaning, example, keep)
                else:
                    code, result = save_review(self.folder, word, right)
        except Exception as e:
            return self.send(500, {"error": f"Talkback could not save your answer: {e}"})
        self.send(code, result if code == 200 else {"error": result})


def main():
    args = sys.argv[1:]
    Handler.folder = os.path.abspath(args[0])
    port = int(args[args.index("--port") + 1]) if "--port" in args else 0
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    print(server.server_address[1], flush=True)
    if "--with-parent" in args:  # stop when the app closes, even after a crash
        def watch():
            sys.stdin.read()
            os._exit(0)
        threading.Thread(target=watch, daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
