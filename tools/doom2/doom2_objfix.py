"""Fix RIPDOOM's OBJECTS output for the Doom II engine's extra object types.

RIPDOOM can't be reassembled with SAS/C 6.50 (the untouched source fails too), so it keeps its own
type table. Per level:
  - every type >= 15 moves up by SHIFT (the engine inserted otChainGunner and the doom2_monsters types
    after the Spider),
  - doom2_levels.py's finished records for the new monsters (build/doom2/extra_e<N>/<slot>.bin) go into
    the enemy block, after the last enemy record.
  - --placeholder (fallback only): Computer Map records (reduced type 47) become Chaingunners, for
    when doom2_levels.py hands new monsters to RIPDOOM as Computer Maps.
Records: attr byte, type byte, X, Y (+ angle word for types < 6); no terminator in the file (the
engine source adds dc.w 0). Idempotent via a marker file.

usage: py tools/doom2/doom2_objfix.py --fx doom2-fx --shift-only <retail slots>
"""
import argparse
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doom2_monsters as dm  # noqa: E402

PLACEHOLDER = 47          # RIPDOOM reduced type of ComputerMap
CHAINGUNNER = 15          # engine otChainGunner
FIRST_SHIFTED = 15        # engine types >= this moved up by SHIFT (the new monster types follow the Spider)
SHIFT = dm.N_NEW_TYPES
LAST_ENEMY = dm.LAST_ENEMY_TYPE   # otSoldier (6) .. the last new monster after the shift
ENEMY_ATTR = 0xE8
MAX_MOBJ = 100            # rle.i MaxRLMObjects (per skill, player included)
EXTRA_DIR = os.path.join('build', 'doom2', f'extra_e{dm.EPISODE}')   # one per episode: they may be built at the same time


def fix(path, extra=b'', placeholder=False):
    marker = path + '.doom2fix'
    d = open(path, 'rb').read()
    if os.path.exists(marker) and open(marker, 'rb').read() == d:
        return None                                    # already fixed (file unchanged since)
    recs, p = [], 0
    while p + 6 <= len(d):                             # no terminator: records fill the file
        n = 8 if d[p + 1] < 6 else 6
        recs.append(bytearray(d[p:p + n]))
        p += n
    assert p == len(d), (path, p, len(d))
    for r in recs:
        if placeholder and r[1] == PLACEHOLDER:
            r[1], r[0] = CHAINGUNNER, (r[0] & 0x17) | ENEMY_ATTR
        elif r[1] >= FIRST_SHIFTED:
            r[1] += SHIFT
    new = [bytearray(extra[j:j + 6]) for j in range(0, len(extra), 6)]
    last = max((k for k, r in enumerate(recs) if 6 <= r[1] <= LAST_ENEMY), default=len(recs) - 1)
    order = recs[:last + 1] + new + recs[last + 1:]
    out = b''.join(bytes(r) for r in order)
    open(path, 'wb').write(out)
    open(marker, 'wb').write(out)
    mob = {bit: sum(1 for r in order if r[0] & 0x40 and r[0] & bit and not r[0] & 0x10) for bit in (1, 2, 4)}
    return len(new), len(order), mob


def tree_sectors(fx):
    t = open(os.path.join(fx, 'HD', 'source', 'rle.i'), 'rb').read().decode('latin-1')
    return int(re.search(r'^MaxRLSectors\t+equ\t(\d+)', t, re.M).group(1))


def fix_vertexes(path, size, shift):
    """RIPDOOM's vertex RAM pointers (words at +0/+2 of each LINES/SEGS record) += shift."""
    marker = path + '.doom2fix'
    d = bytearray(open(path, 'rb').read())
    if os.path.exists(marker) and open(marker, 'rb').read() == bytes(d):
        return False
    assert len(d) % size == 0, (path, len(d), size)
    for j in range(0, len(d), size):
        for o in (0, 2):
            struct.pack_into('<H', d, j + o, struct.unpack_from('<H', d, j + o)[0] + shift)
    open(path, 'wb').write(d)
    open(marker, 'wb').write(d)
    return True


def add_switches(path, recs):
    """Switch lines RIPDOOM can't convert (doom2_levels.SWITCHES): type, tag and rllfUsable into LINES."""
    d = bytearray(open(path, 'rb').read())
    for i, typ, tag in struct.iter_unpack('<HBB', recs):
        # 62 -> 66: the Icon's pillar keeps its lift data but gets its own use code (doom2_icon)
        assert 12 * i + 12 <= len(d) and d[12 * i + 10] in (0, typ, 62) and d[12 * i + 11] == tag, (path, i, typ, tag)
        d[12 * i + 5] |= 0x08
        d[12 * i + 10] = typ
    for p in (path, path + '.doom2fix'):         # the marker too: the vertex shift is already in
        if os.path.exists(p):
            open(p, 'wb').write(d)
    return len(recs) // 4


