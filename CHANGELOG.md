# Changelog

## 1.0.0

First release, for SPT 5.0.

- Keeps all of SPT 5.0's loot and adds rare items from SPT 4.1's data where a spot or container hasn't changed. Anything new or changed in 1.x stays as SPT 5.0 has it.
- Fixes the BSG bug where crates, weapon boxes, safes and drawers spawn empty far too often.
- Padlocked crates and the long and green weapon boxes are never empty.
- Near-complete sets are filled in: a loot spot that has nearly all of a kind of item that its sister spots drop (all the posters but one, all the ammo but two) gets the rest too, unless the spot was seen so often that the missing item would have turned up.
- Checked against SPT 5.0's own loot, spot by spot and raid by raid: loot per raid and its value match SPT 5.0, and each container type's share of armour, helmets, guns and barter items follows live.
- LEDX and defibrillators stay out of Medcases and Medbags, as on live.
- If an SPT update changes a map's loot data, that map uses SPT's own loot until the mod is updated, and the server log says so.
- Built on SPT 5.0 BE ec4e26d's loot data.
