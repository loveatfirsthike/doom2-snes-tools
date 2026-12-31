"""PSX Doom CE maps -> vanilla Doom II maps.

Episodes 2 and 3 use the PlayStation layouts and textures (far fewer, smaller textures than PC Doom II,
so a whole episode fits one 2 MB cartridge). Sources are the user's own PSX Doom CE 4.0.0 zips:
  PSXDOOM.CE.zip                      maps/mapNN.wad  (PSX Doom II = MAP31-53, UDMF 'zdoom' namespace)
  PSXDOOM.CE.Maps.LostLevels.zip      maps/lostNN.wad (PSX-style versions of the maps the PSX cut)

This module:
  * reads UDMF TEXTMAP and writes vanilla THINGS/LINEDEFS/SIDEDEFS/VERTEXES/SECTORS: ZDoom (Hexen)
    line specials + activation flags -> Doom line types, ZDoom sector specials -> Doom types,
    skill/mode flags -> Doom thing flags;
  * runs the Heretic reducer (merge/flatten/void, with Doom key/lock/stair tables swapped in) and the
    node builder (tools/heretic/nodebuild.py);
  * reports the engine limits per map (rle.i: 205 sectors, 1118 lines, 1056 vertexes).

Build: an episode IWAD (build/doom2/DOOM2_E<n>.WAD, local only) = DOOM2.WAD with the episode's maps
replaced by the converted PSX maps (reduced, nodes rebuilt; maps that still break the limits are left
out until they are split), every PSX texture added as a one-patch texture (PLAYPAL, see-through pixels
kept as holes), PSX flats added/replaced, and SKY1 redefined as the episode's sky. The rest of the
toolchain (doom2_art, doom2_levels, ...) then runs on that WAD unchanged.

usage: py -I tools/doom2/doom2_psx.py report --episode 2
       py -I tools/doom2/doom2_psx.py build --episode 2
"""
import argparse
import collections
import os
import re
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(HERE, '..', 'heretic'))
sys.path.insert(0, HERE)

CE_DIR = os.path.join(ROOT, 'Doom II', 'PSXDOOM.CE-4.0.0')
ZIPS = {'CE': 'PSXDOOM.CE.zip', 'LL': 'PSXDOOM.CE.Maps.LostLevels.zip'}
# PC map number -> (zip, PSX CE map lump file)
PSX_MAPS = {
    12: ('CE', 'map42'), 13: ('LL', 'lost07'), 14: ('CE', 'map43'), 15: ('LL', 'lost08'),
    16: ('CE', 'map44'), 17: ('CE', 'map45'), 18: ('CE', 'map46'), 19: ('CE', 'map47'), 20: ('LL', 'lost09'),
    21: ('CE', 'map48'), 22: ('CE', 'map49'), 23: ('CE', 'map50'), 24: ('LL', 'lost10'), 25: ('CE', 'map51'),
    26: ('CE', 'map52'), 27: ('CE', 'map53'), 28: ('LL', 'lost11'), 29: ('LL', 'lost12'), 30: ('LL', 'lost61c'),
}
import doom2_monsters as dm  # noqa: E402
LIMITS = dict(sectors=dm.LIMIT_SECTORS, lines=dm.LIMIT_LINES, vertexes=dm.LIMIT_VERTEXES)
# Doom sector types the engine treats as plain (its light effects are all 'normal'): cleared, so sectors
# that differ only by them can merge
LIGHT_ONLY = {1, 2, 3, 8, 12, 13, 17}

# ---------------------------------------------------------------------------------------------- UDMF
_TOK = re.compile(r'\s*(?://[^\n]*|/\*.*?\*/|([A-Za-z_][A-Za-z0-9_]*)|("(?:[^"\\]|\\.)*")|'
                  r'([-+]?(?:0x[0-9a-fA-F]+|[0-9]*\.?[0-9]+(?:[eE][-+]?\d+)?))|([{}=;]))', re.S)


def parse_udmf(text):
    """TEXTMAP -> (globals, [(block type, {key: value})])."""
    toks = []
    for m in _TOK.finditer(text):
        if m.group(1):
            toks.append(('id', m.group(1)))
        elif m.group(2):
            toks.append(('s', m.group(2)[1:-1]))
        elif m.group(3):
            v = m.group(3)
            toks.append(('n', int(v, 0) if re.fullmatch(r'[-+]?(0x[0-9a-fA-F]+|\d+)', v) else float(v)))
        elif m.group(4):
            toks.append(('p', m.group(4)))

    def val(t):
        k, v = t
        if k == 'id':
            return {'true': True, 'false': False}.get(v.lower(), v)
        return v
    g, out, i = {}, [], 0
    while i < len(toks):
        name = toks[i][1]
        if toks[i + 1] == ('p', '='):
            g[name] = val(toks[i + 2])
            i += 4
            continue
        assert toks[i + 1] == ('p', '{'), toks[i:i + 3]
        blk, i = {}, i + 2
        while toks[i] != ('p', '}'):
            blk[toks[i][1]] = val(toks[i + 2])
            i += 4
        out.append((name.lower(), blk))
        i += 1
    return g, out


def wad_lumps(d):
    n, off = struct.unpack_from('<4xII', d)
    res = []
    for i in range(n):
        o, s, nm = struct.unpack_from('<II8s', d, off + 16 * i)
        res.append((nm.rstrip(b'\0').decode('ascii', 'replace').upper(), d[o:o + s]))
    return res


def load_textmap(pc_map):
    z, name = PSX_MAPS[pc_map]
    d = zipfile.ZipFile(os.path.join(CE_DIR, ZIPS[z])).read(f'maps/{name}.wad')
    for nm, b in wad_lumps(d):
        if nm == 'TEXTMAP':
            return parse_udmf(b.decode('latin-1'))
    raise KeyError(f'{name}: no TEXTMAP')


# ------------------------------------------------------------------------------- special translation
LOCK_COLOUR = {1: 'red', 4: 'red', 129: 'red', 2: 'blue', 5: 'blue', 130: 'blue', 3: 'yellow', 6: 'yellow',
               131: 'yellow'}


def _act(b):
    if b.get('playeruse'):          # (playeruseback only widens a use line; alone it means nothing)
        return 'S'
    if b.get('impact'):
        return 'G'
    if b.get('playercross'):
        return 'W'
    if b.get('monstercross') or b.get('missilecross'):
        return 'M'
    return 'W'


