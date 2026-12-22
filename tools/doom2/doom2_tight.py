"""Pack the title, menu and status bar pictures tighter (rlpack.py): xc's greedy RL files (compression type 4) in
DATA/COMP are replaced by smaller ones that unpack to exactly the same bytes. Run after the Amiga art job
(xc writes these files) and before the link. Safe to repeat.

usage: py -I tools/doom2/doom2_tight.py --fx doom2-fx-e3
"""
import argparse
import glob
import os
import re
import struct
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'heretic'),
                os.path.dirname(os.path.abspath(__file__))]
import rlpack  # noqa: E402
import snes_music as sm  # noqa: E402

RL = 4                       # comp.a DeCompJumps: word type, word raw size, word packed size (itself included), stream


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fx', required=True)
    fx = ap.parse_args().fx
    src = {}                 # picture (lower case) -> sources that include it
    for f in glob.glob(os.path.join(fx, 'HD/source/*.a')):
        for n in re.findall(r'^\s+image\s+RLDATA:COMP/([^\s,]+)', open(f, encoding='latin-1').read(), re.M | re.I):
            src.setdefault(n.lower(), set()).add(f)
    raws, files = {}, {}
    for p in glob.glob(os.path.join(fx, 'HD2/REALITY2/DATA/COMP/*')):
        b = open(p, 'rb').read()
        if os.path.basename(p).lower() not in src or len(b) < 8:
            continue
        kind, size, packed = struct.unpack_from('<HHH', b)
        if kind == RL and packed == len(b) - 4:
            raws[p], files[p] = sm.unpack_rl(b[4:], size), b
    best, saved, touched = rlpack.pack_all(raws.values()), 0, set()
    for p, raw in raws.items():
        s = best[raw]
        new = struct.pack('<HHH', RL, len(raw), len(s) + 2) + s
        assert sm.unpack_rl(new[4:], len(raw)) == raw, p
        if len(new) < len(files[p]):
            open(p, 'wb').write(new)
            saved += len(files[p]) - len(new)
            touched |= src[os.path.basename(p).lower()]
    for f in touched:
        os.utime(f)
    print(f'pictures packed tighter: {len(raws)} checked, {saved} bytes saved')


if __name__ == '__main__':
    main()
