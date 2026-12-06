#!/usr/bin/env python3
"""Check a lectio bible file for missing/empty/incomplete books, and
optionally check every verse the lectionary template asks for.

Usage:
  python3 check_bible.py [BIBLE.txt] [lectionaryTemplate.json]

Defaults: ~/.local/share/lectio/bibles/NABRE.txt and
          ../src/lectionaryTemplate.json (next to this script)
Exit code is 1 if any book is missing, empty or short on chapters.
"""
import collections
import json
import os
import re
import sys

# NABRE (Catholic) chapter counts, in canonical order
BOOKS = [
    ("Genesis", 50), ("Exodus", 40), ("Leviticus", 27), ("Numbers", 36),
    ("Deuteronomy", 34), ("Joshua", 24), ("Judges", 21), ("Ruth", 4),
    ("1 Samuel", 31), ("2 Samuel", 24), ("1 Kings", 22), ("2 Kings", 25),
    ("1 Chronicles", 29), ("2 Chronicles", 36), ("Ezra", 10), ("Nehemiah", 13),
    ("Tobit", 14), ("Judith", 16), ("Esther", 10), ("1 Maccabees", 16),
    ("2 Maccabees", 15), ("Job", 42), ("Psalms", 150), ("Proverbs", 31),
    ("Ecclesiastes", 12), ("Song of Solomon", 8), ("Wisdom", 19), ("Sirach", 51),
    ("Isaiah", 66), ("Jeremiah", 52), ("Lamentations", 5), ("Baruch", 6),
    ("Ezekiel", 48), ("Daniel", 14), ("Hosea", 14), ("Joel", 4), ("Amos", 9),
    ("Obadiah", 1), ("Jonah", 4), ("Micah", 7), ("Nahum", 3), ("Habakkuk", 3),
    ("Zephaniah", 3), ("Haggai", 2), ("Zechariah", 14), ("Malachi", 3),
    ("Matthew", 28), ("Mark", 16), ("Luke", 24), ("John", 21), ("Acts", 28),
    ("Romans", 16), ("1 Corinthians", 16), ("2 Corinthians", 13),
    ("Galatians", 6), ("Ephesians", 6), ("Philippians", 4), ("Colossians", 4),
    ("1 Thessalonians", 5), ("2 Thessalonians", 3), ("1 Timothy", 6),
    ("2 Timothy", 4), ("Titus", 3), ("Philemon", 1), ("Hebrews", 13),
    ("James", 5), ("1 Peter", 5), ("2 Peter", 3), ("1 John", 5), ("2 John", 1),
    ("3 John", 1), ("Jude", 1), ("Revelation", 22),
]
# Verses a translation genuinely doesn't number (checked against the
# official text), so the lectionary reference can't match. Not errors.
KNOWN_NUMBERING = {
    "NABRE": {
        ("PSALMS", 2, 12),   # folded into 2:11
        ("SIRACH", 15, 21),  # chapter ends at 20
    },
}
VERSE = re.compile(r"^(\d+):(\d+) ")
RED, GREEN, YELLOW, RESET = "\033[31m", "\033[32m", "\033[33m", "\033[0m"


def load_bible(path):
    books, cur = {}, None
    for line in open(path, encoding="utf-8").read().split("\n"):
        m = VERSE.match(line)
        if m:
            if cur is None:
                continue
            books[cur].add((int(m[1]), int(m[2])))
        elif line.strip():
            cur = line
            books.setdefault(cur, set())
    return books


def check_books(books):
    problems = 0
    for name, expected in BOOKS:
        key = name.upper()
        if key not in books:
            print(f"{RED}MISSING{RESET}  {name}")
            problems += 1
            continue
        verses = books[key]
        if not verses:
            print(f"{RED}EMPTY{RESET}    {name}")
            problems += 1
            continue
        chapters = {c for c, _ in verses}
        missing = [c for c in range(1, expected + 1) if c not in chapters]
        if missing:
            shown = ", ".join(map(str, missing[:10])) + (" ..." if len(missing) > 10 else "")
            print(f"{YELLOW}PARTIAL{RESET}  {name}: {len(chapters)}/{expected} chapters, missing {shown}")
            problems += 1
        else:
            print(f"{GREEN}OK{RESET}       {name} ({expected} ch, {len(verses)} verses)")
    known = {n.upper() for n, _ in BOOKS}
    for extra in sorted(set(books) - known):
        print(f"{YELLOW}UNKNOWN HEADER{RESET} {extra!r}")
    return problems


def check_lectionary(books, template_path, known=frozenset()):
    template = json.load(open(template_path, encoding="utf-8"))
    missing = collections.Counter()
    examples = collections.defaultdict(set)
    unnumbered = 0
    total = 0

    def walk(node, raw=None):
        nonlocal total, unnumbered
        if isinstance(node, dict):
            raw = node.get("rawReading", raw)
            if isinstance(node.get("book"), str) and "verses" in node:
                book = books.get(node["book"], set())
                for v in node["verses"]:
                    key = (v["chapter"], v["verse"])
                    end = v.get("range_end")
                    if end:
                        # A range is fine as long as it finds at least its first and last verse
                        total += 1
                        last = (end["chapter"], end["verse"])
                        if key in book and last in book:
                            continue
                    else:
                        total += 1
                        if key in book:
                            continue
                        # Same rule as lectio: folded into a neighbour / not numbered
                        if (node["book"], *key) in known or any(c == key[0] and n > key[1] for c, n in book):
                            unnumbered += 1
                            continue
                    missing[node["book"]] += 1
                    examples[node["book"]].add(raw)
            for value in node.values():
                walk(value, raw)
        elif isinstance(node, list):
            for value in node:
                walk(value, raw)

    walk(template)
    print(f"\nLectionary: {total} verses/ranges referenced, {sum(missing.values())} not found"
          f" ({unnumbered} not numbered separately in this translation, skipped)")
    for book, count in missing.most_common():
        why = "  (book not in bible file)" if book not in books else ""
        print(f"  {count:5} {book}{why}: {', '.join(sorted(examples[book])[:5])}")
    return sum(missing.values())


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    bible = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
        "~/.local/share/lectio/bibles/NABRE.txt")
    template = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        here, "..", "src", "lectionaryTemplate.json")
    books = load_bible(bible)
    print(f"Checking {bible}\n")
    problems = check_books(books)
    print(f"\n{len(BOOKS) - problems}/{len(BOOKS)} books OK")
    translation = os.path.splitext(os.path.basename(bible))[0].upper()
    known = KNOWN_NUMBERING.get(translation, set())
    not_found = check_lectionary(books, template, known) if os.path.exists(template) else 0
    sys.exit(1 if problems or not_found else 0)


if __name__ == "__main__":
    main()
