# What was changed for the SNES, and why

The goal was all 30 regular Doom II maps on a real 1995 engine, and *fun* there. Each entry says what was
done, why, and what the player gets from it. What had to give is in [COMPROMISES.md](COMPROMISES.md).

## Cartridges and levels

| Change | Why | What it does for the game |
|---|---|---|
| **Three cartridges**: *Episode 1: Star Base* (MAP01–11), *Episode 2: The City* (MAP12–20), *Episode 3: Return to Hell* (MAP21–30) | The Super FX 2 can read 2 MB, and Doom II needs about three times that | All 30 regular maps, split where Doom II's own story text screens fall |
| **Seven large maps are split in two** (MAP13, 14, 15, 17, 19, 24, 29) | They exceed the engine's limits: 205 sectors, 1118 lines and 1056 vertexes per level | The maps stay whole instead of being trimmed. They are cut at natural choke points; keys, weapons and health carry over, with no score screen in between |
| **Episodes 2 and 3 start fully equipped**: 200 health and armour, all weapons, a backpack, full ammo | In Doom II you would arrive at MAP12 and MAP21 with a full arsenal; separate cartridges can't carry one over | Each cartridge plays like the middle of the game, not a pistol start. Dying on the first map gives the same gear back |
| **Episodes 2 and 3 use the PlayStation layouts and textures** (from PSX Doom CE); Episode 1 and MAP30 use the PC maps | The PlayStation maps use far fewer and smaller textures, but still look right | Rich-looking city and hell levels that fit. Maps the 1995 PlayStation game left out come from the fan-made *Lost Levels* |
| **PC monster placement restored on the PlayStation maps** | The PlayStation versions swapped or dropped monsters, and had no Arch-viles | The monsters you remember, where you remember them |
| **PlayStation maps relit** using the light of the PC map at the same spot, with a lift outdoors and a minimum level | PSX Doom stored very low light levels because it lit rooms with coloured light. On this engine that was nearly black | Streets and yards can be read at a glance; side rooms and closets are still moodier than the rest |

## Map edits

The engine has no running jump worth relying on: you fall sooner and steer less. Every spot that needed a
perfect one now has a fair way across. No route was removed.

| Map | Edit | Why |
|---|---|---|
| MAP01 | The secret rocket launcher's platform is lowered to step height, and every edge opens the secret | It had to be dropped onto from above |
| MAP08 | One invulnerability sphere less in the Cyberdemon and Baron room | Doom II has a second one there on the easy and medium skills; the room is known for one invulnerability and one soul sphere |
| MAP09 | The fast-rising stairs and a switch-raised step are there from the start | The engine lacks those two actions, and the PC route needs a running jump off moving stairs |
| MAP11 | The ledge switch now also raises a **bridge** to the platform | The PC version is a long running jump |
| MAP15 | The lava moat's floor is higher, so it can be waded | It was crossed by gliding off a ledge |
| MAP17 | The trench between two rooms is now steps | Running jump |
| MAP19 | The lake bed is higher, so the ledges can be stepped onto | Running jump |
| Several | "Turbo" stairs are already raised | The engine has no 16-unit fast stairs |

## Monsters, weapons and balance

