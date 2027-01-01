#!/usr/bin/env python3
"""Doom II SNES Builder: the part behind the window (builder.c). Also works on its own:

  builder.py status                      what is there and what is missing
  builder.py add FILE_OR_FOLDER...       take DOOM2.WAD, the PSX Doom CE files or the DOOM-FX zip, wherever they are
  builder.py engine                      download the DOOM-FX engine from GitHub
  builder.py build 1 2 3                 build these episodes -> the ROMs folder

Lines for the window:  @item <wad|psx|engine> <ok|warn|no> <text>   @progress <0-1000> <text>   @done <text>
@error <text>   @note <text>   @browser <address> (the download failed: offer it in the web browser)
Nothing here is a copy of a game: the player brings the files, and they never leave the computer.
"""
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))                   # the folder that holds tools/
OUT = os.path.join(os.path.dirname(ROOT) if os.path.basename(ROOT) == 'files' else ROOT, 'ROMs')
WAD = os.path.join(ROOT, 'Doom II', 'DOOM2.WAD')
WAD_MD5 = '30e3c2d0350b67bfbf47271970b74b2f'
CE = os.path.join(ROOT, 'Doom II', 'PSXDOOM.CE-4.0.0')
CE_FILES = {'PSXDOOM.CE.zip': 'ca44d68af64c1e1906cd793720b7edc1db4c41a4',
            'PSXDOOM.CE.Maps.LostLevels.zip': '4069f4ea8b76703a62654e006b759989e2591ce2',
            'game_support.pk3': '54afff23b0bf08bfa99fec0990379417efb5b0d1'}
COMMIT = 'bc5ff3e33838e7c39fb16ca82fdac4c8a8620f58'
ENGINE_URL = f'https://github.com/Sunlitspace542/DOOM-FX/archive/{COMMIT}.zip'
ENGINE = os.path.join(ROOT, 'DOOM-FX-master', 'DOOM-FX-master_community_fork')
ENGINE_PARTS = ('ACCESS', 'HD', 'HD2', 'HD3')
ENGINE_SUM = '1a7a80853a5ab4972add6952ed3ec1712b165a57'
NAMES = {1: 'Doom II Episode 1 - Star Base', 2: 'Doom II Episode 2 - The City',
         3: 'Doom II Episode 3 - Return to Hell'}
SECONDS = {'Reading the PlayStation maps': 34, 'Setting up the engine': 8, 'Title and menus': 4, 'Music and sounds': 15,
           'Walls, monsters and items': 14, 'Levels': 7, 'Packing the pictures': 11, 'Converting the levels': 13,
           'Putting the cartridge together': 14}


class Problem(Exception):
    pass


class NoDownload(Exception):
    pass


def tell(kind, *words):
    print('@' + kind, *words, flush=True)


RIGHT_ONE = 'It has to be version 4.0.0, the full version. Press "Get from ModDB": the right download starts by itself.'


def digest(path, how):
    h = hashlib.new(how)
    with open(path, 'rb') as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


# ---- what is there ----
def remembered(path, how):
    """The checksum of a file taken in earlier (<file>.sum, written by take)."""
    try:
        size, value = open(path + '.sum').read().split()
        if int(size) == os.path.getsize(path):
            return value
    except (OSError, ValueError):
        pass
    value = digest(path, how)
    open(path + '.sum', 'w').write(f'{os.path.getsize(path)} {value}')
    return value


def status(say=True):
    have = {'wad': 'no', 'psx': 'no', 'engine': 'no'}
    text = {'wad': 'DOOM2.WAD: drop your own copy here', 'engine': 'DOOM-FX engine: click Download, or drop its zip here',
            'psx': 'PSX Doom CE 4.0.0: drop its folder or zip here (Episodes 2, 3)'}
    if os.path.exists(WAD):
        good = remembered(WAD, 'md5') == WAD_MD5
        have['wad'] = 'ok' if good else 'warn'
        text['wad'] = 'DOOM2.WAD: version 1.9' if good else 'DOOM2.WAD: not the 1.9 version, may not work'
    ce = [f for f in CE_FILES if os.path.exists(os.path.join(CE, f))]
    if len(ce) == len(CE_FILES):
        good = all(remembered(os.path.join(CE, f), 'sha1') == h for f, h in CE_FILES.items())
        have['psx'] = 'ok' if good else 'warn'
        text['psx'] = 'PSX Doom CE: version 4.0.0' if good else 'PSX Doom CE: not version 4.0.0, may not work'
    elif ce:
        text['psx'] = f'PSX Doom CE: {len(CE_FILES) - len(ce)} of its files missing, drop its whole folder here'
    if os.path.exists(os.path.join(ENGINE, 'complete')):
        have['engine'], text['engine'] = 'ok', 'DOOM-FX engine: ready'
    if say:
        for k in have:
            tell('item', k, have[k], text[k])
    return have


