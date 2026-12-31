"""Doom II engine patches. Idempotent.

Chaingunner (Doom II thing 65) as a new movable object type right after the Spider Mastermind:
  levels    RIPDOOM keeps its table; doom2_objfix.py renumbers its OBJECTS output to match.
  engine    otChainGunner + size equates (rlobjects.i), images (rlimages.i, appended in
            doom2_art.NEW_IMAGES order), _ObjData, RLMObjData, modChainGunner (health 70, pain 66%),
            state table (aim, then 6 quick shots), dies into a chaingun pickup (_RLItemCode + messages).

usage: py tools/doom2/doom2_engine.py --fx doom2-fx      (then rebuild RIPDOOM, rip levels, relink)
"""
import argparse
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'heretic'))
import heretic_cheats_asm as ca  # noqa: E402  (Src: anchored, idempotent text edits)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from doom2_art import DROP_SLOTS, NEW_IMAGES, TRIM  # noqa: E402
import doom2_cast as cast  # noqa: E402
import doom2_monsters as dm  # noqa: E402

ca.BACKUP = os.path.join(ca.ROOT, 'build', 'doom2', 'asm_backup')
MARK = 'Doom II'
FORK = os.path.join(ca.ROOT, 'DOOM-FX-master', 'DOOM-FX-master_community_fork')

# Switch types the retail game never needed: _RLUseCode slots 49, 64, 65 (doom2_levels.SWITCHES sends the
# lines there; RIPDOOM doesn't know them, so doom2_objfix writes type and "usable" flag into its LINES)
SWITCH_ROWS = (('049', '_UCrusher'), ('064', '_ULightOn'), ('065', '_ULightOff'))
SWITCH_CODE = f''';
;	* * * * * * *       CRUSHER SWITCH (S1, TYPE 49) ({MARK})       * * * * * * *
;
;	Uses the CEILINGS entry that the map's walk-over crusher line with the same tag has
;
_UCrusher
	ldb	(r3)				; Get LineFlags
	or	#rllfUsed			; USED
	stb	(r3)
	with	r4				; R4 = LineTag.B
	hib
	move	r0,#<(EMSECTORS+2)		; Bank of EM Data
	ldb	(r0)
	romb
	move	r14,(<EMCEILINGS)		; Base of CeilingData
_UCrush3
	getb					; Get CeilingTag
	inc	r14
	sub	r4				; CeilingTag = LineTag?
	beq	_UCrush5			; Yes!
	inc	r14				; Move to #Sectors
	to	r2
	getb
_UCrush4
	with	r14				; Skip this Sector and its LineList
	add	#(rlpcsNumLines+1)
	getb
	add	r0
	with	r14
	add	r0
	dec	r2
	bne	_UCrush4
	nop
	bra	_UCrush3			; Next CeilingData
	inc	r14
_UCrush5
	move	(<ULSector),r14			; Save CeilingData Pointer
	getb					; R0 = #SECTORS
	move	(<ULCount),r0
	iwt	r12,#<_UCrush6
_UCrush6
	move	r0,(<ULCount)			; Get Counter
	dec	r0
	bmi	_UCrush9
	nop
	move	(<ULCount),r0
	move	r14,(<ULSector)			; Get CeilingData Pointer
	inc	r14
	move	r10,r14				; R10 = CEILINGDATA
	to	r6				; R6 = CEILINGSECTOR
	getb
	inc	r14
	to	r5				; R5 = MAXIMUM CEILING HEIGHT
	getb
	inc	r14
	with	r5
	getbh
	with	r14				; Get #Lines
	add	#(rlpcsNumLines-(rlpcsMaxHeight+1))
	getb
	add	r0
	add	r14
	move	(<ULSector),r0			; Next Sector
	iwt	r7,#(_TPCCrushingCeiling-_TPlatformCode)
	iwt	r15,#<_RLAddPlatformCeiling
	nop
_UCrush9
	iwt	r15,#<_RU2XY11000
	nop
;
;	* * * * * * *       LIGHT SWITCHES (SR, TYPES 138/139) ({MARK})       * * * * * * *
;
_ULightOff
_ULightOn
	link	#4				; Add Switch Toggle Task
	iwt	r15,#<_RLAddToggle
	nop
	ldb	(r3)				; Get LineFlags
	or	#rllfUsed			; USED
	stb	(r3)
	iwt	r5,#$00				; LightLevel = $00 = ON
	iwt	r1,#65				; LineType = OFF?
	from	r4
	lob
	sub	r1
	bne	_ULights2			; No
	nop
	iwt	r5,#$f7				; LightLevel = $F7 = OFF
_ULights2
	with	r4				; R4 = LineTag
	hib
	move	r0,#<(EMSECTORS+2)		; Bank of EM Data
	ldb	(r0)
	romb
	move	r14,(<EMSECTORS)		; Base of Sectors
	move	r3,#<(_RLSectorData+rlsdLightLevel-rlsdSize)
	iwt	r2,#$4c				; END OF SECTORS MARKER
_ULights3
	with	r3				; Next Sector
	add	#rlsdSize
	getb					; Get SectorType
	sub	r2
	beq	_ULights9
	nop
	with	r14				; Get SectorTag
	add	#rlsTag
	getb
	inc	r14
	sub	r4				; SectorTag = LineTag?
	bne	_ULights3			; No
	nop
	from	r5				; Set New LightLevel
	stb	(r3)
	bra	_ULights3
	nop
_ULights9
	iwt	r15,#<_RU2XY11000
	nop
'''

# Falling as on PC: the engine drops everything 16 units per 1/20 s from the first moment, so PC running jumps
# (MAP11's platform, MAP14, MAP17, MAP19) fall short. The player now speeds up from rest when the floor is more
# than FALL_STEP below; smaller drops (stairs, lifts) keep the stock speed. FALL_ACCEL (8.8 units per (1/20 s)^2) is
# PC gravity scaled to Doom-FX's slower run (1.7), a little less for margin.
FALL_STEP = 40
FALL_CODE = f'''
;
;	* * * * * * *       PLAYER FALLS AS ON PC ({MARK})       * * * * * * *
;
;	r1 = Object Z, r2 = FloorHeight, r3 = FPSRatio, r6 = Stock Drop; returns R0 = New Z at _RLMO2200
;
_RLPlayerFall
	move	r0,(<MPPlayerObject)		; Is this the Player?
	sub	rObj
	bne	_RLPF800			; No, Stock Gravity
	nop
	move	r4,(<PlayerFall)		; Falling Already?
	moves	r0,r4
	bne	_RLPF400			; Yes
	nop
	from	r1				; Height above Floor
	sub	r2
	iwt	r4,#{FALL_STEP + 1}
	sub	r4
	blt	_RLPF800			; Stairs or Lift, Stock Gravity
	nop
	ibt	r4,#0
_RLPF400
	from	r3				; New Speed = Speed + 1.5*FPSRatio
	lsr
	add	r3
	add	r4
	move	(<PlayerFall),r0
	add	r4				; Average of Old and New Speed
	asr					; (< 0: thrown up by an Arch-vile)
	move	r6,r3				; * FPSRatio, Whole Pixels
	lmult
	with	r1				; New Z
	sub	r0
	move	r0,(<PlayerFall)
	moves	r0,r0
	bpl	_RLPF500
	nop
	move	r0,#rloSector			; Rising: not through the Ceiling
	add	rObj
	ldb	(r0)
	umult	#rlsdSize
	iwt	r4,#<(_RLSectorData+rlsdFloorHeight+2)
	add	r4
	ldw	(r0)
	iwt	r4,#odhPlayer
	sub	r4
	cmp	r1
	bge	_RLPF500
	nop
	move	r1,r0
	ibt	r0,#1
	move	(<PlayerFall),r0
_RLPF500
	move	r0,r1
	to	r4				; On the Floor?
	sub	r2
	bmi	_RLPF600			; Yes
	nop
	bne	_RLPF700			; No
	nop
_RLPF600
	ibt	r4,#0				; Landed
	move	(<PlayerFall),r4
	bra	_RLPF700
	nop
_RLPF800
	from	r1				; Stock Gravity
	sub	r6
_RLPF700
	iwt	r4,#rloZ			; _RLMO2200 stores with SBK: read Object's Z again
	with	r4
	add	rObj
	to	r4
	ldw	(r4)
	iwt	r15,#<_RLMO2200
	nop
'''

CG_STATES = f'''
;
;	* * * * * * *       CHAINGUNNER STATE TABLE ({MARK})       * * * * * * *
;
mosCHAINGUNNER_SLEEP
	dc.w	<_RLMSEnemySleep,<moaCHAINGUNNER_MOVE,<mosCHAINGUNNER_AWAKE
mosCHAINGUNNER_SLEEP0
	dc.w	<_RLMSWait
	dc.w	<_RLMSQEnemyTarget
	dc.w	<_RLMSState,<mosCHAINGUNNER_SLEEP
moaCHAINGUNNER_SLEEP
	dc.b	6				; A1
	dc.b	(inChainGunnerWalk+0)
	dc.b	6				; C1
	dc.b	(inChainGunnerWalk+1)
	dc.b	$80
	dc.w	<moaCHAINGUNNER_SLEEP

mosCHAINGUNNER_AWAKE
	dc.w	<_RLMSEnemyAwake
	dc.w	<_RLMSWait
mosCHAINGUNNER_MOVE
	dc.w	<_RLMSQEnemyTarget
	dc.w	<_RLMSEnemyMove,<moaCHAINGUNNER_ATTACK,<mosCHAINGUNNER_ATTACK
	dc.w	<_RLMSQEnemyMove
	dc.w	<_RLMSState,<mosCHAINGUNNER_MOVE
moaCHAINGUNNER_MOVE
	dc.b	6				; A1
	dc.b	(inChainGunnerWalk+0)
	dc.b	6				; C1
	dc.b	(inChainGunnerWalk+1)
	dc.b	$80
	dc.w	<moaCHAINGUNNER_MOVE

mosCHAINGUNNER_ATTACK
	dc.w	<_RLMSWait
	dc.w	<_RLMSState,<mosCHAINGUNNER_MOVE
moaCHAINGUNNER_ATTACK
	dc.b	12				; E1 (aim)
	dc.b	(inChainGunnerShoot+0)
''' + ''.join('''	dc.b	$81				; F1 (fire)
	dc.w	<_RLMAQEnemyAttack,<_RLEAShoot
	dc.b	3
	dc.b	(inChainGunnerShoot+1)
	dc.b	$81				; E1 (fire)
	dc.w	<_RLMAQEnemyAttack,<_RLEAShoot
	dc.b	3
	dc.b	(inChainGunnerShoot+0)
''' for _ in range(2)) + '''	dc.b	$80
	dc.w	<moaCHAINGUNNER_MOVE

mosCHAINGUNNER_DAMAGE
	dc.w	<_RLMSEnemyDamage,<moaCHAINGUNNER_DAMAGE,<moaCHAINGUNNER_DIE
	dc.w	<_RLMSWait
	dc.w	<_RLMSState,<mosCHAINGUNNER_MOVE
moaCHAINGUNNER_DAMAGE
	dc.b	20				; G1
	dc.b	(inChainGunnerHit+0)
	dc.b	$80
	dc.w	<moaCHAINGUNNER_MOVE
moaCHAINGUNNER_DIE
	dc.b	8				; H0
	dc.b	(inChainGunnerDie+0)
	dc.b	8				; I0
	dc.b	(inChainGunnerDie+1)
	dc.b	8				; K0
	dc.b	(inChainGunnerDie+2)
	dc.b	$81				; N0 (drops a chaingun)
	dc.w	<_RLMASergeantDie
	dc.b	1
	dc.b	(inChainGunnerDie+3)

'''

