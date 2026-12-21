# Better Loot Tables

A server mod for SPT 5.0.

SPT's loot tables come from raids dumped on live Tarkov. There are only a few hundred of those raids per map, so rare
loot often just isn't in them. If nobody happened to find a LEDX on a certain shelf in those raids, that shelf can
never spawn one in SPT, even though it can on live.

This mod fills in those gaps. SPT 4.1's tables were built from around 13,500 raids per map, so wherever a loot spot
or container is still the same in 1.x, its chances and item list come from those. Anything BSG changed in 1.x stays
exactly as SPT 5.0 has it, and items BSG removed stay removed.

## What you'll notice

- Rare items can turn up in the places they're meant to, not only where the dumps happened to catch them.
- Loose ammo spots give all sorts of rounds again, instead of each spot only ever giving one type.
- Poster spots can give any poster, not just the few the dumps caught there.
- Supply crates, weapon boxes, safes and drawers come up empty about as often as they used to (the 1.x data has a lot
  of them empty).
- Padlocked crates and the long and green weapon boxes are never empty.

## What it doesn't change

- How much loot there is. Total loot value per raid stays within a few percent of SPT 5.0's.
- Quest items, forced spawns and the guaranteed loot spots.
- Airdrops.

## Install

Extract the zip into your SPT folder. Server only, nothing for the client.

## Settings

In `SPT_Runtime/user/mods/BetterLootTables/config.json`, all on by default:

- `looseLoot`, `containerLoot`: use the mod's loose and container loot.
- `fixEmptyContainers`: containers aren't empty more often than they used to be.
- `fixEmptyPadlockedCrates`, `fixEmptyWeaponBoxes`: these are never empty.
- `checkSptData`: if an SPT update changes a map's loot data, that map goes back to SPT's own loot until this mod is
  updated (the server log tells you which maps).
- `maps`: turn the mod off for one map, e.g. `"maps": { "rezervbase": "off" }`.

## Other mods

Loot multiplier mods like SVM work fine with it. They change how much loot spawns, this changes what can spawn.
A mod that replaces SPT's loot files directly will be overridden on the maps this covers; turn those maps off in
`maps` if you want that mod's loot there instead.

It costs nothing: raids load a bit faster than vanilla and the server uses a bit less memory.

## More detail

[How it works](https://github.com/MrFums/BetterLootTables/blob/main/docs/HOW-IT-WORKS.md) has the method, the numbers and how to rebuild the tables.

## License

MIT.
