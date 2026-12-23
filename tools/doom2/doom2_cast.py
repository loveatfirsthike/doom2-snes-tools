"""Doom II's cast call after the last story screen (the cartridge with MAP30).

Mode 3: BG2 (4bpp) = BOSSBACK, BG1 (8bpp) = one monster drawn by the Super FX from the game's own sprite
strips (any image on the cartridge, full resolution), OBJ = its name in Doom's small font. Music D_EVIL.
A fire button kills the monster and brings on the next one, like Doom II; Start leaves.

  score.a (doom2_engine.py story_screens -> asm_block): the code. SCR3000 jumps to Cast at the cartridge's end.
  rlsound.a (sound_block): two entries into the in-game sound code, in the engine's WRAM code.
  castdata.i, ART/CastBG.def.0/.1, ART/CastMap (this script): pictures, palette, animation tables.
Everything drawn comes from the user's own WAD at build time.

VRAM (words): $0000 BG1 tiles 0-255 / 256-510 (two buffers, 511 blank) | $4000 BG2 tiles, $7400 font (OBJ
second name table) | $7800 BG1 map | $7C00 BG2 map. GSU RAM: LUT $8F00, bitmap $9000 (28 x 16 tiles, 128 high).
CGRAM: 0-95 BOSSBACK (6 x 15 colours), 97-239 sprites, 240-255 text. Sprite pixels go through the LUT.

usage: D2_EPISODE=3 py -I tools/doom2/doom2_cast.py --fx doom2-fx-e3 [--preview out.png]
"""
import argparse
import os
import re
import struct
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'heretic'))
import heretic_intermission as HI  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doom2_monsters as dm  # noqa: E402
import mkwall  # noqa: E402

DOOM2_WAD = os.path.join(dm._ROOT, 'Doom II', 'DOOM2.WAD')
READ_SONG, READ_MODULE = 18, 20         # D_READ_M: every story screen (doom2_music.py)
CAST_SONG, CAST_MODULE = 17, 19         # D_EVIL
BMP_COLS, BMP_ROWS = 28, 16             # GSU bitmap, tiles
PIC_TOP = 12                            # black lines above the 200-line picture
FEET = 170                              # Doom: sprites stand at y 170 of 200
NAME_Y = 181
MAP_COL, MAP_BOTTOM = 2, 23             # BG1 map cell of the bitmap's column 0 / bottom row
DRAW_TICKS = 3                          # 1/60 s one frame change costs before its own delay
CROP = 32                               # BOSSBACK is 320 wide: the middle 256


def W(names, t, n=1):
    return [(f, t, None) for f in names] * n


