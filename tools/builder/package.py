#!/usr/bin/env python3
"""Put the Doom II SNES Builder together as a zip for the Releases page. Run from the repository's root:

  py tools/builder/package.py [--gcc C:/msys64/mingw64/bin]      -> build/builder/Doom-II-SNES-Builder.zip

Needs MinGW-w64 (gcc, windres), and a Python with numpy, scipy, pillow and networkx: that Python goes into the zip,
without the parts the build doesn't use. No game data: everything comes from tools/ and Python.
"""
import argparse
import os
import shutil
import subprocess
import sys
import zipfile

NAME = 'Doom II SNES Builder'
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, 'build', 'builder')
TOP = os.path.join(OUT, NAME)
NO_LIB = {'test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', 'site-packages', '__pycache__', 'venv', 'pydoc_data'}
NO_DLL = ('_tkinter', 'tcl', 'tk', 'libtommath', 'python.cat', 'zlib1')
PACKAGES = ('numpy', 'scipy', 'PIL', 'networkx')
GAME = ('.wad', '.sfc', '.smc', '.pk3', '.lbm', '.png', '.jpg', '.rom', '.adf')         # never in tools/ (but our own splash_*.png)


def icon(path):
    """An own little picture: a grey cartridge with a red label and a II."""
    from PIL import Image, ImageDraw
    im = Image.new('RGBA', (256, 256))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((20, 28, 236, 228), 22, (176, 176, 186), (84, 84, 96), 8)
    d.rectangle((60, 208, 196, 232), (84, 84, 96))
    d.rounded_rectangle((52, 56, 204, 176), 10, (150, 24, 20), (70, 8, 8), 6)
    for x in (92, 140):
        d.rectangle((x, 78, x + 24, 154), (250, 214, 90))
        d.rectangle((x - 9, 74, x + 33, 88), (250, 214, 90))
        d.rectangle((x - 9, 144, x + 33, 158), (250, 214, 90))
    im.save(path, sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])


def copy(src, dst, skip=lambda d, n: False):
    shutil.copytree(src, dst, ignore=lambda d, ns: [n for n in ns if n == '__pycache__' or n.endswith('.pyc') or skip(d, n)])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--gcc', default='C:/msys64/mingw64/bin')
    a = ap.parse_args()
    if os.path.isdir(TOP):
        raise SystemExit(f'{TOP} exists already: move it away first')
    files = os.path.join(TOP, 'files')
    os.makedirs(files)
    env = dict(os.environ, PATH=a.gcc + os.pathsep + os.environ['PATH'])

    def cc(*args):
        subprocess.run([os.path.join(a.gcc, args[0] + '.exe'), *args[1:]], env=env, check=True, cwd=OUT)

    icon(os.path.join(OUT, 'builder.ico'))
    shutil.copyfile(os.path.join(HERE, 'builder.manifest'), os.path.join(OUT, 'builder.manifest'))
    with open(os.path.join(OUT, 'builder.rc'), 'w') as f:
        f.write('1 24 "builder.manifest"\n1 ICON "builder.ico"\n')
    cc('windres', 'builder.rc', '-O', 'coff', '-o', 'builder.res')
    cc('gcc', '-O2', '-Wall', '-s', '-municode', '-mwindows', '-static', '-o', os.path.join(TOP, NAME + '.exe'),
       os.path.join(HERE, 'builder.c'), 'builder.res', '-lcomctl32', '-lcomdlg32', '-lshell32', '-lole32', '-luuid', '-lgdi32')

    for t in ('doom2', 'heretic', 'amirun', 'builder'):
        copy(os.path.join(ROOT, 'tools', t), os.path.join(files, 'tools', t), lambda d, n: n.endswith('.exe'))
    bad = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(files, 'tools')) for f in fs if f.lower().endswith(GAME) and not f.startswith('splash_')]
    if bad:
        raise SystemExit(f'this must not go out: {bad}')
    cc('gcc', '-O2', '-s', '-static', '-o', os.path.join(files, 'tools', 'amirun', 'amirun.exe'),
       os.path.join(ROOT, 'tools', 'amirun', 'amirun.c'), '-lm')

    py, src = os.path.join(files, 'python'), sys.base_prefix
    os.makedirs(py)
    for f in os.listdir(src):
        if f.lower().endswith('.dll') or f == 'python.exe':
            shutil.copyfile(os.path.join(src, f), os.path.join(py, f))
    copy(os.path.join(src, 'DLLs'), os.path.join(py, 'DLLs'), lambda d, n: n.lower().startswith(NO_DLL) or n.startswith('_test'))
    lib = os.path.join(src, 'Lib')
    copy(lib, os.path.join(py, 'Lib'), lambda d, n: d == lib and n in NO_LIB)
    import networkx
    site = os.path.dirname(os.path.dirname(networkx.__file__))
    lic = os.path.join(TOP, 'Licenses')
    os.makedirs(lic)
    shutil.copyfile(os.path.join(src, 'LICENSE.txt'), os.path.join(lic, 'Python.txt'))
    shutil.copyfile(os.path.join(ROOT, 'LICENSE'), os.path.join(lic, 'Doom II SNES tools (GPL v3).txt'))
    for n in os.listdir(site):
        base = n.split('-')[0].split('.')[0]
        if n.endswith('.whl') or (base not in PACKAGES and base.lower() != 'pillow'):
            continue
        copy(os.path.join(site, n), os.path.join(py, 'Lib', 'site-packages', n),
             lambda d, x: x in ('tests', 'testing', 'include') and 'numpy' not in d or x == 'tests' or x.endswith(('.lib', '.pyi')))
        if n.endswith('.dist-info'):
            for d, _, fs in os.walk(os.path.join(site, n)):
                for f in fs:
                    if f.upper().startswith(('LICENSE', 'LICENCE', 'COPYING')):
                        shutil.copyfile(os.path.join(d, f), os.path.join(lic, f'{base} - {f}' + ('' if f.endswith('.txt') else '.txt')))
    shutil.copyfile(os.path.join(HERE, 'READ_ME.txt'), os.path.join(TOP, 'READ ME.txt'))
    for d in ('CHANGES.md', 'COMPROMISES.md', 'CREDITS.md'):
        shutil.copyfile(os.path.join(ROOT, d), os.path.join(files, d))

    out = os.path.join(OUT, NAME.replace(' ', '-') + '.zip')
    n = 0
    with zipfile.ZipFile(out + '.part', 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for d, _, fs in os.walk(TOP):
            for f in fs:
                p = os.path.join(d, f)
                z.write(p, os.path.relpath(p, OUT))
                n += os.path.getsize(p)
    os.replace(out + '.part', out)
    print(f'{out}: {os.path.getsize(out) / 1e6:.0f} MB, unpacked {n / 1e6:.0f} MB')


if __name__ == '__main__':
    main()
