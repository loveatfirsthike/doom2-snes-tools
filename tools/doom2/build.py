#!/usr/bin/env python3
"""Build a Doom II cartridge from scratch without an Amiga: the same steps as build_cart.sh, with tools/amirun
in place of WinUAE. Run from the project root:

  py tools/doom2/build.py 1              Episode 1: Star Base       -> build/doom2/DOOM2_E1.sfc
  py tools/doom2/build.py 2 -o my.sfc    Episode 2: The City
  py tools/doom2/build.py 3              Episode 3: Return to Hell
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'amirun'))
import amiga  # noqa: E402

FORK = 'DOOM-FX-master/DOOM-FX-master_community_fork'


class StepError(Exception):
    pass


def build(ep, rom=None, say=print, fresh=False, edits='art_edits', floors=True):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('PYTHON')}
    env.update(D2_EPISODE=str(ep), PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8', PYTHONHASHSEED='0')   # same ROM every time
    tag = ''
    if floors:                                                  # a tree of its own, made anew every time
        env['D2_FX'], tag = 'doom2-fx-floors' if ep == 1 else f'doom2-fx-e{ep}-floors', '_floors'
        fresh = True
    os.makedirs('build/doom2', exist_ok=True)
    log = open(f'build/doom2/build_e{ep}{tag}.log', 'w', encoding='utf-8')

    def py(script, *args):
        t = time.time()
        p = subprocess.run([sys.executable, '-P', '-s', f'tools/{script}', *args], env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        out = p.stdout.decode('utf-8', 'replace').replace('\r', '')
        log.write(f'> {script} {" ".join(args)}  ({time.time() - t:.1f} s)\n{out}\n')
        log.flush()
        if p.returncode:
            raise StepError(f'{script} stopped:\n{out[-2000:]}')
        return out

    if ep != 1:
        say('Reading the PlayStation maps')
        py('doom2/doom2_psx.py', 'build', '--episode', str(ep))
    cfg = dict(l.split('=', 1) for l in py('doom2/doom2_cart.py', 'env').split(';') if '=' in l)
    cfg = {k.strip(): v.strip().strip('"\'') for k, v in cfg.items()}
    fx, wad, slots = cfg['FX'], cfg['WAD'], cfg['SLOTS'].split()
    rom = rom or cfg['ROM']
    if fresh and os.path.isdir(fx):
        shutil.rmtree(fx)
    say('Setting up the engine')
    py('doom2/doom2_cart.py', 'tree')
    py('doom2/doom2_cart.py', 'jobs')
    f = ('--fx', fx)
    py('doom2/doom2_intermission.py', wad, *f, '--patch-asm')    # doom2_engine.py builds on its patches
    py('doom2/doom2_engine.py', *f)
    py('doom2/doom2_cheats.py', *f, '--patch-asm')
    if floors:
        py('doom2/doom2_floors.py', 'menu')
    say('Title and menus')
    py('doom2/doom2_title.py', wad, *f, '--fork', FORK)
    say('Music and sounds')
    py('doom2/doom2_music.py', wad, '--out', f'build/doom2/music_e{ep}', '--install', fx)
    py('doom2/doom2_sfx.py', wad, '--install', fx)
    say('Walls, monsters and items')
    py('doom2/doom2_art.py', wad, *f, '--fork', FORK)
    if floors:
        py('doom2/doom2_floors.py', 'codes')
    py('doom2/doom2_ssg.py', wad, *f, '--fork', FORK)
    py('doom2/doom2_cast.py', *f, '--edits', f'{edits}/D3')
    say('Levels')
    py('doom2/doom2_levels.py', wad, *f)
    say('Packing the pictures')
    py('doom2/mkwall.py', *f, 'both', '--edits', f'{edits}/D{ep}')
    m = amiga.Amiga(fx, f'build/doom2/amiga_e{ep}{tag}.log')
    say('Converting the levels')
    m.art(slots)
    if ep == 3:                                                 # the cast call's background
        for n in ('CastBG.def.0', 'CastBG.def.1', 'CastMap'):
            m.run('XC', '-v', f'-iRLDATA:ART/{n}', f'-oRLDATA:COMP/{n}')
    py('doom2/doom2_check.py')
    py('heretic/heretic_skyfix.py', *f)
    py('doom2/doom2_textab.py', *f)
    skip = set(slots) | {'E2M2', 'E2M5', 'E2M7', 'E3M5'}        # disabled slots hold stale files
    retail = sorted(d for d in os.listdir(f'{fx}/HD2/REALITY2/LEVELS')
                    if d not in skip and os.path.isdir(f'{fx}/HD2/REALITY2/LEVELS/{d}'))
    py('doom2/doom2_objfix.py', *f, '--shift-only', *retail)
    py('doom2/doom2_tight.py', *f)
    py('doom2/doom2_splash.py', *f)
    if floors:
        py('doom2/doom2_floors.py', 'code')
    say('Putting the cartridge together')
    m.cut()
    m.sounds()
    m.link()
    shutil.copyfile(f'{fx}/HD/compbi/RL5934.sfc', rom)
    return rom


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('episode', type=int, choices=(1, 2, 3))
    ap.add_argument('-o', '--rom')
    ap.add_argument('--fresh', action='store_true', help='start from an untouched copy of the DOOM-FX fork')
    ap.add_argument('--edits', default='art_edits', help='folder with the pictures saved by the art editor')
    ap.add_argument('--plain-floors', action='store_true', help='one colour for each floor and ceiling, as in SNES Doom')
    a = ap.parse_args()
    t = time.time()

    def say(s):
        print(f'[{time.time() - t:5.0f} s] {s}', flush=True)
    try:
        say('Done: ' + build(a.episode, a.rom, say, a.fresh, a.edits, not a.plain_floors))
    except (StepError, amiga.ToolError) as e:
        sys.exit(f'== {e}')


if __name__ == '__main__':
    main()
