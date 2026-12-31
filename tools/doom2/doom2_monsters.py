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
FX = _os.path.join(_ROOT, _os.environ.get('D2_FX') or ('doom2-fx' if EPISODE == 1 else f'doom2-fx-e{EPISODE}'))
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
    'RevMissile': dict(base='Missile', ot='otMissile', damage='((5<<8)|7)', fast=False, rev=True,
                       die='_RLMAProjectileDie', move=[(8, 'inRevFire+0')],
                       note='no splash (Doom: 10-80, no splash)'),
    # the other half of the Revenant's missiles: turns towards the player (_RLMARevHome)
    'RevHoming': dict(base='Missile', ot='otMissile', damage='((5<<8)|7)', fast=False, rev=True,
                      die=None, die_like='REVMISSILE', move=[(4, 'inRevFire+0'), ('call', '_RLMARevHome')],
                      note='homing'),
    'ManFireBall': dict(base='FireBall1', ot='otFireBall1', damage='((4<<8)|7)', fast=True,
                        die=None, move=[(8, 'inManFire+0')], birth='_RLEAMan', note='from an arm (Doom: 8-64)'),
    'SpiPlasma': dict(base='Plasma', ot='otPlasma', damage='((3<<8)|3)', fast=True,
                      die=None, move=[(8, 'inSpiFire+0')], note='plasma bolt (Doom: 5-40, rapid fire)'),
    # the Pain Elemental's fallback when movable slots run low (SOUL_LIMIT): a fireball wearing the Lost
    # Soul's bite frames, the soul's bite damage and sounds; can't be shot down, doesn't steer
    'PESoulBall': dict(base='FireBall1', ot='otFireBall1', damage='((3<<8)|7)', fast=True,
                       die='_RLMAProjectileDie', note='Lost Soul shaped fireball (soul bite 3-24)',
                       move=[(6, 'inLostSoulBite+0'), (6, 'inLostSoulBite+1')],
                       die_frames=[(6, 'inLostSoulDie+0'), (6, 'inLostSoulDie+1'), (1, 'inLostSoulDie+2')],
                       sounds=('sxLostSoulFight', 'sxLostSoulDie')),
}
# Their pictures (one forward-facing frame each; the explosions stay the copied projectile's).
SHOT_IMAGES = [('inRevFire', ['FATBA1']), ('inManFire', ['MANFA1']), ('inSpiFire', ['APLSB0'])]
# The Arch-vile's fire: two poses drawn small (doom2_art.SMALL_FIRE: shown right in front of the eyes, so they fill
# the view all the same), each with its mirror image, which shares the pixels and costs only a column list.
FIRE_IMAGES = [('inVileFire', ['VFIRA0', 'VFIRA0M', 'VFIRB0', 'VFIRB0M'])]

# Mancubus: arms this far from its middle; two fireballs at once unless this many projectiles / movable objects
# exist already (then one, from each arm in turn)
MAN_ARM, MAN_BUSY_SHOTS, MAN_BUSY_OBJECTS = 30, 12, 78
MAN_SPREAD = 0x0800              # 11.25 degrees, Doom's FATSPREAD
# Revenant: no missiles closer than this (it runs in to punch) ...
REV_DEAD_ZONE = 196
REV_THINK, REV_FIRE = 24, 110    # decides every REV_THINK/60 s; REV_FIRE/256 chance of a missile each time
REV_PAIN = 20                    # flinches this long
REV_NOTICE = 50                  # just woke up: comes at the player this long before it thinks of firing
REV_ASLEEP = 24                  # looks for the player this often while asleep (the others: 90/60 s)
# Arch-vile: frames (1/60 s) from raising its arms to the blast (Doom: 66 tics = 1.89 s), blast damage (Doom: 20 +
# up to 70; halved on the player like every hit), speed upwards (8.8 units per 1/20 s: about 45 units high),
# and how far before the eyes the two poses stand
VILE_WINDUP, VILE_DAMAGE, VILE_LAUNCH, VILE_NEAR, VILE_FAR = 112, 86, 0x0B80, 20, 26
VILE_FIRE_Z = 26                 # the fire's foot above the player's feet
# Pain Elemental: real Lost Souls while fewer than SOUL_LIMIT movable objects exist, PESoulBall above it.
# The engine refuses every birth (fireballs too) at MaxRLMObjects-8 = 92.
SOUL_LIMIT = 86

