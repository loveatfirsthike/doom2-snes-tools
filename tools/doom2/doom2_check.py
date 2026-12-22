#!/usr/bin/env python3
"""Is every slot of a cartridge really the map it should be? Compares RIPDOOM's output with the level data it
was given. When RIPDOOM refuses a map (too many objects) it writes nothing and the slot silently keeps what
was there before: Episode 3's MAP23 was Episode 1's MAP03 that way. build_cart.sh stops on a mismatch.

  D2_EPISODE=3 py -I tools/doom2/doom2_check.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doom2_monsters as dm  # noqa: E402


def size(fx, slot, lump, rec):
    return os.path.getsize(os.path.join(fx, 'HD2', 'REALITY2', 'LEVELS', slot, lump)) / rec


def main():
    fx, bad = dm.FX, 0
    for slot, m in zip([f'E{e}M{k}' for e in (1, 2, 3) for k in range(1, 10)], dm.MAP_NAMES):
        src = os.path.join(fx, 'HD2', 'DOOM', '1.666', 'WAD.DATA', 'LEVELS', slot)
        sec, lin = open(os.path.join(src, 'SECTORS'), 'rb').read(), os.path.join(src, 'LINEDEFS')
        want = (len(sec) // 26, os.path.getsize(lin) // 14)
        got = (size(fx, slot, 'SECTORS', 10), size(fx, slot, 'LINES', 12))
        old = os.path.getmtime(os.path.join(fx, 'HD2', 'REALITY2', 'LEVELS', slot, 'SECTORS')) < os.path.getmtime(lin)
        if want != got or old:
            bad += 1
            print(f'== {m} ({slot}): sectors/lines {want} expected, slot has {got}{", older than its map" if old else ""}')
    print(f'level check: {len(dm.MAP_NAMES) - bad} of {len(dm.MAP_NAMES)} slots hold the right map')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
