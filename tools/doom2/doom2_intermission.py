"""Doom II intermission.

  ART/ScoreE1   Doom II's INTERPIC instead of the Episode 1 map, through heretic_intermission.build_map
                (256x224, 6 x 15-colour palettes, one per 8x8 tile). Doom's stat labels and digits stay.
  score.a       (--patch-asm, idempotent) no map screen: after the stats, the next press leaves
                (no splats, no "you are here"); BG1 shown at full brightness (no half colour-add).
Then the Amiga job jobs/doom2_score.job (xg + xc + smake).

usage: py -I tools/doom2/doom2_intermission.py "Doom II/DOOM2.WAD" --fx doom2-fx [--patch-asm]
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'heretic'))
import heretic_intermission as HI  # noqa: E402

PATCHES = [
    ("SCR4000\n\tmode\t'A!'\n", "SCR4000\n\tmode\t'A!'\n\tjmp\tSCR6000\t\t\t\t; Doom II: no map screen\n"),
    ("\tlda\t#%01000001\t\t\t; Add 1/2 Enable BG1\n", "\tlda\t#%00000000\t\t\t; Doom II: INTERPIC at full brightness\n"),
]


class Interpic:
    def __init__(self, wad):
        self.g = HI.Gfx(wad)

    def patch(self, name):
        return self.g.patch('INTERPIC')


def patch_score(src_dir):
    path = os.path.join(src_dir, 'score.a')
    t = open(path, 'rb').read().decode('latin-1')
    n = 0
    for old, new in PATCHES:
        if new in t or old.startswith('SCR4000') and 'SCR4000\n;>>> Doom II story' in t:   # story screens (doom2_engine)
            continue
        assert t.count(old) == 1, old
        t = t.replace(old, new)
        n += 1
    open(path, 'wb').write(t.encode('latin-1'))
    print('score.a:', n, 'patches applied' if n else 'already patched')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('wad')
    ap.add_argument('--fx', required=True)
    ap.add_argument('--patch-asm', action='store_true')
    ap.add_argument('--preview', default='build/doom2/score_preview.png')
    a = ap.parse_args()
    art = os.path.join(a.fx, 'HD2', 'REALITY2', 'ART')
    canvas, cmap, prev = HI.build_map(Interpic(a.wad))
    HI.write_iff(os.path.join(art, 'ScoreE1'), 320, 240, canvas, cmap)
    os.makedirs(os.path.dirname(a.preview), exist_ok=True)
    Image.fromarray(np.asarray(prev, np.uint8)).save(a.preview)
    print('ScoreE1 <- INTERPIC | preview', a.preview)
    if a.patch_asm:
        patch_score(os.path.join(a.fx, 'HD', 'source'))


if __name__ == '__main__':
    main()
