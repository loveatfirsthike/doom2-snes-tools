"""Our splash screen, "Channel 3 Labs", in place of the Williams logo.

The pictures splash_doom2.png and splash_doom.png next to this file are our own work, 256 x 224 with 16 colours.
install(fx, picture) packs one into the engine's LOGO2 files. draw() made them (it needs Windows' Bahnschrift font).

usage: py tools/doom2/doom2_splash.py --fx doom2-fx
       py tools/doom2/doom2_splash.py draw"""
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ecl import pack  # noqa: E402

PICTURES = {'splash_doom2.png': ('PORTED TO SNES BY', (('DOOM II', 'id Software'), ('REALITY ENGINE', 'Randy Linden'),
                                                       ('SUPER NES DOOM, 1995', 'Sculptured Software'), ('PUBLISHED BY', 'Williams Entertainment'))),
            'splash_doom.png': ('ENHANCED BY', (('DOOM', 'id Software'), ('REALITY ENGINE', 'Randy Linden'),
                                                ('SUPER NES DOOM, 1995', 'Sculptured Software'), ('PUBLISHED BY', 'Williams Entertainment')))}

SHADES = ((0, 0, 0), (245, 245, 250), (135, 135, 145), (60, 60, 66), (70, 255, 110), (36, 130, 60), (96, 62, 34), (150, 104, 60), (10, 32, 18))

# Doom II's very first screen: 26 letters wide. ~ is the copyright sign, ^ the trademark sign
LEGAL = '''DOOM II^ is a trademark of
id Software, Inc.

Copyright ~1994 by id
Software, Inc.  All Rights
Reserved.

All characters, images,
and likenesses and other
elements depicted in
DOOM II^ are the property
of id Software, Inc.

An unofficial port, not
made or endorsed by id
Software or Nintendo.

Made with the Reality
Engine by Randy Linden.

DOOM^ for Super NES was
developed by Sculptured
Software, Inc.'''.split('\n')


def legal(fx):
    rows, texts = [], []
    for i, s in enumerate(LEGAL):
        assert len(s) <= 26, s
        if s:
            rows.append(f'\tdc.w\t($2000+({i + 3}*32)+3)\n\tdc.l\tLGLTxtR{i}\n\tdc.b\t{len(s)}\n')
            s = s.replace('~', "',127,'").replace('^', "',129,'")
            texts.append(f"LGLTxtR{i}\n\tdc.b\t'{s}'\n".replace("'',", ''))
    p = os.path.join(fx, 'HD/source/legal.a')
    t = open(p, encoding='latin-1', newline='').read().replace('\r\n', '\n')
    i = t.index('LegalSText\n\tdc.w')
    t = t[:i] + 'LegalSText\n' + ''.join(rows) + '\tdc.w\t-1\n\n' + ''.join(texts)
    open(p, 'w', encoding='latin-1', newline='').write(t)


