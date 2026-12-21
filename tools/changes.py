"""What BetterLootTables changes, as tables: SPT 5.0's own loot files against BetterLootTables's (server/db, expanded back into
SPT's format), per map and per item.

Expected count of an item a raid:
  - loose: how often each spot is picked, from RAIDS raids drawn as SPT 5.0 draws them (LocationLootGenerator
    since ec4e26d: forced and always-spawn spots first, one a template id; a count from spawnpointCount's normal,
    less those, the spots of chance 1 next, the rest drawn by weight without replacement, one spot per locationId), and each item gets its share of the spot's entries. A guess of
    min(1, count x weight / all weights) instead was far off where a raid takes many of the spots (Labs: LEDX
    halved and loose value -6%, where the real draw gives +6% and +1%)
  - containers: each container type's spawn chances summed (staticContainers.json), times how many items it holds
    on average (itemcountDistribution), times the item's share of its pool
  - containers with BetterLootTables include the empty container fix (db/empty.json), as the mod applies it
Value is the flea price (templates/prices.json). An estimate for comparing before and after, not a simulation.

Usage: py -I tools/changes.py   (writes tools/changes.md)
"""
import heapq
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_blend import expand_loose, expand_static  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTABLE = ["5c0530ee86f774697952d952", "57347ca924597744596b4e71", "59faff1d86f7746c51718c9c",
           "5c052e6986f7746b207bc3c9", "5c12620d86f7743f8b198b72", "5c05308086f7746b2101e90b",
           "5c05300686f7746dce784e5d", "5af0534a86f7743b6f354284", "5c94bbff86f7747ee735c08f",
           "590c657e86f77412b013051d", "5aafbcd986f7745e590fff23", "5c0126f40db834002a125382",
           "64b7bbb74b75259c590fa897", "59e68f6f86f7746c9f75e846", "5d1b376e86f774252519444e",
           "5d235a5986f77443f6329bc6", "5e2af55f86f7746d4159f07c", "5c093ca986f7740a1867ab12",
           "5d1b36a186f7742523398433", "6389c7c46e4e5dd76d1af6a2"]


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def db5():
    with open(os.path.join(ROOT, "spt-path.txt"), encoding="utf-8") as f:
        return os.path.join(f.read().strip(), "SPT_Runtime", "SPT_Data", "database")


RAIDS = 1000


def scourge(sp):
    # SPT drops scourge spots (loose and forced) unless the Scourge event is on; it's off outside its dates
    return "scourge" in sp["template"]["Id"].lower()


def forced_groups(sps):
    """Forced spots by template id: SPT puts down one spot a group, drawn by their chances (ChooseForcedPositions)."""
    groups = {}
    for i, sp in enumerate(sps):
        if not scourge(sp):
            groups.setdefault(sp["template"]["Id"], []).append(i)
    return list(groups.values())


def chance(sp):
    p = sp.get("probability")
    return 1.0 if p is None else p