CG_MOD = f''';
;	>>>   CHAINGUNNER ({MARK})   <<<
;
modChainGunner
	dc.w	70				; CHAINGUNNER
	dc.w	<_RLMVSergeant
	dc.w	<mosCHAINGUNNER_SLEEP0
	dc.w	<moaCHAINGUNNER_SLEEP
	dc.b	(170*256/256)
	dc.w	<mosCHAINGUNNER_DAMAGE
	dc.w	0
	dc.w	((2<<8)|3)			; 2-8 per bullet (Doom's soldier: 3-12)
	dc.w	<sxSergeantAwake
	dc.w	0
	dc.w	<sxSoldierShoot
	dc.w	<sxSergeantDamage
	dc.w	<sxSergeantDie
'''


FIRE_TARGET = ('\tlink\t#4\t\t\t\t; Create TargetList\n\tife\tusePATCH\n\tiwt\tr15,#<_RLFireTarget\n\tendif\n'
               '\tifn\tusePATCH\n\tmove\tr15,(<PTRLFireTarget)\n\tendif\n\tnop\n')


def pristine(fx, name):
    """Src for name with the fork's original text (the file is rebuilt from it each run)."""
    s = ca.Src(fx, name)
    s.t = open(os.path.join(FORK, 'HD', 'source', name), 'rb').read().decode('latin-1').replace('\r\n', '\n')
    return s


WAD = dm.WAD                  # this cartridge's WAD (env D2_EPISODE; MAP07 is in every one)
SLOTS = [(int(x[1]), int(x[3])) for x in dm.MAP_SLOTS]   # (episode, mission) in use
# Difficulty (the user's playtest, 2026-12-21: open maps + always-facing monsters = far harder than on PC)
MAX_FLOORS = 56               # visible floors/ceilings per picture strip (stock 40)
SIGHT_DISTANCE = 512          # monsters farther than this (map units) can't see the player
BOSS_SIGHT_DISTANCE = 768     # ... Cyberdemon and Spider Mastermind, so they can't be sniped for free
HALF_DAMAGE = True            # hits on the player do half damage (damaging floors keep theirs)

# rlenemies3.a: r1 = sight limit for this monster (rEnemyData = its rloTObj; r0 = distance, r2/r3 free)
BOSS_SIGHT_CODE = '''\tmove\tr2,#-(rloTObj-rloType)\t; Boss?
\twith\tr2
\tadd\trEnemyData
\tto\tr2
\tldb\t(r2)
\tmove\tr3,#otCyberDemon
\tfrom\tr2
\tcmp\tr3
\tbeq\t_RLE3T7440
\tinc\tr3\t\t\t\t; otSpiderDemon
\tfrom\tr2
\tcmp\tr3
\tbne\t_RLE3T7450
\tnop
_RLE3T7440
\tmove\tr1,#edBossSightDistance
_RLE3T7450
'''

# rlmobjects3.a, target = player: r4 = (r4+1)/2, so the weakest hit still takes a point
HALF_DAMAGE_CODE = '''\tinc\tr4\t\t\t\t; Player takes half damage
\twith\tr4
\tlsr
'''


def blk(s, key, anchor, text, before=False):
    """Insert text as a marked block next to anchor; on later runs regenerate the block in place."""
    b, e = f';>>> {MARK} {key}\n', f';<<< {MARK} {key}\n'
    if b in s.t:
        i, j = s.t.index(b), s.t.index(e) + len(e)
        s.t = s.t[:i] + b + text + e + s.t[j:]
    else:
        (s.before if before else s.after)(anchor, b + text + e, b)


# ---- Doom II's story screens -------------------------------------------------------------------------
# Doom II shows a text screen after MAP06, MAP11, MAP20 and MAP30. The engine's episode-end text screen
# (score.a SCR2000: 30 columns on BG2 over the intermission picture) shows them after the stats, on
# reaching the slot that follows that map's last part (27 = the cartridge's end). Nothing of the text
# is in this repository: it is read from the user's own PSX Doom CE install (game_support.pk3).
STORY_AFTER = {6: 'C1TEXT', 11: 'C2TEXT', 20: 'C3TEXT', 30: 'C4TEXT'}
STORY_LABELS = ('ScoreE1Text', 'ScoreE2Text', 'ScoreE3Text')
STORY_DIM = 5                  # 0-31 taken off the picture's red/green/blue under the text


def story_texts():
    """{identifier: text} from game_support.pk3's language.csv ({} if it isn't there)."""
    import csv
    import io
    import zipfile
    pk3 = os.path.join(ca.ROOT, 'Doom II', 'PSXDOOM.CE-4.0.0', 'game_support.pk3')
    if not os.path.exists(pk3):
        print('story screens: no', pk3, '- they stay blank')
        return {}
    rows = csv.reader(io.StringIO(zipfile.ZipFile(pk3).read('language.csv').decode('utf-8-sig')))
    hdr = next(rows)
    ix, en = hdr.index('Identifier'), hdr.index('default')
    return {r[ix]: r[en] for r in rows if len(r) > en and r[ix] in STORY_AFTER.values()}