# frames: list of (group, [lumps]); group names become in<Name><Group> image tags
MONSTERS = [
    dict(name='Revenant', thing=66, health=300, pain=100, odd=40, odh=56, move='_RLMVDemon', rev=True, hold=28,
         close='((6<<8)|7)', far='0',
         sounds=('sxTrooperAwake', 'sxTrooperFight', 'sxTrooperLaunch', 'sxTrooperDamage', 'sxTrooperDie'),
         frames=[('Walk', ['SKELA1D1', 'SKELC1F1']), ('Shoot', ['SKELJ1', 'SKELK1']), ('Hit', ['SKELL1']),
                 ('Die', ['SKELM0', 'SKELO0', 'SKELQ0'])],
         # punch when close, missile otherwise (Doom: separate melee/missile states)
         attack=[(10, 'Shoot', 0, None), (10, 'Shoot', 1, ('dual', '_RLEAFight', 'Rev')),
                 (8, 'Shoot', 0, None)]),
    dict(name='Mancubus', thing=67, die='Mancubus', health=600, pain=80, odd=96, odh=64, move='_RLMVSoldier', hold=86,
         close='0', far='0',
         sounds=('sxBaronOfHellAwake', '0', 'sxBaronOfHellLaunch', 'sxBaronOfHellDamage', 'sxBaronOfHellDie'),
         frames=[('Walk', ['FATTA1', 'FATTC1']), ('Shoot', ['FATTG1', 'FATTH1']), ('Hit', ['FATTJ1']),
                 ('Die', ['FATTK0', 'FATTM0', 'FATTO0', 'FATTT0'])],
         # aim, then three volleys of two: one from each arm (_RLEAMan1-3)
         attack=[(20, 'Shoot', 0, None)] + [x for v in (1, 2, 3) for x in (
             (10, 'Shoot', 1, ('call', f'_RLEAMan{v}')), (12, 'Shoot', 0, None))]),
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
    # raises its arms, sets the player on fire for VILE_WINDUP and claps: the blast (_RLEAVileAttack) only comes
    # if it still sees the player at that moment (aim: looked up every update). No resurrection.
    dict(name='ArchVile', thing=64, health=700, pain=10, odd=40, odh=56, move='_RLMVDemon',
         close='0', far='0', aim=VILE_WINDUP, hold=22,
         sounds=('sxBaronOfHellAwake', '0', 'sxFireBall7Die', 'sxBaronOfHellDamage', 'sxBaronOfHellDie'),
         frames=[('Walk', ['VILEA1D1', 'VILEC1F1']), ('Shoot', ['VILEH1', 'VILEN1']), ('Hit', ['VILEQ1']),
                 ('Die', ['VILER0', 'VILEV0', 'VILEZ0'])],
         # after the first entry: fire every update until the wind-up is over, then the clap
         attack=[(14, 'Shoot', 0, None)], clap=[(22, 'Shoot', 1, ('call', '_RLEAVileAttack'))]),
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
AWAKE, PAIN, DIE = 0, 3, 4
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
    # the Icon of Sin's scream when a rocket hits its brain (effect 11: skldth, a copy of another sound)
    ('sxIconPain', 'DSBOSPN', 'IconBrain', PAIN, 11, 76, 91, 0, 0, 3321),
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
    return [(f"in{m['name']}{g}", lumps) for m in MONSTERS for g, lumps in m['frames']] + (CAST_HERO if ICON else []) + \
        SHOT_IMAGES + FIRE_IMAGES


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
        die = f"mos{name.upper()}_DIE" if p['die'] else f"mos{p.get('die_like', b)}_DIE"
        mv = name.upper() if 'move' in p else b
        snd = p.get('sounds', (f"sx{p['base']}Launch", f"sx{p['base']}Die"))
        flags = '(rlpfMovable|rlpfActive|rlpfProjectileFast)' if p['fast'] else '(rlpfMovable|rlpfActive)'
        if p.get('rev'):                         # 13/16 of a rocket's speed (_RLPMRev)
            flags = '(rlpfMovable|rlpfActive|rlpfProjectileRev)'
        s += (f";\n;\t>>>   {name.upper()} ({MARK}: {p['note']})   <<<\n;\nmod{name}\n"
              f"\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t<mos{mv}_MOVE\n\tdc.w\t<moa{mv}_MOVE\n\tdc.b\t0\n"
              f"\tdc.w\t<{die}\n\tdc.w\t0\n\tdc.w\t{p['damage']}\n\tdc.w\t<{snd[0]}\n"
              f"\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t<{snd[1]}\n\tdc.b\t{flags}\n\tdc.b\t{p['ot']}\n")
    s += (f";\n;\t>>>   VILEFIRE ({MARK}: the Arch-vile's fire)   <<<\n;\nmodVileFire\n"
          "\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t<mosVILEFIRE\n\tdc.w\t<moaVILEFIRE\n\tdc.b\t0\n" + "\tdc.w\t0\n" * 8 +
          "\tdc.b\t(rlpfMovable|rlpfActive)\n\tdc.b\totFireBall1\n")
    if ICON:
        s += icon.data(icon.map_info(_map(WAD, 'MAP30'))[0])
    return s


def _anim(label, frames, loop):
    s = f"{label}\n"
    for tics, img in frames:
        s += f"\tdc.b\t$81\n\tdc.w\t<{img}\n" if tics == 'call' else f"\tdc.b\t{tics}\n\tdc.b\t({img})\n"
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
        rev = m.get('rev')                       # the Revenant's own decisions (_RLMSD2Rev...)
        s += (f"mos{u}_SLEEP\n\tdc.w\t<_RLMSEnemySleep,<moa{u}_MOVE,<{wake}\nmos{u}_SLEEP0\n" +
              (f"\tdc.w\t<_RLMSD2Count\n\tdc.b\t{REV_ASLEEP}\n" if rev else '') +
              f"\tdc.w\t<_RLMSWait\n\tdc.w\t<_RLMSQEnemyTarget\n\tdc.w\t<_RLMSState,<mos{u}_SLEEP\n")
        s += _anim(f"moa{u}_SLEEP", [(6, f'{walk}+0'), (6, f'{walk}+1')], f"moa{u}_SLEEP") + '\n'
        s += f"{wake}\n\tdc.w\t<_RLMSEnemyAwake\n" if own else ''
        s += "\tdc.w\t<_RLMSD2RevNow\n" if rev else ''
        s += (f"mos{u}_MOVE\n\tdc.w\t<{'_RLMSD2Rev' if rev else '_RLMSEnemyMove'},<moa{u}_ATTACK,<mos{u}_ATTACK\n"
              f"\tdc.w\t<_RLMSQEnemyMove\n\tdc.w\t<_RLMSQEnemyTarget\n\tdc.w\t<_RLMSState,<mos{u}_MOVE\n")
        s += _anim(f"moa{u}_MOVE", [(8, f'{walk}+0'), (8, f'{walk}+1')], f"moa{u}_MOVE") + '\n'
        aim = m.get('aim')
        s += (f"mos{u}_ATTACK\n" + (f"\tdc.w\t<_RLMSD2Count\n\tdc.b\t{aim}\n\tdc.w\t<_RLMSD2Aim\n"
                                    f"\tdc.w\t<_RLMSEnemyAnimState,<moa{u}_CLAP,<mos{u}_CLAP\nmos{u}_CLAP\n" if aim else '') +
              (f"\tdc.w\t<_RLMSD2Count\n\tdc.b\t{m['hold']}\n" if 'hold' in m else '') +
              f"\tdc.w\t<_RLMSWait\n\tdc.w\t<_RLMSQEnemyTarget\n\tdc.w\t<_RLMSState,<mos{u}_MOVE\n")
        if aim:
            s += (f"moa{u}_CLAP\n\tdc.b\t$81\n\tdc.w\t<_RLMAQEnemyAttack,<{m['clap'][0][3][1]}\n"
                  f"\tdc.b\t{m['clap'][0][0]}\n\tdc.b\t({tag(m, 'Shoot')}+1)\n\tdc.b\t$80\n\tdc.w\t<moa{u}_MOVE\n")
        s += f"moa{u}_ATTACK\n"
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
        if aim:                                  # the fire: a new one every update
            s += (f"moa{u}_FIRE\n\tdc.b\t$81\n\tdc.w\t<_RLMAQEnemyAttack,<_RLEAVileFire\n\tdc.b\t2\n"
                  f"\tdc.b\t({tag(m, 'Shoot')}+0)\n")
        s += f"\tdc.b\t$80\n\tdc.w\t<moa{u}_{'FIRE' if aim else 'MOVE'}\n\n"
        # the Revenant hits back with a missile as soon as the pain ends, at any distance
        s += (f"mos{u}_DAMAGE\n\tdc.w\t<_RLMSEnemyDamage,<moa{u}_DAMAGE,<moa{u}_DIE\n" +
              (f"\tdc.w\t<_RLMSD2Count\n\tdc.b\t{REV_PAIN}\n\tdc.w\t<_RLMSWait\n\tdc.w\t<_RLMSQEnemyTarget\n"
               f"\tdc.w\t<_RLMSEnemyAnimState,<moa{u}_REVENGE,<mos{u}_ATTACK\n"
               f"moa{u}_REVENGE\n\tdc.b\t6\n\tdc.b\t({tag(m, 'Shoot')}+0)\n\tdc.b\t$81\n"
               f"\tdc.w\t<_RLMAQEnemyAttack,<_RLEALaunchRev\n\tdc.b\t14\n\tdc.b\t({tag(m, 'Shoot')}+1)\n"
               f"\tdc.b\t$80\n\tdc.w\t<moa{u}_MOVE\n" if rev else
               f"\tdc.w\t<_RLMSWait\n\tdc.w\t<_RLMSState,<mos{u}_MOVE\n"))
        s += _anim(f"moa{u}_DAMAGE", [(REV_PAIN if rev else 20, f"{tag(m, 'Hit')}+0")], f"moa{u}_MOVE")
        die = dict(m['frames'])['Die']
        s += f"moa{u}_DIE\n"
        for k in range(len(die) - 1):
            s += f"\tdc.b\t8\n\tdc.b\t({tag(m, 'Die')}+{k})\n"
        s += (f"\tdc.b\t$81\n\tdc.w\t<{m.get('die_routine', '_RLMA' + m.get('die', PLAIN_DIE) + 'Die')}\n\tdc.b\t1\n"
              f"\tdc.b\t({tag(m, 'Die')}+{len(die) - 1})\n\n")
    s += f";\n;\t>>>   ARCH-VILE FIRE ({MARK})   <<<\n;\nmosVILEFIRE\n\tdc.w\t<_RLMSHalt\n"
    # lives for one update (the birth routine picks the pose); the next one is born as it goes
    s += ("moaVILEFIRE\n\tdc.b\t1\n\tdc.b\t(inVileFire+0)\n\tdc.b\t$81\n\tdc.w\t<_RLMAProjectileDie\n\tdc.b\t1\n"
          "\tdc.b\t(inVileFire+0)\n\n")
    for name, p in PROJECTILES.items():
        n, b = name.upper(), p['base'].upper()
        if 'move' in p:
            s += (f";\n;\t>>>   {n} MOVE ({MARK})   <<<\n;\nmos{n}_MOVE\n\tdc.w\t<_RLMSQProjectileMove\n"
                  f"\tdc.w\t<_RLMSState,<mos{n}_MOVE\n")
            s += _anim(f"moa{n}_MOVE", p['move'], f"moa{n}_MOVE") + '\n'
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
                f"\tmove\tr0,#<mod{n}\n\tiwt\tr15,#<_RLEALaunchFireBall\n\tnop\n"
                for n, p in PROJECTILES.items() if 'birth' not in p)
    # PELostSoul: a real soul while fewer than SOUL_LIMIT movable objects exist, else the PESoulBall
    s += ''.join(f";\n;\t>>>   BIRTH {n.upper()} NEXT TO THE ENEMY ({MARK})   <<<\n;\n_RLEALaunch{n}\n"
                 f"\tmove\tr0,(<RLNumMObjs)\t\t; Too many MObjs for a soul?\n\tiwt\tr1,#{SOUL_LIMIT}\n"
                 f"\tcmp\tr1\n\tbge\t_RLEALaunchPESoulBall\t; Yes: spit a soul-shaped fireball\n\tnop\n"
                 f"\tmove\tr0,#<mod{n}\n\tiwt\tr1,#<_RLEBirthMonster\n\tiwt\tr15,#<_RLEAQEnemyBirth\n\tnop\n"
                 for n in SPAWNERS)
    return s


