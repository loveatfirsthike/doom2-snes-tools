DOOM II SNES BUILDER
====================

Makes three Super Nintendo ROMs from your own copy of Doom II:

  Episode 1: Star Base          MAP01 to MAP11
  Episode 2: The City           MAP12 to MAP20
  Episode 3: Return to Hell     MAP21 to MAP30

No game is included. You need Windows 10 or 11 (64-bit), and:

  1. DOOM2.WAD, version 1.9 (14,943,400 bytes), from the original PC game.
  2. PSX Doom CE 4.0.0, the full version: press "Get from ModDB" in the builder. The
     download starts in your browser, and the builder adds the file by itself. The direct link:
     https://www.moddb.com/downloads/start/316378
     Episodes 2 and 3 use its PlayStation-style maps. Episode 1 works without it, but its story
     screens stay blank.
  3. The DOOM-FX engine: press Download in the builder.


HOW TO USE IT
-------------

  1. Unpack the whole zip into a folder of its own, for example C:\Doom2SNES.
  2. Start "Doom II SNES Builder".
  3. Drop DOOM2.WAD and the PSX Doom CE folder (or its zip) on the window, and press Download.
     With "Choose files", pick PSXDOOM.CE.zip: the builder finds the others next to it.
  4. Tick the episodes and press Build. Each takes a few minutes.

"Floors: On/Off" in the pause menu switches the pictures on floors and ceilings off.

The ROMs appear in the ROMs folder. Play them in an accurate emulator such as Mesen, or on a
flash cartridge that supports the Super FX 2 chip.

Windows may warn that the program is from an unknown publisher: it isn't signed, because a
signature costs money. The source code of everything is in the "files" folder and on
https://github.com/loveatfirsthike/doom2-snes-tools


IF SOMETHING GOES WRONG
-----------------------

  - "Not the 1.9 version": you have another edition, such as the 2024 re-release. Look for the
    original DOOM2.WAD with 14,943,400 bytes.
  - A build stops: the message names the log files. Please add them to an issue on GitHub, but
    never add a WAD or a ROM.
  - To start over, delete the "Doom II", "build" and "DOOM-FX-master" folders in "files".


Please don't share the ROMs you build: they contain id Software's and other people's work.
Free, unofficial and not for sale. License: GNU GPL v3 (see the Licenses folder).
