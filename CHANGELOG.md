# Changelog

## 1.0.0

First release, for SPT 5.0.

- Keeps all of SPT 5.0's loot and adds rare items from SPT 4.1's data where a spot or container hasn't changed. Anything new or changed in 1.x stays as SPT 5.0 has it.
- Fixes the BSG bug where crates, weapon boxes, safes and drawers spawn empty far too often.
- Padlocked crates and the long and green weapon boxes are never empty.
- Near-complete sets are filled in: a loot spot that has nearly all of a kind of item that its sister spots drop (all the posters but one, all the ammo but two) gets the rest too, unless the spot was seen so often that the missing item would have turned up.
- Checked against SPT 5.0's own loot, spot by spot and raid by raid: loot per raid and its value match SPT 5.0, and each container type's share of armour, helmets, guns and barter items follows live.
- Common items spawn as often as in SPT 5.0 on every map.
- LEDX and defibrillators stay out of Medcases and Medbags, as on live.
- Keeps working when an SPT update changes the loot data: the mod's own loot tables are always used.
- Built on SPT 5.0.0's loot data.
