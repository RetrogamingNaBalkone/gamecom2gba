"""Compare each music stream with the cartridge, normalizing restored tempo.

Explicit audio diagnostic: overrides the original title's music selector, and
calls the actual native C sequencer in a host harness. This establishes note
decoding/timing, not whether an ordinary game route reaches that selector.
Temporary executables, cartridge/BIOS copies and traces are always removed.
"""
import argparse
import csv
import importlib.util
import json
import hashlib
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
    static int audio_started, audio_ended;
    static int audio_ready, selected_audio;
    if(!audio_ready) { const char *id=getenv("SONIC_AUDIO_ID"); selected_audio=id ? (int)strtoul(id,NULL,16) : 0; audio_ready=1; }
    if (selected_audio && bank == 0x20 && pc == 0x5eee && r[0xc7] == 8 && !audio_started) {
        machine.bus.ram[0xc7] = (uint8_t)selected_audio;
        audio_started = 1;
    }
    if (audio_started && !audio_ended && bank == 0x20 && (pc == 0x5aac || pc == 0x5b3b)) {
        unsigned p = (unsigned)regs[2] << 8 | regs[3];
        const uint8_t *q = machine.bus.cart + offset(0x21, p);
        fprintf(stderr,"NOTE,%u,%d,%d,%02x\n",frame,machine.bus.cur_cycle,pc==0x5b3b,q[0]);
        if(pc==0x5aac && !q[0]) audio_ended = 1;
    }
