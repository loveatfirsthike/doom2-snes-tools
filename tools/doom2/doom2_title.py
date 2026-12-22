"""Doom II title screen.

Doom II's TITLEPIC (320x200) -> RLART:Title, through heretic_menus.title(): 256x224 (aspect-correct
on SNES), Mode 1 BG1 4bpp, 8 sub-palettes x 15 colours chosen per tile. Palette 3 entries 7/11
(TextFont pixels 55/59) keep the colours of the Doom title they replace.

The cartridge's subtitle (doom2_monsters.EPISODE_TITLES, env D2_EPISODE) is lettered under the DOOM II
logo in Doom II's own big red font: glyphs cut from the intermission level names (CWILVxx, split where the
bright letter faces have a gap; they are silver), the digits from WINUMx turned silver, and a capital H
built from two I's. 'Episode N: Name' is set as two centred lines. It is drawn on the 256x224 picture
before the palette pass, so it stays sharp.
Then the Amiga job jobs/doom2_title.job (xg + xc + smake).

usage: py -I tools/doom2/doom2_title.py "Doom II/DOOM2.WAD" --fx doom2-fx
          --fork DOOM-FX-master/DOOM-FX-master_community_fork [--text "Episode 1: Star Base"]
"""
import argparse
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'heretic'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import heretic_art as H  # noqa: E402
import heretic_menus  # noqa: E402
from iff import ILBM  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402
import doom2_monsters as dm  # noqa: E402

# the intermission level-name graphics CWILV00-31, as lettered (mixed case)
LEVEL_NAMES = ['Entryway', 'Underhalls', 'The Gantlet', 'The Focus', 'The Waste Tunnels', 'The Crusher',
               'Dead Simple', 'Tricks and Traps', 'The Pit', 'Refueling Base', "'O' of Destruction!",
               'The Factory', 'Downtown', 'The Inmost Dens', 'Industrial Zone', 'Suburbs', 'Tenements',
               'The Courtyard', 'The Citadel', 'Gotcha!', 'Nirvana', 'The Catacombs', "Barrels o' Fun",
               'The Chasm', 'Bloodfalls', 'The Abandoned Mines', 'Monster Condo', 'The Spirit World',
               'The Living End', 'Icon of Sin', 'Wolfenstein', 'Grosse']
class Lumps:
    def __init__(self, by):
        self.by = by


