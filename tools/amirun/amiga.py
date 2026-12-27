"""The Amiga half of the DOOM-FX build without an Amiga: the original tools (XA, XL, XC, XG, XR, MKTEX, RIPDOOM, CUTTER)
run in amirun, and Python does what the AmigaDOS scripts, smake and ARexx did.

  py tools/amirun/amiga.py link   --fx TREE              assemble the engine, link it, write HD/compbi/RL5934.sfc
  py tools/amirun/amiga.py art    --fx TREE SLOT...      wall textures, levels, title, menus and score screen
  py tools/amirun/amiga.py levels --fx TREE SLOT...      levels only
  py tools/amirun/amiga.py cut    --fx TREE              shotgun, Super Shotgun, status bar icons
  py tools/amirun/amiga.py sounds --fx TREE              compress the sound effects table
Everything the tools print goes to TREE/amiga.log.
"""
import argparse
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(HERE, 'amirun.exe' if os.name == 'nt' else 'amirun')
JOBS = max(1, min(12, (os.cpu_count() or 4) - 2))
ASSIGNS = {'HD': 'HD', 'HD2': 'HD2', 'HD3': 'HD3', 'ACCESS': 'ACCESS', 'RL': 'HD3/REALITY', 'RLMUS': 'HD3/REALITY/MUSIC',
           'RLDOCS': 'HD3/REALITY/DOCS', 'RL2': 'HD2/REALITY2', 'RLDATA': 'HD2/REALITY2/DATA', 'RLART': 'HD2/REALITY2/ART',
           'RLSOUND': 'HD2/REALITY2/SOUNDS', 'RLLEV': 'HD2/REALITY2/LEVELS', 'RLOBJ': 'RLOBJ', 'T': 'RLOBJ', 'RAM': 'RLOBJ',
           'DOOM': 'HD2/DOOM/1.666', 'DOOM12': 'HD2/DOOM/1.2', 'DOOMIBM': 'HD2/DOOM/1.666/IBM', 'DOOMWAD': 'HD2/DOOM/1.666/WAD',
           'DOOMDATA': 'HD2/DOOM/1.666/WAD.DATA', 'DOOMIFF': 'HD2/DOOM/1.666/IFF', 'DOOMMIDI': 'HD2/DOOM/1.2/MIDI',
           'DLEV': 'HD2/DOOM/1.666/WAD.DATA/LEVELS', 'DIFF': 'HD2/DOOM/1.666/IFF'}
TOOLS = {'MKTEX': 'HD3/REALITY/binaries', 'RIPDOOM': 'HD3/REALITY/binaries', 'CUTTER': 'HD3/REALITY/CUTTER'}
ART = {'Title': 'split', 'ScoreE1': 'split', 'MainMenu': 'menu', 'CheatMenu': 'menu', 'LevelMenu': 'menu', 'StatArms': 'arms'}


class ToolError(Exception):
    pass


