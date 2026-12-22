"""Builds BetterLootTables's per-map loot (server/db/<map>/loose.lb.json and static.lb.json, the server mod's compact
format) from SPT 5.0's loot and SPT 4.1's.

SPT 5.0's loot comes from about 410 raids a map (live 1.x, SPT build c8ab681); SPT 4.1's from about 13,500 (0.16.9). Every chance in
both is a count over its raids, so each spot and container can be tested for "did BSG change this?":
  - unchanged (within chance, with leniency): 4.1's many raids set the number, 5.0's few only nudge it
  - changed (beyond chance AND beyond a tolerance band): 5.0's number is kept as it is
  - new in 5.0 (spots, items, containers 4.1 never had): 5.0's, untouched
5.0 stays the base: its spots, per-raid loot counts, container chances, forced and quest loot are never changed.

Loose loot, per spot matched between 4.1 and 5.0 (same id within 1 m, else within 0.25 m):
  - spawn chance: 4.1's (scaled to 5.0's dumps, which fill about 2-3x the spots a raid), unless 5.0's count is
    beyond 3.5 sigma of it and outside x0.67-x1.5 of it
  - what spawns there: if the kinds of item (handbook's top category: meds, electronics...) changed, 5.0's list as
    it is; else each item 4.1's share unless 5.0 differs beyond 3.5 sigma and x0.5-x2; items only 5.0 saw keep 5.0's
    share (BSG added them to the pool); items only 4.1 saw are added back when 5.0's raids would have seen them
    fewer than 3 times there on average (missed by a small sample), and not when it should have seen them
    (BSG took them out), nor when the whole map's 5.0 raids never saw an item 4.1 says they should have 6+ times
  - each item over the whole map too: 5.0's sightings at all matched spots against 4.1's prediction. One spot's
    few raids can't show a x1.5 change, a map's spots together can; an item changed map-wide beyond 3.5 sigma and
    outside x0.87-x1.15 has 4.1's share scaled by that ratio at every spot (so 1.x's buffs and nerfs stay)
  - thin spots pooled: a spot's mix within each kind of item (handbook sub-category) is pulled toward the map's
    mix of that kind as far as the spot's sightings are few, against how much that kind's spots really differ
    (measured per map: keycard spots don't differ, so a keycard spot seen 50 times ends near the map's mix)
  - twin spots (one name placed more than once: blood_key, blood_key (1)) tested together, so they move together;
    and where 4.1's many raids saw them equally often, they get one chance (their mean), not 5.0's noisy split;
    and where 4.1 saw them drop one mix of items, one pooled item list
  - and each kind of spot (the handbook category most of its loot is in, and its loot's worth in bands): 5.0's
    sightings of all of a map's spots of that kind against 4.1's chances; a kind changed beyond 3.5 sigma and
    outside x0.87-x1.15 has 4.1's chance scaled by that ratio at each of its spots
  - spots only 4.1 has: added back when 5.0's raids would see them fewer than 3 times (missed, not removed) and a
    matched spot lies within 2 m (the area itself wasn't reworked); never a seasonal one (4.1 was dumped over
    Christmas 2024: its christmas2024_lootSet gift spots would spawn all year; nor an event one, like event_akum17)
Containers (staticLoot), per container type both have: each item 4.1's share unless 5.0 differs beyond 3.5 sigma
and x0.5-x2; items only 5.0 has kept; items only 4.1 has added back when 5.0 would have seen them under 3 times.
How many items a container holds (itemcountDistribution) stays 5.0's.

Output: the blend's changes per map go to tools/blend/<map>/ (loose.json: changed spots and the spots added back;
static.json: changed container types). Then the whole of each map's loot goes to server/db/<map>/ in the server
mod's own files (loose.lb.json: one table of item trees and each spot's tree numbers and weights, a quarter of SPT's
whole looseLoot.json; static.lb.json: a whole staticLoot.json). At server start the mod points SPT's loot tables at
them, and SPT reads them at a raid's start in place of its own files. expand_loose turns loose.lb.json back into a
whole looseLoot.json.

SPT paths: spt-path.txt (5.0) and spt41-path.txt (4.1), both gitignored.
Usage: py -I tools/build_blend.py [--no-missed-spots] [map ...]
"""
import hashlib
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "server", "db")
WORK = os.path.join(ROOT, "tools", "blend")

Z = 3.5                 # sigma: a difference beyond this is not chance
RATE_BAND = 1.5         # and beyond this ratio either way: a spawn chance that changed
SHARE_BAND = 2.0        # the same for an item's share at a spot or in a container
M_RATE = 3000           # how many 5.0 raids 4.1's chance counts as, for an unchanged spot
M_ITEM_MAX = 2000       # the same for an item's share at a spot (at most 4.1's own count there)
M_STATIC = 4.0          # and in a container type: 4x 5.0's items seen (4.1 has 80% of the say)
MISSED = 3.0            # expected 5.0 sightings under which never seeing something is just a small sample
GONE = 6.0              # the same for one item at one spot: chance alone misses it 1 time in 400, so it's been taken out
REMOVED = 6.0           # expected sightings over the whole map with none seen: taken out by BSG
NEAR_SPOT = 2.0         # metres: a 4.1-only spot added back needs a matched spot this close
MIX_OWN = 300           # sightings of a kind over a map in 5.0 that make its map-wide mix 5.0's alone
SHARED_SEEN = 40         # a spot seen with this many items of a kind counts as well seen, for the shared-table test
SHARED_COVER = 0.9       # well-seen spots of a kind that each list this much of the kind: one table, all of it at each
POOL_MAX = 5000.0        # the most a kind's map-wide mix can count as, in sightings, when pooling a thin spot
MAP_BAND = 1.15         # an item's whole-map 5.0/4.1 ratio must be beyond chance and outside x0.87-x1.15 to count;
                        # the same for an item in a container type (thousands of 5.0 sightings each, so a x1.3 change
                        # shows: held to x2, soap stayed 17% low)
KIND_SHIFT = 0.25      # share of a spot's loot that must move to another kind for the spot to count as changed
WATCH = {"5c0530ee86f774697952d952": "LEDX", "64b7bbb74b75259c590fa897": "9x19 M882", "59e68f6f86f7746c9f75e846": "5.56 M856", "57347ca924597744596b4e71": "Graphics card",
         "59faff1d86f7746c51718c9c": "Bitcoin", "5c052e6986f7746b207bc3c9": "Defibrillator",
         "590c657e86f77412b013051d": "Grizzly", "5c94bbff86f7747ee735c08f": "TerraGroup Labs keycard"}
# Proven gone from a container type on live 1.x, so never added back there from 4.1. Medcase and Medbag SMU06: no
# LEDX and no Portable defibrillator in 839 of them (2,521 items) over 20 live PvE Shoreline raids, 2026-11-30; 4.1's
# rates expected 4.6 (a 1% chance of none). Both still spawn elsewhere on the map.
SEASONAL = re.compile(r"christmas|xmas|halloween|new_?year|(^|_)event(_|\b|$)", re.I)   # 4.1 spot ids never added back
# Loose-loot spots BSG's data puts under the map, out of everyone's reach: left out of BetterLootTables's files (the raid's
# spot count is 5.0's, so another spot takes its place). Labs' manager's-office LEDX is at y -27.8, about 32 m under the
# desk every spot around it is on (live data, chance 0.77). Found by a scan of every map, 2026-12-09: a spot 15 m or
# more below every spot within 5 m of it, or 15 m off the height of every spot within 20 m, read by eye (the others it
# finds are real: Interchange's parking and shelters under the mall, a Lighthouse beach).
# (by id and place: five more spots share that id, on the floor of the same office, and are kept)
# Not left out since 2026-12-14: it's an always-spawn spot, and SPT puts the LEDX at ONE of the spots sharing that id,
# drawn by their chances (ChooseForcedPositions; since SPT ec4e26d the group only spawns when a roll is under its
# summed chance, ChooseAlwaysSpawnPoints). Without it the LEDX went to the office floor every raid, where live
# (and SPT 5.0) put it there in about 23% (+0.77 LEDX a raid on Labs). Always-spawn spots are now kept as 5.0 has them.
UNDER_MAP = set()


def under_map(sp):
    p = sp["template"].get("Position") or {}
    return any(sp["template"].get("Id") == i and abs(p.get("x", 0) - x) < 0.5 and abs(p.get("y", 0) - y) < 0.5
               and abs(p.get("z", 0) - z) < 0.5 for i, x, y, z in UNDER_MAP)
LIVE_REMOVED = {"5909d24f86f77466f56e6855": {"5c0530ee86f774697952d952", "5c052e6986f7746b207bc3c9"},
                "5909d4c186f7746ad34e805a": {"5c0530ee86f774697952d952", "5c052e6986f7746b207bc3c9"}}


