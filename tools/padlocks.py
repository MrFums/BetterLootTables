"""Makes server/db/padlocks.json: the ids of the crates with a padlock on (Tarkov 1.3's, shot off to open), by map.
The server mod never lets one of these spawn empty (EmptyCrates.cs). The list is Satellite's web/padlocks.js, read
from the game's own level files by Satellite's tools/padlocks.py; run that first after a game update.
Usage: py -I tools/padlocks.py <Satellite's web/padlocks.js>"""
import json
import os
import re
import sys

src = open(sys.argv[1], encoding="utf-8").read()
src = src[src.index("{", src.index("SATELLITE_PADLOCKS")):src.rindex("}") + 1]
pad = {m.lower(): sorted(ids) for m, ids in json.loads(re.sub(r",\s*([\]}])", r"\1", src)).items()}
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "server", "db", "padlocks.json")
with open(out, "w", encoding="utf-8", newline="\n") as f:
    json.dump(pad, f, indent=1)
    f.write("\n")
print({m: len(v) for m, v in pad.items()})
