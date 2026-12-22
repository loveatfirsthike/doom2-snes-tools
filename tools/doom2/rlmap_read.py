"""Read Reality Engine (SNES Doom) map data out of a retail-layout ROM, and compare with DOOM2.WAD maps.

Layout from DoomSNESTools' RealityRom.cs (GPL): per-slot tables in bank $1F, 27 slots (E1M1..E3M9).
usage: py tools/doom2/rlmap_read.py ROM [ROM ...] [--wad DOOM2.WAD] [--ref "Doom (USA).sfc"]
"""
import argparse
import os
import struct

TABLE_BANK = 0x1F0000
VERTEX_RAM = 0x3BB6
T_A, T_VERT, T_NVERT, T_LINES, T_NLINES, T_SEGS, T_NSEGS, T_FACES = (
    0x32A8, 0x3380, 0x33B6, 0x33EC, 0x3422, 0x3458, 0x34C4, 0x3530)
T_B, T_NSECT, T_OBJS, T_OBJE = 0x3566, 0x35D2, 0x3608, 0x363E


def u16(b, p): return b[p] | b[p + 1] << 8
def s16(b, p): return struct.unpack_from('<h', b, p)[0]


class RlRom:
    def __init__(self, path):
        b = open(path, 'rb').read()
        if len(b) in (0x200200, 0x400200):
            b = b[512:]
        self.b = b

    def word(self, table, slot): return u16(self.b, TABLE_BANK + table + slot * 2)

    def far(self, table, slot):
        p = TABLE_BANK + table + slot * 4
        return (self.b[p] | self.b[p + 1] << 8 | self.b[p + 2] << 16) & 0x1FFFFF

    def a(self, slot, table): return (self.far(T_A, slot) & 0x1F0000) | self.word(table, slot)
    def bb(self, slot, table): return (self.far(T_B, slot) & 0x1F0000) | self.word(table, slot)

    def read(self, slot):
        b = self.b
        vc, lc, sc = self.word(T_NVERT, slot), self.word(T_NLINES, slot), self.word(T_NSECT, slot)
        if not (0 < vc <= 1056 and 0 < lc <= 1118 and 0 < sc <= 205):
            return None
        vp = (self.far(T_A, slot) & 0x1F0000) | ((self.word(T_VERT, slot) + VERTEX_RAM) & 0xFFFF)
        verts = [(s16(b, vp + i * 4), s16(b, vp + i * 4 + 2)) for i in range(vc)]
        lp = self.a(slot, T_LINES)
        lines = []
        for i in range(lc):
            p = lp + i * 12
            lines.append(dict(v1=(u16(b, p) - VERTEX_RAM) // 4, v2=(u16(b, p + 2) - VERTEX_RAM) // 4,
                              flags=u16(b, p + 4), type=b[p + 10], tag=b[p + 11]))
        sp = self.far(T_B, slot)
        sectors = [dict(type=b[sp + i * 10] // 4, light=b[sp + i * 10 + 1], floor=s16(b, sp + i * 10 + 3),
                        ceil=s16(b, sp + i * 10 + 5), tag=b[sp + i * 10 + 9]) for i in range(sc)]
        op, end = self.bb(slot, T_OBJS), self.bb(slot, T_OBJE)
        things = []
        while op + 2 <= end and u16(b, op) != 0:
            t = b[op + 1]
            things.append(dict(flags=b[op], type=t, x=s16(b, op + 2), y=s16(b, op + 4)))
            op += 8 if t < 6 else 6
        return dict(verts=verts, lines=lines, sectors=sectors, things=things, segs=self.word(T_NSEGS, slot))


def wad_maps(path):
    d = open(path, 'rb').read()
    n, off = struct.unpack_from('<II', d, 4)
    dirs = [struct.unpack_from('<II8s', d, off + 16 * i) for i in range(n)]
    names = [x[2].rstrip(b'\0').decode('latin-1') for x in dirs]
    out = {}
    for i, nm in enumerate(names):
        if nm.startswith('MAP') and len(nm) == 5:
            lump = {names[i + k]: d[dirs[i + k][0]:dirs[i + k][0] + dirs[i + k][1]] for k in range(1, 11)}
            th = [struct.unpack_from('<hhhhh', lump['THINGS'], j) for j in range(0, len(lump['THINGS']), 10)]
            out[nm] = dict(sectors=len(lump['SECTORS']) // 26, lines=len(lump['LINEDEFS']) // 14,
                           verts=len(lump['VERTEXES']) // 4, segs=len(lump['SEGS']) // 12,
                           things=th, start=next((t[0], t[1]) for t in th if t[3] == 1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('roms', nargs='+')
    ap.add_argument('--wad')
    ap.add_argument('--ref')
    a = ap.parse_args()
    ref = RlRom(a.ref) if a.ref else None
    wm = wad_maps(a.wad) if a.wad else {}
    for path in a.roms:
        r = RlRom(path)
        for slot in range(27):
            m = r.read(slot)
            if m is None:
                continue
            if ref is not None and ref.read(slot) == m:
                continue                                   # unchanged retail map
            name = f'E{slot // 9 + 1}M{slot % 9 + 1}'
            p1 = next(((t['x'], t['y']) for t in m['things'] if t['type'] == 0), None)
            best = min(wm, key=lambda k: abs(wm[k]['start'][0] - p1[0]) + abs(wm[k]['start'][1] - p1[1])) if wm and p1 else None
            print(f"{os.path.basename(path)} slot {name}: sectors {len(m['sectors'])} lines {len(m['lines'])} "
                  f"verts {len(m['verts'])} segs {m['segs']} things {len(m['things'])} start {p1}")
            if best:
                w = wm[best]
                print(f"    matches {best} (start {w['start']}): WAD sectors {w['sectors']} lines {w['lines']} "
                      f"verts {w['verts']} segs {w['segs']} things {len(w['things'])}")


if __name__ == '__main__':
    main()
