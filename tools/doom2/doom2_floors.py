#!/usr/bin/env python3
"""Floors and ceilings with pictures for the Doom II cartridges (build.py; its --plain-floors leaves them out).

The same drawing code as in our enhanced SNES Doom (d1_floors.py there): the engine cuts floors into strips of
one screen row; here each strip shows a picture in perspective instead of one plain colour.

  - 8 pictures for a cartridge, 32 x 32 dots of 8 shades, two in one block of 1 KB
  - every floor of the WAD's levels belongs to one picture (its nearest neighbour), most with colours of their own:
    128 bytes (8 shades x 16 steps of light). Only lights and teleporters stay plain.
  - a sector knows its floor only by its plain colour, so every kind gets a colour number of its own
  - room: the 8 KB table of sight lines is worked out while playing

  codes   after doom2_art.py: colour numbers -> FLOORLIST (RIPDOOM writes them into the levels)
  code    before linking: pictures, tables, engine and menu (Floors: On/Off)
"""
import json
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'heretic')]
import doom2_monsters as dm  # noqa: E402
import heretic_cheats_asm as ca  # noqa: E402
import heretic_menus as hm  # noqa: E402
from heretic_hud import read_iff_rgb  # noqa: E402

FX, MARK = dm.FX, 'Doom II floors'
BIN = os.path.join(FX, 'HD3/REALITY/binaries')
SIZE, SHADES, LIGHTS = 32, 8, 16
FAR = 1024                                                      # map units; plain colour behind that
KINDS = 40                                                      # most kinds with colours of their own
# picture: floors that use it; "a=b": a gets b's colours as well; ~ = it flows
PICTURES = {1: (
    ('NUKAGE3~', 'NUKAGE1=NUKAGE3 NUKAGE2=NUKAGE3 LAVA1 LAVA2=LAVA1 LAVA3=LAVA1 LAVA4=LAVA1'),
    ('FWATER1~', 'FWATER2=FWATER1 FWATER3=FWATER1 FWATER4=FWATER1 SLIME04 SLIME01=SLIME04 SLIME02=SLIME04 SLIME03=SLIME04 '
                 'SLIME05=SLIME04 SLIME06=SLIME04 SLIME08 SLIME07=SLIME08 BLOOD3 BLOOD1=BLOOD3 BLOOD2=BLOOD3'),
    ('MFLR8_2', 'FLAT1 FLAT5_5 FLAT10 GRASS1 GRASS2 CEIL5_1 CEIL5_2 CEIL4_1 CEIL4_2=CEIL4_1 CEIL4_3 FLOOR1_1 FLAT14 RROCK15 RROCK17 '
                'RROCK18 RROCK16 RROCK13 RROCK20 FLAT5 FLOOR6_1 FLOOR6_2 CRATOP1 CRATOP2 FLOOR1_6 FLOOR7_2'),
    ('FLOOR0_5', 'FLOOR0_7 FLOOR0_6 FLAT3 FLAT18 FLAT19 FLAT23 FLAT20 FLAT9 COMP01 CEIL3_3 CEIL3_1 CEIL3_2 CEIL3_6 FLOOR5_2 FLOOR5_3 FLAT4'),
    ('FLAT5_4', 'CEIL3_5 RROCK09 RROCK10 FLOOR7_1 MFLR8_1 CEIL1_1 FLAT5_2 FLAT5_3 FLAT5_1 STEP1 STEP2'),
    ('SLIME15', 'SLIME14 SLIME16 FLOOR4_1 FLOOR4_5 FLOOR3_3'),
    ('FLOOR0_1', 'FLOOR0_3 FLOOR0_2 FLOOR4_6 FLAT1_1 FLAT1_2 FLAT1_3 FLAT8 FLOOR5_4 RROCK11 RROCK12 RROCK14'),
    ('RROCK19', 'MFLR8_3 MFLR8_4 FLOOR4_8 FLOOR5_1 FLAT5_8 DEM1_5 DEM1_6 SLIME09 SLIME10 SLIME11 SLIME12 SFLR6_1 SFLR6_4 RROCK01 RROCK05'),
), 2: (
    ('SLIME01~', 'LAVA01'),
    ('WATER01~', 'BLOOD3 BLOOD1=BLOOD3 BSLIME01 CSLIME01=BSLIME01'),
    ('ROK02', 'BRN15 BRN14 GRASS03 GRASS02 METX03 METX01 METX02 BRN02 BRN03 BRN08 BRN13 GRAY01 GRAY04 CARPET01'),
    ('GRASS01', 'MARB01'),
    ('WOODX01', 'WOODX02 GRAY06 GRAY03 BRN10 BRN11 RED STEP01 STEP02'),
    ('BRIK05', 'GRAY05 BRN04 BRN09 BRN01 MET02'),
    ('ROK07', 'ROK08 ROK04 GLOW01 BRIK06 MET01'),
    ('GRAY02', 'BRN05 MET03 CLUBTILE'),
), 3: (
    ('SLIME01~', 'LAVA01'),
    ('BLOOD3~', 'BLOOD1=BLOOD3 WATER01 BSLIME01 SLIME08'),
    ('ROK02', 'BRN02 BRN08 BRN14 BRN13 GRASS01 RROCK19 GRAY01 GRAY04 CARPET01 METX02 MFLR8_2=ROK02'),
    ('MARB01', 'SLIME13 BRN06 RROCK20 TILE09'),
    ('WOODX01', 'WOODX02 BRN10 BRN11 RED GRAY06 STEP02'),
    ('BRN05', 'BRIK05 BRIK04 GRAY05 GRAY02 BRN04 BRN01 BRN07 BRN09 MET02 SLIME15=MET02 SLIME16'),
    ('ROK01', 'ROK04 RROCK01=ROK04 RROCK08 RROCK04=ROK01 ROK05 GLOW01 GUT01 GUT02'),
    ('ROK07', 'ROK06 MET01 BRN12'),
)}
PLAIN = ('F_SKY', 'TLITE', 'GATE', 'CEIL1_2', 'CEIL1_3', 'CEIL3_4', 'GRNLITE', 'FLOOR1_7', 'FLAT2', 'FLAT22',
         'LIGHT', 'GRATE', 'STEEL')                                      # lights, teleporters