# name, sight sound, walk, attack [(frame, 1/60 s, sound)], death sound, death frames. Frames that this
# build left off the cartridge (trimmed animations) are skipped.
Z4 = lambda s: [s + c + '1' for c in 'ABCD']  # noqa: E731
CAST = [
    ('ZOMBIEMAN', 'posit1', W(Z4('POSS'), 14, 2), [('POSSE1', 17, None), ('POSSF1', 14, 'pistol'), ('POSSE1', 14, None)],
     'podth3', ['POSSH0', 'POSSI0', 'POSSJ0', 'POSSK0', 'POSSL0']),
    ('SHOTGUN GUY', 'posit1', W(Z4('SPOS'), 14, 2), [('SPOSE1', 17, None), ('SPOSF1', 17, 'shotgn'), ('SPOSE1', 17, None)],
     'podth3', ['SPOSH0', 'SPOSI0', 'SPOSJ0', 'SPOSK0', 'SPOSL0']),
    ('HEAVY WEAPON DUDE', 'posit1', W(['CPOSA1', 'CPOSC1'], 14, 4),
     [('CPOSE1', 17, None)] + [('CPOSF1', 7, 'pistol'), ('CPOSE1', 7, None)] * 4,
     'podth3', ['CPOSH0', 'CPOSI0', 'CPOSK0', 'CPOSN0']),
    ('IMP', 'bgsit1', W(Z4('TROO'), 14, 2), [('TROOE1', 14, None), ('TROOF1', 14, None), ('TROOG1', 14, 'firsht')],
     'bgdth1', ['TROOI0', 'TROOJ0', 'TROOK0', 'TROOL0', 'TROOM0']),
    ('DEMON', 'sgtsit', W(Z4('SARG'), 10, 3), [('SARGE1', 14, 'claw'), ('SARGF1', 14, None), ('SARGG1', 14, None)],
     'bgdth1', ['SARGI0', 'SARGK0', 'SARGL0', 'SARGN0']),
    ('LOST SOUL', None, W(['SKULA1', 'SKULB1'], 14, 4), [('SKULC1', 14, 'sklatk')] + W(['SKULD1', 'SKULC1'], 9, 3),
     'firxpl', ['SKULF0', 'SKULH0', 'SKULI0']),
    ('CACODEMON', 'cacsit', W(['HEADA1'], 40, 3), [('HEADB1', 9, None), ('HEADC1', 9, None), ('HEADD1', 14, 'firsht')],
     'cacdth', ['HEADH0', 'HEADJ0', 'HEADK0', 'HEADL0']),
    ('HELL KNIGHT', 'brssit', W(['BOS2A1C1', 'BOS2B1D1'], 14, 4), [('BOS2E1', 20, None), ('BOS2G1', 20, 'firsht')],
     'brsdth', ['BOS2I0', 'BOS2K0', 'BOS2O0']),
    ('BARON OF HELL', 'brssit', W(Z4('BOSS'), 14, 2), [('BOSSE1', 14, None), ('BOSSF1', 14, None), ('BOSSG1', 14, 'firsht')],
     'brsdth', ['BOSSJ0', 'BOSSK0', 'BOSSL0', 'BOSSM0']),
    ('ARACHNOTRON', 'bspsit', W(['BSPIA1D1', 'BSPIC1F1'], 14, 4),
     [('BSPIG1', 24, None)] + [('BSPIH1', 7, 'plasma'), ('BSPIG1', 7, None)] * 3,
     'dmpain', ['BSPIJ0', 'BSPIL0', 'BSPIN0', 'BSPIP0']),
    ('PAIN ELEMENTAL', 'pesit', W(['PAINA1', 'PAINC1'], 20, 3), [('PAIND1', 17, None), ('PAINF1', 20, 'sklatk')],
     'cacdth', ['PAINH0', 'PAINJ0', 'PAINL0']),
    ('REVENANT', 'skesit', W(['SKELA1D1', 'SKELC1F1'], 14, 4), [('SKELJ1', 20, 'firsht'), ('SKELK1', 20, None)],
     'bgdth1', ['SKELM0', 'SKELO0', 'SKELQ0']),
    ('MANCUBUS', 'mansit', W(['FATTA1', 'FATTC1'], 17, 4), [('FATTG1', 30, None)] + [('FATTH1', 17, 'firsht'), ('FATTG1', 10, None)] * 2,
     'brsdth', ['FATTK0', 'FATTM0', 'FATTO0', 'FATTT0']),
    ('ARCH-VILE', 'vilsit', W(['VILEA1D1', 'VILEC1F1'], 10, 5), [('VILEH1', 34, None), ('VILEN1', 34, 'firxpl')],
     'brsdth', ['VILER0', 'VILEV0', 'VILEZ0']),
    ('SPIDER MASTERMIND', 'spisit', W(['SPIDA1', 'SPIDB1', 'SPIDC1'], 14, 3),
     [('SPIDG1', 24, None)] + [('SPIDH1', 7, 'pistol'), ('SPIDG1', 7, None)] * 4,
     'brsdth', ['SPIDK0', 'SPIDM0', 'SPIDO0', 'SPIDS0']),
    ('CYBERDEMON', 'cybsit', W(Z4('CYBR'), 14, 2), [('CYBRE1', 10, None), ('CYBRF1', 20, 'firsht')] * 3,
     'brsdth', ['CYBRI0', 'CYBRJ0', 'CYBRK0', 'CYBRO0', 'CYBRP0']),
    ('OUR HERO', None, W(['PLAYA1', 'PLAYC1'], 14, 4), [('PLAYE1', 17, None), ('PLAYF1', 14, 'sawful'), ('PLAYE1', 20, None)],
     'plpain', ['PLAYH0', 'PLAYJ0', 'PLAYK0', 'PLAYN0']),
]
DIE_T, LAST_T = 11, 70                  # death frames; the body lies there a moment

