#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Prints a set's documented print runs (sequential collation) as booster sheets for sets/<code>.json.

Usage: tools/collation_runs.py <page URL or saved page> [--section <text>]

Reads the set's page of the public collation research at lethe.xyz (its collation project has a page per set code; pass
the page's address or a saved copy), which records,
from real booster boxes, each printing's packs: the print runs (strips of the printed sheet) with their cards in printed
order, and how many cards in a row each pack takes from each run. For every run it prints the section (the printing, such
as "New US Pack Anatomy"), the run's description, and a sheet ready to paste:

  "c_a": {"set": "<code>", "run": ["126", "69", ...]}

`run` lists the collector numbers in printed order, a card as often as it is on the strip (the page's links name each
printing, so a showcase copy keeps its own number). The pack structure (which runs a pack takes, how many cards from each,
and how often) is in the page's text, not in its tables: write it as the booster's variants by hand, one slot per run
(`{"count": 3, "sheets": {"c_a": 1}}`), and say in the booster's description which printing it follows and how any rate the
page does not give was derived. --section keeps only the sections whose title contains the text.
"""
import html
import json
import re
import sys
import urllib.request


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (set tools)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def runs(page):
    """(section, run heading, description, [(set, number)]) for every run table, in page order."""
    out = []
    section = subsection = ""
    last_paragraph = ""
    token = re.compile(r"<h2[^>]*>(.*?)</h2>|<h3[^>]*>(.*?)</h3>|<p>(.*?)(?=<p>|<table|<h\d|</body)|<table class=\"sheet\">(.*?)</table>", re.S)
    for m in token.finditer(page):
        h2, h3, para, table = m.groups()
        if h2 is not None:
            section, subsection = text(h2), ""
        elif h3 is not None:
            subsection = text(h3)
        elif para is not None:
            last_paragraph = text(para)
        elif table is not None:
            cards = re.findall(r"scryfall\.com/card/([a-z0-9]+)/([^/\"]+)", table)
            out.append((section, subsection, last_paragraph, cards))
    return out


def key(description, used):
    m = re.match(r"The ([A-Za-z0-9-]+) (common|uncommon|rare|double-faced[a-z ]*|non-double-faced common) run", description)
    base = f"{m.group(2).split()[0][0]}_{m.group(1).lower()}" if m else "run"
    base = re.sub(r"[^a-z0-9_]", "", base.replace("-", "_"))
    name, n = base, 2
    while name in used:
        name, n = f"{base}{n}", n + 1
    used.add(name)
    return name


def main():
    args = sys.argv[1:]
    if not args or args[0].startswith("-"):
        print(__doc__)
        sys.exit(1)
    source = args[0]
    only = args[args.index("--section") + 1] if "--section" in args else None
    page = fetch(source) if source.startswith("http") else open(source, encoding="utf-8").read()
    used = set()
    for section, subsection, description, cards in runs(page):
        if only and only.lower() not in section.lower():
            continue
        sets = sorted({s for s, _ in cards})
        name = key(description, used)
        print(f"# {section} / {subsection}: {len(cards)} cards, {len(set(cards))} distinct")
        print(f"# {description}")
        sheet = {"set": sets[0] if sets else "", "run": [n for _, n in cards]}
        if len(sets) > 1:
            print(f"# WARNING: cards from several sets {sets}; split them or check the run")
        print(json.dumps({name: sheet}, ensure_ascii=False)[1:-1] + ",")
        print()


if __name__ == "__main__":
    main()
