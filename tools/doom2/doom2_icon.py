"""MAP30, the Icon of Sin (Episode 3 cartridge only).

  Brain    WAD thing 88 (BossBrain) becomes an object that never moves and that nothing can hit: not solid and no
           target, so blasts, the BFG and the aiming help pass it by. It stands behind the slot in the Icon's face,
           which doom2_psx closes with the brain texture (line BRAIN_LINE). A rocket that hits that wall level
           with the slot (HIT_LOW to HIT_HIGH) hurts the brain (_RLPMIcon in rlprojectiles.a). Rockets fly level,
           so the shot has to be timed during the lift's ride, as in Doom II. The brain wears the
           skull-on-a-pole image (the hidden head is left out).
  Spawner  the brain's animation loop calls _RLMAIconSpawn every SPAWN_TICS (easy skills: every other time)
           once the player has teleported into the arena. A random spot of the WAD's BossTargets (things 87)
           that no solid object occupies gets a flash, the teleport sound and a random monster.
           Doom's flying cube is left out.
  Voice    Doom II's own scream (DSBOSPN) when the brain is hit, and once when the player comes out of the teleporter:
           Doom II plays John Romero's backwards sentence there, 5 seconds that don't fit on the cartridge.
  Bodies   on this level a dying monster is removed instead of leaving a corpse: corpses keep their movable
           object slot (100 in all) and would stop the spawning, then the player's own rockets.
  Pillar   the map is the PC one (doom2_psx.PC_MAPS). Its switch (type 140, raise by 512) lifts the pillar in the
           slime pit; pressing the pillar then brings it down like a lift and it carries the player up to the
           brain. The engine lacks type 140: RIPDOOM sees the pillar at its top height (PILLAR_TOP) with its
           lift lines, doom2_objfix puts it back down (PILLAR_START) for the level's start, the switch runs
           the lift once (down, wait, up to the top) and the pillar's own lines answer only once it is up.
           32 higher than on PC (416), so that rockets fired from the top can be seen to fly over the slot.

The brain's unused fields carry the spawn: rloVX/rloVY = spot, rloAngle = height above the floor of a flash or
explosion, rloTDistance = pointer to the monster's type byte.
"""
import struct

MARK = 'Doom II'
BRAIN, SPOT, CYBER = 88, 87, 16
HEALTH = 600                  # a rocket does 48-384 (216 on average): about three
SPAWN_TICS = (15,) * 24       # 60ths of a second
BRAIN_LINE = 21               # the wall with the brain texture (doom2_psx.PC_LOWER_TEXTURES): x 2848-2912, height 384-416
# height of a rocket that counts: its body (8 high, as in Doom) touches the brain texture. A rocket leaves 28 above
# the player's feet and the lift does 120 a second: 0.33 s per ride (PC: 0.17 s, with a mouse and a higher frame
# rate); from the pillar's top it is at 476
HIT_LOW, HIT_HIGH = 376, 416
HIT_X, HIT_Y = 2880, 1400     # middle of the texture; the face's walls (21 and, below the hole, 3) are at y 1406 and 1408
SKIP_SPOTS = {(2880, 1088)}   # on the line of fire: a monster there would catch every rocket
MAX_MOBJS = 28                # no new monster while this many movable objects (rockets too) exist
CLEAR = 72                    # a spot is taken when something solid is this close (x and y)
ARENA_Y = -500                # the start room lies south of this
PILLAR_TAG, PILLAR_TOP, PILLAR_START = 2, 448, -96
PILLAR_USE, PILLAR_SWITCH = 66, 67       # free slots of _RLUseCode (rluse2.a)
BARS_TAG = 6                  # the PSX map's bars (none in the PC map)
# 32 equal chances, close to Doom's odds (the Arch-vile is the rarest there too)
KINDS = ['Trooper'] * 6 + ['Demon'] * 7 + ['ArchVile'] + ['CacoDemon'] * 4 + ['Mancubus'] * 4 + \
        ['Revenant', 'Arachnotron', 'PainElemental', 'HellKnight', 'BaronOfHell'] * 2