def line_special(b):
    """-> (doom type, tag, note). note is None when the translation is exact enough."""
    sp = b.get('special', 0)
    if not sp:
        return 0, 0, None
    a = [b.get(f'arg{i}', 0) for i in range(5)]
    act, rep = _act(b), bool(b.get('repeatspecial'))
    tag = a[0]

    def by(W1=0, WR=0, S1=0, SR=0, G1=0, GR=0):
        t = {('W', 0): W1, ('W', 1): WR, ('S', 0): S1, ('S', 1): SR, ('G', 0): G1, ('G', 1): GR}.get((act, rep), 0)
        if not t:   # fall back to the nearest activation the engine has
            t = (WR or W1) if act == 'W' and rep else (W1 or WR) if act == 'W' else \
                (SR or S1) if act == 'S' and rep else (S1 or SR) if act == 'S' else (GR or G1 or W1)
        return t
    if sp in (11, 12, 13, 202) and tag == 0 and act == 'S':           # manual doors: act on the back sector
        if sp == 202:
            kind, lock, fast = a[2] & 3, a[4], a[1] >= 64
            sp, delay = (13 if lock else 11 if kind == 1 else 12), (0 if kind == 1 else a[3])
            a = [0, a[1], delay, lock, 0]
        fast = a[1] >= 64
        if sp == 11:
            return (118 if fast else 31), 0, None
        if sp == 12:
            return (117 if fast else 1), 0, None
        col = LOCK_COLOUR.get(a[3])
        if a[2] == 0:
            return {'blue': 32, 'red': 33, 'yellow': 34}.get(col, 31), 0, None
        return {'blue': 26, 'yellow': 27, 'red': 28}.get(col, 1), 0, None
    if sp == 202:                                                     # tagged generic door
        kind, lock = a[2] & 3, a[4]
        sp = 13 if lock else {0: 12, 1: 11, 2: 249, 3: 10}[kind]
        a = [tag, a[1], a[3], lock, 0]
    fast = a[1] >= 64
    if sp == 10:
        return (by(110, 107, 113, 116) if fast else by(3, 75, 50, 42)), tag, None
    if sp == 11:
        if act == 'G':
            return 46, tag, None
        return (by(109, 106, 112, 115) if fast else by(2, 86, 103, 61)), tag, None
    if sp == 12:
        if act == 'G':
            return 46, tag, 'G door raise -> GR open'
        return (by(108, 105, 111, 114) if fast else by(4, 90, 29, 63)), tag, None
    if sp == 13:
        col = LOCK_COLOUR.get(a[3])
        t = {('blue', 0): 133, ('blue', 1): 99, ('red', 0): 135, ('red', 1): 134,
             ('yellow', 0): 137, ('yellow', 1): 136}.get((col, rep))
        return (t or by(4, 90, 29, 63)), tag, None
    if sp == 249:
        return by(16, 76), tag, None
    if sp == 21:
        return by(38, 82, 23, 60), tag, None
    if sp == 22:
        return by(19, 83, 102, 45), tag, 'lower to nearest -> lower to highest'
    if sp == 25:
        return by(119, 128, 18, 69), tag, None
    if sp == 238:
        return by(5, 91, 101, 64, 24), tag, None
    if sp == 239:
        if a[2] == 32:
            return by(59, 93, 14, 67), tag, None
        return by(59, 93, 15, 66), tag, (None if a[2] == 24 else f'raise by {a[2]} -> 24')
    if sp == 240:
        return by(30, 96), tag, None
    if sp == 241:
        return by(37, 84, 23, 60), tag, None
    if sp == 242:
        if a[2] == 136 or a[1] >= 32:
            return by(36, 98, 71, 70), tag, None
        return by(19, 83, 102, 45), tag, None
    if sp == 228:
        return by(22, 95, 20, 68, 47), tag, None
    if sp in (62, 206):
        return (by(121, 120, 122, 123) if fast else by(10, 88, 21, 62)), tag, None
    if sp == 207:
        return by(53, 87), tag, None
    if sp == 61:
        return by(54, 89), tag, None
    if sp == 44:
        return by(57, 74), tag, None
    if sp in (42, 168, 196):
        speed = a[1] if sp in (42, 196) else a[2]
        return (by(141, 77, 49, 49) if speed >= 16 else by(25, 73, 49, 49)), tag, None
    if sp in (70, 71):
        dest = a[1] if sp == 70 else a[2]
        if act == 'M':
            return (126 if rep else 125), dest, None
        return by(39, 97), dest, ('tid teleport' if not dest else None)
    if sp == 112:
        return (by(13, 81, 0, 138) if a[1] >= 128 else by(35, 79, 0, 139)), tag, None
    if sp == 233:
        return 104, tag, None
    if sp == 100:
        return 48, 0, None
    if sp == 217:
        turbo = a[1] >= 32 or a[2] >= 16
        return (by(100, 100, 127, 127) if turbo else by(8, 8, 7, 7)), tag, None
    if sp in (243, 244):
        return by(52, 52, 11, 11), 0, ('secret exit -> normal exit' if sp == 244 else None)
    return 0, 0, f'unsupported special {sp}'


def sector_special(s):
    """ZDoom sector special (zdoom namespace) -> Doom sector type."""
    base, dmg, secret = s & 255, (s >> 8) & 3, s & 1024
    t = base - 64 if 65 <= base <= 81 else 0
    if t in LIGHT_ONLY:
        t = 0
    if not t and dmg:
        t = {1: 7, 2: 5, 3: 16}[dmg]
    if not t and secret:
        t = 9
    return t


def thing_flags(b):
    fl = 0
    if b.get('skill1') or b.get('skill2'):
        fl |= 1
    if b.get('skill3'):
        fl |= 2
    if b.get('skill4') or b.get('skill5'):
        fl |= 4
    if b.get('ambush'):
        fl |= 8
    if not b.get('single') and (b.get('coop') or b.get('dm')):
        fl |= 16
    return fl


# per-map sector (floor, ceiling) changes, by PSX CE sector index: the SNES player has no falling momentum, so
# gaps the PC/PSX player crosses by running off a ledge must be walkable
SECTOR_FIXES = {
    # the lava moat south of the central building (sector 30) is crossed by gliding off a ledge; raise it
    # (and the secret lava tunnel 52-55/87 behind door 88 that opens into it) by 48 so it can be waded
    15: {30: (-16, 256), 88: (-16, -16), 87: (-16, 80), 55: (-16, 128), 54: (-16, 144), 53: (0, 160),
         52: (16, 184)},
}
# maps taken from DOOM2.WAD instead: the user found the PSX Icon map (bars, Cyberdemon, booth) too complex
PC_MAPS = {30}
# PC maps: sector (floor, ceiling). MAP30: 12 = the pillar with the lift, at its top height for RIPDOOM's lift data (doom2_icon.PILLAR_*)
# 9 = the hole in the Icon's forehead: Doom II covers it with a see-through brain texture, which this engine can't draw.
# With its floor at its ceiling the hole is a wall that wears the brain; doom2_icon lets rockets hurt it there.
PC_SECTOR_FIXES = {30: {12: (448, 640), 9: (416, 416)}}
# the sealed-off space behind the hole was the only place with PIPEWAL2: 3.8 KB for the Icon's scream
PC_TEXTURE_SWAPS = {30: {'PIPEWAL2': 'PIPE2'}}
PC_LOWER_TEXTURES = {30: {21: 'DBRAIN4'}}      # line -> lower texture of its front side
# lines whose special goes (PSX maps)
LINE_DROPS = {}
# the Icon's brain: from the end of its shaft to just behind the slot (doom2_icon); Ultra-Violence's Revenant
# stands right in front of it, in the line of fire: to one side
THING_MOVES = {30: {88: (2880, 1432), 66: (3520, 896)}}
# decorations in the way: {place: new place, or None to leave it out}. In this engine they are 48 units wide, not 32.
# MAP14: the reducer filled in the two niches of these torches and put them on the temple's front steps, 57 units
# apart, so nobody got in. MAP19: rows of torches across the lake; the middle one goes, for a way through
THING_SHIFTS = {14: {(2019, 43): (1996, 43), (2076, 43): (2100, 43)},
                19: {(-1472, 800): None, (-896, 1984): None, (2368, 1760): None}}
# decorations put on a map: (x, y, thing). MAP30: the end of the room behind the Icon's face, where Doom II keeps
# its brain; thing 20's picture is doom2_art.OWN_IMAGES
THING_ADDS = {30: [(2880, 1648, 20)]}
# number 64 is a hanging chain in the PSX files, not an Arch-vile: kept (as an Arch-vile) only where Doom II has
# one on the same spot
REAL_VILES = {25: {(1824, -2864)}}

def _name8(s):
    s = (s or '-').upper()[:8]
    return s.encode('ascii', 'replace').ljust(8, b'\0')


def pc_map_lumps(pc_map):
    """A map straight from DOOM2.WAD (PC_MAPS), with this cartridge's fixes."""
    d = open(PC_WAD, 'rb').read()
    n, off = struct.unpack_from('<II', d, 4)
    names = [d[off + 16 * i + 8:off + 16 * i + 16].rstrip(b'\0').decode('latin-1') for i in range(n)]
    i = names.index(f'MAP{pc_map:02d}')
    lumps = {}
    for k in range(i + 1, i + 11):
        o, s = struct.unpack_from('<II', d, off + 16 * k)
        lumps[names[k]] = bytearray(d[o:o + s])
    sd = lumps['SIDEDEFS']
    for j in range(0, len(sd), 30):
        sd[j + 4:j + 28] = bytes(sd[j + 4:j + 28]).upper()
    for s_, (f_, c_) in PC_SECTOR_FIXES.get(pc_map, {}).items():
        struct.pack_into('<hh', lumps['SECTORS'], 26 * s_, f_, c_)
    for old, new in PC_TEXTURE_SWAPS.get(pc_map, {}).items():
        for j in range(0, len(lumps['SIDEDEFS']), 30):
            for k in (4, 12, 20):
                if lumps['SIDEDEFS'][j + k:j + k + 8] == _name8(old):
                    lumps['SIDEDEFS'][j + k:j + k + 8] = _name8(new)
    for l_, tex in PC_LOWER_TEXTURES.get(pc_map, {}).items():
        side = struct.unpack_from('<H', lumps['LINEDEFS'], 14 * l_ + 10)[0]
        lumps['SIDEDEFS'][30 * side + 12:30 * side + 20] = _name8(tex)
    for j in range(0, len(lumps['THINGS']), 10):
        t = struct.unpack_from('<H', lumps['THINGS'], j + 6)[0]
        if t in THING_MOVES.get(pc_map, {}):
            struct.pack_into('<hh', lumps['THINGS'], j, *THING_MOVES[pc_map][t])
    for x, y, t in THING_ADDS.get(pc_map, []):
        lumps['THINGS'] += struct.pack('<hhHHH', x, y, 270, t, 7)
    return {k: bytes(lumps[k]) for k in ('THINGS', 'LINEDEFS', 'SIDEDEFS', 'VERTEXES', 'SECTORS')}