# ---- 65816 / Super FX code (score.a) ----------------------------------------------------------------------
CODE = r"""
	SECTION	CASTCODE,RELOC,BASE=$80000000,RORG=$400000
;
;	* * * * * * *       DOOM II CAST CALL       * * * * * * *
;
castFIRE	equ	$c0f0			; B Y A X L R
castSTART	equ	$1000
;
	dbr	?
	dpr	0
Cast
	mode	'AX!'
	lda	#DCOM_FADE_AND_STOP
	ldy	#$0201
	jsl	__SendDriverCommand
	jsl	FadeScreenOff
	mode	'AX!'
	lda	#((CASTMODULE<<8)|CASTSONG)
	jsl	_PlaySong
	jsl	_RLInitSound
	mode	'AX!'
	ldx	#<CastXFer
	lda	#^CastXFer
	jsl	XFer
	mode	'AX!'
	ldx	#256-2				; Colour translation for the Super FX
CST100
	lda	>CastLUT,x
	sta	>$708f00,x
	dex
	dex
	bpl	CST100
;
	stz	sfxSFR				; Super FX: 256 colours, 128 lines, own code bank
	mode	'a!'
	lda	#%00000001
	sta	sfxCLK
	lda	#%10100000
	sta	sfxCONFIG
	lda	#%00011011
	sta	sfxSCR
	lda	#($9000>>10)
	sta	sfxSCBR
	lda	#^_CastGSU
	sta	sfxPCB
;
	lda	#3				; Mode 3: BG1 256 colours, BG2 16 colours
	sta	BGMODE
	lda	#$78
	sta	BG1SC
	lda	#$7c
	sta	BG2SC
	lda	#$40				; BG1 chars $0000, BG2 chars $4000
	sta	BG12NBA
	lda	#%00000011			; OBJ 8x8, chars $6000/$7000
	sta	OBJSEL
	stz	MOSAIC
	stz	SETINI
	stz	CGSWSEL
	stz	CGADSUB
	stz	BG2HOFS
	stz	BG2HOFS
	lda	#BGVOFS
	sta	BG2VOFS
	lda	#$ff
	sta	BG2VOFS
	lda	#$80
	sta	RGBXfer
	mode	'A!'
	lda	#$0013
	sta	TM
	lda	_RDNMI				; NMI on (screen still blank)
	mode	'a!'
	lda	#$81
	sta	NMITIMEN
	mode	'A!'
;
	lda	#^CastMons
	sta	cM+2
	sta	cS+2
	sta	cF+2
	stz	cV
	lda	#$ffff
	sta	cJ
	lda	#(castFIRE|castSTART)
	sta	cK
CST1000
	lda	#<CastMons
	sta	cM
	lda	INIDISP_S			; First time: draw before the screen comes on
	and	#$0080
	beq	CST2000
	jsr	CastName
	lda	[cM]
	sta	cS
	lda	[cS]
	sta	cF
	jsr	CastDraw
	jsl	FadeScreenOn
	mode	'AX!'
;
;	>>>   NEXT MONSTER   <<<
;
CST2000
	jsr	CastName
	stz	cP
	ldy	#8				; Sight sound
	lda	[cM],y
	and	#$00ff
	jsr	CastSnd
CST2200
	lda	[cM]				; Walk
	sta	cS
	jsr	CastSeq
	bcs	CST3000
	ldy	#2				; Attack
	lda	[cM],y
	sta	cS
	jsr	CastSeq
	bcc	CST2200
CST3000
	lda	cP
	and	#castSTART
	bne	CST9000
	lda	#castSTART			; Die
	sta	cK
	stz	cP
	ldy	#9
	lda	[cM],y
	and	#$00ff
	jsr	CastSnd
	ldy	#4
	lda	[cM],y
	sta	cS
	jsr	CastSeq
	bcs	CST9000
	lda	#(castFIRE|castSTART)
	sta	cK
	lda	cM
	clc
	adc	#10
	sta	cM
	lda	[cM]				; End of the list?
	bne	CST2000
	jmp	CST1000
;
;	>>>   START: LEAVE   <<<
;
CST9000
	wai					; Not right behind a sound upload (_CastSoundTick)
	wai
	lda	#DCOM_FADE_AND_STOP
	ldy	#$0201
	jsl	__SendDriverCommand
	jsl	FadeScreenOff
	mode	'a!'
	stz	sfxPCB
	mode	'AX!'
	rtl

;
;	>>>   SOUND .A (0 = NONE)   <<<
;
CastSnd
	cmp	#0
	beq	CSN900
	jsl	_CastSound
	mode	'AX!'
CSN900
	rts

;
;	>>>   PLAY AN ANIMATION LIST, .C = 1 = BUTTON   <<<
;
CastSeq
	lda	[cS]				; Frame
	bne	CSQ100
	clc
	rts
CSQ100
	sta	cF
	ldy	#2				; Delay
	lda	[cS],y
	and	#$00ff
	sta	cT
	iny					; Sound
	lda	[cS],y
	and	#$00ff
	jsr	CastSnd
	jsr	CastDraw
CSQ200
	jsr	CastTick
	lda	cP
	bne	CSQ900
	dec	cT
	bne	CSQ200
	lda	cS
	clc
	adc	#4
	sta	cS
	bra	CastSeq
CSQ900
	sec
	rts

;
;	>>>   ONE VBLANK: SOUND, JOYSTICK   <<<
;
CastTick
	wai
CastTick2
	mode	'AX!'
	jsl	_CastSoundTick
	mode	'AX!'
	lda	cJ
	eor	#$ffff
	and	JOY1L
	and	cK
	ora	cP
	sta	cP
	lda	JOY1L
	sta	cJ
	rts

;
;	>>>   NAME -> SPRITES (SENT WITH THE NEXT FRAME)   <<<
;
CastName
	ldx	#(128*4)-2
	lda	#$f0f0
CNM100
	sta	OAMA,x
	dex
	dex
	bpl	CNM100
	ldx	#32-2
CNM200
	stz	OAMAA,x
	dex
	dex
	bpl	CNM200
	ldy	#6
	lda	[cM],y
	sta	cS				; List: #letters, then X/Y, char/attribute
	lda	[cS]
	and	#$00ff
	sta	cC
	ldy	#1
	ldx	#0
CNM300
	lda	[cS],y
	sta	OAMA,x
	iny
	iny
	lda	[cS],y
	sta	OAMA+2,x
	iny
	iny
	inx
	inx
	inx
	inx
	dec	cC
	bne	CNM300
	rts

;
;	>>>   DRAW FRAME [cF]   <<<
;
;	Frame: dc.b image#,X,first column,#columns,#rows ; dc.w HOFS,VOFS ; dc.b empty rows on top per column
;
CastDraw
	lda	[cF]				; R10 = Entry in the images table
	and	#$00ff
	asl	a
	clc
	adc	#<RLImagesTable
	sta	sfxR0+(10*2)
	ldy	#1
	lda	[cF],y				; R1 = X
	and	#$00ff
	sta	sfxR0+(1*2)
	iny
	lda	[cF],y				; R5 = First column's address
	and	#$00ff
	xba
	asl	a
	asl	a
	clc
	adc	#$9000
	sta	sfxR0+(5*2)
	sta	cA
	iny
	lda	[cF],y				; R12 = #Words to clear
	and	#$00ff
	sta	cC
	xba
	asl	a
	sta	sfxR0+(12*2)
	iny
	lda	[cF],y
	and	#$00ff
	sta	cR
;
	mode	'a!'
	lda	#$01				; The NMI code is in ROM: off while the Super FX has it
	sta	NMITIMEN
	lda	#%00011011			; 128 lines: a sound upload puts the game's 160 back
	sta	sfxSCR
	mode	'A!'
	lda	#<_CastGSU
	jsl	__RLCallGSU
	mode	'AX!'
	jsl	_CastSoundTick			; Catch up, NMI still off: one between the two writes that start an
						; upload makes the driver read address 0 and take the data as commands
	mode	'a!'
	lda	_RDNMI
	lda	#$81
	sta	NMITIMEN
	mode	'AX!'
;
;	>>>   SEND THE COLUMNS TO THE HIDDEN BUFFER   <<<
;
	lda	cV
	eor	#256
	sta	cV
	asl	a				; 32 words per tile
	asl	a
	asl	a
	asl	a
	asl	a
	sta	cD
	lda	#16				; Skip the rows above the picture
	sec
	sbc	cR
	xba
	lsr	a
	lsr	a
	clc
	adc	cA
	sta	cA
	ldy	#9
	sty	cY
CDR200
	wai
	mode	'a!'
	lda	#$80				; Blank: reaches into the black lines on top
	sta	INIDISP
	sta	VMAINC
	lda	#%00000001
	sta	DMA0INC
	lda	#<VMDATAL
	sta	DMA0DEST
	lda	#$70
	sta	DMA0A1B
	mode	'A!'
	lda	#4096
	sta	cX
CDR300
	ldy	cY				; Empty rows of this column
	lda	[cF],y
	and	#$00ff
	sta	cH
	xba					; * 64
	lsr	a
	lsr	a
	clc
	adc	cA
	sta	DMA0A1L
	lda	cD
	sta	VMADDL
	lda	cR
	sec
	sbc	cH
	beq	CDR400				; Nothing in it
	xba
	lsr	a
	lsr	a
	sta	DMA0NUML
	pha
	lsr	a
	clc
	adc	cD
	sta	cD
	mode	'x!'
	ldx	#1
	stx	MDMAEN
	mode	'X!'
	lda	cX
	sec
	sbc	1,s
	sta	cX
	pla
CDR400
	lda	cA
	clc
	adc	#(16*64)
	sta	cA
	inc	cY
	dec	cC
	beq	CDR500
	lda	cX
	cmp	#1024
	bcs	CDR300
	mode	'a!'
	lda	INIDISP_S
	sta	INIDISP
	jsr	CastTick2
	mode	'A'
	jmp	CDR200
CDR500
	mode	'a!'
	lda	INIDISP_S
	sta	INIDISP
	jsr	CastTick2
	mode	'A'
;
;	>>>   BUILD THE MAP   <<<
;
	ldx	#(32*32*2)-2
	lda	#511				; The blank tile
CDR600
	sta	>CastMapBuf,x
	dex
	dex
	bpl	CDR600
	lda	cV				; Tiles in the order they were sent
	sta	cD
	ldy	#3
	lda	[cF],y
	and	#$00ff
	sta	cC
	dey
	lda	[cF],y
	and	#$00ff
	clc
	adc	#(((MAPBOTTOM+1)*32)+MAPCOL)
	asl	a
	sta	cA				; Cell below the first column
	ldy	#9
	sty	cY
CDR700
	ldy	cY
	lda	[cF],y
	and	#$00ff
	sta	cH
	asl	a				; (Rows-Empty)*64 above it
	asl	a
	asl	a
	asl	a
	asl	a
	asl	a
	clc
	adc	cA
	sta	cX
	lda	cR
	asl	a
	asl	a
	asl	a
	asl	a
	asl	a
	asl	a
	eor	#$ffff
	sec
	adc	cX
	tax
	lda	cR
	sec
	sbc	cH
	beq	CDR780
	tay
CDR740
	lda	cD
	sta	>CastMapBuf,x
	inc	cD
	txa
	clc
	adc	#64
	tax
	dey
	bne	CDR740
CDR780
	inc	cA
	inc	cA
	inc	cY
	dec	cC
	bne	CDR700
;
;	>>>   SHOW IT   <<<
;
	wai
	mode	'a!'
	lda	#$80
	sta	INIDISP
	sta	VMAINC
	lda	#^CastMapBuf
	sta	DMA0A1B
	mode	'A!'
	lda	#$7800
	sta	VMADDL
	lda	#<CastMapBuf
	sta	DMA0A1L
	lda	#(32*32*2)
	sta	DMA0NUML
	mode	'x!'
	ldx	#1
	stx	MDMAEN
	ldy	#5
	mode	'a!'
	lda	[cF],y
	sta	BG1HOFS
	iny
	lda	[cF],y
	sta	BG1HOFS
	iny
	lda	[cF],y
	sta	BG1VOFS
	iny
	lda	[cF],y
	sta	BG1VOFS
	mode	'A!'
	stz	OAMADDL
	lda	#<OAMA
	sta	DMA0A1L
	lda	#(128+8)*4
	sta	DMA0NUML
	ldx	#<OAMDATA
	stx	DMA0DEST
	ldx	#%00000010
	stx	DMA0INC
	ldx	#^OAMA
	stx	DMA0A1B
	ldx	#1
	stx	MDMAEN
	mode	'aX!'
	lda	INIDISP_S
	sta	INIDISP
	jmp	CastTick2

;
;	>>>   SUPER FX: CLEAR, THEN DRAW ONE IMAGE BOTTOM-UP, COLUMN BY COLUMN   <<<
;
;	R1 = X, R5/R12 = area to clear, R10 = entry in RLImagesTable
;
	SECTION	CASTGSU,RELOC,BASE=$80000000,RORG=$8000
	cpu	sfx
_CastGSU0
	align	16
_CastGSU
	ibt	r0,#$70
	ramb
	ibt	r0,#0
	cmode
	iwt	r13,#<_CGS100
	sub	r0
	cache
_CGS100
	stw	(r5)
	inc	r5
	loop
	inc	r5
;
	ibt	r11,#^RLImagesTable
	from	r11
	romb
	move	r14,r10				; Offset of the image's data
	getb
	inc	r14
	getbh
	iwt	r10,#<RLImagesData
	with	r10
	add	r0
	move	r14,r10
	getb					; R5 = Height
	inc	r14
	move	r5,r0
	getb					; R9 = Width
	move	r9,r0
	inc	r10
	inc	r10
	iwt	r8,#$8f00			; Colour translation
	bra	_CGS200
	nop
	align	16
_CGS200
	cache
_CGS220
	from	r11
	romb
	move	r14,r10				; Next strip: address, bank
	getb
	inc	r14
	getbh
	inc	r14
	move	r7,r0
	getb
	inc	r10
	inc	r10
	inc	r10
	romb
	move	r14,r7
	iwt	r2,#127				; Bottom line
	move	r6,r5				; R6 = Lines left
_CGS300
	getb
	inc	r14
	lob
	beq	_CGS400
	nop
	add	r8				; <UNIQUE>
	ldb	(r0)
	color
	plot
	dec	r1
	dec	r2
	dec	r6
	bne	_CGS300
	nop
	bra	_CGS800
	nop
_CGS400
	getb					; <SKIP>/<REPEAT>/<END>
	inc	r14
	sex
	beq	_CGS800
	nop
	bmi	_CGS500
	nop
	with	r2
	sub	r0
	with	r6
	sub	r0
	beq	_CGS800
	nop
	bpl	_CGS300
	nop
	bra	_CGS800
	nop
_CGS500
	not
	inc	r0
	move	r12,r0
	getb
	inc	r14
	lob
	add	r8
	ldb	(r0)
	color
_CGS600
	plot
	dec	r1
	dec	r2
	dec	r6
	beq	_CGS800
	nop
	dec	r12
	bne	_CGS600
	nop
	bra	_CGS300
	nop
_CGS800
	inc	r1
	dec	r9
	bne	_CGS220
	nop
	rpix
	stop
	nop
	dcb.b	16-(_CastGSU-_CastGSU0),0	; always the same size, or the linker never settles
	cpu	65816

	SECTION	CASTTABS,RELOC,BASE=$80000000,RORG=$400000
CastXFer
	dc.w	xftVRAMF16+xftRAW		; Clear BG1's tiles
	dc.4	CastZero
	dc.4	$0000
	dc.w	$8000
	dcb.w	2,0
	dc.w	xftVRAM16			; BOSSBACK, blank tiles, font
	dc.4	CastBG0
	dc.4	$4000
	dcb.w	3,0
	dc.w	xftVRAM16
	dc.4	CastBG1
	dc.4	$6000
	dcb.w	3,0
	dc.w	xftVRAM16
	dc.4	CastBGMap
	dc.4	$7c00
	dcb.w	3,0
	dc.w	xftRAM+xftRAW
	dc.4	CastRGB
	dc.4	RGBData
	dc.w	(256*2)
	dcb.w	2,0
	dc.w	xftEnd
CastZero
	dc.w	0
	include	castdata.i

	SECTION	CASTDATA0,RELOC,BASE=$80000000,RORG=$400000
CastBG0
	image	RLDATA:COMP/CastBG.def.0
	SECTION	CASTDATA1,RELOC,BASE=$80000000,RORG=$400000
CastBG1
	image	RLDATA:COMP/CastBG.def.1
CastBGMap
	image	RLDATA:COMP/CastMap
"""