assert len(KINDS) == 32
FACE_X, FACE_Y = 2752, 1396   # explosions: x = FACE_X + 0..255 in front of the face

MONSTER = dict(name='IconBrain', thing=BRAIN, health=HEALTH, pain=255, odd=52, odh=32, move='_RLMVSoldier',
               close='0', far='0', frames=[], attack=[], custom=True,
               sounds=('0', '0', '0', 'sxIconPain', 'sxCyberDemonDie'))


def slot_number(map_names):
    """EMNUM of the slot that holds MAP30 (mission<<8 | episode)."""
    i = map_names.index('MAP30')
    return ((i % 9 + 1) << 8) + i // 9 + 1


def states():
    img = '(inSkullOnPole)'
    s = f";\n;\t* * * * * * *       ICON OF SIN BRAIN ({MARK})       * * * * * * *\n;\n"
    s += ("mosICONBRAIN_SLEEP\nmosICONBRAIN_SLEEP0\n\tdc.w\t<_RLMSIconWait\n\tdc.w\t<_RLMSWait\n"
          "\tdc.w\t<_RLMSState,<mosICONBRAIN_SLEEP0\nmoaICONBRAIN_SLEEP\n")
    s += ''.join(f"\tdc.b\t{t}\n\tdc.b\t{img}\n\tdc.b\t$81\n\tdc.w\t<_RLMAIconGate\n" for t in SPAWN_TICS)
    s += (f"\tdc.b\t$81\n\tdc.w\t<_RLMAIconSpawn\n\tdc.b\t1\n\tdc.b\t{img}\n\tdc.b\t$80\n\tdc.w\t<moaICONBRAIN_SLEEP\n\n"
          "mosICONBRAIN_DAMAGE\n\tdc.w\t<_RLMSEnemyDamage,<moaICONBRAIN_DAMAGE,<moaICONBRAIN_DIE\n"
          "\tdc.w\t<_RLMSWait\n\tdc.w\t<_RLMSState,<mosICONBRAIN_SLEEP0\n"
          f"moaICONBRAIN_DAMAGE\n\tdc.b\t20\n\tdc.b\t{img}\n\tdc.b\t$80\n\tdc.w\t<moaICONBRAIN_SLEEP\n"
          "moaICONBRAIN_DIE\n")
    for k in range(14):
        s += f"\tdc.b\t$81\n\tdc.w\t<_RLMAIconBoom\n\tdc.b\t{14 if k < 13 else 60}\n\tdc.b\t{img}\n"
    s += f"\tdc.b\t$81\n\tdc.w\t<_RLMAIconDie\n\tdc.b\t1\n\tdc.b\t{img}\n\n"
    # the flash a monster arrives in (rocket burst) and the face's explosions (barrel burst): harmless
    s += "mosICONFX\n\tdc.w\t<_RLMSHalt\n"
    for lab, im in (('moaICONFLASH', 'inMissile+{}'), ('moaICONBOOM', 'inBarrelExp+{}')):
        b = 1 if 'Missile' in im else 0
        s += f"{lab}\n" + ''.join(f"\tdc.b\t8\n\tdc.b\t({im.format(b + k)})\n" for k in range(3))
        s += f"\tdc.b\t$81\n\tdc.w\t<_RLMAProjectileDie\n\tdc.b\t1\n\tdc.b\t({im.format(b + 2)})\n\n"
    return s