def install(fx, picture):
    from PIL import Image
    q = Image.open(os.path.join(HERE, picture))
    n, p = np.asarray(q), np.array(q.getpalette()[:48]).reshape(-1, 3)
    assert n.shape == (224, 256) and n.max() < 16
    tiles, grid = {bytes(32): 0}, []
    for ty in range(28):
        for tx in range(32):
            t, b = n[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8], bytearray(32)
            for y in range(8):
                for pl in range(4):
                    b[2 * y + pl % 2 + 16 * (pl // 2)] = sum((int(t[y, x]) >> pl & 1) << 7 - x for x in range(8))
            grid.append(tiles.setdefault(bytes(b), len(tiles)))
    grid += [0] * (32 * 32 - len(grid))
    rgb = b''.join(struct.pack('<H', sum(min(31, round(c * 31 / 255)) << 5 * i for i, c in enumerate(v))) for v in p)
    size = 0
    for ext, raw in (('DEF0', b''.join(tiles)), ('MAP0', struct.pack('<1024H', *grid)), ('RGB', rgb.ljust(512, b'\0'))):
        t = min((struct.pack('<H', m) + pack(raw, s) for m, s in ((8, 1), (12, 2))), key=len)
        open(os.path.join(fx, 'HD2/REALITY2/DATA/COMP', 'LOGO2.' + ext), 'wb').write(t)
        size += len(t)
    print(f'splash: {len(tiles)} tiles, {size} bytes')


def draw():
    """An old television on channel 3: where a Super Nintendo was plugged in"""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    k = 4
    font = lambda s: ImageFont.truetype('C:/Windows/Fonts/bahnschrift.ttf', s * k)      # noqa: E731
    box = lambda *v: tuple(k * c for c in v)                                            # noqa: E731
    for name, (by, credits) in PICTURES.items():
        big = Image.new('RGB', (256 * k, 224 * k))
        d = ImageDraw.Draw(big)

        def text(x, y, s, size, fill, style='SemiBold SemiCondensed', anchor='mm'):
            """Moved up or down a little to where it takes the fewest tiles"""
            f = font(size)
            f.set_variation_by_name(style)

            def tiles(dy):
                m = Image.new('L', (256 * k, 224 * k))
                ImageDraw.Draw(m).text((x * k, (y + dy) * k), s, font=f, fill=255, anchor=anchor)
                v = np.asarray(m.resize((256, 224), Image.BOX)) > 60
                return v.reshape(28, 8, 32, 8).any((1, 3)).sum(), abs(dy)
            dy = min((i / 2 for i in range(-8, 9)), key=tiles)
            d.text((x * k, (y + dy) * k), s, font=f, fill=fill, anchor=anchor)
        # the set: aerial, case, screen with a bright green 3, two knobs, speaker
        for x, y in ((44, 26), (82, 24)):
            d.line([(k * 62, k * 50), (k * x, k * y)], fill=(150, 150, 160), width=k * 2)
            d.ellipse(box(x - 2, y - 2, x + 2, y + 2), fill=(230, 230, 235))
        d.rounded_rectangle(box(26, 48, 98, 104), 7 * k, fill=(96, 62, 34), outline=(150, 104, 60), width=2 * k)
        d.rounded_rectangle(box(32, 54, 80, 98), 9 * k, fill=(8, 30, 16), outline=(40, 40, 46), width=2 * k)
        for y in (62, 76):
            d.ellipse(box(85, y - 5, 95, y + 5), fill=(40, 40, 46), outline=(150, 150, 160), width=k)
            d.line([(90 * k, y * k), (93 * k, (y - 3) * k)], fill=(230, 230, 235), width=k)
        for y in (87, 91, 95):
            d.line([(85 * k, y * k), (94 * k, y * k)], fill=(40, 40, 46), width=k)
        glow = Image.new('RGB', big.size)
        f = font(40)
        f.set_variation_by_name('Bold')
        ImageDraw.Draw(glow).text((56 * k, 76 * k), '3', font=f, fill=(70, 255, 110), anchor='mm')
        a = np.asarray(big, float) + np.asarray(glow.filter(ImageFilter.GaussianBlur(5 * k)), float) * 0.55
        big = Image.fromarray(np.maximum(a, np.asarray(glow, float)).clip(0, 255).astype(np.uint8))
        d = ImageDraw.Draw(big)
        text(110, 37, by, 14, (176, 176, 184), anchor='lm')
        text(108, 66, 'CHANNEL 3', 33, (245, 245, 250), 'Bold Condensed', 'lm')
        text(109, 92, 'L A B S', 22, (70, 255, 110), 'Bold Condensed', 'lm')
        text(128, 124, 'YouTube  @set.tv.to.ch3', 15, (245, 245, 250))
        for i, (what, who) in enumerate(credits):
            text(124, 146 + 16 * i, what, 11, (135, 135, 145), anchor='rm')
            text(132, 146 + 16 * i, who, 11, (245, 245, 250), anchor='lm')
        im = np.asarray(big.resize((256, 224), Image.BOX), float).copy()
        # few shades, and the same ones at every edge: it has to fit where the Williams logo was
        px, pal = im.clip(0, 255), np.array(SHADES)
        d2 = ((px[:, :, None] - pal) ** 2 @ np.array((0.3, 0.59, 0.11)))
        hue = lambda c: np.stack((c[..., 0] - c[..., 1], c[..., 1] - c[..., 2]), -1)    # no brown at the edge of grey  # noqa: E731
        n = (d2 + 2 * ((hue(px)[:, :, None] - hue(pal)) ** 2).sum(-1)).argmin(2).astype(np.uint8)
        n[:, 105:][np.isin(n[:, 105:], (6, 7, 8))] = 0
        n[108:][np.isin(n[108:], (6, 7, 8))] = 0
        out = Image.fromarray(n, 'P')
        out.putpalette([c for v in SHADES for c in v] + [0] * (768 - 3 * len(SHADES)))
        out.save(os.path.join(HERE, name), optimize=True)


if __name__ == '__main__':
    if 'draw' in sys.argv:
        draw()
    else:
        where = sys.argv[sys.argv.index('--fx') + 1]
        install(where, 'splash_doom2.png')
        legal(where)
