"""Doom II maps -> level slots.

Writes doom2-fx/HD2/DOOM/1.666/WAD.DATA/LEVELS/<slot>/<lumps> for RIPDOOM:
  THINGS    Doom II-only things -> engine types (Super Shotgun -> shotgun slot, which is the
            Super Shotgun now). Unknown -> dropped. New monsters (NEW_MONSTERS) are left out of
            RIPDOOM's input and written as finished engine records to build/doom2/extra_e<N>/<slot>.bin;
            doom2_objfix.py adds them to RIPDOOM's OBJECTS output.
  LINEDEFS  specials without an engine handler -> 0 (listed); vanilla flag bits only.
  SIDEDEFS  see-through middle textures removed from two-sided lines (the engine draws them solid).

usage: py -I tools/doom2/doom2_levels.py "Doom II/DOOM2.WAD" --fx doom2-fx [--maps MAP01 ... MAP07]
"""
import argparse
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'heretic'))
import heretic_convert as hc  # noqa: E402
import heretic_art as ha  # noqa: E402
import heretic_progress as hp  # noqa: E402

sys.path.insert(0, HERE)
import doom2_monsters as dm  # noqa: E402
import doom2_bridge
import doom2_icon as icon
import doom2_light

SLOTS = [f'E{e}M{m}' for e in (1, 2, 3) for m in range(1, 10)]
RIPDOOM_THINGS = hc.RIPDOOM_THINGS
# Doom II monsters the engine has but RIPDOOM doesn't: WAD type -> engine object type (rlobjects.i)
NEW_MONSTERS = dm.NEW_MONSTER_THINGS      # Chaingunner, Revenant, Mancubus, Arachnotron -> engine types
ENEMY_ATTR = 0xE8            # RIPDOOM's RL flag byte for enemies (WADtoRLOBJECTNUMS $00e8)
EXTRA_DIR = os.path.join('build', 'doom2', f'extra_e{dm.EPISODE}')   # one per episode: they may be built at the same time
# Fallback if a new monster ever has to go through RIPDOOM: map it to Computer Map (2026), drop real
# Computer Maps, and run doom2_objfix.py --placeholder.
D2_THINGS = {
    82: 2005,    # Super Shotgun -> chainsaw thing (the chainsaw slot holds the Super Shotgun)
    2005: 2001,  # chainsaw -> shotgun (there is no chainsaw)
    83: 2026,    # Megasphere -> the Computer Map's slot (doom2_engine: armour + health 200; maps start revealed)
    2026: None,  # Computer Map: dropped (every automap is fully revealed)
    70: 2035,    # burning barrel -> barrel
    85: 2028, 86: 2028,   # tall techno / short techno lamp -> floor lamp
}
MONSTERS = hc.MONSTER_DOOM | set(NEW_MONSTERS)
# line specials that act on their own sectors, not a tag: manual doors, exits, scrolling walls
TAGLESS = {1, 26, 27, 28, 31, 32, 33, 34, 11, 51, 52, 48}
# Doom 1.666+ "blazing" (fast) specials -> the engine's normal-speed equivalents
LINE_MAP = {
    4: 2,        # W1 door open/close (MAP10's ambush) -> W1 door open stay
    109: 2,      # W1 fast door open stay        -> W1 door open stay
    114: 63,     # SR fast door open/close       -> SR door open/close
    117: 1,      # DR fast door                  -> DR door
    120: 88,     # WR fast lift                  -> WR lift
    123: 62,     # SR fast lift                  -> SR lift
    135: 103,    # S1 fast door, red key         -> S1 door open stay (NO key check yet: engine gap)
    134: 61,     # SR fast door, red key         -> SR door open stay (no key check: engine gap)
    99: 61,      # SR fast door, blue key        -> SR door open stay (no key check)
    136: 61,     # SR fast door, yellow key      -> SR door open stay (no key check)
    115: 61,     # SR fast door open stay        -> SR door open stay
    106: 86,     # WR fast door open stay        -> WR door open stay
    141: 73,     # W1 silent crusher             -> WR crusher (starting it again is harmless)
    71: 70,      # S1 fast floor lower           -> SR fast floor lower
    # more Doom II specials the engine lacks (ENGINE_LINE_TYPES), to the nearest it has. A repeatable
    # switch becoming S1 is harmless where the effect can't be undone (floors lowered for good, doors kept
    # open). Shoot-triggered lines (no gun triggers in the engine) become switches to press.
    105: 90,     # WR fast door open/close       -> WR door open/close
    107: 75,     # WR fast door close            -> WR door close
    108: 90,     # W1 fast door open/close       -> WR door open/close
    110: 3,      # W1 fast door close            -> W1 door close
    111: 29,     # S1 fast door open/close       -> S1 door open/close
    112: 103,    # S1 fast door open stay        -> S1 door open stay
    113: 42,     # S1 fast door close            -> SR door close
    116: 42,     # SR fast door close            -> SR door close
    118: 31,     # D1 fast door open stay        -> D1 door open stay
    119: 22,     # W1 floor up to next higher    -> W1 plat up to next higher (takes the floor texture)
    128: 22,     # WR floor up to next higher    -> W1 plat up to next higher
    130: 22,     # W1 turbo floor up to next     -> W1 plat up to next higher
    121: 10,     # W1 fast lift                  -> W1 lift
    122: 21,     # S1 fast lift                  -> S1 lift
    131: 18,     # S1 turbo floor up to next     -> S1 floor up to next higher
    132: 18,     # SR turbo floor up to next     -> S1 floor up to next higher
    133: 103,    # S1 fast door, blue key        -> S1 door open stay (no key check)
    137: 103,    # S1 fast door, yellow key      -> S1 door open stay (no key check)
    45: 102,     # SR floor down to highest      -> S1 floor down to highest
    46: 103,     # G1 door open stay (shot)      -> S1 door open stay (pressed)
    47: 20,      # G1 plat up to next + texture  -> S1 plat up to next + texture (pressed)
    60: 23,      # SR floor down to lowest       -> S1 floor down to lowest
    68: 20,      # SR plat up to next + texture  -> S1 plat up to next + texture
    83: 19,      # WR floor down to highest      -> W1 floor down to highest
}
# sector types past the engine's table (rlsectors.a _RLDoSectorCode, 0-16; its light effects are all
# 'normal'): 17 = fire flicker (Doom 1.666+)
SECTOR_MAP = {17: 0}
# switches RIPDOOM can't convert -> slot of the engine's switch table (doom2_engine.SWITCH_CODE). RIPDOOM gets a
# plain line; doom2_objfix.py then writes type, tag and the usable flag from build/doom2/extra_e<N>/<slot>.lin
# PSX switch textures with the switch in the bottom half: on a wall up to 80 high, pegged to the top, it would be
# cut off (the PC texture has it in the top half), so these walls get the lower-unpegged flag
LOW_SWITCHES = ('SW1NEW33', 'SW1NEW34', 'SW1NEW39', 'SW1NEW70', 'SW1RUST', 'SW1STEEL', 'SW1METAL', 'SW1MET')
SWITCHES = {49: 49,      # S1 crusher (needs a walk-over crusher line with the same tag: its CEILINGS data)
            138: 64,     # SR lights on
            139: 65}     # SR lights off