# ---- taking files in ----
def put(src, dst):
    """Copy a file (or an open one) into place; never leaves half a file behind."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if isinstance(src, str) and os.path.exists(dst) and os.path.samefile(src, dst):
        return
    with (open(src, 'rb') if isinstance(src, str) else src) as f, open(dst + '.part', 'wb') as g:
        shutil.copyfileobj(f, g, 1 << 20)
    if os.path.dirname(dst) == CE and digest(dst + '.part', 'sha1') != CE_FILES[os.path.basename(dst)]:
        os.remove(dst + '.part')                                # another version: its maps would not fit
        raise Problem('This is not the right PSX Doom CE download. ' + RIGHT_ONE)
    os.replace(dst + '.part', dst)
    if os.path.exists(dst + '.sum'):
        os.remove(dst + '.sum')


def add_wad(path):
    with open(path, 'rb') as f:
        head = f.read(4)
    if head != b'IWAD':
        raise Problem(f'{os.path.basename(path)} is an add-on, not the game itself. The builder needs DOOM2.WAD.')
    size = os.path.getsize(path)
    if digest(path, 'md5') != WAD_MD5:
        if os.path.exists(WAD):
            raise Problem(f'{os.path.basename(path)} is not Doom II version 1.9. Keeping the DOOM2.WAD you gave before.')
        if os.path.basename(path).upper() != 'DOOM2.WAD':
            raise Problem(f'{os.path.basename(path)} is another game. The builder needs DOOM2.WAD.')
        tell('note', f'This DOOM2.WAD has {size:,} bytes. The builder was made for the original version 1.9 with '
             '14,943,400 bytes; other editions, like the new re-release, are untested.')
    put(path, WAD)


def engine_top(names):
    """The folder inside a zip that holds the engine, or None."""
    for n in names:
        if n.endswith('HD3/REALITY/binaries/RIPDOOM'):
            return n[:-len('HD3/REALITY/binaries/RIPDOOM')]
    return None


def add_engine(z, top):
    part = ENGINE + '.part'
    if os.path.isdir(part):
        shutil.rmtree(part)
    files = sorted(n for n in z.namelist() if not n.endswith('/') and n[len(top):].split('/')[0] in ENGINE_PARTS
                   and n.startswith(top))
    lines = []
    for i, n in enumerate(files):
        rel = n[len(top):]
        dst = os.path.normpath(os.path.join(part, rel))
        if not dst.startswith(part + os.sep):
            raise Problem('This zip is not a DOOM-FX download.')
        data = z.read(n)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as f:
            f.write(data)
        lines.append(f'{rel} {hashlib.sha1(data).hexdigest()}\n')
        if i % 100 == 0:
            tell('progress', 1000 * i // len(files), 'Unpacking the engine')
    total = hashlib.sha1(''.join(lines).encode()).hexdigest()
    if total != ENGINE_SUM:
        shutil.rmtree(part)
        raise Problem('This is a different version of the DOOM-FX engine. The Download button gets the right one.')
    if os.path.isdir(ENGINE):
        shutil.rmtree(ENGINE)
    open(os.path.join(part, 'complete'), 'w').write(COMMIT)
    for wait in (1, 2, 4, 0):                                   # a virus scanner may still be reading the new files
        try:
            return os.rename(part, ENGINE)
        except PermissionError:
            if not wait:
                raise
            time.sleep(wait)


def add_zip(path, stream=None):
    """A zip: one of the PSX Doom CE files, the whole PSX Doom CE download, or the DOOM-FX fork. True if it was."""
    with zipfile.ZipFile(stream or path) as z:
        names = z.namelist()
        low = {n.lower(): n for n in names}
        top = engine_top(names)
        if top is not None:
            add_engine(z, top)
            return True
        kind = 'PSXDOOM.CE.zip' if 'maps/map31.wad' in low and any(n.startswith('textures/psxtc/') for n in low) else \
            'PSXDOOM.CE.Maps.LostLevels.zip' if any(n.startswith('maps/lost') for n in low) else \
            'game_support.pk3' if 'language.csv' in low and os.path.basename(path).lower() == 'game_support.pk3' else None
        found = False
        if not kind:                                            # the whole download: look one level deeper
            for f in CE_FILES:
                for n in names:
                    if n.split('/')[-1].lower() == f.lower():
                        put(z.open(n), os.path.join(CE, f))
                        found = True
            for n in names:
                if n.split('/')[-1].upper() == 'DOOM2.WAD':
                    tmp = os.path.join(ROOT, 'Doom II', 'DOOM2.WAD.new')
                    put(z.open(n), tmp)
                    try:
                        if digest(tmp, 'md5') == WAD_MD5:
                            put(tmp, WAD)
                            found = True
                    finally:
                        os.remove(tmp)
            return found
    if kind and stream is None:
        put(path, os.path.join(CE, kind))
        for f in CE_FILES:                                      # one file chosen: its neighbours come along
            near = os.path.join(os.path.dirname(os.path.abspath(path)), f)
            if f != kind and os.path.exists(near) and not os.path.exists(os.path.join(CE, f)):
                put(near, os.path.join(CE, f))
        return True
    return False


def not_this(name, names):
    """What to say about a zip with nothing in it that the builder needs"""
    if re.search(r'psx.?doom|doom.?ce|d(oom)?.?64', ' '.join([name, *names[:400]]), re.I):
        return f'{name} is not the right PSX Doom CE download. {RIGHT_ONE}'
    return f'Nothing the builder needs in {name}.'


def add(paths):
    for path in paths:
        name = os.path.basename(path.rstrip('\\/'))
        tell('progress', 0, f'Looking at {name}')
        if os.path.isdir(path):
            hits, wanted = 0, {f.lower() for f in CE_FILES} | {'doom2.wad'}
            if os.path.exists(os.path.join(path, 'HD3', 'REALITY', 'binaries', 'RIPDOOM')):
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, 'w') as z:
                    for part in ENGINE_PARTS:
                        for d, _, fs in os.walk(os.path.join(path, part)):
                            for f in fs:
                                p = os.path.join(d, f)
                                z.write(p, os.path.relpath(p, path).replace('\\', '/'))
                buf.seek(0)
                with zipfile.ZipFile(buf) as z:
                    add_engine(z, '')
                continue
            for d, ds, fs in os.walk(path):
                if os.path.relpath(d, path).count(os.sep) >= 3:
                    ds.clear()
                for f in fs:
                    if f.lower() in wanted:
                        p = os.path.join(d, f)
                        add_wad(p) if f.lower() == 'doom2.wad' else add_zip(p)
                        hits += 1
            if not hits:
                raise Problem(f'Nothing the builder needs in the folder {name}.')
            continue
        with open(path, 'rb') as f:
            magic = f.read(6)
        if magic[1:4] == b'WAD':
            add_wad(path)
        elif magic[:2] == b'PK':
            if not add_zip(path):
                with zipfile.ZipFile(path) as z:
                    raise Problem(not_this(name, z.namelist()))
        elif magic in (b"7z\xbc\xaf'\x1c", b'Rar!\x1a\x07'):
            raise Problem(f'Please unpack {name} first, then drop the unpacked folder here.')
        else:
            raise Problem(f'{name} is not something the builder needs.')


def fetch(url):
    """The file at url. Windows' own curl first: it uses Windows' certificate checks. Python's stumble over expired
    certificates that Windows keeps (seen with GitHub's download server), so they are only the second choice."""
    def told(n):                                                # GitHub doesn't say how big it is: about 22 MB
        tell('progress', min(990, n // 23000), f'Downloading the DOOM-FX engine: {n / 1e6:.0f} MB')

    def drain(f):
        buf = io.BytesIO()
        while b := f.read(1 << 18):
            buf.write(b)
            told(buf.tell())
        return buf
    why = ''
    curl = os.path.join(os.environ.get('SystemRoot', 'C:\\Windows'), 'System32', 'curl.exe')
    if os.path.exists(curl):
        with tempfile.TemporaryFile() as err:
            p = subprocess.Popen([curl, '-q', '-fsSL', '--connect-timeout', '30', '--speed-limit', '1000', '--speed-time', '60',
                                  url], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            buf = drain(p.stdout)
            if p.wait() == 0:
                return buf
            err.seek(0)
            why = err.read().decode('utf-8', 'replace').strip()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'doom2-snes-builder'}), timeout=60) as r:
            return drain(r)
    except OSError as e:
        with open(os.path.join(ROOT, 'error.log'), 'w', encoding='utf-8') as f:
            f.write(f'{url}\n{why}\n{e}\n')
        raise NoDownload


def get_engine():
    tell('progress', 0, 'Downloading the DOOM-FX engine from GitHub')
    buf = fetch(ENGINE_URL)
    buf.seek(0)
    if not zipfile.is_zipfile(buf):
        raise Problem('GitHub sent something that is not the engine. Please try again later.')
    with zipfile.ZipFile(buf) as z:
        top = engine_top(z.namelist())
        if top is None:
            raise Problem('GitHub sent something that is not the engine. Please try again later.')
        add_engine(z, top)


# ---- building ----
def build(eps):
    if os.path.basename(ROOT) != 'files':                       # it starts from fresh trees: never in a working copy
        raise Problem('This only builds in the packaged builder. In the repository use tools/doom2/build.py.')
    have = status(say=False)
    if have['wad'] == 'no':
        raise Problem('DOOM2.WAD is still missing.')
    if have['engine'] == 'no':
        raise Problem('The DOOM-FX engine is still missing.')
    if have['psx'] == 'no' and set(eps) - {1}:
        raise Problem('Episodes 2 and 3 need the PSX Doom CE files.')
    if len(ROOT) > 140:
        raise Problem('This folder is too deep for Windows. Please move the builder to a shorter place, such as C:\\Doom2SNES.')
    if shutil.disk_usage(ROOT).free < 1_500_000_000:
        raise Problem('Please free some disk space first: the builder needs about 1.5 GB while it works.')
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'doom2'))
    import build as b
    os.chdir(ROOT)
    os.makedirs(OUT, exist_ok=True)
    parts = [(e, s) for e in eps for s in SECONDS if e != 1 or not s.startswith('Reading')]
    total = sum(SECONDS[s] for _, s in parts)
    t = time.time()
    for e in eps:
        def say(s, e=e):
            if (e, s) in parts:
                done = sum(SECONDS[x] for _, x in parts[:parts.index((e, s))])
                tell('progress', 1000 * done // total, f'Episode {e}: {s}')
        try:
            made = b.build(e, f'build/doom2/builder_e{e}.sfc', say, fresh=True)
        except (b.StepError, b.amiga.ToolError) as x:
            raise Problem(f'Episode {e} could not be built: {str(x).strip().splitlines()[-1][:300]} '
                          f'(details: {os.path.join(ROOT, "build", "doom2")}, build_e{e}_floors.log and amiga_e{e}_floors.log)')
        shutil.move(made, os.path.join(OUT, NAMES[e] + '.sfc'))
        shutil.rmtree(b_tree(e), ignore_errors=True)            # 60 MB of leftovers
    n = len(eps)
    tell('done', f'{"The ROM is" if n == 1 else f"All {n} ROMs are"} ready ({(time.time() - t) / 60:.0f} min). Have fun!')


def b_tree(ep):
    return os.path.join(ROOT, 'doom2-fx-floors' if ep == 1 else f'doom2-fx-e{ep}-floors')


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else ''), sys.argv[2:]
    try:
        if cmd == 'add' and args:
            add(args)
        elif cmd == 'engine':
            get_engine()
        elif cmd == 'build' and args and set(args) <= {'1', '2', '3'}:
            build(sorted({int(a) for a in args}))
        elif cmd != 'status':
            sys.exit(__doc__)
    except Problem as e:
        status()
        tell('error', e)
        sys.exit(1)
    except NoDownload:
        status()
        tell('browser', ENGINE_URL)
        sys.exit(1)
    except PermissionError as e:
        status()
        tell('error', f'Windows does not let the builder write or read {e.filename}. Is it open in another program, or is '
             'the builder in a protected folder?')
        sys.exit(1)
    except Exception as e:                                      # a bug: say so, with the details in a file
        with open(os.path.join(ROOT, 'error.log'), 'w', encoding='utf-8') as f:
            f.write(traceback.format_exc())
        status()
        tell('error', f'Something unexpected went wrong: {type(e).__name__}: {e} (details in {os.path.join(ROOT, "error.log")})')
        sys.exit(1)
    status()


if __name__ == '__main__':
    main()