class TitleFont:
    """Doom II big-font glyphs as RGBA arrays (12 rows), keyed by character."""

    def __init__(self, w, pal):
        self.pal = np.array(pal, np.uint8)
        self.g = {}
        sources = [(f'CWILV{i:02d}', n) for i, n in enumerate(LEVEL_NAMES)]
        for thr in (100, 80, 120):
            for lump, text in sources:
                self._cut(w, lump, text, thr)
        # the level names are silver: the red intermission digits/colon are turned to the same silver
        grey = max(int(g[..., :3].max()) for g in self.g.values())
        for d in range(10):
            self.g.setdefault(str(d), self._silver(self._rgba(w.by[f'WINUM{d}']), grey))
        self.g.setdefault(':', self._silver(self._rgba(w.by['WICOLON'], height=12), grey))
        self.g.setdefault('H', self._h())           # no level name has a capital H: two I's and a crossbar
        self.space = 6

    @staticmethod
    def _silver(g, grey):
        g = g.copy()
        m = g[..., :3].max(2).astype(float)
        v = np.clip(m * grey / max(1, m.max()), 0, 255).astype(np.uint8)
        g[..., 0] = g[..., 1] = g[..., 2] = v
        return g

    def _h(self, gap=3):
        I = self.g['I']
        h, wi = I.shape[:2]
        g = np.zeros((h, wi * 2 + gap, 4), np.uint8)
        g[:, :wi] = I
        g[:, wi + gap:] = I
        r0 = h // 2 - 2
        edge, face = I[0, 0], I
        for r in (r0, r0 + 3):
            g[r, wi - 1:wi + gap + 1] = edge
        for r in (r0 + 1, r0 + 2):
            g[r, wi - 1:wi + gap + 1] = face[r, wi // 2]
        return g

    def _rgba(self, data, height=None):
        wd, h, lo, to, px = H.patch_pixels(data)
        hh = max(h, height or 0)
        a = np.zeros((hh, wd, 4), np.uint8)
        for (x, y), c in px.items():
            if 0 <= y < h:
                a[y + hh - h, x] = (*self.pal[c], 255)
        return a

    def _cut(self, w, lump, text, thr):
        rgba = self._rgba(w.by[lump])
        if rgba.shape[0] > 13:              # menu graphics are a bigger cut of the font: scale to 12 rows
            im = Image.fromarray(rgba).resize((round(rgba.shape[1] * 12 / rgba.shape[0]), 12), Image.LANCZOS)
            rgba = np.array(im)
            rgba[..., 3] = np.where(rgba[..., 3] >= 128, 255, 0)
        face = (rgba[..., 3] > 0) & (rgba[..., :3].astype(float).mean(2) > thr)
        cols = face.any(0)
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
        if len(segs) != len(chars):
            return
        for i, (c, (s, e)) in enumerate(zip(chars, segs)):
            if c in self.g:
                continue
            lo = 0 if i == 0 else (segs[i - 1][1] + s) // 2
            hi = rgba.shape[1] if i == len(segs) - 1 else (e + segs[i + 1][0] + 1) // 2
            g = rgba[:, lo:hi].copy()
            on = np.where(g[..., 3].any(0))[0]
            self.g[c] = g[:, on[0]:on[-1] + 1] if len(on) else g

    def width(self, text):
        return sum(self.space if c == ' ' else self.g[c].shape[1] for c in text)

    def draw(self, img, x, y, text):
        """img: HxWx3 float; x, y: top-left."""
        for c in text:
            if c == ' ':
                x += self.space
                continue
            g = self.g[c]
            h, wd = g.shape[:2]
            yy = y + (12 - h)
            sub = img[yy:yy + h, x:x + wd]
            m = g[:sub.shape[0], :sub.shape[1], 3] > 0
            sub[m] = g[:sub.shape[0], :sub.shape[1], :3][m]
            x += wd


def patch_from_rgb(img):
    """256x224 RGB -> (Doom patch with every pixel set, its 256-colour palette)."""
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), 'RGB').quantize(
        256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    p = (im.getpalette() + [0] * 768)[:768]
    pal = [tuple(p[i * 3:i * 3 + 3]) for i in range(256)]
    idx = np.array(im)
    h, w = idx.shape
    head = struct.pack('<hhhh', w, h, 0, 0)
    cols = []
    for x in range(w):
        c = bytearray()
        for s in range(0, h, 128):
            n = min(128, h - s)
            c += bytes([s, n, 0]) + bytes(int(v) for v in idx[s:s + n, x]) + b'\0'
        cols.append(bytes(c) + b'\xff')
    off = 8 + 4 * w
    tab, body = bytearray(), bytearray()
    for c in cols:
        tab += struct.pack('<I', off + len(body))
        body += c
    return head + bytes(tab) + bytes(body), pal


CENTRE_X = 118                  # the II pillar's centre on the 256-wide title


def lettered(w, pal, text, y=148):
    """TITLEPIC at 256x224 with the subtitle centred from row y over a soft dark band; 'Episode N: Name'
    becomes two lines ('Episode N' / 'Name')."""
    wd, h, _, _, px = H.patch_pixels(w.by['TITLEPIC'])
    src = np.zeros((h, wd, 3), np.uint8)
    for (x, yy), c in px.items():
        if 0 <= x < wd and 0 <= yy < h:
            src[yy, x] = pal[c]
    img = np.array(Image.fromarray(src, 'RGB').resize((256, 224), Image.LANCZOS)).astype(float)
    if text:
        f = TitleFont(w, pal)
        lines = [s.strip() for s in text.split(':')] if ':' in text else [text]
        rows = [(s, f.width(s), y + 14 * i) for i, s in enumerate(lines)]
        band = np.zeros((224, 256), np.uint8)
        for s, tw, yy in rows:
            x0 = CENTRE_X - tw // 2
            band[max(0, yy - 3):yy + 15, max(0, x0 - 8):min(256, x0 + tw + 8)] = 255
        k = np.array(Image.fromarray(band).filter(ImageFilter.GaussianBlur(3))) / 255.0
        img *= (1 - 0.7 * k)[..., None]
        for s, tw, yy in rows:
            x0 = CENTRE_X - tw // 2
            sh = np.zeros_like(img)
            f.draw(sh, x0 + 1, yy + 1, s)               # drop shadow
            img[sh.sum(2) > 0] *= 0.2
            f.draw(img, x0, yy, s)
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('wad')
    ap.add_argument('--fx', required=True)
    ap.add_argument('--fork', required=True)
    ap.add_argument('--text', default=dm.EPISODE_TITLES.get(dm.EPISODE, ''))
    ap.add_argument('--y', type=int, default=148)
    ap.add_argument('--preview', default=None)
    a = ap.parse_args()
    w = H.Wad(a.wad)
    pal = [tuple(w.by['PLAYPAL'][i * 3:i * 3 + 3]) for i in range(256)]
    fart = os.path.join(a.fork, 'HD2/REALITY2/ART')
    art = os.path.join(a.fx, 'HD2/REALITY2/ART')
    cm = ILBM.read(open(os.path.join(fart, 'Title'), 'rb').read()).cmap
    patch, ppal = patch_from_rgb(lettered(w, pal, a.text, a.y))
    prev = heretic_menus.title(Lumps({'TITLE': patch}), ppal, fart, art, {55: cm[55], 59: cm[59]})
    preview = a.preview or f'build/doom2/title_preview_e{dm.EPISODE}.png'
    os.makedirs(os.path.dirname(preview), exist_ok=True)
    Image.fromarray(prev).save(preview)
    print('Title ->', os.path.join(art, 'Title'), f'| "{a.text}" | preview', preview)


if __name__ == '__main__':
    main()
