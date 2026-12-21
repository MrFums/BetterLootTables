"""Makes the release zip: dist/BetterLootTables-<version>.zip, unzipped into the SPT folder.

  SPT_Runtime/user/mods/BetterLootTables/BetterLootTables.Server.dll, config.json, db/..., LICENSE, README.md

Build first (py -I tools/build_blend.py, then dotnet build server -c Release). Stops if the zip would hold a local
path, a PDB, or a map's data without its source.json.

Usage: py -I tools/package.py
"""
import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "server", "bin", "Release")
DEST = "SPT_Runtime/user/mods/BetterLootTables/"
# what must never ship: local folders and this PC's user names (checked in every file of the zip)
PRIVATE = re.compile(rb"(/home/|[A-Za-z]:\\\\|[A-Za-z]:\\|\\Users\\|/Users/|My Drive|@gmail)", re.I)


def version():
    with open(os.path.join(ROOT, "Directory.Build.props"), encoding="utf-8") as f:
        return re.search(r"<ModVersion>([^<]+)</ModVersion>", f.read()).group(1)


def main():
    ver = version()
    files = [(os.path.join(BIN, "BetterLootTables.Server.dll"), DEST + "BetterLootTables.Server.dll"),
             (os.path.join(ROOT, "server", "config.json"), DEST + "config.json"),
             (os.path.join(ROOT, "LICENSE"), DEST + "LICENSE"),
             (os.path.join(ROOT, "README.md"), DEST + "README.md")]
    db = os.path.join(ROOT, "server", "db")
    for dirpath, _, names in os.walk(db):
        for n in sorted(names):
            p = os.path.join(dirpath, n)
            files.append((p, DEST + "db/" + os.path.relpath(p, db).replace(os.sep, "/")))
    maps = [m for m in os.listdir(db) if os.path.isdir(os.path.join(db, m))]
    bad = [m for m in maps if not os.path.isfile(os.path.join(db, m, "source.json"))]
    if bad:
        sys.exit(f"no source.json for {bad}: run tools/build_blend.py again")
    for src, _ in files:
        if src.endswith(".pdb"):
            sys.exit(f"a PDB: {src}")
        with open(src, "rb") as f:
            hit = PRIVATE.search(f.read())
        if hit:
            sys.exit(f"{os.path.relpath(src, ROOT)} holds {hit.group(0)!r}: not shipped")
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    out = os.path.join(ROOT, "dist", f"BetterLootTables-{ver}.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for src, arc in files:
            z.write(src, arc)
    print(f"{out}: {len(files)} files, {os.path.getsize(out) / 1048576:.1f} MB")


if __name__ == "__main__":
    main()
