"""Collects the loose-ammo labels of SPT builds into tools/ammo_labels.json, for build_blend.py's loose ammo fix.

SPT's loot dump processor gives every loose cartridge composedKey "0" (it leaves ammo out of the key, so a lone round
has nothing left to add up): every round seen at a spot is counted as one entry, named after one of them. Which one
changes from build to build, so each build's label is one round really seen at that spot. Pooled over builds and
spots, the labels are a sample of what loose ammo spots drop.

Usage: py -I tools/ammo_labels.py
  Reads ammo-builds.txt next to this folder (gitignored): one build a line, "<name> <SPT folder>". Builds already in
  ammo_labels.json keep their labels; a name listed again is read again.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tools", "ammo_labels.json")


def labels_of(spt):
    loc = os.path.join(spt, "SPT_Runtime", "SPT_Data", "database", "locations")
    out = {}
    for m in sorted(os.listdir(loc)):
        f = os.path.join(loc, m, "looseLoot.json")
        if not os.path.isfile(f):
            continue
        with open(f, encoding="utf-8-sig") as fh:
            ll = json.load(fh)
        for sp in ll.get("spawnpoints", []):
            if not any(str(d["composedKey"]["key"]) == "0" for d in sp["itemDistribution"]):
                continue
            root = next((i for i in sp["template"]["Items"] if str(i.get("composedKey")) == "0" and not i.get("parentId")), None)
            if root:
                out.setdefault(m, {})[sp["template"]["Id"]] = root["_tpl"]
    return out


def main():
    data = {"builds": [], "maps": {}}
    if os.path.isfile(OUT):
        with open(OUT, encoding="utf-8") as fh:
            data = json.load(fh)
    with open(os.path.join(ROOT, "ammo-builds.txt"), encoding="utf-8") as fh:
        builds = [line.strip().split(None, 1) for line in fh if line.strip() and not line.startswith("#")]
    for name, spt in builds:
        for spots in data["maps"].values():
            for by in spots.values():
                by.pop(name, None)
        for m, spots in labels_of(spt).items():
            for sid, tpl in spots.items():
                data["maps"].setdefault(m, {}).setdefault(sid, {})[name] = tpl
        if name not in data["builds"]:
            data["builds"].append(name)
        print(f"{name}: read")
    data["maps"] = {m: dict(sorted(s.items())) for m, s in sorted(data["maps"].items())}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=False)
    n = sum(len(by) for s in data["maps"].values() for by in s.values())
    print(f"{n} labels over {sum(len(s) for s in data['maps'].values())} spots, builds: {', '.join(data['builds'])}")


if __name__ == "__main__":
    main()
