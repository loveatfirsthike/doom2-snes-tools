"""Doom II monsters added after the Chaingunner.

One table drives everything: doom2_art.py (forward-facing frames -> ImageList), doom2_engine.py (object
types, sizes, _ObjData, _MObjData, state tables, RLMObjData, the item/message tables, projectiles and their
launchers), doom2_levels.py (WAD thing -> engine type) and doom2_objfix.py (type shift).

Engine object types follow otChainGunner (15) in this order. Stats are Doom's (health, pain chance /256,
sizes = radius*2 / height); projectile damage is about half of Doom's like the engine's own monsters
(Baron fireball 4-32 here vs Doom 8-64). Damage word = (mult<<8)|range: ((rand & range)+1)*mult.

Images: the engine has one-byte image numbers (MaxRLImages 256). The player's own sprites (never seen in
single player) alias the Zombieman's, which frees 26 images for these frames.
"""

import json as _json
import os as _os

MARK = 'Doom II'
# ---- cartridges: one episode per ROM, chosen by env D2_EPISODE (default 1) -------------------------------
#   1 Star Base   MAP01-11 (PC maps from DOOM2.WAD)                    tree doom2-fx
#   2 The City    MAP12-20 (PSX CE maps, doom2_psx.py -> DOOM2_E2.WAD)  tree doom2-fx-e2
#   3 Return to Hell MAP21-30 (PSX CE + Lost Levels)                    tree doom2-fx-e3
EPISODE = int(_os.environ.get('D2_EPISODE', '1'))
EPISODE_TITLES = {1: 'Episode 1: Star Base', 2: 'Episode 2: The City', 3: 'Episode 3: Return to Hell'}
_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..'))
FX = _os.path.join(_ROOT, 'doom2-fx' if EPISODE == 1 else f'doom2-fx-e{EPISODE}')
ROM = _os.path.join(_ROOT, 'build', 'doom2', f'DOOM2_E{EPISODE}.sfc')
if EPISODE == 1:
    WAD = _os.path.join(_ROOT, 'Doom II', 'DOOM2.WAD')
    MAP_NAMES = [f'MAP{m:02d}' for m in range(1, 12)]     # in slot order E1M1..
else:
    WAD = _os.path.join(_ROOT, 'build', 'doom2', f'DOOM2_E{EPISODE}.WAD')
    # the WAD's map markers in play order (doom2_psx.py; split parts are MAPnnA, MAPnnB, ...)
    _j = WAD[:-4] + '.json'
    MAP_NAMES = _json.load(open(_j))['maps'] if _os.path.exists(_j) else []   # (before doom2_psx.py build)
MAP_ORDER = [int(n[3:5]) for n in MAP_NAMES]          # Doom II map number per slot (parts repeat it)
MAP_SLOTS = [f'E{e}M{m}' for e in (1, 2, 3) for m in range(1, 10)][:len(MAP_NAMES)]
# Per-level engine limits, raised from Doom-FX's 205 sectors / 1118 lines / 1056 vertexes (rle.i; the tables
# sit in Super FX RAM bank $70, which had ~36 KB free). Sector numbers are single bytes everywhere (faces,
# areas, objects, door/floor/lift records), so 255 is the ceiling. RIPDOOM can't be rebuilt and bakes vertex
# RAM addresses as rlSectorData + 205*14 + 4*i into LINES and SEGS: doom2_objfix.py adds VERTEX_SHIFT.
LIMIT_SECTORS, LIMIT_LINES, LIMIT_VERTEXES = 205, 1118, 1056   # stock; raising them shrinks the renderer heap (see above)
VERTEX_SHIFT = (LIMIT_SECTORS - 205) * 14
FIRST_NEW_TYPE = 15          # otChainGunner; the monsters below follow it
CHAINGUNNER_THING = 65

# projectiles: launcher routine -> (mod label, copy of, damage, fast, die routine). The type byte (images)
# comes from the copied projectile; states are shared unless 'die' differs from the original.
PROJECTILES = {
    'RevMissile': dict(base='Missile', ot='otMissile', damage='((5<<8)|7)', fast=False,
                       die='_RLMAProjectileDie', note='rocket look, no splash (Doom: 10-80, no splash)'),
    'ManFireBall': dict(base='FireBall1', ot='otFireBall1', damage='((4<<8)|7)', fast=True,
                        die=None, note='fast fireball (Doom: 8-64)'),
    'SpiPlasma': dict(base='Plasma', ot='otPlasma', damage='((3<<8)|3)', fast=True,
                      die=None, note='plasma bolt (Doom: 5-40, rapid fire)'),
    # the Pain Elemental's fallback when movable slots run low (SOUL_LIMIT): a fireball wearing the Lost
    # Soul's bite frames, the soul's bite damage and sounds; can't be shot down, doesn't steer
    'PESoulBall': dict(base='FireBall1', ot='otFireBall1', damage='((3<<8)|7)', fast=True,
                       die='_RLMAProjectileDie', note='Lost Soul shaped fireball (soul bite 3-24)',
                       move=[(6, 'inLostSoulBite+0'), (6, 'inLostSoulBite+1')],
                       die_frames=[(6, 'inLostSoulDie+0'), (6, 'inLostSoulDie+1'), (1, 'inLostSoulDie+2')],
                       sounds=('sxLostSoulFight', 'sxLostSoulDie')),
}
# Pain Elemental: real Lost Souls while fewer than SOUL_LIMIT movable objects exist, PESoulBall above it.
# The engine refuses every birth (fireballs too) at MaxRLMObjects-8 = 92.
SOUL_LIMIT = 86