SOFTER = {'MFLR8_3': 0.5, 'BLOOD3': -1.2}                       # contrast: pebbles are only noise with all of theirs


class Wad:
    def __init__(self, path):
        d = open(path, 'rb').read()
        n, at = struct.unpack_from('<II', d, 4)
        self.lumps = []
        for k in range(n):
            a, s, name = struct.unpack_from('<II8s', d, at + 16 * k)
            self.lumps.append((name.split(b'\0')[0].decode('latin-1').upper(), d[a:a + s]))
        self.by = dict(self.lumps)

    def areas(self, maps):
        """floor or ceiling -> its share of all levels' ground (ceilings count half; without sky)"""
        out = {}
        for k, (name, _) in enumerate(self.lumps):
            if name not in maps:
                continue
            m = dict(self.lumps[k + 1:k + 11])
            v = np.frombuffer(m['VERTEXES'], '<i2').reshape(-1, 2).astype(float)
            side = [struct.unpack_from('<h', m['SIDEDEFS'], i + 28)[0] for i in range(0, len(m['SIDEDEFS']), 30)]
            size = np.zeros(len(m['SECTORS']) // 26)
            for a, b, _, _, _, r, l in np.frombuffer(m['LINEDEFS'], '<i2').reshape(-1, 7):
                c = (v[a][0] * v[b][1] - v[b][0] * v[a][1]) / 2
                if r >= 0:
                    size[side[r]] -= c
                if l >= 0:
                    size[side[l]] += c
            for s, z in enumerate(size):
                for at, w in ((4, 1), (12, 0.5)):
                    n = m['SECTORS'][26 * s + at:][:8].split(b'\0')[0].decode('latin-1').upper()
                    out[n] = out.get(n, 0) + abs(z) * w
        out = {n: a for n, a in out.items() if not n.startswith('F_SKY')}
        t = sum(out.values())
        return {n: a / t for n, a in out.items()}


def palette():
    p = struct.unpack('<256H', open(os.path.join(FX, 'HD2/REALITY2/DATA/COLOUR/BASERGB.RGB'), 'rb').read()[:512])
    return np.array([[v >> s & 31 for s in (0, 5, 10)] for v in p], float) * 255 / 31


def light_maps():
    return np.frombuffer(open(os.path.join(FX, 'HD2/REALITY2/DATA/COLOUR/COLOURMAPS'), 'rb').read(), np.uint8).reshape(-1, 256)


def empty():
    """Colour numbers without light steps (139, 168, 173, ...): Doom never uses them. They become 0, and the Super FX
    does not draw colour 0: the last picture's dots would stay there (pink floors)."""
    return np.flatnonzero((light_maps()[:32] == 0).any(0))


GREY = np.array((0.3, 0.59, 0.11))


class Flats:
    def __init__(self, wad):
        self.wad = wad
        self.pal = np.frombuffer(wad.by['PLAYPAL'][:768], np.uint8).reshape(-1, 3).astype(float)

    def __call__(self, n):
        """64 x 64 colours -> 32 x 32"""
        p = self.pal[np.frombuffer(self.wad.by[n][:4096], np.uint8)].reshape(SIZE, 2, SIZE, 2, 3).mean((1, 3))
        return (p + (p.mean((0, 1)) - p) * SOFTER.get(n, 0)).clip(0, 255)


def shades(rgb):
    """8 colours, dark to light, and each dot's number"""
    p = rgb.reshape(-1, 3)
    lum = p @ GREY
    c = np.array([p[np.argsort(lum)[int((k + 0.5) * len(p) / SHADES)]] for k in range(SHADES)])
    for _ in range(40):
        n = ((p[:, None] - c[None]) ** 2).sum(2).argmin(1)
        c = np.array([p[n == k].mean(0) if (n == k).any() else c[k] for k in range(SHADES)])
    order = np.argsort(c @ GREY)
    return c[order], np.argsort(order)[n].reshape(SIZE, SIZE)


def like(rgb, px):
    """A floor's own colours for the shades of a shared picture: the same share of its dots, from dark to light"""
    p = rgb.reshape(-1, 3)
    p = p[np.argsort(p @ GREY, kind='stable')]
    e = np.round(np.cumsum([0] + [(px == k).mean() for k in range(SHADES)]) * len(p)).astype(int)
    return np.array([p[a:max(b, a + 1)].mean(0) if a < len(p) else p[-1] for a, b in zip(e, e[1:])])


def codes():
    wad = Wad(dm.WAD)
    area, flats, pal = wad.areas(set(dm.MAP_NAMES)), Flats(wad), palette()
    left = sorted(n for n in area if not n.startswith(PLAIN))
    kinds, alias, pics = [], {}, []                             # kind: [name, picture, colours, area]
    for i, (source, rest) in enumerate(PICTURES[dm.EPISODE]):
        name = source.rstrip('~')
        colours, px = shades(flats(name))
        pics.append((name, source.endswith('~'), px))
        for word in dict.fromkeys([name] + rest.split()):
            n, _, same = word.partition('=')
            if same:
                alias[n] = same
            elif n == name or n in area or any(w.endswith('=' + n) and w.partition('=')[0] in area for w in rest.split()):
                kinds.append([n, i, colours if n == name else like(flats(n), px), area.get(n, 0)])
    for n, m in alias.items():
        for k in kinds:
            if k[0] == m:
                k[3] += area.get(n, 0)
    known = {k[0] for k in kinds} | set(alias)
    assert not [n for n in left if n not in known], ('floors without a picture', [n for n in left if n not in known])
    while len(kinds) > KINDS:                                   # the least visible difference: use a neighbour's colours
        cost = [((k[3] + 0.0005) * ((k[2] - o[2]) ** 2 @ GREY).mean() ** 0.5, a, b) for a, k in enumerate(kinds)
                for b, o in enumerate(kinds) if a != b and k[1] == o[1] and k[0] != pics[k[1]][0] and not pics[k[1]][1]]        # liquids keep their own
        c, a, b = min(cost)
        print(f'  {kinds[a][0]} uses the colours of {kinds[b][0]} ({100 * kinds[a][3]:.2f} % of the ground)')
        alias[kinds[a][0]] = kinds[b][0]
        kinds[b][3] += kinds[a][3]
        del kinds[a]

    t = [x.strip() for x in open(os.path.join(BIN, 'FLOORLIST'), encoding='latin-1').read().split('\n')]
    row = {t[i]: i + 2 for i in range(len(t) - 2) if t[i] and t[i + 1].startswith('DOOMIFF:FLOORS/')}
    plain = {int(t[row[n]]) for n in list(area) + ['F_SKY1'] if n in row and n.startswith(PLAIN)} | {0}
    # the plain colour shows far away and with the floors off: the number it had, or the one that looks most like it
    was = [int(t[row[k[0]]]) for k in kinds]
    far = ((pal[:, None] - pal[was][None]) ** 2).sum(2) ** 0.5   # colour number x kind
    far[empty()] = 1e6                                          # never a floor's colour
    # room for the descriptions (4 bytes each) in the same page: groups of numbers that no floor would like to have
    want, need = np.minimum(far.min(1), 60), len(kinds)
    for c, k in zip(was, kinds):                                # a floor's old number: the more ground, the dearer
        want[c] = min(want[c], 0) - 20 - 1500 * k[3]
    choice = None
    for _ in range(25):                                         # again, with more care for the floors that fared worst
        best = [[-1e9] * (need + 1) for _ in range(257)]
        best[1][0], back = 0, {}
        for c in range(1, 256):
            for j in range(need + 1):
                for d, g in ((c + 1, 0), (c + 4, 1)):
                    if best[c][j] < -1e8 or j + g > need or d > 256 or g and set(range(c, d)) & plain:
                        continue
                    v = best[c][j] + (want[c:d].sum() if g else 0)
                    if v > best[d][j + g]:
                        best[d][j + g], back[d, j + g] = v, (c, g)
        c, j, places = 256, need, []
        while (c, j) in back:
            d, g = back[c, j]
            if g:
                places.append(d)
            c, j = d, j - g
        assert len(places) == need
        free = set(range(1, 256)) - plain - {x + i for x in places for i in range(4)}
        code = {}
        for k in sorted(range(need), key=lambda k: -kinds[k][3]):
            code[k] = min(free, key=lambda c: far[c, k])
            free.remove(code[k])
        off = np.array([far[code[k], k] for k in range(need)])
        score = sum(off ** 2 * [0.005 + k[3] for k in kinds])
        if choice is None or score < choice[0]:
            choice = score, code, places
        for k in np.argsort(-off)[:3]:
            want[np.argsort(far[1:, k])[:4] + 1] -= 15
    _, code, places = choice
    number = {k[0]: code[i] for i, k in enumerate(kinds)}
    for n in alias:
        m = n
        while m in alias:
            m = alias[m]
        if m in number:
            number[n] = number[m]
    for n, c in number.items():
        if n in row:
            t[row[n]] = str(c)
    for f in ('FLOORLIST', 'FLOORLIST2'):
        open(os.path.join(BIN, f), 'w', newline='\n').write('\n'.join(t))
    json.dump(dict(pictures=[(n, f, px.tolist()) for n, f, px in pics], places=sorted(places),
                   kinds=[(k[0], k[1], k[2].tolist(), code[i]) for i, k in enumerate(kinds)]), open(os.path.join(BIN, 'floors.json'), 'w'))
    worst = sorted(((far[code[i], i], k[0], k[3]) for i, k in enumerate(kinds)), reverse=True)[:8]
    print('  furthest plain colours:', ', '.join(f'{n} {d:.0f} ({100 * a:.1f} %)' for d, n, a in worst))
    seen = sum(a for n, a in area.items() if n in number)
    print(f'floors: {len(pics)} pictures, {len(kinds)} kinds with own colours, {100 * seen:.1f} % of floor and ceiling covered')


def near(pal, c):
    d = (pal - c) ** 2 @ GREY
    d[empty()] = 1e6
    return int(d.argmin())


def tables():
    j, pal = json.load(open(os.path.join(BIN, 'floors.json'))), palette()
    maps = light_maps()
    pics, kinds = j['pictures'], [(n, p, np.array(c), code) for n, p, c, code in j['kinds']]
    assert not {k[3] for k in kinds} & set(empty().tolist()), 'a floor with an empty colour number'
    count = [sum(k[1] == i for k in kinds) for i in range(len(pics))]
    half = {0: [], 1: []}                                       # two pictures in a block; kinds evenly on both halves
    for i in sorted(range(len(pics)), key=lambda i: -count[i]):
        h = min((0, 1), key=lambda h: (len(half[h]) >= len(pics) // 2, sum(count[k] for k in half[h])))
        half[h].append(i)
    blocks = [np.zeros((SIZE, SIZE), np.uint8) for _ in range(len(pics) // 2)]
    page, first, texts, places, out = {0: [], 1: []}, [0] * 256, {}, list(j['places']), []
    for h in (0, 1):
        for at, i in enumerate(half[h]):
            blocks[at] |= np.array(pics[i][2], np.uint8)[::-1] << 4 * h        # row 0 is the south edge
            for n, p, colours, code in kinds:
                if p != i:
                    continue
                if not page[h] or page[h][-1][1] == 2:
                    page[h].append([np.zeros((16, 16), np.uint8), 0])
                t, second = page[h][-1]
                for s in range(SHADES):
                    for l in range(LIGHTS):
                        v = maps[2 * l][near(pal, colours[s])]
                        if h:
                            t[s + 8 * second, l] = v
                        else:
                            t[l, s + 8 * second] = v
                page[h][-1][1] += 1
                out.append((code, at, h, len(page[h]) - 1, second, pics[i][1]))
    for code, block, h, p, second, flows in out:
        first[code] = at = places.pop(0)
        p += len(page[0]) * h
        texts[at] = (f'>(RLFloorPictures+{block * 1024})', f'${0xF0 if h else 0x0F:02x}',
                     f'${(0x80 if h else 8) * second + flows:02x}', f'>(RLFloorShades+{p * 256})')
    k, table = 0, []
    while k < 256:
        if k in texts:
            assert not any(first[k:k + 4])
            table += [f'\tdc.b\t<({x})\n' for x in texts[k]]
            k += 4
        else:
            table.append(f'\tdc.b\t{first[k]}\n')
            k += 1
    colour = os.path.join(FX, 'HD2/REALITY2/DATA/COLOUR')
    open(f'{colour}/FLOORPICS', 'wb').write(b''.join(b.tobytes() for b in blocks))
    open(f'{colour}/FLOORSHADES', 'wb').write(b''.join(t.tobytes() for h in (0, 1) for t, _ in page[h]))
    with Src('rlcolour.a') as s:
        s.sub('\tdcb.b\t256,0\t\t\t\t; never page 0 (= SKY)\n',
              f'RLFloorKinds\t\t\t\t\t; {MARK}: a floor\'s plain colour -> its picture (doom2_floors.py)\n' + ''.join(table))
        s.after('\tpublic\tRLColourMaps\n', '\tpublic\tRLFloorKinds\n')
        s.after('\timage\tRLDATA:COLOUR/COLOURMAPS,(32*256),256\n',
                'RLFloorShades\n\timage\tRLDATA:COLOUR/FLOORSHADES\nRLFloorPictures\n\timage\tRLDATA:COLOUR/FLOORPICS\n')
    print(f'floors: {len(blocks) * 1024 + 256 * (len(page[0]) + len(page[1]))} bytes of pictures and colours')


class Src:
    """One source file of the tree; every edit must find its place exactly once."""

    def __init__(self, name):
        self.path = os.path.join(FX, 'HD/source', name)
        raw = open(self.path, 'rb').read().decode('latin-1')
        self.crlf, self.t, self.name = '\r\n' in raw, raw.replace('\r\n', '\n'), name

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        if kind is None:
            open(self.path, 'wb').write((self.t.replace('\n', '\r\n') if self.crlf else self.t).encode('latin-1'))

    def sub(self, old, new, n=1):
        assert self.t.count(old) == n, (self.name, self.t.count(old), old)
        self.t = self.t.replace(old, new)

    def after(self, anchor, text):
        self.sub(anchor, anchor + text)

    def before(self, anchor, text):
        self.sub(anchor, text + anchor)


def sight_lines():
    """8 KB of room: the table of the view's two edges for 1024 angles is only sines and cosines put together."""
    with Src('sightray.a') as s:
        i, j = s.t.index('SightRayTable\n', s.t.index('SECTION\tSIGHTRAY')), s.t.index('SlopeYInvTable\n', s.t.index('SECTION\tSIGHTRAY'))
        s.t = s.t[:i] + s.t[j:]
        s.sub('\tpublic\tSightRayTable\n', '')
    with Src('rlbsp.a') as s:
        i, j = s.t.index('\tibt\tr0,#^SightRayTable'), s.t.index(';\n\tmove\tr0,#<(EMBSP+2)\t\t\t; Bank of EM Data')
        s.t = s.t[:i] + f"""	ibt	r0,#^SinTable			; {MARK}: worked out (doom2_floors.py)
	romb
	move	r0,(<ViewAngle)			; Get ViewAngle
	lsr
	lsr
	lsr
	lsr
	lsr					; >>5
	lsr					; Remove lowest bit
	add	r0
	iwt	r1,#<SinTable
	to	r14
	add	r1
	iwt	r6,#$4380			; 8640*2
	getb					; R4 = Sine
	inc	r14
	to	r4
	getbh
	iwt	r1,#((256*2)-1)
	with	r14
	add	r1
	getb					; R1 = Cosine
	inc	r14
	to	r1
	getbh
	from	r4
	fmult					; R0 = Sine * 8640
	from	r1
	to	rSightLeftX			; Cosine * 8192
	asr
	with	rSightLeftX
	asr
	from	rSightLeftX
	to	rSightRightX
	add	r0
	with	rSightRightX
	add	r0
	with	rSightLeftX
	sub	r0
	from	r1
	fmult					; R0 = Cosine * 8640
	from	r4
	to	rSightLeftY			; Sine * 8192
	asr
	with	rSightLeftY
	asr
	from	rSightLeftY
	to	rSightRightY
	sub	r0
	with	rSightRightY
	sub	r0
	with	rSightLeftY
	add	r0
""" + s.t[j:]


CHOOSE = """	to	rSectorData			; Get Floor or Ceiling ({MARK}: Floors with Pictures)
	ldw	(rPlotDataPtr)
	inc	rPlotDataPtr			; Move to Next Pointer
	inc	rPlotDataPtr
	ldb	(rSectorData)			; Get PixelColour
	move	r5,r0
	move	r0,(<FloorsOn)			; Switched on?
	add	r0
	beq	_DFL5050
	nop
	iwt	r0,#<RLFloorKinds		; Is there a Picture for this Colour?
	to	r14
	add	r5
	iwt	r3,#<RLColourMaps		; R3 = Light, 0 to 31
	from	rColourMap
	to	r3
	sub	r3
	with	r3
	hib
	ibt	r0,#32				; (32: Invulnerable, plain)
	from	r3
	cmp	r0
	bcs	_DFL5050
	getb
	moves	r4,r0
	beq	_DFL5050
	nop
	iwt	r0,#<RLFloorKinds		; Its Description
	to	r14
	add	r4
	move	r6,(<ViewZ)
	from	rSectorData			; Ceiling?  (odd Address)
	lsr
	bcs	_DFL5020
	with	rSectorData			; Height of the Eyes over this Floor
	sub	#(rlsdFloorTexture-rlsdFloorHeight)
	ldw	(rSectorData)
	with	r6
	bra	_DFL5030
	sub	r0
_DFL5020
	sub	#(rlsdCeilingTexture-rlsdCeilingHeight)
	ldw	(rSectorData)			; Height of this Ceiling over the Eyes
	to	r6
	sub	r6
_DFL5030
	from	r2				; * 1/Row
	add	r2
	iwt	r4,#<_RLSlopeYInvTable
	add	r4
	ldw	(r0)
	lmult					; R0:R4 = Distance << 9
	to	r6
	sub	#{FAR}				; Too far away?
	bcs	_DFL5040
	nop
	iwt	r15,#<_DFL6100
	nop
_DFL5040
_DFL5050
	from	r5				; Plain
"""

PICTURE = """;
;	>>>   FLOOR WITH A PICTURE ({MARK})   <<<
;
_DFL6100
	lsr					; R4 = Distance * 32
	with	r4
	ror
	lsr
	with	r4
	ror
	lsr
	with	r4
	ror
	lsr
	with	r4
	ror
	to	rSectorData			; R10 = Picture
	getb
	inc	r14
	with	rSectorData
	swap
	to	r13				; R13 = Half of the Byte
	getb
	inc	r14
	getb					; R9 = Colours of the Shades
	inc	r14
	to	rColourMap
	getbh
	from	rColourMap			; R14 = does it flow?
	to	r14
	and	#1
	with	rColourMap
	sub	r14
	from	r3				; 16 Steps of Light
	lsr
	from	r13
	to	r5
	lsr
	bcc	_DFL6200			; High Half: 1 Byte a Step
	nop
	add	r0				; Low Half: 16 Bytes
	add	r0
	add	r0
	add	r0
_DFL6200
	with	rColourMap
	add	r0
	moves	r14,r14
	beq	_DFL6300
	nop
	move	r14,(<RLFrame)
_DFL6300
	move	r6,(<RLCos)			; R7 = Distance * Cos * 16
	from	r4
	to	r7
	fmult
	move	r6,(<RLSin)			; R8 = Distance * Sin * 16
	from	r4
	to	r8
	fmult
	from	r7				; R3 = Step in X (1024 = 1 Map Unit)
	to	r3
	asr
	with	r3
	asr
	with	r3
	add	r7
	from	r8				; R5 = Step in Y (128 = 1 Map Unit)
	to	r5
	asr
	with	r5
	asr
	with	r5
	add	r8
	with	r5
	asr
	with	r5
	asr
	with	r5
	asr
	with	r5
	not
	inc	r5
	move	r0,#128				; The Screen is 4 Units ahead of the Eye
	fmult
	with	r8
	add	r0
	move	r6,(<RLCos)
	move	r0,#128
	fmult
	with	r7
	add	r0
	move	r0,(<ViewX)			; R8 = X at the Middle of the Picture
	add	r14
	add	r0
	add	r0
	add	r0
	add	r0
	add	r8
	add	r0
	add	r0
	add	r0
	add	r0
	add	r0
	to	r8
	add	r0
	move	r0,(<ViewY)			; R7 = Y
	add	r0
	add	r0
	add	r0
	add	r0
	add	r7
	add	r0
	add	r0
	to	r7
	add	r0
	from	r1				; R6 = Pixels from the Middle
	to	r6
	lsr
	move	r0,(<RLMinPixX)
	with	r6
	add	r0
	ibt	r0,#(RLViewPixX/2/2)
	with	r6
	sub	r0
	from	r3
	lmult
	with	r8
	add	r4
	from	r5
	lmult
	with	r7
	add	r4
	move	r4,r13
	iwt	r6,#((32*32)-1)
	iwt	r13,#<_DFL6600
	merge					; First Dot
	lsr
	lsr
	lsr
	and	r6
	to	r14
	add	rSectorData
_DFL6600
	with	r8				; Next Place
	add	r3
	with	r7
	add	r5
	getb					; Shade -> Colour
	and	r4
	to	r14
	add	rColourMap
	merge					; Next Dot
	lsr
	lsr
	lsr
	and	r6
	getc
	to	r14
	add	rSectorData
	plot					; Draw the FloorPixels
	loop
	plot
	ibt	r8,#^RLColourMaps		; = rColourMapB for the Sky
	iwt	r13,#<_DFL5400
	iwt	r15,#<_DFL8000+1
;	to	r0				; Get #Pixels To Draw/ColourMap
	ldw	(rPlotDataPtr)

"""


def draw():
    """The strip drawer. R7 = map Y, R8 = map X of the next pixel (as parts of a picture)."""
    with Src('rldrawf.a') as s:
        i = s.t.index('_DFL5000\n') + len('_DFL5000\n')
        j = s.t.index(';\tfrom\tr0\n\tto\tr14\n\tadd\trColourMap\n', i)
        s.t = s.t[:i] + CHOOSE.replace('{MARK}', MARK).replace('{FAR}', str(FAR >> 7)) + s.t[j:]
        s.before('\tCACHEE\t_RLDrawFloorsLow\n', PICTURE.replace('{MARK}', MARK))
        # these are too far away for the short jumps now
        s.sub('\tbra\t_DFL8000+1\t\t\t; Start Drawing Floors\n', '\tiwt\tr15,#<_DFL8000+1\t\t; Start Drawing Floors\n')
        s.sub('\tbeq\t_DFL1000\t\t\t; End of FloorPlotData!\n',
              '\tbne\t_DFL8100\t\t\t; End of FloorPlotData!\n\tnop\n\tiwt\tr15,#<_DFL1000\n\tnop\n_DFL8100\n')
        s.sub('\tbne\t_DFL5000\t\t\t; No, Normal Floor/Ceiling!\n\tinc\trPlotDataPtr\n',
              '\tbeq\t_DFL7000\n\tinc\trPlotDataPtr\n\tiwt\tr15,#<_DFL5000\t\t; No, Normal Floor/Ceiling!\n\tnop\n')


def settings():
    """Floors: On/Off. The saved setting in RAM1, a copy for the Super FX in RAM7 (at the end: the HD program knows
    the places of the others)."""
    with Src('rlram1.a') as s:
        s.after('_CheatNoClip\t\tds.w\t1\t\t; Doom II: spare switch (-1 = on)\n',
                f'_FloorsOn\t\tds.w\t1\t\t; {MARK} (-1 = on)\n')
    with Src('rlram7.a') as s:
        s.before(';\n;\t* * * * * * *       RAM7 SHORT PAGE VARIABLES END', f'FloorsOn\t\tds.w\t1\t\t; {MARK}: copy of _FloorsOn\n')
    copy = '\tlda\t>_FloorsOn\n\tsta\t>FloorsOn\n'
    with Src('vars.a') as s:
        s.after('\tstz\t_CheatNoClip\n', '\tlda\t#-1\n\tsta\t_FloorsOn\n')
        s.after('\tsta\t>CheatNoClip\n', copy)
    with Src('rlplayer.a') as s:
        s.after('\tsta\t>CheatNoClip\n', copy)


def menu():
    """The pause menu's new line between Sounds and Cheats. The n and ff of On and Off sat below the 12 visible rows of the
    menu; it needs 13 now, so they move to the right edge, outside the picture."""
    import doom2_cheats as dc
    f = dc.BigFont()
    g, left, wide = f.g['E']                                    # there is no F: an E without its lowest bar
    g = g.copy()
    g[5:, 10:] = 0
    g[7:, 7:] = 0
    g[7:11, :7] = f.g['L'][0][3:7, :7]
    g[11] = 0
    g[11, 4:6] = 42
    f.g['F'] = g, left, wide
    art = os.path.join(FX, 'HD2/REALITY2/ART')
    a = dc.TOGGLE_NEW
    for name in ('MainMenu', 'CheatMenu'):
        im, px, _ = read_iff_rgb(os.path.join(art, name))
        px = px.copy()
        assert px.shape[0] == 112 and not px[a:a + 16, 224:256].any(), (name, px.shape)
        px[a:a + 16, 224:256] = px[a:a + 16, :32]
        px[a:a + 16, :32] = 0
        if name == 'MainMenu':
            y, x, text = dc.MAIN_CHEATS
            px[y - 2:a, :224] = 0
            end = f.draw(px, x, 71, 'Floors:')
            right = (end - f.gap + f.space + f.g['O'][2] + 8) // 8 * 8          # the O ends on a tile, like the others
            f.draw(px, right - 1 - f.g['O'][2], 71, 'O')
            f.draw(px, x, y + 15, text)
        hm.write_iff(os.path.join(art, name), im, px, list(im.cmap))
    with Src('rlmenus.a') as m:
        m.sub(ca.hdmatm('RLMainMenuHDMATM', 12, 'MAIN MENU'), ca.hdmatm('RLMainMenuHDMATM', 14, 'MAIN MENU'))
        m.sub('(MenuDeCompBuffer+(12*32*2)', '(MenuDeCompBuffer+(12*32*2)+56', 2)
        m.sub('(MenuDeCompBuffer+(13*32*2)', '(MenuDeCompBuffer+(13*32*2)+56', 2)
        i = m.t.index('\n_RLMainMenuData\n') + 1
        j = m.t.index('\n_RLSkillMenuData\n', i)
        s = m.t[i:j]
        for old, new in (('\tdc.b\t5\t\t\t\t\t; #Items', '\tdc.b\t6\t\t\t\t\t; #Items'),
                         ('\tdc.w\t<(_RLMMCCheats-1)', f'\tdc.w\t<(_RLMenuToggle-1)\t\t\t; {MARK} On/Off\n_RLMainMenuFloorsData\n'
                          f'\tdc.w\t\t_FloorsOn,((9*32)+{right // 8}),(125<<8)+64\n\tdc.w\t<(_RLMMCCheats-1)'),
                         ('(128<<8)+64', '(144<<8)+64')):
            assert s.count(old) == 1, old
            s = s.replace(old, new)
        m.t = m.t[:i] + s + m.t[j:]
        m.after('_RLMMCInit\n', '\tldy\t#(_RLMainMenuFloorsData-_RLMainMenuData)\t ; Floors On/Off\n\tjsr\t_RLMenuToggle2\n')
        m.sub('_RLCMCMainMenu\n\tlda\t#4\n', '_RLCMCMainMenu\n\tlda\t#5\n')


if __name__ == '__main__':
    if sys.argv[1:] == ['codes']:
        codes()
    elif sys.argv[1:] == ['menu']:
        settings()
        menu()
    elif sys.argv[1:] == ['code']:
        tables()
        sight_lines()
        draw()
    else:
        sys.exit(__doc__)
