"""Doom II art -> DOOM-FX (Reality Engine) data.

Doom II's PLAYPAL equals Doom's, so the engine's palette stays; Doom palette indices map to the
nearest SNES slot of the fork's BaseRGBReMap.

  walls   DOOMIFF:WALLS/<TEX> from DOOM2.WAD (Doom II art wins over Doom's for every name),
          for the textures the chosen maps use; WallList; TextureList(2) (others alias to the
          nearest-colour wall); sky (_SKY1/_SKY2 from Doom II's SKY1, sealed for MKWALL packing).
  flats   FLOORLIST(2): solid colour per Doom II flat.
  images  Doom images stay (fork IFFs). Added: barrel-explosion frames the shipped list lacks and
          the new monsters' forward-facing frames (NEW_IMAGES, appended to ImageList and, by
          doom2_engine.py, to rlimages.i in the same order). The player's sprites (PLAY*) are dropped
          (one-byte image numbers: 256 max). Slot remaps (REPLACE) swap a Doom
          image for a Doom II sprite: the chainsaw pickup becomes the Super Shotgun (its weapon slot).

usage: py -I tools/doom2/doom2_art.py "Doom II/DOOM2.WAD" --fx doom2-fx
          --fork DOOM-FX-master/DOOM-FX-master_community_fork --maps MAP01 ... MAP07
"""
import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'heretic'))
import heretic_art as H  # noqa: E402  (WAD/texture/IFF helpers)
from iff import ILBM  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doom2_monsters  # noqa: E402
import mkwall  # noqa: E402

BARREL_EXP = ['BEXPC0', 'BEXPD0', 'BEXPE0']
# new image slots: (rlimages.i tag, [sprite lumps]) in order; forward-facing, trimmed animation
NEW_IMAGES = [
    ('inChainGunnerWalk', ['CPOSA1', 'CPOSC1']),
    ('inChainGunnerShoot', ['CPOSE1', 'CPOSF1']),
    ('inChainGunnerHit', ['CPOSG1']),
    ('inChainGunnerDie', ['CPOSH0', 'CPOSI0', 'CPOSK0', 'CPOSN0']),
] + doom2_monsters.images()
# item/decoration animations cut down to free image numbers (doom2_engine.py shrinks the inMAC counts and
# the rlodfAnim flags to match): ImageList section -> (image tag, frames kept, _ObjData row comment)
TRIM = {
    'HEALTH BONUS': ('inHealthBonus', 2, 'HealthBonus'),
    'ARMOR BONUS': ('inArmorBonus', 2, 'ArmorBonus'),
    'SOUL SPHERE': ('inSoulSphere', 2, 'SoulSphere'),
    'INVULNERABILITY': ('inInvulnerable', 2, 'Invulnerable'),
    'INVISIBILITY': ('inInvisible', 2, 'Invisible'),
    'COMPUTER MAP': ('inComputerMap', 1, 'ComputerMap'),
    'FLAMING SKULL ROCK': ('inFlamingSkullRock', 2, 'FlamingSkullRock'),
    'FIRESTICK TALL RED': ('inFireStickTallRed', 2, 'FireStickTallRed'),
    'FIRESTICK SHORT BLUE': ('inFireStickShortBlue', 2, 'FireStickShortBlue'),
}
# Episode 3 is at the engine's limit of 256 pictures: the light goggles don't blink there, and decorations it never
# places have no picture number of their own (rlimages.i makes them the candle's)
DROP_SLOTS = {}
if doom2_monsters.EPISODE == 3:
    TRIM['LIGHT GOGGLES'] = ('inLightGoggles', 1, 'LightGoggles')
    DROP_SLOTS = {'COLUA0': 'inFloorLamp', 'ELECA0': 'inColumnTechTall', 'TRE1A0': 'inTreeGray'}