def set_floors(path, recs):
    """Start floors (tag, height) into SECTORS: 10-byte records, floor at 3, tag at 9."""
    d = bytearray(open(path, 'rb').read())
    for tag, h in struct.iter_unpack('<Bh', recs):
        hit = [k for k in range(0, len(d) - 9, 10) if d[k + 9] == tag]
        assert len(hit) == 1, (path, tag, hit)
        struct.pack_into('<h', d, hit[0] + 3, h)
    open(path, 'wb').write(d)


def check_monsters(lev, slots):
    """The finished levels must hold exactly the new monsters of this episode's own maps (type and place)."""
    if os.environ.get('D2_TEST_SPAWN'):
        return
    d = open(dm.WAD, 'rb').read()
    n, o = struct.unpack_from('<ii', d, 4)
    lumps = [struct.unpack_from('<ii8s', d, o + 16 * k) for k in range(n)]
    names = [l[2].rstrip(b'\0').decode('latin-1') for l in lumps]
    for s, m in zip(slots, dm.MAP_NAMES):
        at, size, _ = lumps[names.index('THINGS', names.index(m))]
        want = sorted((dm.NEW_MONSTER_THINGS[t], x, y) for x, y, _, t, fl in struct.iter_unpack('<hhhHH', d[at:at + size])
                      if t in dm.NEW_MONSTER_THINGS and fl & 7)
        ob, p, have = open(os.path.join(lev, s, 'OBJECTS'), 'rb').read(), 0, []
        while p + 6 <= len(ob):
            if CHAINGUNNER <= ob[p + 1] <= LAST_ENEMY:
                have.append((ob[p + 1], *struct.unpack_from('<hh', ob, p + 2)))
            p += 8 if ob[p + 1] < 6 else 6
        if sorted(have) != want:
            sys.exit(f'{s} ({m}): {len(have)} new monsters in the level, {len(want)} in the map, or not the same ones')
    print('new monsters checked against the maps:', len(slots), 'levels')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fx', required=True)
    ap.add_argument('--slots', nargs='+', default=dm.MAP_SLOTS)
    ap.add_argument('--shift-only', nargs='*', default=[], help='retail slots: renumber only')
    ap.add_argument('--placeholder', action='store_true', help='fallback: Computer Maps -> Chaingunners')
    a = ap.parse_args()
    lev = os.path.join(a.fx, 'HD2', 'REALITY2', 'LEVELS')
    for s in a.shift_only:
        r = fix(os.path.join(lev, s, 'OBJECTS'))
        print(s, 'already fixed' if r is None else f'renumbered {r[1]} objects')
    if tree_sectors(a.fx) == dm.LIMIT_SECTORS and dm.VERTEX_SHIFT:   # the engine's bigger tables are in
        for s in a.slots:
            done = [fix_vertexes(os.path.join(lev, s, f), n, dm.VERTEX_SHIFT) for f, n in (('LINES', 12), ('SEGS', 11))]
            print(s, f'vertex pointers +{dm.VERTEX_SHIFT}' if any(done) else 'vertex pointers already moved')
    for s in a.slots:
        lp = os.path.join(EXTRA_DIR, s + '.lin')
        if os.path.exists(lp) and os.path.getsize(lp):
            print(s, add_switches(os.path.join(lev, s, 'LINES'), open(lp, 'rb').read()), 'switches added')
    for s in a.slots:
        fp = os.path.join(EXTRA_DIR, s + '.flr')
        if os.path.exists(fp) and os.path.getsize(fp):
            set_floors(os.path.join(lev, s, 'SECTORS'), open(fp, 'rb').read())
            print(s, 'start floors set')
    for s in a.slots:
        ep = os.path.join(EXTRA_DIR, s + '.bin')
        extra = open(ep, 'rb').read()
        r = fix(os.path.join(lev, s, 'OBJECTS'), extra, a.placeholder)
        if r is None:
            print(s, 'already fixed')
            continue
        warn = [f'skill bit {b}: {n} movable > {MAX_MOBJ}' for b, n in r[2].items() if n > MAX_MOBJ]
        print(s, f'{r[0]} new monsters added, {r[1]} objects; movable per skill {list(r[2].values())}',
              'WARNING ' + '; '.join(warn) if warn else '')

    if a.slots == dm.MAP_SLOTS:
        check_monsters(lev, a.slots)


if __name__ == '__main__':
    main()
