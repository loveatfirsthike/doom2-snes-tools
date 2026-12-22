"""One Doom II cartridge (episode): paths, tree and generated Amiga jobs.

env D2_EPISODE picks the cartridge (doom2_monsters.EPISODE). Commands:
  env    print shell assignments: FX (tree, relative), WAD, ROM, SLOTS
  tree   create the episode's working tree as a copy of the DOOM-FX community fork when it doesn't exist yet
         (the fork itself is never changed; the build's scripts patch the copy)
  jobs   write build/doom2/jobs/e<N>_art.job (MKTEX, RIPDOOM per slot, title/menu/score art) and
         e<N>_levels.job (RIPDOOM per slot only)

usage: D2_EPISODE=2 py -I tools/doom2/doom2_cart.py env|tree|jobs
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doom2_cast as cast  # noqa: E402
import doom2_monsters as dm  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
JOBS = os.path.join(ROOT, 'build', 'doom2', 'jobs')


def rel(p):
    return os.path.relpath(p, ROOT).replace('\\', '/')


def rip_lines():
    out = []
    for slot in dm.MAP_SLOTS:
        out += [f'Copy TL_{slot} TO TextureList', f'RIPDOOM -LDOOMDATA:LEVELS/{slot} -ORLLEV:{slot} -H']
    return out + ['Copy TL_ALL TO TextureList']


def jobs():
    os.makedirs(JOBS, exist_ok=True)
    head = ['CD HD:source', 'Execute setuprl', 'CD RL:binaries']
    art = ([f'; Doom II cartridge {dm.EPISODE} ({dm.EPISODE_TITLES[dm.EPISODE]}): textures, levels, title/menu/score art',
            ] + head + ['Copy TL_ALL TO TextureList', 'mktex -v -1'] + rip_lines() +
           ['Echo "@@RIP-DONE"', 'CD HD:source'] +
           [f'Execute RL:make/art/{n}' for n in ('Title', 'MainMenu', 'CheatMenu', 'LevelMenu', 'ScoreE1')] +
           (cast.JOB_LINES if dm.ICON else []) + ['Echo "@@ART-DONE"', f'List RLLEV:{dm.MAP_SLOTS[-1]}'])
    lv = [f'; Doom II cartridge {dm.EPISODE}: levels only (RIPDOOM per slot)'] + head + rip_lines() + \
         ['Echo "@@RIP-DONE"', f'List RLLEV:{dm.MAP_SLOTS[-1]}']
    menus = [f'Execute RL:make/art/{n}' for n in ('MainMenu', 'CheatMenu', 'LevelMenu')]
    up = lv[:-1] + ['CD HD:source'] + menus + ['Echo "@@ART-DONE"', lv[-1]]
    for name, lines in (('art', art), ('levels', lv), ('update', up)):
        p = os.path.join(JOBS, f'e{dm.EPISODE}_{name}.job')
        open(p, 'w', newline='\n').write('\n'.join(lines) + '\n')
        print('wrote', rel(p))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'env'
    if cmd == 'env':
        print(f"FX='{rel(dm.FX)}'; WAD='{rel(dm.WAD)}'; ROM='{rel(dm.ROM)}'; SLOTS='{' '.join(dm.MAP_SLOTS)}'")
    elif cmd == 'tree':
        if os.path.isdir(dm.FX):
            print('tree exists:', rel(dm.FX))
        else:
            fork = os.path.join(ROOT, 'DOOM-FX-master', 'DOOM-FX-master_community_fork')
            if not os.path.isdir(os.path.join(fork, 'HD', 'source')):
                raise SystemExit(f'{fork}: the DOOM-FX community fork is missing (see README.md)')
            shutil.copytree(fork, dm.FX, ignore=shutil.ignore_patterns('01-prereqs', '02-extra-tools', '03-guides'))
            print('created', rel(dm.FX), 'from the DOOM-FX fork')
    elif cmd == 'jobs':
        jobs()
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
