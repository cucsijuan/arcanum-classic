# Adding a card set

The steps that take a set from "not in the module" to "released". The engine side (where rules code lives and how a mechanic
goes in) is in the engine repository's `docs/engine-map.md`; the script vocabulary is its `docs/card-scripts.md`.

```sh
ENGINE=../g-mtg   # the engine repository's checkout
WORK=<absolute work folder of the set>   # not the game's user data folder
dotnet run --project "$ENGINE/tools/PrepareCardData" -- . "$WORK"   # writes $WORK/card-data.bin
dotnet run --project "$ENGINE/tools/SupportDump" -- . "$WORK/card-data.bin" "$WORK/dump"   # writes $WORK/dump/cards.jsonl.gz
CARDS="$WORK/dump/cards.jsonl.gz"
```

## 1. Choose the set

Run `tools/set_planner.py` as [set-planning.md](set-planning.md) explains; `--detail <code>` lists what blocks the set.

## 2. See what's missing

```sh
dotnet run --project "$ENGINE/tools/SupportDump" -c Release -- . "$CARDS" /tmp/plan
```

`support.tsv` says which cards are fully supported; `why.tsv` says why each other card isn't (an unscripted keyword, a rules line the
importer doesn't understand, a script effect the engine lacks). Filter both by the set's cards. Double-faced cards are listed by their
front face's name.

Run `tools/search_tags.py` (no arguments; it needs network access) once the set's cards are in the source. It asks the source's
search (Scryfall) for each curated `is:` value and writes `search/tags.json.gz`, which ships with the module. Check the counts it
prints, then commit the file with the set. A new set changes which cards the nicknames and tags find, so rerun it for each set.

## 3. Scripts

- `tools/generate_scripts.py "$CARDS"` writes scripts for cards with fixed phrasings (`"generated": true`), including preparation
  cards, "This creature enters prepared" and "Empower Jace N". A script with comments is hand-written and is never overwritten.
- `tools/set_triage.py "$CARDS" /tmp/plan <code> --out triage.md` reports the cards that still need scripts: those blocked by something
  besides the script, grouped by reason, then script-only cards, fewest new lines first. Each rules line is marked `=` (a script has
  it), `≈` (same wording, other numbers or mana), `+` (a keyword) or `·` (new), with the reference script. A new line of several
  sentences gets a sub-list with the same marks for each sentence, when an effect sentence has a reference, so its pieces can be copied
  from those scripts. The trigger condition, the cost before the colon and each effect are separate sentences; an ability word label ("Renew — ") is dropped first. `--write` also copies scripts
  for cards with the same rules text and composes scripts from existing abilities; without it nothing is written to `scripts/`. After
  `--write`, repeat step 2. Hand-written scripts start from the report's reference scripts. The last argument can also be `@file` (the cards named in the file, one per line) instead of a set code; a double-faced card is looked up by its front face's name in `support.tsv`.
- Every other card gets a hand-written `scripts/<oracle id>.json`. Write exactly what the card does: every choice and restriction.
  A Room (one card with two door halves, both permanents) is scripted as `"split": [door, door]`, each door with its own abilities and rules.
- A mechanic the engine lacks goes into the engine first (see `engine-map.md`), with a test, then the script uses it.
- New keywords go into `tools/engine-mechanics.txt` so the planner knows them.
- `tools/collation_runs.py <page>` prints a set's print runs from the collation research as sheets for section 4.
- Repeat step 2 until every card of the set is supported.

## 4. The set file

`sets/<code>.json`: the card list, pack image, limited settings, and the booster sheets and slots exactly as the real product
(official collation percentages; printings by collector number, foil and showcase treatments as printed). Write down any ratio that had
to be derived from published numbers. Check the packs: every sheet non-empty, the right pack size, no unsupported card.

A set code that Windows keeps for a device (`con`, `prn`, `aux`, `nul`) names its files with an underscore: `sets/con_.json`,
`ratings/con_.json` and `tools/themes/con_.json`. The `code` inside the files stays `con`. The tools and the game add the underscore
themselves, so nothing else changes.

A booster kind (under `boosters`, e.g. `collector`) may give its own `"pack": {"image": ..., "seals": [top, bottom]}` like the set's
pack, when its picture differs. Measure the seals on that picture: the crimped top and bottom ends, as fractions of the picture
height. Without them the defaults are 0.07 and 0.06. A kind without its own pack uses the set's.

