# How Better Loot Tables works

The detail behind the mod: how the tables are built, the numbers, and how to rebuild them.

SPT 5.0's loot with SPT 4.1's loot data added where the two agree. A server mod for SPT 5.0.

SPT 5.0's loot comes from about 460–620 raids a map on live 1.x (Ground Zero 267; SPT 5.0.0). That's plenty to see what BSG changed in 1.x, but an item that turns up once in 500 raids can easily go unseen at a given spot.
SPT 4.1's comes from about 13,500 raids a
map on 0.16.9. Every chance in both is a count over its raids, so each loot spot and container can be tested:

- **BSG didn't change it** (within chance, with some leniency): 4.1's many raids set its chances, and items 5.0's
  few raids missed come back.
- **BSG changed it** (beyond chance and beyond a tolerance band): 5.0's stays, untouched.
- **New in 1.x** (spots, items, containers 4.1 never had): 5.0's, untouched.

Never changed: how many loose items a raid has, container spawn chances, how many items a container holds when it
holds any, forced and quest loot, and always-spawn loose spots (kept exactly as SPT has them: SPT puts their first
item at one of the spots that share an id, picked by their chances, so changing either moves or swaps a guaranteed
item).

Fixed on top of the blend: loose ammo (SPT's data gives each loose ammo spot one round only) and containers that
come out empty far too often (see below).

## What it changes

Loose loot, per spot found in both versions (same id within 1 m, else the same place within 25 cm):

- **Spawn chance:** 4.1's, scaled to 5.0's dumps, unless 5.0's count is beyond 3.5 sigma of it and outside
  ×0.67–×1.5 of it.
- **What spawns there:** if the kinds of item moved over (a med spot made a tech spot), 5.0's list as it is.
  Otherwise each item gets 4.1's share, unless 5.0 differs beyond 3.5 sigma and ×0.5–×2.
  - Items only 5.0 saw keep exactly 5.0's share: BSG added them.
  - Items only 4.1 saw come back when 5.0's raids would have seen them fewer than 6 times there, and no more of the
    spot's list went unseen than chance explains (a list of 800 items always has hundreds that 400 raids miss).
  - Items 5.0 never drops anywhere, or should have seen 6+ times on a map and never did, never come back: BSG took
    them out.
- **Spots only 4.1 has:** added back when 5.0's raids would hardly have seen them and a matched spot is within 2 m
  (the area wasn't reworked). A whole 10 m area of them comes back only as far as its expected sightings allow.
  Never a seasonal or event one: 4.1 was dumped over Christmas 2024, and its `christmas2024_lootSet` gift spots
  would spawn all year (nor `event_akum17`, `gun_vector_event`).

Whole map, as one spot's few 5.0 raids can't show a ×1.5 change but a whole map's spots together can:

- **Per item, loose and in containers:** 5.0's sightings of an item over all matched spots (or container types)
  against 4.1's prediction. Changed beyond 3.5 sigma and outside ×0.87–×1.15: 4.1's share of it is scaled by that
  ratio everywhere on the map. Items that don't show it alone are tested in groups (handbook sub-category and price
  band), so many items each a little up still count.
- **Per kind of spot** (the handbook sub-category most of its loot is in, and its worth: under 10k, 10–30k, 30–100k,
  over 100k ₽): the same test on spot chances. 1.x made valuable barter, meds and food spots likelier and cheap ammo
  and weapon-part spots less so; this keeps that.

- **Thin spots:** a spot seen only a few dozen times has its mix, within each kind of item, pulled toward the
  map's mix of that kind, as far as its sightings are few against how much that kind's spots really differ (measured
  per map). A kind whose well-seen spots each list nearly all of it (keycards) shares one table, so a thin spot gets
  its missing items too.
- **Twin spots** (one spot name placed more than once, like `blood_key` and `blood_key (1)`) are tested together too,
  so they move together; where 4.1's raids saw them equally often, they get one chance.
- **Copies of one spot** (same name) whose item mixes 4.1 shows to be one mix get one pooled list, so copies match.
  The odd ones out are grouped among themselves.
- An item taken out on one map is blocked on another only if 5.0 doesn't drop it loose there either.
- **Near-complete sets** are filled in: among the spots of one name, each kind of item has a table (everything of
  that kind those spots drop). A spot holding 80% or more of it, by count and by share, gets the rest at the table's
  share, scaled to the spot's own share of the kind, where 4.1's and 5.0's sightings of the spot together would
  have seen the item fewer than 3 times. Seen so often that it would have, the spot keeps its list.
- **Copies are tested one by one too**: a copy whose mix differs from the others' (chi-square per copy, p under
  0.001 shared over the copies, on 4.1's counts and on 5.0's) is set aside, even when the group as a whole passes.