def story_asm(label, text):
    """Text-screen data: per line 0, VRAM address, characters; -1 ends. Paragraphs keep a blank line."""
    import textwrap
    lines = []
    for para in text.replace('\\n', '\n').split('\n\n'):
        if para.strip():
            lines += textwrap.wrap(' '.join(para.split()), 30) + ['']
    lines = lines[:-1]
    top = max(1, (28 - len(lines)) // 2)
    out = [label]
    for r, ln in enumerate(lines):
        if not ln:
            continue
        parts = [f'"{seg}"' if seg else '' for seg in ln.split('"')]
        body = ',34,'.join(parts).strip(',').replace(',,', ',')
        out += ['\tdc.b\t0', f'\tdc.w\t($7800+({top + r:02d}*32)+1)', f'\tdc.b\t{body}']
    return '\n'.join(out + ['\tdc.b\t-1']) + '\n'


CAST_ANCHOR = ';\n;\t* * * * * * *       SCORE E1 DATA       * * * * * * *\n'


def story_screens(s):
    names, order = dm.MAP_NAMES, dm.MAP_ORDER
    texts = story_texts()
    shows = []                     # (slot reached, identifier)
    for i, m in enumerate(order):
        if m in STORY_AFTER and (i + 1 == len(order) or order[i + 1] != m):
            shows.append((i + 1 if i + 1 < len(order) else 27, STORY_AFTER[m]))
    assert len(shows) <= len(STORY_LABELS), shows
    # the retail pre-stats path never runs: every check compares against 99
    s.t = re.sub(r'(\tldx\t#<ScoreE3Text\t+; Finished Episode E3\?\n\tcmp\t#)27\n',
                 rf'\g<1>99\t\t\t\t; {MARK}: story screens come after the stats\n', s.t)
    assert f'#99\t\t\t\t; {MARK}: story screens' in s.t
    # after the text, leave (no second score picture)
    s.t = s.t.replace('\tcmp\t#27\t\t\t\t; Finished Episode E3?\n\tbne\tSCR3100\t\t\t\t; No, Change Score Screen\n',
                      f'\tcmp\t#27\t\t\t\t; Finished Episode E3?\n\t; {MARK}: always leave after a story screen\n')
    assert f'; {MARK}: always leave after a story screen' in s.t
    pick = ''.join(f"\tldx\t#<{STORY_LABELS[k]}\n\tcmp\t#{slot}\t\t\t\t; {ident}\n\tbeq\tSCR4010\n"
                   for k, (slot, ident) in enumerate(shows))
    code = ("\tmode\t'A!'\n\tlda\tLevel\n\tand\t#$00ff\n" + pick + "\tjmp\tSCR6000\n"
            "SCR4010\n\tphx\n\tlda\t#DCOM_FADE_AND_STOP\n\tldy\t#$0201\n\tjsl\t__SendDriverCommand\n"
            "\tjsl\tFadeScreenOff\n\tmode\t'AX!'\n"
            f"\tlda\t#(({cast.READ_MODULE}<<8)|{cast.READ_SONG})\t\t\t; D_READ_M\n\tjsl\t_PlaySong\n"
            "\tmode\t'a!'\t\t\t\t; darken INTERPIC under the text: BG1 minus a fixed grey\n"
            "\tstz\tCGSWSEL\n\tlda\t#%10000001\n\tsta\tCGADSUB\n\tlda\t#$E0+STORY_DIM\n\tsta\tCOLDATA\n"
            "\tmode\t'AX!'\nSCR4020\n\tlda\tJOY1L\t\t\t\t; wait until released\n"
            "\tbne\tSCR4020\n\tplx\n\tjmp\tSCR2000\n")
    old = "SCR4000\n\tmode\t'A!'\n\tjmp\tSCR6000\t\t\t\t; Doom II: no map screen\n"
    if old in s.t:
        s.t = s.t.replace(old, f"SCR4000\n;>>> {MARK} story\n;<<< {MARK} story\n\tjmp\tSCR6000\t\t\t\t; Doom II: no map screen\n")
    code = code.replace('STORY_DIM', str(STORY_DIM))
    blk(s, 'story', None, code)
    s.sub('SCR6000\n\tifn\tuseSOUND\n',
          f"SCR6000\n\tmode\t'a!'\t\t\t\t; {MARK}: fixed colour back to black\n\tlda\t#$E0\n\tsta\tCOLDATA\n"
          "\tmode\t'A!'\n\tifn\tuseSOUND\n")
    # the retail episode texts make way for this cartridge's
    data = ''.join(story_asm(STORY_LABELS[k], texts.get(ident, '')) for k, (slot, ident) in enumerate(shows))
    data += ''.join(f'{lb}\n\tdc.b\t-1\n' for lb in STORY_LABELS[len(shows):])
    i = s.t.find(';\n;\t* * * * * * *       EPISODE E1 END TEXT       * * * * * * *\n')
    if i >= 0:
        j = s.t.index('\tendif\n', s.t.rindex('ScoreE3Text\n')) + len('\tendif\n')
        s.t = s.t[:i] + f';>>> {MARK} storytext\n;<<< {MARK} storytext\n' + s.t[j:]
    blk(s, 'storytext', None, data)
    # the last cartridge goes on to the cast call (doom2_cast.py)
    here = f"\t; {MARK}: always leave after a story screen\n\tmode\t'A!'\n"
    blk(s, 'castjump', here, '\tbne\tSCR3050\n\tjml\tCast\nSCR3050\n' if dm.ICON else '')
    blk(s, 'cast', CAST_ANCHOR, cast.asm_block() if dm.ICON else '', before=True)
    print('story screens:', ', '.join(f'{ident} on reaching slot {slot}' for slot, ident in shows) or 'none',
          '' if texts else '(no text found)')


# Doom II's later maps expect a player who has been collecting since MAP01, so Episodes 2 and 3 start a new game
# fully equipped (the user's request): 200% health and armour, all eight weapons, a backpack and its full ammo,
# Super Shotgun in hand. Dying on the cartridge's first map restarts it the same way (later maps: 100% health and
# what the player brought along, as always). Keys/arms word: arms in the high byte.
FULL_START = dm.EPISODE > 1


def loadout(s):
    """rage.a: a new game's health, armour, weapons and ammo."""
    if not FULL_START:
        return
    a = '\tlda\t#100\t\t\t\t; Player\'s Health\n\tsta\t_PlayerHealth\n\tstz\t_PlayerArmor\t\t\t; Player\'s Armor\n'
    b = '\tstz\t_PlayerBackPack\t\t\t; No BackPack\n'
    mark = f'RAGE4100\t\t\t\t\t; {MARK}: fully equipped\n'
    if mark not in s.t:
        i = s.t.index('RAGE4100\n' + a)
        j = s.t.index(b, i) + len(b)
        s.t = (s.t[:i] + mark +
               '\tlda\t#200\t\t\t\t; Health and armour 200%\n\tsta\t_PlayerHealth\n\tsta\t_PlayerArmor\n'
               '\tasl\ta\t\t\t\t; 400 bullets, 100 shells, 100 rockets, 600 cells\n\tsta\t_PlayerBullets\n'
               '\tlda\t#100\n\tsta\t_PlayerShells\n\tsta\t_PlayerRockets\n\tlda\t#600\n\tsta\t_PlayerCells\n'
               '\tlda\t#$ff00\t\t\t\t; All eight weapons / No Keys\n\tsta\t_PlayerKeys\n'
               '\tlda\t#wtChainSaw\t\t\t; Super Shotgun\n\tsta\t_PlayerWeapon\n'
               '\tlda\t#1\t\t\t\t; BackPack\n\tsta\t_PlayerBackPack\n') + s.t[j:]
    s.sub('\tlda\t#100\t\t\t\t; DIED -- RESTART WITH 100% HEALTH\n\tsta\t_PlayerHealth\n\tbra\tRAGE5000\t\t\t; RESTART LEVEL\n',
          f'\tlda\tLevel\t\t\t\t; {MARK}: died on the first map?\n\tbne\tRAGE7100\n\tjmp\tRAGE4100\t\t\t; Yes, start over fully equipped\n'
          'RAGE7100\n\tlda\t#100\t\t\t\t; DIED -- 100% HEALTH\n\tsta\t_PlayerHealth\n\tjmp\tRAGE5000\t\t\t; RESTART LEVEL\n')
    s.sub('\tand\t#$00ff\n\tbra\tRAGE4000\n', '\tand\t#$00ff\n\tjmp\tRAGE4000\n')     # out of short range now


def patch(fx):
    out = []
    s = ca.Src(fx, 'rlobjects.i')
    s.after('\totMAC\totSpiderDemon\n', f'\totMAC\totChainGunner\t\t\t; {MARK}\n', 'otChainGunner')
    s.after('odhSpiderDemon\t\tequ\t88\n', f'odhChainGunner\t\tequ\t56\t\t; {MARK}\n', 'odhChainGunner')
    s.after('oddSpiderDemon\t\tequ\t192\n', f'oddChainGunner\t\tequ\t40\t\t; {MARK}\n', 'oddChainGunner')
    blk(s, 'types', f'\totMAC\totChainGunner\t\t\t; {MARK}\n', dm.ot_lines())
    blk(s, 'heights', f'odhChainGunner\t\tequ\t56\t\t; {MARK}\n', dm.odh_lines())
    blk(s, 'sizes', f'oddChainGunner\t\tequ\t40\t\t; {MARK}\n', dm.odd_lines())
    out.append(s)

    s = ca.Src(fx, 'rlimages.i')
    old = f'\tinMAC\tinPlasma,5\n;\n;\t>>>   {MARK.upper()}   <<<\n;\n'      # pre-blk insertion (once)
    if old in s.t:
        i = s.t.index(old) + len('\tinMAC\tinPlasma,5\n')
        s.t = s.t[:i] + s.t[s.t.index(';\ninMax\t', i):]
    blk(s, 'images', '\tinMAC\tinPlasma,5\n', f';\n;\t>>>   {MARK.upper()}   <<<\n;\n' +
        ''.join(f'\tinMAC\t{tag},{len(lumps)}\n' for tag, lumps in NEW_IMAGES))
    for tag, keep, _ in TRIM.values():           # trimmed animations (doom2_art TRIM)
        s.t, n = re.subn(rf'^(\tinMAC\t{tag}),\d+$', rf'\g<1>,{keep}', s.t, flags=re.M)
        assert n == 1, tag
    s.t, n = re.subn(r'^(\tinMAC\tinBaronOfHellDie),\d+$', r'\g<1>,4', s.t, flags=re.M)     # doom2_art.BARON_SKIPPED
    assert n == 1
    for tag in DROP_SLOTS.values():
        if f'\tinMAC\t{tag},1\n' in s.t:
            assert s.t.count(f'\tinMAC\t{tag},1\n') == 1, tag
            s.t = s.t.replace(f'\tinMAC\t{tag},1\n', '')
            s.after('\tinMAC\tinCandle,1\n', f'{tag}\tequ\tinCandle\t\t; {MARK}: not on this cartridge\n', f'{tag}\tequ')
    # the player's sprites are gone from ImageList (doom2_art DROP_IMAGES): same frame counts as the Zombieman
    if 'inPlayerWalk\tequ' not in s.t:
        s.sub('\tinMAC\tinPlayerWalk,(4*3)\n\tinMAC\tinPlayerShoot,(2*3)\n\tinMAC\tinPlayerHit,(1*3)\n'
              '\tinMAC\tinPlayerDie,(5*1)\n', f';\t(player images: aliases below, {MARK})\n')
        s.after('\tinMAC\tinSoldierDie,5\n',
                ''.join(f'inPlayer{g}\tequ\tinSoldier{g}\t\t; {MARK}: multiplayer-only sprites dropped\n'
                        for g in ('Walk', 'Shoot', 'Hit', 'Die')), 'inPlayerWalk\tequ')
    out.append(s)

    s = ca.Src(fx, 'objdata.a')
    s.after('\tdc.w\t(rlodfImage|rlodfKill)\t\t\t; SpiderDemon\n\tdc.b\toddSpiderDemon\n'
            '\tdc.b\todhSpiderDemon\n\tdc.b\t$52\n',
            f'\n\tdc.w\t(rlodfImage|rlodfKill)\t\t\t; ChainGunner ({MARK})\n\tdc.b\toddChainGunner\n'
            '\tdc.b\todhChainGunner\n\tdc.b\t$52\n', 'oddChainGunner')
    for tag, keep, name in TRIM.values():        # animation flags to match the trimmed frame counts
        new = 'rlodfAnim2' if keep == 2 else ''
        s.t, n = re.subn(rf'^(\tdc\.w\t\([^)\n]*)rlodfAnim[24]([^)\n]*\)\s*; {name})$',
                         lambda m: (m.group(1) + new + m.group(2)).replace('||', '|').replace('(|', '(')
                         .replace('|)', ')'), s.t, flags=re.M)
        assert n == 1 or (keep == 1 and f'rlodfGlow) ; {name}' in s.t.replace('\t', ' ')) or keep == 2 and \
            re.search(rf'rlodfAnim2[^\n]*; {name}', s.t), name
    blk(s, 'objdata', f'\tdc.w\t(rlodfImage|rlodfKill)\t\t\t; ChainGunner ({MARK})\n\tdc.b\toddChainGunner\n'
        '\tdc.b\todhChainGunner\n\tdc.b\t$52\n', dm.objdata_rows())
    out.append(s)

    s = ca.Src(fx, 'objdata2.a')
    s.before(';\n;\t>>>   FIREBALL 1   <<<\n', CG_MOD, 'modChainGunner')
    blk(s, 'mods', ';\n;\t>>>   FIREBALL 1   <<<\n', dm.mod_structs(), before=True)
    out.append(s)

    s = ca.Src(fx, 'objdata3.a')
    s.before(';\n;\t* * * * * * *       TROOPER STATE TABLE', CG_STATES, 'moaCHAINGUNNER_MOVE')
    blk(s, 'states', ';\n;\t* * * * * * *       TROOPER STATE TABLE', dm.states(), before=True)
    # Spider Mastermind death: no level end (retail E3M8; the E2M8 check it now shares is off, rlmobjects2.a)
    s.t = s.t.replace('\tdc.w\t<_RLMASpiderDemonDie\n', f'\tdc.w\t<_RLMACyberDemonDie\t\t; {MARK}: no level end\n')
    assert '<_RLMASpiderDemonDie\n' not in s.t
    # Baron of Hell death: the table means frames J0-M0 (its comments say so), but its first picture was I0 and it
    # never came to the corpse. I0 is dropped (doom2_art.BARON_SKIPPED), so +0 to +3 are J0 to M0.
    s.t = re.sub(rf'\(inBaronOfHellDie\+(\d)\)\t\t; {MARK}: .0, was \+(\d)\n', r'(inBaronOfHellDie+\2)\n', s.t)
    assert [int(k) for k in re.findall(r'\(inBaronOfHellDie\+(\d)\)', s.t)] == [0, 1, 2, 3]
    if dm.ICON:                                  # MAP30: dead monsters vanish; the Cyberdemon opens the booth
        s.t = s.t.replace('\tdc.w\t<_RLMAEnemyDie\n', '\tdc.w\t<_RLMAIconEnemyDie\n')
        s.t = s.t.replace('\tdc.w\t<_RLMACyberDemonDie\n', '\tdc.w\t<_RLMAIconCyberDie\n')
        assert s.t.count('<_RLMAIconCyberDie\n') == 1 and '\t<_RLMAEnemyDie\n' not in s.t
    out.append(s)

    # a rising lift pushes a shot fired on it (its first step is slow) up to exactly its own height, and a ledge
    # blocks projectiles that aren't above it: they burst in the player's face. Keep them 1 above it.
    s = ca.Src(fx, 'rlfloors.a')
    s.sub(f'''	cmp	r3
	blt	_RLCF1700			; Yes, Move Object to Floor
;
;	>>>   OBJECT Z = PREVIOUS FLOOR Z?   <<<
;
''', f'''	dec	r0				; {MARK}: ObjectZ <= Floor?
	cmp	r3
	blt	_RLCF1700			; Yes, Move Object to Floor
	inc	r0
;
;	>>>   OBJECT Z = PREVIOUS FLOOR Z?   <<<
;
''')
    s.sub('''_RLCF1700
	from	r3				; No, Move Object Down to Fit!
	sbk
''', f'''_RLCF1700
	from	rObj				; {MARK}: a projectile?
	add	#rloType
	ldb	(r0)
	iwt	r1,#otFireBall1
	sub	r1
	move	r1,r3
	bmi	_RLCF1750			; No, right on the Floor
	nop
	inc	r1				; Yes, just above it
_RLCF1750
	from	rObj
	add	#rloZ
	from	r1
	stw	(r0)
''')
    out.append(s)

    # missiles fly at half speed on their first step and at 16 from then on; the Revenant's at 13 (rlpfProjectileRev)
    s = ca.Src(fx, 'rlprojectiles.a')
    a = '\tadd\tr0\n\tinc\tr0\n;\tfrom\tr0\n\tsbk\n'
    assert s.t.count(a) == 1
    blk(s, 'revspeed', a, '\tlsr\t\t\t\t\t; rlpfProjectileRev?\n\tlsr\n\tbcc\t_RLPM4400\n\tnop\n'
        '\tiwt\tr15,#<_RLPMRev\n\tnop\n_RLPM4400\n')
    one = ('\tldw\t(r1)\n\tto\tr2\n\tadd\tr0\n\tfrom\tr2\n\tasr\n\tasr\n\tasr\n\twith\tr2\n\tsub\tr0\n\tasr\n'
           '\twith\tr2\n\tsub\tr0\n\tfrom\tr2\n\tstw\t(r1)\n')
    blk(s, 'revslow', '\tCACHEE\t_RLProjectilesMove\n',
        f";\n;\t>>>   THE REVENANT'S MISSILE: 13/16 OF A ROCKET'S SPEED ({MARK})   <<<\n;\n_RLPMRev\n"
        '\tmove\tr1,#rloVXY\n\twith\tr1\n\tadd\trObj\n' + one +
        '\tmove\tr1,#rloVZ\n\twith\tr1\n\tadd\trObj\n' + one + '\tiwt\tr15,#<_RLPM4800\n\tnop\n')
    out.append(s)

    if dm.ICON:                                  # MAP30: which rockets hurt the brain
        out.remove(s)                            # the same file
        a = "\tmove\tr2,(<MVMLPtr)\t\t\t; Get Blocking Line's Flags\n"
        assert s.t.count(a) == 1
        blk(s, 'iconhit', a, '\tiwt\tr15,#<_RLPMIcon\n\tnop\n_RLPM5500\n')
        blk(s, 'iconcode', '\tCACHEE\t_RLProjectilesMove\n', dm.icon.hit_code(dm.icon.slot_number(dm.MAP_NAMES)))
        out.append(s)
        s = ca.Src(fx, 'rlsound2.a')
        blk(s, 'iconvoice', '_RLSoundEffect\n', dm.icon.sound_code().replace(
            'ICON_EFF', str(next(c['effect'] for c in dm.CALLS if c['label'] == 'sxIconPain'))))
        out.append(s)

    s = ca.Src(fx, 'rlobjects.a')
    s.after('\tdc.w\t<modSpiderDemon\t\t\t; SpiderDemon\n',
            f'\tdc.w\t<modChainGunner\t\t\t; ChainGunner ({MARK})\n', '<modChainGunner')
    blk(s, 'mobjdata', f'\tdc.w\t<modChainGunner\t\t\t; ChainGunner ({MARK})\n', dm.rlobjects_rows())
    s.after('\tlda\t#0\t\t\t\t; BARON OF HELL COUNTER (E1M8 SPECIAL)\n\tsta\tBaronOfHellCount\n',
            f'\tsta\tBaronOfHellCount+1\t\t; {MARK}: MAP07 Arachnotron counter\n', 'BaronOfHellCount+1')
    out.append(s)

    # item code + the three pickup-message tables: one SpiderDemon row each, in that order
    s = ca.Src(fx, 'rlmove7.a')
    t = s.t
    if '; ChainGunner' not in t:
        a = '\tdc.w\t0\t\t\t\t; SpiderDemon\n'
        parts = t.split(a)
        assert len(parts) == 5, ('rlmove7.a SpiderDemon rows', len(parts) - 1)
        rows = [f'\tdc.w\t<(_IChainGun)\t\t\t; ChainGunner ({MARK})\n'] + \
               [f'\tdc.w\t<ChainGunMsg{x}\t\t\t; ChainGunner ({MARK})\n' for x in 'ABC']
        t = parts[0]
        for k in range(4):
            t += a + rows[k] + parts[k + 1]
        s.t = t
    cg = [f'\tdc.w\t<(_IChainGun)\t\t\t; ChainGunner ({MARK})\n'] + \
         [f'\tdc.w\t<ChainGunMsg{x}\t\t\t; ChainGunner ({MARK})\n' for x in 'ABC']
    add = ''.join(f"\tdc.w\t0\t\t\t\t; {m['name']} ({MARK})\n" for m in dm.MONSTERS)
    for k, row in enumerate(cg):                 # the new monsters: no item, no message (rows after the CG's)
        blk(s, f'no item {k}', row, add)
    out.append(s)

    # the Revenant's and the Arch-vile's state codes, after the cache block
    s = ca.Src(fx, 'rlmobjects.a')
    blk(s, 'states', '\tCACHEE\t_RLMSObjects\n', dm.STATE_CODE)
    out.append(s)
    # a child put on its parent: the Mancubus' fireballs move on to an arm
    s = ca.Src(fx, 'rlenemies6.a')
    s.sub('\tstb\t(r2)\n\tiwt\tr15,#<_RLEB5000\t\t\t; Finish Birthing MObj\n',
          f'\tstb\t(r2)\n\tiwt\tr15,#<_RLEBirthDone\t\t; Finish Birthing MObj ({MARK}: rlenemies5.a)\n')
    blk(s, 'nosound', ';\n;\t>>>   NEXT ENEMY BIRTH   <<<\n;\n', '_RLEB6000\n')
    out.append(s)

    # MAP07 boss deaths (doom2_monsters.boss_trigger): code after the _RLMAObjects cache block
    s = ca.Src(fx, 'rlmobjects2.a')
    blk(s, 'MAP07', '\tCACHEE\t_RLMAObjects\n', dm.boss_trigger(WAD))   # counts and sectors from the WAD
    # retail E1M8's Baron trigger (lower sector 30 when 2 Barons die): slot E1M8 holds MAP08 now
    s.t = s.t.replace('\tmove\tr1,#((8<<8)+1)\t\t\t; E1M8?', f'\tmove\tr1,#((8<<8)+9)\t\t\t; E1M8? ({MARK}: off)')
    # retail E2M8 (Cyberdemon) / E3M8 (Spider Mastermind) death = level end: Doom II has neither (MAP20 holds
    # both bosses). The Cyberdemon check is turned off and the Spider's death goes through it (objdata3.a).
    s.t = s.t.replace('\tmove\tr1,#((8<<8)+2)\t\t\t; E2M8?', f'\tmove\tr1,#((8<<8)+9)\t\t\t; E2M8? ({MARK}: off)')
    assert f'E2M8? ({MARK}: off)' in s.t
    out.append(s)

    # switches: start a crusher (MAP06), lights on/off (MAP04, MAP28)
    s = ca.Src(fx, 'rluse2.a')
    rows_, code_ = list(SWITCH_ROWS), SWITCH_CODE
    if dm.ICON:
        rows_ += [(f'{dm.icon.PILLAR_USE:03d}', '_UIconPillar'), (f'{dm.icon.PILLAR_SWITCH:03d}', '_UIconSwitch')]
        code_ += dm.icon.switch_code(dm.icon.pillar_sector(dm._map(WAD, 'MAP30')))
    for num, label in rows_:
        old, new = f'\tdc.w\t0\t\t\t\t; {num}\n', f'\tdc.w\t<({label})\t\t\t; {num} ({MARK})\n'
        if new not in s.t:
            assert s.t.count(old) == 1, num
            s.t = s.t.replace(old, new)
    blk(s, 'switches', '_ULift9\n\tmove\tr15,#<_RU2XY11000\n\tnop\n', code_)
    # a line that is used up (S1/D1) no longer blocks the ones behind it, as on PC: MAP27's skull switch is 16
    # units behind the blue door, whose own line the player can't get past
    old, new = '\tbne\t_RU2XY4900-1\t', f'\tbne\t_RU2XYUsed-1\t'
    if new not in s.t:
        assert s.t.count(old) == 1
        s.t = s.t.replace(old, new)
    blk(s, 'used lines', '\tCACHEE\t_RLUseXY2\n', '''\tnop
_RU2XYUsed
	inc	rUseLinesPtr			; Move to next UseLine
	inc	rUseLinesPtr
	iwt	r15,#<_RU2XY2200		; Check Next Line!
	nop
''')
    out.append(s)

    # PC-style falling for the player (FALL_CODE); RAM word after CheatGod or, before the cheats are in, textab
    s = ca.Src(fx, 'rlmobjects3.a')
    s.sub("\tfrom\tr1\t\t\t\t; ObjectZ -= Gravity\n;\tto\tr0\n\tsub\tr6\n_RLMO2200\n",
          f"\tiwt\tr15,#<_RLPlayerFall\t\t; ObjectZ -= Gravity ({MARK})\n\tnop\n_RLMO2200\n")
    b, e = f';>>> {MARK} fall\n', f';<<< {MARK} fall\n'
    if b in s.t:
        s.t = s.t[:s.t.index(b)] + s.t[s.t.index(e) + len(e):]
    s.t = s.t.rstrip('\n') + '\n' + b + FALL_CODE + e
    blk(s, 'halfdamage', '\tiwt\tr15,#<_RLDamagePlayer\t\t; YES!\n',
        HALF_DAMAGE_CODE if HALF_DAMAGE else '', before=True)
    out.append(s)

    # songs: the engine's table shares songs among retail slots (slot 10 played slot 9's). Slot i's song is
    # module 4+i, song 2+i (doom2_music.M.SLOTS / ALIAS). Names shown on the automap: this cartridge's maps.
    from doom2_cheats import level_names
    s = levels_src = ca.Src(fx, 'rllevels.a')     # saved with the textab patch below
    n_maps = len(dm.MAP_NAMES)
    i = s.t.index('\nEMSONGTable\n') + 1
    j = s.t.index('\n;\n;\t* * * * * * *       LEVEL NAMES', i)
    s.t = (s.t[:i] + 'EMSONGTable\n' + ''.join(
        f'\tdc.w\t(({4 + min(k, n_maps - 1)}<<8)|{2 + min(k, n_maps - 1)})\t\t\t; Slot {k + 1} ({MARK})\n'
        for k in range(27)) + s.t[j:])
    i = s.t.index('\nEMNames\n') + 1
    j = s.t.index('\n\tife\tuseID2\nAMLevelTextPrefix', i)
    names = level_names()
    assert all(len(n) <= 27 and '"' not in n for n in names), names
    s.t = (s.t[:i] + 'EMNames\n' + ''.join(f'\tdc.b\t"{n}",0\n' for n in names) +
           '\tdc.b\t"-",0\n' * (27 - n_maps) + s.t[j:])

    # launchers for the new projectiles, next to the fireball launcher (short branches)
    s = ca.Src(fx, 'rlenemies5.a')
    # The attack list holds pairs (monster, attack routine). For a monster that lost its target between choosing
    # its attack and carrying it out (an explosion in the same frame), the engine skipped only the first half and
    # then took the routine's address for a monster: the GSU jumped to address 0, the rest of the frame's work
    # (new wall list included) was dropped, and the picture broke or the game froze (MAP30, Arch-viles + rockets).
    if '; Doom II: skip its routine too' not in s.t:
        s.sub('\tbeq\t_RLEA2000\t\t\t; NO!  CAN\'T ATTACK!\n',
              '\tbeq\t_RLEA8200\t\t\t; NO!  CAN\'T ATTACK!  ; Doom II: skip its routine too\n')
    blk(s, 'imagenames', '\tinclude\trlenemies.i\n', '\tinclude\trlimages.i\n')
    blk(s, 'launchers', ';\n;\t>>>   LAUNCH FIREBALL7 AT TARGET   <<<\n', dm.launchers(), before=True)
    blk(s, 'birth', '\tiwt\tr15,#<_RLEA8200+1\n\tinc\trEnemyAttacks\t\t\t; Move to Next Enemy Attack\n',
        dm.birth_code())                         # end of file: no branches cross it
    s.before(';\n;\t>>>   DAMAGE TARGET RLOBJECT   <<<\n;\n\tifn\t0\n\tmove\tr0,#rloTObj',
             f'_RLEAShootHit\t\t\t\t\t; {MARK}: Arch-vile enters here (no miss)\n', '_RLEAShootHit\t')
    out.append(s)

    # ---- weapon slots: the Super Shotgun replaces the chainsaw --------------------------------------
    # Slot order is fist, pistol, shotgun, chainsaw, chaingun...: the shotgun slot is Doom's standard
    # shotgun again and the chainsaw slot becomes the Super Shotgun, so weapons cycle pistol -> shotgun ->
    # SSG -> chaingun. These five files are rebuilt from the fork's originals each run (repeatable).
    s = pristine(fx, 'rlweapons3.a')
    s.sub('_RLFireChainSaw\n' + FIRE_TARGET +
          '\tmove\trTDistance,#edFightDistance\t; Minimum Distance to Target\n'
          '\tmove\trDamage,#((3<<8)|15)\t\t; Damage Multiplier / Points\n'
          '\tmove\trSoundEffect,#sawful_eff\t; Sound Effect\n'
          '\tbra\t_RLFireGun2\n;\twith\tr0\t\t\t\t; Light Level\n\tsub\tr0\n',
          '_RLFireChainSaw\n' + FIRE_TARGET +
          f'\tmove\trDamage,#((80<<8)|3)\t\t; Damage Multiplier / Points ({MARK} Super Shotgun)\n'
          f'\tmove\trSoundEffect,#sawful_eff\t; Sound Effect ({MARK}: the SSG blast sample)\n'
          '\tmove\trAmmoCount,#2\t\t\t; #Ammo to subtract\n'
          '\tmove\tr0,#16\t\t\t\t; Light Level\n'
          '\tbra\t_RLFireGun\n\tnop\n')
    shot = '\tmove\trSoundEffect,#%s\t\t; Sound Effect\n\tmove\trAmmoCount,#1\t\t\t\t; #Ammo to subtract\n\tmove\tr0,#24'
    s.sub(shot % 'firsht_eff', shot % f'{dm.PLASMA_EFF}' )      # the plasma rifle's own sound (dm.CALLS)
    # the BFG makes its sound on the trigger (rlweapons2.a wsBFG1): none when the ball leaves
    s.sub('\tmove\trSoundEffect,#firsht_eff\t\t; Sound Effect\n\tmove\trAmmoCount,#40',
          f'\tmove\trSoundEffect,#0\t\t\t; No Sound Effect ({MARK}: wsBFG1 made it)\n\tmove\trAmmoCount,#40')
    s.sub('_RLFP1400\n\tlink\t#4\t\t\t\t; Make Sound Effect\n\tiwt\tr15,#<_RLPlayerSoundEffect\n'
          ';\tfrom\tr0\t\t\t\t; Update Ammo Amount\n\tsbk\n',
          '_RLFP1400\n;\tfrom\tr0\t\t\t\t; Update Ammo Amount\n\tsbk\n'
          f'\tmoves\trSoundEffect,rSoundEffect\t; Any Sound Effect? ({MARK})\n\tbeq\t_RLFP1600\n\tnop\n'
          '\tlink\t#4\t\t\t\t; Make Sound Effect\n\tiwt\tr15,#<_RLPlayerSoundEffect\n\tnop\n')
    out.append(s)

    s = pristine(fx, 'rlweapons2.a')
    # the chainsaw's two sound routines (unused: it is the Super Shotgun now) make way for the BFG's
    a = s.t.index(';\n;\t* * * * * * *       FIRE CHAINSAW SOUND ')
    b = s.t.index(';\n;\t* * * * * * *       READY WEAPON ')
    s.t = (s.t[:a] + f';\n;\t* * * * * * *       BFG SOUND ({MARK})       * * * * * * *\n;\n_RLBFGSound\n'
           f'\tmove\tr3,#{dm.BFG_EFF}\t\t\t\t; Sound Effect\n\tiwt\tr15,#<_RLPlayerSoundEffect\n\tnop\n' + s.t[b:])
    s.t, n = re.subn(r'(\nwsBFG1\n\tdc\.w\t<)_RLWeaponNull\b', r'\1_RLBFGSound', s.t)
    assert n == 1
    # out of ammo: the chainsaw slot is a gun now, so don't skip it, and fall back to the fist
    old = '\tsub\t#wtChainSaw\n\tbeq\t_RLNewWeapon%d\t\t\t; Yes, Don\'t Take Initially!\n'
    for k in (2, 6):
        s.sub(old % k, f'\tsub\t#1\t\t\t\t; {MARK}: never (slot 6 is the Super Shotgun)\n'
                       f'\tbeq\t_RLNewWeapon{k}\t\t\t; Yes, Don\'t Take Initially!\n')
    s.sub('\tbeq\t_RLNewWeapon9\t\t\t; No, Use Fist!\n',
          f'\tbra\t_RLNewWeapon9\t\t\t; {MARK}: always the fist (no chainsaw)\n')
    s.sub('\tdc.w\t<wsCHAINSAW2\n\tdc.w\t-1\n',
          f'\tdc.w\t<wsCHAINSAW1\n\tdc.w\t<WeaponShells\t\t\t; {MARK}: Super Shotgun\n')
    a = s.t.index('\nwsCHAINSAW\n') + 1
    b = s.t.index('\n;\n;\t* * * * * * *       CHAINGUN STATE TABLE')
    # ready, then fire (SHTFA/SHTFB flash frames), break open, load, close (the old SSG timings)
    st = [('_RLReadyWeapon', 1, 'wfSHTGA0', 0),
          ('_RLWeaponNull', 6, 'wfSHTFA0', 2), ('_RLFireChainSaw', 6, 'wfSHTFB0', 3),
          ('_RLWeaponNull', 10, 'wfSHTFC0', 4), ('_RLWeaponNull', 8, 'wfSHTFC0', 5),
          ('_RLWeaponLight0', 16, 'wfSHTFD0', 6), ('_RLWeaponNull', 16, 'wfSHTFD0', 7),
          ('_RLWeaponNull', 14, 'wfSHTFE0', 8), ('_RLWeaponNull', 12, 'wfSHTGA0', 0)]
    lab = lambda k: 'wsCHAINSAW' + (str(k) if k else '')
    s.t = s.t[:a] + ''.join(f'{lab(k)}\n\tdc.w\t<{rt}\t\t\t; {lab(k)} ({MARK} Super Shotgun)\n'
                            f'\tdc.b\t{tics}\n\tdc.b\t{fr}\n\tdc.w\t<{lab(nxt)}\n'
                            for k, (rt, tics, fr, nxt) in enumerate(st)).rstrip('\n') + s.t[b:]
    out.append(s)

    s = pristine(fx, 'rlweapons.a')
    s.sub('\tdc.w\t4\t\t\t\t; ChainSaw\n', f'\tdc.w\t6\t\t\t\t; ChainSaw ({MARK}: Super Shotgun)\n')
    a = s.t.index('WeaponFrameListChainSaw\n')
    b = s.t.index('WeaponFrameListChainGun\n')
    s.t = s.t[:a] + ('WeaponFrameListChainSaw\t\t\t\t; ' + MARK + ': Super Shotgun, laid out like the shotgun\n'
                     '\tdc.w\t0,-1\t\t\t\t; SAWGA0\n\tdc.w\t0,16,-1\t\t\t\t; SAWGA0, SAWFA0\n'
                     '\tdc.w\t0,20,-1\t\t\t\t; SAWGA0, SAWFB0\n\tdc.w\t4,-1\t\t\t\t; SAWGB0\n'
                     '\tdc.w\t8,-1\t\t\t\t; SAWGC0\n\tdc.w\t12,-1\t\t\t\t; SAWGD0\n') + s.t[b:]
    out.append(s)

    s = pristine(fx, 'rlmove8.a')
    s.sub('_IChainSaw\n\tmove\tr3,#wtbChainSaw\t\t\t; CHAINSAW\n\tmove\tr2,#wtChainSaw\n\tbra\t_IWeapon\n\tnop\n',
          f'_IChainSaw\n\tmove\tr4,#4\t\t\t\t; SUPER SHOTGUN ({MARK}): 4 shells\n'
          '\tmove\tr3,#wtbChainSaw\n\tmove\tr2,#wtChainSaw\n\tmove\tr11,#<_IWeapon\n\tmove\tr12,r11\n'
          '\tiwt\tr15,#<_IShells3\n\tnop\n')
    # Megasphere in the Computer Map's item slot (doom2_levels D2_THINGS 83 -> 2026): armour 200 (the engine
    # has no armour classes), then health +200 up to 200 like the Soulsphere; always picked up
    s.sub('_IComputerMap\n\tmove\tr1,#<(ComputerMap)\t\t; Give Player ComputerMap\n\tmove\tr0,#1\n'
          ';\tfrom\tr0\n\tstb\t(r1)\n\tjmp\tr11\n\tnop\n',
          f'_IComputerMap\t\t\t\t\t; MEGASPHERE ({MARK})\n\tmove\tr0,#200\t\t\t\t; Armour 200\n'
          '\tmove\t(<PlayerArmor),r0\n\tmove\tr4,#-200\t\t\t; +200% health\n\tmove\tr1,#200\t\t\t\t; Max 200%\n'
          '\tmove\tr12,r11\t\t\t\t; picked up even at 200\n\tiwt\tr15,#<_IHealth2\n\tnop\n')
    out.append(s)
    # no Computer Maps any more: every level starts with the full map (unseen lines in the map colour)
    s = ca.Src(fx, 'rlplayer.a')
    old = ';\tlda\t#0\t\t\t\t; No Computer Map/BackPack\n\tifn\tDEBUG\n\tlda\t#1\n\tendif\n\tsta\tComputerMap\n'
    new = (f'\tlda\t#1\t\t\t\t; Full map from the start ({MARK})\n\tsta\tComputerMap\n'
           '\tlda\t#0\n')
    if old in s.t:
        s.t = s.t.replace(old, new)
    assert new in s.t
    # Circle strafing: one variable (PlayerMouseX) carried either the turning or the strafing speed, and the engine
    # didn't turn while strafing. Now it is always the turning speed; the GSU knows the strafing speed itself.
    if 'run and turn as if not strafing' not in s.t:
        s.sub("\tand\t#(pjSTRAFELEFT|pjSTRAFERIGHT)\t; STRAFE?\n\tbeq\tCJY2200\t\t\t\t; No\n"
              "\tldy\t#($03c0<<1)\t\t\t; Yes, Set Strafing Velocity\n\tsty\tITemp\n\tlda\tJOY1+1\n\tlsr\ta\n\tlsr\ta\n"
              "\tmode\t'A!'\n\tstz\tPlayerMouseX\n\tbra\tCJY2400\n\tmode\t'a'\nCJY2200\n"
              "\tlda\tPlayerJoy0\t\t\t; Previously STRAFING?\n\tand\t#(pjSTRAFELEFT|pjSTRAFERIGHT)\n"
              "\tbeq\tCJY2220\t\t\t\t; No\n\tmode\t'A!'\t\t\t\t; Yes, Clear Strafing Velocity\n"
              "\tstz\tPlayerMouseX\nCJY2220\n",
              f"\t\t\t\t\t; {MARK}, circle strafing: turn as if not strafing\n")
        s.sub("\tlda\tPlayerJoy\t\t\t; GSU JoyStick Bits\n\tand\t#(pjSTRAFELEFT|pjSTRAFERIGHT)\t; STRAFING While RUNNING?\n"
              "\tbeq\tCJY2650\t\t\t\t; No\n;\n;\t>>>   RUN AND STRAFE   <<<\n;\n"
              "\tpla\t\t\t\t\t; VELOCITY X *= 1.50\n\tsta\tPlayerMouseX\n\tcmp\t#$8000\n\tror\n\tclc\n"
              "\tadc\tPlayerMouseX\n\tbra\tCJY2950\n",
              f"\t\t\t\t\t; {MARK}, circle strafing: run and turn as if not strafing\n")
    out.append(s)
    s = ca.Src(fx, 'rlplayer2.a')
    if 'circle strafing' not in s.t:
        s.sub('_RLP2500\n\tmove\tr6,(<(PlayerMouseX+RLGSUSNESXVarsO))\n',
              f'_RLP2500\n\tiwt\tr6,#($03c0<<1)\t\t\t; {MARK}, circle strafing: own speed (as before)\n'
              '\tmove\tr0,r9\n\tmove\tr1,#pjRUN\t\t\t; running: 1.5 times\n\tand\tr1\n\tbeq\t_RLP2600\n\tnop\n'
              '\tiwt\tr6,#(($03c0<<1)*3/2)\t\t; running\n_RLP2600\n')
        s.sub("\tadd\tr1\n\tbra\t_RLP4000\t\t\t; Don't Rotate while STRAFING!\n;\tfrom\tr0\n\tsbk\n",
              f'\tadd\tr1\n;\tfrom\tr0\n\tsbk\t\t\t\t\t; {MARK}: and rotate as well\n')
    out.append(s)

    s = pristine(fx, 'RLMSG.A')
    s.sub("CHAINSAWMSGA\tdc.b\t'A CHAINSA',0\nCHAINSAWMSGB\tdc.b\t'W! FIND S',0\nCHAINSAWMSGC\tdc.b\t'OME MEAT!',0\n",
          f"CHAINSAWMSGA\tequ\tYOUGOTA\t\t; {MARK}\nCHAINSAWMSGB\tdc.b\t' SUPER SH',0\n"
          "CHAINSAWMSGC\tdc.b\t'OTGUN!',0\n")
    s.sub("COMPUTERMAPMSGA\t\tdc.b\t'COMPUTER ',0\nCOMPUTERMAPMSGB\t\tdc.b\t'AREA MAP',0\n",
          f"COMPUTERMAPMSGA\t\tdc.b\t'MEGASPHER',0\t; {MARK}\nCOMPUTERMAPMSGB\t\tdc.b\t'E!',0\n")
    out.append(s)

    # ---- level order: slots in sequence, the last Doom II map's exit finishes the game (27) ---------
    # No skill-based early endings (Doom-FX ends Episode 1/2 early on the easy skills).
    s = ca.Src(fx, 'rage.a')
    nxt = [k + 1 for k in range(27)]
    nxt[len(SLOTS) - 1] = 27
    i = s.t.index('NextLevelI\n')
    j = s.t.index('\n', s.t.index('; E3M1->E3M8', i))
    s.t = (s.t[:i] + 'NextLevelI\n' + ''.join(
        f"\tdc.b\t{', '.join(f'{v:02d}' for v in nxt[e * 9:e * 9 + 9])}\t; E{e + 1}M1->E{e + 1}M9  ({MARK}: in order)\n"
        for e in range(2)) + f"\tdc.b\t{', '.join(f'{v:02d}' for v in nxt[18:27])}\t; E3M1->E3M8\n" + s.t[j + 1:])
    for n_ in ('18', '9'):
        s.t, k = re.subn(rf'^\tcpy\t#{n_}(\t+; Stop at end of Episode)', rf'\tcpy\t#99\1', s.t, flags=re.M)
        assert k <= 1, n_
    # split maps (doom2_psx.split_map, slots MAPnnA/B/C): no score screen on entering a later part, and no
    # retail episode break at slots 9/18 (one Doom II episode per cartridge)
    cont = [int(len(n) > 5 and n[5] != 'A') for n in dm.MAP_NAMES] + [0] * (27 - len(dm.MAP_NAMES))
    blk(s, 'ContLevelI', 'NextLevelI\n',
        f'ContLevelI\t\t\t\t\t; 1 = later part of a split map\n' + ''.join(
            f"\tdc.b\t{', '.join(str(v) for v in cont[e * 9:e * 9 + 9])}\n" for e in range(3)) +
        '\tdc.b\t0\t\t\t\t; 27 = the end: score and story screens (read as Level 27)\n', before=True)
    s.sub('RAGE8000\n\tifn\tuseSCORE\n\tjsl\tScore\t\t\t\t; Score Screen\n\tendif\n'
          "\tmode\t'A!'\n\tlda\tLevel\t\t\t\t; Current Level\n\tcmp\t#27\t\t\t\t; GAME OVER?\n"
          '\tbeq\tRAGE9000\t\t\t; YES!\n\tcmp\t#9\t\t\t\t; E2M1?\n\tbeq\tRAGE8500\n'
          '\tcmp\t#18\t\t\t\t; E3M1?\n\tbeq\tRAGE8500\n',
          'RAGE8000\n\tifn\tuseSCORE\n'
          f'\tldx\tLevel\t\t\t\t; {MARK}: later part of a split map?\n'
          '\tlda\t>ContLevelI,x\n\tand\t#$00ff\n\tbne\tRAGE8100\t\t\t; Yes, no Score Screen\n'
          '\tjsl\tScore\t\t\t\t; Score Screen\nRAGE8100\n\tendif\n'
          "\tmode\t'A!'\n\tlda\tLevel\t\t\t\t; Current Level\n\tcmp\t#27\t\t\t\t; GAME OVER?\n"
          f'\tbeq\tRAGE9000\t\t\t; YES! ({MARK}: no episode break at 9/18)\n')
    loadout(s)
    out.append(s)

    # Doom II maps use slots E1M1.. (doom2_monsters.MAP_SLOTS); the other retail slots are off.
    # The episode menu offers Episode 1 only.
    # one sky for every slot: the renderer reads E2/E3 skies at $01:C000, but heretic_skyfix lays out
    # only the E1 sky ($01:8000); MAP11 sits in slot E2M1
    for fn in ('rldrawf.a', 'rldrawf2.a'):
        s = ca.Src(fx, fn)
        s.t = s.t.replace('\tmove\tr5,(<EMNUM)\t\t\t; Get Episode/Mission\n',
                          f'\tmove\tr5,#0\t\t\t\t; {MARK}: E1 sky layout in every slot\n')
        assert f'r5,#0\t\t\t\t; {MARK}' in s.t, fn
        out.append(s)
    # the score screen shows the episode texts on reaching levels 9 / 18: only the game's end (27) does now
    s = ca.Src(fx, 'score.a')
    for n_, ep in (('9', 'E1'), ('18', 'E2')):
        s.t, k = re.subn(rf'(\tldx\t#<Score{ep}Text\t+; Finished Episode {ep}\?\n\tcmp\t#){n_}\n',
                         rf'\g<1>99\t\t\t\t; {MARK}: no episode end here\n', s.t)
        assert k == 1 or f'#<Score{ep}Text' in s.t and '#99\t\t\t\t; ' + MARK in s.t, ep
    # ---- score screen: one background for every slot (a cartridge is one Doom II episode; slots 10-27 are
    # still 'E2/E3' to the engine). The E2/E3 transfer tables point at the E1 picture and their ~44 KB of
    # picture data is left out of the ROM.
    s.t = re.sub(r'^(\tdc\.4\t)ScoreE[23](Def0|Def1|Map|RGB)\b', r'\1ScoreE1\2', s.t, flags=re.M)
    i_ = s.t.find(';\n;\t* * * * * * *       SCORE E2 DATA       * * * * * * *\n')
    if i_ >= 0:
        j_ = s.t.index('\n\tendif', s.t.index('ScoreE3RGB\n', i_))
        s.t = s.t[:i_] + f';\t(SCORE E2/E3 DATA: left out, {MARK}: the E1 picture serves every slot)\n' + s.t[j_ + 1:]
    assert 'image\tRLDATA:COMP/ScoreE2' not in s.t and '\tdc.4\tScoreE2' not in s.t
    story_screens(s)
    out.append(s)
    s = ca.Src(fx, 'rlsound3.a')
    s.t = re.sub(r'^(sxMissileLaunch[ \t]*\n)sxPlasmaLaunch[ \t]*\n', r'\1', s.t, flags=re.M)   # its own sound (dm.CALLS)
    # Lost Soul death: skldth is the same recording as noway (the player's grunt); PC Doom plays firxpl here
    i_ = s.t.index('\nsxLostSoulDie\n')
    j_ = s.t.index('skldth_eff\n' if 'skldth_eff\n' in s.t[i_:] else 'firxpl_eff\n', i_)
    s.t = s.t[:i_] + s.t[i_:j_].replace('skldth', 'firxpl') + 'firxpl' + s.t[j_ + 6:]
    blk(s, 'calls', ';\n;\t>>>   PLATFORMS   <<<\n;\n', dm.sound_rows(), before=True)
    out.append(s)
    s = ca.Src(fx, 'rlsound.a')
    # four sounds can stream at a time and a fifth is dropped: in a big fight that was the BFG
    blk(s, 'bfgslot', ';\n;\t>>>   NO FREE TURBOSOUNDS!   <<<\n;\n',
        f'\tcmp\t#{dm.BFG_WAVE}\t\t\t\t; The BFG? It takes the oldest sound\'s place\n'
        '\tbne\t_RIUSQ3500\n\tldx\tTSoundsI\n\tbra\t_RIUSQ5000\n_RIUSQ3500\n')
    if dm.ICON:
        blk(s, 'castsound', ';\n;\t* * * * * * *       QUEUE A REGULAR SOUND EFFECT       * * * * * * *\n',
            cast.SOUND, before=True)
    out.append(s)
    # the light tables must not start at $xx0000: a surface's light is stored as the table page's low byte and
    # 0 means 'sky', so full brightness turned floors and ceilings into sky whenever the linker put them there
    s = ca.Src(fx, 'rlcolour.a')
    blk(s, 'nosky', 'ALIGN=$100\n', '\tdcb.b\t256,0\t\t\t\t; never page 0 (= SKY)\n')
    out.append(s)
    s = ca.Src(fx, 'rage.i')
    for ep in (1, 2, 3):
        for mp in range(1, 10):
            on = int((ep, mp) in SLOTS)
            s.t, n = re.subn(rf'^(useE{ep}M{mp}\t+var\t)[01]( ;[^\n\t]*)?(\t+;)', rf'\g<1>{on} ; {MARK}\3', s.t,
                             count=1, flags=re.M)
            assert n == 1, (ep, mp)
    out.append(s)
    # one episode per cartridge: no episode menu, the skill starts the game
    s = ca.Src(fx, 'rlmenus.a')
    if '_RLEpisodeMenuData' in s.t:
        a = s.t.index('_RLSMCSkillLevel\n\tpla')
        b = s.t.index(';\n;\t>>>   MAIN MENU   <<<\n', a)
        s.t = (s.t[:a] + f'_RLSMCSkillLevel\n\tlda\tMenuItem\t\t\t; Skill Level ({MARK}: starts the game)\n'
               '\tsta\tMenuSkillLevel\n\tsta\t_SkillLevel\n\tlda\t#($4c52&$00ff)\t\t\t; NEW GAME!\n'
               '\tsta\t!(ExitLevel+RLSNESGSUXVarsO)\n\tsec\n\trts\n' + s.t[b:])
        for start, end, keep in ((';\n;\t* * * * * * *       EPISODE MENU CODE ', '_RLEMCEpisode\n', None),
                                 (';\n;\t* * * * * * *       EPISODE MENU       ', '_RLEpisodeMenuData\n', None),
                                 (';\n;\t* * * * * * *       EPISODE MENU DATA ', 'RLEpisodeMenuHDMATM\n', None)):
            a = s.t.index(start)
            b = s.t.index(end, a)
            m = re.search(r'\n;\n;\t\* \* \*', s.t[b:])
            b = b + m.start() + 1 if m else len(s.t)
            s.t = s.t[:a] + s.t[b:]
        assert 'Episode' not in re.sub(r';.*', '', s.t) and s.t.count('_RLEMCSkillMenu') == 1, 'episode menu'
    out.append(s)

    # bigger levels (doom2_monsters.LIMIT_*): the sector table must stay first in RAM7D (RIPDOOM bakes its
    # address); the vertex table after it moves up, and doom2_objfix.py moves RIPDOOM's vertex pointers
    s = ca.Src(fx, 'rle.i')
    s.after('rlpfProjectileFast\tequ\t$01\t\t\t; Projectile is FAST\n',
            f'rlpfProjectileRev\tequ\t$02\t\t\t; Projectile is a REVENANT\'S ({MARK})\n', 'rlpfProjectileRev')
    for name, val in (('MaxRLVertexes', dm.LIMIT_VERTEXES), ('MaxRLSectors', dm.LIMIT_SECTORS),
                      ('MaxRLLines', dm.LIMIT_LINES)):
        s.t, n = re.subn(rf'^({name}\t+equ\t)\d+', rf'\g<1>{val}', s.t, count=1, flags=re.M)
        assert n == 1, name
    out.append(s)

    # GBA-style sight limit: beyond SIGHT_DISTANCE (max(|dx|,|dy|), map units) monsters can't target the
    # player: no chasing, no attacks (they wander as when a wall blocks their view). Doom-FX: 1200.
    s = ca.Src(fx, 'rlenemies.i')
    s.t = re.sub(r'^(edSightDistance\t+equ\t)\d+(\t+;[^\n(]*)(?: \([^\n]*\))?$',
                 rf'\g<1>{SIGHT_DISTANCE}\2 ({MARK}: was 1200)', s.t, count=1, flags=re.M)
    s.t = re.sub(r'^edBossSightDistance.*\n', '', s.t, flags=re.M)
    s.t, n = re.subn(r'^(edSightDistance\t.*\n)',
                     rf'\1edBossSightDistance\tequ\t{BOSS_SIGHT_DISTANCE}\t\t; Same for the two big bosses ({MARK})\n',
                     s.t, count=1, flags=re.M)
    assert n == 1 and f'edSightDistance\t\tequ\t{SIGHT_DISTANCE}\t' in s.t
    out.append(s)
    s = ca.Src(fx, 'rlenemies3.a')                # saved each run: also reassembles it with the new limits
    blk(s, 'bosssight', '\tmove\tr1,#edSightDistance\t\t; Too Far Away?\n', BOSS_SIGHT_CODE)
    out.append(s)

    # Per-level wall tables (doom2_textab.py): a face's texture byte is wall# * 2 (128 walls per level), so
    # each slot numbers its walls locally. With useTEXTURES off the renderer indexes RLWallsTable with that
    # byte: RLWallsTable = one 256-byte table per slot; the level's table address goes to EMTEXTURES at load
    # and rlvsegs3.a reads it there. The slot's switch translation block is copied over
    # _RLTextureXLatTable (256 bytes) at load.
    s = pristine(fx, 'rlwalls.a')
    s.sub('RLWallsTable\n\timage\tRLDATA:WALLS/WALLS.TBL\n',
          f'RLWallsTable\t\t\t\t\t; {MARK}: 128 words per slot\n\timage\tRLDATA:WALLS/TEXLEV.TBL\n')
    out.append(s)
    s = pristine(fx, 'rltextures.a')
    s.sub('RLTextureXLatTable\n\timage\tRLDATA:WALLS/TEXTURE2.TBL\nRLTextureXLatTableE\n',
          'RLTextureXLatTable\n\timage\tRLDATA:WALLS/TEXXLAT0.TBL\nRLTextureXLatTableE\n'
          f'RLTextureXLatLevels\t\t\t\t; {MARK}: 256 bytes per slot, copied per level\n'
          '\timage\tRLDATA:WALLS/TEXLEV2.TBL\n')
    out.append(s)
    s = ca.Src(fx, 'rlram7.a')
    blk(s, 'textab', '_RLTextureXLatTable\tds.b\t<(RLTextureXLatTableE-RLTextureXLatTable) ; TEXTURE->ALTTEXTURE\n',
        'EMTEXTURES\t\tds.w\t1\t\t; Pointer to the level\'s RLWallsTable\n'
        'PlayerFall\t\tds.w\t1\t\t; Player\'s falling speed, 8.8 (0 = not falling)\n')
    # The stock size is a difference of symbols from another module, which assembles as 0: the table then
    # overlaid EMTEXTURES (zeroed by the copy below, so it only worked while WALLS sat at a bank start),
    # CheatGod and _RLTasks. Reserve the 256 bytes the per-level copy writes.
    s.t = s.t.replace('_RLTextureXLatTable\tds.b\t<(RLTextureXLatTableE-RLTextureXLatTable) ; TEXTURE->ALTTEXTURE\n',
                      f'_RLTextureXLatTable\tds.b\t256\t\t\t; TEXTURE->ALTTEXTURE ({MARK}: one slot\'s block)\n')
    assert f'_RLTextureXLatTable\tds.b\t256' in s.t
    # Full lists (see the end of patch): room for more visible floors/ceilings than MaxRLVFloors (40)
    s.sub('_RLFloors\t\tds.b\t(MaxRLVFloors*rlfdSize)\t\t; Floors/Ceilings\n',
          f'_RLFloors\t\tds.b\t({MAX_FLOORS}*rlfdSize)\t\t; Floors/Ceilings ({MARK}: was 40)\n')
    s.sub('(MaxRLMPlats*rlptSize)\t\t; Platform Task Data\n',
          f'(MaxRLMPlats*(rlptSize+2))\t; Platform Task Data ({MARK}: + the lift\'s starting height)\n')
    out.append(s)
    s = pristine(fx, 'rlvsegs3.a')
    s.t = s.t.replace('\tmove\trRLWallsTable,#<(RLWallsTable)\t\t; RLWallsTable\n',
                      f'\tmove\trRLWallsTable,(<EMTEXTURES)\t\t; {MARK}: level\'s RLWallsTable\n')
    assert '(<EMTEXTURES)' in s.t
    out.append(s)
    s = levels_src
    blk(s, 'textab', '\tsta\tEMBLOCKMAPDIM\n',
        '\ttxa\t\t\t\t\t; .X = Level*4 -> Level*256\n'
        '\tasl\ta\n\tasl\ta\n\tasl\ta\n\tasl\ta\n\tasl\ta\n\tasl\ta\n'
        '\tpha\n\tclc\n\tadc\t#<RLWallsTable\n\tsta\tEMTEXTURES\t\t\t; Level\'s wall table\n'
        '\tpla\n\tclc\n\tadc\t#<RLTextureXLatLevels\n\tsta\tTemp\n'
        '\tlda\t#^RLTextureXLatLevels\n\tsta\tTemp+2\n\tldy\t#0\n'
        '_RILTX\n\tlda\t[Temp],y\t\t\t; Level\'s switch translation\n\ttyx\n'
        '\tsta\t>_RLTextureXLatTable,x\n\tiny\n\tiny\n\tcpy\t#256\n\tbne\t_RILTX\n')
    out.append(s)

    # Full lists. Doom-FX never checks its two wall lists: with more than MaxRLVSegs (168) visible walls the
    # list ran into the clip zones behind it, and an AREA/SEGS list past the end of cartridge RAM wrapped to
    # $700000; the GSU then looped forever (MAP29B, MAP19B and MAP14B from some places). Stop adding when full.
    # The AREA list was filled farthest first and read backwards, so a full one lost the room around the player
    # (MAP14A's south building, looking north). Now it is filled nearest first and linked forwards: only the
    # farthest walls are missing.
    s = pristine(fx, 'rlbsp.a')
    s.sub('\twith\trAreaPtrP\t\t\t; Previous AREA/SEGS Entry\n\tbra\t_RLBSPNode0\n\tsub\trAreaPtrP\n',
          f'\tiwt\trAreaPtrP,#<SLAreaPtr\t\t; {MARK}: the first AREA\'s address goes here\n'
          '\tbra\t_RLBSPNode0\n\tnop\n')
    s.sub('\tmove\t(<SLAreaPtr),rAreaPtrP\t\t; Save Pointer to First AREA/SEGS Entry\n',
          f'\tsub\tr0\t\t\t\t; {MARK}: no AREA after the last one\n\tstw\t(rAreaPtrP)\n')
    s.sub('\tfrom\trAreaPtrP\t\t\t; Save Pointer to Previous AREA/SEG\n\tstw\t(rAreaPtr)\n',
          f'\tfrom\trAreaPtr\t\t\t; {MARK}: the AREA before points to this one\n\tstw\t(rAreaPtrP)\n')
    s.sub('\tbpl\t_RBN4000\t\t\t; >= 0 = LEFT\n', f'\tbmi\t_RBN4000\t\t\t; {MARK}: the near side first\n')
    s.sub('\tmove\tr0,(<EMAREAS)\t\t\t; AREA Base\n',
          '\tmove\tr0,(<EMAREAS)\t\t\t; AREA Base\n'
          f'\tiwt\tr1,#$fe80\t\t\t; {MARK}: room for one more AREA (27 SEGS)?\n'
          '\tfrom\tr1\n\tcmp\trAreaPtr\n\tbcc\t_RBN1900\t\t\t; No, leave it out\n\tnop\n')
    s.sub('\tmove\tr15,r0\n\tinc\trAreaPtr\n',
          '\tmove\tr15,r0\n\tinc\trAreaPtr\n'
          f'_RBN1900\t\t\t\t\t; {MARK}: list full, back to the caller\n'
          '\tdec\trBSPStack\n\tdec\trBSPStack\n\tto\tr15\n\tldw\t(rBSPStack)\n\tnop\n')
    # A part of the map (bounding box in the BSP tree) with the player exactly on its east or south edge counted as
    # outside it; from its corner it was never in view and its walls were missing (MAP29B's first teleporter).
    s.sub('\tfrom\trPt2Y\t\t\t\t; @CMP@\n;\tto\tr0\n\tsub\trViewY\n\tbge\t_RBSGHI\n',
          f'\tfrom\trViewY\t\t\t\t; {MARK}: on the edge is inside\n;\tto\tr0\n\tsub\trPt2Y\n\tblt\t_RBSGHI\n')
    s.sub('_RBSEF\n;\tfrom\tr0\n\tcmp\trPt2X\n\tbge\t_RBSF\t\t\t\t; <F>\n',
          f'_RBSEF\n\tfrom\trPt2X\t\t\t\t; {MARK}: on the edge is inside\n\tcmp\tr0\n\tblt\t_RBSF\t\t\t\t; <F>\n')
    out.append(s)
    s = pristine(fx, 'rlsegs4.a')
    s.sub('_RLAddVSeg800\n',
          '_RLAddVSeg800\n'
          f'\tiwt\tr0,#<_RLVSegListE\t\t; {MARK}: VisibleSegmentList full?\n'
          '\tsub\trVSeg\n\tdec\tr0\n\tbmi\t_RLAddVSeg900\t\t\t; Yes, stop here\n\tnop\n')
    out.append(s)

    # The floors/ceilings of each of the three picture strips: number 41 (MAP29B, from a few exact angles)
    # overwrote the wall plots behind the list, and the GSU never came back. 56 now (3 KB of 14 KB free
    # there used), and a full list leaves the farthest floor out.
    s = pristine(fx, 'rltracef.a')
    s.sub(';\n;\t>>>   CREATE A NEW FLOOR/CEILING   <<<\n;\n_RLAF4000\n\tmove\tr0,(<TRFloorsEnd)\t\t; Get Pointer to End of FloorsData\n',
          f'_RLAF3900\t\t\t\t\t; {MARK}: list full, no floor/ceiling here\n'
          '\tibt\trFloorCeilingPtr,#0\n\tjmp\tr11\n\tnop\n'
          ';\n;\t>>>   CREATE A NEW FLOOR/CEILING   <<<\n;\n_RLAF4000\n\tmove\tr0,(<TRFloorsEnd)\t\t; Get Pointer to End of FloorsData\n'
          f'\tiwt\tr1,#<_RLWalls\t\t\t; {MARK}: floors list full?\n'
          '\tcmp\tr1\n\tbcs\t_RLAF3900\t\t\t; Yes\n\tnop\n')
    out.append(s)

    # Walls are plotted from the bottom up. When rounding left one screen row at the top of a wall, it got the
    # picture's bottom row (the picture started over): a stray line on top of walls, and across the Icon of
    # Sin's face, which is made of stacked walls. That row now repeats the picture's top row.
    s = pristine(fx, 'rltracew3.a')
    s.sub('\tsub\tr0\n\tbra\t_RLAWP6200\n;\n',
          '\tsub\tr0\n'
          f'\tfrom\trYs\t\t\t\t; {MARK}: only one screen row left?\n\tcmp\tr1\n\tbne\t_RLAWP6200\n'
          '\tinc\trWallPlotPtr\n'
          '\tadd\tr6\t\t\t\t; Yes, the top row of the picture\n\tdec\tr0\n'
          '\tibt\tr6,#1\n\tbra\t_RLAWP6200\n\tnop\n;\n')
    out.append(s)

    # Lifts whose floor a switch raises first (MAP23, MAP28, MAP29B): the lift data holds the floor's height at
    # the start of the level, so such a lift came back up only that far and stayed down for good. It now
    # returns to where it was used, if that is higher. And a lift with nowhere to go (its floor not raised yet)
    # doesn't run: for 3 seconds it kept the floor busy, and the switch pressed then was used up for nothing.
    s = pristine(fx, 'rlplats.a')
    s.sub('\tadc\t#rlptSize\n', f'\tadc\t#rlptSize+2\t\t\t; {MARK}: + the lift\'s starting height\n')
    s.sub('\tadd\t#rlptSize\n', f'\tadd\t#rlptSize+2\t\t\t; {MARK}\n')
    assert s.t.count('rlptSize+2') == 3 == s.t.count('rlptSize'), 'rlplats.a: rlptSize'
    out.append(s)
    s = pristine(fx, 'rllifts.a')
    s.sub('_RAPL500\n\tlink\t#4\n',
          f'\tnop\t\t\t\t\t; {MARK}: a lift with nowhere to go?\n'
          '\tfrom\trLiftData\n\tto\tr14\n\tadd\t#rlplsMinHeight\n'
          '\tto\tr1\t\t\t\t; R1 = Minimum Floor Height\n\tgetb\n\tinc\tr14\n\twith\tr1\n\tgetbh\n\tinc\tr14\n'
          '\tto\tr2\t\t\t\t; R2 = Maximum Floor Height\n\tgetb\n\tinc\tr14\n\twith\tr2\n\tgetbh\n'
          '\tfrom\tr2\n\tcmp\tr1\n\tbne\t_RAPL500\t\t\t; No\n\tnop\n'
          '\tfrom\trSectorData\n\tadd\t#rlsdFloorHeight\n\tldw\t(r0)\n\tcmp\tr1\n'
          '\tbeq\t_RAPL800\t\t\t; Yes, and the floor is down there\n\tnop\n'
          '_RAPL500\n\tlink\t#4\n')
    s.sub('\tfrom\trSectorData\t\t\t; SECTORDATA\n\tstw\t(r6)\n',
          '\tfrom\trSectorData\t\t\t; SECTORDATA\n\tstw\t(r6)\n'
          f'\tinc\tr6\t\t\t\t; {MARK}: the height it starts from\n\tinc\tr6\n'
          '\tfrom\trSectorData\n\tadd\t#rlsdFloorHeight\n\tldw\t(r0)\n\tstw\t(r6)\n')
    a = '\tto\tr2\t\t\t\t; MAXIMUM FLOOR HEIGHT\n'
    i = s.t.index(a)
    old = s.t[i:s.t.index('\twith\tr2\n\tgetbh\n', i)] + '\twith\tr2\n\tgetbh\n'
    s.sub(old, old +
          f'\tdec\tr6\t\t\t\t; {MARK}: moving floor (rlpmMovement = 2)?\n\tdec\tr6\n\tbeq\t_TLR700\t\t\t\t; Yes\n\tnop\n'
          '\tfrom\trTaskData\t\t\t; No, back to the height it started from, if higher\n\tto\tr1\n\tadd\t#rlptSize\n'
          '\tto\tr1\n\tldw\t(r1)\n\tfrom\tr1\n\tcmp\tr2\n\tblt\t_TLR700\n\tnop\n\tmove\tr2,r1\n_TLR700\n')
    out.append(s)

    # RIPDOOM is not rebuilt (SAS/C 6.50 can't assemble it): doom2_objfix.py renumbers its output.
    now = time.time()
    for s in out:
        s.save()
        os.utime(s.path, (now, now))
        print('patched', s.name)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fx', default=dm.FX)
    patch(os.path.abspath(ap.parse_args().fx))
