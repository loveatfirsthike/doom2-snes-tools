"""Doom II music.

Runs tools/heretic/heretic_mus_to_snes.py (MUS -> Sculptured BMUS, Doom SNES instruments) with Doom II's
songs in the engine's slots: title (module 2), intermission (3), then each level slot of this cartridge
(doom2_monsters.MAP_ORDER, env D2_EPISODE) its map's Doom II song (4..). The other song slots (disabled
levels; the logo screen plays the E1M2 slot) point at those map songs. Songs whose music is the same as an
earlier one (Doom II repeats several) are built once when both are on the cartridge.

Organ: General MIDI organs (programs 16-23) get their own instrument (BSN 99, wave 61, both unused by the
Doom bank) instead of the square lead: a synthesized drawbar organ cycle in the square lead's layout (same
length, loop and tune word, so the pitch is unchanged). Organs are a quieter background pad that yields
voices (PAD_BSN): MAP01's organ chords are 3 sustained notes against 7 music voices.
Afterwards: doom2_sfx.py --install (rewrites the streamed effects), then the build job (xc MUSIC_O, smake)
after touching musicdrv.a, MUSICDAT.A and rlsound.a.

usage: py -I tools/doom2/doom2_music.py "Doom II/DOOM2.WAD" --out build/doom2/music [--install doom2-fx]
"""
import os
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'heretic'))
import heretic_mus_to_snes as M  # noqa: E402

import snes_music as sm  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doom2_cast as cast  # noqa: E402
import doom2_monsters as dm  # noqa: E402

# Doom II's song per map
SONG = {1: 'D_RUNNIN', 2: 'D_STALKS', 3: 'D_COUNTD', 4: 'D_BETWEE', 5: 'D_DOOM', 6: 'D_THE_DA', 7: 'D_SHAWN',
        8: 'D_DDTBLU', 9: 'D_IN_CIT', 10: 'D_DEAD', 11: 'D_STLKS2', 12: 'D_THEDA2', 13: 'D_DOOM2',
        14: 'D_DDTBL2', 15: 'D_RUNNI2', 16: 'D_DEAD2', 17: 'D_STLKS3', 18: 'D_ROMERO', 19: 'D_SHAWN2',
        20: 'D_MESSAG', 21: 'D_COUNT2', 22: 'D_DDTBL3', 23: 'D_AMPIE', 24: 'D_THEDA3', 25: 'D_ADRIAN',
        26: 'D_MESSG2', 27: 'D_ROMER2', 28: 'D_TENSE', 29: 'D_SHAWN3', 30: 'D_OPENIN'}
# this cartridge's levels in slot order (doom2_monsters.MAP_ORDER; split parts repeat their map's song)
MAPS = [SONG[m] for m in dm.MAP_ORDER]
# a song whose MUS data equals an earlier one (Doom II reuses several: D_STLKS2 = D_STALKS ...) is built
# once; the other slots alias it


def _same():
    import struct
    d = open(dm.WAD, 'rb').read()
    n, off = struct.unpack_from('<II', d, 4)
    data = {}
    for i in range(n):
        o, s, nm = struct.unpack_from('<II8s', d, off + 16 * i)
        nm = nm.rstrip(b'\0').decode('ascii', 'replace')
        if nm.startswith('D_'):
            data.setdefault(nm, d[o:o + s])
    out = {}
    for i, a in enumerate(MAPS):
        for b in MAPS[:i]:
            if a != b and data.get(a) == data.get(b):
                out.setdefault(a, b)
    return out


SAME = _same()
_built = {}                         # song actually converted -> first slot index
for _i, _lump in enumerate(MAPS):
    _key = SAME.get(_lump, _lump)
    _built.setdefault(_key, _i)
M.SLOTS = [('D_DM2TTL', 2, 0), ('D_DM2INT', 3, 1)] + [(MAPS[i], 4 + i, 2 + i) for i in sorted(_built.values())]
# the story screens' song, and the cast call's: the last two slots (no cartridge has 16 levels)
EXTRA = [('D_READ_M', cast.READ_MODULE, cast.READ_SONG)] + \
        ([('D_EVIL', cast.CAST_MODULE, cast.CAST_SONG)] if dm.ICON else [])
