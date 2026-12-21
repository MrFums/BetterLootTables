# Better Loot Tables

More loot variety for SPT 5.0.

SPT's loot tables are built from live raid dumps. Rare items don't always turn up in a set of dumps, so some spots never list them. This adds them from SPT 4.1's loot data, which was built from far more raids, wherever the spot is still the same in 1.x.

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
