# Better Loot Tables

**More loot variety for SPT 5.0.**

Fills in the rare loot that SPT 5.0's data hasn't seen yet, so more items can turn up in more of the places they should. Same amount of loot, more variety. Server only.

![One stim spot in The Lab, before and after](imageExamples/spot-stims-lab.webp)

*One stim spot in The Lab, and everything it can spawn. SPT 5.0's data has seen 10 stims there so far. With the mod it can be any of 22, and the spot itself spawns about as often as before.*

**Want to see it for yourself?** These pictures are from my other mod, [Satellite](https://sp-mod.com/mod/3373/satellite). Click any loot spot or container on its map to see everything it can spawn and how likely each item is.

Need help, want to report a bug or request something? Find me in the SPT Pub Discord, mods-development channel, thread "fums mods" ([link](https://discord.com/channels/875684761291599922/1562201063535415536) if you're already in the server).

## Why it's needed

SPT's loot comes from recording real raids: if an item was seen at a spot, it can spawn there. SPT 5.0 only uses raids from 1.0 and later, which is about 500 a map as of writing. For comparison's sake, SPT 4.1 had about 13,500 a map.

500 raids is plenty for common loot, but not for rare loot. If an item has a 1 in 2,000 chance at a spot, there's a 78% chance that 500 raids never see it there. If it was never seen, it can never spawn there in your game, however many raids you play.

| Item's chance at a spot | Never seen in 500 raids | Never seen in 13,500 raids |
|---|---|---|
| 1 in 100 | 0.7% | 0% |
| 1 in 500 | 37% | 0% |
| 1 in 2,000 | 78% | 0.1% |

## What it does

- **Adds the missing items back.** Where a loot spot or container hasn't changed since SPT 4.1, the mod uses 4.1's much bigger record to fill in the rare items, at the right odds. LEDX, for example, can turn up in 111 loose loot spots on Shoreline instead of 42.
- **Fills in near-complete sets.** If a spot drops every poster but one, or all the ammo but two, the rest can spawn there too.
- **Keeps what's new.** All of SPT 5.0's loot is still there, and anything added or changed since 1.0 stays the way SPT 5.0 has it.
- **Fixes empty containers.** Crates, weapon boxes, safes and drawers spawn empty far too often, a base game bug. Padlocked crates and the long and green weapon boxes are now never empty.

![One valuables spot on Streets, before and after](imageExamples/spot-valuables-streets.webp)

*A valuables spot on Streets of Tarkov. It spawns in 2.7% of raids with or without the mod, but now it can be a Physical Bitcoin or a GreenBat too.*

![Moonshine spots on Interchange, before and after](imageExamples/moonshine-interchange.webp)

*Everywhere Moonshine can spawn as loose loot on Interchange: 87 spots before, 653 after (the picture shows the mall). You'll find it about as often as before, just not always in the same places. The rings are loose loot spots, the other icons are containers.*

### Maps
Customs, Factory (day and night), Ground Zero (both levels), Interchange, The Lab, The Labyrinth, Lighthouse, Reserve, Shoreline, Streets of Tarkov and Woods.

## What it doesn't touch

It isn't a loot boost. You get the same amount of loot, worth about the same per raid, with more variety in what you find.

### Maps
These have no SPT 4.1 data to fill the gaps with, so they keep SPT's own loot:
- Icebreaker
- Terminal
- The Lab (dark)
- Infected Lab and Infected Factory
- Ground Zero's tutorial raid

### Everything else
- Quest items and airdrops
- How many loose items spawn in a raid
- Where containers are, and how often they spawn
- What bots, bosses and PMCs carry
- Traders, the flea market, the Scav case and your profile
- SPT's own files. The loot is swapped in memory when the server starts, so removing the mod puts everything back to normal.

## Install

SPT 5.0.x. Server only, players don't need anything. Works with Fika.

1. Close the server.
2. Download the latest `BetterLootTables-<version>.zip` from [Releases](https://github.com/MrFums/BetterLootTables/releases) and extract it into your SPT folder. It goes to `SPT_Runtime\user\mods\BetterLootTables\` by itself.

To update, extract the new zip over the old one.

To remove, delete the folder above.

## Settings

All on by default, in `config.json` in the mod's folder. Restart the server after a change.

| Setting | What it does |
|---|---|
| `looseLoot` | Uses the mod's loose loot |
| `containerLoot` | Uses the mod's container loot |
| `fixEmptyContainers` | Containers are empty less often |
| `fixEmptyPadlockedCrates` | Padlocked crates are never empty |
| `fixEmptyWeaponBoxes` | Long and green weapon boxes are never empty |
| `maps` | Turns off a map, e.g. `"maps": { "rezervbase": "off" }` |

## Compatibility

It should be compatible with mods that change loot, such as ones that change how much loot spawns or add their own items to it. Their changes are applied on top of this mod's loot.

- A mod that replaces the whole loot tables does the same job as this one, so use one or the other.
- SPT updates: the mod keeps using its own loot tables, and I'll update them when SPT's loot data changes.

## Reporting issues
Please report issues in my Discord thread on the SPT server [here](https://discord.com/channels/875684761291599922/1562201063535415536), in this mods issue section, or on [GitHub issues](https://github.com/MrFums/BetterLootTables/issues).

## How it works
The full method, map by map, is in [HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).