A booster sold in another shape than a pack (a hanging card, say) gives a `"front"` in its `pack` instead of a picture of the whole
pack: `"front": {"color": "#rrggbb", "parts": [{"from": [left, top, width, height], "to": [left, top, width, height], "fade": 0.078}]}`.
The game lays each part, in order, over the color. `from` is in fractions of the picture as downloaded, `to` in fractions of the
pack's front, which is 0.56 as wide as tall; the game draws the crimped ends (the top 12.3% and bottom 10.3%). A part of a face
photographed at an angle gives `"corners"` instead of `from`: four `[x, y]` points (top left, top right, bottom right, bottom left,
as fractions of the picture), and the game straightens it. `fade` softens a
part's edges, as a fraction of the front's width; an edge on the pack's side isn't faded. Don't give `seals` with a `front`. The
`premium` kind of `sets/ala.json` is the example.

A booster kind sold under a name of its own (a block's booster, listed apart from the set's boosters in the price guide) may give
`"marketProduct"`: the product's name in the price guide. `tools/mart_prices.py` reads it to find the kind's price. Without it, the
script looks for the set's booster by its name. The `premium` kind of `sets/ala.json` is the example: all foil, with sheets from the
block's three sets, sold as "Alara Block All-Foil Booster". The script skips products with "theme" in their name, so a theme booster's
`"marketProduct"` gives the guide's name, e.g. "Kaldheim Theme Booster (Viking)". A booster sold only by the box gives `"marketPieces"` next to
`"marketProduct"`, the number of boosters in the box (24 for the mythic-edition kinds of grn, rna and war): the product is the box, and
`tools/mart_prices.py` divides its price by that number. `tools/mart_prices.py` also lists the printings of the module's sets that were made
only in another language, such as the 36 alternate-art planeswalkers of the Japanese boosters of war.

A booster kind may give `"variants"` instead of `"slots"`: a list of `{"weight": n, "slots": [...]}`, one of which each booster
opened rolls by weight (`weight` defaults to 1). A themed booster (the `jumpstart` kind) has one variant per theme, and each
theme's 20 cards are fixed: one slot per printing, `{"count": n, "wildcard": true, "sheets": {"<set>_<number>": 1}}`, with one
sheet per printing (`{"set": "<code>", "numbers": ["<number>"]}`). Cards from another set (the commander set, a bonus set) use that
set's code on their sheet. The lists come from the public card database's deck files (type "Jumpstart", with each theme's full-art
basic), checked against the publisher's article for names and counts. A theme's weight is 1 when its odds are not published, and
the booster's `description` says so. Such a booster has its own pack picture, like any kind with its own `pack`.

Variants may differ in card count. In the mh2 set booster, the variant with the List slot has 13 game cards and the others have 12.

The `japanese` kind of war has its own print runs (sheets with `"run"`), and half the copies of each planeswalker have its alternate art.
The iko set has these kinds: `collector`; `japanese`, the Draft Booster printed in Japanese, with its own print runs (its Godzilla series
card is nonfoil in 1 booster in 12 and foil in 1 in 60, as published); `japanese-collector`, the Collector Booster printed in Japanese; and
the theme kinds `theme-white`, `theme-blue`, `theme-black`, `theme-red`, `theme-green` and `theme-monsters`, each of 35 cards with its own
pack picture.
The `mythic-edition` kind of grn, rna and war is the Draft Booster plus, one time in three, a foil planeswalker of set med in place of a
common. Each new kind needs its price in `career/career.json` (`boosterPrices`) and its chance in the market's `boosterListed`.

Sets that had Theme Boosters (2018-2022) give one kind per theme: `theme-white`, `theme-blue`, `theme-black`, `theme-red`, `theme-green`,
and the set's special theme (`theme-party` ZNR, `theme-vikings` KHM, `theme-dungeons` AFR, `theme-werewolves` MID, `theme-vampires`
VOW, `theme-ninjas` NEO). ELD has only the five colors, and WAR has the five colors too. GRN and RNA give one kind per guild instead:
`theme-boros`, `theme-dimir`, `theme-golgari`, `theme-izzet` and `theme-selesnya` in GRN, and `theme-azorius`, `theme-gruul`,
`theme-orzhov`, `theme-rakdos` and `theme-simic` in RNA. A set added later that had them needs its own kinds the same way. Each color
kind has 8 variants, built from the public collation data's "theme-*" boosters: 21 to 24 commons, 9 to 13 uncommons, and 1 rare or
mythic in 9 of 10 boosters (2 in 1 of 10). One sheet per weight. Commons and uncommons use `"repeatSheets"`, since the data allows
duplicates. The WAR color kinds follow the same shape with 20 to 24 commons and 10 to 13 uncommons. The guild kinds of GRN and RNA are cut from three printed runs instead: their commons and uncommons sit on sheets with
`"run"` (`runA`, `runB` and `runC`), one variant per split, as the print-run research above describes. ZNR's commons and uncommons, and KHM's uncommons with a showcase version, sit on a sheet apart: published as possible,
with the rate not published (one copy in three, as in the Draft Boosters). The booster's `description` says what is published and
what is derived. Each theme kind has its own pack picture: the box photographed on a hanging card, given as a `"front"` with
`"corners"` of the front face, `"to": [0, 0.123, 1, 0.774]`.

