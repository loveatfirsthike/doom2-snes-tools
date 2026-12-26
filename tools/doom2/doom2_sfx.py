"""Doom II sound effects, via heretic_sfx.py.

The shotgun keeps Doom's own blast. The Super Shotgun (chainsaw slot) fires the chainsaw's 'sawful' effect,
which becomes a new streamed sample (spare wave 4): DSDSHTGN. heretic_sfx also turns the itemup chime
into a sample; here that sample is Doom II's own DSITEMUP.

Monster calls and the plasma shot (doom2_monsters.CALLS): each is one more streamed sample on an unused wave, instrument and effect
number. They are read from the ROM into the 4 stream buffers while the game runs, so they take cartridge space
but no sound RAM. The room comes from Doom's never played idle grunt (wave 11, replaced by the Arch-vile) and
Demon death (wave 30, replaced by the plasma shot), from packing the songs better (rlpack.py; they unpack to the same bytes).

usage: py -I tools/doom2/doom2_sfx.py "Doom II/DOOM2.WAD" --install doom2-fx
then the Amiga job tools/doom2/jobs/doom2_sfx.job (xc MUSIC_O, touch, smake rl).
"""
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'heretic'), HERE]
import heretic_sfx as hs  # noqa: E402
import doom2_monsters as dm  # noqa: E402
import rlpack  # noqa: E402

sm, hm = hs.sm, hs.hm
SAWFUL_EFF = 24                      # doommus.asm sawful_eff: the Super Shotgun's fire sound
GRUNT_WAVE = 11                      # bgact: Doom's idle grunt, never played by this engine
REUSED = (GRUNT_WAVE, 30)            # ... and sgtdth, the Demon's death: their waves are replaced in place
SHOT_WAVE = 32                       # shotgn: the plasma shot gets the shotgun's loudness
IDLE_WAVE = 9                        # sawidl: the chainsaw's idle sound, resident; removed (the BFG is streamed)
LOUD_WAVE = 14                       # brssit: the calls get the Baron's loudness
SPARE_EFFECTS = (2, 7, 10, 22, 67, 93)     # never played either: their records hold the new instruments
NOTE, PRIORITY = 300, 160
TAIL_DB = -30                        # a call ends where it stays this far below its peak
# long and low: lump -> (seconds kept, fade at the end, lowest rate). DSBOSPN lasts 3.9 s, the end ever quieter;
# 95 % of it lies below 1500 Hz
LONG = {'DSBOSPN': (2.0, 0.4, 2900)}

calls = {c['lump']: c for c in dm.CALLS}
hs.WAVES = {c['wave']: c['lump'] for c in dm.CALLS if c['wave'] in REUSED}     # Doom's other waves stay
hs.STREAMED = hs.STREAMED + [((SAWFUL_EFF,), 4, 'DSDSHTGN')] + [
    ((c['effect'],), c['wave'], c['lump']) for c in dm.CALLS if c['wave'] not in REUSED]
_read, _dmx, _fit, _image = hs.read_wad, hs.dmx, hs.fit_sound, sm.Blob.apu_image
lump_of, playing, MIN_HZ = {}, [None], hs.MIN_HZ


def read_wad(path):
    w = _read(path)
    w['ITEMUP'] = w['DSITEMUP']
    lump_of.update({id(w[n]): n for n in calls})
    return w


def dmx(lump):
    playing[0] = lump_of.get(id(lump))
    return _dmx(lump)