def data(spots):
    """After the MObjData records (same ROM bank): flash/explosion records, spot and monster tables."""
    s = ''
    for name, anim, ot, snd in (('IconFlash', 'moaICONFLASH', 'otMissile', 'sxTeleport'),
                                ('IconBoom', 'moaICONBOOM', 'otBarrelExp', 'sxBarrelExplode')):
        s += (f";\n;\t>>>   {name.upper()} ({MARK})   <<<\n;\nmod{name}\n\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t<mosICONFX\n"
              f"\tdc.w\t<{anim}\n\tdc.b\t0\n\tdc.w\t<mosICONFX\n\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t<{snd}\n"
              f"\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t0\n\tdc.w\t0\n\tdc.b\t(rlpfMovable|rlpfActive)\n\tdc.b\t{ot}\n")
    s += f"IconSpots\t\t\t\t\t; {MARK}: MAP30 BossTargets (X,Y)\n"
    s += ''.join(f"\tdc.w\t{x},{y}\n" for x, y in spots)
    s += f"IconKinds\t\t\t\t\t; {MARK}: monster record, type, 0\n"
    return s + ''.join(f"\tdc.w\t<mod{k}\n\tdc.b\tot{k},0\n" for k in KINDS)


_QUEUE = ("\tmove\tr0,#<(_RLEnemyAttacksE-4)\t; Attack list full?\n\tsub\tr8\n\tbeq\t{no}\n\tnop\n"
          "\tfrom\tr12\n\tstw\t(r8)\n\tinc\tr8\n\tinc\tr8\n\tiwt\tr0,#<{code}\n\tstw\t(r8)\n\tinc\tr8\n\tinc\tr8\n")
_RANDOM = ("\tmove\tr0,#^RandomTable\t\t; Random number\n\tromb\n\tmove\tr0,#<RandomNumI\n\tto\tr14\n\tldb\t(r0)\n"
           "\tmove\tr0,r14\n\tinc\tr0\n\tsbk\n\tto\t{r}\n\tgetb\n")


