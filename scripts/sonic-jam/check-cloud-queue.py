"""Compare bulk boss cloud submission with the original single-sprite API.

Exercises signed-coordinate wrap, LCD margins, palettes, flips and a nearly
full sprite list. Temporary host source/executable are always removed.
"""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/resident-evil-2/reference"))
from capture import staging_directory

HOST = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "enemies.c"
struct Shared shared;
const uint8_t *cart_banks;
void sonic_sound(unsigned n) { (void)n; }
void video_sprite(unsigned a,int b,int c,unsigned d,unsigned e) {
    (void)a;(void)b;(void)c;(void)d;(void)e;
}
int main(void) {
    const uint8_t points[]={255,255,128,0,0,0,0,64,127,0,255,255,1,0,1,127,255,0,128,0,0,255,128,255};
    const unsigned descriptors[]={0x8b2c,0x8a1e,0x8db1,0x83c5,0x8a69}, palettes[]={0xe4,0x90,0x40,0};
    const int positions[]={-32768,-129,-128,-127,0,64,200,264,265,32767,65535,65536};
    const int cameras[]={-32768,-20,0,8000,32767};
    struct Sprite expected[128]; unsigned cases=0;
    for(unsigned di=0;di<5;++di) for(unsigned pi=0;pi<4;++pi) for(unsigned flip=0;flip<4;++flip)
    for(unsigned xi=0;xi<12;++xi) for(unsigned yi=0;yi<12;++yi) for(unsigned ci=0;ci<5;++ci)
    for(unsigned cap=0;cap<3;++cap) {
        unsigned initial=cap==0?0:cap==1?127:128, desc=descriptors[di];
        int cx=cameras[ci],cy=cameras[(ci+1)%5];
        ram[0xf8]=(uint8_t)(cx>>8);ram[0xf9]=(uint8_t)cx;
        ram[0xfa]=(uint8_t)(cy>>8);ram[0xfb]=(uint8_t)cy;
        memset(sprites,0,sizeof sprites);world_clear();sprite_count[LAYER_ENEMIES]=initial;
        for(unsigned i=0;i<8;++i) {
            /* Descriptor order of 26:7FCB, as used by 26:7A02. */
            switch(desc) {
            case 0x8b2c:desc=0x8a1e;break;case 0x8a1e:desc=0x8db1;break;
            case 0x8db1:desc=0x83c5;break;case 0x83c5:desc=0x8b2c;break;
            }
            const uint8_t *p=points+i*3;
            world_sprite_shade(LAYER_ENEMIES,desc,
                (int16_t)(positions[xi]+(p[0]<<8|p[1])),
                (int16_t)(positions[yi]+(int8_t)p[2]),flip,palettes[pi]);
        }
        unsigned expected_n=sprite_count[LAYER_ENEMIES];
        memcpy(expected,sprites[LAYER_ENEMIES],sizeof expected);
        memset(sprites,0,sizeof sprites);world_clear();sprite_count[LAYER_ENEMIES]=initial;
        unsigned actual=world_cloud_parts(LAYER_ENEMIES,descriptors[di],points,8,
                                          positions[xi],positions[yi],flip,palettes[pi]);
        if(actual!=desc || sprite_count[LAYER_ENEMIES]!=expected_n ||
           memcmp(expected,sprites[LAYER_ENEMIES],expected_n*sizeof expected[0])) {
            printf("Mismatch in cloud queue case %u\n",cases);return 1;
        }
        ++cases;
    }
    printf("%u cloud-queue equivalence cases passed\n",cases);return 0;
}
'''


if __name__ == "__main__":
    with staging_directory(ROOT / "build/sonic-jam") as stage:
        source, executable = stage / "cloud-queue.c", stage / "cloud-queue.exe"
        source.write_text(HOST)
        subprocess.run([os.environ.get("ZIG_EXE") or "zig", "cc", "-O2",
                        "-I" + str(ROOT / "gba/sonic-jam"), source, "-o", executable],
                       check=True, env=dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(ROOT / "build/zig-cache")))
        subprocess.run([executable], check=True)
