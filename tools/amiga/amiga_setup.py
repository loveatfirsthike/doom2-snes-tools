"""Build the emulated Amiga's hard disk (amiga/) from your own Kickstart, Workbench 3.1 and SAS/C 6.50 files.

  py -I tools/amiga/amiga_setup.py --kick KICK --workbench WB --extras EX --fonts FO --locale LO --storage ST

KICK      Kickstart 3.1 (40.68) for the Amiga 4000: the .rom, or a .zip holding only it
the rest  Workbench 3.1 disk images: .adf, or a .zip holding exactly one .adf (the Install disk isn't needed)

SAS/C comes from the DOOM-FX fork (01-prereqs/sasc650.zip; --sasc for another place), UAEquit from the WinUAE
folder. Afterwards this runs "uae.py setup". SAS/C installs itself the first time a job runs.
"""
import argparse
import hashlib
import os
import shutil
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adf_extract  # noqa: E402
import uae  # noqa: E402

KICK_SHA1 = '5fe04842d04a489720f0f4bb0e46948199406f49'      # 40.68, Amiga 4000


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ('kick', 'workbench', 'extras', 'fonts', 'locale', 'storage'):
        ap.add_argument('--' + n, required=True)
    ap.add_argument('--sasc', default=os.path.join(uae.DEFAULT_TREE, '01-prereqs', 'sasc650.zip'))
    a = ap.parse_args()
    quit_ = os.path.join(uae.WINUAE_DIR, 'Amiga Programs', 'UAEquit')
    for p in (a.kick, a.workbench, a.extras, a.fonts, a.locale, a.storage, a.sasc, quit_, uae.WINUAE):
        if not os.path.isfile(p):
            raise SystemExit(f'missing: {p}')
    if os.path.exists(uae.SYSTEM):
        raise SystemExit(f'{uae.SYSTEM} exists already: move it away first')

    os.makedirs(os.path.dirname(uae.KICK), exist_ok=True)
    if zipfile.is_zipfile(a.kick):
        with zipfile.ZipFile(a.kick) as z:
            rom = z.read(z.namelist()[0])
    else:
        rom = open(a.kick, 'rb').read()
    if hashlib.sha1(rom).hexdigest() != KICK_SHA1:
        print('note: this is not the Kickstart 3.1 (40.68, A4000) this was tested with')
    with open(uae.KICK, 'wb') as f:
        f.write(rom)

    for disk, sub in ((a.workbench, ''), (a.extras, ''), (a.fonts, 'Fonts'), (a.locale, 'Locale'),
                      (a.storage, 'Storage')):
        adf_extract.extract(disk, os.path.join(uae.SYSTEM, sub) if sub else uae.SYSTEM)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(a.sasc) as z:
        adfs = {n: z.extract(n, tmp) for n in z.namelist() if n.lower().endswith('.adf')}
        for i in range(1, 7):
            p, = [p for n, p in adfs.items() if n.lower().endswith(f'disk_{i}.adf')]
            adf_extract.extract(p, os.path.join(uae.SETUP, 'sasc', f'd{i}'))
    os.makedirs(os.path.join(uae.SETUP, 'c'), exist_ok=True)
    shutil.copyfile(quit_, os.path.join(uae.SETUP, 'c', 'UAEquit'))
    uae.setup()


if __name__ == '__main__':
    main()