def path_from(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return os.path.join(f.read().strip(), "SPT_Runtime", "SPT_Data", "database")


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def dump(obj, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, separators=(",", ":"), ensure_ascii=False)


def raids(chances):
    """The number of raids behind a set of chances: the smallest n that makes every one a whole count."""
    ps = [p for p in chances if 0 < p < 1]
    if not ps:
        return 0
    probe = ps[:40]
    for n in range(2, 60000):
        if all(abs(p * n - round(p * n)) < 1e-4 for p in probe) and all(abs(p * n - round(p * n)) < 1e-4 for p in ps):
            return n
    return round(1 / min(ps))


def pos(sp):
    p = sp["template"]["Position"]
    return (p["x"], p["y"], p["z"])


def spot_key(sp):
    """A spot's key, as the server mod makes it: id@x,y,z to 2 decimals (ids aren't unique)."""
    x, y, z = pos(sp)
    return f"{sp['template']['Id']}@{x:.2f},{y:.2f},{z:.2f}"


def match_spots(old, new):
    """{new index: old index}, one to one: the same id within 1 m first, then the nearest within 0.25 m."""
    def cell_of(p, size):
        return tuple(math.floor(v / size) for v in p)

    pairs, used = {}, set()
    for size, need_id, reach in ((1.0, True, 1.0), (0.25, False, 0.25)):
        grid = {}
        for i, sp in enumerate(old):
            if i not in used:
                grid.setdefault(cell_of(pos(sp), size), []).append(i)
        cands = []
        for j, sp in enumerate(new):
            if j in pairs:
                continue
            p = pos(sp)
            c = cell_of(p, size)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for i in grid.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                            if need_id and old[i]["template"]["Id"] != sp["template"]["Id"]:
                                continue
                            d = math.dist(p, pos(old[i]))
                            if d <= reach:
                                cands.append((d, j, i))
        for d, j, i in sorted(cands):
            if j not in pairs and i not in used:
                pairs[j] = i
                used.add(i)
    return pairs


def entries(sp):
    """A spot's loot: {key: (root tpl, count, item tree)}, its items by key of their root item."""
    items = sp["template"]["Items"]
    kids = {}
    for it in items:
        if it.get("parentId"):
            kids.setdefault(it["parentId"], []).append(it)

    def tree(it):
        out = [it]
        for k in kids.get(it["_id"], ()):
            out.extend(tree(k))
        return out

    roots = {}
    for it in items:
        if it.get("composedKey") is not None and not it.get("parentId"):
            roots[str(it["composedKey"])] = it
    out = {}
    for d in sp["itemDistribution"]:
        key = str(d["composedKey"]["key"])
        root = roots.get(key) or next((it for it in items if it["_id"] == key), None)
        if root is None:
            continue
        out[key] = (root["_tpl"], d["relativeProbability"], tree(root))
    return out


def by_tpl(ents):
    t = {}
    for tpl, n, _ in ents.values():
        t[tpl] = t.get(tpl, 0) + n
    return t


def differs(seen, total, share4, band):
    """5.0 saw an item `seen` times in `total`; 4.1's share is share4. True: beyond chance and beyond the band."""
    exp = total * share4
    sd = math.sqrt(max(total * share4 * (1 - share4), 0.25))
    if abs(seen - exp) <= Z * sd + 1:
        return False
    ratio = (seen / total) / share4 if share4 > 0 else float("inf")
    return ratio > band or ratio < 1 / band


def fresh_id(seed):
    return hashlib.sha1(seed.encode()).hexdigest()[:24]


class Ctx:
    def __init__(self, db5, db4):
        self.items = load(os.path.join(db5, "templates", "items.json"))
        hb = load(os.path.join(db5, "templates", "handbook.json"))
        parent = {c["Id"]: c.get("ParentId") for c in hb["Categories"]}

        def top(c):
            seen = 0
            while parent.get(c) and seen < 20:
                c = parent[c]
                seen += 1
            return c
        def sub(c):
            # the category one below the top: Electronics, Valuables, Tools... under Barter items
            chain = [c]
            while parent.get(chain[-1]) and len(chain) < 20:
                chain.append(parent[chain[-1]])
            return chain[-2] if len(chain) > 1 else chain[-1]
        self.kind = {i["Id"]: top(i["ParentId"]) for i in hb["Items"]}
        self.sub = {i["Id"]: sub(i["ParentId"]) for i in hb["Items"]}
        self.prices = load(os.path.join(db5, "templates", "prices.json"))
        self.items41 = set(load(os.path.join(db4, "templates", "items.json")))
        try:
            self.names = load(os.path.join(db5, "locales", "global", "en.json"))
        except OSError:
            self.names = {}

    def known(self, tpl):
        return tpl in self.items

    def quest(self, tpl):
        return bool(self.items.get(tpl, {}).get("_props", {}).get("QuestItem"))

    def kind_of(self, tpl):
        return self.kind.get(tpl, "?")

    def group_of(self, tpl):
        """An item's group for the whole-map checks: its handbook sub-category and its price band."""
        p = self.prices.get(tpl, 0)
        return f"{self.sub.get(tpl, '?')}|{next(b for limit, b in VALUE_BANDS if p < limit)}"

    def name(self, tpl):
        return WATCH.get(tpl) or self.names.get(f"{tpl} ShortName") or self.names.get(f"{tpl} Name") or tpl



def share_weights(ctx, t4, t5, m, blocked, factors=None, band=SHARE_BAND):
    """An item pool's shares, from 4.1's counts t4 and 5.0's t5 ({tpl: count}); m: how many 5.0 sightings 4.1's
    share counts as. Items only 5.0 saw, or whose share BSG changed, keep 5.0's share exactly (BSG added them, or
    changed them); the rest share what's left, each 4.1's share nudged by 5.0's. Items only 4.1 saw come back
    when 5.0 would have seen them fewer than MISSED times, and all of them together too (a pool 5.0 should have
    seen 60 times and never did has shrunk: they come back only as far as MISSED sightings allow).
    factors: {tpl: x} from the whole map (item_factors): 4.1's share of that item is taken as x times what 4.1 had,
    as 1.x changed it by that much map-wide, though too little at any one spot to show there."""
    factors = factors or {}
    c4, c5 = sum(t4.values()), sum(t5.values())
    fixed, rest, added = {}, {}, {}
    stats = {"changed": 0, "addedBack": 0, "absentKept": 0}
    for tpl in set(t4) | set(t5):
        if tpl in t5 and tpl in t4:
            q4 = min(0.999, t4[tpl] / c4 * factors.get(tpl, 1.0))
            if differs(t5[tpl], c5, q4, band):
                fixed[tpl] = t5[tpl] / c5
                stats["changed"] += 1
            else:
                rest[tpl] = (t5[tpl] + m * q4) / (c5 + m)
        elif tpl in t5:
            fixed[tpl] = t5[tpl] / c5
        else:
            q4 = min(0.999, t4[tpl] / c4 * factors.get(tpl, 1.0))
            if c5 * q4 >= GONE:
                stats["absentKept"] += 1
            elif ctx.known(tpl) and not ctx.quest(tpl) and tpl not in blocked:
                added[tpl] = q4
    # how much of 4.1's pool 5.0 never saw, against how much of it chance alone would leave unseen: each item goes
    # unseen with chance e^-(its expected sightings), and a long list's rare items mostly do. Only what's unseen
    # beyond that is BSG's change. (Until 2026-12-12 everything unseen was held to MISSED sightings together: at a
    # spot of 800 items, half its pool. What 5.0 happened to see grew up to x3, and rare items shrank on every map.)
    if added:
        unseen = chance = var = 0.0
        for tpl, n in t4.items():
            q = min(0.999, n / c4 * factors.get(tpl, 1.0))
            p0 = math.exp(-c5 * q)
            chance += q * p0
            var += q * q * p0 * (1 - p0)
            if tpl not in t5:
                unseen += q
        allowed = chance + Z * math.sqrt(var) + (MISSED / c5 if c5 else 1.0)
        cap = min(1.0, allowed / unseen) if unseen > 0 else 1.0
        for tpl, q4 in added.items():
            rest[tpl] = m * q4 * cap / (c5 + m)
        stats["addedBack"] = len(added)
        stats["cap"] = cap
    left = max(0.0, 1.0 - sum(fixed.values()))
    total = sum(rest.values())
    out = dict(fixed)
    for tpl, w in rest.items():
        out[tpl] = w / total * left if total else 0
    return {t: w for t, w in out.items() if w > 0}, stats


def prepass(ctx, l4, l5):
    """The two dumps of a map matched: raids behind each, spot pairs, the scale between them, and the items 4.1 says
    5.0's raids should have seen at least REMOVED times on the map, and never did (taken out by BSG)."""
    s4, s5 = l4["spawnpoints"], l5["spawnpoints"]
    n4 = raids([sp["probability"] for sp in s4])
    n5 = raids([sp["probability"] for sp in s5])
    pairs = match_spots(s4, s5)
    unchanged = set(pairs)
    scale = 1.0
    for _ in range(4):
        a = sum(s5[j]["probability"] for j in unchanged)
        b = sum(s4[pairs[j]]["probability"] for j in unchanged)
        scale = a / b if b > 0 else 1.0
        unchanged = {j for j, i in pairs.items()
                     if not differs(round(s5[j]["probability"] * n5), n5, min(0.995, scale * s4[i]["probability"]), RATE_BAND)}
    ents4 = [entries(sp) for sp in s4]
    ents5 = [entries(sp) for sp in s5]
    seen5 = {v[0] for e in ents5 for v in e.values()}
    expect = {}
    for j, i in pairs.items():
        e4, e5 = by_tpl(ents4[i]), by_tpl(ents5[j])
        k4, k5 = sum(e4.values()), sum(e5.values())
        for tpl, c in e4.items():
            if tpl not in e5 and k4:
                expect[tpl] = expect.get(tpl, 0) + k5 * c / k4
    removed = {t: e for t, e in expect.items() if t not in seen5 and e >= REMOVED}
    pre = {"n4": n4, "n5": n5, "pairs": pairs, "scale": scale, "ents4": ents4, "ents5": ents5, "seen5": seen5,
           "removed": removed}
    pre["factors"], pre["factorRows"] = item_factors(pre, ctx)
    pre["spotKind"] = [spot_kind(ctx, e) for e in ents4]
    pre["kindFactors"], pre["kindRows"] = kind_factors(ctx, pre, s4, s5)
    return pre


VALUE_BANDS = [(10_000, "<10k"), (30_000, "10-30k"), (100_000, "30-100k"), (float("inf"), ">100k")]


def spot_kind(ctx, ents):
    """A spot's kind: the handbook sub-category most of its loot (by count) falls in, and how much its loot is
    worth on average (flea), in bands: 1.x made valuable spots likelier and cheap ones less so, within a category."""
    k, n, v = {}, 0, 0.0
    for tpl, c, _ in ents.values():
        k[ctx.sub.get(tpl, "?")] = k.get(ctx.sub.get(tpl, "?"), 0) + c
        n += c
        v += ctx.prices.get(tpl, 0) * c
    if not k:
        return "?"
    band = next(b for limit, b in VALUE_BANDS if v / n < limit)
    return f"{max(k, key=k.get)}|{band}"


def kind_factors(ctx, pre, s4, s5):
    """Spot chances, a kind of spot at a time (meds spots, electronics spots...): over the matched spots of a kind,
    how often 5.0's raids saw them against 4.1's chances. One spot's few raids can't show a x1.3 change in its
    chance; all of a map's meds spots together can. A kind beyond Z sigma and outside x1/MAP_BAND-xMAP_BAND gets
    that ratio on 4.1's chance at each of its spots. Returns ({kind: factor}, rows)."""
    n5, scale = pre["n5"], pre["scale"]
    seen, exp, var = {}, {}, {}
    for j, i in pre["pairs"].items():
        k = pre["spotKind"][i]
        e = min(0.995, scale * s4[i]["probability"])
        seen[k] = seen.get(k, 0) + round(s5[j]["probability"] * n5)
        exp[k] = exp.get(k, 0.0) + n5 * e
        var[k] = var.get(k, 0.0) + n5 * e * (1 - e)
    factors, rows = {}, []
    for k, e in exp.items():
        if not e:
            continue
        r = seen[k] / e
        if abs(seen[k] - e) > Z * math.sqrt(max(var[k], 1)) + 1 and (r > MAP_BAND or r < 1 / MAP_BAND):
            factors[k] = r
        cat, _, band = k.partition("|")
        rows.append((f"{ctx.names.get(cat) or cat} {band}", seen[k], round(e, 1), round(r, 2), k in factors))
    return factors, sorted(rows, key=lambda x: -x[2])


def group_factors(ctx, seen, exp):
    """Items changed map-wide: each item on its own first (beyond Z sigma and outside MAP_BAND); the rest by group
    (handbook sub-category and price band, ctx.group_of), so that many items each a little up, too few sightings
    alone, still show together. An item 5.0 never saw is left to the "taken out" rule. ({tpl: factor}, rows)"""
    factors, rows = {}, []

    def real(s, e):
        r = s / e
        return abs(s - e) > Z * math.sqrt(e) + 1 and (r > MAP_BAND or r < 1 / MAP_BAND)
    gs, ge = {}, {}
    for tpl, e in exp.items():
        s = seen[tpl]
        if not s or not e:
            continue
        if real(s, e):
            factors[tpl] = s / e
            rows.append((tpl, s, round(e, 1), round(s / e, 2)))
        else:
            g = ctx.group_of(tpl)
            gs[g] = gs.get(g, 0) + s
            ge[g] = ge.get(g, 0.0) + e
    for tpl, e in exp.items():
        if tpl in factors or not seen[tpl] or not e:
            continue
        g = ctx.group_of(tpl)
        if ge.get(g) and real(gs[g], ge[g]):
            factors[tpl] = gs[g] / ge[g]
    # a ratio under 0.005 rounds to 0 (an item 5.0 now sees ~200x less): order it as 0.005
    return factors, sorted(rows, key=lambda x: -abs(math.log(max(x[3], 0.005))) * math.sqrt(x[2]))


def item_factors(pre, ctx):
    """Each item's share, the whole map at once: over the matched spots where 4.1 has it, 5.0's sightings against
    what 4.1's shares predict for the times 5.0 saw those spots. One spot's few 5.0 raids can't show a x1.5 change;
    a map's hundreds of spots together can. An item beyond Z sigma and outside x1/MAP_BAND-xMAP_BAND gets that
    ratio as its factor (an item 5.0 never saw is left to the "taken out" rule). Returns ({tpl: factor}, rows)."""
    seen, exp = {}, {}
    for j, i in pre["pairs"].items():
        e4, e5 = by_tpl(pre["ents4"][i]), by_tpl(pre["ents5"][j])
        k4, k5 = sum(e4.values()), sum(e5.values())
        if not k4 or not k5:
            continue
        for tpl, c in e4.items():
            exp[tpl] = exp.get(tpl, 0.0) + k5 * c / k4
            seen[tpl] = seen.get(tpl, 0) + e5.get(tpl, 0)
    return group_factors(ctx, seen, exp)


def map_mix(ctx, pre):
    """Each item's share of its kind (handbook sub-category) over the whole map: 5.0's where it saw MIX_OWN or more
    of the kind, else 5.0's and 4.1's (scaled by the whole-map factors) half each; and per kind, how much spots really differ in their mix (a Dirichlet
    concentration, from how far each spot's counts stray from the map's mix beyond what chance explains: large when
    every spot draws from the same table, small when spots differ). Returns ({tpl: share}, {kind: concentration})."""
    m5, m4 = {}, {}
    for e in pre["ents5"]:
        for tpl, c, _ in e.values():
            m5[tpl] = m5.get(tpl, 0) + c
    for e in pre["ents4"]:
        for tpl, c, _ in e.values():
            m4[tpl] = m4.get(tpl, 0) + c * pre["factors"].get(tpl, 1.0)
    g5, g4 = {}, {}
    for tpl, c in m5.items():
        g5[ctx.sub.get(tpl, "?")] = g5.get(ctx.sub.get(tpl, "?"), 0) + c
    for tpl, c in m4.items():
        g4[ctx.sub.get(tpl, "?")] = g4.get(ctx.sub.get(tpl, "?"), 0) + c
    mix = {}
    for tpl in set(m5) | set(m4):
        g = ctx.sub.get(tpl, "?")
        a = m5.get(tpl, 0) / g5[g] if g5.get(g) else None
        b = m4.get(tpl, 0) / g4[g] if g4.get(g) else None
        # 1.x's own mix where 5.0 saw enough of the kind (a reworked map's mix is its own), else both halves
        if a is not None and g5[g] >= MIX_OWN:
            mix[tpl] = a
        else:
            mix[tpl] = (a + b) / 2 if a is not None and b is not None else (a if a is not None else b)

    # per kind: each matched spot's counts (both versions) against the map's mix, restricted to the spot's items
    stats = {}
    for j, i in pre["pairs"].items():
        x = by_tpl(pre["ents4"][i])
        for tpl, c in by_tpl(pre["ents5"][j]).items():
            x[tpl] = x.get(tpl, 0) + c
        groups = {}
        for tpl, c in x.items():
            groups.setdefault(ctx.sub.get(tpl, "?"), {})[tpl] = c
        for g, xs in groups.items():
            r = {t: mix.get(t, 0) for t in xs}
            R, n = sum(r.values()), sum(xs.values())
            if len(xs) < 2 or n < 2 or not R:
                continue
            chi = sum((xs[t] - n * r[t] / R) ** 2 / (n * r[t] / R) for t in xs if r[t] > 0)
            stats.setdefault(g, []).append((chi, len(xs) - 1, n))
    conc = {}
    for g, rows in stats.items():
        chi = sum(r[0] for r in rows)

        def expected(a):
            return sum(df * (n + a) / (1 + a) for _, df, n in rows)
        if chi <= expected(POOL_MAX):
            conc[g] = POOL_MAX
            continue
        lo, hi = 0.01, POOL_MAX
        for _ in range(60):
            mid = (lo * hi) ** 0.5
            if expected(mid) > chi:
                lo = mid
            else:
                hi = mid
        conc[g] = lo
    return mix, conc


def pool_thin(ctx, weights, t4, t5, mix, conc, extra=None):
    """A spot's item shares, each kind's mix pulled toward the map's mix of that kind as far as the spot's own
    sightings are few against how much spots of that kind really differ (conc): a keycard spot seen 167 times, where
    keycard spots don't differ, ends near the map's even mix; a well-seen spot, or a kind whose spots do differ,
    keeps its own. Each kind's total share at the spot stays as it was. extra: {kind: [tpl]}, the other items of a
    kind whose spots all draw from one table (shared_kinds): they join the spot's list at the map's mix,
    as far as the spot's own sightings are few (a keycard spot seen 7 times, with 4 of the cards, gets the rest)."""
    groups = {}
    for tpl, w in weights.items():
        groups.setdefault(ctx.sub.get(tpl, "?"), []).append(tpl)
    out = dict(weights)
    for g, tpls in groups.items():
        k = conc.get(g)
        if not k:
            continue
        if extra and g in extra:
            tpls = tpls + [t for t in extra[g] if t not in weights]
        if len(tpls) < 2:
            continue
        S = sum(weights.get(t, 0) for t in tpls)
        n = sum(t4.get(t, 0) + t5.get(t, 0) for t in tpls)
        r = {t: mix.get(t, 0) for t in tpls}
        R = sum(r.values())
        if not S or not R:
            continue
        for t in tpls:
            w = S * (n * weights.get(t, 0) / S + k * r[t] / R) / (n + k)
            if w > 0:
                out[t] = w
    return out


def spot_items(ctx, map_id, j, weights, ent5, ent4, t5, donors):
    """A spot's items and item weights from its shares: 5.0's item trees for what 5.0 saw there, 4.1's for what
    comes back from 4.1, and another spot's (donors) for an item pooling brought in. Returns (items, dist, how
    many items didn't come from 5.0's own list)."""
    ids = {it["_id"] for _, _, tr in ent5.values() for it in tr}
    keys = set(ent5)
    items, dist, n_added = [], [], 0
    for tpl, share in weights.items():
        if tpl in t5:
            source = ent5
        elif any(v[0] == tpl for v in ent4.values()):
            source = ent4
        elif tpl in donors:
            source = {donors[tpl][0]: (tpl, 1, donors[tpl][1])}
        else:
            continue
        mine = [(k, v) for k, v in source.items() if v[0] == tpl and all(ctx.known(it["_tpl"]) for it in v[2])]
        n = sum(v[1] for _, v in mine)
        if not mine or not n:
            continue
        if source is not ent5:
            n_added += 1
        for key, (_, cnt, tree) in mine:
            if source is not ent5:
                tree = json.loads(json.dumps(tree))
                if any(it["_id"] in ids for it in tree):
                    remap = {it["_id"]: fresh_id(f"{map_id}{j}{key}{it['_id']}") for it in tree}
                    for it in tree:
                        it["_id"] = remap[it["_id"]]
                        if it.get("parentId") in remap:
                            it["parentId"] = remap[it["parentId"]]
                if key in keys:
                    key = "lb" + key
                    while key in keys:
                        key = "lb" + key
                tree[0]["composedKey"] = key
                ids.update(it["_id"] for it in tree)
                keys.add(key)
            items.extend(tree)
            dist.append({"composedKey": {"key": key}, "relativeProbability": max(1, round(share * cnt / n * 1_000_000))})
    return items, dist, n_added


def shared_kinds(ctx, pre, donors):
    """Kinds of item every spot of which draws from one table, in 1.x: each of 5.0's spots seen with SHARED_SEEN or
    more of the kind lists at least SHARED_COVER of the kind's items seen at such spots (3 such spots at least).
    Keycards are one: every key spawn can roll every card. {kind: [tpl]}"""
    seen = {}
    for e in pre["ents5"]:
        k = {}
        for tpl, c in by_tpl(e).items():
            k.setdefault(ctx.sub.get(tpl, "?"), {})[tpl] = c
        for g, xs in k.items():
            if sum(xs.values()) >= SHARED_SEEN:
                seen.setdefault(g, []).append(set(xs))
    out = {}
    for g, lists in seen.items():
        union = set().union(*lists)
        if len(lists) < 3 or len(union) < 2:
            continue
        covers = sorted(len(x) / len(union) for x in lists)
        if covers[len(covers) // 2] >= SHARED_COVER:
            out[g] = [t for t in union if t in donors]
    return out


def donor_trees(ctx, pre, blocked):
    """An item tree for each item of the map, to put it at a spot pooling brings it to: 5.0's where 5.0 has it,
    else 4.1's. {tpl: (key, tree)}."""
    out = {}
    for ents in (pre["ents4"], pre["ents5"]):
        for e in ents:
            for key, (tpl, _, tree) in e.items():
                if tpl not in blocked and not ctx.quest(tpl) and all(ctx.known(it["_tpl"]) for it in tree):
                    out[tpl] = (key, tree)
    return out


def spot_name(sp):
    """A spot's name without its number and guid: "blood_key (1) [91cc...]" is "blood_key". Spots of one name are
    one kind of loot point, placed more than once."""
    return re.sub(r"\s*\(\d+\)$", "", re.sub(r"\s*\[[^\]]*\]$", "", sp["template"]["Id"])).strip()


def twin_factors(pre, s4, s5, base):
    """Spot chances, a name at a time (twin spots: blood_key and blood_key (1)): over a name's matched spots whose
    own chance didn't change beyond doubt, 5.0's sightings against 4.1's chances (base: {j: e}). One spot seen 8
    times can't show a x3 change, two together can; then both move, not one. A name beyond Z sigma and outside
    x1/MAP_BAND-xMAP_BAND gets that ratio; a spot that changed on its own keeps 5.0's. Returns {name: factor}."""
    n5 = pre["n5"]
    rows = {}
    for j, i in pre["pairs"].items():
        e = base[j]
        k5 = round(s5[j]["probability"] * n5)
        rows.setdefault(spot_name(s5[j]), []).append((k5, e, differs(k5, n5, e, RATE_BAND)))
    seen, exp, var = {}, {}, {}
    for name, rs in rows.items():
        # a name with 3+ spots that didn't change on their own leaves out the ones that did (one odd spot, like a
        # marked room's, isn't the name's); a smaller one, twins, counts them all
        steady = [r for r in rs if not r[2]]
        use = steady if len(steady) >= 3 else rs
        seen[name] = sum(r[0] for r in use)
        exp[name] = sum(n5 * r[1] for r in use)
        var[name] = [n5 * r[1] * (1 - r[1]) for r in use]
    out = {}
    for name, e in exp.items():
        if len(var[name]) < 2 or not e:
            continue
        r = seen[name] / e
        if abs(seen[name] - e) > Z * math.sqrt(max(sum(var[name]), 1)) + 1 and (r > MAP_BAND or r < 1 / MAP_BAND):
            out[name] = r
    return out


def equal_chances(spots, same_name):
    """Spots of one name that 4.1's many raids saw equally often (blood_key 42 times, blood_key (1) 44) are copies of
    one loot point: they get one chance, the mean of their blended ones, so 5.0's noise doesn't split them (3.3% and
    3.5%). The spot straying furthest is set aside until the rest are equal within chance, then the set-aside ones
    are tried among themselves (Woods' two depot "other" spots, seen about 2,750 times each, apart from its 28
    others at about 1,000). As in twin_factors, a name with 3+ spots steady in 5.0 leaves out the ones that changed
    on their own. Returns how many spots were set."""
    n = 0
    for name, rows in same_name.items():
        steady = [r for r in rows if not r[2]]
        left = steady if len(steady) >= 3 else rows
        while len(left) >= 2:
            group = list(left)
            while len(group) >= 2:
                mean4 = sum(r[1] for r in group) / len(group)
                if mean4 < 1:
                    break
                chi = sum((r[1] - mean4) ** 2 / mean4 for r in group)
                df = len(group) - 1
                if (chi - df) / math.sqrt(2 * df) <= Z:
                    break
                group.remove(max(group, key=lambda r: abs(r[1] - mean4)))
            if len(group) < 2:
                break
            avg = sum(spots[r[0]]["probability"] for r in group) / len(group)
            for r in group:
                spots[r[0]]["probability"] = round(avg, 6)
                n += 1
            left = [r for r in left if r not in group]
    return n


def chi_parts(rows):
    """Each row's share of a contingency chi-square (rows: {tpl: count}), and the z-score of the whole against its
    degrees of freedom."""
    items = sorted(set().union(*rows))
    tot = [sum(r.values()) for r in rows]
    col = {t: sum(r.get(t, 0) for r in rows) for t in items}
    N = sum(tot)
    if N == 0 or len(items) < 2 or len(rows) < 2:
        return [0.0] * len(rows), 0.0
    parts = []
    for r, n in zip(rows, tot):
        parts.append(sum((r.get(t, 0) - n * col[t] / N) ** 2 / (n * col[t] / N) for t in items if col[t]))
    df = (len(rows) - 1) * (len(items) - 1)
    return parts, (sum(parts) - df) / math.sqrt(2 * df)


def one_mix(ctx, keys, rows, rows5=None):
    """The most spots of a name that look drawn from one mix: the spot straying furthest is set aside, one at a time,
    until the rest pass, item by item and kind by kind (handbook sub-category). The kind test has few cells, so it
    catches a thinly seen spot of another sort: Streets' marked-room "Loot 135_new_extra_rare" spot drops only
    keycards, its 11 namesakes LEDX, knives and bitcoin too, each seen only about 100 times in 4.1. [] if under 2."""
    keys, rows = list(keys), list(rows)
    rows5 = list(rows5) if rows5 is not None else None
    while len(keys) >= 2:
        kinds = []
        for r in rows:
            k = {}
            for t, c in r.items():
                k[ctx.sub.get(t, "?")] = k.get(ctx.sub.get(t, "?"), 0) + c
            kinds.append(k)
        kparts, kz = chi_parts(kinds)
        parts, z = chi_parts(rows)
        if z <= Z and kz <= Z:
            # the whole-group test spreads one odd copy over every copy's cells (Interchange's 46 jeverly_all: z 2.1
            # in all, yet the one seen 324 times without a cat figurine or gold chain is z 32 against the rest), so
            # each copy is also tested against the others, on 4.1's counts and on 5.0's (BSG may change one copy)
            odd = odd_one(rows)
            if odd is None and rows5 is not None:
                odd = odd_one(rows5)
            if odd is None:
                return keys
            del keys[odd], rows[odd]
            if rows5 is not None:
                del rows5[odd]
            continue
        use = kparts if kz > Z else parts
        worst = max(range(len(keys)), key=lambda i: use[i] / max(1, sum(rows[i].values()) ** 0.5))
        del keys[worst], rows[worst]
        if rows5 is not None:
            del rows5[worst]
    return []


def odd_one(rows):
    """The copy whose mix differs from the other copies' together beyond chance (a chi-square per copy, cells
    under 5 expected lumped, p under 0.001 shared over the copies), or None."""
    if len(rows) < 2:
        return None
    total = {}
    for r in rows:
        for t, c in r.items():
            total[t] = total.get(t, 0) + c
    worst, worst_p = None, 0.001 / len(rows)
    for i, r in enumerate(rows):
        n = sum(r.values())
        rest = {t: c - r.get(t, 0) for t, c in total.items()}
        m = sum(rest.values())
        if n < 20 or m < 20:
            continue
        x, df, lo, le = 0.0, -1, 0.0, 0.0
        for t, c in rest.items():
            e = n * c / m
            if e >= 5:
                x += (r.get(t, 0) - e) ** 2 / e
                df += 1
            else:
                lo += r.get(t, 0)
                le += e
        lo += sum(c for t, c in r.items() if t not in rest or rest[t] == 0)
        if le >= 5:
            x += (lo - le) ** 2 / le
            df += 1
        if df < 1:
            continue
        zz = ((x / df) ** (1 / 3) - (1 - 2 / (9 * df))) / math.sqrt(2 / (9 * df))
        p = 0.5 * math.erfc(zz / math.sqrt(2))
        if p < worst_p:
            worst, worst_p = i, p
    return worst


def fill_sets(ctx, map_id, spots, built, s5, donors, blocked, cover=0.8):
    """Near-complete sets are filled in. Among the spots of one name (3 or more), each kind of item (handbook
    sub-category) has a table: every item of that kind those spots drop. A spot holding nearly all of it (COVER of
    the items, by count and by share) is taken to draw from that table, so the items it lacks are added at the
    table's share, scaled to the spot's own share of the kind; but only where 4.1's and 5.0's sightings of the spot
    together would have seen the item fewer than MISSED times (never seeing it then says nothing). A spot seen so
    often that it would have, keeps its list: that item really isn't there. trim_unseen still has the last word.
    The user's rule, 2026-12-22: "a spot with all but one poster should have that poster too; all ammo but 2, those
    2 as well". Returns how many items were added."""
    names = {}
    for key in built:
        if key in spots:
            names.setdefault(spot_name(s5[built[key][0]]), []).append(key)
    added = 0
    for keys in names.values():
        if len(keys) < 3:
            continue
        shares, pool = {}, {}
        for k in keys:
            sh = dist_shares(spots[k])
            shares[k] = sh
            for t, v in sh.items():
                kd = ctx.sub.get(t, "?")
                pool.setdefault(kd, {})
                pool[kd][t] = pool[kd].get(t, 0.0) + v
        for k in keys:
            sh = shares[k]
            j, _, ent5, ent4, t5, t4 = built[k]
            n = sum(t5.values()) + sum(t4.values())
            extra = {}
            for kd, table in pool.items():
                if len(table) < 3:
                    continue
                have = [t for t in table if t in sh]
                if not have or len(have) < cover * len(table):
                    continue
                total = sum(table.values())
                if sum(table[t] for t in have) < cover * total:
                    continue
                mass = sum(sh[t] for t in have)
                for t, v in table.items():
                    if t in sh or t in blocked or t is None:
                        continue
                    q = mass * v / total
                    if n * q < MISSED:
                        extra[t] = q
            if not extra:
                continue
            weights = dict(sh)
            weights.update(extra)
            items, dist, _ = spot_items(ctx, map_id, j, weights, ent5, ent4, t5, donors)
            if not dist:
                continue
            root = spots[k]["root"]
            if root not in {it["_id"] for it in items}:
                root = items[0]["_id"]
            spots[k].update({"root": root, "items": items, "itemDistribution": dist})
            added += len(extra)
    return added


def dist_shares(spot):
    """A built spot's shares by item template."""
    tpl = {str(it.get("composedKey") or it["_id"]): it["_tpl"] for it in spot["items"] if not it.get("parentId")}
    out, tot = {}, sum(d["relativeProbability"] for d in spot["itemDistribution"]) or 1
    for d in spot["itemDistribution"]:
        t = tpl.get(str(d["composedKey"]["key"]))
        if t is not None:
            out[t] = out.get(t, 0.0) + d["relativeProbability"] / tot
    return out


def trim_unseen(spot, t5):
    """The last word goes to 5.0's own sightings of the spot, whatever step put an item there (4.1's share, the
    copies' pooled list, a thin spot's pull toward the map's mix): an item 5.0 should have seen REMOVED times there
    and never did is taken out (Reserve's armor repair kit spot: a weapon repair kit at 46%, none in 20 sightings),
    then, while the list has more items 5.0 never saw than chance explains (beyond Z), the likeliest of them goes.
    Returns how many items were taken out."""
    n5 = sum(t5.values())
    dist = spot["itemDistribution"]
    if n5 < 20 or len(dist) < 2:
        return 0
    tpl = {str(it.get("composedKey") or it["_id"]): it["_tpl"] for it in spot["items"] if not it.get("parentId")}
    share = {}
    for d in dist:
        t = tpl.get(str(d["composedKey"]["key"]))
        share[t] = share.get(t, 0) + d["relativeProbability"]

    def unseen_z(sh):
        tot = sum(sh.values())
        q = [x / tot for x in sh.values()]
        ex = sum((1 - v) ** n5 for v in q)
        var = sum((1 - v) ** n5 * (1 - (1 - v) ** n5) for v in q)
        miss = sum(1 for t in sh if not t5.get(t))
        return (miss - ex) / math.sqrt(var) if var > 0 else 0.0

    drop = set()
    tot = sum(share.values())
    for t, x in share.items():
        if t is not None and not t5.get(t) and n5 * x / tot >= REMOVED:
            drop.add(t)
    live = {t: x for t, x in share.items() if t not in drop}
    while len(live) > 1 and unseen_z(live) > Z:
        cand = [t for t in live if t is not None and not t5.get(t)]
        if not cand:
            break
        worst = max(cand, key=lambda t: live[t])
        drop.add(worst)
        del live[worst]
    if not drop or not live:
        return 0
    keep = [d for d in dist if tpl.get(str(d["composedKey"]["key"])) not in drop]
    keys = {str(d["composedKey"]["key"]) for d in keep}
    # an item tree goes with its root's key; children follow their root
    roots = {it["_id"] for it in spot["items"] if not it.get("parentId") and str(it.get("composedKey") or it["_id"]) in keys}
    ids, grew = set(roots), True
    while grew:
        grew = False
        for it in spot["items"]:
            if it["_id"] not in ids and it.get("parentId") in ids:
                ids.add(it["_id"])
                grew = True
    items = [it for it in spot["items"] if it["_id"] in ids]
    spot["items"], spot["itemDistribution"] = items, keep
    if spot["root"] not in ids:
        spot["root"] = items[0]["_id"]
    return len(drop)


def equal_mixes(ctx, map_id, spots, built, s5, donors, mix, conc, shared):
    """Spots of one name are copies of one spot object (BSG places one and copies it around), so where their item
    mixes are one mix (4.1's many raids say so; for spots 4.1 lacks, 5.0's), they get the same list and shares: their
    blended mixes pooled by how often each was seen. The spots set aside as different are tried among themselves
    (Woods' 28 "other" spots share one mix, its two depot ones another). Returns how many spots were set."""
    names = {}
    for key, (j, *_rest) in built.items():
        if key in spots:
            names.setdefault(spot_name(s5[j]), []).append(key)
    n = 0
    for name, keys in names.items():
        if len(keys) < 2:
            continue
        # each spot by 4.1's counts where 4.1 saw it often enough, else by 5.0's (a new 1.x copy, or a thin one)
        rows = {k: built[k][5] if sum(built[k][5].values()) >= 30 else built[k][4] for k in keys}
        keys = [k for k in keys if sum(rows[k].values())]
        left = list(keys)
        while len(left) >= 2:
            group = one_mix(ctx, left, [rows[k] for k in left], [built[k][4] for k in left])
            if len(group) < 2:
                break
            left = [k for k in left if k not in group]
            n += pool_mix(ctx, map_id, spots, built, donors, group, mix, conc, shared)
    return n


def pool_mix(ctx, map_id, spots, built, donors, keys, mix, conc, shared):
    """Gives these spots one item list and shares: their blended mixes pooled by how often each was seen. An item
    4.1's game didn't have yet (GigaBeef) is pooled by 5.0's sightings alone: 4.1 never seeing it isn't evidence."""
    pooled, total, total5 = {}, 0.0, 0.0
    for k in keys:
        _, w, _, _, t5, t4 = built[k]
        seen5 = sum(t5.values())
        seen = seen5 + sum(t4.values()) or 1
        total += seen
        total5 += seen5
        for t, x in w.items():
            pooled[t] = pooled.get(t, 0.0) + x * (seen if t in ctx.items41 else seen5)
    pooled = {t: x / (total if t in ctx.items41 else (total5 or 1)) for t, x in pooled.items()}
    norm = sum(pooled.values()) or 1
    pooled = {t: x / norm for t, x in pooled.items() if x > 0}
    # copies first, then the thin-spot pooling on all their sightings together: a rare item seen at a few copies
    # isn't pulled down at each one while the copies that missed it can't gain it (GigaBeef lost 16% that way)
    T4, T5 = {}, {}
    for k in keys:
        for t, c in built[k][5].items():
            T4[t] = T4.get(t, 0) + c
        for t, c in built[k][4].items():
            T5[t] = T5.get(t, 0) + c
    pooled = pool_thin(ctx, pooled, T4, T5, mix, conc, shared)
    n = 0
    for k in keys:
        j, _, ent5, ent4, t5, _ = built[k]
        items, dist, _ = spot_items(ctx, map_id, j, pooled, ent5, ent4, t5, donors)
        if not dist:
            continue
        root = spots[k]["root"]
        if root not in {it["_id"] for it in items}:
            root = items[0]["_id"]
        spots[k].update({"root": root, "items": items, "itemDistribution": dist})
        n += 1
    return n


def blend_loose(ctx, map_id, l4, l5, pre, blocked, missed_spots):
    s4, s5 = l4["spawnpoints"], l5["spawnpoints"]
    n4, n5, pairs, scale = pre["n4"], pre["n5"], pre["pairs"], pre["scale"]
    rep = {"raids41": n4, "raids50": n5, "spots50": len(s5), "spots41": len(s4), "matched": len(pairs),
           "new50": len(s5) - len(pairs), "scale": round(scale, 3),
           "removedItems": sorted(([ctx.name(t), round(e, 1)] for t, e in pre["removed"].items()), key=lambda x: -x[1])[:40]}
    mix, conc = map_mix(ctx, pre)
    base = {j: min(0.995, scale * s4[i]["probability"] * pre["kindFactors"].get(pre["spotKind"][i], 1.0))
            for j, i in pairs.items()}
    twins = twin_factors(pre, s4, s5, base)
    same_name = {}
    built = {}
    donors = donor_trees(ctx, pre, blocked)
    shared = shared_kinds(ctx, pre, donors)
    spots = {}
    rate41 = rate50 = kinds_changed = shares_changed = added_items = absent = capped = 0
    for j, i in pairs.items():
        a, b = s4[i], s5[j]
        k5 = round(b["probability"] * n5)
        e = min(0.995, base[j] * twins.get(spot_name(b), 1.0))
        ent4, ent5 = pre["ents4"][i], pre["ents5"][j]
        t4, t5 = by_tpl(ent4), by_tpl(ent5)
        c4, c5 = sum(t4.values()), sum(t5.values())

        # the kinds of loot at the spot: moved over (a med spot made a tech spot) means the spot is BSG's new one
        kinds4, kinds5 = {}, {}
        for tpl, c in t4.items():
            kinds4[ctx.kind_of(tpl)] = kinds4.get(ctx.kind_of(tpl), 0) + c
        for tpl, c in t5.items():
            kinds5[ctx.kind_of(tpl)] = kinds5.get(ctx.kind_of(tpl), 0) + c
        moved = False
        if c4 and c5 >= 15:
            for k in set(kinds4) | set(kinds5):
                q = kinds4.get(k, 0) / c4
                if abs(kinds5.get(k, 0) / c5 - q) > KIND_SHIFT and differs(kinds5.get(k, 0), c5, max(q, 1e-6), 1.0):
                    moved = True
                    break
        if moved:
            kinds_changed += 1
            rate50 += 1
            continue

        rate_changed = differs(k5, n5, e, RATE_BAND)
        prob = b["probability"] if rate_changed else (k5 + M_RATE * e) / (n5 + M_RATE)
        if rate_changed:
            rate50 += 1
        else:
            rate41 += 1

        raw, st = share_weights(ctx, t4, t5, min(M_ITEM_MAX, c4), blocked, pre["factors"])
        weights = pool_thin(ctx, raw, t4, t5, mix, conc, shared)
        shares_changed += st["changed"]
        absent += st["absentKept"]
        if st.get("cap", 1) < 1:
            capped += 1

        items, dist, n_added = spot_items(ctx, map_id, j, weights, ent5, ent4, t5, donors)
        added_items += n_added
        if not dist:
            continue
        root = b["template"].get("Root")
        if root not in {it["_id"] for it in items}:
            root = items[0]["_id"]
        spots[spot_key(b)] = {"probability": round(prob, 6), "root": root, "items": items, "itemDistribution": dist}
        same_name.setdefault((spot_name(b), pre["kindFactors"].get(pre["spotKind"][i], 1.0)), []).append((spot_key(b), round(a["probability"] * n4), rate_changed))
        built[spot_key(b)] = (j, raw, ent5, ent4, t5, t4)

    parity = equal_chances(spots, same_name)

    # spots only 5.0 has (new in 1.x): their chance and list stay 5.0's, but a thin one's mix is pooled like the rest
    pooled_new = 0
    for j, b in enumerate(s5):
        if j in pairs:
            continue
        ent5 = pre["ents5"][j]
        t5 = by_tpl(ent5)
        c5 = sum(t5.values())
        if not c5:
            continue
        raw = {t: c / c5 for t, c in t5.items()}
        weights = pool_thin(ctx, raw, {}, t5, mix, conc, shared)
        items, dist, _ = spot_items(ctx, map_id, j, weights, ent5, {}, t5, donors)
        if not dist:
            continue
        root = b["template"].get("Root")
        if root not in {it["_id"] for it in items}:
            root = items[0]["_id"]
        spots[spot_key(b)] = {"probability": b["probability"], "root": root, "items": items, "itemDistribution": dist}
        built[spot_key(b)] = (j, raw, ent5, {}, t5, {})
        pooled_new += 1

    mixes = equal_mixes(ctx, map_id, spots, built, s5, donors, mix, conc, shared)
    filled = fill_sets(ctx, map_id, spots, built, s5, donors, blocked)
    trimmed = sum(trim_unseen(spots[k], built[k][4]) for k in built if k in spots)

    # spots only 4.1 has, in an area that wasn't reworked (a matched spot within NEAR_SPOT), that 5.0's few raids
    # would hardly ever have seen; and all of an area's together too (10 m squares): 5.0 seeing none of them where
    # it should have seen them often means they're gone, so they come back only as far as MISSED sightings allow
    added_spots = []
    if missed_spots:
        grid = {}
        for j in pairs:
            p = pos(s5[j])
            grid.setdefault((math.floor(p[0] / NEAR_SPOT), math.floor(p[2] / NEAR_SPOT)), []).append(p)
        used = set(pairs.values())
        candidates = []
        for i, a in enumerate(s4):
            if i in used or SEASONAL.search(a["template"]["Id"]):
                continue
            e = min(0.995, scale * a["probability"] * pre["kindFactors"].get(pre["spotKind"][i], 1.0)
                    * twins.get(spot_name(a), 1.0))
            if n5 * e >= MISSED:
                continue
            x, y, z = pos(a)
            if not any(math.dist((x, z), (p[0], p[2])) <= NEAR_SPOT and abs(p[1] - y) <= 0.75
                       for dx in (-1, 0, 1) for dz in (-1, 0, 1)
                       for p in grid.get((math.floor(x / NEAR_SPOT) + dx, math.floor(z / NEAR_SPOT) + dz), ())):
                continue
            candidates.append((i, e))
        area = {}
        for i, e in candidates:
            x, _, z = pos(s4[i])
            area[(math.floor(x / 10), math.floor(z / 10))] = area.get((math.floor(x / 10), math.floor(z / 10)), 0) + n5 * e
        for i, e in candidates:
            a = s4[i]
            x, _, z = pos(a)
            cap = min(1.0, MISSED / area[(math.floor(x / 10), math.floor(z / 10))])
            ent = pre["ents4"][i]
            keep = {k: v for k, v in ent.items() if all(ctx.known(it["_tpl"]) for it in v[2])
                    and not ctx.quest(v[0]) and v[0] not in blocked}
            if not keep:
                continue
            sp = json.loads(json.dumps(a))
            sp["probability"] = round(M_RATE * e * cap / (n5 + M_RATE), 6)
            sp["template"]["Items"] = [it for _, _, tr in keep.values() for it in tr]
            sp["itemDistribution"] = [d for d in a["itemDistribution"] if str(d["composedKey"]["key"]) in keep]
            if sp["template"].get("Root") not in {it["_id"] for it in sp["template"]["Items"]}:
                sp["template"]["Root"] = sp["template"]["Items"][0]["_id"]
            added_spots.append(sp)

    rep.update({"rateFrom41": rate41, "rateFrom50": rate50, "kindsChanged": kinds_changed,
                "itemSharesChanged": shares_changed, "itemsAddedBack": added_items, "itemsAbsentKept": absent,
                "spotsAddBackCapped": capped, "spotsAddedBack": len(added_spots), "newSpotsPooled": pooled_new,
                "sharedTables": sorted(ctx.names.get(g, g) for g in shared),
                "spotsEqualised": parity,
                "mixesEqualised": mixes, "setsFilled": filled, "trimmedUnseen": trimmed,
                "twinNames": {k: round(v, 2) for k, v in sorted(twins.items(), key=lambda x: -abs(math.log(x[1])))},
                "itemFactors": [[ctx.name(t), s, e, r] for t, s, e, r in pre["factorRows"]],
                "spotKinds": [[n, s, e, r, used] for n, s, e, r, used in pre["kindRows"]]})
    rep["watch"] = watch(l5, spots, added_spots)
    rep["calibration"] = calibration(pre, s4, s5)
    return {"spots": spots, "added": added_spots}, rep


BUCKETS = [(0, 0.25), (0.25, 0.5), (0.5, 1), (1, 2), (2, 3), (3, 6), (6, 1e9)]


def calibration(pre, s4, s5):
    """Is 4.1's 'rare' real in 1.x? For 4.1 spots (in areas 5.0 also has) and for items at matched spots, grouped
    by how often 5.0's raids should have seen them (lambda): the share predicted to be seen (1 - e^-lambda) and
    the share 5.0 did see. Seen well below predicted: much of 4.1's rare tail isn't in 1.x."""
    n5, pairs, scale = pre["n5"], pre["pairs"], pre["scale"]
    matched_old = set(pairs.values())
    grid = {}
    for j in pairs:
        p = pos(s5[j])
        grid.setdefault((math.floor(p[0] / NEAR_SPOT), math.floor(p[2] / NEAR_SPOT)), []).append((j, p))
    spot_rows = [[0, 0.0, 0] for _ in BUCKETS]
    for i, a in enumerate(s4):
        x, y, z = pos(a)
        near = any(math.dist((x, z), (p[0], p[2])) <= NEAR_SPOT and abs(p[1] - y) <= 0.75 and pairs[j] != i
                   for dx in (-1, 0, 1) for dz in (-1, 0, 1)
                   for j, p in grid.get((math.floor(x / NEAR_SPOT) + dx, math.floor(z / NEAR_SPOT) + dz), ()))
        if not near:
            continue
        lam = n5 * min(0.995, scale * a["probability"])
        for b, (lo, hi) in enumerate(BUCKETS):
            if lo <= lam < hi:
                spot_rows[b][0] += 1
                spot_rows[b][1] += 1 - math.exp(-lam)
                spot_rows[b][2] += i in matched_old
    item_rows = [[0, 0.0, 0] for _ in BUCKETS]
    for j, i in pairs.items():
        t4, t5 = by_tpl(pre["ents4"][i]), by_tpl(pre["ents5"][j])
        c4, c5 = sum(t4.values()), sum(t5.values())
        if not c4 or not c5:
            continue
        for tpl, c in t4.items():
            lam = c5 * c / c4
            for b, (lo, hi) in enumerate(BUCKETS):
                if lo <= lam < hi:
                    item_rows[b][0] += 1
                    item_rows[b][1] += 1 - math.exp(-lam)
                    item_rows[b][2] += tpl in t5
    fmt = lambda rows: [{"lambda": f"{lo}-{hi if hi < 1e8 else '+'}", "n": r[0], "predicted": round(r[1] / r[0], 3) if r[0] else None,
                         "seen": round(r[2] / r[0], 3) if r[0] else None} for (lo, hi), r in zip(BUCKETS, rows)]
    return {"spots": fmt(spot_rows), "items": fmt(item_rows), "rawSpots": spot_rows, "rawItems": item_rows}


BANDS = [(0, 10_000), (10_000, 50_000), (50_000, 200_000), (200_000, 1_000_000), (1_000_000, 1e12)]


def value_bias(ctx, pre, prices):
    """Does 4.1 under-count valuable loot (dumps taken after some had been picked up)? At matched spots, 5.0's
    sightings of each item against what 4.1's share predicts, by flea price band. 1.0: no bias."""
    obs, exp = [0.0] * len(BANDS), [0.0] * len(BANDS)
    for j, i in pre["pairs"].items():
        t4, t5 = by_tpl(pre["ents4"][i]), by_tpl(pre["ents5"][j])
        c4, c5 = sum(t4.values()), sum(t5.values())
        if not c4 or not c5:
            continue
        for tpl in set(t4) | set(t5):
            price = prices.get(tpl, 0)
            b = next(k for k, (lo, hi) in enumerate(BANDS) if lo <= price < hi)
            obs[b] += t5.get(tpl, 0)
            exp[b] += c5 * t4.get(tpl, 0) / c4
    return obs, exp


def watch(l5, spots, added):
    """Expected count a raid of a few items, before and after: SPT draws the raid's count of spots by weight."""
    count = l5["spawnpointCount"]["mean"]
    out = {}
    for label, sps in (("before", l5["spawnpoints"]), ("after", None)):
        if sps is None:
            sps = []
            for sp in l5["spawnpoints"]:
                d = spots.get(spot_key(sp))
                if d:
                    sp = {"probability": d["probability"], "template": {"Items": d["items"]}, "itemDistribution": d["itemDistribution"]}
                sps.append(sp)
            sps = sps + added
        total = sum(sp["probability"] for sp in sps) or 1
        shares = []
        for sp in sps:
            ents = entries(sp)
            n = sum(v[1] for v in ents.values())
            if not n:
                continue
            by = {}
            for tpl, c, _ in ents.values():
                if tpl in WATCH:
                    by[tpl] = by.get(tpl, 0) + c / n
            if by:
                shares.append((min(1.0, count * sp["probability"] / total), by))
        for tpl, name in WATCH.items():
            e = sum(p * by.get(tpl, 0) for p, by in shares)
            out.setdefault(name, {})[label] = round(e, 3)
    return {k: v for k, v in out.items() if v["before"] or v["after"]}


def known_only(ctx, items, dist, root):
    """A spot's items and weights without the entries whose item tree has a template the game doesn't know, and its
    root item; None if none remain. The server mod does the same (KnownOnly)."""
    kids = {}
    for it in items:
        if it.get("parentId"):
            kids.setdefault(it["parentId"], []).append(it)

    def tree(it):
        out = [it]
        for c in kids.get(it["_id"], ()):
            out += tree(c)
        return out
    tops = [it for it in items if not it.get("parentId")]
    kept_items, kept_dist = [], []
    for d in dist:
        k = str(d["composedKey"]["key"])
        top = next((it for it in tops if str(it.get("composedKey") or it["_id"]) == k), None)             or next((it for it in tops if it["_id"] == k), None)
        if top is None:
            continue
        t = tree(top)
        if not all(ctx.known(it["_tpl"]) for it in t):
            continue
        kept_items += t
        kept_dist.append(d)
    if not kept_dist:
        return None
    if root not in {it["_id"] for it in kept_items}:
        root = kept_items[0]["_id"]
    return kept_items, kept_dist, root


# ---- loose ammo -----------------------------------------------------------------------------------------------------
# SPT's loot dump processor gives every loose cartridge composedKey "0" (ammo is left out of the key, so a lone round
# has nothing to add up), so at each spot all the rounds seen are one entry named after one of them, and the spot only
# ever drops that round (4.1 and every 5.0 build; 223 spots in c8ab681). The entry's weight (how often the spot gave
# any round) is right; which round is lost. Each build names it after a different round really seen there, so the
# names over builds (tools/ammo_labels.json, from tools/ammo_labels.py) are a sample of what loose ammo spots drop.
# Checked on 20 live PvE Shoreline raids (37 loose rounds over 15 of these spots): most spots give nearly any round
# (a pool of every build's names, with a floor for every round 5.0 drops, fits them best, leaning a little to the
# spot's own names), while spots named for one gun or caliber (Woods' Loot_mr133, Customs' Loot_ammo_12x70,
# Labyrinth's grenade spots) give only that caliber. The entry is split into one per round by that mix.
AMMO = "5485a8684bdc2da71d8b4567"
AMMO_FLOOR = 1.0       # every round 5.0 drops, in the pool of the spots that give any round: this many names' worth
AMMO_OWN = 1.0         # a spot's own names: this many more each
AMMO_OWN_CAL = 10.0    # and each of its names' caliber, this many spread over the caliber's rounds
AMMO_ONE_CAL = 3       # a spot whose names (at least this many) or whose group's are all one caliber gives only that


def ammo_stem(sid):
    """A spot's name without its copy number and guid: Loot_mr133 (2) [787276eb-...] -> Loot_mr133."""
    return re.sub(r"\s*\(\d+\)$", "", re.sub(r"\s*\[[^\]]*\]$", "", sid)).strip()


class AmmoMix:
    def __init__(self, ctx, labels, rounds5):
        self.ctx = ctx
        self.cal = lambda t: ctx.items.get(t, {}).get("_props", {}).get("Caliber")
        ok = lambda t: ctx.known(t) and ctx.items[t].get("_parent") == AMMO and not ctx.quest(t)
        self.labels = {m: {sid: [t for t in by.values() if ok(t)] for sid, by in spots.items()}
                       for m, spots in labels.get("maps", {}).items()}
        # what a spot's group gives: one caliber (or two, as Labyrinth's grenade spots) or any
        self.group_cals = {}
        for m, spots in self.labels.items():
            for sid, ts in spots.items():
                self.group_cals.setdefault((m, ammo_stem(sid)), []).extend(self.cal(t) for t in ts)
        self.any = {}
        self.by_cal = {}
        for m, spots in self.labels.items():
            for sid, ts in spots.items():
                cals = self.cals_of(m, sid)
                for t in ts:
                    if cals is None:
                        self.any[t] = self.any.get(t, 0) + 1
                    else:
                        self.by_cal[self.cal(t)] = self.by_cal.get(self.cal(t), {})
                        self.by_cal[self.cal(t)][t] = self.by_cal[self.cal(t)].get(t, 0) + 1
        # every round 5.0 drops (in containers or as a spot's name), and the names, by caliber
        self.pool = {t for t in rounds5 | set(self.any) | {t for d in self.by_cal.values() for t in d} if ok(t)}
        self.size = {}
        for t in self.pool:
            self.size[self.cal(t)] = self.size.get(self.cal(t), 0) + 1

    def cals_of(self, m, sid):
        """The calibers a spot gives, or None for any."""
        own = [self.cal(t) for t in self.labels.get(m, {}).get(sid, [])]
        if len(own) >= AMMO_ONE_CAL and len(set(own)) == 1:
            return set(own)
        group = self.group_cals.get((m, ammo_stem(sid)), [])
        if len(group) >= 2 * AMMO_ONE_CAL and len(set(group)) <= 2 and len(set(own) - set(group)) == 0:
            return set(group)
        return None

    def mix(self, m, sid, label):
        """{round: share} for a spot whose one entry is named `label`."""
        own = list(self.labels.get(m, {}).get(sid, [])) or [label]
        cals = self.cals_of(m, sid)
        if cals is None and len(own) < AMMO_ONE_CAL and self.cal(label) and \
                len(set(self.group_cals.get((m, ammo_stem(sid)), []))) == 1 and self.cal(label) in self.group_cals[(m, ammo_stem(sid))]:
            cals = {self.cal(label)}
        if cals is not None:
            w = {}
            for c in cals:
                for t in self.pool:
                    if self.cal(t) == c:
                        w[t] = self.by_cal.get(c, {}).get(t, 0) + AMMO_FLOOR
            for t in own:
                if t in w:
                    w[t] += AMMO_OWN
        else:
            w = {t: self.any.get(t, 0) + AMMO_FLOOR for t in self.pool}
            for t in own:
                if t in w:
                    w[t] += AMMO_OWN
            n_cal = {}
            for t in own:
                n_cal[self.cal(t)] = n_cal.get(self.cal(t), 0) + 1
            for t in w:
                c = self.cal(t)
                if n_cal.get(c):
                    w[t] += AMMO_OWN_CAL * n_cal[c] / self.size[c]
        if not w:
            return {label: 1.0}
        total = sum(w.values())
        return {t: v / total for t, v in w.items()}


def fix_ammo(ctx, m, full, mixer):
    """Splits every spot's composedKey "0" ammo entry into one entry per round (AmmoMix). Returns how many spots."""
    fixed = 0
    for sp in full["spawnpoints"]:
        if sp["template"].get("IsAlwaysSpawn"):
            continue
        items = sp["template"]["Items"]
        roots = [it for it in items if str(it.get("composedKey")) == "0" and not it.get("parentId")
                 and ctx.items.get(it["_tpl"], {}).get("_parent") == AMMO]
        dist = [d for d in sp["itemDistribution"] if str(d["composedKey"]["key"]) == "0"]
        if len(roots) != 1 or len(dist) != 1:
            continue
        root, d = roots[0], dist[0]
        if any(it.get("parentId") == root["_id"] for it in items):
            continue
        shares = mixer.mix(m, sp["template"]["Id"], root["_tpl"])
        items.remove(root)
        sp["itemDistribution"].remove(d)
        for t, share in sorted(shares.items()):
            nid = fresh_id(f"{m}|ammo|{sp['template']['Id']}|{t}")
            it = {k: v for k, v in root.items() if k not in ("_id", "_tpl", "composedKey")}
            items.append(dict(it, _id=nid, _tpl=t, composedKey=nid))
            sp["itemDistribution"].append({"composedKey": {"key": nid}, "relativeProbability": round(d["relativeProbability"] * share, 6)})
        if sp["template"].get("Root") == root["_id"]:
            sp["template"]["Root"] = items[0]["_id"]
        fixed += 1
    return fixed


# ---- common items held at 5.0's amount -------------------------------------------------------------------------------
# Every spot's list is right by itself, yet summed over a map a common item can drift: thin spots are pulled toward the
# map's average mix, so an item that is common at a few spots of its kind gains at all the others (Adrenaline on Labs
# x1.35, Reserve's Iskra x0.75, 2026-12-22). 5.0 has seen these items often enough to know their amount, so it's kept.
HOLD_SEEN = 100         # 5.0 sightings over a map from which an item's amount there is known
HOLD_BAND = 0.05        # and it stays within this of 5.0's, or within one sigma of its sightings if that is wider


def hold_common(ctx, full, l5, n5):
    """Scales each common item's weight by one factor over the whole map, so its expected number a raid is 5.0's.
    One factor an item keeps copies of a spot alike and every spot's list and chance as they are; items 5.0 hardly saw
    are only moved by what the common ones leave. Loose ammo is left alone (5.0's names for it are wrong: fix_ammo),
    and so are always-spawn spots. Returns {tpl: factor} for the items that needed one."""
    def rows(spawnpoints):
        out = []
        for sp in spawnpoints:
            if sp["template"].get("IsAlwaysSpawn"):
                continue
            by = by_tpl(entries(sp))
            n = sum(by.values())
            if n:
                out.append((sp, sp["probability"], {t: c / n for t, c in by.items()}))
        return out

    def amounts(rs):
        a = {}
        for _, p, by in rs:
            for t, x in by.items():
                a[t] = a.get(t, 0.0) + p * x
        return a
    want = {t: a for t, a in amounts(rows(l5["spawnpoints"])).items()
            if a * n5 >= HOLD_SEEN and ctx.items.get(t, {}).get("_parent") != AMMO}
    rs = rows(full["spawnpoints"])
    factor = {}
    for _ in range(80):
        now = {}
        for _, p, by in rs:
            n = sum(x * factor.get(t, 1.0) for t, x in by.items())
            for t, x in by.items():
                if t in want:
                    now[t] = now.get(t, 0.0) + p * x * factor.get(t, 1.0) / n
        worst = 0.0
        for t, a in want.items():
            if not now.get(t):
                continue
            band = max(HOLD_BAND, 1 / math.sqrt(a * n5))
            r = now[t] / a
            goal = min(max(r, 1 - band), 1 + band)
            if goal != r:
                factor[t] = factor.get(t, 1.0) * goal / r
                worst = max(worst, abs(goal / r - 1))
        if worst < 0.002:
            break
    for sp, _, by in rs:
        if not any(t in factor for t in by):
            continue
        n = sum(x * factor.get(t, 1.0) for t, x in by.items())
        tpl_of = {k: v[0] for k, v in entries(sp).items()}
        for d in sp["itemDistribution"]:
            t = tpl_of.get(str(d["composedKey"]["key"]))
            if t is not None:
                d["relativeProbability"] = round(d["relativeProbability"] * factor.get(t, 1.0) / n, 6)
    return factor


# ---- empty containers ----------------------------------------------------------------------------------------------
# 1.x's containers roll no items at all far more often than 0.16.9's: supply crates 20-24% on Woods and Lighthouse
# (about 1-5% in 4.1), weapon boxes 20-32% on five maps (0-5%), safes up to 25% (0-3%), Customs' and Interchange's
# drawers 44-45% (10-13%). A live EFT bug that SPT's data copies (the user's call, 2026-12-14: fix it here). Where a
# container type's empty share in 5.0 is beyond chance (EMPTY_Z), over EMPTY_RATIO x 4.1's and over EMPTY_MIN, its
# empty weight goes back to 4.1's share (db/empty.json, applied by the mod while fixEmptyContainers is on). Types 4.1
# hasn't got take 4.1's type of the same name without "Unlocked"/"Opened" on the same map. What a container holds,
# and how many items when it holds any, keep 5.0's odds.
EMPTY_Z = 3.5
EMPTY_RATIO = 2.0
EMPTY_MIN = 0.03


def empty_fix(ctx, st4, st5):
    """{container type: new weight of its count 0} for the types that roll empty too often."""
    def shares(d):
        c = d.get("itemcountDistribution") or []
        z = sum(x["relativeProbability"] for x in c if x["count"] == 0)
        return z, sum(x["relativeProbability"] for x in c) - z
    by_name = {}
    for ctype in st4:
        by_name.setdefault(ctx.names.get(f"{ctype} Name", ""), ctype)
    out = {}
    for ctype, d5 in st5.items():
        d4 = st4.get(ctype)
        if d4 is None:
            base = re.sub(r"^(Unlocked|Opened) ", "", ctx.names.get(f"{ctype} Name", ""), flags=re.I)
            base = base[:1].upper() + base[1:]
            d4 = st4.get(by_name.get(base, ""))
        if d4 is None:
            continue
        z5, n5 = shares(d5)
        z4, n4 = shares(d4)
        if not n5 or not n4 or not z5:
            continue
        p5, p4 = z5 / (z5 + n5), z4 / (z4 + n4)
        sd = math.sqrt(max(p4, 1e-3) * (1 - p4) / (z5 + n5))
        if p5 > EMPTY_MIN and p5 > EMPTY_RATIO * p4 and (p5 - p4) / sd > EMPTY_Z:
            out[ctype] = round(p4 / (1 - p4) * n5, 3)
    return out


# ---- which SPT data a map was built from ---------------------------------------------------------------------------
# db/<map>/source.json: a fingerprint of SPT's looseLoot.json and staticLoot.json the map was built from. The mod
# compares it at start (a few reads, no parse) only to log that SPT's data has changed since; its loot is used either way.
FINGER_PART = 65536


def fingerprint(path):
    """size, and sha256 of the first and last 64 KiB: cheap enough for the mod to check every start."""
    size = os.path.getsize(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read(FINGER_PART))
        f.seek(max(0, size - FINGER_PART))
        h.update(f.read(FINGER_PART))
    return {"size": size, "sha256": h.hexdigest()}


def full_loose(ctx, l5, loose):
    """5.0's whole looseLoot.json with the blend in: each changed spot (by id, then the nearest within 5 cm, each
    used once) takes its chance, items and weights; the spots added back go on the end. Returns (file, how many
    changed spots were found, how many spots were added)."""
    out = json.loads(json.dumps(l5))
    by_id = {}
    for key, v in loose["spots"].items():
        sid, xyz = key.rsplit("@", 1)
        by_id.setdefault(sid, []).append([tuple(float(c) for c in xyz.split(",")), v])
    matched = 0
    for sp in out["spawnpoints"]:
        near = by_id.get(sp["template"]["Id"])
        if not near:
            continue
        # always-spawn spots stay exactly as 5.0 has them: SPT puts down one of the spots that share an id, drawn
        # by their chances (GetForcedDynamicLoot; since SPT ec4e26d its item is drawn from the spot's distribution,
        # and the group spawns only when a roll is under its summed chance), so a blended chance or item list
        # changes where and what the item is
        always = sp["template"].get("IsAlwaysSpawn")
        p = pos(sp)
        best, far = None, 0.05
        for n, (q, _) in enumerate(near):
            d = math.dist(p, q)
            if d <= far:
                best, far = n, d
        if best is None:
            continue
        v = near.pop(best)[1]
        if always:
            matched += 1
            continue
        kept = known_only(ctx, v["items"], v["itemDistribution"], v["root"])
        if kept is None:
            continue
        sp["probability"] = v["probability"]
        sp["template"]["Items"], sp["itemDistribution"], sp["template"]["Root"] = kept
        matched += 1
    have = {spot_key(sp) for sp in out["spawnpoints"]}
    added = 0
    for a in loose["added"]:
        if spot_key(a) in have or a["template"].get("IsAlwaysSpawn"):
            continue
        kept = known_only(ctx, a["template"]["Items"], a["itemDistribution"], a["template"].get("Root"))
        if kept is None:
            continue
        a = json.loads(json.dumps(a))
        a["template"]["Items"], a["itemDistribution"], a["template"]["Root"] = kept
        out["spawnpoints"].append(a)
        have.add(spot_key(a))
        added += 1
    return out, matched, added


def compact_loose(map_id, full, l5):
    """BetterLootTables's loose loot in the server mod's own format (db/<map>/loose.lb.json), about a tenth the size of
    SPT's: one table of item trees (a spot's items, each with its children) used by every spot, and each spot's
    tree numbers and weights. 2.8M tree entries over all maps are only 48k different trees, so most of the bulk of
    a whole looseLoot.json is the same trees over and over. SPT reads it in place of its own looseLoot.json at a
    raid's start (a quarter of the size to parse, and the spots share the trees), so it costs less than vanilla.
    The raid's spot count and forced (quest) spots are 5.0's own, carried in the file as they are."""
    trees, index = [], {}
    spots = []
    for k, sp in enumerate(full["spawnpoints"]):
        if under_map(sp):
            continue
        t, w = [], []
        ents = list(entries(sp).values())
        if sp["template"].get("IsAlwaysSpawn") and sp["template"]["Items"]:
            # SPT before ec4e26d put down an always-spawn spot's first item: its tree stays first (harmless since)
            first = sp["template"]["Items"][0]["_id"]
            ents.sort(key=lambda e: e[2][0]["_id"] != first)
        for _, cnt, tree in ents:
            pos_of = {it["_id"]: n for n, it in enumerate(tree)}
            norm = [({x: v for x, v in it.items() if x not in ("_id", "parentId", "composedKey")},
                     pos_of.get(it.get("parentId"))) for it in tree]
            sig = json.dumps(norm, sort_keys=True, separators=(",", ":"))
            idx = index.get(sig)
            if idx is None:
                idx = index[sig] = len(trees)
                ids = [fresh_id(f"{map_id}|tree{idx}|{n}") for n in range(len(tree))]
                out = []
                for n, (it, parent) in enumerate(norm):
                    it = dict(it)
                    it["_id"] = ids[n]
                    if parent is not None:
                        it["parentId"] = ids[parent]
                    elif n == 0:
                        it["composedKey"] = ids[0]
                    out.append(it)
                trees.append(out)
            if idx in t:
                w[t.index(idx)] += cnt
            else:
                t.append(idx)
                w.append(cnt)
        if not t:
            continue
        s = json.loads(json.dumps(sp))
        s["template"]["Items"] = []
        s["template"].pop("Root", None)
        s["itemDistribution"] = []
        spots.append({"spot": s, "t": t, "w": w})
    return {"format": 2, "count": l5["spawnpointCount"], "forced": l5.get("spawnpointsForced", []),
            "trees": trees, "spots": spots}


def expand_loose(compact, l5):
    """loose.lb.json back into a whole looseLoot.json, as the server mod builds it (for changes.py and checks)."""
    out = {"spawnpointCount": compact["count"], "spawnpointsForced": compact["forced"], "spawnpoints": []}
    trees = compact["trees"]
    for s in compact["spots"]:
        sp = json.loads(json.dumps(s["spot"]))
        sp["template"]["Items"] = [it for i in s["t"] for it in trees[i]]
        sp["template"]["Root"] = trees[s["t"][0]][0]["_id"]
        sp["itemDistribution"] = [{"composedKey": {"key": trees[i][0]["_id"]}, "relativeProbability": w}
                                  for i, w in zip(s["t"], s["w"])]
        out["spawnpoints"].append(sp)
    return out


def compact_static(ctx, st5, static):
    """BetterLootTables's whole container loot (db/<map>/static.lb.json), in SPT's own staticLoot.json format: 5.0's file
    with each blended container type's item weights in (how many items a container holds stays 5.0's). SPT reads it
    in place of its own at a raid's start: the same size, so the same cost."""
    out = json.loads(json.dumps(st5))
    for ctype, d in static.items():
        pool = [e for e in d["itemDistribution"] if ctx.known(e["tpl"])]
        if ctype in out and pool:
            out[ctype] = {"itemcountDistribution": out[ctype]["itemcountDistribution"], "itemDistribution": pool}
    return out


def expand_static(compact, st5):
    """static.lb.json is already a whole staticLoot.json."""
    return compact


def static_factors(ctx, st4, st5, raw=False):
    """Containers, the whole map at once, like item_factors: each item's sightings over all container types both
    versions have, against what 4.1's shares predict for each type's 5.0 count. A container type's pool is big, so a
    x1.5 change can be far beyond chance yet inside SHARE_BAND; this keeps it. An item taken out of one container
    type (LIVE_REMOVED: LEDX and defibrillators out of medcases and medbags) isn't counted there: that's a change to
    that container, not to the item, and counted it took both down to x0.1-0.4 in every other container.
    Returns ({tpl: factor}, rows)."""
    seen, exp = {}, {}
    for ctype, d5 in st5.items():
        d4 = st4.get(ctype)
        if not d4:
            continue
        t5 = {e["tpl"]: e["relativeProbability"] for e in d5["itemDistribution"]}
        t4 = {e["tpl"]: e["relativeProbability"] for e in d4["itemDistribution"]}
        c4, c5 = sum(t4.values()), sum(t5.values())
        if not c4 or not c5:
            continue
        for tpl, c in t4.items():
            if tpl in LIVE_REMOVED.get(ctype, ()):
                continue
            exp[tpl] = exp.get(tpl, 0.0) + c5 * c / c4
            seen[tpl] = seen.get(tpl, 0) + t5.get(tpl, 0)
    return (seen, exp) if raw else group_factors(ctx, seen, exp)


def all_maps_static_factors(ctx, pairs):
    """static_factors over every map's containers together: a change BSG made to an item in containers everywhere
    can be too small to show on any one map, yet plain over all of them (Physical Bitcoin: 350 seen in 5.0's
    containers over 13 maps, 4.1's shares 424, +21% a raid; no map alone beyond chance). Used on a map for an item
    that map's own test leaves alone. pairs: [(st4, st5)]. Returns {tpl: factor}."""
    seen, exp = {}, {}
    for st4, st5 in pairs:
        s, e = static_factors(ctx, st4, st5, raw=True)
        for t, x in s.items():
            seen[t] = seen.get(t, 0) + x
        for t, x in e.items():
            exp[t] = exp.get(t, 0.0) + x
    # items on their own only: a group's ratio over all maps (armour, helmets) doesn't hold map by map
    factors, rows = group_factors(ctx, seen, exp)
    alone = {r[0] for r in rows}
    return {t: f for t, f in factors.items() if t in alone and exp.get(t, 0) >= 30}


def kind_totals(ctx, weights, t5, least=30):
    """A container type's share of each kind of item (handbook sub-category) is 5.0's wherever 5.0 saw that kind
    `least` times or more in it; 4.1 still sets the mix within the kind and brings back its rare items. Each item's
    own test lets through moves inside x0.87-x1.15, and hundreds of barter items each a little up took armour and
    helmets in Woods' PMC bodies (2,254 items, 76,228 sightings) to 0.0004 where 4.1 and 5.0 both have 0.0006:
    -17% helmets a raid over all maps."""
    n5 = sum(t5.values())
    tot = sum(weights.values())
    if not n5 or not tot:
        return weights
    k5, kb = {}, {}
    for t, c in t5.items():
        k5[ctx.sub.get(t, "?")] = k5.get(ctx.sub.get(t, "?"), 0) + c
    for t, w in weights.items():
        kb[ctx.sub.get(t, "?")] = kb.get(ctx.sub.get(t, "?"), 0.0) + w / tot
    scale = {k: (k5[k] / n5) / kb[k] for k in kb if k5.get(k, 0) >= least and kb[k] > 0}
    out = {t: w / tot * scale.get(ctx.sub.get(t, "?"), 1.0) for t, w in weights.items()}
    norm = sum(out.values()) or 1
    return {t: w / norm for t, w in out.items()}


def blend_static(ctx, st4, st5, blocked, everywhere=None):
    out = {}
    rep = {"types50": len(st5), "types41": len(st4), "typesBlended": 0, "itemsKept50": 0, "itemsAddedBack": 0,
           "itemsAbsentKept": 0, "typesCapped": 0}
    factors, rows = static_factors(ctx, st4, st5)
    rep["itemFactors"] = [[ctx.name(t), s, e, r] for t, s, e, r in rows]
    if everywhere:
        # only where this map's own sightings agree with the all-maps ratio (within Z sigma of it): a map where the
        # item plainly didn't change keeps its own result
        seen, exp = static_factors(ctx, st4, st5, raw=True)
        extra = {t: f for t, f in everywhere.items() if t not in factors and exp.get(t)
                 and abs(seen.get(t, 0) - f * exp[t]) <= Z * math.sqrt(f * exp[t]) + 1}
        rep["itemFactorsAllMaps"] = {ctx.name(t): round(f, 3) for t, f in extra.items()}
        factors = {**extra, **factors}
    for ctype, d5 in st5.items():
        d4 = st4.get(ctype)
        if not d4:
            continue
        t5 = {e["tpl"]: e["relativeProbability"] for e in d5["itemDistribution"]}
        t4 = {e["tpl"]: e["relativeProbability"] for e in d4["itemDistribution"]}
        if not sum(t5.values()) or not sum(t4.values()):
            continue
        weights, st = share_weights(ctx, t4, t5, M_STATIC * sum(t5.values()),
                                   blocked | LIVE_REMOVED.get(ctype, set()), factors, MAP_BAND)
        weights = kind_totals(ctx, weights, t5)
        rep["itemsKept50"] += st["changed"]
        rep["itemsAddedBack"] += st["addedBack"]
        rep["itemsAbsentKept"] += st["absentKept"]
        rep["typesCapped"] += st.get("cap", 1) < 1
        out[ctype] = {"itemcountDistribution": d5["itemcountDistribution"],
                      "itemDistribution": [{"tpl": t, "relativeProbability": max(1, round(w * 1_000_000))}
                                           for t, w in sorted(weights.items(), key=lambda x: -x[1])]}
        rep["typesBlended"] += 1
    return out, rep


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    missed_spots = "--no-missed-spots" not in sys.argv
    db5, db4 = path_from("spt-path.txt"), path_from("spt41-path.txt")
    ctx = Ctx(db5, db4)
    prices = load(os.path.join(db5, "templates", "prices.json"))
    loc5, loc4 = os.path.join(db5, "locations"), os.path.join(db4, "locations")
    all5 = sorted(m for m in os.listdir(loc5) if os.path.isfile(os.path.join(loc5, m, "looseLoot.json")))
    maps = [m for m in all5 if os.path.isfile(os.path.join(loc4, m, "looseLoot.json"))]

    # what 5.0's raids drop anywhere, loose and in containers: an item none of them has is never added back
    seen_loose, seen_static = set(), set()
    for m in all5:
        l5 = load(os.path.join(loc5, m, "looseLoot.json"))
        for sp in l5.get("spawnpoints", []) + l5.get("spawnpointsForced", []):
            seen_loose.update(it["_tpl"] for it in sp["template"]["Items"])
        f = os.path.join(loc5, m, "staticLoot.json")
        if os.path.isfile(f):
            for d in load(f).values():
                seen_static.update(e["tpl"] for e in d["itemDistribution"])

    loaded, pres = {}, {}
    for m in maps:
        l4, l5 = load(os.path.join(loc4, m, "looseLoot.json")), load(os.path.join(loc5, m, "looseLoot.json"))
        if not l4.get("spawnpoints") or not l5.get("spawnpoints"):
            continue
        loaded[m] = (l4, l5)
        pres[m] = prepass(ctx, l4, l5)
        print(f"matched {m}", flush=True)
    # taken out by BSG on any map: never added back on any map
    removed_any = set().union(*(p["removed"] for p in pres.values())) if pres else set()
    blocked_loose = removed_any | {t for t in ctx.items if t not in seen_loose}
    blocked_static = {t for t in ctx.items if t not in seen_static}

    ammo_file = os.path.join(ROOT, "tools", "ammo_labels.json")
    mixer = AmmoMix(ctx, load(ammo_file) if os.path.isfile(ammo_file) else {}, seen_static | seen_loose)

    chosen = [m for m in loaded if not args or m in args]
    empty_file = os.path.join(OUT, "empty.json")
    empty = load(empty_file) if args and os.path.isfile(empty_file) else {}
    report, lines = [], []
    totals = {"spots": [[0, 0.0, 0] for _ in BUCKETS], "items": [[0, 0.0, 0] for _ in BUCKETS]}
    vobs, vexp = [0.0] * len(BANDS), [0.0] * len(BANDS)
    everywhere = all_maps_static_factors(ctx, [(load(os.path.join(loc4, m, "staticLoot.json")),
                                                 load(os.path.join(loc5, m, "staticLoot.json"))) for m in maps])
    for m in chosen:
        l4, l5 = loaded[m]
        # taken out on another map: blocked here too, unless 5.0 still drops it loose on this map (keycards taken out
        # of one map's spots aren't gone from the next); taken out on this map: blocked
        here = pres[m]["removed"].keys() | (removed_any - pres[m]["seen5"]) | (blocked_loose - removed_any)
        loose, rl = blend_loose(ctx, m, l4, l5, pres[m], here, missed_spots)
        static, rs = blend_static(ctx, load(os.path.join(loc4, m, "staticLoot.json")),
                                  load(os.path.join(loc5, m, "staticLoot.json")), blocked_static, everywhere)
        o, e = value_bias(ctx, pres[m], prices)
        vobs = [a + b for a, b in zip(vobs, o)]
        vexp = [a + b for a, b in zip(vexp, e)]
        for kind in ("spots", "items"):
            raw = rl["calibration"]["raw" + kind.capitalize()]
            totals[kind] = [[x[0] + y[0], x[1] + y[1], x[2] + y[2]] for x, y in zip(totals[kind], raw)]
        dump(loose, os.path.join(WORK, m, "loose.json"))
        dump({"staticLoot": static}, os.path.join(WORK, m, "static.json"))
        full, matched, added = full_loose(ctx, l5, loose)
        assert matched == len(loose["spots"]), f"{m}: {matched} of {len(loose['spots'])} changed spots found again"
        held = hold_common(ctx, full, l5, pres[m]["n5"])
        rl["commonHeld"] = sorted(([ctx.name(t), round(f, 3)] for t, f in held.items()), key=lambda x: -abs(math.log(x[1])))
        rl["ammoSpotsFixed"] = fix_ammo(ctx, m, full, mixer)
        rl["ammoSpotsLeft"] = sum(1 for sp in full["spawnpoints"] if any(str(d["composedKey"]["key"]) == "0" for d in sp["itemDistribution"]))
        compact = compact_loose(m, full, l5)
        dump(compact, os.path.join(OUT, m, "loose.lb.json"))
        st5 = load(os.path.join(loc5, m, "staticLoot.json"))
        dump(compact_static(ctx, st5, static), os.path.join(OUT, m, "static.lb.json"))
        dump({"looseLoot": fingerprint(os.path.join(loc5, m, "looseLoot.json")),
              "staticLoot": fingerprint(os.path.join(loc5, m, "staticLoot.json"))}, os.path.join(OUT, m, "source.json"))
        empty[m] = empty_fix(ctx, load(os.path.join(loc4, m, "staticLoot.json")), st5)
        # the compact file must give back exactly the whole file it came from
        again = expand_loose(compact, l5)
        assert len(again["spawnpoints"]) == len([sp for sp in full["spawnpoints"] if not under_map(sp)]), f"{m}: compact file lost spots"
        for a, b in zip(again["spawnpoints"], [sp for sp in full["spawnpoints"] if not under_map(sp)]):
            assert a["probability"] == b["probability"] and a["template"]["Id"] == b["template"]["Id"], f"{m}: spot changed"
            assert math.isclose(sum(d["relativeProbability"] for d in a["itemDistribution"]),
                                sum(d["relativeProbability"] for d in b["itemDistribution"]), rel_tol=1e-9), \
                f"{m}: {a['template']['Id']} weights changed"
        # older formats, which the mod no longer reads
        for old in ("loose.json", "static.json", "looseLoot.json", "staticLoot.json"):
            if os.path.isfile(os.path.join(OUT, m, old)):
                os.remove(os.path.join(OUT, m, old))
        report.append({"map": m, "loose": rl, "static": rs})
        lines.append(f"{m}: 5.0 {rl['raids50']} raids vs 4.1 {rl['raids41']}; {rl['matched']}/{rl['spots50']} spots matched "
                     f"(scale x{rl['scale']}); chance from 4.1 {rl['rateFrom41']}, kept 5.0's {rl['rateFrom50']} "
                     f"({rl['kindsChanged']} changed kind); {rl['itemsAddedBack']} item entries added back "
                     f"({rl['spotsAddBackCapped']} spots capped), {rl['spotsAddedBack']} spots added back; containers "
                     f"{rs['typesBlended']} types, {rs['itemsAddedBack']} items added back, {rs['itemsKept50']} kept 5.0's; "
                     f"loose ammo spots split {rl['ammoSpotsFixed']} (left {rl['ammoSpotsLeft']}); "
                     f"empty share back to 4.1's in {len(empty.get(m, {}))} container types")
        print(lines[-1], flush=True)
        for name, v in rl["watch"].items():
            lines.append(f"    {name}: {v['before']} -> {v['after']} a raid (loose)")
        if rl["spotKinds"]:
            lines.append("    spot chances by kind (5.0 seen / 4.1 predicted; * = applied): "
                         + ", ".join(f"{n} x{r}{'*' if u else ''} ({s}/{e})" for n, s, e, r, u in rl["spotKinds"][:10]))
        if rl["itemFactors"]:
            lines.append(f"    changed map-wide in 1.x ({len(rl['itemFactors'])} items; 5.0 seen / 4.1 predicted): "
                         + ", ".join(f"{n} x{r} ({s}/{e})" for n, s, e, r in rl["itemFactors"][:14]))
        if rs["itemFactors"]:
            lines.append(f"    containers changed map-wide in 1.x ({len(rs['itemFactors'])} items; 5.0 seen / 4.1 predicted): "
                         + ", ".join(f"{n} x{r} ({s}/{e})" for n, s, e, r in rs["itemFactors"][:12]))
        if rl["removedItems"]:
            lines.append("    taken out by BSG (4.1 expects them, 5.0 never saw them): "
                         + ", ".join(f"{n} ({e})" for n, e in rl["removedItems"][:12]))
    lines.append("")
    lines.append("Calibration, all maps (lambda: how often 5.0's raids should have seen it; seen far below predicted: "
                 "4.1's rare tail mostly isn't in 1.x):")
    for kind in ("spots", "items"):
        lines.append(f"  {kind}:")
        for (lo, hi), r in zip(BUCKETS, totals[kind]):
            if r[0]:
                lines.append(f"    lambda {lo}-{hi if hi < 1e8 else '+'}: n={r[0]}, predicted {r[1] / r[0]:.3f}, seen {r[2] / r[0]:.3f}")
    lines.append("Value bias (5.0 sightings over what 4.1's shares predict, by flea price; 1.0 = none):")
    for (lo, hi), o, e in zip(BANDS, vobs, vexp):
        if e:
            lines.append(f"    {lo:>9,}-{hi if hi < 1e11 else '+':>9}: {o / e:.2f}  ({o:,.0f} seen, {e:,.0f} predicted)")
    dump(sorted(ctx.items), os.path.join(OUT, "items_ids.json"))
    dump(dict(sorted(empty.items())), empty_file)
    with open(os.path.join(ROOT, "tools", "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    with open(os.path.join(ROOT, "tools", "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