FIXED_BUDGET = 172           # per skill: rle.i MaxRLFObjects = 180 (a little room for objects the engine adds)
FIXED_TOTAL = 245            # all skills together: RIPDOOM writes no level at all from 250 on
KEEP_FIXED = {5, 6, 13, 38, 39, 40, 8, 17, 83, 14}         # keys, backpack, cell pack, megasphere, teleport dest
MINOR_PICKUPS = (2014, 2015, 2007, 2008, 2011)             # health/armor bonus, clip, shells, stimpak
# Per-map geometry fixes for the SNES engine (no jumping/falling momentum; 24-unit steps)
MAP_FIXES = {
    # the fast stairs (line 380, type 100) and the step a switch raises (line 180, type 15) are there from the
    # start: on PC a running jump from the rising stairs to the ledge (sector 34)
    'MAP09': {'sector_floor': {87: -48, 88: -32, 89: -16, 93: -40}},
    # the trench between two 104-high rooms (72/40/72 deep, 128 wide): a PC running jump; raised to walk across
    'MAP17B': {'sector_floor': {59: 80, 60: 80, 63: 64}},
    # ledges 43 and 42 (-32) lie across the lake (-64): now a 24 step up from it instead of a PC running jump
    'MAP19B': {'sector_floor': {11: -56}},
    # the slime pit under the first bridge (112 deep, its way out lies in part 1): shallow enough to step out of
    'MAP24B': {'sector_floor': {0: -24}},
    'MAP01': {
        # rocket launcher secret: a 64x64 platform (sector 20, floor 72) in a floor-40 room had to be
        # dropped onto. Lower it to step height and make every edge the W1 "open secret" trigger.
        'sector_floor': {20: 64},
        'line_special': {239: (2, 6), 240: (2, 6), 241: (2, 6), 242: (2, 6)},
    },
}


