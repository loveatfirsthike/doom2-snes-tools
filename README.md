# Doom II for the SNES: build tools

Tools that turn **your own copy of Doom II** into three Super Nintendo cartridges for the Super FX 2 chip:

- **Episode 1: Star Base** — MAP01 to MAP11
- **Episode 2: The City** — MAP12 to MAP20
- **Episode 3: Return to Hell** — MAP21 to MAP30, the Icon of Sin and the cast call

They run on Randy Linden's *Reality Engine* from [DOOM-FX](https://github.com/RandalLinden/DOOM-FX), the engine
behind SNES Doom (1995), with Doom II's monsters, Super Shotgun, music and story screens added, and pictures on the floors
and ceilings.

> **No game is included, and none will be.** There is no ROM, WAD, or any map, picture, sound or story text of a game in
> this repository, and please don't ask for them in the issues. You need your own legally obtained files.

> ### Just want to play? Use the Builder
> **There is a new, much easier way.** Download **Doom-II-SNES-Builder.zip** from the
> [Releases](https://github.com/loveatfirsthike/doom2-snes-tools/releases), unpack it, drop your own files on its
> window and press **Build**. No Amiga, no Kickstart or Workbench, nothing to install, and about two minutes per episode.
> The rest of this page is for people who want to change the project or build on it.

- [CHANGES.md](CHANGES.md): everything changed for the SNES, and why
- [COMPROMISES.md](COMPROMISES.md): what had to give, and why
- [CREDITS.md](CREDITS.md): the many people this stands on

## What you need

Windows 10 or 11, about 2 GB of free disk space, and:

| What | Where it goes in this folder |
|---|---|
| **Doom II**: the original PC `DOOM2.WAD`, version 1.9 (14,943,400 bytes, MD5 `30e3c2d0350b67bfbf47271970b74b2f`). Other editions are untested | `Doom II/DOOM2.WAD` |
| **[PSX Doom CE](https://www.moddb.com/mods/doom-ce/downloads/psx-doom-ce-400-full-download) 4.0.0, full version** ([direct download](https://www.moddb.com/downloads/start/316378)) (Episodes 2 and 3, and the story texts of all three) | unpacked in `Doom II/PSXDOOM.CE-4.0.0/`. Used: `PSXDOOM.CE.zip`, `PSXDOOM.CE.Maps.LostLevels.zip`, `game_support.pk3` |
| **[SunlitSpace542's DOOM-FX fork](https://github.com/Sunlitspace542/DOOM-FX)**, commit `bc5ff3e` ([zip](https://github.com/Sunlitspace542/DOOM-FX/archive/bc5ff3e33838e7c39fb16ca82fdac4c8a8620f58.zip)) | `DOOM-FX-master/DOOM-FX-master_community_fork/` (so that `HD/`, `HD2/`, `HD3/` and `ACCESS/` are directly inside) |
| **[WinUAE](https://www.winuae.net/) 6.1.0**, 64-bit zip version | `WinUAE6100_x64/` |
| **Amiga Kickstart 3.1** (A4000) and the **Workbench 3.1** disks: Workbench, Extras, Fonts, Locale, Storage. Still copyrighted | anywhere |
| **Python 3.11 or newer**, with `py -m pip install numpy scipy pillow networkx` | |
| **[Git for Windows](https://git-scm.com/)**, for `sh` | |
| [Mesen](https://www.mesen.ca/) or another accurate emulator, to play. It also works on a real SNES with an FX Pak Pro, as a member of the community has confirmed | |

DOOM-FX only builds with its original Amiga tools. You never have to touch the Amiga: the scripts start it, run it
minimised and close it again.

## Building without the Amiga

`tools/amirun/amirun.c` runs DOOM-FX's original Amiga tools directly on Windows: a small 68000 processor and the few
AmigaDOS calls they need. WinUAE, Kickstart, Workbench and Git are not needed for this route, only a C compiler once
([MSYS2](https://www.msys2.org/) MinGW-w64):

```sh
gcc -O2 -static -o tools/amirun/amirun.exe tools/amirun/amirun.c -lm
py tools/doom2/build.py 1
```

(`2` and `3` for the other episodes; `--fresh` starts from an untouched copy of the fork.) `py tools/builder/package.py`
makes the Builder's zip. With `--plain-floors` the floors and ceilings keep one plain colour, and the ROMs are byte for byte the
same as with the route below.

## Building with the emulated Amiga

The original route, with partial builds for quick changes. It doesn't have the pictures on floors and ceilings yet. Run
everything in *Git Bash*, from this folder.

**1. Set up the Amiga** (once; the names are examples, `.adf` or `.zip`):

```sh
py -I tools/amiga/amiga_setup.py --kick kick31.rom --workbench workbench.adf --extras extras.adf \
    --fonts fonts.adf --locale locale.adf --storage storage.adf
```

**2. Build a cartridge:**

```sh
sh tools/doom2/build_cart.sh 1
sh tools/doom2/build_cart.sh 2
sh tools/doom2/build_cart.sh 3
```

Each takes about 15 to 20 minutes. The ROMs appear as `build/doom2/DOOM2_E1.sfc`, `DOOM2_E2.sfc` and
`DOOM2_E3.sfc`. Build one at a time: they share the emulated Amiga.

**After changing something**, a partial build is faster:

| Command | Rebuilds |
|---|---|
| `build_cart.sh 1 code` | engine patches (`doom2_engine.py`, `doom2_monsters.py`) |
| `build_cart.sh 1 levels` | levels (`doom2_levels.py`, `doom2_light.py`) |
| `build_cart.sh 1 update` | engine, cheat menu and levels |
| `build_cart.sh 1 audio` | engine, music and sounds |
| `build_cart.sh 1 sprites` | engine and sprites |
| `build_cart.sh 1 refresh` | everything but the walls and the title/score art: engine, cheat menu, levels, music, sounds and sprites |

Set `D2_ROM=build/doom2/test.sfc` in front to leave the previous ROM alone.

### If it stops

- `RIPDOOM did not finish` or `level check` complaints: the level converter refused a map. The reason is in
  `amiga/Setup/job.log`, usually too many objects.
- `Can't FIT`: the cartridge is over 2 MB.
- `link failed`: look for the first `Error` in `amiga/Setup/job.log`.

## Playing

| | |
|---|---|
| Difficulty, status bar, controls | as in SNES Doom |
| Floors and ceilings | pause, then **Floors: On/Off**: pictures or plain colours |
| Cheats | pause, then **Cheats**: God Mode, health, weapons, keys, level select |

There are no saves: use the level select to carry on where you left off.

## How it works

`tools/doom2/build_cart.sh` runs the steps in order: PlayStation maps to PC format and splitting
(`doom2_psx.py`), score screen, engine patches, menus, title, music, sounds, textures and sprites, levels, then
the Amiga tools and the linker. `tools/doom2/build.py` does the same without the Amiga, and adds the floors and ceilings
(`doom2_floors.py`). Each script starts with a description. `tools/doom2/doom2_monsters.py` holds the monster
table and engine limits, and `MAP_FIXES` in `doom2_levels.py` the map edits.

`tools/heretic/` is the converter library, shared with
[Heretic SNES](https://github.com/loveatfirsthike/heretic-snes), the project these tools grew out of.

## License

The tools are released under the [GNU GPL v3](LICENSE), the license of DOOM-FX. Doom II's game data is not covered and
not included; it belongs to id Software. This is an unofficial, non-commercial fan project. **Please don't share the ROMs
you build**: they contain id Software's and other people's work.