def anim_code(slot, bars):
    """rlmobjects2.a, after its cache block. Registers there: r5 count, r6, r7, r8 attack list, r9, r10, r11
    return, r12 object, r13, r14 are in use; r0-r4 are free."""
    s = (f";\n;\t>>>   {MARK.upper()} MAP30: THE ICON OF SIN   <<<\n;\n"
         "_RLMSIconWait\t\t\t\t\t; State: wait 100 frames (no awake sound)\n"
         "\tmove\tr6,#100\n\tjmp\tr11\n\tsub\tr0\n"
         "_RLMAIconGate\t\t\t\t\t; Brain: never solid, never a target. And, once, its scream:\n"
         "\tmove\tr1,#rloFlags\n\twith\tr1\n\tadd\tr12\n\tldb\t(r1)\n"
         "\tiwt\tr3,#(rlpfSolid|rlpfTarget)\n\tand\tr3\n\tbeq\t_RLMAIcon900\t\t; (done)\n\tnop\n"
         "\tmove\tr2,(<MPPlayerObject)\n\tmove\tr0,#(rloY+2)\n\tadd\tr2\n\tldw\t(r0)\n"
         f"\tiwt\tr4,#{ARENA_Y}\n\tcmp\tr4\t\t\t\t; Not through the teleporter yet?\n\tblt\t_RLMAIcon900\n\tnop\n"
         "\tldb\t(r1)\n\tbic\tr3\n\tstb\t(r1)\n"
         "\tmove\tr0,#rloTObj\n\tadd\tr12\n\tfrom\tr2\n\tstw\t(r0)\n"
         + _QUEUE.format(no='_RLMAIcon900', code='_RLEAIconScream') + "\tjmp\tr11\n\tnop\n"
         "_RLMAIconSpawn\n\tmove\tr1,(<MPPlayerObject)\n\tmove\tr0,#(rloY+2)\n\tadd\tr1\n\tldw\t(r0)\n"
         f"\tiwt\tr2,#{ARENA_Y}\n\tcmp\tr2\t\t\t\t; Still in the start room?\n\tblt\t_RLMAIcon900\n\tnop\n"
         "\tmove\tr0,#rloTObj\t\t\t; Attacks need a target: the player\n\tadd\tr12\n\tfrom\tr1\n\tstw\t(r0)\n"
         + _QUEUE.format(no='_RLMAIcon900', code='_RLEAIconSpawn') +
         "_RLMAIcon900\n\tjmp\tr11\n\tnop\n"
         "_RLMAIconBoom\n\tmove\tr1,(<MPPlayerObject)\n"
         "\tmove\tr0,#rloTObj\n\tadd\tr12\n\tfrom\tr1\n\tstw\t(r0)\n"
         + _QUEUE.format(no='_RLMAIcon900', code='_RLEAIconBoom') + "\tjmp\tr11\n\tnop\n"
         "_RLMAIconDie\t\t\t\t\t; Level (and game) won\n"
         "\tmove\tr0,#11\n\tmove\t(<ExitLevel),r0\n\tiwt\tr15,#<_RLMAEnemyDie\n\tnop\n"
         f";\n;\t>>>   A MONSTER HAS DIED: NO CORPSE ON MAP30 ({MARK})   <<<\n;\n"
         f"_RLMAIconEnemyDie\n\tmove\tr0,(<EMNUM)\n\tiwt\tr1,#{slot}\n\tsub\tr1\n\tbeq\t_RLMAIcon950\n\tnop\n"
         "\tiwt\tr15,#<_RLMAEnemyDie\n\tnop\n_RLMAIcon950\n\tiwt\tr15,#<_RLMAEnemyDie2\n\tnop\n"
         f";\n;\t>>>   CYBERDEMON: ITS DEATH LOWERS THE BOOTH'S BARS ON MAP30 ({MARK})   <<<\n;\n"
         f"_RLMAIconCyberDie\n\tmove\tr0,(<EMNUM)\n\tiwt\tr1,#{slot}\n\tsub\tr1\n\tbeq\t_RLMAIconC5\n\tnop\n"
         "\tiwt\tr15,#<_RLMAEnemyDie\n\tnop\n"
         "_RLMAIconC5\n\tmove\t(<ENTObj),rMObjPtr\n\tmove\t(<ENRadiusPtr),rRadiusDamages\n"
         "\tmove\t(<ENEnemy),rObj\n\tmove\t(<ENBirthsPtr),rEnemyAttacks\n")
    if not bars:
        s += "\tiwt\tr15,#<_RLMABaronOfHellDie2\n\tnop\n"
    for i, (sec, h) in enumerate(bars):
        nxt = f'_RLMAIconC{6 + i}' if i + 1 < len(bars) else '_RLMABaronOfHellDie2'
        s += (f"\tiwt\tr6,#{sec}\t\t\t; Sector\n\tiwt\tr5,#{h}\t\t\t; Destination Height\n"
              f"\tiwt\tr7,#(_TPCFloorLower-_TPlatformCode)\n\tiwt\tr12,#<{nxt}\n"
              f"\tiwt\tr15,#<_RLAddPlatformFloor\n\tnop\n")
        if i + 1 < len(bars):
            s += f"{nxt}\n"
    return s


