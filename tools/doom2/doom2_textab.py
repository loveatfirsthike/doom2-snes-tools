"""Per-level wall tables. Run after mkwall.py.

A wall face stores its texture as one byte = wall# * 2, so one level can address 128 walls. doom2_art.py
numbers each slot's walls locally (TL_<slot> for RIPDOOM) and writes texlevels.json; this script reads
the global RLDATA:WALLS/WALLS.TBL (word offsets into WALLS.DAT per global wall#; useTEXTURES is off, so
the face byte indexes RLWallsTable directly) and writes, for slots 0..last used:

  TEXLEV.TBL    256 bytes per slot: local wall j -> WALLS.TBL[global(j)]  (RLWallsTable + s*256)
  TEXLEV2.TBL   256 bytes per slot: switch translation, byte 2j = 2 * local partner (identity otherwise);
                rllevels.a copies the slot's block to _RLTextureXLatTable at level load
  TEXXLAT0.TBL  256-byte identity table (the RAM table's initial copy)

usage: py -I tools/doom2/doom2_textab.py --fx doom2-fx
"""
import argparse
import json
import os
import struct

SLOTS = [f'E{e}M{m}' for e in (1, 2, 3) for m in range(1, 10)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fx', required=True)
    fx = ap.parse_args().fx
    walls_dir = os.path.join(fx, 'HD2', 'REALITY2', 'DATA', 'WALLS')
    levels = json.load(open(os.path.join(fx, 'HD3', 'REALITY', 'binaries', 'texlevels.json')))
    raw = open(os.path.join(walls_dir, 'WALLS.TBL'), 'rb').read()
    tbl = struct.unpack(f'<{len(raw) // 2}H', raw)
    ident = bytes(b for j in range(128) for b in (2 * j, 0))
    first = levels[SLOTS[0]]
    tex, xl = bytearray(), bytearray()
    last = max(SLOTS.index(s) for s in levels)
    for s in SLOTS[:last + 1]:
        lv = levels.get(s, first)                  # disabled slots never load: copy slot 0
        assert len(lv['walls']) <= 128, s
        words = [tbl[g] for g in lv['walls']] + [tbl[2]] * (128 - len(lv['walls']))
        tex += struct.pack('<128H', *words)
        x = bytearray(ident)
        for j, p in lv['xlat'].items():
            x[2 * int(j)] = 2 * p
        xl += x
    open(os.path.join(walls_dir, 'TEXLEV.TBL'), 'wb').write(tex)
    open(os.path.join(walls_dir, 'TEXLEV2.TBL'), 'wb').write(xl)
    open(os.path.join(walls_dir, 'TEXXLAT0.TBL'), 'wb').write(ident)
    print(f'texture tables: {len(levels)} levels, max {max(len(v["walls"]) for v in levels.values())} '
          f'walls/level, {sum(len(v["xlat"]) for v in levels.values())} switch entries; '
          f'global WALLS.TBL {len(tbl)} walls, {last + 1} slot tables')


if __name__ == '__main__':
    main()