SOUND = """;
;	>>>   SOUND EFFECTS OUTSIDE THE GAME (CAST CALL)   <<<
;
	dbr	0
	dpr	0
	mode	'AX'
_CastSound					; .A = Effect#
	ldx	_SoundsOn			; Sound effects enabled?
	beq	_CSD900
	xba
	ora	#$007f				; Full volume
	sta	RLSNESSounds
	lda	#1
	sta	!(RLNumSounds+RLSNESGSUXVarsO)
	jsr	_RLIRQUpdateSoundQueues
_CSD900
	rtl
_CastSoundTick					; Every VBlank
	jsr	_RLIRQUpdateSounds		; Commands first. Right after an upload the driver acknowledges,
	mode	'ax!'				; THEN clears its input ports: a command sent at once is lost
	ldx	#0
_CSD950
	lda	_MDSerialNum			; Taken? (An upload does not wait for the last command)
	cmp	APUIO2
	beq	_CSD980
	nop
	nop
	nop
	dex
	bne	_CSD950
	mode	'AX!'				; Busy: upload next time
	rtl
_CSD980
	mode	'AX!'
	jsr	_RLIRQUpdateTSounds
	rtl
"""

JOB_LINES = [f'xc -v -iRLDATA:ART/{n} -oRLDATA:COMP/{n}' for n in ('CastBG.def.0', 'CastBG.def.1', 'CastMap')]