def hit_code(slot):
    """rlprojectiles.a, after its cache block: r2 = the wall or object that rObj (r12) ran into."""
    return (f";\n;\t>>>   A ROCKET ON THE ICON'S BRAIN TEXTURE, LEVEL WITH THE SLOT, HURTS THE BRAIN ({MARK})   <<<\n;\n_RLPMIcon\n"
            "\tmove\tr0,#rlmlLX1\t\t\t; A wall of the face, centred on the brain?\n\tadd\tr2\n\tto\tr1\n\tldw\t(r0)\n"
            "\tmove\tr0,#rlmlLX2\n\tadd\tr2\n\tldw\t(r0)\n\tadd\tr1\n"
            f"\tiwt\tr1,#{2 * HIT_X}\n\tsub\tr1\n\tbne\t_RLPMIcon9\n\tnop\n"
            "\tmove\tr0,#rlmlLY1\n\tadd\tr2\n\tldw\t(r0)\n"
            f"\tiwt\tr1,#{HIT_Y}\n\tsub\tr1\n\tlsr\n\tlsr\n\tlsr\n\tlsr\n\tbne\t_RLPMIcon9\n\tnop\n"
            "\tmove\tr0,#(rloX+2)\t\t\t; At the brain texture (64 wide)?\n\tadd\trObj\n\tldw\t(r0)\n"
            f"\tiwt\tr1,#{HIT_X - 32}\n\tsub\tr1\n\tbmi\t_RLPMIcon9\n\tnop\n"
            "\tiwt\tr1,#65\n\tsub\tr1\n\tbpl\t_RLPMIcon9\n\tnop\n"
            f"\tmove\tr0,(<EMNUM)\n\tiwt\tr1,#{slot}\n\tsub\tr1\n\tbne\t_RLPMIcon9\n\tnop\n"
            "\tfrom\trObj\n\tadd\t#rloType\n\tldb\t(r0)\n\tiwt\tr1,#otMissile\n\tsub\tr1\n\tbne\t_RLPMIcon9\n\tnop\n"
            "\tmove\tr0,#rloZ\n\tadd\trObj\n\tldw\t(r0)\n"
            f"\tiwt\tr1,#{HIT_LOW}\n\tsub\tr1\n\tbmi\t_RLPMIcon9\n\tnop\n"
            f"\tiwt\tr1,#{HIT_HIGH - HIT_LOW}\n\tsub\tr1\n\tbpl\t_RLPMIcon9\n\tnop\n"
            "\tiwt\tr6,#<_RLMObjects\t\t; Find the Brain\n\tiwt\tr3,#MaxRLMObjects\n\tiwt\tr4,#rloSize\n"
            "_RLPMIcon2\n\tldw\t(r6)\n\tinc\tr0\n\tbeq\t_RLPMIcon3\t\t\t; Unused\n\tnop\n"
            "\tfrom\tr6\n\tadd\t#rloType\n\tldb\t(r0)\n\tiwt\tr1,#otIconBrain\n\tsub\tr1\n\tbne\t_RLPMIcon3\n\tnop\n"
            "\tmove\trTObj,r6\n\tiwt\tr15,#<_RLPM6000\t\t\t; Damage it\n\tnop\n"
            "_RLPMIcon3\n\twith\tr6\n\tadd\tr4\n\tdec\tr3\n\tbne\t_RLPMIcon2\n\tnop\n"
            "_RLPMIcon9\n\tiwt\tr15,#<_RLPM5500\n\tnop\n")


def sound_code():
    """rlsound2.a, start of _RLSoundEffect (r3 = sound - 1): the Icon is heard at full volume all over its arena, as
    in Doom; other sounds fade out at 1024 units."""
    return ("\tiwt\tr0,#<(sxIconPain-1)\n\tsub\tr3\n\tbne\t_RLSEIcon9\n\tnop\n"
            "\tibt\tr3,#ICON_EFF\n\tiwt\tr1,#$fe\n\tiwt\tr15,#<_RLSoundEffect2\n\tnop\n_RLSEIcon9\n")