DROP_IMAGES = 'PLAY'     # the player's own sprites: multiplayer only; rlimages.i aliases them to the Zombieman
# sprites no level of a cartridge places (checked against every level's things and the ROM bytes read while
# playing them all): the slot shows EMPTY_IMAGE instead, which costs nothing. TROOU0 is the 'dead Imp' decoration, not the Imp's own death.
UNUSED_IMAGES = {1: ('POSSU0', 'TROOU0', 'BSKUA0', 'CBRAA0', 'ELECA0', 'FSKUA0', 'FSKUB0'),
                 2: ('TROOU0', 'ELECA0', 'SMITA0', 'POL4A0'),
                 3: ('TROOU0',)}
BARON_SKIPPED = 'BOSSI0'  # the first of five Baron death frames: the engine shows the last four (doom2_engine.py)
EMPTY_IMAGE = 'BON2B0'
# a picture of your own (PNG with a see-through background, next to DOOM2.WAD) in an unused decoration's slot;
# doom2_psx places the decoration. (name, height in the game: it costs about 25 bytes a line). Without the file the
# slot keeps EMPTY_IMAGE.
OWN_IMAGES = {3: {'TROOU0': ('nasty_man', 72)}}
# the Arch-vile's fire, drawn small (shown right before the eyes, where the engine enlarges it): our name -> Doom II
# frame, columns, rows. A name + 'M' is the mirror image: the same columns in reverse, so MKWALL stores no new pixels.
SMALL_FIRE = {'VFIRA0': ('FIRED0', 18, 32), 'VFIRB0': ('FIREE0', 18, 32)}
# ROM space (2 MB, shared with levels, sprites, music, code): wall pixel data must stay under WALL_BUDGET
# bytes after MKWALL packing. Over budget, the least-seen textures (sidedef uses per byte) are stored at
# half horizontal detail (each column twice: MKWALL stores a repeated column once), and only if that is
# not enough are they dropped (alias to the nearest-colour wall). Costs are MKWALL strip sizes; packing
# shares strips between textures, so the real total comes out about PACK_SHARE of the estimate.
WALL_BUDGET = 700_000      # most a cartridge gets (wall_budget lowers it when the levels need the room)
PACK_SHARE = 0.91
# wall_budget(): the rest of the ROM, measured on the 2026-12-20 Episode 2 build. Levels come out at about
# LEVEL_RATIO of their WAD lumps after RIPDOOM; MKWALL's real output is about WALL_REAL x the estimate.
ROM_BYTES = 2 * 1024 * 1024
ROM_FIXED = 480 * 1024        # code, engine tables, music, title/score/menu art
ROM_IMAGES = 390 * 1024       # sprites (doom2_art images, packed by mkwall)
ROM_MARGIN = 24 * 1024
ROM_CAST = 40 * 1024         # the cast call (doom2_cast.py: BOSSBACK, code, marine) and its songs, the Icon's scream
# never seen: the Icon's brain texture covers this part of its face (x0, y0, x1, y1); stored as flat columns
HIDDEN = {'ZZZFACE3': (96, 96, 160, 128)} if doom2_monsters.ICON else {}
LEVEL_RATIO = 0.57
WALL_REAL = 1.07
LEVEL_LUMPS = ('THINGS', 'LINEDEFS', 'SIDEDEFS', 'VERTEXES', 'SEGS', 'SSECTORS', 'NODES', 'SECTORS', 'REJECT',
               'BLOCKMAP')


def wall_budget(wad_path, maps):
    """WALL_BUDGET, or less when this cartridge's levels leave less ROM for walls."""
    d = open(wad_path, 'rb').read()
    n, off = struct.unpack_from('<II', d, 4)
    total, cur = 0, None
    for i in range(n):
        o, s, nm = struct.unpack_from('<II8s', d, off + 16 * i)
        nm = nm.rstrip(b'\0').decode('ascii', 'replace')
        if nm in maps:
            cur = nm
        elif cur and nm in LEVEL_LUMPS:
            total += s
        else:
            cur = None
    levels = int(total * LEVEL_RATIO)
    room = ROM_BYTES - ROM_FIXED - ROM_IMAGES - ROM_MARGIN - levels - (ROM_CAST if doom2_monsters.ICON else 0)
    return min(WALL_BUDGET, int(room / WALL_REAL)), levels
