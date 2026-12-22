"""Doom II sound effects, via heretic_sfx.py.

The shotgun keeps Doom's own blast. The Super Shotgun (chainsaw slot) fires the chainsaw's 'sawful' effect,
which becomes a new streamed sample (spare wave 4): DSDSHTGN. heretic_sfx also turns the itemup chime
into a sample; here that sample is Doom II's own DSITEMUP.

usage: py -I tools/doom2/doom2_sfx.py "Doom II/DOOM2.WAD" --install doom2-fx
then the Amiga job tools/doom2/jobs/doom2_sfx.job (xc MUSIC_O, touch, smake rl).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'heretic'))
import heretic_sfx as hs  # noqa: E402

hs.WAVES = {}                        # every Doom wave stays (the shotgun included)
SAWFUL_EFF = 24                      # doommus.asm sawful_eff: the Super Shotgun's fire sound
hs.STREAMED = hs.STREAMED + [((SAWFUL_EFF,), 4, 'DSDSHTGN')]
_read = hs.read_wad


def read_wad(path):
    w = _read(path)
    w['ITEMUP'] = w['DSITEMUP']
    return w


hs.read_wad = read_wad
if '--out' not in sys.argv:
    sys.argv += ['--out', 'build/doom2/sfx']
hs.main()
