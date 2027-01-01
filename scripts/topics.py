#!/usr/bin/env python3
"""Keep the site's broad topics in step with the studies.

Each study lists its own detailed tags under `topics:` in its front matter.
Those tags stay in the file as search words. What visitors see is a short list
of broad topics, set in _data/themes.yml. Each broad topic lists the detailed
tags that belong to it.

This script reads every study, maps its tags to broad topics, keeps the one to
three that fit best, picks three related studies for each page, and writes the
result to _data/study_topics.yml.

    python3 scripts/topics.py          # rebuild _data/study_topics.yml
    python3 scripts/topics.py --check  # change nothing; fail if anything is out of step

Run it every time a study is added or its tags change. The check fails when a
study uses a tag that no broad topic lists, so a new detailed tag can never turn
into a new topic by accident. Fix it by adding the tag to the right broad topic
in _data/themes.yml, then run the script again.
"""
import collections
import glob
import os
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEMES = os.path.join(ROOT, "_data", "themes.yml")
OUT = os.path.join(ROOT, "_data", "study_topics.yml")
MAX_SHOWN = 3      # most broad topics shown on one study page
KEEP_RATIO = 0.5   # a second or third topic must score at least half the best one
RELATED = 3


def front_matter(path):
    text = open(path, encoding="utf-8").read()
    if not text.startswith("---"):
        return None
    return yaml.safe_load(text.split("---", 2)[1]) or {}


def load():
    themes = yaml.safe_load(open(THEMES, encoding="utf-8"))
    order = [t["name"] for t in themes]
    tag_to = collections.defaultdict(list)
    for t in themes:
        for tag in t.get("tags") or []:
            tag_to[tag].append(t["name"])
    studies = []
    for path in sorted(glob.glob(os.path.join(ROOT, "_studies", "*.md"))):
        fm = front_matter(path)
        if fm is None:
            continue
        name = os.path.splitext(os.path.basename(path))[0]
        studies.append({
            "url": "/studies/%s/" % name,
            "file": os.path.relpath(path, ROOT),
            "title": fm.get("title", name),
            "tags": [str(x) for x in (fm.get("topics") or [])],
            "books": [str(x) for x in (fm.get("books") or [])],
            "date": str(fm.get("date", "")),
        })
    return order, tag_to, studies


def broad_topics(study, order, tag_to):
    score = collections.Counter()
    first = {}
    for i, tag in enumerate(study["tags"]):
        owners = tag_to.get(tag, [])
        if not owners:
            continue
        weight = 1.0 / len(owners)
        for name in owners:
            score[name] += weight
            first.setdefault(name, i)
    if not score:
        return []
    # Most matching tags first; on a tie, the topic whose tag the study lists first.
    ranked = sorted(score, key=lambda n: (-round(score[n], 6), first[n], order.index(n)))
    best = score[ranked[0]]
    chosen = [ranked[0]]
    # The topic of the study's first-listed tag is its main subject, so it always shows.
    lead = min(first, key=lambda n: (first[n], order.index(n)))
    if lead not in chosen:
        chosen.append(lead)
    for n in ranked[1:]:
        if len(chosen) >= MAX_SHOWN:
            break
        if n not in chosen and score[n] >= best * KEEP_RATIO:
            chosen.append(n)
    return sorted(chosen, key=lambda n: (-round(score[n], 6), first[n], order.index(n)))


def related_studies(studies):
    out = {}
    for a in studies:
        scored = []
        ta, ba, ca = set(a["tags"]), set(a["books"]), set(a["broad"])
        for b in studies:
            if b is a:
                continue
            s = 3 * len(ta & set(b["tags"]))
            s += 2 * len(ca & set(b["broad"]))
            if a["broad"] and b["broad"] and a["broad"][0] == b["broad"][0]:
                s += 2
            if a["books"] and b["books"] and a["books"][0] == b["books"][0]:
                s += 2
            s += 0.5 * min(3, len(ba & set(b["books"])))
            if s > 0:
                scored.append((-s, b["title"], b["url"]))
        scored.sort()
        out[a["url"]] = [u for _, _, u in scored[:RELATED]]
    return out


def build():
    order, tag_to, studies = load()
    problems = []
    for s in studies:
        missing = [t for t in s["tags"] if t not in tag_to]
        for t in missing:
            problems.append('%s uses the tag "%s", which no broad topic lists' % (s["file"], t))
        s["broad"] = broad_topics(s, order, tag_to)
        if not s["broad"]:
            problems.append("%s has no broad topic" % s["file"])
    rel = related_studies(studies)
    data = {s["url"]: {"topics": s["broad"], "related": rel[s["url"]]} for s in studies}
    header = ("# Written by scripts/topics.py. Do not edit by hand: change _data/themes.yml\n"
              "# or a study's tags, then run python3 scripts/topics.py.\n")
    body = yaml.safe_dump(data, sort_keys=True, allow_unicode=True, width=1000)
    return header + body, problems, studies, order


def main():
    check = "--check" in sys.argv
    text, problems, studies, order = build()
    current = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
    counts = collections.Counter(n for s in studies for n in s["broad"])
    for p in problems:
        print("PROBLEM: " + p)
    if check:
        stale = current != text
        if stale:
            print("PROBLEM: _data/study_topics.yml is out of date. Run python3 scripts/topics.py")
        if problems or stale:
            sys.exit(1)
        print("OK: %d studies, %d broad topics, every tag mapped." % (len(studies), len(counts)))
        return
    if problems:
        print("Not written. Fix the problems above first.")
        sys.exit(1)
    open(OUT, "w", encoding="utf-8").write(text)
    print("Wrote %s for %d studies." % (os.path.relpath(OUT, ROOT), len(studies)))
    for n in order:
        print("  %3d  %s" % (counts.get(n, 0), n))


if __name__ == "__main__":
    main()
