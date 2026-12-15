#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Builds career/drops.json.gz: the limited drops the career's drop shop sells (the PC's third website), each one a group
of products sold together, with what every product holds, its original price and whether it is one of the drop's most
wanted; and the schedule of drop days.

Usage: tools/drop_catalog.py --source <set file> --support <support.tsv> [--cards <cards.jsonl.gz>] [--sets <url> --cache <dir>]
                             [--order chronological|random] [--seed N] [--months N] [--replan] [--report <file>]

Sources:
- the public set file of the drop series (--source): every product, its decks (the cards in the box), its bonus pack
  (one card drawn from a sheet) and its release day; the decks' reprints of other sets come from those sets' files
  (--sets, downloaded into --cache);
- career/drops-retail.tsv: each drop's original price, non-foil and foil, keyed by its collector numbers;
- career/drops-names.json: the shop's names. "strip" drops a brand from the start of a product's name (a licensed
  brand never shows); "names" sets a product's whole name (by the lowest collector number of the series it holds)
  where stripping leaves nothing sensible or the name has the game's own name in it;
- --support: the support dump's support.tsv. A product is sold only when every card it can hold (its bonus sheet's
  too) is fully supported, and (with --cards) every printing it holds is in the game's card data;
- career/mart.json.gz: the market's prices, for how much a product's cards are worth against its price.

Products whose release days are at most a week apart are one drop. A drop's most wanted products ("hot": sold only in
the first hour of each opening) are the third with the most value for their price (at least one).

