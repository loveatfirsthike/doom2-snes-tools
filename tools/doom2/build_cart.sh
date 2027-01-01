#!/bin/sh
# Build one Doom II cartridge from scratch (host steps + two Amiga jobs). Run from the project root:
#   sh tools/doom2/build_cart.sh 1      Episode 1: Star Base     (PC maps)            -> build/doom2/DOOM2_E1.sfc
#   sh tools/doom2/build_cart.sh 2      Episode 2: The City      (PSX CE maps)        -> build/doom2/DOOM2_E2.sfc
#   sh tools/doom2/build_cart.sh 3      Episode 3: Return to Hell (PSX CE + Lost Levels)
# Levels only (after changing doom2_levels.py / doom2_psx.py): sh tools/doom2/build_cart.sh 2 levels
# Engine patches only (after changing doom2_engine.py):         sh tools/doom2/build_cart.sh 2 code
# Engine and music/sound (doom2_music.py, doom2_sfx.py):       sh tools/doom2/build_cart.sh 2 audio
# Engine patches and sprites (doom2_monsters.py, doom2_art.py): sh tools/doom2/build_cart.sh 2 sprites
# Engine, cheat menu and levels together, one relink:           sh tools/doom2/build_cart.sh 2 update
# The same plus music, sounds and sprites (all but the walls and the title/score art):             sh tools/doom2/build_cart.sh 2 refresh
set -e
export D2_EPISODE=${1:-1}
MODE=${2:-all}
FORK=DOOM-FX-master/DOOM-FX-master_community_fork
STAMP=build/doom2/.build_cart_stamp
mkdir -p build/doom2 && touch "$STAMP"
if [ "$D2_EPISODE" != 1 ] && [ "$MODE" = all ]; then
    py -I tools/doom2/doom2_psx.py build --episode "$D2_EPISODE"
fi
eval "$(py -I tools/doom2/doom2_cart.py env)"
ROM=${D2_ROM:-$ROM}       # D2_ROM=other.sfc: leave the current ROM alone
echo "== cartridge $D2_EPISODE: tree $FX, wad $WAD, slots $SLOTS"
py -I tools/doom2/doom2_cart.py tree
py -I tools/doom2/doom2_cart.py jobs
# RIPDOOM can hang (the job then times out) and leave the previous levels behind: stop the build
ripped() { grep -q "^@@RIP-DONE" amiga/Setup/job.log || { echo "== RIPDOOM did not finish (see amiga/Setup/job.log)"; false; };
    # ... or refuse one map, which keeps the slot's previous level: the slots must match their maps
    py -I tools/doom2/doom2_check.py; }
fail() { grep -E "Can't FIT|UnDefined|Link Error|Assembly Error|Register out of Range" amiga/Setup/job.log && exit 1; true; }
if [ "$MODE" = code ]; then
    # engine patches only (doom2_engine.py), then relink
    py -I tools/doom2/doom2_engine.py --fx "$FX"
    py -I tools/doom2/doom2_cast.py --fx "$FX"
    py tools/amiga/uae.py run tools/amiga/jobs/relink.job --tree "$FX" --timeout 3600 | tail -2
    fail
elif [ "$MODE" = sprites ]; then
    py -I tools/doom2/doom2_engine.py --fx "$FX"
    py -I tools/doom2/doom2_cast.py --fx "$FX"
    py -I tools/doom2/doom2_art.py "$WAD" --fx "$FX" --fork "$FORK" --images-only
    py -I tools/doom2/mkwall.py --fx "$FX" both --edits "art_edits/D$D2_EPISODE"
    py -I tools/doom2/doom2_tight.py --fx "$FX"
    py -I tools/doom2/doom2_splash.py --fx "$FX"
    touch "$FX/HD/source/rlwalls.a" "$FX/HD/source/rlimages.a" "$FX/HD/source/"rlwallimgdef*.a
    py tools/amiga/uae.py run tools/amiga/jobs/relink.job --tree "$FX" --timeout 3600 | tail -2
    fail
elif [ "$MODE" = audio ]; then
    py -I tools/doom2/doom2_engine.py --fx "$FX"
    py -I tools/doom2/doom2_cast.py --fx "$FX"
    py -I tools/doom2/doom2_music.py "$WAD" --out "build/doom2/music_e$D2_EPISODE" --install "$FX" | tail -3
    py -I tools/doom2/doom2_sfx.py "$WAD" --install "$FX" | tail -1
    touch "$FX/HD/source/musicdrv.a" "$FX/HD/source/MUSICDAT.A" "$FX/HD/source/rlsound.a"
    py tools/amiga/uae.py run tools/doom2/jobs/doom2_audio.job --tree "$FX" --timeout 3600 | tail -2
    fail
