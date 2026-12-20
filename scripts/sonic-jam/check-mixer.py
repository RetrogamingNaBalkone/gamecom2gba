"""Exercise the actual audio IRQ: every effect over every complete music score.

Checks every FIFO sample and sequencer state against music alone, including
song loops during effects. No captures or temporary binaries are retained.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis/sonic-jam"))
from cartridge import DEFAULT_CART, read_cartridge
from audio_tables import music_tables

spec = importlib.util.spec_from_file_location("music_check", Path(__file__).with_name("check-music.py"))
music = importlib.util.module_from_spec(spec)
spec.loader.exec_module(music)

HOST = music.HOST.split("int main(")[0].replace('#include "audio.c"', r'''
#include "sonic.h"
static uint32_t fifo_word, fifo[4];
static unsigned fifo_count, fifo_pending;
static volatile uint32_t *reg32(uintptr_t address) {
    if(address != 0x040000a0) return (volatile uint32_t *)address;
    if(fifo_pending && fifo_count < 4) fifo[fifo_count++] = fifo_word;
    fifo_pending = 1;
    return &fifo_word;
}
#undef REG32
#define REG32(a) (*reg32(a))
#include "audio.c"
''') + r'''
#include <string.h>
#define REQUIRE(c) do { if(!(c)) { fprintf(stderr,"line %d: %s\n",__LINE__,#c); exit(1); } } while(0)
struct Snapshot { struct Channel voices[2]; unsigned clock, note; int8_t output[16]; };
static void render(int8_t *output) {
    fifo_count = fifo_pending = 0;
    REG16(0x04000202)=16; audio_irq();
    REQUIRE(fifo_count == 3); fifo[3] = fifo_word;
    memcpy(output, fifo, 16);
}
static void reset(unsigned song) {
    memset(&pcm,0,sizeof(pcm)); pending_sound=paused=0;
    sonic_audio_debug.samples=sonic_audio_debug.ticks=0;
    sonic_music(song);
}
int main(int argc,char **argv) {
    REQUIRE(argc==3);
    REQUIRE(VirtualAlloc((void *)0x03000000,65536,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE));
    REQUIRE(VirtualAlloc((void *)0x04000000,65536,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE));
    cart_banks=read_file(argv[1]); resources=read_file(argv[2]); sonic_audio_init();
    unsigned effects[23], e=0, effect_samples=0;
    for(unsigned id=0;id<256;++id) if(((const uint32_t *)resources)[id]) {
        REQUIRE(e<23); effects[e++]=id;
        const uint32_t *d=(const uint32_t *)(resources+((const uint32_t *)resources)[id]);
        effect_samples+=(d[0]*d[1]+599)/600 + 17*16;
    }
    REQUIRE(e==23);
    for(unsigned song=1;song<=8;++song) {
        /* Independent SMPS header modifiers; 24 ticks/quarter in the source
         * scores, 32 duration units/quarter in the game.com arrangements. */
        static const unsigned modifiers[]={0,31,57,0,37,0,5,2,64};
        reset(song);
        double target=150.0*(256-modifiers[song])/256;
        double actual=4915200.0/score_period/5/32*60;
        REQUIRE(actual>target-0.01 && actual<target+0.01);
        unsigned duration=0, pc=rw(0x20,0x5f5d+2*(song-1));
        for(unsigned n=0;rb(0x21,pc);++n,pc+=3) {
            REQUIRE(n<1024); duration+=rb(0x21,pc+2);
        }
        unsigned limit=(duration*5*24576/600/16+2)*2;
        if(limit<effect_samples/16+100)limit=effect_samples/16+100;
        struct Snapshot *baseline=calloc(limit,sizeof(*baseline)); REQUIRE(baseline);
        reset(song);
        for(unsigned i=0;i<limit;++i) {
            render(baseline[i].output);
            memcpy(baseline[i].voices,channels,sizeof(channels));
            baseline[i].clock=tick_phase;baseline[i].note=note_tick;
            sonic_audio_frame();
        }
        reset(song);
        unsigned next=0, gap=0, loops=0, overlap=0;
        const int8_t *source=NULL;
        unsigned count=0,position=0,phase=0,period=0;
        for(unsigned i=0;i<limit;++i) {
            if(!count && !gap) {
                unsigned id=effects[next++%23]; sonic_sound(id);
                const uint32_t *d=(const uint32_t *)(resources+((const uint32_t *)resources)[id]);
                source=(const int8_t *)(d+2);count=d[0];period=d[1];position=phase=0;
            }
            unsigned prior_ticks=sonic_audio_debug.ticks, prior_clock=tick_phase;
            int8_t output[16];render(output);
            REQUIRE(sonic_audio_debug.ticks-prior_ticks==(prior_clock+16*600)/score_period);
            for(unsigned s=0;s<16;++s) {
                int expected=baseline[i].output[s];
                if(count) {
                    expected+=source[position]/2;
                    overlap+=baseline[i].output[s]!=0;
                    phase+=600;
                    while(phase>=period){phase-=period;++position;}
                    if(position>=count){count=0;gap=17;}
                }
                if(expected>127) expected=127;
                if(expected< -128) expected=-128;
                REQUIRE(expected>=-128 && expected<=127);
                REQUIRE(output[s]==expected);
            }
            REQUIRE(memcmp(channels,baseline[i].voices,sizeof(channels))==0);
            REQUIRE(tick_phase==baseline[i].clock && note_tick==baseline[i].note);
            REQUIRE(pcm.count==count && pcm.position==position && pcm.phase==phase);
            if(!channels[0].active && count)++loops;
            sonic_audio_frame();
            if(gap)--gap;
        }
        REQUIRE(next>=23 && overlap>0 && loops>0);
        printf("Music %02x: %.3f BPM; %u FIFO samples, %u effects, %u loops during PCM; exact mix and score clock PASS\n",
            song,actual,limit*16,next,loops);
        free(baseline);
    }
    free((void *)cart_banks); free(resources); return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    image = read_cartridge(DEFAULT_CART)
    rom = args.rom.read_bytes()
    tables_data = music_tables(image)
    at = rom.find(tables_data)
    assert at >= 0
    with music.cap.staging_directory(ROOT / "build/sonic-jam") as stage:
        host, exe = stage / "mixer.c", stage / "mixer.exe"
        host.write_text(HOST)
        subprocess.run([os.environ.get("ZIG_EXE") or "zig", "cc", "-O2",
                        "-I" + str(ROOT / "gba/sonic-jam"), host, "-o", exe], check=True,
                       env=dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(ROOT / "build/zig-cache")))
        tables, audio = stage / "tables.bin", stage / "audio.bin"
        tables.write_bytes(tables_data)
        audio.write_bytes(rom[at + 0x20000:])
        subprocess.run([exe, tables, audio], check=True)


if __name__ == "__main__":
    main()