Schedule: drop days are the 1st and the 16th of each month from SCHEDULE_SINCE. Days up to today keep the drop they
had (careers are replayed with them); later days are planned again unless they are kept with no --replan: in release
order (chronological, skipping drops already scheduled) or at random (--order random, --seed). The season file can
still put another drop on a day (a change's "drop").
"""
import argparse
import datetime
import gzip
import json
import os
import random
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
OUT = os.path.join(ROOT, "career", "drops.json.gz")
RETAIL = os.path.join(ROOT, "career", "drops-retail.tsv")
NAMES = os.path.join(ROOT, "career", "drops-names.json")
MART = os.path.join(ROOT, "career", "mart.json.gz")
SCHEDULE_SINCE = datetime.date(2026, 12, 16)
DROP_DAYS = (1, 16)
GROUP_GAP_DAYS = 7
SUBTYPES = ("secret_lair", "commander")


def load_source(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        return json.load(f)["data"]


def load_other_sets(data, cache, url_template, user_agent):
    """Cards of the other sets the series' decks take reprints from (by uuid), from each set's public file (kept in
    <cache> once downloaded from url_template with {code} filled in)."""
    codes = sorted({c for d in data["decks"] for c in d.get("sourceSetCodes", []) if c != data["code"]})
    cards = {}
    for code in codes:
        path = os.path.join(cache, f"{code}.json.gz")
        if not os.path.exists(path):
            url = url_template.replace("{code}", code)
            print(f"Downloading {url}", file=sys.stderr)
            request = urllib.request.Request(url, headers={"User-Agent": user_agent})
            with urllib.request.urlopen(request, timeout=120) as response, open(path, "wb") as out:
                out.write(response.read())
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for card in json.load(f)["data"]["cards"]:
                cards[card["uuid"]] = dict(card, setCode=code)
    return cards


def numbers_of(text):
    """Collector numbers of a retail row ("012-016", "123,127,132", "1155-1159,1208-1212")."""
    out = set()
    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-")
            out.update(str(n) for n in range(int(a), int(b) + 1))
        elif part:
            out.add(str(int(part)))
    return out


def load_retail():
    rows = []
    for line in open(RETAIL, encoding="utf-8"):
        if not line.strip() or line.startswith("#"):
            continue
        numbers, day, nonfoil, foil, name = (line.rstrip("\n").split("\t") + [""] * 5)[:5]
        cents = lambda v: round(float(v) * 100) if v.strip() else None
        rows.append({"numbers": numbers_of(numbers), "day": day, "nonfoil": cents(nonfoil), "foil": cents(foil), "name": name})
    return rows


def load_support(path):
    full = set()
    for line in open(path, encoding="utf-8"):
        parts = line.rstrip("\n").split("\t")
        if len(parts) >= 2 and parts[1] == "Full":
            full.add(parts[0])
    return full


def load_card_printings(path):
    """(set, number) pairs in the game's card data."""
    have = set()
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            card = json.loads(line)
            for p in card.get("printings", []) or []:
                have.add((str(p.get("set", "")).upper(), str(p.get("collector_number", p.get("number", "")))))
    return have


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def plain_name(name, series_set):
    """A product's name without the series' own name in front ("<series> Drop X" -> "X"), and whether it was a collaboration
    ("<series> x <brand> …")."""
    series = series_set.rsplit(" ", 1)[0]
    stripped, collaboration = True, False
    while stripped:  # "<series> Drop <series> x Y" too
        stripped = False
        for prefix in (f"{series} Drop Series: ", f"{series_set} ", f"{series} Commander Deck ", f"{series} x ", f"{series} "):
            if name.startswith(prefix):
                name, stripped = name[len(prefix):], True
                collaboration |= prefix == f"{series} x "
                break
    return name, collaboration


FINISHES = (" Rainbow Foil", " Galaxy Foil", " Etched Foil", " Etched", " Foil")


def shop_name(first_number, name, collaboration, names):
    # The finish stays on the name ("… Foil"); names: renamed by the lowest series number. A collaboration ("<series> x
    # <brand>: <title>") loses the brand in front ("<shop>: <title>"); with no title of its own it keeps the brand.
    suffix = next((f for f in FINISHES if name.endswith(f)), "")
    base = name[:len(name) - len(suffix)]
    if first_number in names["names"]:
        return names["names"][first_number] + suffix
    name = base
    if not collaboration:
        return name + suffix
    for brand in names["strip"]:
        if name.lower().startswith(brand.lower()):
            rest = name[len(brand):].lstrip(" :-–")
            if rest:
                name = rest[0].upper() + rest[1:]
            break
    return name + suffix


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--support", required=True)
    parser.add_argument("--cards")
    parser.add_argument("--source", required=True, help="the series' public set file (.json or .json.gz)")
    parser.add_argument("--sets", help="address of the other sets' files in the same layout, with {code} for the set code")
    parser.add_argument("--order", choices=("chronological", "random"), default="chronological")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--months", type=int, default=12)
    parser.add_argument("--replan", action="store_true", help="plan again the days after today that already have a drop")
    parser.add_argument("--today", help="YYYY-MM-DD (default: today, UTC)")
    parser.add_argument("--report", help="file for the products left out and why")
    parser.add_argument("--cache", help="folder for the other sets' files the series' decks take cards from (default: no such decks)")
    args = parser.parse_args()

    data = load_source(args.source)
    retail = load_retail()
    names = json.load(open(NAMES, encoding="utf-8"))
    full = load_support(args.support)
    have = load_card_printings(args.cards) if args.cards else None
    mart = {}
    with gzip.open(MART, "rt", encoding="utf-8") as f:
        for name, code, number, _rarity, _flags, eur, eur_foil in json.load(f)["printings"]:
            mart[(code, number)] = (eur, eur_foil)

    code = data["code"]
    cards = {c["uuid"]: dict(c, setCode=data["code"]) for c in data["cards"]}
    if args.cache and args.sets:
        os.makedirs(args.cache, exist_ok=True)
        user_agent = json.load(open(os.path.join(ROOT, "sources.json"), encoding="utf-8")).get("userAgent", "arcanum-classic")
        cards.update({k: v for k, v in load_other_sets(data, args.cache, args.sets, user_agent).items() if k not in cards})
    decks = {d["name"]: d for d in data["decks"]}
    boosters = data.get("booster", {})

    def supported(name):
        return name in full or name.split(" // ")[0] in full

    def key(card, foil, etched=False):
        return f"{card['name']}|{card['setCode']}|{card['number']}" + ("|E" if etched else "|F" if foil else "")

    def value(card, foil):
        eur, eur_foil = mart.get((card["setCode"], card["number"]), (None, None))
        return (eur_foil if foil else eur) or eur_foil or eur or 0

    skipped = {}
    products = []
    for p in data.get("sealedProduct", []):
        if p.get("subtype") not in SUBTYPES or not p.get("releaseDate"):
            continue
        contents = p.get("contents", {})
        name, collaboration = plain_name(p["name"], data["name"])
        pid = slug(name)
        why = []
        if "variable" in contents:
            why.append("contents vary")
        held = []  # (card, foil, etched)
        for ref in contents.get("deck", []):
            deck = decks.get(ref["name"])
            if deck is None:
                why.append(f"deck {ref['name']} missing")
                continue
            for part in ("commander", "displayCommander", "mainBoard", "sideBoard"):
                for e in deck.get(part, []):
                    card = cards.get(e["uuid"])
                    if card is None:
                        why.append(f"card {e['uuid']} missing")
                        continue
                    held += [(card, bool(e.get("isFoil") or e.get("isEtched")), bool(e.get("isEtched")))] * e.get("count", 1)
        for e in contents.get("card", []):
            card = cards.get(e.get("uuid"))
            if card is None:
                why.append(f"card {e.get('name')} missing")
                continue
            held.append((card, bool(e.get("foil")), False))
        bonus = []
        for pack in contents.get("pack", []):
            spec = boosters.get(pack["code"])
            if spec is None or len(spec["boosters"]) != 1:
                why.append(f"bonus pack {pack['code']} unknown")
                continue
            for sheet_name, count in spec["boosters"][0]["contents"].items():
                sheet = spec["sheets"][sheet_name]
                if count != 1 or bonus:
                    why.append("more than one bonus card")
                for uuid, weight in sheet["cards"].items():
                    card = cards.get(uuid)
                    if card is None:
                        why.append(f"bonus card {uuid} missing")
                        continue
                    bonus.append((card, bool(sheet.get("foil")), weight))
        if not held:
            why.append("no cards")
        unsupported = sorted({c["name"] for c, *_ in held + [(b[0],) for b in bonus] if not supported(c["name"])})
        if unsupported:
            why.append("unsupported: " + "; ".join(unsupported))
        if have is not None:
            missing = sorted({f"{c['name']} {c['setCode']} #{c['number']}" for c, *_ in held + [(b[0],) for b in bonus] if (c["setCode"], c["number"]) not in have})
            if missing:
                why.append("not in the card data: " + "; ".join(missing))
        foil = bool(held) and all(f for _, f, _ in held)
        numbers = {str(int(re.sub(r"\D", "", c["number"]) or 0)) for c, *_ in held if c["setCode"] == code}
        rows = [r for r in retail if r["numbers"] & numbers]
        price = None
        for r in rows:
            price = r["foil"] if foil else r["nonfoil"]
            if price:
                break
        if not price:
            why.append("no retail price" + (" (foil)" if foil else ""))
        if why:
            skipped[name] = why
            continue
        worth = sum(value(c, f) for c, f, _ in held)
        if bonus:
            worth += sum(value(c, f) * w for c, f, w in bonus) / sum(w for *_, w in bonus)
        products.append({
            "id": pid,
            "name": shop_name(min((c["number"] for c, *_ in held if c["setCode"] == code), key=lambda n: (len(n), n), default=""), name, collaboration, names),
            "released": p["releaseDate"],
            "price": price,
            "foil": foil,
            "cards": [key(c, f, e) for c, f, e in held],
            "bonus": [[key(c, f), w] for c, f, w in bonus],
            "worth": round(worth),
        })

    # Drops: products released at most GROUP_GAP_DAYS apart.
    products.sort(key=lambda x: (x["released"], x["id"]))
    drops = []
    for product in products:
        day = datetime.date.fromisoformat(product["released"])
        if drops and (day - drops[-1]["_last"]).days <= GROUP_GAP_DAYS:
            drops[-1]["products"].append(product)
            drops[-1]["_last"] = day
        else:
            drops.append({"id": product["released"], "released": product["released"], "products": [product], "_last": day})
    for drop in drops:
        del drop["_last"]
        ranked = sorted(drop["products"], key=lambda x: (-x["worth"] / x["price"], x["id"]))
        hot = {x["id"] for x in ranked[:max(1, len(ranked) // 3)]}
        for product in drop["products"]:
            product["hot"] = product["id"] in hot
            del product["worth"]

    # Schedule.
    today = datetime.date.fromisoformat(args.today) if args.today else datetime.datetime.now(datetime.timezone.utc).date()
    old = []
    if os.path.exists(OUT):
        with gzip.open(OUT, "rt", encoding="utf-8") as f:
            old = json.load(f).get("schedule", [])
    known = {d["id"] for d in drops}
    keep = [s for s in old if datetime.date.fromisoformat(s["day"]) <= today or (not args.replan and s["drop"] in known)]
    for s in keep:
        if s["drop"] not in known:
            sys.exit(f"error: the drop of {s['day']} ({s['drop']}) is no longer in the catalog; a day already played can't change")
    used = {s["drop"] for s in keep}
    kept_days = {s["day"] for s in keep}
    left = [d["id"] for d in drops if d["id"] not in used]
    if args.order == "random":
        random.Random(args.seed).shuffle(left)
    end = today + datetime.timedelta(days=31 * args.months)
    schedule = list(keep)
    day = SCHEDULE_SINCE
    while day <= end and left:
        if day.isoformat() not in kept_days:
            schedule.append({"day": day.isoformat(), "drop": left.pop(0)})
        day = (day.replace(day=16) if day.day < 16 else
               (day.replace(day=1, month=day.month + 1) if day.month < 12 else day.replace(day=1, month=1, year=day.year + 1)))
    schedule.sort(key=lambda s: s["day"])
    # The drop special: one more product each drop day, drawn at random from the products of the other drops (a different
    # one each time). Days already played keep theirs.
    pool = [(d["id"], p["id"]) for d in drops for p in d["products"]]
    taken = {s["special"] for s in schedule if s.get("special")}
    for s in schedule:
        if s.get("special") or datetime.date.fromisoformat(s["day"]) <= today:
            continue
        options = [f"{d}/{p}" for d, p in pool if d != s["drop"] and f"{d}/{p}" not in taken]
        if not options:
            continue
        s["special"] = random.Random(f"special:{s['day']}").choice(sorted(options))
        taken.add(s["special"])

    out = {
        "note": "Prices in US cents (the career's dollars). cards: what a product holds (name|set|number, |F foil, |E etched); "
                "bonus: one card drawn by weight; hot: sold only in each opening's first hour; "
                "schedule special: the day's drop special (drop id/product id), sold with the drop.",
        "drops": drops,
        "schedule": schedule,
    }
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"), ensure_ascii=False)
    print(f"Wrote {os.path.relpath(OUT)}: {len(drops)} drops, {len(products)} products sold, {len(skipped)} products left out", file=sys.stderr)
    for s in schedule[:6]:
        drop = next(d for d in drops if d["id"] == s["drop"])
        special = s.get("special", "").split("/")
        special_name = next((p["name"] for d in drops if d["id"] == special[0] for p in d["products"] if len(special) > 1 and p["id"] == special[1]), None)
        print(f"  {s['day']}: {', '.join(p['name'] + (' *' if p['hot'] else '') for p in drop['products'])}"
              + (f" + special: {special_name}" if special_name else ""), file=sys.stderr)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            for name, why in sorted(skipped.items()):
                f.write(f"{name}: {' | '.join(why)}\n")
        print(f"Left out (why): {args.report}", file=sys.stderr)


if __name__ == "__main__":
    main()