assert 4 + len(MAPS) <= min(m for _, m, _ in EXTRA)
M.SLOTS += EXTRA
_canon = {i: MAPS[_built[SAME.get(l, l)]] for i, l in enumerate(MAPS)}
M.ALIAS = {m: _canon[(m - 4) % len(MAPS)] for m in range(4, 21)
           if m not in {x for _, x, _ in EXTRA} and (m >= 4 + len(MAPS) or (m - 4) not in _built.values())}   # spare slots and repeats

ORGAN_BSN, ORGAN_WAVE, SQUARE_BSN = 99, 61, 79
ORGAN_HARMONICS = {1: 1.0, 2: 0.7, 3: 0.3, 4: 0.15, 6: 0.04}   # 16' (an octave below), 8', 5 1/3', 4', 2 2/3': little on top, or it whistles
ORGAN_LEVEL = 20.0          # Doom level (EVol*vel/256); the square lead's is ~30, the string pad's ~15


def organ_wave(square):
    """square: (3-byte header + BRR, loop offset) of the square lead: 1 silent block, 2 attack blocks, then a
    2-block loop holding one 32-sample cycle. The organ has a 4-block loop holding one 64-sample cycle, so its
    second harmonic is the note itself and the header's pitch stays right."""
    raw, loop = square
    assert len(raw) == 3 + 5 * 9 and loop == 27, (len(raw), loop)
    x = np.arange(64) * 2 * np.pi / 64
    cyc = sum(a * np.sin(h * x + h * h * .7) for h, a in ORGAN_HARMONICS.items())
    cyc = cyc / np.abs(cyc).max() * 12000
    pcm = [0] * 16 + [int(round(v)) for v in np.concatenate([cyc[32:], cyc])]
    brr = sm.brr_encode(pcm, loop_block=3)
    return raw[:3] + brr, loop


_init = M.Donors.__init__


def donors_init(self, blob):
    _init(self, blob)
    # BSN 99 is free; wave 61 belongs to a Doom instrument outside the converter's bank (never in a module)
    assert ORGAN_BSN not in self.bsn and all(self.bsn[b][2] != ORGAN_WAVE for b in M.BANK if b in self.bsn)
    st = bytearray(self.bsn[SQUARE_BSN])
    st[2] = ORGAN_WAVE
    self.bsn[ORGAN_BSN] = bytes(st)
    self.wave[ORGAN_WAVE] = organ_wave(self.wave[self.bsn[SQUARE_BSN][2]])
    self.level[ORGAN_BSN] = [ORGAN_LEVEL]


M.Donors.__init__ = donors_init
M.BANK[ORGAN_BSN] = ('drawbar organ (synthesized)', ORGAN_WAVE)
for prog in range(16, 24):
    M.GM_OVERRIDE[prog] = ORGAN_BSN
M.PAD_BSN.add(ORGAN_BSN)

# Songs too big for APU RAM even with minimal instruments are cut short (the user agreed songs can be
# shortened into loops): the first fraction of the song, at a whole second, then it loops.
CUTS = (0.85, 0.7, 0.6, 0.5, 0.4)
MAX_SUBST = 2                     # melodic instruments swapped (drum swaps don't count)
DRUMS = {41, 42, 43, 46, 47, 49, 50}
_cut = {'frac': None}
_notes = M.notes_from_mus


