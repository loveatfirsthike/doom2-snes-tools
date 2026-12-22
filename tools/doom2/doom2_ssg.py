"""Super Shotgun art for the chainsaw slot.

The Super Shotgun lives in the chainsaw slot (cycle order fist, pistol, shotgun, SSG, chaingun...).
Writes doom2-fx/HD2/REALITY2/ART/CUT/ChainSaw/SAW<frame>.LBM for the Cutter (CutListChainSaw, rewritten by
doom2_weapons.py to list them like the shotgun) and copies the fork's standard shotgun LBMs back into
ART/CUT/ShotGun. The SSG frames follow the shotgun's layout [A], [A+flash1], [A+flash2], [B], [C], [D]:
  SHTGA0 <- SHT2A0 ready     SHTFA0 <- SHT2I0 flash      SHTFB0 <- SHT2J0 flash
  SHTGB0 <- SHT2C0 opened    SHTGC0 <- SHT2E0 loading    SHTGD0 <- SHT2G0 closing
Doom's 320x200 weapon position maps onto the fork's canvas as X = X0 + x*s, Y = 200 - (200-y)*s
(s = 0.655, measured on the fork's SHTGA0). Colours: each LBM keeps the fork LBM's 16-colour OBJ block.
If the Cutter-budget estimate fails, the scale shrinks (same check as heretic_hud).

usage: py -I tools/doom2/doom2_ssg.py "Doom II/DOOM2.WAD" --fx doom2-fx --fork DOOM-FX-master/DOOM-FX-master_community_fork
"""
import argparse
import os
import shutil
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'heretic'))
import heretic_art as H  # noqa: E402
import heretic_hud as HUD  # noqa: E402
from iff import ILBM  # noqa: E402

FRAMES = {'SHTGA0': 'SHT2A0', 'SHTFA0': 'SHT2I0', 'SHTFB0': 'SHT2J0',
          'SHTGB0': 'SHT2C0', 'SHTGC0': 'SHT2E0', 'SHTGD0': 'SHT2G0'}
S0, X0_AT = 0.655, (122, 109)      # fork SHTGA0: Doom x 122 -> canvas x 109


def canvas(wad, pal, lump, s, cmap, size):
    w, h, lo, to, px = H.patch_pixels(wad.by[lump])
    x1, y1 = 1 - lo, 32 - to
    x0 = X0_AT[1] - X0_AT[0] * s
    W, Hh = size
    out = np.full((Hh, W), -1, dtype=int)
    carr = np.array(cmap[1:16], dtype=float)
    src = np.full((h, w), -1, dtype=int)
    for (x, y), c in px.items():
        if 0 <= y < h:
            src[y, x] = c
    for Y in range(Hh):
        sy = (200 - (200 - Y) / s) - y1            # inverse of Y = 200 - (200 - y) * s
        iy = int(np.floor(sy))
        if not 0 <= iy < h or Y >= 200:
            continue
        for X in range(W):
            sx = (X - x0) / s - x1
            ix = int(np.floor(sx))
            if 0 <= ix < w and src[iy, ix] >= 0:
                rgb = np.array(pal[src[iy, ix]], dtype=float)
                rm = (rgb[0] + carr[:, 0]) / 2
                d = (2 + rm / 256) * (rgb[0] - carr[:, 0]) ** 2 + 4 * (rgb[1] - carr[:, 1]) ** 2 + \
                    (2 + (255 - rm) / 256) * (rgb[2] - carr[:, 2]) ** 2
                out[Y, X] = int(d.argmin()) + 1
    return out


def cut_list(fx):
    """CutListChainSaw = the shotgun's list (frames and palettes) under the chainsaw names and folders."""
    d = os.path.join(fx, 'HD3/REALITY/CUT')
    t = open(os.path.join(d, 'CutListShotGun'), 'rb').read().decode('latin-1')
    t = t.replace('RLDATA:CUT/SHOTGUN/', 'RLDATA:CUT/CHAINSAW/').replace('ShotGun', 'ChainSaw')
    for n in FRAMES:
        t = t.replace(n, n.replace('SHT', 'SAW'))
    open(os.path.join(d, 'CutListChainSaw'), 'wb').write(t.encode('latin-1'))


