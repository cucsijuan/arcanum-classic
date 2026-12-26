#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Writes ratings/<set>.json from a pick order, for a set that has no public draft statistics (see draft_ratings.py, which
is always better: an order is an opinion, win rates are results).

Usage: tools/pick_order_ratings.py <set code> <order file> --credit <text> [--also <names file>]

The order file is a JSON object of card name -> rating (the higher, the better the pick) or a text file with a card name
per line, best first ("#12|Card Name|..." lines are read too). Only the set's own cards are kept (and those
named in the --also file, one per line, for a bonus sheet in its boosters), without basic lands, numbered again from 1. Cards of the set that
the order lacks are listed: they get no rating, and the computer players use the game's own for them.
"""
import json
import os
import re
import sys
import unicodedata

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
BASICS = {"Plains", "Island", "Swamp", "Mountain", "Forest"}


def file_name(code):
    """A set code as a file name: "con" can't name a file on Windows, so it takes an underscore, as the game expects."""
    return code + "_" if code in ("con", "prn", "aux", "nul") else code


def key(name):
    """A name without accents, punctuation or case, so "Fire Ice" finds "Fire // Ice"."""
    plain = unicodedata.normalize("NFD", name)
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in plain if not unicodedata.combining(c)).lower())


def read_order(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if text.lstrip().startswith("{"):
        ratings = json.loads(text)
        return sorted(ratings, key=lambda n: -ratings[n])
    lines = [line.strip() for line in text.splitlines()]
    return [line.split("|")[1] if line.startswith("#") and "|" in line else line for line in lines if line and not line.startswith("//")]


def set_cards(code):
    with open(os.path.join(ROOT, "sets", file_name(code) + ".json"), encoding="utf-8") as f:
        return [c if isinstance(c, str) else c["name"] for c in json.load(f)["cards"]]


def main(argv):
    args, credit, also = [], None, []
    it = iter(argv)
    for a in it:
        if a == "--credit":
            credit = next(it)
        elif a == "--also":
            also = read_order(next(it))
        else:
            args.append(a)
    if len(args) != 2 or not credit:
        print(__doc__, file=sys.stderr)
        return 2
    code, order = args[0].lower(), read_order(args[1])
    own = [n for n in set_cards(code) if n not in BASICS]
    known = {}
    for name in own + also:
        known.setdefault(key(name), name)
        known.setdefault(key(name.split(" // ")[0]), name)
    ranked = []
    for name in order:
        card = known.get(key(name))
        if card and card not in ranked:
            ranked.append(card)
    out = {"credit": credit, "set": code, "format": "PickOrder", "cards": {n: {"rank": i} for i, n in enumerate(ranked, 1)}}
    path = os.path.join(ROOT, "ratings", file_name(code) + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")
    missing = [n for n in own if n not in ranked]
    print(f"{path}: {len(ranked)} cards" + (f"; not in the order ({len(missing)}): {', '.join(missing)}" if missing else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