ALIAS_WALLS = set()
# image slot <- Doom II sprite: chainsaw pickup = Super Shotgun, Computer Map = Megasphere
REPLACE = {'CSAWA0': 'SGN2A0', 'PMAPA0': 'MEGAA0'}


# One byte per wall face holds wall# * 2: a level can address 128 walls (sky 0/1 included). Each slot gets
# its own numbering (TL_<slot> for RIPDOOM); doom2_textab.py builds the per-slot tables the engine
# selects at level load (EMTEXTURES; doom2_engine.py).
LEVEL_WALLS = 128


def switch_partner(name):
    """Doom switch pairs: SW1xxx <-> SW2xxx."""
    if name[:3] in ('SW1', 'SW2'):
        return ('SW2' if name[2] == '1' else 'SW1') + name[3:]
    return None


def map_textures(wad, maps, counts=None):
    names = [n for n, _ in wad.lumps]
    used = set()
    for m in maps:
        sd = wad.lumps[names.index(m) + 3][1]
        for i in range(0, len(sd), 30):
            for o in (4, 12, 20):
                n = sd[i + o:i + o + 8].rstrip(b'\0').decode('ascii', 'replace').upper()
                if n != '-':
                    used.add(n)
                    if counts is not None:
                        counts[n] = counts.get(n, 0) + 1
    return used


def strip_cost(cols):
    return sum(len(mkwall.wall_strip(bytes(c))) for c in set(cols))


def fit_walls(walls, cols, uses, budget, extra=()):
    """-> (half, drop): textures stored at half horizontal detail / dropped, to fit the budget.
    extra: switch partners no map uses directly; dropped first (that switch then just doesn't toggle)."""
    full = {t: strip_cost(cols[t]) for t in walls}
    halfc = {t: strip_cost(cols[t][::2]) for t in walls}
    total = sum(full.values()) * PACK_SHARE
    half, drop = set(), set()
    order = sorted(walls, key=lambda t: uses.get(t, 1) / max(1, full[t]))      # least seen per byte first
    for t in order:
        if total <= budget:
            break
        half.add(t)
        total -= (full[t] - halfc[t]) * PACK_SHARE
    for t in sorted(extra, key=order.index) + [t for t in order if t not in extra]:
        if total <= budget:
            break
        drop.add(t)
        total -= halfc[t] * PACK_SHARE
    return half - drop, drop, int(total)


def merge_columns(walls, cols, uses, budget, rl):
    """Fit the budget without dropping textures: half detail for all, then the most alike columns (of any
    two textures) become one, cheapest visible difference per byte first; MKWALL stores a repeated column
    once. Columns that tell a switch from its pressed partner stay as they are, and so do
    the crates (stencilled letters).
    -> ({texture: [column, ...]} at full width, unique strip bytes before, after)"""
    import numpy as np
    out = {t: [cols[t][x & ~1] for x in range(len(cols[t]))] for t in walls}
    weight, keep = {}, set()
    for t in walls:
        p = switch_partner(t)
        for x in range(0, len(out[t]), 2):
            c = out[t][x]
            weight[c] = weight.get(c, 0) + max(1, uses.get(t, 1))
            if t.startswith('CRAT') or p in out and len(out[p]) == len(out[t]) and out[p][x] != c:
                keep.add(c)
    size = {c: len(mkwall.wall_strip(bytes(c))) for c in weight}
    total = before = sum(size.values())
    lut = np.array(rl, np.float32)[:, :3] * np.sqrt([0.30, 0.59, 0.11]).astype(np.float32)
    pairs = []
    for h in {len(c) for c in weight}:
        cs = [c for c in weight if len(c) == h]
        a = lut[np.array(cs, np.int32)]                          # columns x height x rgb
        k = np.ones(5, np.float32) / 5                           # what the eye sees a few steps away
        blur = np.apply_along_axis(lambda v: np.convolve(np.pad(v, 2, 'edge'), k, 'valid'), 1, a).astype(np.float32)
        soft = blur.reshape(len(cs), h, 3)
        f = np.concatenate([a.reshape(len(cs), -1), 1.7 * blur.reshape(len(cs), -1)], 1) / np.sqrt(h)
        sq = (f * f).sum(1)
        for i in range(len(cs)):
            if cs[i] in keep:
                continue
            d = sq + sq[i] - 2 * (f @ f[i])
            d[i] = np.inf
            for j in np.argpartition(d, min(12, len(cs) - 1))[:12]:
                if np.isfinite(d[j]):
                    # plus the worst spot: lettering and stencils must not lose their edges
                    e = max(0.0, float(d[j])) + 0.12 * float(((soft[i] - soft[j]) ** 2).sum(1).max())
                    pairs.append((e * weight[cs[i]] ** 0.5 / size[cs[i]], e, cs[i], cs[j]))
    gone, target, worst, n = {}, set(), 0.0, 0
    for score, e, c, to in sorted(pairs, key=lambda q: q[0]):
        if total <= budget:
            break
        if c in gone or c in target or to in gone:
            continue
        gone[c] = to
        target.add(to)
        total -= size[c]
        worst, n = max(worst, e), n + 1
    print(f'walls: {n} of {len(weight)} columns stored as a lookalike (largest difference {worst ** 0.5:.0f}/255)')
    return {t: [gone.get(c, c) for c in out[t]] for t in walls}, before, total


