#!/usr/bin/env python3
"""Sector light for the PSX CE maps (Episodes 2 and 3; called by doom2_levels.py).

PSX Doom stores far lower light levels than the PC game (MAP12's streets: 84, PC 144) because it lit rooms
with coloured light and hardly dimmed them with distance. The SNES engine works like the PC one: darkness =
255 - light up close, twice that far away, so 84 is black a few steps off.

Each sector gets the PC map's light at the same place (never less than its own), then a lift:
  open sky   128 -> 176, 144 -> 184, 176 -> 200   (Episode 1's yards: 160-224)
  indoors    96 -> 128, 128 -> 144, 160 and up unchanged; never below FLOOR
Rooms and closets that are darker than their surroundings on PC stay darker, just not black.

  py -I tools/doom2/doom2_light.py build/doom2/DOOM2_E2.WAD      report only
"""
import os
import statistics
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'heretic'))
sys.path.insert(0, HERE)
import heretic_progress as hp  # noqa: E402
import heretic_convert as hc  # noqa: E402

PC_WAD = os.path.join(HERE, '..', '..', 'Doom II', 'DOOM2.WAD')
FLOOR = 112
MIN_OVERLAP = 0.7       # less of the map than this on the PC map: another layout, use its own light only
_pc = {}


def _names(d, off):
    return d[off:off + 8].rstrip(b'\0').decode('latin-1').upper()


def _sectors(l):
    s = l['SECTORS']
    return [(struct.unpack_from('<H', s, j + 20)[0], _names(s, j + 12).startswith('F_SKY'))
            for j in range(0, len(s), 26)]


def _points(m, n):
    """Points inside each sector: just off its lines, and a grid."""
    pts = [[] for _ in range(n)]

    def add(x, y, want=None):
        s = m.sector_at(x + .013, y + .017)
        if s is not None and (want is None or s == want) and len(pts[s]) < 40:
            pts[s].append((x + .013, y + .017))
    for v1, v2, _, _, _, s1, s2 in m.lines:
        (x1, y1), (x2, y2) = m.verts[v1], m.verts[v2]
        ln = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** .5 or 1
        nx, ny = (y2 - y1) / ln, -(x2 - x1) / ln        # to the right side
        for sd, sg in ((s1, 1), (s2, -1)):
            if sd != 0xFFFF:
                for d in (4, 16):
                    add((x1 + x2) / 2 + nx * d * sg, (y1 + y2) / 2 + ny * d * sg, m.side_sec(sd))
    xs, ys = [v[0] for v in m.verts], [v[1] for v in m.verts]
    for x in range(min(xs), max(xs), max(48, (max(xs) - min(xs)) // 45)):
        for y in range(min(ys), max(ys), max(48, (max(ys) - min(ys)) // 45)):
            add(x, y)
    return pts


def lift(base, sky):
    if sky:
        return min(255, max(base, 176 + (base - 128) // 2))
    return min(255, max(base, 80 + base // 2, FLOOR))


def pc_map(num):
    if not _pc:
        _, lumps = hc.read_wad(PC_WAD)
        for i, (n, _) in enumerate(lumps):
            if n.startswith('MAP'):
                l = dict(lumps[i + 1:i + 11])
                l.pop('NODES', None)                     # ray casts: no BSP needed
                _pc[n] = l
    l = _pc[f'MAP{num:02d}']
    return hp.Map(l), _sectors(l)


def relight(name, src, stats=None):
    """New light per sector for map name ('MAP14A'); returns (lights, report)."""
    l = dict(src)
    l.pop('NODES', None)
    m, own = hp.Map(l), _sectors(l)
    pm, ps = pc_map(int(name[3:5]))
    found, n_in, n_all = [], 0, 0
    for pts in _points(m, len(own)):
        v = [ps[k][0] for k in (pm.sector_at(x, y) for x, y in pts) if k is not None]
        n_all += len(pts)
        n_in += len(v)
        found.append(int(statistics.median(v)) if v and len(v) * 2 >= len(pts) else None)
    use_pc = n_in >= MIN_OVERLAP * max(1, n_all)
    out = [lift(max(o, f) if use_pc and f is not None else o, sky) for (o, sky), f in zip(own, found)]
    rep = (n_in / max(1, n_all), use_pc)
    if stats is not None:
        q = lambda v: '/'.join(str(sorted(v)[int(len(v) * p)]) for p in (0, .25, .5, .75)) if v else '-'
        for sky, t in ((False, 'indoors'), (True, 'sky')):
            stats['light'][t] = q([o for o, s in own if s == sky]) + ' -> ' + q(
                [n for n, (_, s) in zip(out, own) if s == sky])
        stats['light']['on PC map'] = f'{100 * rep[0]:.0f}%' + ('' if use_pc else ' (own light only)')
    return out, rep


if __name__ == '__main__':
    import collections
    import json
    wad = sys.argv[1]
    _, lumps = hc.read_wad(wad)
    names = [n for n, _ in lumps]
    for m in json.load(open(wad[:-4] + '.json'))['maps']:
        i, st = names.index(m), collections.defaultdict(dict)
        relight(m, dict(lumps[i + 1:i + 11]), st)
        print(m, dict(st['light']))