class Amiga:
    def __init__(self, fx, log=None):
        self.fx = os.path.abspath(fx).replace('\\', '/')
        self.lock = threading.Lock()
        os.makedirs(self.fx + '/RLOBJ', exist_ok=True)
        self.log = open(log or self.fx + '/amiga.log', 'a', encoding='latin-1', errors='replace')

    def path(self, p):
        dev, colon, rest = p.partition(':')
        return f'{self.fx}/{ASSIGNS[dev.upper()]}/{rest}' if colon else p

    def run(self, tool, *args, cwd='HD/source', check=True):
        """One Amiga program. Its output; ToolError if it stops with an error."""
        # paths relative to the program's folder: short, and safe in folders with any letters in their name
        up = '../' * len(cwd.split('/'))
        cmd = [RUNNER]
        for k, v in ASSIGNS.items():
            cmd += ['-a', f'{k}={up}{v}']
        cmd += [f'{up}{TOOLS.get(tool, "ACCESS")}/{tool}', *args]
        p = subprocess.run(cmd, cwd=f'{self.fx}/{cwd}', stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        out = p.stdout.decode('latin-1')
        with self.lock:
            self.log.write(f'> {tool} {" ".join(args)}\n{out}\n@@RC={p.returncode}\n')
            self.log.flush()
        if check and p.returncode:
            raise ToolError(f'{tool} {" ".join(args)[:80]}: result {p.returncode}\n{out[-1500:]}')
        return out

    def each(self, jobs, fn):
        """fn(job) for all jobs, several at once."""
        with concurrent.futures.ThreadPoolExecutor(JOBS) as ex:
            return list(ex.map(fn, jobs))

    # ---- smake rl, make/bin ----
    def objects(self, name):
        text = open(f'{self.fx}/HD/source/smakefile', encoding='latin-1').read()
        m = re.search(r'^%s = \\\n((?:.*\\\n)*)' % name, text, re.M)
        return [w[:-2] for w in m[1].replace('\\', ' ').split()]

    def assemble(self, name):
        obj = f'{self.fx}/RLOBJ/{name}.o'
        if os.path.exists(obj):
            os.remove(obj)
        out = self.run('XA', f'-a{name}.a', f'-oRLOBJ:{name}.o', '-s', '-c65816', check=False)
        if 'Assembly Complete' not in out or not os.path.exists(obj):
            raise ToolError(f'{name}.a: {out[-1500:]}')

    def link(self):
        src = f'{self.fx}/HD/source'
        open(src + '/SysDate', 'w', newline='\n').write('Saturday 26-Dec-26 12:00:00\n')
        names = self.objects('RL')
        self.each(names, self.assemble)
        open(f'{self.fx}/RLOBJ/link.tmp', 'w', newline='\n').write(' '.join(f'RLOBJ:{n}.o' for n in names) + '\n')
        for f in ('RL%2E', 'RL5934.sfc'):
            if os.path.exists(f'{self.fx}/RLOBJ/{f}'):
                os.remove(f'{self.fx}/RLOBJ/{f}')
        out = self.run('XL', '-u', '-w', '-x', '-y', '-z', '-s', '-kRL.bnk', '-tRL.sec', '-eRLOBJ:RL.', '-lRLOBJ:link.tmp', check=False)
        bad = re.findall(r".*(?:Can't FIT|UnDefined|Link Error|out of Range).*", out)
        if bad or 'Link Complete' not in out:
            raise ToolError('link: ' + ('\n'.join(bad[:20]) or out[-1500:]))
        self.run('XR', '-v', '-eRLOBJ:RL.', '-s$80000000', '-z$200000', '-k', '-y', '-xRLOBJ:RL5934.sfc', check=False)
        os.makedirs(f'{self.fx}/HD/compbi', exist_ok=True)
        for a, b in (('RLOBJ/RL5934.sfc', 'RL5934.sfc'), ('HD/source/RL.sec', 'RL.SEC'), ('HD/source/RL.bnk', 'RL.BNK')):
            shutil.copyfile(f'{self.fx}/{a}', f'{self.fx}/HD/compbi/{b}')

    # ---- make/art ----
    def picture(self, name):
        """One full-screen or menu picture: XG makes tiles and a map, XC compresses them (make/art/<name>)."""
        kind, art, comp = ART[name], f'RLDATA:ART/{name}', f'RLDATA:COMP/{name}'
        opts = {'split': '-ms -y0 -c8', 'menu': '-ms -q1 -s32,14 -c15', 'arms': '-ms -fn -y0 -u00 -s32,2 -c8'}[kind]
        for ext in ('def0', 'map0', 'rgb'):
            if os.path.exists(self.path(f'{art}.{ext}')):
                os.remove(self.path(f'{art}.{ext}'))
        self.run('XG', f'-pRLART:{name}', f'-d{art}', *opts.split())
        parts = {'split': ('def.0', 'def.1', 'map0', 'rgb'), 'menu': ('map0', 'def0'), 'arms': ('def0',)}[kind]
        if kind == 'split':                                     # the split command: 16 KB pieces
            data = open(self.path(art + '.def0'), 'rb').read()
            for i in range(0, len(data), 16384):
                open(self.path(f'{art}.def.{i // 16384}'), 'wb').write(data[i:i + 16384])
        for ext in parts:
            self.run('XC', '-v', f'-i{art}.{ext}', f'-o{comp}.{ext}')
        for ext in ('map0', 'rgb') if kind == 'arms' else ('rgb',) if kind == 'menu' else ():
            os.remove(self.path(f'{art}.{ext}'))

    # ---- MKTEX, RIPDOOM ----
    def textures(self):
        rip = f'{self.fx}/HD3/REALITY/binaries'
        shutil.copyfile(rip + '/TL_ALL', rip + '/TextureList')
        self.run('MKTEX', '-v', '-1', cwd='HD3/REALITY/binaries')

    def level(self, slot):
        """One map. Each gets its own folder, for the texture list RIPDOOM wants in the current one."""
        rip, tmp = f'{self.fx}/HD3/REALITY/binaries', f'RLOBJ/rip_{slot}'
        os.makedirs(f'{self.fx}/{tmp}', exist_ok=True)
        shutil.copyfile(f'{rip}/TL_{slot}', f'{self.fx}/{tmp}/TextureList')
        shutil.copyfile(f'{rip}/FloorList', f'{self.fx}/{tmp}/FloorList')
        out = self.run('RIPDOOM', f'-LDOOMDATA:LEVELS/{slot}', f'-ORLLEV:{slot}', '-H', cwd=tmp)
        m = re.search(r'OBJECTS \(.*', out)
        return f'{slot}: {m[0].strip() if m else "?"}'

    def levels(self, slots):
        print('\n'.join(self.each(slots, self.level)))

    def art(self, slots):
        self.textures()
        self.levels(slots)
        self.each(('Title', 'MainMenu', 'CheatMenu', 'LevelMenu', 'ScoreE1'), self.picture)

    # ---- the rest of doom2_build.job ----
    def cut(self):
        self.each(('CutListShotGun', 'CutListChainSaw'), lambda c: self.run('CUTTER', f'RL:CUT/{c}', cwd='HD3/REALITY'))
        self.picture('StatArms')

    def sounds(self):
        self.run('XC', '-v', '-iRLDATA:MUSIC/MUSIC_O', '-oRLDATA:MUSIC/MUSIC_O.C')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('step', choices=('link', 'art', 'levels', 'cut', 'sounds'))
    ap.add_argument('--fx', required=True)
    ap.add_argument('slots', nargs='*')
    a = ap.parse_args()
    m = Amiga(a.fx)
    try:
        getattr(m, a.step)(*([a.slots] if a.step in ('art', 'levels') else []))
    except ToolError as e:
        sys.exit(f'== {e}')


if __name__ == '__main__':
    main()
