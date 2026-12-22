"""Per-map geometry additions for the SNES engine: a rectangle of an open sector becomes a new sector that a tagged
floor line raises into a bridge (doom2_levels.py calls add_bridges on the final lumps, before RIPDOOM).

MAP11: PC players cross the nukage from the switch ledge (sector 129, floor 136) to the platform (sector 135, floor
112) with a perfect diagonal run. The switch's own line (type 102, tag 9: floor to the highest neighbour) now also
raises the bridge from the nukage floor (0) to the ledge (136)."""
import struct
import nodebuild

# x0, y0, x1, y1: rectangle inside `host`; edges may lie on existing lines. tag: raised by the map's own line.
BRIDGES = {'MAP11': [dict(rect=(224, 2144, 416, 2240), host=38, tag=9, flat=b'FLAT5_4', tex=b'STONE4')]}


def _rows(b, fmt):
    n = struct.calcsize(fmt)
    return [list(struct.unpack_from(fmt, b, i)) for i in range(0, len(b), n)]


def add_bridge(src, rect, host, tag, flat, tex):
    x0, y0, x1, y1 = rect
    verts, lines = _rows(src['VERTEXES'], '<2h'), _rows(src['LINEDEFS'], '<7H')
    sides, secs = _rows(src['SIDEDEFS'], '<2h8s8s8sH'), _rows(src['SECTORS'], '<2h8s8s3H')
    new = len(secs)
    h = secs[host]
    secs.append([h[0], h[1], flat.ljust(8, b'\0'), h[3], h[4], 0, tag])
    pad = tex.ljust(8, b'\0')

    def vert(p):
        for i, v in enumerate(verts):
            if tuple(v) == tuple(p):
                return i
        verts.append(list(p))
        return len(verts) - 1

    corners = [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]      # clockwise: the inside is on the right
    # split existing lines at the corners; the first part keeps its number, later parts share the offset + length
    for c in corners:
        for l in list(lines):
            (ax, ay), (bx, by) = verts[l[0]], verts[l[1]]
            on = (bx - ax) * (c[1] - ay) == (by - ay) * (c[0] - ax)
            if on and min(ax, bx) <= c[0] <= max(ax, bx) and min(ay, by) <= c[1] <= max(ay, by) \
                    and c not in ((ax, ay), (bx, by)):
                assert not l[3], ('special line split', l)
                part = list(l)
                k = vert(c)
                part[0], l[1] = k, k
                for s, (px, py) in ((5, (ax, ay)), (6, (bx, by))):
                    if l[s] != 0xFFFF:
                        # the side starts at v1 (front) or v2 (back): shift the part farther from its start
                        d = int(round(((c[0] - px) ** 2 + (c[1] - py) ** 2) ** .5))
                        sd = list(sides[l[s]])
                        sd[0] += d
                        sides.append(sd)
                        if s == 5:
                            part[5] = len(sides) - 1
                        else:
                            l[6] = len(sides) - 1
                lines.append(part)
    stats = dict(split=len(lines))
    for a, b in zip(corners, corners[1:] + corners[:1]):
        dx, dy = (b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1])
        t = lambda p: (p[0] - a[0]) * dx + (p[1] - a[1]) * dy
        end, cover = t(b), []
        for l in lines:
            p, q = verts[l[0]], verts[l[1]]
            if any((v[0] - a[0]) * dy != (v[1] - a[1]) * dx for v in (p, q)):
                continue
            lo, hi = sorted((t(p), t(q)))
            if lo >= end or hi <= 0:
                continue
            assert lo >= 0 and hi <= end, ('line crosses a corner', p, q)
            s, o = (5, 6) if t(q) > t(p) else (6, 5)        # the side facing the inside
            assert l[s] != 0xFFFF and sides[l[s]][5] == host, ('not the host sector', p, q)
            sides.append(sides[l[s]][:5] + [new])
            l[s] = len(sides) - 1
            if l[o] != 0xFFFF:                              # seen from the other side once the bridge is up
                sd = list(sides[l[o]])
                if sd[3].rstrip(b'\0') == b'-':
                    sd[3] = pad
                sides.append(sd)
                l[o] = len(sides) - 1
            cover.append((lo, hi))
        cover.sort()
        pos = 0
        for lo, hi in cover + [(end, end)]:
            assert lo >= pos, 'overlapping lines'
            if lo > pos:                                    # open edge: front (right) = host, back = bridge
                p, q = ((a[0] + dx * s, a[1] + dy * s) for s in (lo, pos))
                sides.append([0, 0, pad, pad, b'-'.ljust(8, b'\0'), host])
                sides.append([0, 0] + [b'-'.ljust(8, b'\0')] * 3 + [new])
                lines.append([vert(p), vert(q), 4 | 8 | 16, 0, 0, len(sides) - 2, len(sides) - 1])
            pos = hi
    out = dict(src)
    out['VERTEXES'] = b''.join(struct.pack('<2h', *v) for v in verts)
    out['LINEDEFS'] = b''.join(struct.pack('<7H', *l) for l in lines)
    out['SIDEDEFS'] = b''.join(struct.pack('<2h8s8s8sH', *s) for s in sides)
    out['SECTORS'] = b''.join(struct.pack('<2h8s8s3H', *s) for s in secs)
    return out, new


def add_bridges(name, src, stats=None):
    for b in BRIDGES.get(name, ()):
        src, new = add_bridge(src, **b)
        if stats is not None:
            stats['map_fix'][f'bridge: sector {new}, tag {b["tag"]}'] += 1
    if name in BRIDGES:
        src = {k: v for k, v in nodebuild.build(src).items() if not k.startswith('_')}
    return src
