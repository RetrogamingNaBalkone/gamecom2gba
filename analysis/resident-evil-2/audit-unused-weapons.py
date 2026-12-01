"""Probe unused inventory entries in the verified US cartridge (Tigerbyte).

Items are injected into RAM; all subsequent inventory actions use normal input.
No patched cartridge or generated assets are retained. --evidence saves LCDs.
"""
import argparse
import ctypes as c
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/resident-evil-2/reference'))
from capture import KEYS, png, staging_directory, unpack

WRAPPER = r'''
#include "sys/gcsystem.h"
#include "sys/ppu.h"
static gcsystem_t gc;
static uint8_t lcd[32000];
int boot(const char *a,const char *b,const char *cart) {
    gcsystem_init(&gc);
    if(gcsystem_load_internal(&gc,a)||gcsystem_load_external(&gc,b)||gcsystem_load_cart(&gc,cart)) return 0;
    gcsystem_reset(&gc);return 1;
}
uint8_t *step(unsigned n,unsigned p0,unsigned p1,unsigned p2,int col,int row) {
    gcbus_set_buttons(&gc.bus,p0,p1,p2);
    for(int i=0;i<13;i++) gcbus_set_touch(&gc.bus,i,i==col?1u<<row:0);
    for(unsigned i=0;i<n;i++) gcsystem_run_frame(&gc);
    return gc.bus.ram;
}
uint8_t *screen(void) { gc_render_shades(&gc.bus,lcd);return lcd; }
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--evidence', type=Path)
    args = ap.parse_args()
    spec = importlib.util.spec_from_file_location('cartridge', Path(__file__).with_name('import-cartridge.py'))
    cart = importlib.util.module_from_spec(spec); spec.loader.exec_module(cart)
    image = cart.cartridge(ROOT/'originals/resident-evil-2/Resident Evil 2 (USA).zip')
    def word(p): return int.from_bytes(image[p:p+2], 'big')
    def address(bank, cpu): return bank*8192+(cpu & 8191)
    pickups = {}
    for area, count in enumerate((33, 76, 41, 43, 112, 78, 37)):
        directory = address(0x29, word(address(0x29, 0x9236)+2*area))
        for camera in range(count):
            p = address(0x29, word(directory+2*camera))
            while word(p) != 255:
                pickups.setdefault(image[p+3], []).append((area, camera, p))
                p += 11
    print('Ground-item IDs:', ' '.join(f'{i:02X}' for i in sorted(pickups)), flush=True)
    assert not {4, 5, 10, 8, 15}.intersection(pickups)
    assert image[0x68b8d:0x68b91] == bytes((1, 2, 3, 13))
    source = Path(os.environ['LOCALAPPDATA'])/'Programs/Tigerbyte/src'
    parent = ROOT/'build/resident-evil-2'
    if args.evidence: args.evidence.mkdir(parents=True, exist_ok=True)
    with staging_directory(parent) as stage:
        wrapper = stage/'probe.c'; wrapper.write_text(WRAPPER)
        dll = stage/'probe.dll'
        subprocess.run(['zig', 'cc', '-shared', '-O2', '-I', str(source), str(wrapper),
                        *map(str, sorted((source/'cpu').glob('*.c'))),
                        *map(str, sorted((source/'sys').glob('*.c'))), '-o', str(dll)], check=True,
                       env=dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(ROOT/'build/zig-cache')))
        paths = []
        for role, digest in [('Internal', '03368237e8fed4a8724f3b4a1596cf4b17c96d33'),
                             ('External', '97f782e72d738f4d7b861363266bf46b438d9b50')]:
            path = stage/role
            unpack(ROOT/f'originals/[BIOS] Tiger Game.com (USA) ({role}).zip', 'sha1', digest, path)
            paths.append(os.fsencode(path))
        path = stage/'cart'; path.write_bytes(image); paths.append(os.fsencode(path))
        lib = c.CDLL(str(dll)); lib.step.restype = lib.screen.restype = c.POINTER(c.c_uint8)
        def step(n=1, *keys, col=-1, row=0):
            ports = [255]*3
            for key in keys:
                port, mask = KEYS[key]; ports[port] &= ~mask
            p = lib.step(n, *ports, col, row)
            return (c.c_uint8*65536).from_address(c.addressof(p.contents))
        def touch(col, row):
            step(8, col=col, row=row); return step(30)
        def snapshot(name):
            if args.evidence: (args.evidence/(name+'.png')).write_bytes(png(bytes(lib.screen()[:32000])))
        results = []
        try:
            for item in (2, 3, 4, 5, 10, 8, 15):
                assert lib.boot(*paths)
                step(1200); touch(2, 2); step(2400); step(8, 'A'); step(120); step(8, 'A'); r = step(46)
                assert r[0x268] == 1, 'Expected cold-start handgun'
                r[0x263] = item
                step(10, 'D'); step(40)
                touch(11, 3); touch(11, 3); snapshot(f'{item:02x}-commands')
                touch(7, 3); snapshot(f'{item:02x}-use')
                touch(6, 9); r = step(40); snapshot(f'{item:02x}-result')
                row = dict(item=item, equipped=r[0x268], weapon_class=r[0x239],
                           loaded=r[0x295], handgun_reserve=r[0x296], shotgun_reserve=r[0x297],
                           panel=r[0x261], command=r[0x26b])
                results.append(row); print(json.dumps(row), flush=True)
                if item in (4, 5, 10, 8, 15):
                    touch(11, 3); touch(11, 3); touch(7, 4)
                    snapshot(f'{item:02x}-description')
                    # Check direct RAM equipment too: the normal aim dispatcher
                    # at 23:6266 rejects all item IDs greater than three.
                    step(10, 'D'); r = step(40)
                    r[0x268] = item
                    before = r[0x295]
                    step(8, 'C'); step(100); step(8, 'A'); r = step(100)
                    snapshot(f'{item:02x}-forced-aim')
                    row['forced_aim_flag'] = bool(r[0x28b] & 4)
                    row['forced_loaded'] = r[0x295]
                    assert not row['forced_aim_flag'] and row['forced_loaded'] == before, row
        finally:
            c.windll.kernel32.FreeLibrary(c.c_void_p(lib._handle))
        assert [x['equipped'] for x in results] == [2, 3, 1, 1, 1, 1, 1], results
        if args.evidence: (args.evidence/'results.json').write_text(json.dumps(results, indent=2))


if __name__ == '__main__': main()
