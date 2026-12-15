"""Build a disposable ARM7TDMI test image and read its IWRAM result in silent mGBA."""
import ctypes
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess

from check_guards import mgba
from replay_cart import ROOT


def run_probe(stage,source,frames=60):
    zig = os.environ.get("ZIG_EXE") or "zig"
    fix = shutil.which("gbafix") or Path(os.environ["LOCALAPPDATA"])/"Programs/gba-tools/gbafix.exe"
    env = dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(ROOT/"build/zig-cache"))
    def run(*args):
        subprocess.run(args,cwd=stage,env=env,check=True)
    (stage/"probe.c").write_text(source)
    (stage/"probe.ld").write_text("""
ENTRY(_start)
SECTIONS {
    . = 0x08000000;
    .text : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) }
    assets = .;
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.attributes) *(.comment) }
}
""")
    run(zig,"cc","-target","arm-freestanding-eabi","-mcpu=arm7tdmi","-c",
        ROOT/"gba/duke3d/start.S","-o","start.o")
    run(zig,"cc","-target","thumb-freestanding-eabi","-mcpu=arm7tdmi","-O2","-ffreestanding",
        "-Wall","-Werror","-I",ROOT/"gba/batman-robin","-c","probe.c","-o","probe.o")
    run(zig,"ld.lld","-T","probe.ld","start.o","probe.o","-o","probe.elf")
    run(zig,"objcopy","-O","binary","probe.elf","probe.gba")
    run(fix,"probe.gba","-tTIMER","-cGTMR","-m00")
    rom = (stage/"probe.gba").read_bytes()
    result = []
    def observe(n,memory):
        if n==frames:
            result.append(ctypes.c_uint32.from_address(memory[0x03000000]).value)
    mgba.run(rom,[f"{frames} input"],probe=observe)
    print("mGBA probe",sha256(rom).hexdigest(),"result",result,flush=True)
    assert result==[0x600d],result
