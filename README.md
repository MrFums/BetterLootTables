# Better Loot Tables

More loot variety for SPT 5.0.

Built on SPT 5.0's loot tables, and keeps everything in them. Where a loot spot or container is the same as it was in SPT 4.1, it also adds the rare items SPT 4.1's data saw there (built from far more raids). Anything new or changed in 1.x stays exactly as SPT 5.0 has it.

- Rare items like LEDX can spawn in all the places they should, not only where the dumps happened to catch them
- Fixes the BSG bug where crates, weapon boxes and safes spawn empty far too often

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
