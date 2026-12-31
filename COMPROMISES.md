# Compromises, and why

Everything here was weighed against the 2 MB cartridge, the Super FX 2's 64 KB of RAM, or the rule that Randy
Linden's renderer stays as he wrote it.

## Left out

| Compromise | Why |
|---|---|
| **Three cartridges instead of one** | 2 MB is the most the Super FX 2 can read; the maps, textures and monsters need about three times that |
| **MAP31 and MAP32, the secret Wolfenstein levels** | They need their own textures and enemies for two levels. MAP15's secret exit leads to MAP16 instead |
| **The chainsaw** | Its slot holds the Super Shotgun. Chainsaws on the maps became shotguns |
| **The Computer Map** | Its slot holds the Megasphere; automaps are always complete |
| **See-through textures** (grates, bars, vines) | The renderer has none. The openings are simply open |

## Simplified

| Compromise | Why |
|---|---|
| **Monsters always face you** | That is how the Reality Engine reaches playable speed on a SNES |
| **Floors and ceilings share 8 pictures per cartridge**, each floor in its own colours; far away they fade to a plain colour, and ceiling lights and teleporters stay plain | There is little room left on the cartridges, and distant floors would only flicker |
| **At most 80 monsters per map and difficulty** | The engine holds 100 moving objects, and projectiles need some of them. The weakest monsters are thinned first |
| **Fewer decorations and small pickups in crowded maps** | At most 180 fixed objects per difficulty, and the level converter rejects a map with 250 in total. *Barrels o' Fun* keeps 76 of its 213 barrels: the engine draws 28 objects at once, and more barrels would have hidden the monsters |
| **Walls at half horizontal detail where space requires it** (all of Episode 1) | Better than losing textures |
| **Fewer animation frames per monster** | Makes room for the eight new ones |
| **PlayStation layouts in Episodes 2 and 3** | Some rooms are simpler than on PC. The PC versions don't fit |

## Differences you may notice

| Compromise | Why |
|---|---|
| **Arch-viles don't raise the dead** | The engine has nothing like resurrection |
| **The Icon's brain is covered by a flat texture** | Doom II covers the opening with a see-through one, which the engine can't draw |
| **The Icon's backwards greeting is a scream instead** | Five seconds of speech take 9 KB; Episode 3 has about 3 KB left, in small pieces |
| **Pain Elementals release no Lost Souls when they die** | Moving-object limit |
| **Fast doors and lifts move at normal speed** | The engine knows one speed |
| **A few fast doors open without their key** (types 99 and 134–136) | The engine has no keyed version of them |
| **Teleporters meant only for monsters don't work** (types 125/126), nor does line type 104 | Not in the engine. Some ambushes are smaller than on PC |
| **Less control in the air** | The engine keeps your speed while falling, but not your steering. The [map edits](CHANGES.md#map-edits) cover the places where it mattered |

## How far it has been tested

Every level is checked to start, and a script checks that its exit can be reached on every difficulty. Episode 1 (before
MAP09 was added) was played from start to finish in Mesen; Episodes 2 and 3 were played in parts. A member of
the community built the game with the Builder and ran it on a real SNES with an FX Pak Pro flash cartridge: it works. More
reports are welcome.