'''

HOST = r'''
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include "audio.c"
const uint8_t *cart_banks;
static uint8_t *resources;
const uint8_t *section(unsigned n) { (void)n; return resources; }
static uint8_t *read_file(const char *path) {
    FILE *f=fopen(path,"rb"); if(!f)exit(3); fseek(f,0,SEEK_END); long n=ftell(f); rewind(f);
    uint8_t *b=malloc(n); if(!b||fread(b,1,n,f)!=(size_t)n)exit(4); fclose(f);return b;
}
int main(int argc,char **argv) {
    if(argc!=4)return 2;
    if(!VirtualAlloc((void *)0x03000000,65536,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE) ||
       !VirtualAlloc((void *)0x04000000,65536,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE))return 5;
    cart_banks=read_file(argv[1]); resources=read_file(argv[2]); sonic_audio_init();
    sonic_music((unsigned)strtoul(argv[3],NULL,16));
    unsigned count[2]={sonic_audio_debug.notes[0],sonic_audio_debug.notes[1]};
    printf("0,0,%02x\n0,1,%02x\n",sonic_audio_debug.pitch[0],sonic_audio_debug.pitch[1]);
    for(unsigned i=0;i<60000;++i) {
        REG16(0x04000202)=16;audio_irq();
        for(unsigned ch=0;ch<2;++ch) if(count[ch]!=sonic_audio_debug.notes[ch]) {
            count[ch]=sonic_audio_debug.notes[ch];
            printf("%u,%u,%02x\n",sonic_audio_debug.samples,ch,sonic_audio_debug.pitch[ch]);
        }
        if(!channels[0].active)break;
    }
    free((void *)cart_banks);free(resources);return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--report", type=Path, help="explicitly retain a compact JSON report")
    args = parser.parse_args()
    image = read_cartridge(DEFAULT_CART)
    rom = args.rom.read_bytes()
    tables_at = rom.find(image[0x40000:0x60000])
    assert tables_at >= 0
    results = []
    with cap.staging_directory(ROOT / "build/sonic-jam") as stage:
        source = (ROOT / "scripts/sonic-jam/reference/capture.c").read_text()
        source = source.replace("    if (bank == 0x20 && pc == 0x488a)", HOOK + "\n    if (bank == 0x20 && pc == 0x488a)")
        (stage / "music-capture.c").write_text(source)
        cap.__file__ = str(stage / "music-capture.py")
        zig = os.environ.get("ZIG_EXE") or "zig"
        original = cap.build(stage, Path(os.environ["LOCALAPPDATA"]) / "Programs/Tigerbyte/src", zig)
        host = stage / "music-host.c"
        host.write_text(HOST)
        host_exe = stage / "music-host.exe"
        subprocess.run([zig, "cc", "-O2", "-I" + str(ROOT / "gba/sonic-jam"), host, "-o", host_exe],
                       check=True, env=dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(ROOT / "build/zig-cache")))
        bios = []
        for role, digest in (("Internal", "03368237e8fed4a8724f3b4a1596cf4b17c96d33"),
                             ("External", "97f782e72d738f4d7b861363266bf46b438d9b50")):
            path = stage / (role + ".bin")
            cap.unpack(ROOT / f"originals/[BIOS] Tiger Game.com (USA) ({role}).zip", "sha1", digest, path)
            bios.append(path)
        cart, tables, audio = stage / "cart.tgc", stage / "tables.bin", stage / "audio.bin"
        cart.write_bytes(image)
        tables.write_bytes(image[0x40000:0x60000])
        audio.write_bytes(rom[tables_at + 0x20000:])
        files = [stage / name for name in ("coverage.bin", "reads.bin", "functions.csv", "state.csv",
                                          "dma.csv", "sound.csv", "events.csv", "updates.csv")]
        files[3] = files[4] = "-"
        # Cold console launch, then remain on the animated title. Override
        # only its first 08h selector; subsequent music-loop restarts keep it.
        tape = b"-1200 ff ff ff -1 0\n-8 ff ff ff 2 2\n-4792 ff ff ff -1 0\n"
        for music in (1, 2, 3, 4, 5, 8):
            run = subprocess.run([original, *bios, cart, *files], input=tape, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.PIPE, check=True,
                                 env=dict(os.environ, SONIC_AUDIO_ID=f"{music:02x}"))
            reference = [row[1:] for row in csv.reader(run.stderr.decode().splitlines()) if row and row[0] == "NOTE"]
            native = list(csv.reader(subprocess.check_output([host_exe, tables, audio, f"{music:02x}"]).decode().splitlines()))
            errors, counts = [], []
            native_end = next(int(r[0]) for r in native if r[1] == "0" and r[2] == "00")
            for channel in (0, 1):
                a = [(int(r[0]) * 82287 + int(r[1]), int(r[3], 16)) for r in reference if int(r[2]) == channel]
                modifiers = {1:31, 2:57, 3:0, 4:37, 5:0, 8:64}
                period = round(3145728 / (256 - modifiers[music]))
                b = [(int(r[0]) * 600 * 24576 / period, int(r[2], 16)) for r in native if int(r[1]) == channel and (not channel or int(r[0]) < native_end)]
                assert a and b
                assert [v for _, v in a] == [v for _, v in b], f"music {music:02x} channel {channel}: pitches differ"
                errors.extend(abs((x[0] - a[0][0]) - (y[0] - b[0][0])) for x, y in zip(a, b))
                counts.append(len(a))
            result = {"music": f"{music:02x}", "notes": counts, "max_error_crystal_cycles": max(errors),
                      "max_error_display_periods": round(max(errors) / 82287, 3),
                      "native_bpm": round(1843200 / period, 3), "timing_comparison": "normalized to cartridge clock"}
            results.append(result)
            print(json.dumps(result), flush=True)
            assert max(errors) <= 82287, "music clock drift exceeds one display period"
    if args.report:
        args.report.write_text(json.dumps({"rom_sha256": hashlib.sha256(rom).hexdigest(),
                                          "native_source_sha256": hashlib.sha256((ROOT / "gba/sonic-jam/audio.c").read_bytes()).hexdigest(),
                                          "diagnostic": "forced original title selector; native audio.c host sequencer; restored tempo normalized to cartridge clock",
                                          "results": results}, indent=2) + "\n")


if __name__ == "__main__":
    main()