def convert(pc_map, log=None):
    """PSX CE map -> vanilla lumps dict (no nodes), stats."""
    if pc_map in PC_MAPS:
        return pc_map_lumps(pc_map), collections.defaultdict(collections.Counter)
    g, blocks = load_textmap(pc_map)
    stats = collections.defaultdict(collections.Counter)
    by = collections.defaultdict(list)
    for t, b in blocks:
        by[t].append(b)
    for k in LINE_DROPS.get(pc_map, ()):
        by['linedef'][k].pop('special')
        stats['line_dropped'][k] += 1
    # lifts with tag 0 act on the line's back sector (ZDoom): give that sector a tag
    new_id = 200
    for b in by['linedef']:
        if b.get('special') in (62, 206) and not b.get('arg0') and b.get('sideback', -1) >= 0:
            sec_ = by['sector'][by['sidedef'][b['sideback']]['sector']]
            if not sec_.get('id'):
                sec_['id'] = new_id
                new_id += 1
            b['arg0'] = sec_['id']
            stats['lift_tagged'][sec_['id']] += 1
    verts = b''.join(struct.pack('<hh', int(round(v['x'])), int(round(v['y']))) for v in by['vertex'])
    secs = bytearray()
    tags = [b.get('id', 0) for b in by['sector']]
    for b in by['sector']:
        t = sector_special(b.get('special', 0))
        if b.get('special', 0):
            stats['sector_special'][(b['special'], t)] += 1
        secs += struct.pack('<hh8s8sHHH', int(b.get('heightfloor', 0)), int(b.get('heightceiling', 0)),
                            _name8(b.get('texturefloor')), _name8(b.get('textureceiling')),
                            int(b.get('lightlevel', 160)), t, b.get('id', 0))
    sides = b''.join(struct.pack('<hh8s8s8sH', int(b.get('offsetx', 0)), int(b.get('offsety', 0)),
                                 _name8(b.get('texturetop')), _name8(b.get('texturebottom')),
                                 _name8(b.get('texturemiddle')), b['sector']) for b in by['sidedef'])
    things_by_tid = {b['id']: b for b in by['thing'] if b.get('id')}
    sector_of_side = [b['sector'] for b in by['sidedef']]
    lines = bytearray()
    next_tag = max(tags + [0]) + 1
    for b in by['linedef']:
        fl = sum(bit for k, bit in (('blocking', 1), ('blockmonsters', 2), ('twosided', 4), ('dontpegtop', 8),
                                    ('dontpegbottom', 16), ('secret', 32), ('blocksound', 64),
                                    ('dontdraw', 128)) if b.get(k))
        sp, tag, note = line_special(b)
        if note == 'tid teleport':        # Teleport(tid, 0): tag the destination thing's sector
            tid = b.get('arg0', 0)
            dest = things_by_tid.get(tid)
            note = f'teleport tid {tid}: no destination'
            if dest is not None:
                note = None
                if '_tag' not in dest:                # one tag per destination
                    dest['_tag'] = next_tag
                    next_tag += 1
                tag = dest['_tag']
                stats['tid_teleport'][tid] += 1
        if b.get('special') == 22:
            sp, note = _lower_to_nearest(sp, tag, by, sector_of_side)
        if b.get('special'):
            stats['special'][(b['special'], sp)] += 1
        if note:
            stats['note'][note] += 1
        back = b.get('sideback', -1)
        lines += struct.pack('<HHHHHHH', b['v1'], b['v2'], fl, sp, tag, b['sidefront'],
                             0xFFFF if back < 0 else back)
    th = bytearray()
    for b in by['thing']:
        t = b['type']
        if t >= 9000 or t == 32000:
            stats['thing_dropped'][t] += 1
            continue
        if t == 64 and (int(b['x']), int(b['y'])) not in REAL_VILES.get(pc_map, ()):
            stats['chain_dropped'][t] += 1
            continue
        t = {3000: 58, 3010: 58, 3007: 3001, 3011: 3005}.get(t, t)       # PSX nightmare variants -> the normal monster
        if t in THING_MOVES.get(pc_map, {}):
            b['x'], b['y'] = THING_MOVES[pc_map][t]
        th += struct.pack('<hhHHH', int(round(b['x'])), int(round(b['y'])), int(b.get('angle', 0)) % 360,
                          t, thing_flags(b))
    lines = _death_doors(by, lines, sector_of_side, stats)
    for s_, (f_, c_) in SECTOR_FIXES.get(pc_map, {}).items():
        struct.pack_into('<hh', secs, 26 * s_, f_, c_)
        stats['sector_fixed'][s_] += 1
    lines = _turbo_stairs(bytearray(lines), secs, sector_of_side, stats)
    # specials the engine lacks -> its nearest (doom2_levels does this again at level build): before any
    # split, so the splitter and progress check see switches that will work (heretic_split keeps only
    # vanilla switch types on walls)
    from doom2_levels import LINE_MAP
    for j in range(0, len(lines), 14):
        sp_ = struct.unpack_from('<H', lines, j + 6)[0]
        if sp_ in LINE_MAP:
            struct.pack_into('<H', lines, j + 6, LINE_MAP[sp_])
            stats['line_mapped'][(sp_, LINE_MAP[sp_])] += 1
    lumps = dict(THINGS=bytes(th), LINEDEFS=bytes(lines), SIDEDEFS=sides, VERTEXES=verts, SECTORS=bytes(secs))
    # tid teleports: tag the destination sectors (needs geometry, so after the lumps exist)
    pend = [b for b in by['thing'] if '_tag' in b]
    if pend:
        import heretic_progress as hp
        m = hp.Map(lumps)
        sec = bytearray(lumps['SECTORS'])
        for b in pend:
            s = m.sector_at(int(round(b['x'])), int(round(b['y'])))
            old = struct.unpack_from('<H', sec, 26 * s + 24)[0]
            if old:          # the sector already has a tag: point the lines at it instead
                lumps['LINEDEFS'] = _retag(lumps['LINEDEFS'], b['_tag'], old)
            else:
                struct.pack_into('<H', sec, 26 * s + 24, b['_tag'])
        lumps['SECTORS'] = bytes(sec)
    return lumps, stats