- **5.0 has the last word at every spot**: an item 5.0 should have seen 6 times there and never did is taken out,
  and so are the likeliest unseen ones while a list has more items 5.0 never saw than chance explains.

- **Common items keep 5.0's amount**: last of all, each item 5.0 saw 100 times or more on a map gets one factor over
  the whole map, so its expected number a raid is within 5% of 5.0's (or within what chance allows, if wider). The
  steps above are right spot by spot but added up they moved a few common items (Adrenaline on Labs ×1.35). Loose ammo
  is left out, as SPT's data names the rounds wrongly. Which items a spot can drop, and its chance, don't change.

So the totals follow 1.x, and rare items 5.0's raids missed come back at 1.x's level. Loot value a raid ends up
0% to +3% of 5.0's on every map (SPT 5.0.0's data), the empty container fix included (`tools/changes.md`).

Containers, per container type both versions have: each item gets 4.1's share, unless 5.0 differs beyond chance
and ×0.87–×1.15. Items only 5.0 has are kept. Items only 4.1 has come back under the same rules as loose loot.
A container type's share of each kind of item (handbook sub-category) is 5.0's wherever 5.0 saw that kind 30
times or more in it; 4.1 still sets the mix within the kind. An item changed in containers on every map, too little
to show on any one, is scaled by its all-maps ratio (4.1 expecting 30+ sightings) on each map whose own sightings
agree with it (Physical Bitcoin, -17%).
Items proven gone from a container on live 1.x never come back there (`LIVE_REMOVED` in `tools/build_blend.py`):
LEDX and Portable defibrillator in Medcases and Medbags, from 20 live PvE Shoreline raids with none in 839 of them.

**Loose ammo gives every kind of round again.** SPT's loot dump processor leaves ammo out of an item's key, so a lone
cartridge has key `"0"`: every round seen at a spot is counted as one entry, named after one of them, and the spot
only ever drops that round (about 220 spots in 4.1 and the early 5.0 builds; SPT ec4e26d lists rounds separately, which leaves 29 such spots on Labyrinth and 1 on Streets). How often the spot gives a round is right;
which round is lost. Each SPT build names the entry after a different round really seen there, so the names over
builds (`tools/ammo_labels.json`) are a sample of what these spots drop. Better Loot Tables splits the entry into one per
round: spots named for a gun or caliber (Woods' MR-133 spots, Customs' 12x70 spot, Labyrinth's grenade spots) give
rounds of that caliber; the rest give any round 5.0 drops, weighted by how often builds named it, leaning a little
toward the spot's own names. Checked on 20 live PvE Shoreline raids (37 loose rounds): live spots give nearly any
round, as this does. If SPT's data ever lists each round separately there's nothing to split, and a rebuild leaves the spots alone.

**Containers that come out empty far too often are fixed.** 1.x's containers roll no items at all far more often
than 0.16.9's: supply crates 20–24% on Woods and Lighthouse (1–5% in 4.1), weapon boxes 20–32% on five maps (0–5%),
safes up to 25% (0–3%), Customs' and Interchange's drawers 44–45% (10–13%). It's a live EFT bug that SPT's data
copies. Where a kind of container's empty share in 5.0 is far beyond 4.1's (beyond chance, over twice it and over
3%), it goes back to 4.1's share on that map (`db/empty.json`). What it holds, and how many items when it holds any,
keep 5.0's odds. `"fixEmptyContainers": false` switches it off.

**Padlocked crates and weapon boxes are never empty.** Live 1.x's supply crates often spawn with nothing in them (21–23% of them on
Woods, 10–17% on Lighthouse; about 1% in 4.1), and SPT's data copies that. The 101 crates with a padlock
(`server/db/padlocks.json`) are rolled again when they come out empty. So are all of two kinds of weapon box, the long one and the green
square one, which are empty 20–32% of the time on Customs, Factory, Interchange, Labs and Lighthouse (0–5% in 4.1).
Every other container is left alone. `"fixEmptyPadlockedCrates": false` and `"fixEmptyWeaponBoxes": false` in
`config.json` switch them off.

Airdrops aren't touched: SPT makes their loot from its own airdrop config.

The result is built ahead of time into each map's `db/<map>/loose.lb.json` and `static.lb.json`.

At server start the mod points SPT's loot tables at those files in place of SPT's own `looseLoot.json` and
`staticLoot.json`. That's all it does at start, and it keeps nothing in memory. SPT reads a map's loot at each raid's
start, as it always does, only now from Better Loot Tables' file. SPT's files on disk are never touched. `loose.lb.json` is
about a quarter of the size of SPT's `looseLoot.json`, because its spots share one table of item trees, so a raid's
start is faster than vanilla and uses less memory (see Performance).