A sheet that holds surge foil printings is marked `"surge": true`. Treatments with different official odds go in separate sheets,
one per treatment, and the slot weights are those odds (the per-slot percentages as published).

A sheet that holds foil-etched printings is marked `"etched": true`. It implies foil. The sheet takes only the printings made etched, so
an etched sheet needs no other flag. Give etched printings their own sheet, as with surge.

A sheet's printings of one card share one chance: the generator picks the card first, then one of its printings on that sheet at
random. So a sheet holds one printing of each card, and a card's other printings on the same booster sheet go on extra sheets with
their own weights (mh2's generator splits each collation sheet this way: a card's showcase and borderless printings, or two basic
land arts, each get a full chance).

A sheet may give `"run": ["126", "69", ...]` instead of `numbers`: the collector numbers of a print run in printed order, with a card
listed as often as it is on the printed strip. A special-treatment copy keeps its own number. The sheet's printings are only those
numbers, so it needs no `numbers`. A slot that draws N cards from a run takes them in a row, from a random place on the strip, wrapping
around at the end, as they are cut from the printed sheet. A slot may weight several run sheets (one is picked per booster), but it
cannot mix run sheets with ordinary sheets: the generator refuses the booster then. A number missing from the card data empties the
sheet, and the pack check reports it.

Print runs use real paper data only: the public collation research at lethe.xyz (its collation project has a page per set code), which records
each printing's runs and pack structure from opened boxes. US, Belgian and Japanese printings differ, so follow the printing the page
names. Digital client packs are not a source. `tools/collation_runs.py <page URL or saved page> [--section <text>]` prints every run
of the page as a ready-to-paste sheet: the section title, the run's description, and `"c_a": {"set": ..., "run": [...]}`. The pack
structure (how many cards come from each run, and how often) is in the page's text and is written by hand as the booster's
`"variants"`, one slot per run. Pick the printing the page says is most common, and say in the booster's `description` which printing
it follows, the rates the page publishes, and how the others were derived. A set the research does not cover keeps random sheets.
`sets/mh1.json` (Draft Booster, New US printing) is an example: runs commonA (white/blue/red), commonB (black/green), commonC1, commonC2,
uncommonA and uncommonB, and 14 variants (7 common structures times 2 uncommon structures). The weights come from the page's rates: C1
in 5/9 of packs, the fourth A card in 1/5, the third B card in 2/15, the fifth C1 card in 4/5 of C1 packs, and foil packs 3-2-4.

A sheet can take its printings from another set. `"set": "<code>"` on a sheet makes its `numbers` refer to that set's printings
(the booster generator uses the sheet's set code in place of the set's own). Two cases use it:
- A companion set's bonus sheet: a sheet of reprints from one set code, in a booster kind with its own slot (the starship set's
  30-card sheet is in the Play Booster at 1 in 25 boosters: its slot weight is 4% of the slot). Its traditional foil printings
  go on a separate sheet with `"foil": true` and the same `"set"`.
- A companion commander set's printings in the main set's Collector Booster: each of its sheets carries `"set": "<commander code>"`,
  so the commander printings are drawn from that set.
The booster `description` states the bonus sheet's odds and how they were taken.

Printings that the official collation article does not list are not excluded on the article's word alone. Research them online first
(community reports, retailer pages, the set's checklist), and only then decide. When the reports give no odds, a bound from them is used
(for example, fewer than one per case of 180 boosters, set at that bound). Say in the booster's `description` that the odds are unknown
and which bound was used.

When a set's official collation article gives the draft or set booster odds only as images, read the odds from the charts. Where a
published slot odd is missing, derive it from the public collation dataset, and say in the booster's `description` how it was derived.

Play Booster odds that the article does not publish come from the public draft data that `tools/draft_ratings.py` caches
(`~/.cache/arcanum/17lands/draft_data_public.<SET>.PremierDraft.csv.gz`). Take the first pick of each pack (`pick_number` 0) and
count its cards by set and rarity. Subtract the fixed slots (the commons, the uncommons, the rare, the bonus-sheet card, and the
land: basic or dual). Two extra cards remain per pack: the wildcard and the foil slot, which the data does not tell apart. Fit the
two slots' rarity splits by maximum likelihood over the packs, with the published odds held fixed (for example, the wildcard's
rare-or-mythic 1 in 12). Count the bonus-sheet card only in the foil slot, since no pack had two. Check the same data for how often
a card that the article places in the land slot (a dual land) shows up in the common slots. Say in the booster's `description`
that the odds are derived, and give the number of packs. When the article's slot odds add up to less than 100% "due to rounding",
scale them up in proportion and say so in the `description`.

