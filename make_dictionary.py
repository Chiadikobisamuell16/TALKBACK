"""Builds data/wordnet.db from the WordNet 3.0 database files.

Usage: make_dictionary.py WORDNET_DICT_FOLDER
WordNet 3.0, copyright 2006 Princeton University. The licence is kept in data/WORDNET-LICENSE.txt.
"""
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = {"noun": "noun", "verb": "verb", "adj": "adjective", "adv": "adverb"}


def main(folder):
    data = os.path.join(HERE, "data")
    os.makedirs(data, exist_ok=True)
    path = os.path.join(data, "wordnet.db")
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.executescript("""create table sense(word text, kind text, place int, used int, meaning text, examples text, same text);
                        create table form(form text, word text);""")
    often = {}  # WordNet counted each meaning in real texts
    with open(os.path.join(folder, "index.sense"), encoding="latin-1") as f:
        for line in f:
            key, _, number, count = line.split()
            word, rest = key.split("%")
            often[word, "nvarr"["12345".index(rest[0])] if rest[0] != "5" else "a", int(number) - 1] = int(count)
    for name, kind in KINDS.items():
        lines, licence = {}, []
        with open(os.path.join(folder, "data." + name), encoding="latin-1") as f:
            for line in f:
                if line.startswith("  "):
                    licence.append(line[2:].split(" ", 1)[-1])
                    continue
                left, gloss = line.split(" | ", 1)
                p = left.split(" ")
                words = [re.sub(r"\(\w+\)$", "", p[4 + 2 * i]).replace("_", " ") for i in range(int(p[3], 16))]
                examples = re.findall(r'"([^"]+)"', gloss)
                meaning = gloss.split('; "')[0].strip().rstrip(";")
                lines[p[0]] = (meaning, "\n".join(examples), "\n".join(words))
        with open(os.path.join(folder, "index." + name), encoding="latin-1") as f:
            for line in f:
                if line.startswith("  "):
                    continue
                p = line.split()
                senses = int(p[2])
                for place, offset in enumerate(p[-senses:]):
                    meaning, examples, same = lines[offset]
                    db.execute("insert into sense values(?,?,?,?,?,?,?)",
                               (p[0].replace("_", " "), kind, place, often.get((p[0], p[1], place), 0), meaning, examples, same))
        irregular = os.path.join(folder, name + ".exc")  # only in the full WordNet download
        for line in open(irregular, encoding="latin-1") if os.path.exists(irregular) else []:
            p = line.split()
            db.executemany("insert into form values(?,?)", [(p[0].replace("_", " "), w.replace("_", " ")) for w in p[1:]])
        with open(os.path.join(data, "WORDNET-LICENSE.txt"), "w") as f:
            f.write("".join(licence))
    db.executescript("create index s on sense(word); create index f on form(form);")
    db.commit()
    print(db.execute("select count(distinct word), count(*) from sense").fetchone())


if __name__ == "__main__":
    main(sys.argv[1])