def attack_code(nspots):
    """rlenemies5.a, end of file. rObj (r12) = the brain, r11 = attack list pointer (kept)."""
    near = lambda off, reg, k: (
        f"\tmove\tr0,#({off}+2)\n\tadd\tr5\n\tldw\t(r0)\n\tsub\t{reg}\n\tbpl\t_RLEIS{k}\n\tnop\n\tnot\n\tinc\tr0\n"
        f"_RLEIS{k}\n\tiwt\tr1,#{CLEAR}\n\tsub\tr1\n\tbpl\t_RLEIS300\n\tnop\n")
    return (f";\n;\t>>>   ICON OF SIN: BRING A MONSTER IN ({MARK})   <<<\n;\n"
            "_RLEAIconScream\n\tmove\tr1,#rlmodDamageSound\n\tiwt\tr15,#<_RLEA5000\n\tnop\n"
            "_RLEIS900\n\tiwt\tr15,#<_RLEA8000\n\tnop\n_RLEAIconSpawn\n"
            f"\tmove\tr0,(<RLNumMObjs)\t\t; Enough of them?\n\tiwt\tr1,#{MAX_MOBJS}\n\tcmp\tr1\n"
            "\tbge\t_RLEIS900\n\tnop\n"
            "\tmove\tr0,(<SkillLevel)\t\t; Easy skills: every other time\n\tsub\t#2\n\tbpl\t_RLEIS050\n\tnop\n"
            "\tiwt\tr1,#<(BaronOfHellCount+1)\n\tldb\t(r1)\n\tnot\n\tstb\t(r1)\n\tlob\n\tbne\t_RLEIS900\n\tnop\n"
            "_RLEIS050\n" + _RANDOM.format(r='r2') +
            f"\tfrom\tr2\n\tumult\t#{nspots}\n\thib\n\tmove\tr3,r0\t\t\t\t; Random spot\n\tibt\tr4,#{nspots}\n"
            "_RLEIS100\n\tmove\tr0,#^_MObjData\n\tromb\n"
            "\tfrom\tr3\n\tadd\tr3\n\tadd\tr0\n\tiwt\tr1,#<IconSpots\n\tto\tr14\n\tadd\tr1\n"
            "\tto\tr7\n\tgetb\n\tinc\tr14\n\twith\tr7\n\tgetbh\n\tinc\tr14\n"
            "\tto\tr8\n\tgetb\n\tinc\tr14\n\twith\tr8\n\tgetbh\n"
            ";\n;\t>>>   IS THE SPOT FREE?   <<<\n;\n"
            "\tiwt\tr5,#<_RLMObjects\n\tiwt\tr6,#MaxRLMObjects\n"
            "_RLEIS200\n\tldw\t(r5)\n\tinc\tr0\n\tbeq\t_RLEIS300\t\t\t; Unused object\n\tnop\n"
            "\tfrom\tr5\n\tadd\t#rloFlags\n\tldb\t(r0)\n\tand\t#rlpfSolid\n\tbeq\t_RLEIS300\n\tnop\n"
            + near('rloX', 'r7', 210) + near('rloY', 'r8', 220) +
            f"\tinc\tr3\t\t\t\t; Taken: next spot\n\tfrom\tr3\n\tsub\t#{nspots}\n\tbne\t_RLEIS250\n\tnop\n"
            "\tmove\tr3,#0\n_RLEIS250\n\tdec\tr4\n\tbne\t_RLEIS260\n\tnop\n\tiwt\tr15,#<_RLEA8000\t\t\t; All taken\n\tnop\n_RLEIS260\n"
            "\tiwt\tr15,#<_RLEIS100\n\tnop\n"
            "_RLEIS300\n\tmove\tr0,#rloSize\n\twith\tr5\n\tadd\tr0\n\tdec\tr6\n\tbne\t_RLEIS200\n\tnop\n"
            ";\n;\t>>>   A FLASH AND A MONSTER   <<<\n;\n"
            "\tmove\tr0,#rloVX\n\tadd\tr12\n\tfrom\tr7\n\tstw\t(r0)\n\tinc\tr0\n\tinc\tr0\n\tfrom\tr8\n\tstw\t(r0)\n"
            "\tinc\tr0\n\tinc\tr0\n\tibt\tr1,#20\t\t\t; rloAngle: flash 20 above the floor\n\tfrom\tr1\n\tstw\t(r0)\n"
            + _RANDOM.format(r='r2') +
            "\tmove\tr0,#^_MObjData\n\tromb\n\tiwt\tr0,#31\n\tand\tr2\n\tadd\tr0\n\tadd\tr0\n\tiwt\tr1,#<IconKinds\n"
            "\tto\tr14\n\tadd\tr1\n\tto\tr3\n\tgetb\n\tinc\tr14\n\twith\tr3\n\tgetbh\n\tinc\tr14\n"
            "\tmove\tr0,#rloTDistance\n\tadd\tr12\n\tfrom\tr14\n\tstw\t(r0)\n"
            "\tmove\tr4,(<ENBirthsPtr)\n\tiwt\tr0,#<modIconFlash\n\tstw\t(r4)\n\tinc\tr4\n\tinc\tr4\n"
            "\tfrom\tr12\n\tstw\t(r4)\n\tinc\tr4\n\tinc\tr4\n\tiwt\tr0,#<_RLEBirthIconFX\n\tstw\t(r4)\n"
            "\tinc\tr4\n\tinc\tr4\n\tmove\t(<ENBirthsPtr),r4\n"
            "\tmove\tr0,r3\n\tiwt\tr1,#<_RLEBirthIconMonster\n\tiwt\tr15,#<_RLEAQEnemyBirth\n\tnop\n"
            f";\n;\t>>>   ICON OF SIN: AN EXPLOSION ON ITS FACE ({MARK})   <<<\n;\n_RLEAIconBoom\n"
            + _RANDOM.format(r='r2') +
            f"\tiwt\tr0,#{FACE_X}\n\tadd\tr2\n\tmove\tr1,#rloVX\n\twith\tr1\n\tadd\tr12\n\tstw\t(r1)\n\tinc\tr1\n\tinc\tr1\n"
            f"\tiwt\tr0,#{FACE_Y}\n\tstw\t(r1)\n\tinc\tr1\n\tinc\tr1\n"
            + _RANDOM.format(r='r2') +
            "\tibt\tr0,#40\t\t\t; Height above the floor\n\tadd\tr2\n\tstw\t(r1)\n"
            "\tiwt\tr0,#<modIconBoom\n\tiwt\tr1,#<_RLEBirthIconFX\n\tiwt\tr15,#<_RLEAQEnemyBirth\n\tnop\n"
            # ---- birth routines: r4 = &rloFlags, r10 = the brain, r12 = the new object
            f";\n;\t>>>   BIRTH THE ICON'S MONSTER / FLASH / EXPLOSION ({MARK})   <<<\n;\n_RLEBirthIconMonster\n"
            "\tmove\tr0,#rloTDistance\t\t; Flags/Type (monster records carry none)\n\tadd\tr10\n\tto\tr14\n\tldw\t(r0)\n"
            "\tmove\tr0,#^_MObjData\n\tromb\n\tgetb\n\tswap\n"
            "\tiwt\tr1,#(rlpfMovable|rlpfActive|rlpfSolid|rlpfTarget)\n\tor\tr1\n\tstw\t(r4)\n"
            "\tmove\tr0,(<EMTOTALKILLS)\t; Keeps the kill percentage at 100 or less\n\tinc\tr0\n\tmove\t(<EMTOTALKILLS),r0\n"
            "_RLEBirthIconFX\n"
            "\tmove\tr0,#rloVX\n\tadd\tr10\n\tto\tr7\n\tldw\t(r0)\n\tinc\tr0\n\tinc\tr0\n\tto\tr8\n\tldw\t(r0)\n"
            "\tfrom\tr12\n\tto\tr2\n\tadd\t#rloX\n\tsub\tr0\n\tstw\t(r2)\n\tinc\tr2\n\tinc\tr2\n\tfrom\tr7\n\tstw\t(r2)\n"
            "\tinc\tr2\n\tinc\tr2\n\tstw\t(r2)\n\tinc\tr2\n\tinc\tr2\n\tfrom\tr8\n\tstw\t(r2)\n"
            "\tmove\tr2,#rloVX\n\twith\tr2\n\tadd\tr12\n\tstw\t(r2)\n\tinc\tr2\n\tinc\tr2\n\tstw\t(r2)\n\tinc\tr2\n\tinc\tr2\n"
            "\tiwt\tr0,#$c000\t\t\t; Facing south\n\tstw\t(r2)\n"
            "\tlink\t#4\n\tiwt\tr15,#<_RLGetXYSector\n\tnop\n"
            "\tmove\tr0,#rloSector\n\tadd\tr12\n\tfrom\tr6\n\tstb\t(r0)\n"
            "\tfrom\tr6\n\tumult\t#rlsdSize\n\tiwt\tr1,#<(_RLSectorData+rlsdFloorHeight)\n\tadd\tr1\n\tto\tr3\n\tldw\t(r0)\n"
            "\tfrom\tr12\n\tadd\t#rloFlags\n\tldb\t(r0)\n\tand\t#rlpfSolid\n\tbne\t_RLEBI200\t\t\t; A monster: on the floor\n\tnop\n"
            "\tmove\tr0,#rloAngle\n\tadd\tr10\n\tldw\t(r0)\n\twith\tr3\n\tadd\tr0\n"
            "_RLEBI200\n\tmove\tr0,#rloZ\n\tadd\tr12\n\tfrom\tr3\n\tstw\t(r0)\n"
            "\tiwt\tr15,#<_RLEB5000\t\t\t; Finish Birthing MObj\n\tnop\n")


