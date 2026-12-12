"""Compare first contact with a stationary Reptile on every difficulty."""
import ctypes
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

import test_port as t
from test_animations import SLOTS


def cartridge(host, level):
    lines = (t.HERE/"original-options.txt").read_text().split("6 input RIGHT\n24 right")[0].splitlines()
    lines[13],lines[15] = "155 options-menu","155 config"
    lines += ["6 input RIGHT","65 right"]*((level+2)%4)
    lines += ["6 input DOWN","14 wait"]*5
    lines += ["6 input A","120 exit","6 input RIGHT","65 right","6 input RIGHT","65 kombat",
              "6 input A","120 menu","6 input LEFT","22 wait","6 input LEFT","22 wait",
              "8 input A","120 fighter","8 input A","220 destiny","8 input A","278 start"]
    tape, shots = t.reference.decode_tape(lines+["4 cpu"]*180)
    data = subprocess.check_output(host,input=tape)
    trace = []
    for i,(_,label) in enumerate(shots):
        if label in ("start","cpu"):
            p = i*t.reference.SNAPSHOT+32000
            trace.append(data[p:p+4096])
    assert trace[0][0x271]==(0,48,144,240)[level]
    assert trace[0][0xca]==3
    return (trace[0][0xdc],next(i*4 for i,r in enumerate(trace) if r[0x272]<75),
            sorted({r[0xdd] for r in trace if r[0xdd] in (28,29)}))


def native(rom, level, cpu):
    lines = ["30 legal","1 input START","4 menu"]
    rights = (level+2)%4
    for key in ["RIGHT","RIGHT","A","A"]+["RIGHT"]*rights+["DOWN"]*5+["A","RIGHT","RIGHT","A","LEFT","LEFT","A"]:
        lines += ["2 input "+key,"5 input"]
    # Hold the ladder long enough to match the opponent, independently of difficulty.
    wait = 50-7*rights+(14,1,6,6)[level]
    lines += ["20 select","1 input A",f"{wait} destiny","1 input A","20 tower","1 input A","150 round"]
    start = sum(int(line.split()[0]) for line in lines)
    sprites = rom.index((2408).to_bytes(4,"little"),320000)-4-16-26*64-13*1024-10*128-1024-13*256
    name = sprites+256*SLOTS.index(cpu)
    health = []
    def observe(frame, memory):
        if frame<start:
            return
        vram = memory[0x06000000]
        if frame==start:
            assert ctypes.string_at(vram+0x16100,256)==rom[name:name+256]
        row = ctypes.string_at(vram+0x8c00+2*30*32,30*32)
        hp = sum((row[x//8*32+(x%8)//2]>>((x&1)*4)&15)==3 for x in range(28,103))
        if not health or health[-1][1]!=hp:
            health.append((frame-start,hp))
    t.mgba.run(rom,lines+["720 idle"],probe=observe)
    assert health[0]==(0,75) and len(health)>1
    return health[1][0], [f for (_,a),(f,b) in zip(health,health[1:]) if a-b==18]


if __name__=="__main__":
    rom = Path(sys.argv[1]).read_bytes()
    stage = t.ROOT/"build/mortal-kombat-trilogy"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        host = t.cartridge_host(stage)
        for level in range(4):
            cpu,first,specials = cartridge(host,level)
            hit,damage = native(rom,level,cpu)
            print(f"Level {level}, CPU {cpu}, first damage game.com/GBA {first}/{hit}, "
                  f"original specials {specials}, GBA 18-HP hits {damage}")
    finally:
        shutil.rmtree(stage)
