"""Compare first contact with a stationary Reptile on every difficulty."""
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

import test_port as t
from test_animations import SLOTS, records, ORDER
from statistics import median
from concurrent.futures import ThreadPoolExecutor

ATTACKS = (2,3,6,7,8,9,12,14,15,18,19,20,22,23,24,28,29)


def cartridge(host, level, delta=0):
    lines = (t.HERE/"original-options.txt").read_text().split("6 input RIGHT\n24 right")[0].splitlines()
    lines[13],lines[15] = "155 options-menu","155 config"
    lines += ["6 input RIGHT","65 right"]*((level+2)%4)
    lines += ["6 input DOWN","14 wait"]*5
    lines += ["6 input A","120 exit","6 input RIGHT","65 right","6 input RIGHT","65 kombat",
              "6 input A","120 menu","6 input LEFT","22 wait","6 input LEFT","22 wait",
              "8 input A","120 fighter","8 input A",f"{220+delta} destiny","8 input A","268 start"]
    tape, shots = t.reference.decode_tape(lines+["2 cpu"]*365)
    data = subprocess.check_output(host,input=tape)
    trace = []
    for i,(_,label) in enumerate(shots):
        if label in ("start","cpu"):
            p = i*t.reference.SNAPSHOT+32000
            trace.append(data[p:p+4096])
    assert trace[0][0x271]==(0,48,144,240)[level]
    assert trace[0][0xca]==3
    return (trace[0][0xdc],next((i*2 for i,r in enumerate(trace) if r[0xdd] in ATTACKS),731),
            next((i*2 for i,r in enumerate(trace) if r[0x272]<75),731),
            sorted({r[0xdd] for r in trace if r[0xdd] in (28,29)}))


def native(rom, level, cpu, delta=None):
    lines = ["30 legal","1 input START","4 menu"]
    rights = (level+2)%4
    for key in ["RIGHT","RIGHT","A","A"]+["RIGHT"]*rights+["DOWN"]*5+["A","RIGHT","RIGHT","A","LEFT","LEFT","A"]:
        lines += ["2 input "+key,"5 input"]
    # Hold the ladder long enough to match the opponent, independently of difficulty.
    wait = 50-7*rights+((14,1,6,6)[level] if delta is None else delta)
    lines += ["20 select","1 input A",f"{wait} destiny","1 input A","20 tower","1 input A","150 round"]
    start = sum(int(line.split()[0]) for line in lines)
    sprites = rom.index((2876).to_bytes(4,"little"),320000)-4-16-26*64-13*1024-10*128-1024-13*256
    attacks = set()
    onset = []
    health = []
    def observe(frame, memory):
        if frame<start:
            return
        vram = memory[0x06000000]
        if frame==start:
            name = ctypes.string_at(vram+0x16100,256)
            actual = next(i for i in ORDER if rom[sprites+256*SLOTS.index(i):sprites+256*(SLOTS.index(i)+1)]==name)
            assert cpu is None or actual==cpu
            for move in (*ATTACKS,0,1,4,5,10,11,13,17,21):
                for pose in records(rom,actual,move):
                    image=b"".join(tile for _,_,tile in pose)
                    if move in ATTACKS: attacks.add(image)
                    else: attacks.discard(image)
        if not onset:
            oam = ctypes.string_at(memory[0x07000000]+22*8,22*8)
            count = sum(not oam[j+1]&2 for j in range(0,len(oam),8))
            if ctypes.string_at(vram+0x11800,512*count) in attacks:
                onset.append(frame-start)
        row = ctypes.string_at(vram+0x8c00+2*30*32,30*32)
        hp = sum((row[x//8*32+(x%8)//2]>>((x&1)*4)&15)==3 for x in range(28,103))
        if not health or health[-1][1]!=hp:
            health.append((frame-start,hp))
    t.mgba.run(rom,lines+["730 idle"],probe=observe)
    assert health[0]==(0,75)
    hits=[(f,a-b) for (_,a),(f,b) in zip(health,health[1:]) if a>b]
    return (onset or [731])[0], health[1][0] if len(health)>1 else 731, hits


if __name__=="__main__":
    rom = Path(sys.argv[1]).read_bytes()
    stage = t.ROOT/"build/mortal-kombat-trilogy"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        check = stage/"threshold.exe"
        subprocess.run([os.environ.get("ZIG_EXE","zig"),"cc","-O2","-Wno-int-to-pointer-cast",
                        t.HERE/"test_threshold.c","-o",check],check=True,
                       env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(t.ROOT/"build/zig-cache")))
        subprocess.run([check],check=True)
        host = t.cartridge_host(stage)
        with ThreadPoolExecutor(4) as pool:
            for level in range(4):
                count = 8 if "--sweep" in sys.argv else 1
                refs = list(pool.map(lambda i: cartridge(host,level,i),range(count)))
                cpu,attack,hit,specials = refs[0]
                result = native(rom,level,cpu)
                print(level,cpu,"attack / damage", (attack,hit),result[:2],
                      "original specials",specials,"GBA (tick, HP lost)",result[2],flush=True)
                assert max(result[:2])<731
                if count>1:
                    spread = [native(rom,level,None,i)[:2] for i in range(count)]
                    print("median",list(map(median,zip(*(r[1:3] for r in refs)))),
                          list(map(median,zip(*spread))),spread,flush=True)
    finally:
        shutil.rmtree(stage)