def _turbo_stairs(lines, secs, sector_of_side, stats):
    """Turbo (16-unit) stairs, which the engine lacks (it builds 8-unit steps): built at conversion
    (Doom EV_BuildStairs: from each tagged sector, step to the back sector of a two-sided line it fronts
    with the same floor flat), the trigger removed."""
    rows = [list(struct.unpack_from('<7H', lines, j)) for j in range(0, len(lines), 14)]
    sec_lines = collections.defaultdict(list)
    for r in rows:
        sec_lines[sector_of_side[r[5]]].append(r)
    done = set()
    for r in rows:
        if r[3] not in (100, 127):
            continue
        tag, r[3], r[4] = r[4], 0, 0
        stats['turbo_stairs_built'][tag] += 1
        for s in range(len(secs) // 26):
            if struct.unpack_from('<H', secs, 26 * s + 24)[0] != tag or s in done:
                continue
            flat = secs[26 * s + 4:26 * s + 12]
            h = struct.unpack_from('<h', secs, 26 * s)[0] + 16
            while True:
                struct.pack_into('<h', secs, 26 * s, h)
                done.add(s)
                nxt = None
                for v1, v2, fl, sp, tg, s1, s2 in sec_lines[s]:
                    if fl & 4 and s2 != 0xFFFF:
                        b = sector_of_side[s2]
                        if secs[26 * b + 4:26 * b + 12] == flat and b not in done:
                            nxt = b
                            break
                if nxt is None:
                    break
                s, h = nxt, h + 16
    out = bytearray()
    for r in rows:
        out += struct.pack('<7H', *r)
    return out


def _lower_to_nearest(sp, tag, by, sector_of_side):
    """Floor_LowerToNearest = down to the next lower floor around. Doom only has 'to the highest' (19 ...) and
    'to the lowest' (38 ...) neighbour: take the one that gives the same height. MAP20's two boss platforms
    touch each other, so 'to the highest' would leave both where they are."""
    floor = [int(b.get('heightfloor', 0)) for b in by['sector']]
    near = collections.defaultdict(set)
    for b in by['linedef']:
        if b.get('sideback', -1) >= 0:
            p, q = sector_of_side[b['sidefront']], sector_of_side[b['sideback']]
            if p != q:
                near[p].add(floor[q])
                near[q].add(floor[p])
    lower = {19: 38, 83: 82, 102: 23, 45: 60}
    for k, b in enumerate(by['sector']):
        below = [f for f in near[k] if f < floor[k]]
        if b.get('id', 0) != tag or not below or max(below) == max(near[k]):
            continue
        return lower[sp], ('lower to nearest -> lower to lowest' if max(below) == min(near[k])
                           else 'lower to nearest -> lower to lowest (TOO LOW)')
    return sp, 'lower to nearest -> lower to highest'


def _death_doors(by, lines, sector_of_side, stats):
    """A monster whose death opens doors (thing special Door_Open/Door_Raise/Door_LockedRaise, e.g. MAP20's
    Cyberdemon): the engine has no per-monster death specials, so the tagged door sectors become manual
    open-stay doors (type 31) on every plain two-sided line around them, flipped so the door is the back."""
    tags = {b.get('arg0', 0) for b in by['thing'] if b.get('special') in (11, 12, 13) and b.get('arg0')}
    if not tags:
        return lines
    doors = {k for k, b in enumerate(by['sector']) if b.get('id', 0) in tags}
    ld = bytearray(lines)
    for j in range(0, len(ld), 14):
        v1, v2, fl, sp, tag, s1, s2 = struct.unpack_from('<HHHHHHH', ld, j)
        if sp or s2 == 0xFFFF:
            continue
        a, b = sector_of_side[s1], sector_of_side[s2]
        if (a in doors) == (b in doors):
            continue
        if a in doors:                            # door must be the back sector
            v1, v2, s1, s2 = v2, v1, s2, s1
        struct.pack_into('<HHHHHHH', ld, j, v1, v2, fl, 31, 0, s1, s2)
        stats['note']['death-opened door -> manual door (31)'] += 1
    return bytes(ld)


def _retag(ld, a, b):
    ld = bytearray(ld)
    for j in range(0, len(ld), 14):
        if struct.unpack_from('<H', ld, j + 8)[0] == a:
            struct.pack_into('<H', ld, j + 8, b)
    return bytes(ld)


# --------------------------------------------------------------------- Heretic tools with Doom tables
def doomify_heretic_tools():
    """The Heretic reducer/splitter/progress check, with Doom II keys, locks, stairs and lines."""
    import heretic_progress as hp
    import heretic_reduce as hr
    hp.KEY_THINGS.clear()
    hp.KEY_THINGS.update({5: 'blue', 40: 'blue', 6: 'yellow', 39: 'yellow', 13: 'red', 38: 'red'})
    hp.LOCKS.clear()
    hp.LOCKS.update({26: 'blue', 27: 'yellow', 28: 'red', 32: 'blue', 33: 'red', 34: 'yellow',
                     99: 'blue', 133: 'blue', 134: 'red', 135: 'red', 136: 'yellow', 137: 'yellow'})
    hp.MANUAL_DOORS.clear()
    hp.MANUAL_DOORS.update({1, 31, 117, 118, 26, 27, 28, 32, 33, 34})
    hp.EXIT.clear()
    hp.EXIT.update({11: 'exit', 52: 'exit', 51: 'secret', 124: 'secret'})
    hp.TELEPORT.clear()
    hp.TELEPORT.update({39, 97})
    hp.STAIRS.clear()
    hp.STAIRS.update({7, 8, 100, 127})
    hp.USE_LINES.clear()
    hp.USE_LINES.update({7, 9, 11, 14, 15, 18, 20, 21, 23, 29, 41, 42, 43, 45, 49, 50, 51, 55, 60, 61, 62, 63,
                         64, 65, 66, 67, 68, 69, 70, 71, 99, 101, 102, 103, 111, 112, 113, 114, 115, 116,
                         122, 123, 127, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140})
    hp.SHOOT_LINES.clear()
    hp.SHOOT_LINES.update({24, 46, 47})
    hr.MONSTERS.clear()
    hr.MONSTERS.update({3004, 9, 65, 3001, 3002, 58, 3006, 3005, 69, 3003, 68, 71, 66, 67, 64, 16, 7, 84, 88})
    hr.KEEP_THINGS.clear()
    hr.KEEP_THINGS.update(set(hp.KEY_THINGS) | set(hr.MONSTERS) | {2001, 2002, 2003, 2004, 2005, 2006, 82, 8, 2013, 2022, 2023,
                                                2024, 2025, 2026, 83, 2019, 14, 87})   # + monster closets
    hr.DECOR.clear()
    hr.DECOR.update({49, 50, 51, 52, 53, 59, 60, 61, 62, 63, 73, 74, 75, 76, 77, 78})   # hanging bodies
    try:
        import heretic_split as hs
        hs.KEY_TYPE.clear()
        hs.KEY_TYPE.update({'yellow': 6, 'blue': 5, 'red': 13})
        hs.STAIR_STEP.clear()
        hs.STAIR_STEP.update({7: 8, 8: 8, 100: 16, 127: 16})
        hs.DOOR_OPEN.update({105, 106, 108, 109, 111, 112, 114, 115})
    except ImportError:
        pass


def counts(l):
    return dict(sectors=len(l['SECTORS']) // 26, lines=len(l['LINEDEFS']) // 14, vertexes=len(l['VERTEXES']) // 4)


def fits(l):
    c = counts(l)
    return all(c[k] <= LIMITS[k] for k in c)


SPLITS = os.path.join(ROOT, 'build', 'doom2', 'splits')
# What split_map's search found: map -> (start of the input's checksum, parts, seed). Saves trying every seed;
# a changed map is searched again (the log shows "seed": the last line with OK is the winner).
SPLIT_PICKS = {'MAP13': ('2c96b2a467', 2, 3), 'MAP15': ('0c632780ab', 2, 0),
               'MAP17': ('7651fbf550', 2, 13), 'MAP19': ('d6e46d8a82', 2, 2), 'MAP24': ('98bdd1748c', 2, 19),
               'MAP29': ('3b99073a00', 2, 24)}
# maps cut by hand: map -> (start of the input's checksum, function)
HAND_SPLITS = {'MAP14': ('ed7c552fd1', 'split_inmost')}


# things a later part must not repeat when it overlaps an earlier one: monsters and pickups (the player
# fought / took them there); decorations, starts and teleport destinations stay
PICKUPS = {2001, 2002, 2003, 2004, 2005, 2006, 82, 2007, 2008, 2010, 2046, 2047, 2048, 2049, 17, 8, 2011, 2012,
           2013, 2014, 2015, 2018, 2019, 2022, 2023, 2024, 2025, 2026, 2045, 83}


def _drop_repeats(parts, st):
    """Split parts overlap (heretic_split adds the way back to a later part): drop a later part's monsters
    and pickups standing where an earlier part has the same thing."""
    import heretic_reduce as hr
    seen = set()
    for pn, p in parts.items():
        th, keep = p['THINGS'], bytearray()
        for j in range(0, len(th), 10):
            x, y, a, t, f = struct.unpack_from('<hhHHH', th, j)
            k = (x, y, t)
            if (t in hr.MONSTERS or t in PICKUPS) and k in seen:
                st[(pn, 'monster' if t in hr.MONSTERS else 'pickup')] += 1
                continue
            keep += th[j:j + 10]
        seen |= {struct.unpack_from('<hhxxH', th, j) for j in range(0, len(th), 10)}
        parts[pn] = dict(p, THINGS=bytes(keep))


def _face_open(part, st, pn):
    """A later part's start (heretic_split: facing on through the seam) can face a wall, e.g. the riser of
    the lift it starts on: turn it round when a blocking line is within 96 units ahead and the view behind
    is more open."""
    import math
    import heretic_progress as hp
    m = hp.Map(part)
    th = bytearray(part['THINGS'])
    for j in range(0, len(th), 10):
        x, y, a, t, f = struct.unpack_from('<hhHHH', th, j)
        if t != 1:
            continue
        s0 = m.sector_at(x, y)
        if s0 is None:
            continue
        f0 = m.secs[s0][0]

        def free(ang):
            """-> (distance to the first line that blocks the view or the walk, is it a door)"""
            dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            best, door = 4096.0, False
            for v1, v2, fl, sp, tg, s1, s2 in m.lines:
                (x1, y1), (x2, y2) = m.verts[v1], m.verts[v2]
                ex, ey = x2 - x1, y2 - y1
                den = dx * ey - dy * ex
                if abs(den) < 1e-9:
                    continue
                tt = ((x1 - x) * ey - (y1 - y) * ex) / den           # along the ray
                u = ((x1 - x) * dy - (y1 - y) * dx) / den            # along the line
                if tt <= 0 or not 0 <= u <= 1 or tt >= best:
                    continue
                shut = False
                if s2 != 0xFFFF:
                    fa, ca = m.secs[m.side_sec(s1)][:2]
                    fb, cb = m.secs[m.side_sec(s2)][:2]
                    if max(fa, fb) - f0 <= 24 and min(ca, cb) - max(fa, fb) >= 56:
                        continue
                    shut = min(ca, cb) <= max(fa, fb)
                best, door = tt, shut or sp in hp.MANUAL_DOORS
            return best, door
        (ahead, door), (behind, _) = free(a), free((a + 180) % 360)
        if ahead < 96 and behind > ahead and not door:
            struct.pack_into('<H', th, j + 4, (a + 180) % 360)
            st[(pn, 'start turned round')] += 1
    return dict(part, THINGS=bytes(th))


def _seam_texture(part):
    """heretic_split walls up the cut openings with Heretic's GRSTNPB when a side has no texture: use the
    part's most common wall texture instead."""
    sd = bytearray(part['SIDEDEFS'])
    c = collections.Counter(bytes(sd[j + 20:j + 28]) for j in range(0, len(sd), 30))
    c.pop(b'-\0\0\0\0\0\0\0', None)
    c.pop(b'GRSTNPB\0', None)
    if not c:
        return part
    tex = c.most_common(1)[0][0]
    for j in range(0, len(sd), 30):
        for o in (4, 12, 20):
            if sd[j + o:j + o + 8] == b'GRSTNPB\0':
                sd[j + o:j + o + 8] = tex
    return dict(part, SIDEDEFS=bytes(sd))


def _solid_shut(part, st, pn):
    """Walls towards a sector without any room (floor = ceiling, nothing opens it: what the cut left of a door or
    a neighbour) become plain solid walls. The engine drew the lower and upper half of such a wall separately and
    lost one of them from close by (MAP29B's first room: a view out of the map)."""
    import heretic_progress as hp
    import nodebuild
    m = hp.Map(part)
    lines = [list(l) for l in m.lines]
    used = {m.side_sec(sd) for l in lines if l[3] for sd in l[5:] if sd != 0xFFFF}
    shut = {s for s, x in enumerate(m.secs) if x[0] >= x[1] and not x[6] and s not in used}
    sd = bytearray(part['SIDEDEFS'])
    none = b'-\0\0\0\0\0\0\0'
    out, n = [], 0
    for l in lines:
        s1, s2 = m.side_sec(l[5]), None if l[6] == 0xFFFF else m.side_sec(l[6])
        if s2 is None or (s1 in shut) == (s2 in shut):
            out.append(l)
            continue
        keep, room = (l[6], s2) if s1 in shut else (l[5], s1)
        if m.secs[room][3].startswith(b'F_SKY'):             # low walls under the open sky: seen over
            out.append(l)
            continue
        tex = [bytes(sd[keep * 30 + o:keep * 30 + o + 8]) for o in (20, 12, 4)]
        tex = next((t for t in tex if t.rstrip(b'\0') not in (b'', b'-')), None)
        if tex is None:
            out.append(l)
            continue
        sd[keep * 30 + 4:keep * 30 + 28] = none + none + tex
        v1, v2 = (l[1], l[0]) if s1 in shut else (l[0], l[1])
        out.append([v1, v2, (l[2] & ~0x04) | 0x01, 0, 0, keep, 0xFFFF])
        n += 1
    if not n:
        return part
    st[(pn, 'walls made solid')] += n
    lumps = {k: v for k, v in part.items() if k in ('THINGS', 'SECTORS', 'VERTEXES')}
    lumps['SIDEDEFS'] = bytes(sd)
    lumps['LINEDEFS'] = b''.join(struct.pack('<7H', *l) for l in out)
    return {k: v for k, v in nodebuild.build(lumps).items() if not k.startswith('_')}


def _live_teleports(part, st, pn):
    """Teleporters whose destination lies in another part of the map lead to the part's start instead (MAP29B's
    lava pit had no other way out)."""
    import heretic_progress as hp
    m = hp.Map(part)
    dest = {}
    for x, y, a, t, f in m.things:
        if t == 14 and m.sector_at(x, y) is not None:
            dest[m.secs[m.sector_at(x, y)][6]] = (x, y)
    start = next(((x, y) for x, y, a, t, f in m.things if t == 1), None)
    dead = [i for i, l in enumerate(m.lines) if l[3] in (39, 97) and l[4] not in dest]
    if not dead or not dest or start is None:
        return part
    tag = min(dest, key=lambda g: (dest[g][0] - start[0]) ** 2 + (dest[g][1] - start[1]) ** 2)
    ld = bytearray(part['LINEDEFS'])
    for i in dead:
        struct.pack_into('<H', ld, i * 14 + 8, tag)
    st[(pn, 'teleporters led back')] += len(dead)
    return dict(part, LINEDEFS=bytes(ld))


def split_inmost(red):
    """MAP14 cut by hand. The searched cut ran through a hidden lift in the moat: part 2 began in the moat with no way
    out, and the big doors of part 1 opened on walls. Here part 1 is the whole key hunt (castle, blue key court, temple,
    red key, red door) and ends just past the bars that the red door's switch lowers, on the only way to the exit
    temple. Part 2 is that temple. Nobody ever has to go back."""
    import heretic_progress as hp
    import heretic_split as hs
    red = _plain_lines(red, {10, 12})
    m = hp.Map(red)
    temple = set(range(78, 97)) | {99, 100, 101, 102, 103, 105} | set(range(109, 125)) | {110, 128}
    gone = {15, 126, 30, 98, 97, 55, 111, 110}         # window and lifts through the wall between the two
    unreached = set(range(len(m.secs))) - hp.check(m)['reach']
    bars = {107, 108}                                   # in the corridor (81), right behind the way in (104)
    # ---- part 1: the corridor's first 32 units with the bars become their own sector, then the exit
    lumps = dict(red)
    secs, verts = bytearray(red['SECTORS']), bytearray(red['VERTEXES'])
    sides, lines = bytearray(red['SIDEDEFS']), bytearray(red['LINEDEFS'])
    porch, out = len(m.secs), len(m.secs) + 1
    secs += secs[81 * 26:82 * 26] * 2
    for s in (porch, out):                              # easy to spot: a red pad in bright light ...
        secs[s * 26 + 4:s * 26 + 12] = b'GATE01\0\0'
        struct.pack_into('<h', secs, s * 26 + 20, 208)
    for s in {porch, out} | bars:                       # under a roof: sky showed over the back wall
        struct.pack_into('<h', secs, s * 26 + 2, 248)
        secs[s * 26 + 12:s * 26 + 20] = secs[104 * 26 + 12:104 * 26 + 20]
    struct.pack_into('<h', secs, 104 * 26 + 2, 248)     # ... and an EXIT sign (32 x 16) over the way in
    v0 = len(m.verts)
    for x, y in ((2976, 640), (3072, 640), (3072, 608), (2976, 608)):
        verts += struct.pack('<hh', x, y)
    va, vb = m.verts.index((2976, 688)), m.verts.index((3072, 688))
    wall = None
    for i, (v1, v2, fl, sp, tg, s1, s2) in enumerate(m.lines):
        if s2 == 0xFFFF:
            continue
        a, b = m.side_sec(s1), m.side_sec(s2)
        if {a, b} == {81, 104} or (81 in (a, b) and bars & {a, b}):
            struct.pack_into('<H', sides, (s1 if a == 81 else s2) * 30 + 28, porch)
        elif 81 in (a, b) and wall is None and 109 in (a, b):
            wall = bytes(sides[s1 * 30:s1 * 30 + 30])
    tex = next(bytes(sides[s1 * 30 + 20:s1 * 30 + 28]) for v1, v2, fl, sp, tg, s1, s2 in m.lines
               if s2 == 0xFFFF and m.side_sec(s1) == 81)

    def side(sector, mid):
        sides.extend(struct.pack('<hh8s8s8sH', 0, 0, b'-', b'-', mid, sector))
        return len(sides) // 30 - 1

    def line(a, b, front, back=None):                   # front = the right-hand side of a -> b
        s1 = side(front, tex if back is None else b'-')
        s2 = 0xFFFF if back is None else side(back, b'-')
        lines.extend(struct.pack('<HHHHHHH', a, b, 1 if back is None else 4, 0, 0, s1, s2))
    w, e, se, sw = v0, v0 + 1, v0 + 2, v0 + 3
    line(vb, e, porch)
    line(w, va, porch)
    line(e, w, porch, out)
    line(e, se, out)
    line(se, sw, out)
    line(sw, w, out)
    va, vb = m.verts.index((3072, 704)), m.verts.index((2976, 704))
    i = next(i for i, l in enumerate(m.lines) if l[:2] == (va, vb))
    s1, s2 = m.lines[i][5:]
    assert m.side_sec(s2) == 104 and m.secs[m.side_sec(s1)][1] == 264
    v0 = len(verts) // 4
    verts += struct.pack('<4h', 3040, 704, 3008, 704)
    struct.pack_into('<H', lines, i * 14 + 2, v0)       # 32 units of wall, the sign, 32 units of wall
    for k, (a, b) in enumerate(((v0, v0 + 1), (v0 + 1, vb)), 1):
        two = []
        for s, x in ((s1, 32 * k), (s2, 64 - 32 * k)):
            sides += sides[s * 30:s * 30 + 30]
            struct.pack_into('<h', sides, len(sides) - 30, struct.unpack_from('<h', sides, s * 30)[0] + x)
            two.append(len(sides) // 30 - 1)
        fl = m.lines[i][2]
        if k == 1:
            sides[two[0] * 30:two[0] * 30 + 12] = struct.pack('<hh8s', 0, 0, b'EXIT')
            fl |= 8                                     # the picture starts at the ceiling
        lines += struct.pack('<HHHHHHH', a, b, fl, 0, 0, *two)
    struct.pack_into('<h', sides, s2 * 30, struct.unpack_from('<h', sides, s2 * 30)[0] + 64)
    hall, lit = m.side_sec(s1), len(secs) // 26         # and a pool of light under the sign, 16 units deep
    secs += secs[hall * 26:hall * 26 + 26]
    struct.pack_into('<hHH', secs, lit * 26 + 20, 224, 0, 0)
    sign = len(lines) // 14 - 2                         # its front side faces the hall
    struct.pack_into('<H', sides, struct.unpack_from('<H', lines, sign * 14 + 10)[0] * 30 + 28, lit)
    verts += struct.pack('<4h', 3040, 720, 3008, 720)
    line(v0, v0 + 2, hall, lit)
    line(v0 + 2, v0 + 3, hall, lit)
    line(v0 + 3, v0 + 1, hall, lit)
    lumps.update(SECTORS=bytes(secs), VERTEXES=bytes(verts), SIDEDEFS=bytes(sides), LINEDEFS=bytes(lines))
    m1 = hp.Map(lumps)
    keep = (set(range(len(m.secs))) - temple - gone - unreached) | {104, porch, lit} | bars
    one, _ = hs.make_part(lumps, m1, keep, [(porch, out)])
    # ---- part 2: starts just past the bars, which are down, with both keys at hand. The way out of its moat was round
    # through part 1: a piece of the entrance walkway becomes a lift that Use calls from the moat on either side
    red = _walkway_lift(red, m, 81, {109: 2976, 80: 3072}, 564, 500, 10)
    lift = len(m.secs)
    m = hp.Map(red)
    two, _ = hs.make_part(red, m, (temple | bars | {104, 125, 127, lift}) - gone - {103, 104, 105},
                          start=(3024, 624, 270), give_keys=('blue', 'red'), earlier=keep)
    return [one, two]


def _walkway_lift(l, m, walk, moats, y1, y0, tag):
    """The stretch y0..y1 of a north-south walkway (sector walk, between the moats {sector: x of the shared line})
    becomes a sector of its own with this tag, and Use on its sides from the moat (62) works it."""
    secs, verts = bytearray(l['SECTORS']), bytearray(l['VERTEXES'])
    sides, lines = bytearray(l['SIDEDEFS']), bytearray(l['LINEDEFS'])
    new = len(m.secs)
    s = bytearray(secs[walk * 26:walk * 26 + 26])
    struct.pack_into('<HH', s, 22, 0, tag)
    secs += s
    corner = {}
    for x in sorted(moats.values()):
        for y in (y0, y1):
            corner[x, y] = len(verts) // 4
            verts += struct.pack('<hh', x, y)

    def side(old, sector):
        sides.extend(sides[old * 30:old * 30 + 28] + struct.pack('<H', sector))
        return len(sides) // 30 - 1
    for moat, x in moats.items():
        i = next(i for i, (v1, v2, fl, sp, tg, a, b) in enumerate(m.lines) if b != 0xFFFF and m.side_sec(a) == moat
                 and m.side_sec(b) == walk and m.verts[v1][0] == m.verts[v2][0] == x
                 and min(m.verts[v1][1], m.verts[v2][1]) <= y0 and max(m.verts[v1][1], m.verts[v2][1]) >= y1)
        v1, v2, fl, sp, tg, a, b = m.lines[i]
        first, last = (y1, y0) if m.verts[v1][1] > m.verts[v2][1] else (y0, y1)
        p, q = corner[x, first], corner[x, last]
        struct.pack_into('<H', lines, i * 14 + 2, p)
        lines += struct.pack('<HHHHHHH', p, q, fl, 62, tag, side(a, moat), side(b, new))
        lines += struct.pack('<HHHHHHH', q, v2, fl, sp, tg, side(a, moat), side(b, walk))
    xa, xb = sorted(moats.values())
    plain = next(b for v1, v2, fl, sp, tg, a, b in m.lines if b != 0xFFFF and m.side_sec(b) == walk)
    for y, front, back in ((y1, new, walk), (y0, walk, new)):       # west to east: the right-hand side is south
        lines += struct.pack('<HHHHHHH', corner[xa, y], corner[xb, y], 4, 0, 0, side(plain, front), side(plain, back))
    return dict(l, SECTORS=bytes(secs), VERTEXES=bytes(verts), SIDEDEFS=bytes(sides), LINEDEFS=bytes(lines))


def _plain_lines(l, tags):
    """The map without the line specials that work these tags."""
    b = bytearray(l['LINEDEFS'])
    for j in range(0, len(b), 14):
        if struct.unpack_from('<H', b, j + 8)[0] in tags:
            struct.pack_into('<HH', b, j + 6, 0, 0)
    return dict(l, LINEDEFS=bytes(b))


def split_map(name, red, max_parts=3, seeds_max=40):
    """Over-limit map -> [part lumps] (play order) with the Heretic splitter (heretic_split.py: seams at
    doors/narrow links, each part ends in an exit to the next, keys carried over), or None. The best-scoring
    plan whose parts all fit wins; it is cached per map input (build/doom2/splits/<name>.pkl)."""
    import hashlib
    import pickle
    import heretic_progress as hp
    import heretic_split as hs
    import heretic_splitplan as sp
    import nodebuild
    key = hashlib.sha1(b''.join(red[k] for k in ('THINGS', 'LINEDEFS', 'SIDEDEFS', 'VERTEXES', 'SECTORS'))).hexdigest()
    if name in HAND_SPLITS and not key.startswith(HAND_SPLITS[name][0]):
        raise SystemExit(f'{name}: not the map its cut was made for ({key[:10]})')
    if name in HAND_SPLITS:
        parts = globals()[HAND_SPLITS[name][1]](red)
        print(f'{name}: cut by hand, {[counts(p) for p in parts]}')
        assert all(fits(p) for p in parts), f'{name}: too big'
        return parts
    cache = os.path.join(SPLITS, f'{name}.pkl')
    if os.path.exists(cache):
        d = pickle.load(open(cache, 'rb'))
        if d.get('key') == key:
            print(f'{name}: split cached ({len(d["parts"])} parts)')
            return d['parts']
    pick = SPLIT_PICKS.get(name)
    if pick and not key.startswith(pick[0]):
        print(f'{name}: the map is not the one its split was chosen for, searching again')
        pick = None
    m = hp.Map(red)
    full = hp.check(m)
    w, doors = hs.seam_weights(m)
    for nparts in [pick[1]] if pick else range(2, max_parts + 1):
        best = None
        cands = sp.door_seeds(m, full, nparts) + sp.seeds(m, full, w, nparts)
        for i, lab in enumerate(cands[:seeds_max]):
            if pick and i != pick[2]:
                continue
            ok, infos = hs.plan_parts(red, m, lab, nparts, full['order'], doors, free=full['free'])
            if not ok:
                continue
            infos = hs.top_up(red, m, full, infos)
            covered = set().union(*[inf['reach_orig'] for inf in infos])
            missing = full['reach'] - covered
            keys_all = set().union(*[set(inf['keys_out']) for inf in infos])
            if keys_all != full['keys'] or len(missing) > 0.10 * len(full['reach']):
                continue
            sets = [set(inf['sectors']) for inf in infos]
            overlap = sum(len(S) for S in sets) - len(set().union(*sets))
            score = sum(sp.boundary(w, S) for S in sets) / 2 + sp.OVERLAP_COST * overlap + 150 * len(missing)
            if best and score >= best[0]:
                continue
            parts, good_all = [], True
            for k, inf in enumerate(infos):
                earlier = set().union(*[x['sectors'] for x in infos[:k]]) if k else set()
                good, new = hs.build_part(red, m, inf['sectors'], inf['exit_pair'], inf['start'], inf['keys_in'],
                                          earlier)
                if k:
                    ds = hs.door_start(red, m, infos[k - 1], new, earlier)
                    if ds:
                        good, new = ds
                part = nodebuild.build({x: v for x, v in new['lumps'].items() if not x.startswith('_')})
                good_all &= bool(good) and fits(part)
                parts.append(part)
            print(f'{name}: {nparts} parts, seed {i}: score {score:.0f} missing {len(missing)} '
                  f'{[counts(p) for p in parts]} {"OK" if good_all else "no"}', flush=True)
            if good_all:
                best = (score, parts)
        if best:
            os.makedirs(SPLITS, exist_ok=True)
            pickle.dump({'key': key, 'parts': best[1]}, open(cache, 'wb'))
            return best[1]
    return None


def report(maps):
    import heretic_reduce as hr
    import nodebuild
    doomify_heretic_tools()
    for pc in maps:
        lumps, stats = convert(pc)
        raw = counts(lumps)
        built = nodebuild.build(lumps)
        red, rep = hr.reduce_map(built)
        after = counts(red)
        over = {k: v for k, v in after.items() if v > LIMITS[k]}
        print(f'MAP{pc:02d} ({PSX_MAPS[pc][1]}): raw {raw} -> reduced {after}'
              f'{"  OVER " + str(over) if over else "  fits"}')
        print(f'   merged {rep["merged"]} flattened {rep["flattened"]} voided {rep["voided"]}, '
              f'things moved {rep["things_moved"]} dropped {rep["things_dropped"]}')
        for k in ('note', 'thing_dropped'):
            if stats[k]:
                print(f'   {k}: {dict(stats[k])}')
        unsup = {k: v for k, v in stats['special'].items() if k[1] == 0}
        if unsup:
            print(f'   specials -> 0: {unsup}')


# ------------------------------------------------------------------------------------- episode WAD
PC_WAD = os.path.join(ROOT, 'Doom II', 'DOOM2.WAD')
MAP_LUMPS = ('THINGS', 'LINEDEFS', 'SIDEDEFS', 'VERTEXES', 'SEGS', 'SSECTORS', 'NODES', 'SECTORS', 'REJECT',
             'BLOCKMAP')
EPISODE_SKY = {2: 'SKY2', 3: 'SKY3'}


def episode_wad(ep):
    return os.path.join(ROOT, 'build', 'doom2', f'DOOM2_E{ep}.WAD')


class Quant:
    """RGB -> nearest PLAYPAL index (cached per colour)."""

    def __init__(self, playpal):
        import numpy as np
        self.np = np
        self.pal = np.array([tuple(playpal[i * 3:i * 3 + 3]) for i in range(256)], float)
        self.cache = {}

    def __call__(self, rgb):
        c = self.cache.get(rgb)
        if c is None:
            d = ((self.pal - rgb) ** 2 * (0.30, 0.59, 0.11)).sum(1)
            c = self.cache[rgb] = int(d.argmin())
        return c


def png_indices(data, q, size=None):
    """PNG -> rows of PLAYPAL indices (-1 = see-through)."""
    from PIL import Image
    import io
    im = Image.open(io.BytesIO(data)).convert('RGBA')
    if size and im.size != size:
        im = im.resize(size, Image.LANCZOS)
    w, h = im.size
    px = im.load()
    return [[(q(px[x, y][:3]) if px[x, y][3] >= 128 else -1) for x in range(w)] for y in range(h)]


def encode_patch(rows):
    """Doom patch (one post per opaque run; runs split at 128 rows for tall-patch safety)."""
    h, w = len(rows), len(rows[0])
    cols = []
    for x in range(w):
        c = bytearray()
        y = 0
        while y < h:
            if rows[y][x] < 0:
                y += 1
                continue
            s = y
            while y < h and rows[y][x] >= 0 and y - s < 128:
                y += 1
            c += bytes([s, y - s, 0]) + bytes(rows[k][x] for k in range(s, y)) + b'\0'
        cols.append(bytes(c) + b'\xff')
    head = struct.pack('<hhhh', w, h, 0, 0)
    off = 8 + 4 * w
    tab, body = bytearray(), bytearray()
    for c in cols:
        tab += struct.pack('<I', off + len(body))
        body += c
    return head + bytes(tab) + bytes(body)


# The PSX team swapped or left out monsters their engine lacked (Arch-viles, Mancubi, spectres, ...).
# PSX map -> its shift from the PC map (0,0 unless listed)
PC_SHIFT = {20: (-2176, 1921), 24: (0, 64), 28: (-896, 1792)}
MONSTER_SIZE = {3004: (20, 56), 9: (20, 56), 65: (20, 56), 3001: (20, 56), 3002: (30, 56), 58: (30, 56),
                3006: (16, 56), 3005: (31, 56), 69: (24, 64), 3003: (24, 64), 68: (64, 64), 71: (31, 56),
                66: (20, 56), 67: (48, 64), 64: (20, 56), 16: (40, 110), 7: (128, 100)}


def _open_spot(m, segs, x, y, r, h):
    """Is (x, y) inside the map, clear of its solid walls by most of the radius, with headroom h?"""
    odd = False
    for (x1, y1), (x2, y2), solid in segs:
        if not solid:
            continue
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            odd = not odd
        dx, dy = x2 - x1, y2 - y1
        t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / float(dx * dx + dy * dy or 1)))
        if (x1 + t * dx - x) ** 2 + (y1 + t * dy - y) ** 2 < (r * .8) ** 2:
            return False
    s = m.secs[m.sector_at(x, y)] if odd else None
    return bool(s) and s[1] - s[0] >= h


def restore_pc_monsters(pc_map, parts, st):
    """Monsters as in the PC map: a PSX monster on a PC monster's spot becomes that monster (type and
    skills); PC monsters whose type the PSX map lacks altogether are added where the spot exists."""
    import heretic_progress as hp
    T = [t for t in dm._map(PC_WAD, f'MAP{pc_map:02d}')[0] if t[3] in MONSTER_SIZE and not t[4] & 16]
    ox, oy = PC_SHIFT.get(pc_map, (0, 0))
    reach = 40 if (ox, oy) != (0, 0) else 8
    psx = [[pn, j, *struct.unpack_from('<hhhHH', p['THINGS'], j)] for pn, p in parts.items()
           for j in range(0, len(p['THINGS']), 10)]
    psx = [q for q in psx if q[5] in MONSTER_SIZE and not q[6] & 16]
    had = {q[5] for q in psx}
    things = {pn: bytearray(p['THINGS']) for pn, p in parts.items()}
    pairs = sorted(((t[0] + ox - q[2]) ** 2 + (t[1] + oy - q[3]) ** 2, t[3] != q[5], i, k)
                   for i, t in enumerate(T) for k, q in enumerate(psx)
                   if abs(t[0] + ox - q[2]) <= reach and abs(t[1] + oy - q[3]) <= reach)
    used_t, used_q = set(), set()
    for _, differs, i, k in pairs:
        if i in used_t or k in used_q:
            continue
        used_t.add(i)
        used_q.add(k)
        if differs:
            pn, j = psx[k][:2]
            struct.pack_into('<HH', things[pn], j + 6, T[i][3], T[i][4])
            st[f'{psx[k][5]}->{T[i][3]}'] += 1
    geo = {}
    for pn, p in parts.items():
        V = [struct.unpack_from('<hh', p['VERTEXES'], k) for k in range(0, len(p['VERTEXES']), 4)]
        L = [struct.unpack_from('<HHHHHHH', p['LINEDEFS'], k) for k in range(0, len(p['LINEDEFS']), 14)]
        geo[pn] = (hp.Map(p), [(V[l[0]], V[l[1]], l[6] == 0xFFFF) for l in L])
    for i, t in enumerate(T):
        if i in used_t or t[3] in had:
            continue
        x, y = t[0] + ox, t[1] + oy
        for pn in parts:
            if _open_spot(*geo[pn], x, y, *MONSTER_SIZE[t[3]]):
                things[pn] += struct.pack('<hhhHH', x, y, t[2], t[3], t[4])
                st[f'+{t[3]}'] += 1
                break
        else:
            st[f'no room for {t[3]}'] += 1
    for pn in parts:
        parts[pn] = dict(parts[pn], THINGS=bytes(things[pn]))


def _shift_things(pc_map, parts):
    """THING_SHIFTS, on the finished parts: the splits were chosen for the maps as they were."""
    todo = dict(THING_SHIFTS.get(pc_map, {}))
    if not todo:
        return
    found = set()
    for pn, p in parts.items():
        out = b''
        for x, y, a, t, f in struct.iter_unpack('<hhHHH', p['THINGS']):
            if (x, y) in todo:
                found.add((x, y))
                if todo[x, y] is None:
                    continue
                x, y = todo[x, y]
            out += struct.pack('<hhHHH', x, y, a, t, f)
        parts[pn] = dict(p, THINGS=out)
    assert found == set(todo), f'MAP{pc_map:02d}: nothing at {set(todo) - found}'


def prepare_map(m, split):
    """The slow part of one map, in its own process: convert, reduce, split if it is over the limits.
    -> (map, reduced lumps, parts or None, what it printed)"""
    import contextlib
    import io
    import heretic_reduce as hr
    import nodebuild
    doomify_heretic_tools()
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        lumps, stats = convert(m)
        if m in PC_MAPS:                  # small, and doom2_icon looks sectors up by tag: as it is
            red = {k: v for k, v in nodebuild.build(lumps).items() if not k.startswith('_')}
            rep = dict(merged=0, flattened=0, voided=0)
        else:
            red, rep = hr.reduce_map(nodebuild.build(lumps))
        print(f'MAP{m:02d}: {counts(red)}, merged {rep["merged"]} flattened {rep["flattened"]} voided {rep["voided"]}')
        got = split_map(f'MAP{m:02d}', red) if split and not fits(red) else None
    return m, red, got, text.getvalue()


def build_wad(ep, maps, split=True):
    import concurrent.futures
    import heretic_art as H
    doomify_heretic_tools()
    pc = H.Wad(PC_WAD)
    pctex = H.textures(pc)
    q = Quant(pc.by['PLAYPAL'])
    z = zipfile.ZipFile(os.path.join(CE_DIR, ZIPS['CE']))
    # ---- maps
    out_maps, used_tex, used_flats, skipped, split_of = {}, set(), set(), [], {}
    stats_split = collections.Counter()
    with concurrent.futures.ProcessPoolExecutor(max(1, min(len(maps), (os.cpu_count() or 2) - 2))) as ex:
        ready = list(ex.map(prepare_map, maps, [split] * len(maps)))
    for m, red, got, text in ready:
        print(text, end='', flush=True)
        c = counts(red)
        if fits(red):
            parts = {f'MAP{m:02d}': red}
        else:
            if not got:
                skipped.append((m, c))
                continue
            parts = {f'MAP{m:02d}{"ABC"[k]}': p for k, p in enumerate(got)}
            split_of[f'MAP{m:02d}'] = list(parts)
            for pn in parts:
                parts[pn] = _seam_texture(parts[pn])
            _drop_repeats(parts, stats_split)
            for pn in list(parts)[1:]:
                parts[pn] = _face_open(parts[pn], stats_split, pn)
            for pn in parts:
                parts[pn] = _solid_shut(_live_teleports(parts[pn], stats_split, pn), stats_split, pn)
        st_mon = collections.Counter()
        if m not in PC_MAPS:
            restore_pc_monsters(m, parts, st_mon)
            _shift_things(m, parts)
        print(f'   MAP{m:02d} monsters from the PC map: {dict(st_mon)}')
        for pn, p in parts.items():
            out_maps[pn] = p
            sd = p['SIDEDEFS']
            for j in range(0, len(sd), 30):
                for o in (4, 12, 20):
                    used_tex.add(sd[j + o:j + o + 8].rstrip(b'\0').decode('ascii', 'replace').upper())
            se = p['SECTORS']
            for j in range(0, len(se), 26):
                for o in (4, 12):
                    used_flats.add(se[j + o:j + o + 8].rstrip(b'\0').decode('ascii', 'replace').upper())
    used_tex.discard('-')
    # ---- textures: every PSX texture as a one-patch texture; PC ones whose PSX copy is padded stay PC
    psx = {n.split('/')[-1][:-4].upper(): n for n in z.namelist()
           if n.startswith('textures/psxtc/') and n.endswith('.png')}
    patches, texdefs, kept_pc = [], collections.OrderedDict(), []
    for i, (name, path) in enumerate(sorted(psx.items())):
        rows = png_indices(z.read(path), q)
        h, w = len(rows), len(rows[0])
        if name in pctex and (pctex[name][0], pctex[name][1]) != (w, h) and h == 128 and pctex[name][1] < 128:
            kept_pc.append(name)
            continue
        pn = f'PXT{i:05d}'
        patches.append((pn, encode_patch(rows)))
        texdefs[name] = (w, h, [(0, 0, pn)])
    for name, d in pctex.items():
        texdefs.setdefault(name, d)
    psxf = {n.split('/')[-1][:-4].upper(): n for n in z.namelist() if n.startswith('flats/') and n.endswith('.png')}
    for name in sorted(used_tex - set(texdefs)):        # GZDoom lets a flat be a wall texture
        if name in psxf:
            pn = f'PXF{len(patches):05d}'
            patches.append((pn, encode_patch(png_indices(z.read(psxf[name]), q, (64, 64)))))
            texdefs[name] = (64, 64, [(0, 0, pn)])
    sky = EPISODE_SKY.get(ep)
    if sky:
        texdefs['SKY1'] = pctex[sky]
    missing = sorted(n for n in used_tex if n not in texdefs)
    from_pc = sorted(n for n in used_tex if n in pctex and (n not in psx or n in kept_pc))
    if stats_split:
        print('split parts, repeated things dropped:', dict(stats_split))
    print(f'textures: {len(used_tex)} used ({len(used_tex) - len(from_pc) - len(missing)} PSX, '
          f'{len(from_pc)} PC: {from_pc}), missing {missing}')
    # TEXTURE1 + PNAMES
    pnames = []
    pidx = {}
    for name, (w, h, pl) in texdefs.items():
        for _, _, pn in pl:
            if pn not in pidx:
                pidx[pn] = len(pnames)
                pnames.append(pn)
    PN = struct.pack('<I', len(pnames)) + b''.join(n.encode('ascii')[:8].ljust(8, b'\0') for n in pnames)
    entries = []
    for name, (w, h, pl) in texdefs.items():
        e = name.encode('ascii')[:8].ljust(8, b'\0') + struct.pack('<IhhIH', 0, w, h, 0, len(pl))
        for x, y, pn in pl:
            e += struct.pack('<hhHHH', x, y, pidx[pn], 0, 0)
        entries.append(e)
    off = 4 + 4 * len(entries)
    T1 = bytearray(struct.pack('<I', len(entries)))
    body = bytearray()
    for e in entries:
        T1 += struct.pack('<I', off + len(body))
        body += e
    T1 = bytes(T1 + body)
    # ---- flats
    flats = {}
    for name in sorted(psxf):
        rows = png_indices(z.read(psxf[name]), q, (64, 64))
        flats[name] = bytes(max(0, c) for row in rows for c in row)
    print(f'flats: {len(used_flats)} used, {len(used_flats & set(psxf))} PSX, '
          f'not found {sorted(n for n in used_flats - set(psxf) if n not in pc.by)}')
    # ---- write: DOOM2.WAD order, maps/texture lumps replaced, PSX flats before F_END, patches at the end
    out, cur = [], None
    for nm, d in pc.lumps:
        if nm in out_maps:
            cur = nm
            out.append((nm, b''))
            continue
        if nm in split_of:                    # a split map: its parts in place of it
            cur = 'skip'
            for pn in split_of[nm]:
                out.append((pn, b''))
                out += [(x, out_maps[pn][x]) for x in MAP_LUMPS]
            continue
        if cur == 'skip' and nm in MAP_LUMPS:
            continue
        if cur and nm in MAP_LUMPS:
            out.append((nm, out_maps[cur][nm]))
            continue
        cur = None
        if nm == 'TEXTURE1':
            d = T1
        elif nm == 'PNAMES':
            d = PN
        elif nm in flats:
            d = flats.pop(nm)
        elif nm == 'F_END':
            out += sorted(flats.items())
        out.append((nm, d))
    out += [('PP_START', b'')] + patches + [('PP_END', b'')]
    path = episode_wad(ep)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'IWAD' + struct.pack('<II', len(out), 0))
        dirent = []
        for nm, d in out:
            dirent.append((f.tell(), len(d), nm))
            f.write(d)
        doff = f.tell()
        for o, s, nm in dirent:
            f.write(struct.pack('<II8s', o, s, nm.encode('ascii')[:8]))
        f.seek(8)
        f.write(struct.pack('<I', doff))
    import json
    json.dump({'maps': list(out_maps)}, open(path[:-4] + '.json', 'w'))
    print(f'-> {path}: maps {list(out_maps)}; left out (over the limits, to split): {skipped}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['report', 'build'])
    ap.add_argument('--episode', type=int, default=2)
    ap.add_argument('--maps', type=int, nargs='+')
    ap.add_argument('--no-split', action='store_true', help='leave over-limit maps out instead of splitting them')
    a = ap.parse_args()
    maps = a.maps or [m for m in PSX_MAPS if (12 <= m <= 20) == (a.episode == 2)]
    if a.cmd == 'report':
        report(maps)
    else:
        build_wad(a.episode, maps, split=not a.no_split)


if __name__ == '__main__':
    main()
