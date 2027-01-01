"""Doom II: the Heretic CHEATS menu, with Doom's own menu look.

  Pause menu   Restart Level / New Game / Music / Sounds / Cheats
  Cheats       God mode: O (toggle, kept with the saved settings), Health, Give weapons (all 8 + full
               ammo), Level select (one column: "08 TRICKS AND TRAPS"; starts the map as a new game)

  Art: the fork's big red menu font, glyphs cut out of its MainMenu/SkillMenu/EpisodeMenu IFFs (letters
  touch through their dark outline; they split on columns without the bright face colour), and Doom's
  STCFN HUD font (nearest menu reds) for the level list. MainMenu grows to 14 tile rows; its On/Off
  cells move from tile rows 9-10 to 12-13 (heretic_cheats_asm moves the reads to match).
  Code: heretic_cheats_asm.patch (God mode in _RLDamagePlayer, menus), then Doom II fixes below.

usage: py -I tools/doom2/doom2_cheats.py --fx doom2-fx [--patch-asm] [--preview build/doom2/cheats.png]
then tools/doom2/jobs/doom2_cheats.job (menu art + relink).
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'heretic'))
sys.path.insert(0, HERE)
from heretic_art import Wad                     # noqa: E402
from heretic_hud import lump_rgba, lum, read_iff_rgb   # noqa: E402
import heretic_menus as hm                      # noqa: E402
import doom2_monsters as dm                     # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
FORK = os.path.join(ROOT, 'DOOM-FX-master', 'DOOM-FX-master_community_fork')
FART = os.path.join(FORK, 'HD2', 'REALITY2', 'ART')
WAD = os.path.join(ROOT, 'Doom II', 'DOOM2.WAD')
FACE = 39                   # the font's bright face colour (menu CMAP)
# (IFF, band top, band bottom, text): lines whose face segments match their letters one to one
SOURCES = [('SkillMenu', 0, 12, 'Choose Skill Level:'), ('MainMenu', 20, 32, 'New Game'),
           ('MainMenu', 39, 51, 'Music: O'), ('SkillMenu', 18, 30, "I'm too young to die"),
           ('SkillMenu', 48, 60, 'Hurt me plenty'), ('SkillMenu', 63, 75, 'Ultra-Violence'),
           ('EpisodeMenu', 4, 16, 'Which Episode?'), ('EpisodeMenu', 26, 38, 'Knee-Deep in the Dead'),
           ('EpisodeMenu', 60, 72, 'Inferno')]
MAIN_CHEATS = (74, 61, 'Cheats')                  # main menu item 5 (cursor (128<<8)+64)
CHEAT_MENU = [(0, None, 'Cheats'), (24, 40, 'God mode: O'), (39, 40, 'Health'), (54, 40, 'Give weapons'),
              (69, 40, 'Give keys'), (84, 40, 'Level select')]   # tops/x; patch_asm moves the cursors (top + 54)
TOGGLE_OLD, TOGGLE_NEW = 72, 96                   # On/Off cells: tile rows 9-10 -> 12-13
LEVEL = dict(x=24, y0=6, pitch=10)                # level list: one column, 14 tile rows (closer together from 12 levels)
NAMES = {1: 'ENTRYWAY', 2: 'UNDERHALLS', 3: 'THE GANTLET', 4: 'THE FOCUS', 5: 'THE WASTE TUNNELS',
         6: 'THE CRUSHER', 7: 'DEAD SIMPLE', 8: 'TRICKS AND TRAPS', 9: 'THE PIT', 10: 'REFUELING BASE',
         11: "'O' OF DESTRUCTION!", 12: 'THE FACTORY', 13: 'DOWNTOWN', 14: 'THE INMOST DENS',
         15: 'INDUSTRIAL ZONE', 16: 'SUBURBS', 17: 'TENEMENTS', 18: 'THE COURTYARD', 19: 'THE CITADEL',
         20: 'GOTCHA!', 21: 'NIRVANA', 22: 'THE CATACOMBS', 23: 'BARRELS O\' FUN', 24: 'THE CHASM',
         25: 'BLOODFALLS', 26: 'THE ABANDONED MINES', 27: 'MONSTER CONDO', 28: 'THE SPIRIT WORLD',
         29: 'THE LIVING END', 30: 'ICON OF SIN', 31: 'WOLFENSTEIN', 32: 'GROSSE'}


def level_names():
    """One entry per slot; the parts of a split map (doom2_psx MAPnnA/B/C) get ' 1'/' 2'/' 3'."""
    out = []
    for n, m in zip(dm.MAP_NAMES, dm.MAP_ORDER):
        part = f' {"ABC".index(n[5]) + 1}' if len(n) > 5 else ''
        out.append(f'{m:02d} {NAMES.get(m, f"MAP{m:02d}")}{part}')
    return out


# touched up by hand, where a letter was cut out with a bit of its neighbour: row, column, colour (0 = clear)
TOUCH_UPS = {
    'E': '3,12,0 4,12,0 5,12,0 6,12,0 7,12,0',
    'F': '3,12,0 4,12,0',
    'S': '2,12,0 3,12,0 4,12,0 11,12,0',
    'a': '1,0,0 2,0,0 3,0,0 5,0,0 6,0,0 7,0,0',
    'f': '6,6,0 9,6,0',
    'k': '5,9,0 6,9,0 7,9,0 8,9,0',
    'o': '2,0,0 3,0,0 4,0,0 9,0,0 10,0,0 11,0,0',
    'p': '2,11,0 8,11,0 9,11,0',
    's': '4,9,0 5,9,0 6,9,0 8,0,0',
    't': '6,9,0 7,9,0 8,9,0',
    'y': '6,10,0 7,10,0 8,10,0',
    "'": '4,3,0 5,3,0 6,3,0 7,3,0 8,3,0 9,3,0 10,3,0 11,3,0',
}


class BigFont:
    """Glyphs (menu CMAP indices, 12 rows, 0 = clear) cut from the fork's menu art."""

    def __init__(self):
        self.g, gaps = {}, []
        for name, a, b, text in SOURCES:
            _, idx, _ = read_iff_rgb(os.path.join(FART, name))
            band = idx[a:b]
            cols = (band == FACE).any(0)
            segs, x = [], 0
            while x < len(cols):
                if cols[x]:
                    s = x
                    while x < len(cols) and cols[x]:
                        x += 1
                    segs.append((s, x))
                else:
                    x += 1
            chars = [c for c in text if c != ' ']
            assert len(segs) == len(chars), (name, text, len(segs))
            for i, (c, (s, e)) in enumerate(zip(chars, segs)):
                lo = max(0, s - 1 if i == 0 else (segs[i - 1][1] + s) // 2)
                hi = e + 1 if i == len(segs) - 1 else (e + segs[i + 1][0] + 1) // 2
                g = band[:, lo:hi].copy()
                if i:
                    gaps.append(s - segs[i - 1][1])
                self.g.setdefault(c, (g, s - lo, e - s))
            # space: gap between words
            words = text.split(' ')
            k = 0
            for w in words[:-1]:
                k += len(w)
                gaps_sp = segs[k][0] - segs[k - 1][1]
                self.space = gaps_sp
        self.gap = int(np.median(gaps))
        g, left, wide = self.g['E']                             # there is no F: an E without its lowest bar
        g = g.copy()
        g[5:, 10:] = 0
        g[7:, 7:] = 0
        g[7:11, :7] = self.g['L'][0][3:7, :7]
        g[11] = 0
        g[11, 4:6] = 42
        self.g['F'] = g, left, wide
        for c, px in TOUCH_UPS.items():
            g, left, wide = self.g[c]
            g = g.copy()
            for p in px.split():
                y, x, v = map(int, p.split(','))
                g[y, x] = v
            self.g[c] = g, left, wide

    def width(self, text):
        w = 0
        for c in text:
            w += self.space if c == ' ' else self.g[c][2] + self.gap
        return w - self.gap

    def draw(self, canvas, x, y, text):
        """canvas: index array; x = left of the first face column; y = band top."""
        for c in text:
            if c == ' ':
                x += self.space - self.gap
                continue
            g, off, fw = self.g[c]
            h, w = g.shape
            sub = canvas[y:y + h, x - off:x - off + w]
            m = g[:sub.shape[0], :sub.shape[1]] != 0
            sub[m] = g[:sub.shape[0], :sub.shape[1]][m]
            x += fw + self.gap
        return x


def small_font(cmap, used):
    """STCFN glyphs as menu CMAP indices (re-lit on the font's reds)."""
    w = Wad(WAD)
    pal = [tuple(w.by['PLAYPAL'][i * 3:i * 3 + 3]) for i in range(256)]
    reds = sorted(used, key=lambda i: lum(np.array([cmap[i]], float))[0])
    ramp = np.array([cmap[i] for i in reds], float)
    g = {}
    for c in range(33, 96):
        n = f'STCFN{c:03d}'
        if n in w.by:
            a = lump_rgba(w, n, pal)[0].astype(float)
            idx = np.zeros(a.shape[:2], int)
            m = a[..., 3] > 0
            idx[m] = np.array(reds)[hm.nearest(a[..., :3][m], ramp)]
            g[chr(c)] = idx
    return g


def draw_small(canvas, g, x, y, text):
    for c in text.upper():
        if c not in g:
            x += 4
            continue
        a = g[c]
        sub = canvas[y:y + a.shape[0], x:x + a.shape[1]]
        m = a[:sub.shape[0], :sub.shape[1]] != 0
        sub[m] = a[:sub.shape[0], :sub.shape[1]][m]
        x += a.shape[1]
    return x


def build_art(fx, preview=None):
    art = os.path.join(fx, 'HD2', 'REALITY2', 'ART')
    f = BigFont()
    im, idx, _ = read_iff_rgb(os.path.join(FART, 'MainMenu'))
    cmap = list(im.cmap)
    H = 14 * 8
    patch = {'toggle': {'MUSIC: O': 16, 'SOUNDS: O': 18}, 'shift': {}}
    # MainMenu: + Cheats, On/Off cells to tile rows 12-13
    mm = np.zeros((H, idx.shape[1]), int)
    mm[:TOGGLE_OLD] = idx[:TOGGLE_OLD]
    mm[TOGGLE_NEW:TOGGLE_NEW + 16, :32] = idx[TOGGLE_OLD:TOGGLE_OLD + 16, :32]
    y, x, text = MAIN_CHEATS
    f.draw(mm, x, y - 1, text)              # band tops sit 1 px above the line top (Music: 39/40)
    # CheatMenu
    cm = np.zeros_like(mm)
    cm[TOGGLE_NEW:TOGGLE_NEW + 16, :32] = mm[TOGGLE_NEW:TOGGLE_NEW + 16, :32]
    # the On/Off cell starts right after the "O" (as Music/Sounds): shift the items so the O's ink ends on
    # a tile boundary; heretic_cheats_asm's cursor x (43) moves with them (patch_asm)
    god = next(t for _, _, t in CHEAT_MENU if t.endswith(': O'))
    tmp = np.zeros_like(mm)
    f.draw(tmp, 40, 0, god)
    ink = int(np.where((tmp != 0).any(0))[0].max()) + 1
    shift = -(ink % 8) if ink % 8 <= 4 else 8 - ink % 8
    patch['cheat_dx'] = shift
    for y, x, text in CHEAT_MENU:
        if x is None:
            x = (216 - f.width(text)) // 2
        else:
            x += shift
        f.draw(cm, x, y - 1 if y else 0, text)
        if text == god:
            patch['toggle']['GOD MODE: O'] = (ink + shift) // 8
    # LevelMenu
    used = {int(v) for g, _, _ in f.g.values() for v in np.unique(g) if v}
    sg = small_font(cmap, used)
    lv = np.zeros_like(mm)
    names = level_names()
    pos = []
    # one full-width column: two columns run past the right edge of the 3D window (216 pixels)
    pitch = min(LEVEL['pitch'], (H - 8) // max(1, len(names) - 1))
    y0 = min(LEVEL['y0'], (H - 8 - pitch * (len(names) - 1)) // 2)
    for i, n in enumerate(names):
        p = (LEVEL['x'], y0 + i * pitch)
        assert draw_small(lv, sg, p[0], p[1], n) <= 216, n
        pos.append(p)
    assert pos[-1][1] + 8 <= H, 'level list taller than the menu'
    patch['level_pos'] = pos
    for name, px in (('MainMenu', mm), ('CheatMenu', cm), ('LevelMenu', lv)):
        hm.write_iff(os.path.join(art, name), im, px, cmap)
    tiles = {lv[r:r + 8, c:c + 8].tobytes() for r in range(0, H, 8) for c in range(0, lv.shape[1], 8)}
    assert len(tiles) <= 250, 'LevelMenu: too many tiles'
    if preview:
        rgb = [np.array([cmap[v] for v in a.reshape(-1)], np.uint8).reshape(a.shape + (3,))[:, :256]
               for a in (mm, cm, lv)]
        sheet = np.zeros((H * 3 + 8, 256, 3), np.uint8) + 40
        for i, a in enumerate(rgb):
            sheet[i * (H + 4):i * (H + 4) + H] = a
        Image.fromarray(sheet).resize((512, sheet.shape[0] * 2), Image.NEAREST).save(preview)
    return patch, names


def make_scripts(fx):
    d = os.path.join(fx, 'HD3', 'REALITY', 'make', 'art')
    for name in ('MainMenu', 'CheatMenu', 'LevelMenu'):
        txt = (f'xg -pRLART:{name} -dRLDATA:ART/{name} -ms -q1 -s32,14 -c15\n'
               f'delete RLDATA:ART/{name}.rgb\n'
               f'xc -iRLDATA:ART/{name}.map0 -oRLDATA:COMP/{name}.map0\n'
               f'xc -iRLDATA:ART/{name}.def0 -oRLDATA:COMP/{name}.def0\n'
               'touch rlmenus.a\n')
        open(os.path.join(d, name), 'wb').write(txt.encode('latin-1'))
    open(os.path.join(HERE, 'jobs', 'doom2_cheats.job'), 'w', newline='\n').write(
        '; Doom II cheats menu: menu art -> xg, then relink\n'
        'CD HD:source\nExecute setuprl\nCD HD:source\n'
        'Execute RL:make/art/MainMenu\nExecute RL:make/art/CheatMenu\nExecute RL:make/art/LevelMenu\n'
        'Echo "@@CHEAT-ART-DONE"\nCD HD:source\nsmake rl\nList HD:compbi\n')


def no_clip(fx):
    """The flag next to God mode's."""
    import heretic_cheats_asm as ca
    for name, anchor, text in (
            ('rlram1.a', '_CheatGod\t\tds.w\t1\t\t; Heretic cheat: God Mode (-1 = on)\n',
             '_CheatNoClip\t\tds.w\t1\t\t; Doom II: spare switch (-1 = on)\n'),
            ('vars.a', '\tstz\t_CheatGod\t\t\t; Heretic cheat: God Mode off\n', '\tstz\t_CheatNoClip\n'),
            ('vars.a', '\tsta\t>CheatGod\n', '\tlda\t>_CheatNoClip\n\tsta\t>CheatNoClip\n'),
            ('rlplayer.a', '\tsta\t>CheatGod\n', '\tlda\t>_CheatNoClip\n\tsta\t>CheatNoClip\n'),
            ('rlmove4.a', None, None)):
        s = ca.Src(fx, name)
        if anchor:
            s.after(anchor, text, text)
        else:
            s.before(';\n;\t* * * * * * *       CHECK MOVEMENT AGAINST LINELIST ',
                     '\tmove\tr0,(<CheatNoClip)\t\t; Doom II: spare switch\n\tinc\tr0\n'
                     '\tbne\t_RM4XY1900\n\tnop\n\tiwt\tr15,#<_RM4XY8200\t\t; Yes, no line stops the player\n\tnop\n'
                     '_RM4XY1900\n', '_RM4XY1900\n')
            s.before(';\n;\t>>>   ADD RLOBJECT TO NEW SECTOR   <<<\n',
                     '\tmove\tr0,(<CheatNoClip)\t\t; Doom II: spare switch\n\tinc\tr0\n'
                     '\tbne\t_RM4XY9900\n\tnop\n\tfrom\trSector\t\t\t\t; Yes: the new sector\'s floor and ceiling\n'
                     '\tumult\t#rlsdSize\n\tmove\tr1,#<(_RLSectorData+rlsdFloorHeight)\n\twith\tr1\n\tadd\tr0\n'
                     '\tmove\tr2,#rloZ2\n\twith\tr2\n\tadd\trObj\n\tldw\t(r1)\n\tstw\t(r2)\n'
                     '\tinc\tr1\n\tinc\tr1\n\tinc\tr2\n\tinc\tr2\n\tldw\t(r1)\n\tstw\t(r2)\n_RM4XY9900\n', '_RM4XY9900\n')
        s.save()


def patch_asm(fx, p, names):
    import heretic_cheats_asm as ca
    # the GSU copy of the God mode flag (Heretic anchors it after its inventory variable): in RAM7D,
    # after doom2_engine's EMTEXTURES (run doom2_engine.py first)
    r7 = ca.Src(fx, 'rlram7.a')
    r7.after(';<<< Doom II textab\n',
             'CheatGod\t\tds.w\t1\t\t; Doom II cheat: God Mode (copy of _CheatGod)\n', 'CheatGod\t')
    r7.after('CheatGod\t\tds.w\t1\t\t; Doom II cheat: God Mode (copy of _CheatGod)\n',
             'CheatNoClip\t\tds.w\t1\t\t; Doom II: copy of _CheatNoClip\n', 'CheatNoClip\t')
    r7.save()
    ca.patch(fx, p, names)
    no_clip(fx)
    m = ca.Src(fx, 'rlmenus.a')
    for y in (78, 96, 114, 132):
        m.t = m.t.replace(f'\tdc.w\t\t_CheatGod,((3*32)+{p["toggle"]["GOD MODE: O"]}),({y}<<8)+43\n',
                          f'\tdc.w\t\t_CheatGod,((3*32)+{p["toggle"]["GOD MODE: O"]}),({y}<<8)+{43 + p["cheat_dx"]}\n')
        m.t = m.t.replace(f'\tdc.w\t\t0,0,({y}<<8)+43\n', f'\tdc.w\t\t0,0,({y}<<8)+{43 + p["cheat_dx"]}\n')
    m.sub('\tora\t#(wtbFist|wtbPistol|wtbShotGun|wtbChainSaw|wtbChainGun)\n',
          '\tora\t#(wtbFist|wtbPistol|wtbShotGun|wtbChainSaw|wtbChainGun|wtbRocket|wtbPlasma|wtbBFG)\n')
    m.t = m.t.replace('\tlda\t>PlayerArms\t\t\t; Staff/Wand/Crossbow/Gauntlets/Claw\n',
                      '\tlda\t>PlayerArms\t\t\t; all eight weapons\n')
    # a fifth item, Give keys (all three key cards), before Level select; 15 lines apart
    x = 43 + p['cheat_dx']
    i = m.t.index('_RLCheatMenuData\n\tdc.l')
    j = m.t.index('MenuKeys Terminator', i)
    seg = m.t[i:j]
    if '_RLCMCKeys' not in seg:
        seg = seg.replace('\tdc.b\t4\t\t\t\t\t; #Items', '\tdc.b\t5\t\t\t\t\t; #Items')
        for old, new in ((132, 138), (114, 108), (96, 93)):
            assert f'({old}<<8)+{x}\n' in seg, old
            seg = seg.replace(f'({old}<<8)+{x}\n', f'({new}<<8)+{x}\n')
        a = '\tdc.w\t<(_RLCMCLevelMenu-1)'
        assert seg.count(a) == 1
        seg = seg.replace(a, f'\tdc.w\t<(_RLCMCKeys-1)\t\t\t; All Keys\n\tdc.w\t\t0,0,(123<<8)+{x}\n' + a)
        m.t = m.t[:i] + seg + m.t[j:]
        a = ';\n;\t>>>   LEVEL SELECT MENU   <<<\n'
        assert m.t.count(a) == 1
        m.t = m.t.replace(a, ";\n;\t>>>   ALL KEYS   <<<\n;\n\tmode\t'AX'\n_RLCMCKeys\n\tmode\t'a!'\n"
                          "\tlda\t>PlayerKeys\t\t\t; blue, yellow and red key cards\n\tora\t#%00010101\n"
                          "\tsta\t>PlayerKeys\n\tmode\t'A!'\n\tsec\t\t\t\t\t; EXIT MENUS\n\trts\n" + a)
        a = '_RLLMCBack\n\tlda\t#3\n'
        assert m.t.count(a) == 1
        m.t = m.t.replace(a, '_RLLMCBack\n\tlda\t#4\n')
    # a sixth item (no_clip)
    i = m.t.index('_RLCheatMenuData\n\tdc.l')
    j = m.t.index(';\n\tdc.w\t0\t\t\t\t\t; MenuKeys Terminator', i)
    if '_RLCMCNoClip' not in m.t[i:j]:
        seg = m.t[i:j].replace('\tdc.b\t5\t\t\t\t\t; #Items', '\tdc.b\t6\t\t\t\t\t; #Items')
        assert '\tdc.b\t6\t' in seg
        m.t = m.t[:i] + seg + f'\tdc.w\t<(_RLCMCNoClip-1)\n\tdc.w\t\t0,0,(153<<8)+{x}\n' + m.t[j:]
        a = ';\n;\t>>>   LEVEL SELECT MENU   <<<\n'
        assert m.t.count(a) == 1
        m.t = m.t.replace(a, ";\n;\t>>>   SPARE   <<<\n;\n\tmode\t'AX'\n_RLCMCNoClip\n"
                          "\tlda\t>_CheatNoClip\n\teor\t#$ffff\n\tsta\t>_CheatNoClip\n"
                          "\tclc\t\t\t\t\t; STAY IN MENU\n\trts\n" + a)
    # one column: no Left/Right column switch
    m.t = m.t.replace('\tdc.w\t(joyLEFT),<(_RLLMCColumn-1)\t\t; Other Column\n'
                      '\tdc.w\t(joyRIGHT),<(_RLLMCColumn-1)\n', '')
    m.save()
    print('doom2 cheats: all weapons, one-column level list')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fx', required=True)
    ap.add_argument('--preview')
    ap.add_argument('--patch-asm', action='store_true')
    ap.add_argument('--art-only-preview', action='store_true', help='write the IFFs to build/doom2/cheats_art')
    a = ap.parse_args()
    fx = a.fx
    if a.art_only_preview:
        tmp = os.path.join(ROOT, 'build', 'doom2', 'cheats_art')
        os.makedirs(os.path.join(tmp, 'HD2', 'REALITY2', 'ART'), exist_ok=True)
        fx = tmp
    p, names = build_art(fx, a.preview)
    print('toggle columns', p['toggle'])
    if not a.art_only_preview:
        make_scripts(fx)
        if a.patch_asm:
            patch_asm(fx, p, names)