# Revenant, Mancubus and Arch-vile attacks, called with r12 = the monster (rlenemies5.a's registers: r11 = attack
# list pointer, kept in ENEnemy; an attack without a target in sight never gets here)
ATTACK_CODE = f''';
;	>>>   REVENANT: PLAIN OR HOMING MISSILE, HALF AND HALF ({MARK})   <<<
;
_RLEALaunchRev
	move	r0,#^RandomTable
	romb
	move	r0,#<RandomNumI
	to	r14
	ldb	(r0)
	move	r0,r14
	inc	r0
	sbk
	getb
	lsr
	bcs	_RLEALaunchRevMissile
	nop
	iwt	r15,#<_RLEALaunchRevHoming
	nop
;
;	>>>   MANCUBUS: A FIREBALL FROM EACH ARM ({MARK})   <<<
;
;	One comes straight at the target, the other goes wide; the third volley passes on both sides.
;	Each arm/aim has its own birth routine (_RLEBirthMan..).
;
_RLEAMan1
	iwt	r1,#<_RLEBirthManLA
	iwt	r2,#<_RLEBirthManRO
	bra	_RLEAMan
	nop
_RLEAMan2
	iwt	r1,#<_RLEBirthManRA
	iwt	r2,#<_RLEBirthManLO
	bra	_RLEAMan
	nop
_RLEAMan3
	iwt	r1,#<_RLEBirthManLP
	iwt	r2,#<_RLEBirthManRP
_RLEAMan
	move	r4,(<ENBirthsPtr)
	move	r0,(<RLNumPObjs)		; Many Projectiles in the air?
	iwt	r3,#{MAN_BUSY_SHOTS}
	cmp	r3
	bge	_RLEAMan5			; Yes, One Arm at a Time
	nop
	move	r0,(<RLNumMObjs)
	iwt	r3,#{MAN_BUSY_OBJECTS}
	cmp	r3
	bge	_RLEAMan5
	nop
	iwt	r0,#<(_RLEnemyBirths+(6*6))	; BirthList filling up?
	sub	r4
	bmi	_RLEAMan5
	nop
	iwt	r0,#<modManFireBall
	stw	(r4)
	inc	r4
	inc	r4
	from	rObj
	stw	(r4)
	inc	r4
	inc	r4
	from	r2
	stw	(r4)
	inc	r4
	inc	r4
	move	(<ENBirthsPtr),r4
_RLEAMan5
	iwt	r0,#<modManFireBall
	iwt	r15,#<_RLEAQEnemyBirth
	nop
;
;	>>>   ARCH-VILE: FIRE IN FRONT OF THE PLAYER ({MARK})   <<<
;
_RLEAVileFire
	iwt	r0,#<modVileFire
	iwt	r1,#<_RLEBirthVileFire
	iwt	r15,#<_RLEAQEnemyBirth
	nop
;
;	>>>   ARCH-VILE: BLAST THE PLAYER INTO THE AIR ({MARK})   <<<
;
_RLEAVileAttack
	move	r0,#rloTObj
	add	rObj
	to	rTObj
	ldw	(r0)
	iwt	r4,#{VILE_DAMAGE}
	link	#4
	iwt	r15,#<_RLDamageObject
	nop
	iwt	r0,#-{VILE_LAUNCH}
	move	(<PlayerFall),r0
	iwt	r15,#<_RLEAShoot2
	nop
'''


