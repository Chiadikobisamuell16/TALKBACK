"""Automatic tests for Talkback. Run: python3 app/tests/run.py

It only reads files. The exit code is 0 when all tests pass, and 1 when something fails.
To test a copy: python3 app/tests/run.py --app /path/to/copy/app
Failures never print the owner's personal text, only the file and the line.
"""
import argparse
import ast
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time

parser = argparse.ArgumentParser()
parser.add_argument("--app", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP = os.path.abspath(parser.parse_args().app)
HOME = os.path.dirname(APP)
OWN = ("game.json", "chapters.json")  # the owner's files: read, never changed
PRACTICE = ("mistakes.md", "words.md", "progress.md", "new-words/*.md")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_json(name):
    try:
        return json.loads(read(os.path.join(APP, name)))
    except ValueError:  # perhaps a helper is saving the file now: try once more
        time.sleep(1)
        return json.loads(read(os.path.join(APP, name)))


def course():
    if not hasattr(course, "data"):
        course.data = read_json("course.json")
    return course.data


def all_words():
    """Every taught word, with the place where it is."""
    for u in course()["units"]:
        for w in u["words"]:
            yield u["id"], w
    for level, words in course()["more"].items():
        for w in words:
            yield "more " + level, w


def same(text):
    return " ".join(re.findall(r"[a-z0-9']+", text.lower().replace("’", "'")))


def is_text(x):
    return isinstance(x, str) and bool(x.strip())


def texts(x, least):
    return isinstance(x, list) and len(x) >= least and all(map(is_text, x))


# ---------- The course

def course_structure():
    """Every chapter has what the page needs"""
    bad = []

    def need(ok, where, what):
        if not ok:
            bad.append(f"{where}: {what}")

    units = course()["units"]
    need(len(units) > 0, "course.json", "has no chapters")
    ids = [u.get("id") for u in units]
    need(len(ids) == len(set(ids)), "course.json", "two chapters have the same id")
    for n, u in enumerate(units):
        at = u.get("id") or f"chapter {n + 1}"
        need(is_text(u.get("id")), at, "no id")
        need(is_text(u.get("title")), at, "no title")
        need(u.get("level") in ("B1", "B2", "C1", "C2"), at, "wrong level")
        need(texts(u.get("story"), 1), at, "no story")
        words = u.get("words") or []
        need(len(words) >= 5, at, "fewer than 5 words")
        names = {w.get("word") for w in words}
        marks = re.findall(r"\[([^\]]*)\]", " ".join(filter(is_text, u.get("story") or [])))
        need(all(m.count("|") == 1 and m.split("|")[1] in names for m in marks), at, "a marked story word is not in the word list")
        need(names <= {m.split("|")[-1] for m in marks}, at, "a word is not marked in the story")
        questions = u.get("questions") or []
        need(questions and all(is_text(q.get("ask")) and is_text(q.get("right")) and texts(q.get("wrong"), 1) for q in questions), at, "a question is not complete")
        fixes = u.get("fixes") or []
        need(fixes and all(is_text(f.get(k)) for f in fixes for k in ("right", "wrong", "why")), at, "a fix is not complete")
        choice = u.get("choice") or {}
        need(is_text(choice.get("ask")) and len(choice.get("options") or []) >= 2 and all(texts(o, 2) for o in choice["options"]), at, "the choice is not complete")
        need("steps" not in u or texts(u["steps"], 2), at, "the story steps are not complete")
    for level in ("B1", "B2", "C1", "C2"):
        need(course()["more"].get(level), "more " + level, "no words")
    for at, w in all_words():
        need(all(is_text(w.get(k)) for k in ("word", "say", "meaning", "example")) and isinstance(w.get("also"), list),
             f"{at}, {w.get('word')}", "the word is not complete")
    return bad


def talks_complete():
    """Every mission has a ready-made conversation that can be finished"""
    bad, talks = [], course().get("talks", {})
    ids = re.findall(r'id: "([a-z-]+)", who: "\w+"', read(os.path.join(APP, "index.html")))
    if not ids or set(ids) != set(talks):
        bad.append(f"these missions and conversations do not match: {sorted(set(ids) ^ set(talks))}")
    for name, t in talks.items():
        if not is_text(t.get("open")) or sorted(s["goal"] for s in t["steps"] if s["goal"]) != [1, 2, 3]:
            bad.append(f"{name}: no first line, or not every goal once")
        for n, s in enumerate(t["steps"], 1):
            say = [same(x["say"]) for x in s["good"] + s["bad"]]
            if not is_text(s["do"]) or not s["good"] or not s["bad"] or len(say) != 3 or len(set(say)) != 3 \
                    or not all(is_text(x.get("answer")) for x in s["good"]) or not all(is_text(x.get("why")) for x in s["bad"]):
                bad.append(f"{name}, turn {n}: not complete")
    return bad


def words_once():
    """No word is taught twice"""
    seen, bad = {}, []
    for at, w in all_words():
        key = same(w["word"])
        if key in seen:
            bad.append(f"{w['word']}: {seen[key]} and {at}")
        seen.setdefault(key, at)
    return bad


def right_not_wrong():
    """No right answer is also a wrong option"""
    bad = []

    def look(at, right, wrong):
        options = [same(x) for x in wrong]
        if same(right) in options:
            bad.append(f"{at}: the right answer is also a wrong option")
        if len(set(options)) < len(options):
            bad.append(f"{at}: the same wrong option twice")

    for u in course()["units"]:
        for n, q in enumerate(u["questions"], 1):  # the number, so no chapter text is printed
            look(f"{u['id']}, question {n}", q["right"], q["wrong"])
        for f in u["fixes"]:
            if f["right"].split() == f["wrong"].split():  # punctuation can be the mistake
                bad.append(f"{u['id']}: a fix has the same right and wrong sentence")
    for at, w in all_words():
        look(f"{at}, {w['word']}", w["word"], w.get("wrong", []))
        for x in w.get("more", []):
            look(f"{at}, {w['word']}, extra sentence", w["word"], x.get("wrong", []))
    return bad


def extra_sentences():
    """Every word has two extra sentences with three wrong options"""
    bad = []
    for at, w in all_words():
        more = w.get("more") or []
        if len(more) < 2 or not all(is_text(x.get("text")) and texts(x.get("wrong"), 3) and isinstance(x.get("also"), list) for x in more):
            bad.append(f"{at}, {w['word']}")
    return bad


def sentences_have_word():
    """Every example sentence contains its word, so it can have a gap"""
    return [f"{at}, {w['word']}" for at, w in all_words() for s in [w["example"], *(x["text"] for x in w.get("more", []))]
            if not re.search(rf"\b{re.escape(w['word'])}\b", s, re.I)]


def sentences_once():
    """No two example sentences are the same"""
    seen, bad = {}, []
    for at, w in all_words():
        for s in [w["example"], *(x["text"] for x in w.get("more", []))]:
            if same(s) in seen:
                bad.append(f"{at}, {w['word']}: the same sentence as {seen[same(s)]}")
            seen.setdefault(same(s), f"{at}, {w['word']}")
    return bad


# ---------- The code

def main_script(page):
    found = re.search(r"<script>\n(.*)</script>", page, re.S)
    return ("\n" * page[:found.start(1)].count("\n") + found[1]) if found else None  # keeps the line numbers


def javascript():
    """The JavaScript has no syntax errors"""
    code = {"index.html": main_script(read(os.path.join(APP, "index.html")))}
    for path in sorted(glob.glob(os.path.join(APP, "web", "*.js"))):
        code["web/" + os.path.basename(path)] = read(path)
    built = os.path.join(APP, "web", "site", "index.html")
    if os.path.exists(built):
        code["web/site/index.html"] = main_script(read(built))
    bad = [] if len(code) > 1 else ["no files in web/*.js"]
    for name, text in code.items():
        if not text:
            bad.append(f"{name}: no script found")
            continue
        run = subprocess.run(["node", "--check", "-"], input=text, capture_output=True, text=True, timeout=10)
        if run.returncode:
            line, why = re.search(r"^\[stdin\]:(\d+)", run.stderr, re.M), re.search(r"^\w*Error: .*", run.stderr, re.M)
            bad.append(f"{name}, line {line[1] if line else '?'}: {why[0] if why else 'node --check failed'}")
    return bad


def python():
    """The Python files have no syntax errors"""
    bad = []
    for path in [os.path.join(APP, "server.py"), *sorted(glob.glob(os.path.join(APP, "web", "*.py")))]:
        try:
            ast.parse(read(path))
        except SyntaxError as e:
            bad.append(f"{os.path.relpath(path, APP)}, line {e.lineno}: {e.msg}")
    return bad


# ---------- Privacy

RUN = 6  # this many words in a row, the same as in a private file, count as a copy


def runs(text):
    words = re.findall(r"[a-z']+", text.lower().replace("’", "'"))
    return {" ".join(words[i:i + RUN]) for i in range(len(words) - RUN + 1)}


def strings(x):
    if isinstance(x, dict):
        return [s for v in x.values() for s in strings(v)]
    if isinstance(x, list):
        return [s for v in x for s in strings(v)]
    return [x] if isinstance(x, str) else []


def web_files():
    """The text files that the web version is made from, and the built version"""
    paths = [os.path.join(APP, f) for f in ("index.html", "course.json", "web/glossary.json")] + glob.glob(os.path.join(APP, "web", "*.js"))
    for folder, _, names in os.walk(os.path.join(APP, "web", "site")):
        paths += [os.path.join(folder, n) for n in names if n.endswith((".html", ".json", ".js", ".css", ".txt", ".md"))]
    return sorted(paths)


def nothing_personal():
    """The web version holds no text of the owner"""
    private = {}
    # The app writes its own sentences into game.json (such as the question that was missed). Those are not personal.
    from_app = set().union(*(runs(s) for s in strings(course())))
    private["game.json"] = set().union(*(runs(s) for s in strings(read_json("game.json")))) - from_app
    # The meanings and examples of single words from these chapters were reused in the course, so only the rest counts.
    private["chapters.json"] = set()
    for c in read_json("chapters.json"):
        parts = [c["title"], c["story"], c["questions"], c["choice"], c.get("steps", []), [[f["right"], f["wrong"]] for f in c["fixes"]]]
        for s in strings(parts):
            private["chapters.json"] |= runs(re.sub(r"\[([^\]|]+)\|[^\]]+\]", r"\1", s))
    for pattern in PRACTICE:
        found = glob.glob(os.path.join(HOME, pattern))
        if not found:
            return [f"{pattern} was not found, so it could not be checked"]
        for path in found:
            private[os.path.relpath(path, HOME)] = set().union(*(runs(s) for s in re.split(r"[\n|]", read(path).replace("**", ""))))
    names = [os.path.basename(os.path.expanduser("~")).lower(), "/users/"]  # the account name and folders of this Mac
    bad = []
    for path in web_files():
        name = os.path.relpath(path, APP)
        for n, line in enumerate(read(path).splitlines(), 1):
            here = runs(re.sub(r"\[([^\]|]+)\|[^\]]+\]", r"\1", line.replace('\\"', '"')))
            bad += [f"{name}, line {n}: the same text as in {source}" for source, text in private.items() if here & text]
            if any(x in line.lower() for x in names):
                bad.append(f"{name}, line {n}: the account name or a folder of this Mac")
    for name in ("course.json", "web/site/course.json"):
        if os.path.exists(os.path.join(APP, name)) and any(int(u["id"].split("-")[1]) > 1000 for u in read_json(name)["units"]):
            bad.append(f"{name}: a chapter that was written for the owner")
    return bad


def web_sound():
    """Every story, word and sentence has its recorded sound in the web version"""
    c, bad = course(), []
    words = [w for u in c["units"] for w in u["words"]] + [w for v in c["more"].values() for w in v]
    need = {x for w in words for x in [w["word"], w["example"]] + [m["text"] for m in w.get("more", [])]}
    need |= {"".join(re.sub(r"\[([^\]|]+)\|[^\]]+\]", r"\1", p) + " " for p in u["story"]) for u in c["units"]}
    who = dict(re.findall(r'id: "([a-z-]+)", who: "(\w+)"', read(os.path.join(APP, "index.html"))))
    for k, t in c["talks"].items():
        good = [g for s in t["steps"] for g in s["good"]]
        need |= {f"{who[k]}: {x}" for x in [t["open"]] + [g["answer"] for g in good]} | {g["say"] for g in good}
    for name in ("audio-index.json", "audio-index-us.json"):
        index = read_json("web/site/" + name)
        bad += [f"{name}: no sound for \"{x[:60]}\"" for x in sorted(need - set(index))]
        bad += [f"{name}: the file {f}.mp4 is missing" for f in sorted({v[0] for v in index.values()}) if not os.path.exists(os.path.join(APP, "web/site/audio", f + ".mp4"))]
    return bad


def checksums():
    return {f: hashlib.sha256(open(os.path.join(APP, f), "rb").read()).hexdigest() for f in OWN if os.path.exists(os.path.join(APP, f))}


def main():
    began, before, failed = time.time(), checksums(), 0
    tests = [course_structure, talks_complete, words_once, right_not_wrong, extra_sentences, sentences_have_word, sentences_once, javascript, python, nothing_personal, web_sound]

    def own_files():
        """game.json and chapters.json did not change during the run"""
        after = checksums()
        return [f"{f} is missing or changed (is the Mac app open?)" for f in OWN if f not in before or before[f] != after.get(f)]

    for test in [*tests, own_files]:
        try:
            bad = test()
        except Exception as e:  # only the kind of error: the message could hold text from a private file
            bad = [f"the test stopped: {type(e).__name__}, line {e.__traceback__.tb_next.tb_lineno if e.__traceback__.tb_next else '?'} of run.py"]
        failed += bool(bad)
        print("FAIL" if bad else "ok  ", test.__doc__)
        for line in bad[:5]:
            print("       -", line)
        if len(bad) > 5:
            print(f"       - and {len(bad) - 5} more")
    total = len(tests) + 1
    print(f"\n{total - failed} of {total} tests passed in {time.time() - began:.1f} seconds.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