A set without a public draft dataset (the download fails, so there is no draft file) takes the Play Booster odds that the article does
not publish from the public collation dataset's booster sheets instead. The booster's `description` says which odds were derived that
way (`sets/spm.json` is an example).

When a set's article gives a booster-wide odd instead of a slot odd (for example, a published share of boosters with two rares or
mythics, or a share with an alternate-treatment rare, or with a land of a special art treatment), the builder holds that figure fixed.
It re-weights the slot shares from the public collation data, and solves for the slot share that gives the published booster-wide
figure. The booster's `description` says which of these odds were derived this way, and gives the published figure each one was solved from.

A fracture foil printing needs no flag. The importer marks it from its `promo_types`, and it has its own collector number. Every special foil listed in the game's `SpecialFoils.cs` is marked the same way, by its own promo kind in `promo_types`. A new treatment has to be added there (see `docs/engine-map.md`, Special foils). One that isn't there shows as a traditional foil.

Echoed and other paired cards: a sheet lists its pairs as `"pairs": [["Card A", "Card B"], ...]` (two names per pair, both on that
sheet). A slot with `"pair": true` gives both cards of one pair per pick, so its `"count"` is the number of pairs and the slot holds
twice as many cards. A pick takes a pair whose two cards are on the sheet and not already in the pack. A pair slot's sheets need
`"pairs"`. See the echoed slot of `sets/fra.json`.

Pack check for every booster kind (the main booster and each kind under `boosters`; 500 packs each). It fails on an empty sheet or a
pack of the wrong size, and it prints the unsupported cards it sees:

```sh
ARCANUM_MODULE_PATH=$PWD ARCANUM_BOOSTER_SET=<code> ARCANUM_CARD_FILE="$CARDS" \
  dotnet test "$ENGINE/tests/Arcanum.Data.Tests" --filter ModuleBoostersOpenWhenProvided --logger "console;verbosity=detailed"
```

`ARCANUM_MODULE_PATH` must be absolute. The tests in this section and in section 9 read the card data from `ARCANUM_CARD_FILE`, which is
`$CARDS` from the top of this page. They do not use the game's user data folder.

Print runs: a set that the print-run research doesn't cover (m11, m12) uses random sheets, as m10 does. m13, m14 and m15 use the US
print runs, with each common layout's share and the foil's kind (a common or basic land 60%, an uncommon 25%, a rare or mythic
rare 15%) derived and disclosed in the booster's `description`.

ala uses the US print runs too. The share of each common layout is derived so that every common but the short-printed one appears
equally often, and the booster's `description` says so. con and arb aren't covered by the research, so they use random sheets.

## 5. Scenes

A set whose cards' art joins into one picture (a scene) lists the scenes in its set file, as `"scenes"`: each with a
`name`, `columns` (cards across; all in one row when left out) and `cards`, the collector numbers row by row from the top
left. A place holds one number, or a list of numbers when the same art is printed under more than one (a surge foil under
another number, for one). A place without a number is an error. The career desk then shows the scenes (`Scenes (N)`).

Research the scenes from the printed set, as follows:

- Group the cards by artist in a run of collector numbers. Find each scene's layout by matching the art along the card edges.
- Check the composed picture by eye before writing the file. So far every scene is in collector-number reading order.
- Take each name from the official product or announcement names, as printed.

Sets with scenes so far: ltr, hob, hoc, ltc.

## 6. Decks