PLAIN_DIE = 'IconEnemy' if ICON else 'Enemy'     # end of a death animation (no corpses on MAP30)


def birth_code():
    """_RLEBirthMonster, placed at the end of rlenemies5.a (doom2_engine) so it doesn't push the
    launchers' short branches out of range."""
    s = ''
    # The engine's _RLEBirthEnemy puts the child on the parent's XY, where a solid child and parent block each
    # other for good, so (like Doom's A_PainShootSkull, 74 units ahead) a soul goes min(74, TDistance/2) units along
    # the parent's angle (the angle to its target, which it sees, so the spot is on a clear sight line), and its
    # sector comes from the BSP (_RLGetXYSector). The same code moves the Mancubus' fireballs to its arms.
    # Registers (rlenemies6.a's names are local there): parent r10, rObj r12.
    # Clears only the X/Y velocity: rloVZ/rloVXY/rloZF are projectile fields that overlay a monster's
    # rloHealth/rloTObj/rloTDistance (birth sets those itself).
    s += ATTACK_CODE + BIRTH_CODE
    if ICON:
        s += icon.attack_code(len(icon.map_info(_map(WAD, 'MAP30'))[0]))
    return s


BIRTH_CODE = f''';
;	>>>   BIRTH A MONSTER AHEAD OF THE ENEMY ({MARK})   <<<
;
_RLEBirthMonster
	move	r3,#rloVX
	with	r3
	add	rObj
	sub	r0
	stw	(r3)				; Velocity X
	inc	r3
	inc	r3
	stw	(r3)				; Velocity Y
	move	r0,#rloTDistance		; r6 = Distance*2 = min(148,TDistance)
	add	r10
	ldw	(r0)
	iwt	r6,#148
	cmp	r6
	bge	_RLEBM100
	nop
	move	r6,r0
_RLEBM100
	move	r3,#rloAngle			; Ahead
	with	r3
	add	r10
	to	r3
	ldw	(r3)
	move	r5,r3
_RLEBMFinish
	ibt	r13,#(56/2)
	link	#4
	iwt	r15,#<_RLEBMPlace
	nop
	link	#4
	iwt	r15,#<_RLGetXYSector
	nop
	move	r0,#rloSector
	add	rObj
	from	r6
	stb	(r0)
	iwt	r15,#<_RLEB5000			; Finish Birthing MObj
	nop
;
;	>>>   PLACE THE CHILD: r10 = From, r3 = Direction, r6 = Distance*2, r13 = Height, r5 = Its Angle   <<<
;
_RLEBMPlace
	ibt	r0,#^SinTable
	romb
	from	r3
	lsr
	lsr
	lsr
	lsr
	lsr
	to	r1
	bic	#1
	iwt	r0,#<SinTable
	to	r14
	add	r1
	getb
	inc	r14
	getbh
	fmult
	move	r2,#(rloY+2)
	with	r2
	add	r10
	to	r8
	ldw	(r2)
	with	r8
	add	r0
	iwt	r0,#<CosTable
	to	r14
	add	r1
	getb
	inc	r14
	getbh
	fmult
	move	r2,#(rloX+2)
	with	r2
	add	r10
	to	r7
	ldw	(r2)
	with	r7
	add	r0
	from	rObj
	to	r2
	add	#rloX
	sub	r0
	stw	(r2)
	inc	r2
	inc	r2
	from	r7
	stw	(r2)
	inc	r2
	inc	r2
	stw	(r2)
	inc	r2
	inc	r2
	from	r8
	stw	(r2)
	inc	r2
	inc	r2
	move	r0,#rloZ
	add	r10
	ldw	(r0)
	add	r13
	stw	(r2)
	move	r1,#rloAngle
	with	r1
	add	rObj
	from	r5
	stw	(r1)
	jmp	r11
	nop
;
;	>>>   MANCUBUS FIREBALLS: LEFT/RIGHT ARM, AIMED/OUTWARD/PARALLEL ({MARK})   <<<
;
;	r3 = 1: Left Arm, 2: Aimed at the Target, 4: Outward
;
_RLEBirthManLA
	ibt	r3,#(1+2)
	bra	_RLEBirthMan
	nop
_RLEBirthManRA
	ibt	r3,#2
	bra	_RLEBirthMan
	nop
_RLEBirthManLO
	ibt	r3,#(1+4)
	bra	_RLEBirthMan
	nop
_RLEBirthManRO
	ibt	r3,#4
	bra	_RLEBirthMan
	nop
_RLEBirthManLP
	ibt	r3,#1
	bra	_RLEBirthMan
	nop
_RLEBirthManRP
	ibt	r3,#0
_RLEBirthMan
	move	(<ENRadiusPtr),r3		; (free during births)
	iwt	r15,#<_RLEBirthFireBall
	nop
;
;	>>>   A CHILD WAS PUT ON ITS PARENT: MANCUBUS FIREBALLS MOVE TO AN ARM ({MARK})   <<<
;
_RLEBirthDone
	move	r0,#rloMData
	add	rObj
	ldw	(r0)
	iwt	r1,#<modManFireBall
	sub	r1
	beq	_RLEBD100
	nop
	iwt	r15,#<_RLEB5000
	nop
_RLEBD100
	move	r4,(<ENRadiusPtr)
	move	r3,#rloAngle			; r5 = Angle to the Target
	with	r3
	add	r10
	to	r5
	ldw	(r3)
	ibt	r2,#0				; r2 = Turn, for the Left Arm
	from	r4
	and	#2
	beq	_RLEBD400
	nop
	move	r0,#rloTDistance		; Aimed: -MAN_ARM/Distance
	add	r10
	to	r1
	ldw	(r0)
	iwt	r0,#64				; (at least 64 away)
	cmp	r1
	blt	_RLEBD200
	nop
	move	r1,r0
_RLEBD200
	iwt	r0,#{round(MAN_ARM * 32768 / 3.14159265 / 128)}
_RLEBD300
	dec	r2
	sub	r1
	bpl	_RLEBD300
	nop
	with	r2				; *128
	swap
	with	r2
	asr
	bra	_RLEBD500
	nop
_RLEBD400
	from	r4
	and	#4
	beq	_RLEBD500
	nop
	iwt	r2,#{MAN_SPREAD}
_RLEBD500
	iwt	r3,#$4000
	from	r4
	and	#1
	bne	_RLEBD600
	nop
	with	r2				; Right Arm
	not
	inc	r2
	iwt	r3,#$c000
_RLEBD600
	with	r3				; Direction of the Arm
	add	r5
	with	r5				; Flight Angle
	add	r2
	ibt	r6,#({MAN_ARM}*2)
	iwt	r15,#<_RLEBMFinish
	nop
;
;	>>>   ARCH-VILE FIRE: BEFORE THE PLAYER'S EYES, NOT THE ENEMY'S ({MARK})   <<<
;
_RLEBirthVileFire
	move	r10,(<MPPlayerObject)
	move	r0,#<RandomNumI			; Pose and Distance
	ldb	(r0)
	to	r2
	and	#3
	iwt	r0,#inVileFire
	add	r2
	move	r1,#rloImage
	with	r1
	add	rObj
	stb	(r1)
	ibt	r6,#({VILE_NEAR}*2)
	from	r2
	and	#2
	beq	_RLEBV200
	nop
	ibt	r6,#({VILE_FAR}*2)
_RLEBV200
	move	r3,#rloAngle
	with	r3
	add	r10
	to	r3
	ldw	(r3)
	ibt	r13,#{VILE_FIRE_Z}
	link	#4
	iwt	r15,#<_RLEBMPlace
	nop
	move	r0,#rloVX			; The Player is still to move this update: where to?
	add	r10
	to	r1
	ldw	(r0)
	inc	r0
	inc	r0
	to	r2
	ldw	(r0)
	with	r1
	hib
	with	r1
	sex
	with	r2
	hib
	with	r2
	sex
	from	rObj
	to	r3
	add	#(rloX+2)
	from	r7
	add	r1
	stw	(r3)
	with	r3
	add	#4
	from	r8
	add	r2
	stw	(r3)
	move	r0,#rloSector			; The Player's Sector: always in view
	add	r10
	to	r6
	ldb	(r0)
	move	r0,#rloSector
	add	rObj
	from	r6
	stb	(r0)
	link	#4
	iwt	r15,#<_RLAddSectorObject
	nop
	iwt	r15,#<_RLEB6000			; No Birth Sound (the engine has no check for 'none')
	nop
'''