| Change | Why | What it does for the game |
|---|---|---|
| **Eight Doom II monsters added**: Chaingunner, Hell Knight, Revenant, Mancubus, Arachnotron, Pain Elemental, Arch-vile and the Icon of Sin | SNES Doom has none of them | It is Doom II, not Doom with new maps |
| **Pain Elementals fire real Lost Souls**, then switch to soul-shaped projectiles when the level is crowded | The engine can only hold 100 moving objects | They stay dangerous and can't overflow the engine |
| **The Mancubus fires from both arms**: two fireballs at once, three volleys per attack as on PC. When a level is crowded it alternates arms instead | It used to fire single shots down the middle | You dodge sideways between the two streams, as on PC |
| **The Revenant fights like on PC**: 300 health, fast on its feet, comes at you for about a second before its first shot, half its missiles follow you (a fifth slower than a rocket, so you can dodge them), and up close it stops firing and charges in to punch. Hurt it and it hits back at once | It was a slow soldier with a rocket | Keep your distance and take cover, or fight it up close and trade punches |
| **The Arch-vile's fire**: flames burn in your face while it winds up, then the blast hurts and throws you into the air. Get out of its sight before the clap and nothing happens | Its attack used to hit without a warning | You see it coming and can run for cover |
| **Own projectile pictures** for the Revenant, Mancubus and Arachnotron | They used to borrow the rocket, the Imp's fireball and the plasma ball | You can tell who is shooting |
| **Super Shotgun**, in the chainsaw's slot | The engine has eight weapon slots | Doom II's signature weapon, with its own sound and reload |
| **Their own voices**: the Arch-vile, Arachnotron, Mancubus, Revenant and Pain Elemental have their real alert calls, played every time one wakes up (and the Arch-vile and Arachnotron have their death cries) | The engine lets most monsters call on only one sighting in four, and these five used to borrow other monsters' voices | You hear what is coming before you see it |
| **The Icon of Sin screams** when a rocket hits its brain, and once when you come out of the teleporter | It used to borrow the demons' pain sound | You know that you hit it |
| **The plasma rifle's own shot**, for the player and the Arachnotron | SNES Doom uses the fireball sound for it | It sounds like plasma |
| **The BFG's own sound**, starting when you pull the trigger | SNES Doom uses the fireball sound, and only when the ball leaves | It charges up, then fires |
| **Megasphere**, in the Computer Map's slot; every automap is fully revealed instead | One free item slot, two items | The better pickup stays, and nobody loses the map |
| **Monsters notice you from 512 map units** (768 for the Cyberdemon and Spider Mastermind; the engine's own value is 1200) | Monsters always face you on this engine, so in Doom II's open maps the whole level opened fire at once | Fights happen one group at a time, at a distance where you can see who is shooting |
| **Hits on the player do half damage** (damaging floors do not change) | Low frame rate and D-pad aiming make dodging much harder than on PC | Tough but fair |
| **The Chaingunner fires shorter, weaker bursts** | At PC strength it could kill in one burst | A threat, not an ambush lottery |
| **Rockets fired on a rising lift fly normally** | The rising floor used to catch the rocket, and it burst in your face | You can shoot while you ride |
| **Falling accelerates the way it does on PC** | The original engine drops you at full speed at once | Running off a ledge takes you some distance again |
| **PC-style Icon of Sin**: ride the pillar and put rockets into the brain. Only a rocket that hits the brain itself counts; from the top they fly over it, and blasts don't reach it. The window is about twice as long as on PC | The PlayStation version of the fight was hard to read | The finale people expect: time the shot during the ride |

## Presentation

| Change | Why | What it does for the game |
|---|---|---|
| **Pictures on floors and ceilings** | The Reality Engine draws them in plain colours. Every floor now shows the closest of 8 pictures, in its own colours | Metal, wood, stone and grass underfoot, as in Doom II. It costs about 3 % of the speed, and *Floors* in the pause menu switches it off |
| **Water, blood, slime and lava flow** | The same pictures, moved a little with every frame | You can tell a pool from a floor at a glance |
| **No thin line above the sky** | The sky's top row was a filler colour that the converter needs while packing | The sky reaches the edge of the screen, as in Doom II |
| **No stray line on top of walls** | Rounding could leave one screen row, which got the picture's bottom row | Clean seams, most of all across the Icon's face |
| **Doom II title, intermission, level names and status bar icons** | SNES Doom shows Doom's | Each cartridge names its episode on the title screen |
| **Our own splash screen** ("Ported to SNES by Channel 3 Labs", with credits) in place of the Williams logo | Williams published SNES Doom in 1995 and has no part in this port | You see who made what, in the space the logo took |
| **The red text at the start is about Doom II**, and says that this is an unofficial port | It was SNES Doom's, and named its publisher and a Nintendo licence | It says what this is |
| **Cleaner menu letters**, touched up by hand | The words SNES Doom never had are put together from its own letters, and some brought a bit of their neighbour along | No stray dots in *Cheats*, *Floors* and the cheat menu |
| **Story text screens** after MAP06, MAP11, MAP20 and MAP30, with *D_READ_M* | Doom II's story lives there | Every cartridge ends with a proper ending |
| **Cast call** after the last story screen of Episode 3 | It is Doom II's curtain call | Every monster, animated and shootable |
| **Doom II's soundtrack and sounds** converted for the SNES sound driver | — | The right music on the right map |
| **An organ of its own for Running from Evil** | The song needs a rock organ, and SNES Doom has none; the closest instrument whistled | A full, low organ behind the guitars |
| **Cheat menu** in the pause menu: God Mode, health, all weapons, all keys, level select | It began as a testing tool | Try any level, or get past a hard one. SNES Doom has no saves or passwords, so level select is also the way back in |
| **Every difficulty plays the whole cartridge** | SNES Doom ends early on the easy ones | Nobody is locked out of levels |

## Under the hood

| Change | Why | What it does |
|---|---|---|
| **Its own wall texture table for each level** | A wall stores its texture in one byte: 128 textures for the whole game | 128 textures for *each level*, and switches that visibly flip |
| **Lookalike texture columns are stored once** | Episode 1 with all its textures was over 2 MB | Room for MAP09 without dropping a single texture |
| **New actions**: crusher switches, light switches, the Icon's lift | The engine never needed them | MAP04, MAP06, MAP28 and MAP30 work as designed |
| **The table of sight lines is worked out while playing** | It took 8 KB, and it is only sines and cosines put together | The room for the floor and ceiling pictures, without losing a wall or a level |
| **Circle strafing**: turn and strafe at the same time | The engine kept the turning and the strafing speed in the same place, so strafing stopped you from turning | Hold a strafe button and the opposite direction to circle around a monster while you keep it in your sights. Walking, turning and strafing on their own feel the same as before |
| **A monster that loses its target in the middle of an attack no longer stops the game** | The engine keeps a list of attacks to carry out. When an explosion took the target away in the same frame, it skipped half an entry and read the rest wrongly. Arch-viles and rockets on MAP30 could set it off | No more stretched picture and freeze in the Icon of Sin fight |
| **Walls no longer vanish when you stand exactly on the edge of a map section** | The engine counted the edge as outside. MAP29B's first teleporter puts you right on one | The start room of The Living End's second half looks solid |
| **The Inmost Dens (MAP14) is cut in a better place** | The skull bars are lowered by a switch behind the red door. The first cut put the bars and the switch into different halves | Both halves can be finished |
| **The Inmost Dens, part 1: open stairs and a clear exit** | Two torches had ended up so close together on the temple's front steps that nobody could pass. The exit looked like any other corner | The torches stand at the sides. The exit has a red pad and an EXIT sign |
| **MAP19: one torch less in each row across the lake** | Decorations are half as wide again as in Doom II, so the rows closed the way | There is a gap to walk through |
| **Used-up doors and switches no longer block the ones behind them** | The engine always takes the first usable wall in reach, even a spent one. In MAP27 the opened blue door hid the skull switch behind it | The red key in MAP27 can be reached, as on PC |
| **The engine's lists of visible walls and floors have an end** | It never checked them. MAP29B and MAP19B show more walls than fit, and from some places the game froze. From a few exact angles MAP29B had too many floors as well | No more freezes. When a list is full, only the farthest piece is left out |
| **The list of visible map sections is filled from the player outwards** | It was filled from the far end. When it was full, the nearest sections were missing: in the south building of MAP14 the whole room vanished when you looked north | Only the farthest sections can be missing |
| **Walls that almost touch are drawn in the right order** | Where two walls run a few units apart, the hidden one could be drawn first and leave a hole. In MAP29B it looked like a pillar that isn't there | The phantom pillar is gone |
| **Touched-up art survives a rebuild** | Walls and sprites are converted again on every build | Edited pictures in `art_edits/` are used instead of the converted ones |
| **Lifts come back to where they were used** | The engine always returned them to their height at the start of the level. Where a switch raises the lift first (MAP23, MAP28, MAP29B), it went down once and stayed there, which could trap the player | Those lifts work every time, as on PC |
| **Barons of Hell fall down for good** | The engine's death table starts one picture too early, so SNES Doom never shows the corpse: the Baron freezes half-collapsed | The corpse is shown, as the source's own comments intend |
| **Lost Souls explode when they die** | SNES Doom plays the sound named after the Lost Soul's death, but that recording is the player's own "oof" | The fireball explosion, as in PC Doom |
| **Leftovers removed**: sprites a cartridge never places, the chainsaw's idle sound, the episode menu | Each cartridge is one episode, and the chainsaw is gone | About 10 KB per cartridge, which pays for the BFG's sound and the death cries |
| **Tighter packing of the title, menu and status bar pictures** (Episode 3) | It is the fullest cartridge | About 650 bytes, with pixel-identical pictures |
| **Tighter packing of the songs** and two of Doom's sounds that never played replaced | The cartridges are full | About 2 KB per cartridge, which pays for the new voices |
| **MKWALL in Python** (the wall and sprite packer) | The original takes hours in an emulated Amiga | Seconds, with byte-identical output |
| **Automatic checks**: object limits, exits that can be reached, and a comparison of every converted level with its source | The original converter fails silently and leaves an old level in place | A broken level stops the build instead of reaching a player |