def spot_rates(ll, raids=RAIDS, seed=1):
    """How often each spot is picked a raid, drawn as SPT 5.0 draws them (since ec4e26d, 2026-12-18):
    - forced: spawnpointsForced, plus the always-spawn spots, whose template-id group goes in when a roll is under
      the group's summed chance (ChooseAlwaysSpawnPoints); then one spot a group, by chance (ChooseForcedPositions)
    - the raid's count from spawnpointCount's normal, minus the forced items put down, minus the spots of chance 1;
      the rest drawn by weight without replacement; one spot per locationId"""
    sps = ll["spawnpoints"]
    rng = random.Random(seed)
    always = forced_groups([sp if sp["template"].get("IsAlwaysSpawn") else {"template": {"Id": "scourge"}} for sp in sps])
    forced = forced_groups(ll.get("spawnpointsForced", []))
    sure = [i for i, sp in enumerate(sps) if not sp["template"].get("IsAlwaysSpawn") and not scourge(sp)
            and sp.get("probability") == 1.0]
    drawn = [(i, sp["probability"]) for i, sp in enumerate(sps)
             if not sp["template"].get("IsAlwaysSpawn") and not scourge(sp)
             and sp.get("probability") != 1.0 and (sp.get("probability") or 0) > 0]
    loc = [sp.get("locationId") for sp in sps]
    mean, std = ll["spawnpointCount"]["mean"], ll["spawnpointCount"]["std"]
    hits = [0] * len(sps)
    for _ in range(raids):
        put = len(forced)
        for g in always:
            ws = [chance(sps[i]) for i in g]
            if rng.random() < sum(ws):
                hits[rng.choices(g, weights=ws)[0] if sum(ws) > 0 else g[0]] += 1
                put += 1
        k = int(round(rng.gauss(mean, std)) - put - len(sure))
        pick = list(sure)
        if k > 0:
            # weighted draw without replacement: the k largest u^(1/w) (Efraimidis-Spirakis), as DrawAndRemove
            pick += [i for _, i in heapq.nlargest(k, ((rng.random() ** (1 / w), i) for i, w in drawn))]
        seen = set()
        for i in pick:
            if loc[i] not in seen:
                seen.add(loc[i])
                hits[i] += 1
    return [h / raids for h in hits]


def spot_items(sp, p, out):
    """Adds a spot's items, each its share of the spot's entries, times p."""
    items = sp["template"]["Items"]
    tops = {str(it.get("composedKey") or it["_id"]): it["_tpl"] for it in items if not it.get("parentId")}
    ids = {it["_id"]: it["_tpl"] for it in items if not it.get("parentId")}
    dist = sp.get("itemDistribution")
    if not dist:
        # a forced spot without a distribution puts down its first item
        if items:
            out[items[0]["_tpl"]] = out.get(items[0]["_tpl"], 0) + p
        return
    n = sum(d["relativeProbability"] for d in dist) or 1
    for d in dist:
        k = str(d["composedKey"]["key"])
        tpl = tops.get(k) or ids.get(k)
        if tpl:
            out[tpl] = out.get(tpl, 0) + p * d["relativeProbability"] / n


def loose_per_raid(ll):
    sps = ll["spawnpoints"]
    rates = spot_rates(ll)
    out = {}
    for sp, p in zip(sps, rates):
        if p:
            spot_items(sp, p, out)
    fs = ll.get("spawnpointsForced", [])
    for g in forced_groups(fs):
        ws = [chance(fs[i]) for i in g]
        tot = sum(ws)
        for i, w in zip(g, ws):
            spot_items(fs[i], w / tot if tot else 1 / len(g), out)
    return out


def static_per_raid(sl, sc):
    n = {}
    for c in sc.get("staticContainers", []):
        tpl = c["template"]["Items"][0]["_tpl"]
        n[tpl] = n.get(tpl, 0) + c["probability"]
    out = {}
    for ctype, d in sl.items():
        if ctype not in n:
            continue
        cd = d["itemcountDistribution"]
        mean = sum(x["count"] * x["relativeProbability"] for x in cd) / (sum(x["relativeProbability"] for x in cd) or 1)
        tot = sum(e["relativeProbability"] for e in d["itemDistribution"]) or 1
        for e in d["itemDistribution"]:
            out[e["tpl"]] = out.get(e["tpl"], 0) + n[ctype] * mean * e["relativeProbability"] / tot
    return out


def money(v):
    return f"{v / 1e6:.2f}M" if v >= 1e6 else f"{v / 1e3:.0f}k"