VARS = {'cM': 'Temp', 'cK': 'Temp+4', 'cS': 'Temp2', 'cT': 'Temp2+4', 'cV': 'Temp2+6', 'cF': 'Temp3', 'cC': 'Temp3+4',
        'cA': 'Temp3+6', 'cD': 'Temp4', 'cX': 'Temp4+2', 'cJ': 'Temp4+4', 'cP': 'Temp4+6', 'cH': '_CDOfst',
        'cR': '_CDSP', 'cY': '_CDMode', 'CastMapBuf': 'DeCompBuffer'}
# cM monster record [L], cK buttons that count, cS animation list [L], cT vblanks left, cV BG1 tile buffer (0/256),
# cF frame record [L], cC columns left, cA GSU RAM / map address, cD VRAM address / tile#, cX bytes this vblank,
# cJ old joystick, cP pressed, cH empty rows, cR rows, cY list index (the weapon cutter's: ITemp belongs to the joystick code)


def asm_block():
    t = CODE
    for k, v in VARS.items():
        t = re.sub(rf'(?<![\w%]){k}\b', v, t)
    for k, v in (('CASTMODULE', CAST_MODULE), ('CASTSONG', CAST_SONG), ('BGVOFS', (-PIC_TOP - 1) & 255),
                 ('MAPBOTTOM', MAP_BOTTOM), ('MAPCOL', MAP_COL)):
        t = re.sub(rf'\b{k}\b', str(v), t)
    return t


