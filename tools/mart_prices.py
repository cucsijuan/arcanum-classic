#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Builds career/mart.json.gz: the printings the career's online singles market (the PC's second website) can list, with
the price a copy sold for when this was run, and the era of each set.

Usage: tools/mart_prices.py [printings.jsonl]

Reads the card data source's printings (its "default cards" bulk file, downloaded unless a local copy is given) and
keeps every paper printing of a card the game knows (legal in one of the formats sources.json includes), with its
average euro price, non-foil and foil (the source's figures, in cents). The prices are frozen here so every player and
the career service work out the same market; run it again before each module release to bring them up to date.

It also writes the real-world price of each sealed booster the module's sets open (sets/*.json: the play or draft
booster and the kinds under "boosters"), from the sealed-product price guide named in sources.json ("sealed"), and the
sets of the rotating format: the store sells only those boosters (plus the week's set), the market lists the others.
"standard" keeps every change with the day this tool first saw it, so older days keep the list they had.

Eras (what decides how often a set's cards are listed):
- "new": released on or after the first expansion or core set that is still legal in the rotating format;
- "mid": released on or after the first set of the non-rotating format that starts in 2003 (MID_SINCE);
- "old": the rest.
"""
import datetime
import gzip
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
OUT = os.path.join(ROOT, "career", "mart.json.gz")
USER_AGENT = "arcanum-classic mart_prices"
MID_SINCE = "2003-07-28"
# Set kinds that aren't cards one buys as singles (oversized, souvenirs, digital-only, tokens).
SKIP_SET_TYPES = {"token", "memorabilia", "alchemy", "minigame", "vanguard", "planechase", "archenemy", "treasure_chest"}
RARITY = {"common": "c", "uncommon": "u", "rare": "r", "mythic": "m", "special": "s", "bonus": "b"}


def fetch_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def printing_lines(path):
    if path:
        with open(path, encoding="utf-8") as f:
            yield from f
        return
    sources = json.load(open(os.path.join(ROOT, "sources.json"), encoding="utf-8"))["printings"]
    index = fetch_json(sources["index"])
    url = index[sources.get("downloadField", "download_uri")]
    print(f"Downloading {url}", file=sys.stderr)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request) as response:
        stream = gzip.GzipFile(fileobj=response) if response.headers.get("Content-Encoding") == "gzip" or url.endswith(".gz") else response
        for raw in stream:
            yield raw.decode("utf-8")


def cards_in_english_first(lines, ours):
    """The source's printings in English, then those of the module's sets that were only made in another language (as the game's card data has them)."""
    english, others = set(), []
    for line in lines:
        line = line.strip().rstrip(",")
        if not line.startswith("{"):
            continue
        c = json.loads(line)
        if c.get("lang", "en") == "en":
            english.add((c["set"], c["collector_number"]))
            yield c
        elif c["set"].upper() in ours:
            others.append(c)
    for c in others:
        if (c["set"], c["collector_number"]) not in english:
            english.add((c["set"], c["collector_number"]))
            yield c


def cents(value):
    try:
        return round(float(value) * 100) if value is not None else None
    except ValueError:
        return None


def number_key(number):
    match = re.match(r"(\d*)(.*)", number)
    digits, rest = match.group(1), match.group(2)
    return (int(digits) if digits else 1 << 30, rest)


def standard_history(in_standard):
    """The rotating format's sets as this run sees them, appended to the history already in the catalog when it changed."""
    history = []
    if os.path.exists(OUT):
        with gzip.open(OUT, "rt", encoding="utf-8") as f:
            history = json.load(f).get("standard", [])
    if not history or sorted(history[-1]["sets"]) != in_standard:
        history.append({"since": datetime.date.today().isoformat(), "sets": in_standard})
    return history


BOOSTER_SKIP = ("sample", "omega", "holiday", "topper", "prerelease", "promo", "theme", "seeded", "six card", "sleeve",
                "showdown", "special edition", "bundle", "welcome", "vol.", "basic", "tournament", "chocobo", "starter")


def booster_name_matches(name, kind):
    """Whether a sealed product's name is a booster of this kind (None: the play or draft booster)."""
    n = name.lower()
    if any(word in n for word in BOOSTER_SKIP):
        return False
    if kind is None:
        return "booster" in n and not any(k in n for k in ("collector", "set booster", "jumpstart", "premium"))
    return f"{kind} booster" in n


def booster_prices(market_ids):
    """Euro cents of each module set's boosters, by set code and kind ("" for the play or draft booster)."""
    sealed = json.load(open(os.path.join(ROOT, "sources.json"), encoding="utf-8"))["sealed"]
    print("Downloading the sealed-product price guide", file=sys.stderr)
    singles = {p["idProduct"]: p["idExpansion"] for p in fetch_json(sealed["singles"])["products"]}
    everything = fetch_json(sealed["products"])["products"]
    products = [p for p in everything if p.get("idCategory") == sealed["boosterCategory"]]
    guide = {g["idProduct"]: g for g in fetch_json(sealed["priceGuide"])["priceGuides"]}
    out = {}
    for name in sorted(os.listdir(os.path.join(ROOT, "sets"))):
        if not name.endswith(".json"):
            continue
        definition = json.load(open(os.path.join(ROOT, "sets", name), encoding="utf-8"))
        code = definition.get("code", name[:-5]).upper()
        expansions = {}
        for product, count in market_ids.get(code, {}).items():
            if product in singles:
                expansions[singles[product]] = expansions.get(singles[product], 0) + count
        if not expansions or "pack" not in definition:
            continue
        # A set's singles may sit in several of the guide's expansions (its extras apart): the boosters are in one of them.
        rank = {e: i for i, e in enumerate(sorted(expansions, key=expansions.get, reverse=True))}
        for kind in [None] + sorted((definition.get("boosters") or {}).keys()):
            # A booster kind sold under a name of its own (a block's booster, listed apart from the set) gives it as "marketProduct".
            own = ((definition.get("boosters") or {}).get(kind) or {}).get("marketProduct")
            # Boosters only sold by the box: the box is the product, and "marketPieces" the boosters in it.
            pieces = ((definition.get("boosters") or {}).get(kind) or {}).get("marketPieces", 1)
            matches = [p for p in (everything if pieces > 1 else products) if (p["name"] == own if own else p["idExpansion"] in rank and booster_name_matches(p["name"], kind))]
            # The plain booster: a play booster, else a draft booster, else the set's only booster.
            matches.sort(key=lambda p: (rank.get(p["idExpansion"], 0), 0 if "play booster" in p["name"].lower() else 1 if "draft booster" in p["name"].lower() else 2, len(p["name"])))
            price = None
            for product in matches:
                g = guide.get(product["idProduct"], {})
                value = g.get("trend") or g.get("avg30") or g.get("avg")
                if value:
                    price = round(value * 100 / pieces)
                    print(f"  {code} {kind or 'booster'}: {product['name']} {price / 100:.2f}", file=sys.stderr)
                    break
            if price is None:
                print(f"  {code} {kind or 'booster'}: no price", file=sys.stderr)
                continue
            out.setdefault(code, {})[kind or ""] = price
    return out


def main():
    sources = json.load(open(os.path.join(ROOT, "sources.json"), encoding="utf-8"))["cards"]
    formats = sources.get("includeIfLegalIn", [])
    skip_layouts = set(sources.get("excludeLayouts", []))
    rows = []
    market_ids = {}  # code -> {sealed-market product id of a single: count}
    sets = {}  # code -> (released, type)
    legal_share = {}  # code -> [standard-legal printings, printings]
    ours = {name[:-5].rstrip("_").upper() for name in os.listdir(os.path.join(ROOT, "sets")) if name.endswith(".json")}
    for c in cards_in_english_first(printing_lines(sys.argv[1] if len(sys.argv) > 1 else None), ours):
        if c.get("digital") or "paper" not in c.get("games", []) or c.get("oversized"):
            continue
        if c.get("layout") in skip_layouts or c.get("set_type") in SKIP_SET_TYPES:
            continue
        legal = c.get("legalities", {})
        if not any(legal.get(f) in ("legal", "restricted") for f in formats):
            continue
        code = c["set"].upper()
        sets.setdefault(code, (c.get("released_at", ""), c.get("set_type", "")))
        if c.get("cardmarket_id"):
            ids = market_ids.setdefault(code, {})
            ids[c["cardmarket_id"]] = ids.get(c["cardmarket_id"], 0) + 1
        if "Basic Land" not in c.get("type_line", ""):
            share = legal_share.setdefault(code, [0, 0])
            share[0] += legal.get("standard") == "legal"
            share[1] += 1
        prices = c.get("prices") or {}
        eur, eur_foil = cents(prices.get("eur")), cents(prices.get("eur_foil"))
        finishes = c.get("finishes", [])
        nonfoil, foil = "nonfoil" in finishes, "foil" in finishes or "etched" in finishes
        if (eur is None or not nonfoil) and (eur_foil is None or not foil):
            continue  # nobody sells it (no price for any finish it comes in)
        rows.append([c["name"], code, c["collector_number"], RARITY.get(c.get("rarity", ""), "c"),
                     (1 if nonfoil and eur is not None else 0) | (2 if foil and eur_foil is not None else 0),
                     eur if nonfoil else None, eur_foil if foil else None])

    # A card's other printings in the same set are its special arts (the first collector number is its usual art).
    first = {}
    for name, code, number, *_ in rows:
        key = (code, name)
        if key not in first or number_key(number) < number_key(first[key]):
            first[key] = number
    for row in rows:
        if first[(row[1], row[0])] != row[2]:
            row[4] |= 4

    in_standard = sorted(code for code in sets if legal_share.get(code, [0, 0])[1] >= 20
                         and legal_share[code][0] >= 0.9 * legal_share[code][1])
    standard = [sets[code][0] for code in in_standard if sets[code][1] in ("expansion", "core")]
    new_since = min(standard) if standard else "9999-12-31"
    eras = {code: "new" if released >= new_since else "mid" if released >= MID_SINCE else "old"
            for code, (released, _) in sorted(sets.items())}
    rows.sort(key=lambda r: (r[1], number_key(r[2])))
    out = {
        "note": "Prices in euro cents per copy [non-foil, foil]; flags: 1 non-foil sold, 2 foil sold, 4 special art.",
        "midSince": MID_SINCE, "newSince": new_since, "eras": eras,
        "standard": standard_history(in_standard),
        "boosters": booster_prices(market_ids),
        "printings": rows,
    }
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"), ensure_ascii=False)
    counts = {era: sum(1 for e in eras.values() if e == era) for era in ("old", "mid", "new")}
    print(f"Wrote {os.path.relpath(OUT)}: {len(rows)} printings, sets by era {counts}, new since {new_since}", file=sys.stderr)


if __name__ == "__main__":
    main()