SPT's own changes to the loot (its loot config, the Christmas event) and any other mod's, made through SPT's loot
transformers, still apply on top of Better Loot Tables' loot. If Better Loot Tables' file can't be read, that raid uses SPT's own.
Any map can be switched off in `config.json` (`"maps": { "rezervbase": "off" }`), and `"looseLoot"` /
`"containerLoot"` switch each kind off.

**After an SPT update.** Better Loot Tables' files replace SPT's whole loot table, and stay in use whatever SPT changes in
its own: new loot data comes with an update of this mod. Items the game no longer knows are left out. Each map's
`db/<map>/source.json` records which SPT loot files it was built from (size and a hash of each file's ends), only so the
server log can say when SPT's have changed since.

`tools/changes.md` (from `py -I tools/changes.py`) shows what changes: loot value a raid per map, notable items per
map, and the biggest gains and drops.

## Compatibility

Loot multiplier mods work with it. SVM (Server Value Modifier) and SPT's own `config/location.json` set the loose and
container loot multipliers, and SPT applies them when it rolls a raid's loot, to whatever loot table the map has. Better
Loot Tables only swaps the tables, so those multipliers still scale its loot the same way (and the empty crate fix rolls
again with SPT's own code, multipliers included). SVM's "all containers" option is unaffected too. A mod that rewrites
SPT's `looseLoot.json` or `staticLoot.json` themselves is overridden on the maps Better Loot Tables covers; turn those
maps off in `config.json` (`"maps"`) to keep that mod's loot there.

## Is it reliable?

`tools/report.txt` checks the method on the data itself, every time it's built:

- **Calibration:** items 4.1 calls rare show up in 5.0's raids about as often as 4.1 predicts (0.9–0.95 of
  predicted at every level). So 4.1's rare loot is real in 1.x, and bringing it back is sound.
- **Value bias:** 4.1's shares don't under-count valuable loot. 5.0 sees 0.99–1.08 of what 4.1 predicts below
  1M ₽. Above 1M it's 0.85, from a small sample.
- **Leniency:** with about 410 raids, a spot's chance can't be shown to have changed by much less than ×2–×3. So
  "unchanged" often means "too little 5.0 data to tell", and 4.1's number is used. More 5.0 dumps make the test
  sharper.

## Building the data

Needs Python 3 (standard library only) and both SPT installs.

1. Put the SPT 5.0 folder in `spt-path.txt` and the SPT 4.1 folder in `spt41-path.txt` (both gitignored).
   For the loose ammo fix, list SPT builds in `ammo-builds.txt` (gitignored; `<name> <SPT folder>` a line) and run
   `py -I tools/ammo_labels.py`: it adds their ammo names to `tools/ammo_labels.json`. Add each new SPT build.
2. `py -I tools/build_blend.py` writes `server/db/<map>/loose.lb.json` and `static.lb.json` (about 87 MB in all),
   plus `tools/report.txt` and `tools/report.json`, in about two and a half minutes. Pass map ids to build only
   those. `--no-missed-spots` leaves out the 4.1 spots added back. The blend's changes on their own go to
   `tools/blend/` along the way.
3. `dotnet build server -c Release` builds the mod into `server/bin/Release`. Copy that folder to
   `SPT_Runtime/user/mods/BetterLootTables`. Delete any `looseLoot.json` and `staticLoot.json` left in its `db` folders by
   an older Better Loot Tables; this version doesn't read them.
4. `py -I tools/package.py` makes `dist/BetterLootTables-<version>.zip` (unzipped into the SPT folder). It stops if a file
   holds a local path, or a map has no `source.json`.

## Performance

Measured on SPT 5.0 BE ec4e26d (1.3.5.1.48982) with all 13 maps on and 14 other server mods loaded, generating Streets'
raid loot twice as a raid's start does (`selfTestOnStart`, Better Loot Tables' loot switches off for vanilla):

| | Vanilla SPT 5.0 | Better Loot Tables |
|---|---|---|
| Streets raid loot, first and second raid | 3,789 / 1,671 ms | 1,612 / 1,414 ms |
| Server memory (managed heap) | 653 MB | 595 MB |
| Server memory (working set) | 1,385 MB | 1,027 MB |
| Server start | | no extra work |

`"selfTestOnStart": true` in `config.json` generates one map's raid loot twice when the server starts, as a raid's
start does, and logs how long each took and the server's memory use. `"selfTestMap"` picks the map
(`tarkovstreets` by default).