# frames: list of (group, [lumps]); group names become in<Name><Group> image tags
MONSTERS = [
    dict(name='Revenant', thing=66, health=300, pain=100, odd=40, odh=56, move='_RLMVTrooper',
         close='((4<<8)|7)', far='0',
         sounds=('sxTrooperAwake', 'sxTrooperFight', 'sxTrooperLaunch', 'sxTrooperDamage', 'sxTrooperDie'),
         frames=[('Walk', ['SKELA1D1', 'SKELC1F1']), ('Shoot', ['SKELJ1', 'SKELK1']), ('Hit', ['SKELL1']),
                 ('Die', ['SKELM0', 'SKELO0', 'SKELQ0'])],
         # punch when close, missile otherwise (Doom: separate melee/missile states)
         attack=[(10, 'Shoot', 0, None), (10, 'Shoot', 1, ('dual', '_RLEAFight', 'RevMissile')),
                 (8, 'Shoot', 0, None)]),
    dict(name='Mancubus', thing=67, die='Mancubus', health=600, pain=80, odd=96, odh=64, move='_RLMVSoldier',
         close='0', far='0',
         sounds=('sxBaronOfHellAwake', '0', 'sxBaronOfHellLaunch', 'sxBaronOfHellDamage', 'sxBaronOfHellDie'),
         frames=[('Walk', ['FATTA1', 'FATTC1']), ('Shoot', ['FATTG1', 'FATTH1']), ('Hit', ['FATTJ1']),
                 ('Die', ['FATTK0', 'FATTM0', 'FATTO0', 'FATTT0'])],
         # aim, then three volleys (Doom: 3 volleys of 2)
         attack=[(20, 'Shoot', 0, None)] + [x for _ in range(3) for x in (
             (10, 'Shoot', 1, ('shoot', 'ManFireBall')), (8, 'Shoot', 0, None))]),
    dict(name='Arachnotron', thing=68, die='Arachnotron', health=500, pain=128, odd=128, odh=64, move='_RLMVTrooper',
         close='0', far='0',
         sounds=('sxSpiderDemonAwake', '0', 'sxPlasmaLaunch', 'sxSpiderDemonDamage', 'sxSpiderDemonDie'),
         frames=[('Walk', ['BSPIA1D1', 'BSPIC1F1']), ('Shoot', ['BSPIG1', 'BSPIH1']), ('Hit', ['BSPII1']),
                 ('Die', ['BSPIJ0', 'BSPIL0', 'BSPIN0', 'BSPIP0'])],
         # aim, then a 4-bolt burst (Doom: refires while it sees the target)
         attack=[(16, 'Shoot', 0, None)] + [x for _ in range(4) for x in (
             (5, 'Shoot', 1, ('shoot', 'SpiPlasma')), (5, 'Shoot', 0, None))]),
    # floats like the Cacodemon; spits a Lost Soul (SPAWNERS); vanishes on death like the Lost Soul
    # (Doom: also 3 souls on death; not done)
    dict(name='PainElemental', thing=71, die_routine='_RLMAEnemyDie2', health=400, pain=128, odd=62, odh=56,
         move='_RLMVCacoDemon', close='0', far='0',
         sounds=('sxCacoDemonAwake', '0', '0', 'sxCacoDemonDamage', 'sxCacoDemonDie'),
         frames=[('Walk', ['PAINA1', 'PAINC1']), ('Shoot', ['PAIND1', 'PAINF1']), ('Hit', ['PAING1']),
                 ('Die', ['PAINH0', 'PAINJ0', 'PAINL0'])],
         attack=[(10, 'Shoot', 0, None), (8, 'Shoot', 1, ('shoot', 'PELostSoul')), (12, 'Shoot', 1, None)]),
    # long wind-up, then fire damage that can't miss (_RLEAVileAttack); no resurrection, no fire sprite
    dict(name='ArchVile', thing=64, health=700, pain=10, odd=40, odh=56, move='_RLMVDemon',
         close='0', far='((6<<8)|7)',
         sounds=('sxBaronOfHellAwake', '0', 'sxFireBall7Die', 'sxBaronOfHellDamage', 'sxBaronOfHellDie'),
         frames=[('Walk', ['VILEA1D1', 'VILEC1F1']), ('Shoot', ['VILEH1', 'VILEN1']), ('Hit', ['VILEQ1']),
                 ('Die', ['VILER0', 'VILEV0', 'VILEZ0'])],
         attack=[(16, 'Shoot', 0, None), (16, 'Shoot', 0, None), (16, 'Shoot', 1, None),
                 (16, 'Shoot', 1, ('call', '_RLEAVileAttack')), (20, 'Shoot', 0, None)]),
    # the Baron's moves, sounds and claw/fireball attack with Doom II's own sprites; half the SNES Baron's
    # 1200 health (Doom: 500 vs 1000)
    dict(name='HellKnight', thing=69, health=600, pain=(64 * 256 // 100), odd=48, odh=56,
         move='_RLMVBaronOfHell', close='((7<<8)|15)', far='0',
         sounds=('sxBaronOfHellAwake', 'sxBaronOfHellFight', 'sxBaronOfHellLaunch', 'sxBaronOfHellDamage',
                 'sxBaronOfHellDie'),
         frames=[('Walk', ['BOS2A1C1', 'BOS2B1D1']), ('Shoot', ['BOS2E1', 'BOS2G1']), ('Hit', ['BOS2H1']),
                 ('Die', ['BOS2I0', 'BOS2K0', 'BOS2O0'])],
         attack=[(6, 'Shoot', 0, None), (6, 'Shoot', 1, ('dual', '_RLEAFight', 'FireBall7')),
                 (6, 'Shoot', 1, None)]),
]

# monsters born by other monsters: a copy of the base monster's record plus BirthFlags/BirthType bytes,
# born next to the parent by the engine's _RLEBirthEnemy (projectile birth path without velocity), asleep
# (it wakes on sight of the player like any monster)
SPAWNERS = {
    'PELostSoul': dict(base='LostSoul', ot='otLostSoul',
                       flags='(rlpfMovable|rlpfActive|rlpfSolid|rlpfTarget)'),
}
import doom2_icon as icon  # noqa: E402
ICON = 'MAP30' in MAP_NAMES          # the Icon of Sin's cartridge
if ICON:
    MONSTERS.append(icon.MONSTER)
for k, m in enumerate(MONSTERS):
    m['type'] = FIRST_NEW_TYPE + 1 + k

# Doom II's own monster calls (doom2_sfx.py streams them from the ROM like the engine's other effects):
# (engine label, sound lump, monster, slot in its sounds, effect number, wave, instrument, most bytes on
# cartridges 1, 2, 3). Effect numbers are ones nothing plays: Doom's idle grunt (28 bgact) and
# distance variants of player sounds. 3321 bytes = one stream buffer; 0 = no room, the shared sound stays.
AWAKE, DIE = 0, 4
_CALLS = [
    ('sxArchVileAwake', 'DSVILSIT', 'ArchVile', AWAKE, 28, 11, 9, 3321, 3321, 3321),
    ('sxArachnotronAwake', 'DSBSPSIT', 'Arachnotron', AWAKE, 1, 70, 93, 3000, 3321, 2800),
    ('sxMancubusAwake', 'DSMANSIT', 'Mancubus', AWAKE, 6, 71, 94, 2800, 3321, 2600),
    ('sxRevenantAwake', 'DSSKESIT', 'Revenant', AWAKE, 9, 72, 95, 2500, 3321, 2400),
    ('sxPainElementalAwake', 'DSPESIT', 'PainElemental', AWAKE, 21, 73, 96, 2400, 3321, 2300),
    ('sxArchVileDie', 'DSVILDTH', 'ArchVile', DIE, 54, 74, 97, 3321, 3321, 2700),
    ('sxArachnotronDie', 'DSBSPDTH', 'Arachnotron', DIE, 80, 75, 98, 3321, 3321, 2500),
    # the plasma shot (the player's rifle and the Arachnotron) instead of the shared fireball launch. It takes
    # over Doom's Demon death (wave 30, effect 47), which this engine never plays, at the same size
    ('sxPlasmaLaunch', 'DSPLASMA', None, None, 47, 30, 28, 2541, 2541, 2541),
    # the BFG, from the trigger on (rlweapons2.a wsBFG1): the chainsaw's idle sound is gone, its effect and wave
    # are free. Not its instrument (7): the chainsaw's firing sound shares it, and that is the Super Shotgun's now
    (None, 'DSBFG', None, None, 23, 9, 92, 3321, 3321, 3321),
]
PLASMA_EFF, BFG_EFF, BFG_WAVE = 47, 23, 9
CALLS = [dict(label=c[0], lump=c[1], monster=c[2], slot=c[3], effect=c[4], wave=c[5], bsn=c[6],
              size=c[6 + EPISODE]) for c in _CALLS if c[6 + EPISODE]]
for _c in CALLS:
    for _m in MONSTERS:
        if _m['name'] == _c['monster']:
            _m['sounds'] = tuple(_c['label'] if k == _c['slot'] else x for k, x in enumerate(_m['sounds']))


def sound_rows():
    """rlsound3.a: one entry per call (any distance; the volume follows the distance)."""
    return f";\n;\t>>>   MONSTER CALLS ({MARK})   <<<\n;\n" + ''.join(
        f"{c['label']}\n\tdc.b\t$ff\t\t\t\t; {c['lump']}\n\tdc.b\t{c['effect']}\n" for c in CALLS if c['label'])


N_NEW_TYPES = 1 + len(MONSTERS)            # Chaingunner + these: RIPDOOM types >= 15 move up by this
LAST_ENEMY_TYPE = FIRST_NEW_TYPE + len(MONSTERS)
NEW_MONSTER_THINGS = {CHAINGUNNER_THING: FIRST_NEW_TYPE, **{m['thing']: m['type'] for m in MONSTERS}}


# the marine, for the cast call only (doom2_cast.py; the engine's player images stay aliased)
CAST_HERO = [('inCastHeroWalk', ['PLAYA1', 'PLAYC1']), ('inCastHeroShoot', ['PLAYE1', 'PLAYF1']),
             ('inCastHeroDie', ['PLAYH0', 'PLAYJ0', 'PLAYK0', 'PLAYN0'])]


def images():
    """(tag, lumps) in ImageList / rlimages.i order."""
    return [(f"in{m['name']}{g}", lumps) for m in MONSTERS for g, lumps in m['frames']] + (CAST_HERO if ICON else [])


def see_through(rows):
    """A see-through texture (composed rows, -1 = no pixel). A few stray holes don't count: ZZZFACE3, the
    Icon of Sin's forehead, has 1-pixel gaps between its patches."""
    return sum(c < 0 for r in rows for c in r) > 0.02 * sum(len(r) for r in rows)


def tag(m, g):
    return f"in{m['name']}{g}"


def U(m):
    return m['name'].upper()


# ---- assembly text -----------------------------------------------------------------------------------
def ot_lines():
    return ''.join(f"\totMAC\tot{m['name']}\t\t\t; {MARK}\n" for m in MONSTERS)


def odh_lines():
    return ''.join(f"odh{m['name']}\t\tequ\t{m['odh']}\t\t; {MARK}\n" for m in MONSTERS)


def odd_lines():
    return ''.join(f"odd{m['name']}\t\tequ\t{m['odd']}\t\t; {MARK}\n" for m in MONSTERS)


def objdata_rows():
    return ''.join(f"\n\tdc.w\t(rlodfImage|rlodfKill)\t\t\t; {m['name']} ({MARK})\n\tdc.b\todd{m['name']}\n"
                   f"\tdc.b\todh{m['name']}\n\tdc.b\t$52\n" for m in MONSTERS)


def rlobjects_rows():
    return ''.join(f"\tdc.w\t<mod{m['name']}\t\t\t; {m['name']} ({MARK})\n" for m in MONSTERS)


def mod_structs():
    s = ''
    for m in MONSTERS:
        u = U(m)
        s += (f";\n;\t>>>   {u} ({MARK})   <<<\n;\nmod{m['name']}\n"
              f"\tdc.w\t{m['health']}\t\t\t\t; {u}\n\tdc.w\t<{m['move']}\n\tdc.w\t<mos{u}_SLEEP0\n"
              f"\tdc.w\t<moa{u}_SLEEP\n\tdc.b\t{m['pain']}\n\tdc.w\t<mos{u}_DAMAGE\n"
              f"\tdc.w\t{m['close']}\n\tdc.w\t{m['far']}\n" +
              ''.join(f"\tdc.w\t{'<' + x if x != '0' else '0'}\n" for x in m['sounds']))
    for name, p in SPAWNERS.items():
        b = p['base'].upper()
        s += (f";\n;\t>>>   {name.upper()} ({MARK}: born {p['base']})   <<<\n;\nmod{name}\n"
              f"\tdc.w\t100\n\tdc.w\t<_RLMV{p['base']}\n\tdc.w\t<mos{b}_SLEEP0\n\tdc.w\t<moa{b}_SLEEP\n"
              f"\tdc.b\t(95*256/100)\n\tdc.w\t<mos{b}_DAMAGE\n\tdc.w\t((3<<8)|7)\n\tdc.w\t0\n"
              f"\tdc.w\t<sx{p['base']}Awake\n\tdc.w\t<sx{p['base']}Fight\n\tdc.w\t0\n"
              f"\tdc.w\t<sx{p['base']}Damage\n\tdc.w\t<sx{p['base']}Die\n\tdc.b\t{p['flags']}\n\tdc.b\t{p['ot']}\n")
    for name, p in PROJECTILES.items():
        b = p['base'].upper()
        die = f"mos{name.upper()}_DIE" if p['die'] else f"mos{b}_DIE"
        mv = name.upper() if 'move' in p else b
        snd = p.get('sounds', (f"sx{p['base']}Launch", f"sx{p['base']}Die"))
        flags = '(rlpfMovable|rlpfActive|rlpfProjectileFast)' if p['fast'] else '(rlpfMovable|rlpfActive)'
        s += (f";\n;\t>>>   {name.upper()} ({MARK}: {p['note']})   <<<\n;\nmod{name}\n"
              f"\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t<mos{mv}_MOVE\n\tdc.w\t<moa{mv}_MOVE\n\tdc.b\t0\n"
              f"\tdc.w\t<{die}\n\tdc.w\t0\n\tdc.w\t{p['damage']}\n\tdc.w\t<{snd[0]}\n"
              f"\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t<{snd[1]}\n\tdc.b\t{flags}\n\tdc.b\t{p['ot']}\n")
    if ICON:
        s += icon.data(icon.map_info(_map(WAD, 'MAP30'))[0])
    return s


def _anim(label, frames, loop):
    s = f"{label}\n"
    for tics, img in frames:
        s += f"\tdc.b\t{tics}\n\tdc.b\t({img})\n"
    return s + f"\tdc.b\t$80\n\tdc.w\t<{loop}\n"


def states():
    s = ''
    if ICON:
        s += icon.states()
    for m in MONSTERS:
        if m.get('custom'):
            continue
        u, walk = U(m), tag(m, 'Walk')
        s += f";\n;\t* * * * * * *       {u} STATE TABLE ({MARK})       * * * * * * *\n;\n"
        # the engine's monsters call out on 1 sighting in 4; those with their own call always do when they wake
        # (_RLMSEnemyAwake, as for Doom's soldiers, but without the soldiers' pause)
        own = any(c['monster'] == m['name'] and c['slot'] == AWAKE for c in CALLS)
        wake = f'mos{u}_AWAKE' if own else f'mos{u}_MOVE'
        s += (f"mos{u}_SLEEP\n\tdc.w\t<_RLMSEnemySleep,<moa{u}_MOVE,<{wake}\nmos{u}_SLEEP0\n"
              f"\tdc.w\t<_RLMSWait\n\tdc.w\t<_RLMSQEnemyTarget\n\tdc.w\t<_RLMSState,<mos{u}_SLEEP\n")
        s += _anim(f"moa{u}_SLEEP", [(6, f'{walk}+0'), (6, f'{walk}+1')], f"moa{u}_SLEEP") + '\n'
        s += f"{wake}\n\tdc.w\t<_RLMSEnemyAwake\n" if own else ''
        s += (f"mos{u}_MOVE\n\tdc.w\t<_RLMSEnemyMove,<moa{u}_ATTACK,<mos{u}_ATTACK\n\tdc.w\t<_RLMSQEnemyMove\n"
              f"\tdc.w\t<_RLMSQEnemyTarget\n\tdc.w\t<_RLMSState,<mos{u}_MOVE\n")
        s += _anim(f"moa{u}_MOVE", [(8, f'{walk}+0'), (8, f'{walk}+1')], f"moa{u}_MOVE") + '\n'
        s += (f"mos{u}_ATTACK\n\tdc.w\t<_RLMSWait\n\tdc.w\t<_RLMSQEnemyTarget\n"
              f"\tdc.w\t<_RLMSState,<mos{u}_MOVE\nmoa{u}_ATTACK\n")
        for tics, g, k, act in m['attack']:
            img = f"{tag(m, g)}+{k}"
            if act is None:
                s += f"\tdc.b\t{tics}\n\tdc.b\t({img})\n"
            elif act[0] == 'dual':
                s += (f"\tdc.b\t$81\n\tdc.w\t<_RLMAQEnemyDAttack,<{act[1]},<_RLEALaunch{act[2]}\n"
                      f"\tdc.b\t{tics}\n\tdc.b\t({img})\n")
            else:
                call = act[1] if act[0] == 'call' else f'_RLEALaunch{act[1]}'
                s += f"\tdc.b\t$81\n\tdc.w\t<_RLMAQEnemyAttack,<{call}\n\tdc.b\t{tics}\n\tdc.b\t({img})\n"
        s += f"\tdc.b\t$80\n\tdc.w\t<moa{u}_MOVE\n\n"
        s += (f"mos{u}_DAMAGE\n\tdc.w\t<_RLMSEnemyDamage,<moa{u}_DAMAGE,<moa{u}_DIE\n\tdc.w\t<_RLMSWait\n"
              f"\tdc.w\t<_RLMSState,<mos{u}_MOVE\n")
        s += _anim(f"moa{u}_DAMAGE", [(20, f"{tag(m, 'Hit')}+0")], f"moa{u}_MOVE")
        die = dict(m['frames'])['Die']
        s += f"moa{u}_DIE\n"
        for k in range(len(die) - 1):
            s += f"\tdc.b\t8\n\tdc.b\t({tag(m, 'Die')}+{k})\n"
        s += (f"\tdc.b\t$81\n\tdc.w\t<{m.get('die_routine', '_RLMA' + m.get('die', PLAIN_DIE) + 'Die')}\n\tdc.b\t1\n"
              f"\tdc.b\t({tag(m, 'Die')}+{len(die) - 1})\n\n")
    for name, p in PROJECTILES.items():
        n, b = name.upper(), p['base'].upper()
        if 'move' in p:
            s += (f";\n;\t>>>   {n} MOVE ({MARK})   <<<\n;\nmos{n}_MOVE\n\tdc.w\t<_RLMSQProjectileMove\n"
                  f"\tdc.w\t<_RLMSState,<mos{n}_MOVE\n")
            s += _anim(f"moa{n}_MOVE", [(tc, f'{im}') for tc, im in p['move']], f"moa{n}_MOVE") + '\n'
        if not p['die']:
            continue
        s += (f";\n;\t>>>   {n} DIE ({MARK})   <<<\n;\nmos{n}_DIE\n\tdc.w\t<_RLMSProjectileDamage,<moa{n}_DIE\n"
              f"\tdc.w\t<_RLMSWait\n")
        if 'die_frames' in p:
            fr = p['die_frames']
            s += f"moa{n}_DIE\n" + ''.join(f"\tdc.b\t{tc}\n\tdc.b\t({im})\n" for tc, im in fr[:-1])
            s += f"\tdc.b\t$81\n\tdc.w\t<{p['die']}\n\tdc.b\t{fr[-1][0]}\n\tdc.b\t({fr[-1][1]})\n\n"
        else:
            s += f"moa{n}_DIE\n" + BASE_DIE_FRAMES[p['base']](p['die']) + '\n'
    return s


# the copied projectiles' death frames (objdata3.a), with the new final routine
BASE_DIE_FRAMES = {
    'Missile': lambda die: ('\tdc.b\t6\n\tdc.b\t(inMissile+1)\n\tdc.b\t6\n\tdc.b\t(inMissile+2)\n'
                            f'\tdc.b\t$81\n\tdc.w\t<{die}\n\tdc.b\t1\n\tdc.b\t(inMissile+3)\n'),
}


def launchers():
    s = ''.join(f";\n;\t>>>   LAUNCH {n.upper()} AT TARGET ({MARK})   <<<\n;\n_RLEALaunch{n}\n"
                f"\tmove\tr0,#<mod{n}\n\tiwt\tr15,#<_RLEALaunchFireBall\n\tnop\n" for n in PROJECTILES)
    # PELostSoul: a real soul while fewer than SOUL_LIMIT movable objects exist, else the PESoulBall
    s += ''.join(f";\n;\t>>>   BIRTH {n.upper()} NEXT TO THE ENEMY ({MARK})   <<<\n;\n_RLEALaunch{n}\n"
                 f"\tmove\tr0,(<RLNumMObjs)\t\t; Too many MObjs for a soul?\n\tiwt\tr1,#{SOUL_LIMIT}\n"
                 f"\tcmp\tr1\n\tbge\t_RLEALaunchPESoulBall\t; Yes: spit a soul-shaped fireball\n\tnop\n"
                 f"\tmove\tr0,#<mod{n}\n\tiwt\tr1,#<_RLEBirthMonster\n\tiwt\tr15,#<_RLEAQEnemyBirth\n\tnop\n"
                 for n in SPAWNERS)
    # Arch-vile: _RLEAShoot without its miss chances (label added in _RLEAShoot by doom2_engine.py)
    s += (f";\n;\t>>>   ARCH-VILE FIRE: HITS IF THE ATTACK HAPPENS ({MARK})   <<<\n;\n_RLEAVileAttack\n"
          "\tiwt\tr15,#<_RLEAShootHit\n\tnop\n")
    return s


PLAIN_DIE = 'IconEnemy' if ICON else 'Enemy'     # end of a death animation (no corpses on MAP30)


def birth_code():
    """_RLEBirthMonster, placed at the end of rlenemies5.a (doom2_engine) so it doesn't push the
    launchers' short branches out of range."""
    s = ''
    # birth routine for monsters. The engine's _RLEBirthEnemy puts the child on the parent's XY, where a
    # solid child and parent block each other for good, so (like Doom's A_PainShootSkull, 74 units ahead)
    # the child goes min(74, TDistance/2) units along the parent's angle (the angle to its target, which it
    # sees, so the spot is on a clear sight line), and its sector comes from the BSP (_RLGetXYSector).
    # Registers (rlenemies6.a's names are local there): X r7, Y r8, parent r10, rObj r12; r1-r6, r11, r13, r14 are free here.
    # Clears only the X/Y velocity: rloVZ/rloVXY/rloZF are projectile fields that overlay a monster's
    # rloHealth/rloTObj/rloTDistance (birth sets those itself).
    s += (f";\n;\t>>>   BIRTH A MONSTER AHEAD OF THE ENEMY ({MARK})   <<<\n;\n_RLEBirthMonster\n"
          "\tmove\tr3,#rloVX\n\twith\tr3\n\tadd\trObj\n\tsub\tr0\n\tstw\t(r3)\t\t\t\t; Velocity X\n"
          "\tinc\tr3\n\tinc\tr3\n\tstw\t(r3)\t\t\t\t; Velocity Y\n"
          # r6 = step*2 = min(148, TDistance) (fmult halves it)
          "\tmove\tr0,#rloTDistance\n\tadd\tr10\n\tldw\t(r0)\n\tiwt\tr6,#148\n\tcmp\tr6\n"
          "\tbge\t_RLEBM100\n\tnop\n\tmove\tr6,r0\n_RLEBM100\n"
          # r1 = sine table offset of the parent's angle
          "\tibt\tr0,#^SinTable\n\tromb\n\tmove\tr0,#rloAngle\n\tadd\tr10\n\tldw\t(r0)\n"
          "\tlsr\n\tlsr\n\tlsr\n\tlsr\n\tlsr\n\tto\tr1\n\tbic\t#1\n"
          # rY = parentY + step*sin
          "\tiwt\tr0,#<SinTable\n\tto\tr14\n\tadd\tr1\n\tgetb\n\tinc\tr14\n\tgetbh\n\tfmult\n"
          "\tmove\tr2,#(rloY+2)\n\twith\tr2\n\tadd\tr10\n\tto\tr8\n\tldw\t(r2)\n\twith\tr8\n\tadd\tr0\n"
          # rX = parentX + step*cos
          "\tiwt\tr0,#<CosTable\n\tto\tr14\n\tadd\tr1\n\tgetb\n\tinc\tr14\n\tgetbh\n\tfmult\n"
          "\tmove\tr2,#(rloX+2)\n\twith\tr2\n\tadd\tr10\n\tto\tr7\n\tldw\t(r2)\n\twith\tr7\n\tadd\tr0\n"
          # X, Y (fractions 0), Z = parentZ+28, angle = parent's
          "\tfrom\trObj\n\tto\tr2\n\tadd\t#rloX\n\tsub\tr0\n\tstw\t(r2)\n\tinc\tr2\n\tinc\tr2\n"
          "\tfrom\tr7\n\tstw\t(r2)\n\tinc\tr2\n\tinc\tr2\n\tstw\t(r2)\n\tinc\tr2\n\tinc\tr2\n"
          "\tfrom\tr8\n\tstw\t(r2)\n\tinc\tr2\n\tinc\tr2\n"
          "\tmove\tr0,#rloZ\n\tadd\tr10\n\tldw\t(r0)\n\tmove\tr1,#(56/2)\n\tadd\tr1\n\tstw\t(r2)\n"
          "\tmove\tr0,#rloAngle\n\tadd\tr10\n\tldw\t(r0)\n\tmove\tr1,#rloAngle\n\twith\tr1\n\tadd\trObj\n\tstw\t(r1)\n"
          # sector of the new spot (r7/r8 in, r6 out)
          "\tlink\t#4\n\tiwt\tr15,#<_RLGetXYSector\n\tnop\n"
          "\tmove\tr0,#rloSector\n\tadd\trObj\n\tfrom\tr6\n\tstb\t(r0)\n"
          "\tiwt\tr15,#<_RLEB5000\t\t\t; Finish Birthing MObj\n\tnop\n")
    if ICON:
        s += icon.attack_code(len(icon.map_info(_map(WAD, 'MAP30'))[0]))
    return s


# ---- MAP07 (slot E1M7): Doom's A_BossDeath ----------------------------------------------------------
# All Mancubi dead -> tag 666 floors lower to the lowest neighbour; all Arachnotrons dead -> tag 667 floors
# rise by their shortest lower texture. The engine has only E1M8's Baron trigger (one sector), so these
# routines count deaths against a per-skill total read from the WAD and add one floor platform per sector,
# then return through _RLMABaronOfHellDie2 (restores the enemy loop's registers). They sit outside the
# _RLMAObjects cache block (iwt jumps), so the block's size doesn't change.
BOSS_SLOT = (7 << 8) + (1 if EPISODE == 1 else 9)   # EMNUM of E1M7 (never matches on the other carts)
BOSS_TAGS = {'Mancubus': (67, 666), 'Arachnotron': (68, 667)}
# counters: E1M8's Baron byte (E1M8 is off) and the UNUSED byte after it; rlobjects.a clears both per level
BOSS_COUNTERS = {'Mancubus': '<BaronOfHellCount', 'Arachnotron': '<(BaronOfHellCount+1)'}
SKILL_BITS = (1, 1, 2, 4, 4)             # engine SkillLevel 0-4 -> Doom thing skill flag (RLObjSkillMask)


def _map(wad, name):
    import struct
    d = open(wad, 'rb').read()
    n, off = struct.unpack_from('<II', d, 4)
    dirs = [struct.unpack_from('<II8s', d, off + 16 * i) for i in range(n)]
    i = [k for k, x in enumerate(dirs) if x[2].rstrip(b'\0') == name.encode()][0]
    lump = {dirs[i + k][2].rstrip(b'\0').decode(): d[dirs[i + k][0]:dirs[i + k][0] + dirs[i + k][1]]
            for k in range(1, 11)}
    rows = lambda key, fmt, size: [struct.unpack_from(fmt, lump[key], size * k)
                                   for k in range(len(lump[key]) // size)]
    return (rows('THINGS', '<hhhHH', 10), rows('LINEDEFS', '<HHHHHHH', 14),
            rows('SIDEDEFS', '<hh8s8s8sH', 30), rows('SECTORS', '<hh8s8shhh', 26))


def boss_moves(wad, mapname='MAP07'):
    """{monster: (per-skill counts, [(sector, height, 'Lower'|'Rise')])} from the WAD."""
    import heretic_art as ha
    things, lines, sides, secs = _map(wad, mapname)
    texh = {n: t[1] for n, t in ha.textures(ha.Wad(wad)).items()}
    out = {}
    for name, (thing, tag) in BOSS_TAGS.items():
        counts = [sum(1 for t in things if t[3] == thing and t[4] & b and not t[4] & 16) for b in SKILL_BITS]
        moves = []
        for k, sec in enumerate(secs):
            if sec[6] != tag:
                continue
            nb, low = set(), set()
            for (_, _, _, _, _, s1, s2) in lines:
                if s2 == 0xFFFF:
                    continue
                a, b = sides[s1][5], sides[s2][5]
                if k in (a, b):
                    nb.add(b if a == k else a)
                    low |= {sides[x][3].rstrip(b'\0').decode() for x in (s1, s2)}
            if tag == 666:                       # lowerFloorToLowest
                h = min([secs[x][0] for x in nb] + [sec[0]])
                if h != sec[0]:
                    moves.append((k, h, 'Lower'))
            else:                                # raiseToTexture
                hs = [texh[t] for t in low if t != '-' and t in texh]
                moves.append((k, sec[0] + min(hs), 'Rise'))
        out[name] = (counts, moves)
    return out


def boss_trigger(wad):
    asm = icon.anim_code(icon.slot_number(MAP_NAMES), icon.map_info(_map(WAD, 'MAP30'))[1]) if ICON else ''
    asm += (f";\n;\t>>>   {MARK.upper()} MAP07 (E1M7): ALL MANCUBI / ARACHNOTRONS DEAD -> TAG 666 / 667   <<<\n;\n"
           "_RLMAD2Count\t\t\t\t\t; r1 = Counter, r2 = Total, r3 = Trigger\n"
           "\tmove\tr0,(<EMNUM)\t\t\t; Get Level#\n"
           f"\tiwt\tr4,#{BOSS_SLOT}\t\t\t; E1M7?\n"
           "\tsub\tr4\n\tbne\t_RLMAD2Die\n\tnop\n"
           "\tldb\t(r1)\t\t\t\t; Counter++\n\tinc\tr0\n\tstb\t(r1)\n"
           "\tsub\tr2\t\t\t\t; All dead?\n\tbne\t_RLMAD2Die\n\tnop\n"
           "\tmove\t(<ENTObj),rMObjPtr\n\tmove\t(<ENRadiusPtr),rRadiusDamages\n"
           "\tmove\t(<ENEnemy),rObj\n\tmove\t(<ENBirthsPtr),rEnemyAttacks\n"
           "\tmove\tr15,r3\t\t\t\t; Trigger (jmp only takes r8-r13)\n\tnop\n"
           f"_RLMAD2Die\n\tiwt\tr15,#<_RLMA{PLAIN_DIE}Die\n\tnop\n")
    for name, (counts, moves) in boss_moves(wad).items():
        assert counts[0] and moves, (name, counts, moves)
        c12, c3, c45 = counts[0], counts[2], counts[3]
        L = f'_RLMA{name}'
        asm += (f";\n;\t{name}: {c12}/{c3}/{c45} per skill (easy/medium/hard), tag {BOSS_TAGS[name][1]}\n;\n"
                f"{L}Die\n"
                "\tmove\tr0,(<SkillLevel)\t\t; 0..4\n"
                f"\tiwt\tr2,#{c12}\n\tsub\t#2\n\tbmi\t{L}D2\n\tnop\n"
                f"\tiwt\tr2,#{c3}\n\tbeq\t{L}D2\n\tnop\n"
                f"\tiwt\tr2,#{c45}\n"
                f"{L}D2\n\tiwt\tr1,#{BOSS_COUNTERS[name]}\n\tiwt\tr3,#<{L}D5\n"
                "\tiwt\tr15,#<_RLMAD2Count\n\tnop\n")
        for i, (sec, h, how) in enumerate(moves):
            nxt = f'{L}D{6 + i}' if i + 1 < len(moves) else '_RLMABaronOfHellDie2'
            asm += (f"{L}D{5 + i}\n"
                    f"\tiwt\tr6,#{sec}\t\t\t; Sector\n\tiwt\tr5,#{h}\t\t\t; Destination Height\n"
                    f"\tiwt\tr7,#(_TPCFloor{how}-_TPlatformCode)\n"
                    f"\tiwt\tr12,#<{nxt}\n\tiwt\tr15,#<_RLAddPlatformFloor\n\tnop\n")
    return asm