# ---- pictures and tables ----------------------------------------------------------------------------------
def snes_word(c):
    r, g, b = (min(31, int(round(v * 31 / 255))) for v in c)
    return r | g << 5 | b << 10


def background(g):
    """BOSSBACK -> (25, 32) tiles of 64 indices, bank per tile, 96 colours (as HI.build_map)."""
    a, _, _ = g.patch('BOSSBACK')
    rgb = a[:200, CROP:CROP + 256, :3].astype(np.int64)
    tiles = rgb.reshape(25, 8, 32, 8, 3).swapaxes(1, 2).reshape(800, 64, 3)
    feats = np.concatenate([tiles.mean(1), tiles.std(1)], 1)
    lab = HI.nearest(feats, HI.kmeans(feats, 6, iters=30))
    for _ in range(5):
        banks = [HI.kmeans(tiles[lab == b].reshape(-1, 3) if (lab == b).any() else tiles[:4].reshape(-1, 3), 15,
                           iters=12, seed=b + 1) for b in range(6)]
        err = np.stack([((tiles[:, :, None] - np.asarray(q)[None, None]) ** 2).sum(-1).min(-1).sum(1) for q in banks], 1)
        lab = err.argmin(1)
    cmap = [(0, 0, 0)] * 96
    idx = np.zeros((800, 64), np.uint8)
    for b in range(6):
        cols = [HI.snes(c) for c in banks[b]]
        for j, c in enumerate(cols):
            cmap[b * 16 + 1 + j] = c
        if (lab == b).any():
            idx[lab == b] = 1 + HI.nearest(tiles[lab == b].reshape(-1, 3), cols).reshape(-1, 64)
    return idx, lab, cmap


def tile4(px):
    px = np.asarray(px).reshape(8, 8)
    out = bytearray(32)
    for y in range(8):
        for p in range(4):
            out[(y * 2 + (p & 1)) + (p >> 1) * 16] = sum(((int(px[y, x]) >> p) & 1) << (7 - x) for x in range(8))
    return bytes(out)