def order_cells(src, stats):
    """BSP cells holding walls of two sectors (nearly parallel lines a few units apart, which the node
    builder could not split): put each wall before the walls behind it. The engine draws a cell's walls in
    list order, and a hidden one that comes first keeps the real wall off the screen (MAP29B). Only walls close
    together: a cell's floor is its first wall's sector, so swapping distant walls broke MAP19A's floor."""
    verts = list(struct.iter_unpack('<hh', src['VERTEXES']))
    segs = list(struct.iter_unpack('<6H', src['SEGS']))
    lines = list(struct.iter_unpack('<7H', src['LINEDEFS']))

    def sector(s):
        return struct.unpack_from('<H', src['SIDEDEFS'], lines[s[3]][5 + s[4]] * 30 + 28)[0]

    def behind(a, b):
        """a and b face the same way and a lies a few units behind b"""
        (ax, ay), (ax2, ay2), (bx, by), (bx2, by2) = (verts[v] for v in (*a[:2], *b[:2]))
        dx, dy = bx2 - bx, by2 - by
        side = [(x - bx) * dy - (y - by) * dx for x, y in ((ax, ay), (ax2, ay2))]
        return (ax2 - ax) * dx + (ay2 - ay) * dy > 0 and max(side) <= 0 and \
            -16 * (dx * dx + dy * dy) ** .5 <= min(side) < 0

    for count, first in struct.iter_unpack('<HH', src['SSECTORS']):
        left = segs[first:first + count]
        if len({sector(s) for s in left}) < 2:
            continue
        done = []
        while left:
            nxt = next((s for s in left if not any(behind(s, o) and not behind(o, s) for o in left)), left[0])
            left.remove(nxt)
            done.append(nxt)
        if done != segs[first:first + count]:
            segs[first:first + count] = done
            stats['cells_reordered'][first] += 1
    return dict(src, SEGS=b''.join(struct.pack('<6H', *s) for s in segs))