elif [ "$MODE" = levels ] || [ "$MODE" = update ] || [ "$MODE" = refresh ]; then
    JOB=$MODE; LINK=tools/amiga/jobs/relink.job
    if [ "$MODE" != levels ]; then
        py -I tools/doom2/doom2_engine.py --fx "$FX"
        py -I tools/doom2/doom2_cheats.py --fx "$FX" --patch-asm
        py -I tools/doom2/doom2_cast.py --fx "$FX"
    fi
    if [ "$MODE" = refresh ]; then
        JOB=update; LINK=tools/doom2/jobs/doom2_audio.job
        py -I tools/doom2/doom2_music.py "$WAD" --out "build/doom2/music_e$D2_EPISODE" --install "$FX" | tail -3
        py -I tools/doom2/doom2_sfx.py "$WAD" --install "$FX" | tail -1
        py -I tools/doom2/doom2_art.py "$WAD" --fx "$FX" --fork "$FORK" --images-only
        py -I tools/doom2/mkwall.py --fx "$FX" both --edits "art_edits/D$D2_EPISODE"
        touch "$FX/HD/source/musicdrv.a" "$FX/HD/source/MUSICDAT.A" "$FX/HD/source/rlsound.a" \
              "$FX/HD/source/rlwalls.a" "$FX/HD/source/rlimages.a" "$FX/HD/source/"rlwallimgdef*.a
    fi
    py -I tools/doom2/doom2_levels.py "$WAD" --fx "$FX"
    py tools/amiga/uae.py run "build/doom2/jobs/e${D2_EPISODE}_$JOB.job" --tree "$FX" --timeout 1800 | tail -2
    ripped || exit 1
    grep -E "OBJECTS \(|@@RC=[^0]" amiga/Setup/job.log || true
    py -I tools/doom2/doom2_objfix.py --fx "$FX"
    py -I tools/doom2/doom2_tight.py --fx "$FX"
    py -I tools/doom2/doom2_splash.py --fx "$FX"
    touch "$FX/HD/source/e1my.a" "$FX/HD/source/e2my.a" "$FX/HD/source/rllevels.a"
    py tools/amiga/uae.py run "$LINK" --tree "$FX" --timeout 3600 | tail -2
    fail
else
    # doom2_engine.py builds on the score screen's patches: doom2_intermission.py comes first
    py -I tools/doom2/doom2_intermission.py "$WAD" --fx "$FX" --patch-asm
    py -I tools/doom2/doom2_engine.py --fx "$FX"
    py -I tools/doom2/doom2_cheats.py --fx "$FX" --patch-asm
    py -I tools/doom2/doom2_title.py "$WAD" --fx "$FX" --fork "$FORK"
    py -I tools/doom2/doom2_music.py "$WAD" --out "build/doom2/music_e$D2_EPISODE" --install "$FX" | tail -3
    py -I tools/doom2/doom2_sfx.py "$WAD" --install "$FX" | tail -1
    py -I tools/doom2/doom2_art.py "$WAD" --fx "$FX" --fork "$FORK"
    py -I tools/doom2/doom2_ssg.py "$WAD" --fx "$FX" --fork "$FORK"
    py -I tools/doom2/doom2_cast.py --fx "$FX"
    py -I tools/doom2/doom2_levels.py "$WAD" --fx "$FX"
    py -I tools/doom2/mkwall.py --fx "$FX" both --edits "art_edits/D$D2_EPISODE"
    py tools/amiga/uae.py run "build/doom2/jobs/e${D2_EPISODE}_art.job" --tree "$FX" --timeout 3600 | tail -2
    ripped || exit 1
    grep -E "OBJECTS \(|@@RC=[^0]" amiga/Setup/job.log || true
    D2_FX="$FX" D2_SLOTS="$SLOTS" powershell -NoProfile -ExecutionPolicy Bypass -File tools/doom2/post_art.ps1
    py -I tools/doom2/doom2_tight.py --fx "$FX"
    py -I tools/doom2/doom2_splash.py --fx "$FX"
    touch "$FX/HD/source/score.a" "$FX/HD/source/e1my.a" "$FX/HD/source/e2my.a"
    py tools/amiga/uae.py run tools/doom2/jobs/doom2_build.job --tree "$FX" --timeout 5400 | tail -2
    fail
fi
# a failed link leaves the previous ROM in compbi: never ship that
[ "$FX/HD/compbi/RL5934.sfc" -nt "$STAMP" ] || { echo "== link failed: RL5934.sfc is older than this build"; exit 1; }
cp "$FX/HD/compbi/RL5934.sfc" "$ROM"
ls -la "$ROM"