def main():
    db = db5()
    names = load(os.path.join(db, "locales", "global", "en.json"))
    prices = load(os.path.join(db, "templates", "prices.json"))
    name = lambda t: names.get(f"{t} Name") or t
    out = os.path.join(ROOT, "server", "db")
    maps = sorted(m for m in os.listdir(out) if os.path.isfile(os.path.join(out, m, "loose.lb.json")))
    rows, items = [], {}
    empty_file = os.path.join(out, "empty.json")
    empty = load(empty_file) if os.path.isfile(empty_file) else {}
    for m in maps:
        loc = os.path.join(db, "locations", m)
        sc = load(os.path.join(loc, "staticContainers.json"))
        l5, st5 = load(os.path.join(loc, "looseLoot.json")), load(os.path.join(loc, "staticLoot.json"))
        b_l = loose_per_raid(l5)
        a_l = loose_per_raid(expand_loose(load(os.path.join(out, m, "loose.lb.json")), l5))
        b_s = static_per_raid(st5, sc)
        lb_static = expand_static(load(os.path.join(out, m, "static.lb.json")), st5)
        # the empty container fix (db/empty.json), as the mod applies it
        for ctype, w in empty.get(m, {}).items():
            if ctype in lb_static:
                cd = [x for x in lb_static[ctype]["itemcountDistribution"] if x["count"] != 0]
                lb_static[ctype] = dict(lb_static[ctype], itemcountDistribution=cd + ([{"count": 0, "relativeProbability": w}] if w > 0 else []))
        a_s = static_per_raid(lb_static, sc)
        val = lambda d: sum(prices.get(t, 0) * c for t, c in d.items())
        rows.append((m, val(b_l), val(a_l), val(b_s), val(a_s), sum(b_l.values()), sum(a_l.values())))
        for t in set(b_l) | set(a_l) | set(b_s) | set(a_s):
            e = items.setdefault(t, {})
            e[m] = (b_l.get(t, 0) + b_s.get(t, 0), a_l.get(t, 0) + a_s.get(t, 0))
    lines = ["## Loot value a raid, per map (flea prices)", "",
             "| Map | Loose items a raid | Loose loot | Container loot | All |",
             "|---|---|---|---|---|"]
    for m, bl, al, bs, as_, nb, na in rows:
        pct = lambda a, b: f"{(a / b - 1) * 100:+.0f}%" if b else "new"
        lines.append(f"| {m} | {nb:.0f} → {na:.0f} | {money(bl)} → {money(al)} ({pct(al, bl)}) | "
                     f"{money(bs)} → {money(as_)} ({pct(as_, bs)}) | {pct(al + as_, bl + bs)} |")
    lines += ["", "## Notable items: how many a raid, 5.0 → BetterLootTables (loose plus containers)", "",
              "| Item | All maps (one raid each) | " + " | ".join(maps) + " |", "|---|---|" + "---|" * len(maps)]
    for t in NOTABLE:
        if t not in items:
            continue
        cells = []
        for m in maps:
            b, a = items[t].get(m, (0, 0))
            cells.append("·" if b < 0.005 and a < 0.005 else f"{b:.2f} → {a:.2f}")
        tb = sum(x[0] for x in items[t].values())
        ta = sum(x[1] for x in items[t].values())
        all_maps = f"{tb:.2f} → {ta:.2f} ({(ta / tb - 1) * 100:+.0f}%)" if tb else f"0 → {ta:.2f}"
        lines.append(f"| {name(t)} | {all_maps} | " + " | ".join(cells) + " |")
    moved = []
    for t, per in items.items():
        b = sum(x[0] for x in per.values())
        a = sum(x[1] for x in per.values())
        moved.append(((a - b) * prices.get(t, 0), t, b, a))
    moved.sort()
    for title, part in (("## Biggest gains in value (all maps, one raid on each)", moved[::-1][:15]),
                        ("## Biggest drops in value (all maps, one raid on each)", moved[:15])):
        lines += ["", title, "", "| Item | 5.0 | BetterLootTables | Value change |", "|---|---|---|---|"]
        for dv, t, b, a in part:
            lines.append(f"| {name(t)} | {b:.2f} | {a:.2f} | {'+' if dv >= 0 else '-'}{money(abs(dv))} |")
    text = "\n".join(lines) + "\n"
    with open(os.path.join(ROOT, "tools", "changes.md"), "w", encoding="utf-8") as f:
        f.write(text)
    print(text.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8"))


if __name__ == "__main__":
    main()
