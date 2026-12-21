# Better Loot Tables

Fills in gaps in SPT 5.0's loot tables.

SPT's loot comes from a limited number of live raid dumps, so a lot of rare loot was never seen in some spots and can't spawn there. This fills those gaps using SPT 4.1's much bigger tables, wherever BSG hasn't changed the spot.

- Rare items like LEDX can spawn where they should
- Loose ammo spots give any ammo, not just one type
- Poster spots can give any poster
- Fewer empty crates, weapon boxes and safes

Same amount of loot. Works with SVM.

## Install

Extract the zip into your SPT folder. Server only.

## Settings

All on by default, in `config.json`:
- `looseLoot`, `containerLoot`: use the mod's loot
- `fixEmptyContainers`, `fixEmptyPadlockedCrates`, `fixEmptyWeaponBoxes`: the empty container fixes
- `checkSptData`: a map falls back to SPT's loot if an SPT update changes it
- `maps`: turn off a map, e.g. `"maps": { "rezervbase": "off" }`

[How it works](https://github.com/MrFums/BetterLootTables/blob/main/docs/HOW-IT-WORKS.md)