def notes_cut(m):
    notes, end = _notes(m)
    if _cut['frac'] is None:
        return notes, end
    cut = max(140, int(end * _cut['frac']) // 140 * 140)      # MUS ticks (140/s)
    out = [dict(n, t1=min(n['t1'], cut)) for n in notes if n['t0'] < cut]
    return out, cut


# What fit_cut's search found, so a build doesn't repeat it: CRC of the MUS lump -> (fraction kept or None,
# instruments swapped, tempo, lower-rate waves). Any other song is searched. After changing the bank or the
# allocation, empty this table and fill it again from mod['frac'], ['substituted'], ['tempo'], ['shrink'].
FIT_PICKS = {
    4031118313: (None, {}, 0, False),                                            # D_ADRIAN
    1912305463: (None, {}, 0, False),                                            # D_AMPIE
    1724221106: (None, {}, 0, False),                                            # D_BETWEE
    1506199107: (None, {}, 0, False),                                            # D_COUNT2
    1790365518: (0.5, {41: 47, 49: 47, 50: 47, 45: 61, 44: 79}, 0, True),        # D_DDTBL2
    1654022383: (0.5, {41: 47, 49: 47, 50: 47, 45: 61, 44: 79}, 0, True),        # D_DDTBLU
    2493633801: (None, {}, 0, True),                                             # D_DEAD
    3965847832: (None, {}, 0, True),                                             # D_DM2INT
    1001528122: (None, {}, 0, False),                                            # D_DM2TTL
    708387715: (None, {43: 42}, 192, True),                                      # D_DOOM
    1892727343: (None, {}, 0, False),                                            # D_EVIL
    4078770980: (None, {}, 0, False),                                            # D_IN_CIT
    466671311: (None, {}, 160, True),                                            # D_MESSAG
    1347723990: (None, {}, 0, False),                                            # D_OPENIN
    4251702733: (0.85, {67: 61, 41: 47, 44: 79}, 0, True),                       # D_READ_M
    1316964284: (None, {}, 0, False),                                            # D_ROMER2
    3632054032: (None, {}, 0, False),                                            # D_RUNNI2
    1522228301: (None, {}, 160, True),                                           # D_SHAWN
    1308255945: (None, {}, 0, False),                                            # D_STALKS
    1042381665: (None, {}, 192, True),                                           # D_TENSE
    2079644863: (None, {50: 47, 43: 42, 60: 79, 59: 61}, 192, True),             # D_THEDA2
}
_pick = {}
_compress, _seen = M.compress, {}


def compress_once(melodies):
    """The tries with full and with lower-rate waves have the same notes: compress them once."""
    key = tuple(bytes(m) for m in melodies)
    if key not in _seen:
        _seen.clear()
        _seen[key] = _compress(melodies)
    return _seen[key]


M.compress = compress_once
_fit = M.fit


def fit_cut(name, mdata, song_no, voices, donors):
    """Whole song if it fits with at most MAX_SUBST instruments swapped; else the longest cut that does."""
    best, pick = None, _pick.get('now')
    try:
        if pick:                            # the settings an earlier search ended with
            _cut['frac'], drop, tempo, shrink = pick
            mod = M.build_module(name, mdata, song_no, voices, donors, drop, tempo)
            mod['shrink'] = shrink
            mod['layout'], mod['substituted'], mod['frac'] = M.layout(mod, donors), dict(drop), pick[0]
            if mod['layout']['ok']:
                if pick[0]:
                    print(f'{name}: looped after the first {int(pick[0] * 100)}%')
                return mod
        for f in (None,) + CUTS:
            _cut['frac'] = f
            try:
                mod = _fit(name, mdata, song_no, voices, donors)
            except SystemExit:
                continue
            mod['frac'] = f
            n = len(set(mod['substituted']) - DRUMS)
            if best is None or n < best[2]:
                best = (f, mod, n)
            if n <= MAX_SUBST:
                break
        if best is None:
            raise SystemExit(f'{name}: does not fit even cut to {int(CUTS[-1] * 100)}%')
        if best[0]:
            print(f'{name}: looped after the first {int(best[0] * 100)}%')
        return best[1]
    finally:
        _cut['frac'] = None


M.notes_from_mus = notes_cut
M.fit = fit_cut

def song_job(job):
    """The slow part of one song, in its own process."""
    name, _, song_no, voices = job
    donors = M.Donors(sm.Blob.load('DOOM-FX-master/DOOM-FX-master_community_fork/HD2/REALITY2/DATA/MUSIC'))
    lump = M.mus.read_wad(sys.argv[1])[name]
    _pick['now'] = FIT_PICKS.get(zlib.crc32(lump))
    return name, M.fit(name, M.mus.parse(lump), song_no, voices, donors)


if __name__ == '__main__':
    import concurrent.futures
    if '--out' not in sys.argv:
        sys.argv += ['--out', 'build/doom2/music']
    with concurrent.futures.ProcessPoolExecutor(max(1, min(len(M.SLOTS), (os.cpu_count() or 2) - 2))) as ex:
        _mods = dict(ex.map(song_job, [(n, m, i, 7) for n, m, i in M.SLOTS]))
    M.fit = lambda name, mdata, song_no, voices, donors: _mods[name]
    M.main()