def nearest(rgb, cols):
    """index into cols (1-based) of the colour nearest rgb (weighted RGB)."""
    c = np.array(cols, dtype=float)
    rm = (rgb[0] + c[:, 0]) / 2
    d = (2 + rm / 256) * (rgb[0] - c[:, 0]) ** 2 + 4 * (rgb[1] - c[:, 1]) ** 2 + \
        (2 + (255 - rm) / 256) * (rgb[2] - c[:, 2]) ** 2
    return int(d.argmin()) + 1


def stat_icon(wad, pal, fx, fork, box=3, dark=0.6):
    """Status-bar arms icon: the chainsaw box (32x16, slot `box`) shows the Super Shotgun pickup sprite,
    scaled to the box width; the sheet's second row (a darker copy) gets a darkened version."""
    from PIL import Image
    src = os.path.join(fork, 'HD2/REALITY2/ART/StatArms')
    im = ILBM.read(open(src, 'rb').read())
    p = np.frombuffer(bytes(im.pixels), np.uint8).reshape(im.h, im.w).copy()
    W, Hh, _, _, px = H.patch_pixels(wad.by['SGN2A0'])
    rgba = np.zeros((Hh, W, 4), np.uint8)
    for (x, y), c in px.items():
        rgba[y, x] = (*pal[c], 255)
    w2 = 32
    h2 = max(1, round(Hh * w2 / W))
    sm = np.asarray(Image.fromarray(rgba, 'RGBA').resize((w2, h2), Image.BOX)).astype(float)
    cols = [tuple(im.cmap[i]) for i in range(1, 16)]
    y0 = (16 - h2) // 2 + 1
    for row, k in ((0, 1.0), (16, dark)):
        p[row:row + 16, box * 32:box * 32 + 32] = 0
        for y in range(h2):
            for x in range(w2):
                a = sm[y, x, 3]
                if a >= 128:
                    rgb = sm[y, x, :3] * 255 / a * k
                    p[row + y0 + y, box * 32 + x] = nearest(rgb, cols)
    out = os.path.join(fx, 'HD2/REALITY2/ART/StatArms')
    open(out, 'wb').write(ILBM(im.w, im.h, p.tobytes(), list(im.cmap), im.planes, []).write())
    prev = np.array(im.cmap, np.uint8)[p[:32, :256]]
    Image.fromarray(prev).resize((1024, 128), Image.NEAREST).save(os.path.join('build', 'doom2', 'statarms_preview.png'))
    print(f'status icon: SGN2A0 {W}x{Hh} -> {w2}x{h2} in box {box}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('wad')
    ap.add_argument('--fx', required=True)
    ap.add_argument('--fork', required=True)
    a = ap.parse_args()
    wad = H.Wad(a.wad)
    pal = [tuple(wad.by['PLAYPAL'][i * 3:i * 3 + 3]) for i in range(256)]
    fdir = os.path.join(a.fork, 'HD2/REALITY2/ART/CUT/ShotGun')
    sdir = os.path.join(a.fx, 'HD2/REALITY2/ART/CUT/ShotGun')
    odir = os.path.join(a.fx, 'HD2/REALITY2/ART/CUT/ChainSaw')
    for n in FRAMES:                                   # standard shotgun back in its own slot
        shutil.copyfile(os.path.join(fdir, n + '.LBM'), os.path.join(sdir, n + '.LBM'))
    orig = {n: ILBM.read(open(os.path.join(fdir, n + '.LBM'), 'rb').read()) for n in FRAMES}
    s = S0
    while True:
        canv = {n: canvas(wad, pal, src, s, orig[n].cmap, (orig[n].w, orig[n].h)) for n, src in FRAMES.items()}
        cost = HUD.cut_budget('ShotGun', canv)
        if cost['ok'] or s <= 0.35:
            break
        s = round(s - 0.02, 3)
    print(f'super shotgun: scale {s}', cost['text'])
    assert cost['ok'], cost
    for n, c in canv.items():
        o = orig[n]
        px = np.where(c >= 0, c, 0).astype(np.uint8)
        open(os.path.join(odir, n.replace('SHT', 'SAW') + '.LBM'), 'wb').write(ILBM(o.w, o.h, px.tobytes(), list(o.cmap), o.planes, []).write())
    cut_list(a.fx)
    stat_icon(wad, pal, a.fx, a.fork)
    print('wrote', ', '.join(f"{n.replace('SHT', 'SAW')}<-{src}" for n, src in FRAMES.items()))


if __name__ == '__main__':
    main()