def sprite_iff(lump, remap, rl):
    w, h, lo, to, pxd = H.patch_pixels(lump)
    px = [0] * (w * h)
    for (x, y), c in pxd.items():
        if 0 <= y < h:
            px[y * w + x] = remap[c]
    return H.ilbm(w, h, px, rl)


def small_fire(name, sprites, pal, rl):
    from PIL import Image
    src, cw, ch = SMALL_FIRE[name.rstrip('M')]
    w, h, _, _, pxd = H.patch_pixels(sprites[src])
    im = Image.new('RGBa', (w, h))
    for (x, y), c in pxd.items():
        if 0 <= y < h:
            im.putpixel((x, y), pal[c] + (255,))
    b = im.resize((cw, ch), Image.BOX).convert('RGBA').tobytes()
    px = [H.nearest_slot(tuple(b[i:i + 3]), rl) if b[i + 3] >= 110 else 0 for i in range(0, len(b), 4)]
    if name.endswith('M'):
        px = [px[y * cw + cw - 1 - x] for y in range(ch) for x in range(cw)]
    return H.ilbm(cw, ch, px, rl)


def own_image(path, height, rl):
    """PNG -> IFF in the engine's palette (see-through below half opacity), cropped to what is visible."""
    from PIL import Image
    im = Image.open(path).convert('RGBA')
    im = im.crop(im.getchannel('A').point(lambda v: 255 * (v >= 128)).getbbox())
    if im.height > height:
        im = im.resize((round(im.width * height / im.height), height), Image.LANCZOS)
    b = im.tobytes()
    px = [H.nearest_slot(tuple(b[i:i + 3]), rl) if b[i + 3] >= 128 else 0 for i in range(0, len(b), 4)]
    return H.ilbm(im.width, im.height, px, rl)