def fit_sound(pcm, src_hz, max_blocks, ref_rms):
    c = calls.get(playing[0])
    if c:
        max_blocks = min(max_blocks, (c['size'] - 3) // 9)
        ref_rms = loud[c['monster'] is None]                 # the player's weapons: the shotgun's loudness
        n = src_hz // 50                                     # 20 ms steps
        env = np.array([np.abs(pcm[i:i + n]).max() for i in range(0, len(pcm), n)])
        end = (np.nonzero(env > env.max() * 10 ** (TAIL_DB / 20))[0][-1] + 1) * n
        pcm = pcm[:end].copy()
        secs, fade, hs.MIN_HZ = LONG.get(playing[0], (99, 0.05, MIN_HZ))
        pcm = pcm[:int(secs * src_hz)]
        f = min(len(pcm), int(src_hz * fade))
        pcm[-f:] *= np.linspace(1, 0, f)
    try:
        return _fit(pcm, src_hz, max_blocks, ref_rms)
    finally:
        hs.MIN_HZ = MIN_HZ


loud = [None, None]                  # calls, plasma shot


def apu_image(blob, module):
    """Doom's effect tables (the first image heretic_sfx asks for), with records for the calls."""
    ram, mask = _image(blob, module)
    if loud[0] is None:
        st = end = sm.w16(ram, sm.SOURCEDIR + 4 * IDLE_WAVE)
        while not ram[end] & 1:
            end += 9
        ram[st - 3:end + 9] = bytes(end + 12 - st)            # silence packs to nothing
        for k, w in enumerate((LOUD_WAVE, SHOT_WAVE)):
            loud[k] = hs.wave_rms(blob.chunk(blob.groups(w + 11)[0][1][0])[3:])
        bfx = sm.w16(ram, sm.ARRAYBASE + sm.ARRAYS['bfx'])
        bsn = sm.w16(ram, sm.ARRAYBASE + sm.ARRAYS['bsn'])
        used = {ram[sm.w16(ram, bfx + 2 * e) + 1] for e in range(106) if e not in SPARE_EFFECTS}
        spare = [sm.w16(ram, bfx + 2 * e) for e in SPARE_EFFECTS] + [st, st + 6]        # st: the dead sample's place
        for e in SPARE_EFFECTS + (54, 80):                   # (54, 80: the grunt's distance variants)
            # an unused effect takes the grunt's record, but 7 (itemup3) shares itemup's: heretic_sfx writes the
            # pickup sound's pitch there (it used to land in the grunt's record: the grunt played too fast)
            struct.pack_into('<H', ram, bfx + 2 * e,
                             sm.w16(ram, bfx + 2 * (hs.ITEMUP_EFFECTS[0] if e in hs.ITEMUP_EFFECTS else 0))
                             ) if e in SPARE_EFFECTS else None
        for e in (54, 80):
            ram[sm.w16(ram, bfx + 2 * e) + 1] = 0            # off the grunt's wave until a call takes them
        for c in dm.CALLS:
            if c['wave'] == GRUNT_WAVE:
                q = sm.w16(ram, bsn + 2 * c['bsn'])
                ram[q:q + 2] = b'\x00\x7f'                    # full volume, no envelope
            if c['wave'] in REUSED:
                continue
            assert c['bsn'] not in used and spare, c
            struct.pack_into('<H', ram, bsn + 2 * c['bsn'], spare.pop(0))
            struct.pack_into('<BBBHhBB', ram, sm.w16(ram, bfx + 2 * c['effect']), 1, c['bsn'], 127, 60, NOTE,
                             PRIORITY, 0xFF)
    return ram, mask


def repack(base, modules, aliases):
    """hm.repack with the songs packed by rlpack.py."""
    seen = []
    greedy = sm.pack_rl
    sm.pack_rl = lambda raw: seen.append(raw) or greedy(raw)
    try:
        hm_repack(base, modules, aliases)
        best = rlpack.pack_all(seen)
        sm.pack_rl = best.__getitem__
        return hm_repack(base, modules, aliases)
    finally:
        sm.pack_rl = greedy


def check(out):
    """Every streamed sound must play through an instrument that uses its own wave."""
    O, ram = open(os.path.join(out, 'MUSIC_O'), 'rb').read(), _image(sm.Blob.load(out), 0)[0]
    bfx, bsn = (sm.w16(ram, sm.ARRAYBASE + sm.ARRAYS[k]) for k in ('bfx', 'bsn'))
    for e in range(len(O) // 6):
        p = sm.w16(ram, bfx + 2 * e)
        waves = {ram[sm.w16(ram, bsn + 2 * ram[p + 1 + 8 * k]) + 2] for k in range(ram[p])}
        assert not O[6 * e] or waves == {O[6 * e]} or e in SPARE_EFFECTS, \
            f'effect {e} streams wave {O[6 * e]} but its instrument plays {waves}'
    # ... and all of Doom's other effects must be as they were
    ram0 = _image(sm.Blob.load(hs.FORK_MUSIC), 0)[0]
    ours = {c['effect'] for c in dm.CALLS} | {SAWFUL_EFF, 54, 80} | set(SPARE_EFFECTS) | set(hs.ITEMUP_EFFECTS)
    new = {c['wave'] for c in dm.CALLS if c['wave'] in REUSED}
    for e in range(106):
        p, p0 = (sm.w16(r, bfx + 2 * e) for r in (ram, ram0))
        q0 = sm.w16(ram0, bsn + 2 * ram0[p0 + 1])
        if e not in ours and ram0[q0 + 2] not in new and ram0[q0 + 2] != IDLE_WAVE:
            n = 1 + 8 * ram0[p0]
            assert ram[p:p + n] == ram0[p0:p0 + n], f'effect {e} changed: {ram0[p0:p0 + n].hex()} -> {ram[p:p + n].hex()}'


hm_repack = hm.repack
hs.read_wad, hs.dmx, hs.fit_sound, sm.Blob.apu_image, hm.repack = read_wad, dmx, fit_sound, apu_image, repack
if __name__ == '__main__':
    if '--out' not in sys.argv:
        sys.argv += ['--out', f'build/doom2/sfx_e{dm.EPISODE}']
    hs.main()
    check(sys.argv[sys.argv.index('--out') + 1])
