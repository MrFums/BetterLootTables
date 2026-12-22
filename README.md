# Better Loot Tables

**More loot variety for SPT 5.0.**

![Customs intel spot](imageExamples/spot-intel-customs.webp)

*Same intel spot on Customs, without and with the mod.*

## Why it's needed

SPT's loot comes from recording real raids: if an item was seen at a spot, it can spawn there. SPT5 only uses raids from 1.0 and later, which is about 500 a map as of writing. For comparison's sake, SPT 4.1 had about 13,500 a map.

500 raids is plenty for common loot, but not fully for rare loot. If an item has a 1 in 2,000 chance at a spot, there's a 78% chance that 500 raids never see it there. If it was never seen, it can never spawn there in your game, however many raids you play.

![Woods valuables spot](imageExamples/spot-valuables-woods.webp)

*A valuables spot on Woods. SPT 5.0's raids haven't seen a Bitcoin here yet, so without the mod it can't spawn.*

## What it does

- Adds the missing items back, using 4.1's data where the spot or container hasn't changed since.
- Fills in near-complete sets. If a spot drops every poster but one, the last one can spawn there too.
- Keeps everything that's new in SPT 5.0.
- Fixes crates, weapon boxes, safes and drawers being empty far too often (base game bug).

![Customs valuables spot](imageExamples/spot-valuables-customs.webp)

*A valuables spot on Customs. Same loot as before, plus the odd Bitcoin.*

Want to see your own loot like this? Use [Satellite](https://sp-mod.com/mod/3373/satellite) and click on any spot.

## What it doesn't do

It isn't a loot boost. You get about the same amount of loot, just more variety.

It doesn't touch:
- Icebreaker, Terminal, dark Labs, Infected Labs, Infected Factory and the Ground Zero tutorial (4.1 has no data for them)
- Quest items and airdrops
- Bot gear, traders or the flea
- SPT's files. It's all done in memory, so delete the mod and you're back to normal

Should be compatible with mods that change loot. If a mod replaces the loot tables completely, pick one or the other.

## Install

Extract the zip into your SPT folder. Server only.

## Settings

All on by default, in `config.json`:
- `looseLoot`, `containerLoot`: use the mod's loot
- `fixEmptyContainers`, `fixEmptyPadlockedCrates`, `fixEmptyWeaponBoxes`: the empty container fixes
- `maps`: turn off a map, e.g. `"maps": { "rezervbase": "off" }`

## Issues

Bugs or questions: SPT Pub Discord, mods-development channel, thread "fums mods" ([link](https://discord.com/channels/875684761291599922/1562201063535415536)).

## How it works

The full method is in [HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).