# ---- state machine additions (rlmobjects.a: r6 = StateCount, r4 = random number, r7 = target list, r9 = frames since
# the last update, r12 = the monster, r14 = state pointer; return to r11 with r0 = 0 (go on) or 1 (stop here))
STATE_CODE = f''';
;	>>>   SET THE STATE COUNTER (byte)   <<<
;
_RLMSD2Count
	to	rStateCount
	getb
	inc	r14
	jmp	r11
	sub	r0				; GO STATE
;
;	>>>   KEEP LOOKING AT THE TARGET UNTIL THE COUNTER EXPIRES   <<<
;
_RLMSD2Aim
	move	r0,#<(_RLEnemyTargetsE-2)	; Targetting List Full?
	sub	rEnemyTargets
	beq	_RLMSD2Aim2
	nop
	from	rObj
	stw	(rEnemyTargets)
	inc	rEnemyTargets
	inc	rEnemyTargets
_RLMSD2Aim2
	with	rStateCount
	sub	rFPSCount
	bpl	_RLMSD2Aim4
	nop
	jmp	r11
	sub	r0				; GO STATE
_RLMSD2Aim4
	move	r0,#1				; STOP STATE, This Code Again
	dec	r14
	jmp	r11
	dec	r14
;
;	>>>   REVENANT: PUNCH, RUN IN OR FIRE?   <<<
;
_RLMSD2RevNow
	inc	r14				; (skips _RLMSD2Rev's address)
	inc	r14
	move	rStateCount,#{REV_NOTICE}	; Just woke up: come closer first
	bra	_RLMSD2Rev5
	nop
_RLMSD2Rev
	move	r1,#rloTObj			; Has Enemy Acquired Target?
	with	r1
	add	rObj
	ldw	(r1)
	moves	r0,r0
	beq	_RLMSD2Rev4			; No
	inc	r1
	inc	r1
	ldw	(r1)				; Distance
	move	r2,#edFightDistance
	cmp	r2
	blt	_RLMSD2Rev2			; Punch
	nop
	iwt	r2,#{REV_DEAD_ZONE}
	cmp	r2
	blt	_RLMSD2Rev4			; Run In
	nop
	iwt	r0,#{REV_FIRE}
	sub	rRandomNum
	blt	_RLMSD2Rev4
	nop
_RLMSD2Rev2
	iwt	r15,#<_RLMSEnemyAnimState
	nop
_RLMSD2Rev4
	move	rStateCount,#{REV_THINK}
_RLMSD2Rev5
	with	r14				; Skip past Attack Data
	add	#4
	jmp	r11
	sub	r0				; GO STATE
'''

