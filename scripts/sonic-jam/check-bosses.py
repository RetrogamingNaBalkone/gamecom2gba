"""Compare native boss passes with Tigerbyte from identical diagnostic RAM.

This is a diagnostic, not a cold-boot progression acceptance route. The original
is placed at each arena; every pass's input RAM is then given to the actual
native enemies_update implementation. Temporary binaries and raw RAM are removed
unless --keep is requested. The original cartridge is verified before use.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis/sonic-jam"))
from cartridge import DEFAULT_CART, read_cartridge
spec = importlib.util.spec_from_file_location("sonic_capture", ROOT / "scripts/sonic-jam/reference/capture.py")
cap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cap)

HOOK = r'''
    /* Explicit diagnostic: hold the camera at the selected boss arena. */
    static FILE *boss_pairs;
    static unsigned boss_pass;
    static const char *boss_level;
    static int boss_configured;
    if (!boss_configured) { boss_level = getenv("CAPTURE_BOSS_LEVEL"); boss_configured = 1; }
    if (boss_level && bank == 0x26 && pc == 0x602e) {
        unsigned lev = strtoul(boss_level, NULL, 16);
        uint8_t *d = machine.bus.ram;
        const uint8_t *t = machine.bus.cart + (0x2b << 13);
        unsigned table = (t[0x8c + 2 * lev] << 8 | t[0x8d + 2 * lev]) & 0x1fff;
        unsigned start = t[table] << 8 | t[table + 1];
        unsigned ax = t[table + 12] << 8 | t[table + 13];
        unsigned ay = t[table + 10] << 8 | t[table + 11];
        unsigned cx = (ax + start) & 0xffff, cy = (ay - 80) & 0xffff;
        if (!boss_pairs) boss_pairs = fopen(getenv("CAPTURE_BOSS_PAIRS"), "wb");
        if (!boss_pass) {
            memcpy(d + 0x27c, t, 0x36);
            memset(d + 0x2c8, 0, 0x1b);
            d[0x29e] = d[0x29f] = 0;
        }
        d[0xde] = lev;
        if (lev == 2) { cx = 0x2100; d[0x20a] |= 2; }
        d[0xf8] = cx >> 8; d[0xf9] = cx;
        d[0xfa] = cy >> 8; d[0xfb] = cy;
        d[0xfc] = (cx + 100) >> 8; d[0xfd] = cx + 100;
        d[0xfe] = (cy + 80) >> 8; d[0xff] = cy + 80;
        d[0xe8] = 100; d[0xe9] = 80; d[0xed] |= 0x10;
        fwrite(d, 1, 0x400, boss_pairs);
    }
    if (boss_level && boss_pairs && bank == 0x20 && pc == 0x4d68) {
        fwrite(machine.bus.ram, 1, 0x400, boss_pairs);
        ++boss_pass;
    }
'''

HOST = r'''
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "player.h"
#include "enemies.h"
#include "sonic.h"
struct Shared shared;
const uint8_t *cart_banks;
void sonic_sound(unsigned n) { (void)n; }
void video_sprite(unsigned a,int b,int c,unsigned d,unsigned e) { (void)a;(void)b;(void)c;(void)d;(void)e; }
int main(int argc,char **argv) {
    if(argc!=4)return 2;
    FILE *cart=fopen(argv[1],"rb"),*input=fopen(argv[2],"rb"),*output=fopen(argv[3],"wb");
    if(!cart||!input||!output)return 3;
    uint8_t *banks=malloc(16*0x2000),pair[0x800];
    if(fread(banks,1,16*0x2000,cart)!=16*0x2000)return 4;
    cart_banks=banks;
    while(fread(pair,1,sizeof pair,input)==sizeof pair) {
        memcpy(ram,pair,0x400);
        world_clear(); enemies_update();
        fwrite(ram,1,0x400,output);
    }
    fclose(cart);fclose(input);fclose(output);free(banks);return 0;
}
'''

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--levels',default='00,01,02,03,04,05,06,07,08,09,0a,0b')
    p.add_argument('--periods',type=int,default=4000)
    p.add_argument('--min-passes',type=int,default=64)
    p.add_argument('--report',type=Path,default=ROOT/'build/sonic-jam/boss-pass-report.json')
    p.add_argument('--keep',action='store_true')
    a=p.parse_args()
    image=read_cartridge(DEFAULT_CART)
    parent=ROOT/'build/sonic-jam'
    levels=[int(x,16)for x in a.levels.split(',')]
    if not levels or any(x < 0 or x >= 12 for x in levels):
        p.error('--levels must contain cartridge level IDs00..0b')
    result=[]
    with cap.staging_directory(parent) as stage:
        src=stage/'boss-capture.c'
        src.write_text((ROOT/'scripts/sonic-jam/reference/capture.c').read_text().replace('    const uint8_t *regs =',HOOK+'\n    const uint8_t *regs ='))
        cap.__file__=str(src.with_suffix('.py'))
        zig=os.environ.get('ZIG_EXE')or'zig'
        exe=cap.build(stage,Path(os.environ['LOCALAPPDATA'])/'Programs/Tigerbyte/src',zig)
        host=stage/'boss-host.c';host.write_text(HOST)
        hostexe=stage/'boss-host.exe'
        subprocess.run([zig,'cc','-O2','-I'+str(ROOT/'gba/sonic-jam'),str(host),str(ROOT/'gba/sonic-jam/boss.c'),str(ROOT/'gba/sonic-jam/enemies.c'),'-o',str(hostexe)],check=True,env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(ROOT/'build/zig-cache')))
        cart=stage/'cart.tgc';cart.write_bytes(image)
        tables=stage/'tables.bin';tables.write_bytes(image[0x20<<13:0x30<<13])
        bios=[]
        for role,digest in [('Internal','03368237e8fed4a8724f3b4a1596cf4b17c96d33'),('External','97f782e72d738f4d7b861363266bf46b438d9b50')]:
            path=stage/(role+'.bin');cap.unpack(ROOT/f'originals/[BIOS] Tiger Game.com (USA) ({role}).zip','sha1',digest,path);bios.append(path)
        # Ordinary cold-boot input to stage entry; arena placement is explicitly diagnostic.
        lines=(ROOT/'scripts/sonic-jam/reference/sonic3.txt').read_text().splitlines()
        before=lines[:next(i for i,s in enumerate(lines)if'RIGHT'in s.upper().split())]
        tape_file=stage/'boss.txt';tape_file.write_text('\n'.join(before+[f'{a.periods} input']))
        tape,_=cap.decode_tape(tape_file,checkpoints_only=True)
        for lev in levels:
            pairs=stage/f'{lev:02x}-pairs.bin';actual=stage/f'{lev:02x}-native.bin'
            files=[stage/name for name in ['coverage.bin','reads.bin','functions.csv','state.csv','dma.csv','sound.csv','events.csv','updates.csv']]
            files[3] = files[4] = '-'
            env=dict(os.environ,CAPTURE_BOSS_LEVEL=f'{lev:x}',CAPTURE_BOSS_PAIRS=str(pairs))
            subprocess.run([exe,*bios,cart,*files],input=tape,stdout=subprocess.DEVNULL,check=True,env=env)
            subprocess.run([hostexe,tables,pairs,actual],check=True)
            refs=pairs.read_bytes();port=actual.read_bytes();count=len(refs)//0x800;diff=[];active=0
            for n in range(count):
                r=refs[n*0x800+0x400:n*0x800+0x800];v=port[n*0x400:n*0x400+0x400]
                active+=bool(r[0x29e]&0x20)
                # Volatile registers, BIOS state and the 03C0-03FF stack
                # are excluded; compare all persistent game RAM and player motion.
                ranges=list(range(0x200,0x3c0))+list(range(0xe0,0xf0))+[0xdd]
                changes=[f'{i:04x}:{r[i]:02x}/{v[i]:02x}'for i in ranges if r[i]!=v[i]]
                if changes:diff.append({'pass':n+1,'differences':changes})
            valid = count >= a.min_passes and active > 0 and len(refs) % 0x800 == 0 and len(port) == count * 0x400
            item={'level':f'{lev:02x}','passes':count,'active_boss_passes':active,'mismatching_passes':len(diff),'first_mismatch':diff[0]if diff else None,'incomplete_record':len(refs)%0x800,'valid':valid}
            result.append(item);print(json.dumps(item),flush=True)
            if a.keep:
                keep=parent/'boss-passes'/f'{lev:02x}';keep.mkdir(parents=True,exist_ok=True)
                import shutil
                for f in [pairs,actual]:shutil.copy2(f,keep/f.name)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps({'diagnostic':'injected arena; same RAM at each native/original enemy pass','results':result},indent=2)+'\n')
    return int(any(not item['valid'] or item['mismatching_passes'] for item in result))

if __name__=='__main__':sys.exit(main())