- Archetype decks: one 60-card deck per archetype, `decks/<code>-<colors>.txt` (colors lowercase in WUBRG order, e.g. `tdm-wbg`).
  Run step 7 first, then:
  1. `tools/archetype_stats.py <code>` sums up the 17Lands game data in `~/.cache/arcanum/17lands` into `archetypes.<code>.json`.
  2. `tools/build_archetype_decks.py "$CARDS" <support.tsv> <code>` writes the decks; `--dry-run` lists them without writing.
     The archetypes are the color combinations played in at least 3% of the set's games. The deck rules are in the script's docstring.
     A card's score is its win rate in the archetype, plus a synergy bonus for how much more the archetype's stronger players
     play it than the neighboring two-color archetypes that share a color with it. Cards that the neighbors play much more are
     left out. A creature type that the archetype's decks play heavily is its tribe: its creatures and the cards naming it get a bonus.
     `tools/build_archetype_decks.py` skips tokens that share a card's name.
  A set without 17Lands public data (m19, ori, m10; step 7 comes first, since an old set can have public data after all) gets its decks from a ratings file made by hand (a JSON object of card name
  to rating, from draftsim.com pick orders for m19 and ori; m10 uses an expert review's per-color pick order), passed with
  `--ratings <json> --archetypes WU,UB,... --source <text>`. `--max-color N --max-colorless N` of `tools/build_archetype_decks.py` limit the copies of one color's cards and of colorless cards, so a pair's deck really plays both colors (16 and 10 were used for som, mbs and roe). For a set without public data or pick order, the ratings can come from the bot-draft grades in `ratings/<code>.json`, ranked by win rate (shrunk toward the mean for cards with few games). Its theme file, `tools/themes/<code>.json` (archetype -> note, card text
  regex and creature types, from the set's two-color signpost cards; m10 has none, so its themes follow each color pair's shared
  mechanics), is passed with `--themes <json>`. Cards matching a theme get a bonus, and the deck header prints the theme's note.
  A stats file may carry a `source` field, which the deck header names instead of the 17Lands line. fra's `archetypes.fra.json` is made
  from 17Lands card data per archetype (the set has no public game data yet), so its 13 decks are built like the data sets' decks.
- A set made around three-color groups gets one archetype deck per group, not per color pair. The Alara block (ala, con, arb) has
  five groups: WUG, WUB, UBR, BRG and WRG, so `decks/ala-wug.txt`, `decks/ala-wub.txt` and so on.
  `tools/build_archetype_decks.py --lands-from <set>` adds four copies of each land of that set that taps for exactly the archetype's three colors, or sacrifices itself to find a basic of exactly those colors (the con and arb decks use the lands of ala); the basic lands fill the rest. Only with `--ratings` (a set without game data) do the gold-card bonus and the minimum apply: a card of two or more of the archetype's colors scores 0.03 higher (`GOLD_BONUS`), and each color the spells need gets at least four basic lands (`MIN_BASICS`).
- Competitive Standard decks: `decks/std-<archetype>.txt` (no set code), made by hand from a current tournament meta list. Cards the game
  doesn't support yet are replaced by a card that does the same job in that deck's plan (found by searching for cards with the same
  effect), at a close cost and in the deck's colors, not just any card of the color. Each file's header lists the replacements.
  Refresh them when the format changes.
- Competitive Modern decks: `decks/mod-<archetype>.txt` (no set code), the same way and with the same header line, from a current tournament
  list. The Sunday Modern event takes them as its visitors' `decks` (`career/season.json`); the Standard night takes the `std-*` decks.
- Commander precons: the official decklists as `decks/<code>-<name>.txt`, with the "official decklist" header line. The exact list,
  with collector numbers, foil flags and the basic land printings, can be taken from the deck files a public card database publishes (they list each card's set, number and finish).
  When the printed product has a misprint that a deck can't legally play (for example, a duplicate nonbasic card in a singleton deck),
  the deck file keeps the rest as printed, replaces the extra copy with a basic land of the deck's colors, and says so in a header comment line.
- Other official decks: 60-card theme decks as `decks/<code>-theme-<name>.txt` and Welcome Decks, with the "official decklist" header
  line, taken from the same public deck files as the commander precons (type "Welcome Deck" for the Welcome Decks). A Welcome Deck
  sold as one 40-card deck is `decks/<code>-welcome-<color>.txt`. A Welcome Deck sold as two 30-card half-decks (the box's color
  plus one of the other four colors) is one 60-card file per pair, `decks/<code>-welcome-<color1>-<color2>.txt`, with the colors in
  white, blue, black, red, green order. Every pair is equally likely, which matches the box: its color is uniform and the other half
  is uniform among the four. Sample Decks given in two versions per color (A and B) are ten pairs per version, one file for each pair
  and version: `decks/<code>-welcome-<color1>-<color2>-a.txt` and `-b.txt`. Theme decks are sold in the career store at their retail price. Welcome Decks are free in real life, so
  they are not sold: they are listed in `career/career.json` as `giftDecks` (see *Career*), one entry per file.
  Intro Packs (a 41-card deck sold with a booster) are `decks/<code>-theme-<name>.txt` like theme decks. List each one in the career
  precons with `"boosters": 1, "boosterSet": "<code>"` and its retail price, so the store sells the deck with its booster.
  Event Decks (a 60-card deck with a 15-card sideboard, sold alone) are `decks/<code>-theme-<name>.txt` with a `Sideboard` section, listed
  in the career precons with their retail price and no booster.
  Booster Battle Packs are sold as one career entry with two boosters. Return to Ravnica and Gatecrash have `decks/<set>-battle-<guild>.txt` decks of 22 cards with a `# format: booster-battle` line, and use `"pick": 2` of five of them. Magic 2013 has five 20-card decks `decks/m13-battle-<colors>.txt`, sold in the five pairs seen in opened packs (`"contents"`). Magic 2012 has ten 10-card halves `decks/packs/m12-battle-<color>-<a|b>.txt`, each pack holding four halves of four different colors (`"contents"`). The pack structure of each product is in the `sealedProduct` entry of the set's file at mtgjson.com.
  The MTGJSON lists of Intro Packs and Event Decks can name older cards from outside the set. Those cards need scripts too.
- Completeness check, once the set is finished: compare the official deck lists of the set code, by deck type (Commander, Intro Pack,
  Planeswalker Deck, Clash Pack, Starter Kit, Theme Deck, Welcome Deck or Sample Deck), with `decks/`, and add every missing deck with
  its `career/career.json` entry. Precons go to `precons` with their real price (an Intro Pack with its booster, as above). Commander
  decks also go to the commander night's `decks`. Welcome Decks go to `giftDecks`, the 30-card ones as their ten pairs. A new name
  prefix in `matchmaking` `deckPower` gives starter decks 1 and tournament decks 3; other decks get 2 without an entry. The
  non-Commander decks also go to the casual night's `decks`. Not counted: bundle land packs, digital-only decks and the deck
  builder's toolkits.

## 7. Draft ratings

The file `ratings/<code>.json` gives the computer drafters, and the career drafts' grades, a view of each card. Use the
best source the set has, in this order:

1. **Public statistics.** For a set that can be drafted, run `tools/draft_ratings.py <code> [format]` (format default
   PremierDraft). It downloads the set's public game and draft datasets into `~/.cache/arcanum/17lands` and writes
   `ratings/<code>.json`, which ships with the module. Try it first, also with the TradDraft format
   (`tools/draft_ratings.py <code> TradDraft`) when the set's game data is only published in that one. Always try it first even
   for an old set: sets re-released for drafting on a digital client can have public data (ktk did, and `draft_ratings.py` worked
   for it). Statistics always win:
   replace a pick order with them when the set's data is published.
2. **A pick order**, only when one is known good. A set with no public dataset (the download fails and no
   `ratings/<code>.json` is written) can use a pick order: Draftsim's pick order page for that set, or a community pick order
   compiled from public draft picks. Open the page in a browser and read its text. Parse each pick line (rank, card name,
   rating out of 5 when the page shows one) into a JSON object of card name to rating, one entry per card; if the page shows
   only the pick order, use a rank-based rating instead, where the higher the number, the better the pick (for a community
   order: rating = 230 − rank). That file is an input to the deck builder only (section 6, `--ratings`). The order also becomes
   `ratings/<code>.json` with `tools/pick_order_ratings.py <code> <order file> --credit <text>` (add `--also <names file>`
   for a bonus sheet's cards; its docstring has the order file formats). Those sets have a pick order in `ratings/` and no
   win rates, so the grades show the card's place. The sets m19, mh1, mh2 and spm use Draftsim's pick
   order this way (no 17Lands data).
3. **Games between the computer players**, when neither exists. The game's optional test `BotDraftTests` drafts the set
   with the computer players and writes the win rates of their games to `ratings/<code>.json` (format `BotDraft`, with
   a credit that says so). Run it from the game repository with `ARCANUM_MODULE_PATH` set to this module and the card data
   the other optional tests need (see the game's `docs/building.md`):
   `ARCANUM_BOT_RATINGS=<code> dotnet test tests/Arcanum.Data.Tests`. The default is 270 drafts (about 30 minutes for 300).
   Before running it, keep a copy of the file that is there, if any. Then check the new file against that copy:
   `ARCANUM_RATINGS_CHECK=<code>` with `ARCANUM_RATINGS_A=<new file>` and `ARCANUM_RATINGS_B=<copy>` (or no `ARCANUM_RATINGS_B`
   when there was no file). Keep the better one: the check prints the first file's share of the wins with its 95% interval.
   The bot ratings are the last resort, since they say how the computer players do, not how people do.

The theme file `tools/themes/<code>.json` is written from the set's two-color signpost uncommons: for each archetype, a note,
a card text regex and the creature types it favors. It is needed for the deck builder (section 6).

Commit the ratings file with the set.

## 8. Career

Add the set to `career/career.json`: `sets` and `featured` (booster shelf), and commander precons to `precons` with a price and to
the commander night's `decks`. The archetype decks go to the regulars' `decks` (`opponents`) and to the `decks` of the constructed
events that take all archetype decks (the Saturday tournament and the monthly championship). The starter decks and the store's
60-card decks are the ten official Foundations Starter Decks (`fdn-starter-*`), so a new set's archetype decks go to neither
`starter` nor `precons`; a set's official 60-card products (theme decks, starter kits) do go to `precons`. A new set's welcome
decks go to `giftDecks`, the free decks a prize with `giftDeck` gives (the Saturday tournament's first prize; a season can add it to other events) (see the game's `docs/career-mode.md`, *Store and economy*).

The store sells a booster kind only when `boosterPrices` has a price for it (`set` and `collector` are the usual kinds). A new kind
needs its entry there, or it is not sold. The `jumpstart` kind is priced at 450, like a Play Booster, since the real product has the
same retail price. The `premium` kind of the Alara block (`ala`) is priced at 1199, its real price. A theme booster is priced at 700
and listed with a chance of 0.1 (`boosterListed`), so a new special theme needs both entries in `career/career.json`.

### Career texts

The mailbox's texts, the owner's guided tour and the starter decks' pitches are in `career/career.json` too. A starter deck
without a pitch still shows, with its most valuable card as the key card.

| Key | Meaning |
|---|---|
| `starter.pitches` | by starter deck name: `keyCard` (a card of that deck), `text` (how it wins, in plain words), `style`, `difficulty` (1 easy to 3 for experienced players) and `also` (a few more cards of the deck). The cards named must be in the deck |
| `mail` | the mailbox: `service` (the mail service's name), `owner` (the store owner), `welcomeSubject`, `welcome` (paragraphs), `welcomeLink`, `giftSubject`, `gift`, `challengeSubjects` and `challenges` (a daily match's challenge, picked for that day's match). The texts may hold `{owner}`, `{store}`, `{forum}`, `{mart}`, `{player}`, `{cash}`, `{boosters}`, `{featured}`, `{perDay}`, `{win}`, `{winBoosters}`; a challenge also `{name}`, `{style}` and `{colors}` |
| `tour` | the owner's guided tour: a list of `{target, text}`. Targets: `mail`, `tab:mail`, `tab:store`, `tab:mart`, `web:<page>` (forum, regulars, challenges, standings, cards), `room:<spot>`, `store:<spot>`, or `""` for a step that lights nothing |

The owner's portrait for the tour is `kit/career/owner.png` in the art pack; without it the owner's initial is shown.
How they are shown is in the game's `docs/career-mode.md`, *Mailbox* and *Guided tour*.

### Drop shop catalog

The drop shop sells limited drops. Its settings are the `drops` section of
`career/career.json`: `since`, `name`, `tagline`, `intro`, `logo`, `pack` and `packSeals` (the pack picture of an opened order),
`openings` (UTC times, `"HH:mm"`, when a drop day opens), `hotMinutes` (how long the most wanted products last after each opening),
`regularHours` (how long the others are on sale from the first opening), `limit` (copies of a product one player can order in a
drop), `queueSeconds`, `mailSubject` and `mail` (the mail an arrived order sends; `{product}` and `{shop}` are filled in).

`career/drops.json.gz` is built by `tools/drop_catalog.py` from the drop series' public set file. Do not edit it by hand:

```sh
tools/drop_catalog.py --source <series set file> --support "$WORK/support.tsv" --cards "$CARDS" \
    --sets <address of the other sets' files, with {code}> --cache <folder> --report "$WORK/drops-report.txt"
```

- `--source`: the series' set file (`.json` or `.json.gz`): every product, its decks, its bonus sheet and its release day.
  A deck that takes cards from another set needs that set's file (`--sets`, downloaded into `--cache`). Without `--cache`
  such decks are not used.
- `--support`: `support.tsv` from SupportDump (step 2). A product is offered only when every card it can hold (its bonus sheet
  too) is fully supported. With `--cards`, every printing it holds must also be in the card data. `--report` lists the products
  left out and why.
- `career/drops-retail.tsv`: each drop's original price, non-foil and foil, keyed by collector number.
  `career/drops-names.json`: the shop's names. The series' own prefixes are removed from a product's name (repeatedly). A
  collaboration name ("<series> x <brand> <title>") loses the brand in front, so it reads "<shop name>: <title>"; a
  collaboration with no title of its own keeps the brand. `strip` lists the brands that may be dropped that way; other names
  keep any brand they contain. `names` sets a whole name, keyed by the product's lowest series collector number. The finish
  suffix (Foil, Rainbow Foil, Etched and the like) stays on the name. A name must not carry a licensed brand.
- `career/mart.json.gz` (the market's prices): the most wanted products are the third of a drop's products with the most value
  for their price, at least one.
- Schedule: drop days are the 1st and the 16th of each month, from the tool's start day. `--months` sets how far ahead it plans
  (default 12). `--order chronological` (the default) releases the drops in order; `--order random --seed N` shuffles them.
- Drop special: each drop day also gets one more product, drawn at random (seeded by the day) from the products of the other
  drops, a different one each day. The schedule keeps it as `special` (`<drop id>/<product id>`). A day up to `--today` keeps
  its special, and a day that has none gets one only after `--today`.
- Days up to `--today` (default: today, UTC) keep their drop, since careers replay them. Later days that already have a drop are
  kept, unless `--replan` plans them again.

Rerun it after the support of the module's cards grows and before each release. Use `--replan` only for the days after today.
A season file can still put another drop on a day (see the game's `docs/career-mode.md`, *Drop shop*).

When the scripts use new vocabulary, the manifest's `apiVersion` must match the engine's `ContentModule.SupportedApiVersion`
(`src/Arcanum.Data/Modules/ContentModule.cs` in the main repository).

## 9. Soak

```sh
ARCANUM_MODULE_PATH=$PWD ARCANUM_SMOKE_SET=<code> ARCANUM_SMOKE_GAMES=500 ARCANUM_CARD_FILE="$CARDS" \
  dotnet test "$ENGINE/tests/Arcanum.Data.Tests" --filter SetGamesPlayWithoutErrorsWhenProvided --logger "console;verbosity=detailed"
```

`ARCANUM_MODULE_PATH` must be absolute. Fix every error it reports; its list of cards never cast shows what the decks never reach.
The decks have two colors; run it again with `ARCANUM_SMOKE_COLORS=3` for a set of three-color cards (the cards of that many colors go
in first). A game still running after 30 s is reported with its turn, its event count and its last 12 events, which shows where it stalls.

To soak a reprint list's cards instead of a set's, write the card names to a file, one per line, and set `ARCANUM_SMOKE_CARDS` to its
absolute path in place of `ARCANUM_SMOKE_SET`. The games then use those cards; a name the card data doesn't have is skipped.

## 10. Release

Before the release, translate the module's new texts: the questions and target texts of the new scripts (`may`, `mayPay`,
`mayPayX`, `opponentChooses`, `temptingOffer`, `label`, and the `text` of `targets`, `aura`, `chooseEffect`, `options` and
`drawInstead`), the booster descriptions in `sets/<code>.json`, the formats and the career texts. Run the game repository's
tool with the module (`MODULE` is its absolute path):

```sh
(cd "$ENGINE" && dotnet run --project tools/ExtractTexts -- --module "$MODULE")   # fills locale/module.pot and locale/*.po
```

Fill the empty entries of `locale/es.po`, reusing the wording of similar entries already in the file. Then run the same
command with `--check`, which fails while an offered language has texts left. The module's release workflow runs that check.
See the game's `docs/localization.md`.

Run `python3 tools/mart_prices.py` before each release. It rewrites `career/mart.json.gz`, the printings and real-world prices
the online singles market (CardMart) lists. It keeps the card data source's paper, English, non-digital printings of cards
legal in the formats `sources.json` includes, and skips token-like set types. Prices are frozen per run, so every player and
the career service work out the same market. Commit the new file with the release. The same run also writes the real-world
price of each sealed booster the module's sets open (the play or draft booster and the kinds under `boosters` in
`sets/<code>.json`), read from the sealed-product price guide named in `sources.json` (`sealed`). It needs network access
to that guide. A booster without a price there is left out, and the store charges its store price for it. The run also
appends the rotating format's sets to the catalog's `standard` history when that list changed (dated the day it runs);
the store sells only those sets' boosters from `standardBoostersSince`. A set's era (new, mid, old) comes from
its release date, so a set added since the last run is listed only after this run. `mart.since` in `career/career.json` is the
first day the market is open. It only needs to be set once, to a date no later than the release that first ships the market
(it is 2026-12-01). Later releases leave it. Careers before that day replay unchanged, since the market changes nothing but its own purchases.

Bump the module version (and the engine API version when the module needs new engine features), then follow the release workflow.
The workflow makes `card-data.bin` with `tools/PrepareCardData` from the game repository's `main` branch, so that branch must
have the tool before the tag is pushed.

After the module's tag is pushed, publish the version to the career service from the game repository. Build the card data file with `dotnet run --project tools/PrepareCardData -- <module dir> <work dir>` (writes `<work dir>/card-data.bin`) and `dotnet run --project tools/SupportDump -- <module dir> <work dir>/card-data.bin <dump dir>` (writes `<dump dir>/cards.jsonl.gz`). Then run `server/Arcanum.CareerService/deploy/publish-content.sh <module dir> ubuntu@arcanum-career.duckdns.org <dump dir>/cards.jsonl.gz`. Every new module version must be published: until it is, the service answers `Unsupported` to syncs of careers that use that version. The game release does not do it; the release workflow deploys only the service.