def images(fx, fork, wad_path, w, remap, rl, pal):
    """The sprites: IFF files and ImageList."""
    ART, FART = os.path.join(fx, 'HD2/REALITY2/ART'), os.path.join(fork, 'HD2/REALITY2/ART')
    SRC, FSRC = os.path.join(fx, 'HD/source'), os.path.join(fork, 'HD/source')
    unused, own = UNUSED_IMAGES[doom2_monsters.EPISODE], OWN_IMAGES.get(doom2_monsters.EPISODE, {})
    sprites = w.between(('S_START', 'SS_START'), ('S_END', 'SS_END'))
    src = open(os.path.join(FSRC, 'ImageList'), 'rb').read().decode('latin-1').replace('\r', '').split('\n')
    out, i, n_img = [], 0, 0
    section, kept = None, 0
    while i < len(src):
        s = src[i].strip()
        if s.startswith(';') and '>>>' in s:
            section, kept = s.split('>>>')[1].split('<<<')[0].strip(), 0
        if s and not s.startswith(';') and not s.startswith('<') and i + 1 < len(src) and ':' in src[i + 1]:
            kept += 1
            if s.startswith(DROP_IMAGES) or s in DROP_SLOTS or s == BARON_SKIPPED or (section in TRIM and kept > TRIM[section][1]):
                i += 2
                continue
            n_img += 1
            name, height = own.get(s, (None, 0))
            png = name and os.path.join(os.path.dirname(wad_path), name + '.png')
            if png and not os.path.exists(png):
                png = os.path.join('Doom II', name + '.png')         # Episodes 2 and 3 read a built WAD
            if png and os.path.exists(png):
                out += [s, 'RLART:IMAGES/' + name]
                open(os.path.join(ART, 'IMAGES', name), 'wb').write(own_image(png, height, rl))
            else:
                out += [s, 'RLART:IMAGES/' + EMPTY_IMAGE if s in unused else src[i + 1]]
            dst = os.path.join(ART, 'IMAGES', s)
            if s in REPLACE:
                open(dst, 'wb').write(sprite_iff(sprites[REPLACE[s]], remap, rl))
            else:                                   # keep the fork's Doom image
                open(dst, 'wb').write(open(os.path.join(FART, 'IMAGES', s), 'rb').read())
            if s == 'BAR1B0':
                for n in BARREL_EXP:
                    out += ['', n, 'RLART:IMAGES/' + n]
                    open(os.path.join(ART, 'IMAGES', n), 'wb').write(sprite_iff(sprites[n], remap, rl))
                    n_img += 1
            i += 2
            continue
        out.append(src[i])
        i += 1
    while out and not out[-1].strip():
        out.pop()
    out += ['', ';', ';\t>>>   DOOM II   <<<', ';']
    for tag, lumps in NEW_IMAGES:
        for n in lumps:
            out += ['', n, 'RLART:IMAGES/' + n]
            open(os.path.join(ART, 'IMAGES', n), 'wb').write(
                small_fire(n, sprites, pal, rl) if n.rstrip('M') in SMALL_FIRE else sprite_iff(sprites[n], remap, rl))
            n_img += 1
    open(os.path.join(SRC, 'ImageList'), 'w', newline='\n').write('\n'.join(out) + '\n')
    print(f'images: {n_img} in ImageList ({sum(len(x) for _, x in NEW_IMAGES)} new Doom II frames; '
          f'replaced {REPLACE})')

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('wad')
    ap.add_argument('--fx', required=True)
    ap.add_argument('--fork', required=True)
    ap.add_argument('--maps', nargs='+', default=doom2_monsters.MAP_NAMES)
    ap.add_argument('--images-only', action='store_true', help='the sprites, not the walls and flats')
    a = ap.parse_args()
    fx, fork = a.fx, a.fork
    ART = os.path.join(fx, 'HD2/REALITY2/ART')
    DIFF = os.path.join(fx, 'HD2/DOOM/1.666/IFF')
    SRC, BIN = os.path.join(fx, 'HD/source'), os.path.join(fx, 'HD3/REALITY/binaries')
    FART, FSRC = os.path.join(fork, 'HD2/REALITY2/ART'), os.path.join(fork, 'HD/source')
    os.makedirs(os.path.join(DIFF, 'WALLS'), exist_ok=True)

    w = H.Wad(a.wad)
    rl = ILBM.read(open(os.path.join(FART, 'BaseRGBReMap'), 'rb').read()).cmap
    pal = [tuple(w.by['PLAYPAL'][i * 3:i * 3 + 3]) for i in range(256)]
    remap = [H.nearest_slot(pal[c], rl) for c in range(256)]

    if a.images_only:
        return images(fx, fork, a.wad, w, remap, rl, pal)

    # ---- walls -----------------------------------------------------------
    texs = H.textures(w)
    uses = {}
    used = map_textures(w, a.maps, uses)
    masked = {n for n in used if n in texs and doom2_monsters.see_through(H.compose(w, texs[n]))}
    walls = {t for t in used if t in texs and t not in masked and t not in ALIAS_WALLS}
    partners = {switch_partner(t) for t in walls if switch_partner(t) in texs} - walls
    walls |= partners
    bad = {t for t in walls if texs[t][0] & (texs[t][0] - 1) or texs[t][0] > 256 or texs[t][1] > 255}
    walls = sorted(walls - bad)
    imgs = {t: H.compose(w, texs[t]) for t in walls}
    for t, (x0, y0, x1, y1) in HIDDEN.items():
        for y in range(y0, y1):
            imgs[t][y][x0:x1] = imgs[t][y0 - 1][x0:x1]
    cols = {t: [tuple(remap[max(imgs[t][y][x], 0)] for y in range(texs[t][1] - 1, -1, -1))
                for x in range(texs[t][0])] for t in walls}
    for t in walls:                     # a switch counts as seen as often as its partner
        p = switch_partner(t)
        uses[t] = max(uses.get(t, 0), uses.get(p, 0), 1)
    budget, lv_bytes = wall_budget(a.wad, set(a.maps))
    half, drop, est = fit_walls(walls, cols, uses, budget, partners - bad)
    merged = None
    if drop:                            # rather than dropping any, share lookalike columns
        merged, _, est = merge_columns(walls, cols, uses, budget, rl)
        half, drop = set(walls), set()
    walls = [t for t in walls if t not in drop]
    print(f'walls: {len(walls)} textures, ~{est} bytes packed (budget {budget}; levels ~{lv_bytes // 1024} KB); '
          f'half detail: {len(half)}; dropped: {sorted(drop)}')
    avg = {}
    for t in walls:
        img = imgs[t]
        tw, th, _ = texs[t]
        px = [remap[img[y][x - (x & 1) if t in half else x]] if img[y][x] >= 0 else remap[0]
              for y in range(th) for x in range(tw)]
        if merged:
            px = [merged[t][x][th - 1 - y] for y in range(th) for x in range(tw)]
        open(os.path.join(DIFF, 'WALLS', t), 'wb').write(H.ilbm(tw, th, px, rl))
        cs = [pal[c] for row in img for c in row if c >= 0]
        avg[t] = tuple(sum(c[i] for c in cs) / len(cs) for i in range(3))
    # sky (see heretic_art.py: top row sealed with an unused slot so MKWALL cannot overlap columns; the real row goes
    # into _SKY1.top, and mkwall.py puts it back once everything is packed)
    sw, sh, _ = texs['SKY1']
    sky = H.compose(w, texs['SKY1'])
    step = max(1, sw // 128)
    spx = [remap[max(sky[y][x * step], 0)] for y in range(min(128, sh)) for x in range(128)]
    used_sky = set(spx[128:])
    top = [rl[v] for v in spx[:128]]
    mean_top = tuple(sum(c[i] for c in top) / 128 for i in range(3))
    seal = min((s for s in range(1, 256) if s not in used_sky),
               key=lambda s: sum((rl[s][i] - mean_top[i]) ** 2 for i in range(3)))
    open(os.path.join(DIFF, 'WALLS', '_SKY1.top'), 'wb').write(bytes(spx[:128]))
    spx[:128] = [seal] * 128
    for sk in ('_SKY1', '_SKY2'):
        open(os.path.join(DIFF, 'WALLS', sk), 'wb').write(H.ilbm(128, min(128, sh), spx, rl))

    wl = ['; Doom II walls (generated by tools/doom2/doom2_art.py)', '',
          '_SKY1', 'DOOMIFF:WALLS/_SKY1', '', '_SKY2', 'DOOMIFF:WALLS/_SKY2', '']
    for t in walls:
        wl += [t, 'DOOMIFF:WALLS/' + t, '']
    wallno = {t: i + 2 for i, t in enumerate(walls)}
    tl = ['SKY1,128,128', ' _SKY1,0,0', '0', '', 'SKY2,128,128', ' _SKY2,0,0', '1', '']
    aliases = {}
    for name, (tw, th, _) in texs.items():
        if name in ('SKY1', 'SKY2'):
            continue
        partner = switch_partner(name)
        head = f'{name},{tw},{th}' + (f',{partner}' if partner in texs else '')
        if name in wallno:
            tl += [head, f' {name},0,0', str(wallno[name]), '']
        else:
            img = H.compose(w, texs[name])
            cs = [pal[c] for row in img for c in row if c >= 0] or [(0, 0, 0)]
            c = tuple(sum(x[i] for x in cs) / len(cs) for i in range(3))
            tgt = min(walls, key=lambda t: H.rgb_dist(c, avg[t]))
            aliases[name] = tgt
            tl += [head, tgt, '', '']
    for d in (SRC, BIN):
        open(os.path.join(d, 'WallList'), 'w', newline='\n').write('\n'.join(wl) + '\n')
        for fn in ('TextureList', 'TextureList2'):
            open(os.path.join(d, fn), 'w', newline='\n').write('\n'.join(tl) + '\n')
    # ---- per-level wall numbering ---------------------------------------
    names_order = [n for n in texs if n not in ('SKY1', 'SKY2')]
    levels = {}
    for m, slot in zip(a.maps, doom2_monsters.MAP_SLOTS):
        used_m = map_textures(w, [m])
        lw = {t for t in used_m if t in wallno} | {aliases[n] for n in used_m if n in aliases}
        lw |= {switch_partner(t) for t in lw if switch_partner(t) in wallno}
        lw = sorted(lw)
        if len(lw) + 2 > LEVEL_WALLS:
            raise SystemExit(f'{m}: {len(lw)} walls + sky > {LEVEL_WALLS}')
        loc = {t: i + 2 for i, t in enumerate(lw)}
        ltl = tl[:8]
        for name in names_order:
            tw, th, _ = texs[name]
            partner = switch_partner(name)
            head = f'{name},{tw},{th}' + (f',{partner}' if partner in texs else '')
            if name in loc:
                ltl += [head, f' {name},0,0', str(loc[name]), '']
            else:
                tgt = aliases.get(name)
                ltl += [head, tgt if tgt in loc else lw[0], '', '']
        open(os.path.join(BIN, 'TL_' + slot), 'w', newline='\n').write('\n'.join(ltl) + '\n')
        levels[slot] = dict(map=m, walls=[0, 1] + [wallno[t] for t in lw],
                            xlat={loc[t]: loc[switch_partner(t)] for t in lw if switch_partner(t) in loc})
        print(f'{m} -> {slot}: {len(lw)} walls + sky')
    open(os.path.join(BIN, 'TL_ALL'), 'w', newline='\n').write('\n'.join(tl) + '\n')
    json.dump(levels, open(os.path.join(BIN, 'texlevels.json'), 'w'), indent=1)
    print(f'walls: {len(walls)} + sky; masked (stripped from 2-sided lines): {sorted(masked)}; '
          f'too big/not pow2 (aliased): {sorted(bad)}; {len(aliases)} other textures aliased')

    # ---- flats -----------------------------------------------------------
    flats = w.between(('F_START', 'FF_START'), ('F_END', 'FF_END'))
    fl = []
    for name, d in flats.items():
        if len(d) != 4096 or name == 'F_SKY1':
            continue
        r = sum(pal[c][0] for c in d) / 4096
        g = sum(pal[c][1] for c in d) / 4096
        b = sum(pal[c][2] for c in d) / 4096
        fl += [name, 'DOOMIFF:FLOORS/' + name, str(H.nearest_slot((r, g, b), rl)), '']
    fl += ['F_SKY1', 'DOOMIFF:FLOORS/F_SKY1', str(remap[0]), '']
    for fn in ('FLOORLIST', 'FLOORLIST2'):
        open(os.path.join(BIN, fn), 'w', newline='\n').write('\n'.join(fl) + '\n')
    print(f'flats: {len(fl) // 4}')

    # ---- images ----------------------------------------------------------
    images(fx, fork, a.wad, w, remap, rl, pal)


if __name__ == '__main__':
    main()