# things left out: map -> (x, y, type). MAP08: a second invulnerability sphere in the Cyberdemon and Baron room, which
# Doom II has on the easy and medium skills only; the room is known for its one invulnerability and one soul sphere.
THING_DROPS = {'MAP08': {(1952, 1888, 2022)}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('wad')
    ap.add_argument('--fx', required=True)
    ap.add_argument('--maps', nargs='+', default=dm.MAP_NAMES)
    a = ap.parse_args()
    _, lumps = hc.read_wad(a.wad)
    names = [n for n, _ in lumps]
    w = ha.Wad(a.wad)
    texs = ha.textures(w)

    for slot, m in zip(SLOTS, a.maps):
        i = names.index(m)
        src = {n: d for n, d in lumps[i + 1:i + 11]}
        stats = collections.defaultdict(collections.Counter)
        src = order_cells(doom2_bridge.add_bridges(m, src, stats), stats)
        th = bytearray()
        for j in range(0, len(src['THINGS']), 10):
            x, y, ang, t, fl = struct.unpack_from('<hhhHH', src['THINGS'], j)
            if (x, y, t) in THING_DROPS.get(m, ()):
                stats['left_out'][t] += 1
                continue
            t2 = D2_THINGS.get(t, t)
            if t2 is None or (t2 not in RIPDOOM_THINGS and t2 not in NEW_MONSTERS):
                stats['dropped'][t] += 1
                continue
            if t2 != t:
                stats['changed'][(t, t2)] += 1
            th += struct.pack('<hhhHH', x, y, ang, t2, fl)
        # test builds only: env D2_TEST_SPAWN="MAP01:64@1696,3360;71@1440,3424" adds things (all skills)
        for spec in os.environ.get('D2_TEST_SPAWN', '').split('|'):
            if spec.startswith(m + ':'):
                for item in spec[len(m) + 1:].split(';'):
                    t, xy = item.split('@')
                    x, y = map(int, xy.split(','))
                    th += struct.pack('<hhhHH', x, y, 270, int(t), 7)
                    stats['test_spawn'][int(t)] += 1
        # thin each skill to the engine's monster budget: zombiemen, then imps, shotgun guys, lost souls, demons
        for s, bit in hc.SKILLS.items():
            for victim in (3004, 3001, 9, 3006, 3002, 58):
                rows = [j for j in range(0, len(th), 10)]
                count = sum(1 for j in rows if struct.unpack_from('<H', th, j + 6)[0] in MONSTERS
                            and struct.unpack_from('<H', th, j + 8)[0] & bit
                            and not struct.unpack_from('<H', th, j + 8)[0] & 16)
                for j in reversed(rows):
                    if count <= hc.MONSTER_BUDGET:
                        break
                    t, fl = struct.unpack_from('<HH', th, j + 6)
                    if t == victim and fl & bit and not fl & 16:
                        struct.pack_into('<H', th, j + 8, fl & ~bit)
                        stats['thinned'][(s, t)] += 1
                        count -= 1
        # fixed objects (items, decorations, barrels) are capped: where a map is over, drop barrels if it has
        # crowds of them (MAP23: 213; always one of the closest pair, so they stay spread out), then
        # decorations, then minor pickups, from the end of the list. Never keys, weapons, powerups or big ammo.
        def row(j):
            return struct.unpack_from('<hhhHH', th, j)

        def fixed_rows():
            return [j for j in range(0, len(th), 10)
                    if row(j)[3] not in MONSTERS | {1, 2, 3, 4} and row(j)[4] & 7]

        def is_over():
            fl = [row(j)[4] for j in fixed_rows()]
            return len(fl) > FIXED_TOTAL or any(
                sum(1 for f in fl if f & bit and not f & 16) > FIXED_BUDGET for bit in (1, 2, 4))

        def drop(j):
            struct.pack_into('<H', th, j + 8, row(j)[4] & ~7)
            stats['fixed_thinned'][row(j)[3]] += 1
        barrels = [j for j in fixed_rows() if row(j)[3] == 2035]
        while is_over() and len(barrels) > 60:
            near = {j: sorted((row(j)[0] - row(k)[0]) ** 2 + (row(j)[1] - row(k)[1]) ** 2
                              for k in barrels if k != j)[:3] for j in barrels}
            j = min(barrels, key=lambda b: near[b])
            barrels.remove(j)
            drop(j)
        for group in (lambda t: t < 2000 and t not in KEEP_FIXED, lambda t: t in MINOR_PICKUPS):
            for j in reversed(fixed_rows()):
                if not is_over():
                    break
                if group(row(j)[3]):
                    drop(j)
        assert not is_over(), (m, 'too many fixed objects')
        th = bytearray(b''.join(th[j:j + 10] for j in range(0, len(th), 10)
                                if struct.unpack_from('<H', th, j + 8)[0] & 7
                                or struct.unpack_from("<H", th, j + 6)[0] in MONSTERS | {1, 2, 3, 4}))
        # new monsters: out of RIPDOOM's input, into finished engine records
        extra, keep = bytearray(), bytearray()
        for j in range(0, len(th), 10):
            x, y, ang, t, fl = struct.unpack_from('<hhhHH', th, j)
            if t in NEW_MONSTERS:
                if fl & 0x17 & ~0x10:                      # present at some skill
                    extra += struct.pack('<BBhh', (fl & 0x17) | ENEMY_ATTR, NEW_MONSTERS[t], x, y)
                    stats['new_monster'][t] += 1
            else:
                keep += th[j:j + 10]
        th = keep
        os.makedirs(EXTRA_DIR, exist_ok=True)
        open(os.path.join(EXTRA_DIR, slot + '.bin'), 'wb').write(bytes(extra))
        fix = MAP_FIXES.get(m, {})
        # tags that exist (sectors) and teleport tags with a destination: RIPDOOM loops forever on a tagged
        # special whose tag no sector has (split parts keep switches whose targets went to another part)
        sec_tags = {struct.unpack_from('<H', src['SECTORS'], j + 24)[0] for j in range(0, len(src['SECTORS']), 26)}
        mp_ = hp.Map(src)
        dest_tags = {mp_.secs[s][6] for s in (mp_.sector_at(x, y) for x, y, a, t, f in mp_.things if t == 14)
                     if s is not None}
        crush_tags = {struct.unpack_from('<H', src['LINEDEFS'], j + 8)[0] for j in range(0, len(src['LINEDEFS']), 14)
                      if struct.unpack_from('<H', src['LINEDEFS'], j + 6)[0] in (73, 74, 77, 141)}
        lin = bytearray()
        ld = bytearray()
        pillar = icon.PILLAR_TAG if m == 'MAP30' else None      # doom2_icon: the lift to the brain
        for j in range(0, len(src['LINEDEFS']), 14):
            v1, v2, fl, sp, tag, s1, s2 = struct.unpack_from('<HHHHHHH', src['LINEDEFS'], j)
            if j // 14 in fix.get('line_special', {}):
                sp, tag = fix['line_special'][j // 14]
                stats['map_fix'][f'line {j // 14} -> {sp}/{tag}'] += 1
            if sp in LINE_MAP:
                stats['line_changed'][(sp, LINE_MAP[sp])] += 1
                sp = LINE_MAP[sp]
            if sp and s2 == 0xFFFF and not fl & 16:
                yo, = struct.unpack_from('<h', src['SIDEDEFS'], 30 * s1 + 2)
                tex = bytes(src['SIDEDEFS'][30 * s1 + 20:30 * s1 + 28]).rstrip(b'\0').decode('latin-1')
                floor, ceil = struct.unpack_from('<hh', src['SECTORS'],
                                                 26 * struct.unpack_from('<H', src['SIDEDEFS'], 30 * s1 + 28)[0])
                if tex in LOW_SWITCHES and yo == 0 and 32 <= ceil - floor <= 80 and tex in texs:
                    fl |= 16
                    stats['switch_shown'][(j // 14, tex)] += 1
            if sp in SWITCHES and tag in sec_tags and (sp != 49 or tag in crush_tags):
                stats['switch'][sp] += 1
                lin += struct.pack('<HBB', j // 14, SWITCHES[sp], tag)
                sp = 0
            if pillar and tag == pillar and sp in (62, 140):
                stats['icon_pillar'][sp] += 1
                lin += struct.pack('<HBB', j // 14, icon.PILLAR_USE if sp == 62 else icon.PILLAR_SWITCH, tag)
                if sp == 140:
                    sp = 0
            if sp and sp not in hc.ENGINE_LINE_TYPES:
                stats['line_unsupported'][sp] += 1
                sp = 0
            if sp and sp not in TAGLESS and (tag not in sec_tags or (sp in (39, 97) and tag not in dest_tags)):
                stats['line_dangling_tag'][(sp, tag)] += 1
                sp, tag = 0, 0
            ld += struct.pack('<HHHHHHH', v1, v2, fl & 0x01FF, sp, tag, s1, s2)
        open(os.path.join(EXTRA_DIR, slot + '.lin'), 'wb').write(bytes(lin))
        # start floors that differ from what RIPDOOM is given (tag, height): doom2_objfix
        open(os.path.join(EXTRA_DIR, slot + '.flr'), 'wb').write(
            struct.pack('<Bh', pillar, icon.PILLAR_START) if pillar else b'')
        used = set()
        for j in range(0, len(src['SIDEDEFS']), 30):
            for o in (4, 12, 20):
                used.add(src['SIDEDEFS'][j + o:j + o + 8].rstrip(b'\0').decode('ascii', 'replace').upper())
        masked = {n for n in used if n in texs and dm.see_through(ha.compose(w, texs[n]))}
        out = dict(src)
        out['THINGS'], out['LINEDEFS'] = bytes(th), bytes(ld)
        sec = bytearray(src['SECTORS'])
        for k in range(len(sec) // 26):    # the engine's sector code table ends at 16 (rlsectors.a)
            t = struct.unpack_from('<H', sec, 26 * k + 22)[0]
            if t > 16:
                struct.pack_into('<H', sec, 26 * k + 22, SECTOR_MAP.get(t, 0))
                stats['sector_changed'][(t, SECTOR_MAP.get(t, 0))] += 1
        for k, h in fix.get('sector_floor', {}).items():
            struct.pack_into('<h', sec, 26 * k, h)
            stats['map_fix'][f'sector {k} floor -> {h}'] += 1
        if int(os.environ.get('D2_EPISODE', '1')) > 1:      # the PSX maps' light levels are far too low here
            for k, v in enumerate(doom2_light.relight(m, src, stats)[0]):
                struct.pack_into('<H', sec, 26 * k + 20, v)
        out['SECTORS'] = bytes(sec)
        out['SIDEDEFS'] = hc.strip_masked_midtextures(out['LINEDEFS'], src['SIDEDEFS'], masked, stats)
        lv = os.path.join(a.fx, 'HD2', 'DOOM', '1.666', 'WAD.DATA', 'LEVELS', slot)
        os.makedirs(lv, exist_ok=True)
        for ln in hc.MAP_LUMPS:
            open(os.path.join(lv, ln), 'wb').write(out[ln])
        mon = collections.Counter()
        for j in range(0, len(out['THINGS']), 10):
            t, fl = struct.unpack_from('<HH', out['THINGS'], j + 6)
            if t in MONSTERS and not fl & 16:
                for s, bit in hc.SKILLS.items():
                    if fl & bit:
                        mon[s] += 1
        for j in range(0, len(extra), 6):
            if not extra[j] & 16:
                for s, bit in hc.SKILLS.items():
                    if extra[j] & bit:
                        mon[s] += 1
        n = {k: len(src[l]) // sz for k, l, sz in (('sectors', 'SECTORS', 26), ('lines', 'LINEDEFS', 14),
                                                    ('vertexes', 'VERTEXES', 4))}
        print(f'{m} -> {slot}: {n}, monsters/skill {dict(mon)}')
        for k, v in stats.items():
            print(f'   {k}: {dict(v)}')


if __name__ == '__main__':
    main()