# animation call (rlmobjects2.a: r5 = count underflow (0 here), r6 = animation counter, r9 = frames since the last
# update, r12 = the missile, r14 = animation pointer; ROM bank of _MObjData)
HOME_CODE = f''';
;	>>>   REVENANT'S HOMING MISSILE: TURN TOWARDS THE PLAYER ({MARK})   <<<
;
;	127 degrees a second (Doom: 148); the speed follows rloAngle (_RLMoveObject3)
;
_RLMARevHome
	move	r3,r14				; Save AnimState Pointer
	ibt	r0,#^SinTable
	romb
	move	r1,(<MPPlayerObject)
	with	r1
	add	#(rloX+2)
	from	rObj
	to	r2
	add	#(rloX+2)
	to	r4
	ldw	(r2)
	ldw	(r1)
	to	r5				; r5 = Delta X
	sub	r4
	with	r1
	add	#4
	with	r2
	add	#4
	to	r4
	ldw	(r2)
	ldw	(r1)
	to	r4				; r4 = Delta Y
	sub	r4
	inc	r1				; Z Velocity = 16*(Player's Middle - Z)
	inc	r1
	inc	r2
	inc	r2
	to	r6
	ldw	(r2)
	ldw	(r1)
	sub	r6
	ibt	r6,#(odhPlayer/2)
	add	r6
	add	r0
	add	r0
	add	r0
	add	r0
	move	r1,#(rloVZ-rloZ)
	with	r1
	add	r2
	stw	(r1)
	with	r2				; Angle
	add	#(rloAngle-rloZ)
	ldw	(r2)
	lsr
	lsr
	lsr
	lsr
	lsr
	to	r1
	bic	#1
	iwt	r0,#<CosTable
	to	r14
	add	r1
	to	r6
	getb
	inc	r14
	with	r6
	getbh
	from	r4
	to	r4
	fmult					; Cosine*DeltaY
	iwt	r0,#<SinTable
	to	r14
	add	r1
	to	r6
	getb
	inc	r14
	with	r6
	getbh
	from	r5
	fmult					; Sine*DeltaX
	from	r4
	to	r4
	sub	r0				; > 0: The Player is to the Left
	from	rFPSCount			; Turn = Frames*384
	swap
	to	r1
	lsr
	with	r1
	add	r0
	with	r4
	add	#6
	bmi	_RLMARH200
	nop
	from	r4
	sub	#13
	bmi	_RLMARH300			; Straight Ahead
	nop
	ldw	(r2)
	add	r1
	bra	_RLMARH300
	sbk
_RLMARH200
	ldw	(r2)
	sub	r1
	sbk
_RLMARH300
	ibt	r0,#^_MObjData
	romb
	move	r14,r3				; Restore AnimState Pointer
	move	r6,#rloAnimCount
	with	r6
	add	rObj
	ibt	r5,#0				; No AnimCount Underflow
	jmp	r11
	nop
'''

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
           f"_RLMAD2Die\n\tiwt\tr15,#<_RLMA{PLAIN_DIE}Die\n\tnop\n" + HOME_CODE)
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