def effects(fx):
    t = open(os.path.join(fx, 'HD3', 'REALITY', 'MUSIC', 'doommus.asm'), encoding='latin-1').read()
    return {**{m[1]: int(m[2]) for m in re.finditer(r'^(\w+)_eff\s*=\s*(\d+)', t, re.M)},
            **{c['lump'][2:].lower(): c['effect'] for c in dm.CALLS}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fx', required=True)
    ap.add_argument('--preview')
    ap.add_argument('--edits', default='art_edits/D3', help='touch-ups from the art editor')
    a = ap.parse_args()
    if not dm.ICON:
        print('cast call: not on this cartridge')
        return
    fx = a.fx
    g = HI.Gfx(DOOM2_WAD)
    eff = effects(fx)
    ents = mkwall.parse_list(open(os.path.join(fx, 'HD', 'source', 'ImageList'), 'rb').read().decode('latin-1'))
    number = {n: i for i, (n, _) in enumerate(ents)}
    names = sorted({f for c in CAST for f, _, _ in c[2] + c[3]} | {f for c in CAST for f in c[5]})
    missing = [n for n in names if n not in number]
    if missing:
        print('cast call: not on the cartridge, skipped:', missing)
    # a sprite dropped to save space shows some other picture (UNUSED_IMAGES in doom2_art.py)
    emptied = [n for n in names if n in number and ents[number[n]][1].strip() != 'RLART:IMAGES/' + n]
    assert not emptied, f'cast call: no longer their own picture: {emptied}'
    pics = {}
    for n in names:
        if n in number:
            rows, w, h = mkwall.load_picture(mkwall.amiga_path(fx, ents[number[n]][1]))
            rows, _ = mkwall.hand_edit(a.edits, 'sprites', n, rows, w, h)
            pics[n] = np.array([list(r[:w]) for r in rows[:h]], np.uint8)

    # ---- frames
    lumps = g.w.by
    data, frames = [], {}
    for n, px in pics.items():
        h, w = px.shape
        lump = n if n in lumps else next(k for k in lumps if k.startswith(n))
        w2, h2, lo, to = struct.unpack_from('<4h', lumps[lump])
        left = 160 - lo - CROP + (w2 - w) // 2              # screen x (centred like the original)
        bottom = FEET - to + h2 - 1 if h2 != h else FEET - to + h - 1
        x0 = ((BMP_COLS * 8 - w) // 2) & ~7
        assert w <= BMP_COLS * 8 and h <= BMP_ROWS * 8, (n, w, h)
        c0, nc, nr = x0 // 8, (w + 7) // 8, (h + 7) // 8
        bmp = np.zeros((nr * 8, nc * 8), np.uint8)
        bmp[nr * 8 - h:, :w] = px
        empty = [next((r for r in range(nr) if bmp[r * 8:r * 8 + 8, c * 8:c * 8 + 8].any()), nr) for c in range(nc)]
        tiles = sum(nr - e for e in empty)
        assert tiles <= 255, (n, tiles)
        hofs = (x0 + MAP_COL * 8 - left) & 0x3FF
        vofs = ((MAP_BOTTOM + 1) * 8 - 1 - (PIC_TOP + bottom) - 1) & 0x3FF
        frames[n] = dict(left=left, bottom=bottom, tiles=tiles)
        data.append(f'cf{n}\n\tdc.b\t{number[n]},{x0},{c0},{nc},{nr}\n\tdc.w\t{hofs},{vofs}\n'
                    + '\tdc.b\t' + ','.join(map(str, empty)) + '\n')

    def seq(label, items):
        out = f'{label}\n'
        for f, t, s in items:
            if f in pics:
                out += f"\tdc.w\t<cf{f}\n\tdc.b\t{max(1, t - DRAW_TICKS)},{eff[s] if s else 0}\n"
        return out + '\tdc.w\t0\n'

    # ---- names: Doom's small font, 8 pixels a letter at most
    text = sorted({ch for c in CAST for ch in c[0] if ch != ' '})
    glyph = {}
    for ch in text:
        im, lo, to = g.patch(f'STCFN{ord(ch):03d}')
        if im.shape[1] > 8:
            im = np.delete(im, im.shape[1] // 2, 1)[:, :8]
        cell = np.zeros((8, 8, 4), np.uint8)
        y = -to if to < 0 else 0
        cell[y:y + im.shape[0], :im.shape[1]] = im[:8 - y]
        glyph[ch] = (cell, im.shape[1])
    tpx = np.concatenate([c[c[:, :, 3] > 0][:, :3] for c, _ in glyph.values()])
    tcols = [HI.snes(c) for c in HI.kmeans(tpx, 15)]
    fontbase = (0x7400 - 0x7000) // 16
    font = b''
    mons, body = '', ''
    cast = [c for c in CAST if any(f in pics for f in c[5])]
    for i, (name, see, walk, atk, dsnd, die) in enumerate(cast):
        body += seq(f'csW{i}', walk) + seq(f'csA{i}', atk)
        die = [f for f in die if f in pics]
        body += seq(f'csD{i}', [(f, DIE_T, None) for f in die[:-1]] + [(die[-1], LAST_T, None)])
        wd = sum(4 if ch == ' ' else glyph[ch][1] for ch in name)
        x, oam = (256 - wd) // 2, []
        for ch in name:
            if ch != ' ':
                t = fontbase + text.index(ch)
                oam.append(f'\tdc.b\t{x},{PIC_TOP + NAME_Y - 1},{t},{0x30 | 7 << 1 | 1}\n')
            x += 4 if ch == ' ' else glyph[ch][1]
        body += f'csN{i}\n\tdc.b\t{len(oam)}\n' + ''.join(oam)
        mons += f'\tdc.w\t<csW{i},<csA{i},<csD{i},<csN{i}\t; {name}\n\tdc.b\t{eff[see] if see else 0},{eff[dsnd]}\n'
    for ch in text:
        c = glyph[ch][0]
        idx = np.zeros((8, 8), np.uint8)
        m = c[:, :, 3] > 0
        idx[m] = 1 + HI.nearest(c[m][:, :3].astype(np.int64), tcols)
        font += tile4(idx)

    # ---- colours: background 0-95, text 240-255, sprites get the rest
    bg, lab, cmap = background(g)
    base = open(os.path.join(fx, 'HD2', 'REALITY2', 'DATA', 'COLOUR', 'BASERGB.RGB'), 'rb').read()
    words = struct.unpack('<256H', base[:512])
    rgb5 = np.array([(v & 31, v >> 5 & 31, v >> 10 & 31) for v in words], float)
    use = np.zeros(256)
    for px in pics.values():
        use += np.bincount(px.reshape(-1), minlength=256) / px.size
    use[0] = 0
    want = np.flatnonzero(use)
    cg = [snes_word(c) for c in cmap] + [0] * 144 + [0] + [snes_word(c) for c in tcols] + [0] * (15 - len(tcols))
    free = [k * 16 for k in range(1, 6)] + list(range(96, 240)) + list(range(241 + len(tcols), 256))
    uniq = sorted({words[s] for s in want}, key=lambda v: -sum(use[s] for s in want if words[s] == v))
    # merge the least used colours into their neighbours until the rest fits
    c5 = {v: np.array((v & 31, v >> 5 & 31, v >> 10 & 31), float) for v in uniq}
    keep = list(uniq)
    wt = {v: sum(use[s] for s in want if words[s] == v) for v in uniq}
    while len(keep) > len(free):
        P = np.array([c5[v] for v in keep])
        d = ((P[:, None] - P[None]) ** 2).sum(-1) + np.eye(len(keep)) * 1e9
        cost = d.min(1) * np.array([wt[v] for v in keep])
        k = int(cost.argmin())
        wt[keep[int(d[k].argmin())]] += wt[keep[k]]
        del keep[k]
    for slot, v in zip(free, keep):
        cg[slot] = v
    pal5 = np.array([(v & 31, v >> 5 & 31, v >> 10 & 31) for v in cg], float)
    lut = [0] * 256
    for s in range(1, 256):
        d = ((pal5[1:] - rgb5[s]) ** 2).sum(1)
        lut[s] = 1 + int(d.argmin())
    print(f'cast call: {len(cast)} characters, {len(pics)} frames (largest {max(f["tiles"] for f in frames.values())} '
          f'tiles), {len(uniq)} sprite colours in {len(free)} slots')

    art = os.path.join(fx, 'HD2', 'REALITY2', 'DATA', 'ART')
    blob = b''.join(tile4(t) for t in bg)
    blob += bytes((0x7400 - 0x4000) * 2 - len(blob)) + font                  # tile 800 up: blank
    bgmap = b''.join(struct.pack('<H', (r * 32 + c) | int(lab[r * 32 + c]) << 10) if r < 25 else struct.pack('<H', 800)
                     for r in range(32) for c in range(32))
    os.makedirs(art, exist_ok=True)
    for n, d in (('CastBG.def.0', blob[:16384]), ('CastBG.def.1', blob[16384:]), ('CastMap', bgmap)):
        open(os.path.join(art, n), 'wb').write(d)

    def words_asm(v):
        return ''.join('\tdc.w\t' + ','.join(f'${x:04x}' for x in v[i:i + 8]) + '\n' for i in range(0, len(v), 8))
    out = ('; Doom II cast call (generated by tools/doom2/doom2_cast.py)\nCastRGB\n' + words_asm(cg) + 'CastLUT\n'
           + ''.join('\tdc.b\t' + ','.join(map(str, lut[i:i + 16])) + '\n' for i in range(0, 256, 16))
           + 'CastMons\t\t; walk, attack, die, name, sight/death sound\n' + mons + '\tdc.w\t0\n' + body + ''.join(data))
    p = os.path.join(fx, 'HD', 'source', 'castdata.i')
    open(p, 'w', newline='\n').write(out)
    os.utime(os.path.join(fx, 'HD', 'source', 'score.a'))

    if a.preview:
        full = np.array([[(v & 31) * 8, (v >> 5 & 31) * 8, (v >> 10 & 31) * 8] for v in cg], np.uint8)
        shots = []
        for name, *_r in cast:
            scr = np.zeros((224, 256), np.uint8)
            tl = (bg + (lab[:, None] * 16)).reshape(25, 32, 8, 8).swapaxes(1, 2).reshape(200, 256)
            scr[PIC_TOP:PIC_TOP + 200] = tl
            f = next(x for x in [q[0] for q in _r[1]] if x in pics)
            px, fr = pics[f], frames[f]
            y0 = PIC_TOP + fr['bottom'] - px.shape[0] + 1
            sub = scr[y0:y0 + px.shape[0], fr['left']:fr['left'] + px.shape[1]]
            m = px > 0
            sub[m] = np.array(lut, np.uint8)[px[m]]
            shots.append(Image.fromarray(full[scr]))
        s = Image.new('RGB', (256 * 6, 224 * 3))
        for i, im in enumerate(shots):
            s.paste(im, ((i % 6) * 256, (i // 6) * 224))
        s.save(a.preview)


if __name__ == '__main__':
    main()