def map_info(rows):
    """(spots, bars) from the converted MAP30: rows = (things, lines, sides, sectors)."""
    things, lines, sides, secs = rows
    spots = [(t[0], t[1]) for t in things if t[3] == SPOT and (t[0], t[1]) not in SKIP_SPOTS]
    bars = []
    for k, sec in enumerate(secs):
        if sec[6] != BARS_TAG:
            continue
        nb = set()
        for (_, _, _, _, _, s1, s2) in lines:
            if s2 != 0xFFFF and k in (sides[s1][5], sides[s2][5]):
                nb |= {sides[s1][5], sides[s2][5]} - {k}
        bars.append((k, min(secs[x][0] for x in nb)))
    assert 1 <= len(spots) <= 15, (spots, bars)
    return spots, bars


def pillar_sector(rows):
    k = [i for i, s in enumerate(rows[3]) if s[6] == PILLAR_TAG]
    assert len(k) == 1 and rows[3][k[0]][0] == PILLAR_TOP, k
    things, lines, sides, secs = rows
    assert any(secs[sides[s][5]][0] == secs[sides[s][5]][1] for s in lines[BRAIN_LINE][5:7]), 'the closed slot'
    return k[0]


def switch_code(sector):
    """rluse2.a: the pillar's lines and its switch. On entry r3 = the line's flags, r4 = tag<<8 | type."""
    return f""";
;	* * * * * * *       MAP30: THE PILLAR'S LINES AND ITS SWITCH ({MARK})       * * * * * * *
;
_UIconPillar
	iwt	r1,#<(_RLSectorData+({sector}*rlsdSize)+rlsdFloorHeight)
	ldw	(r1)				; Pillar still down (or on its way)?
	add	r0
	bpl	_UIconPillar5			; No
	nop
	iwt	r15,#<_RU2XY12000		; Yes, "no way"
	nop
_UIconPillar5
	with	r4				; Tag, Type 62 (its entry in the lift data)
	hib
	with	r4
	swap
	iwt	r1,#62
	with	r4
	or	r1
	iwt	r15,#<_ULift
	nop
_UIconSwitch
	link	#4				; Add Switch Toggle Task
	iwt	r15,#<_RLAddToggle
	nop
	with	r4
	hib
	with	r4
	swap
	iwt	r1,#62
	with	r4
	or	r1
	iwt	r15,#<_ULiftOnce		; USED, and the lift: down, wait, up
	nop
"""
