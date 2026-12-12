"""Identify the actual voice samples in the silent mGBA stereo capture."""
import ctypes
from pathlib import Path
import struct
import sys

import numpy as np
from test_animations import ORDER, KEYS, t


def voice(rom, sample_id):
    def word(p):
        return struct.unpack_from("<I", rom, p)[0]
    start = rom.index(struct.pack("<I", 4*(13*55+4)), 320000)-4
    bank = rom.index(struct.pack("<I", 26*4), start+word(start))
    p = bank+word(bank+4*sample_id)
    sample = np.frombuffer(rom, np.int8, word(p), p+4).astype(float)
    # Match the most energetic window, even if a later hit interrupts playback.
    pos = np.argmax(np.convolve(sample**2, np.ones(512), "valid"))
    step = (16777216/2840)/65536
    x = sample[pos+(np.arange(0,512,step*8)).astype(int)]
    return x-x.mean()


def correlation(rom, buf, sample_id):
    x = voice(rom, sample_id)
    y = np.frombuffer(b"".join(buf),"<i2")[::16].astype(float)
    power = np.convolve(y*y,np.ones(len(x)),"valid")
    peak = np.max(np.correlate(y,x,"valid")/np.sqrt((power+1)*np.dot(x,x)))
    return float(peak)


def check(rom, fighter, route, sample_id, expected):
    from test_finish import WAITS
    lines = ["30 legal","1 input START","4 menu","1 input A","20 select"]
    for key in KEYS[:ORDER.index(fighter)]:
        lines += ["1 input "+key,"8 settle"]
    lines += ["1 input A",f"{WAITS.get(fighter,20)} destiny","1 input A","20 tower","1 input A","160 idle"]
    buf = []
    health = []
    start = sum(int(line.split()[0]) for line in lines)

    def observe(frame, memory):
        if frame<start or frame%4:
            return
        row = ctypes.string_at(memory[0x06000000]+0x8c00+2*30*32,30*32)
        hp = tuple(sum((row[x//8*32+(x%8)//2]>>((x&1)*4)&15)==3
                       for x in range(z,z+75)) for z in [28,141])
        if not health or health[-1]!=hp:
            health.append(hp)

    t.mgba.run(rom, lines+route, audio_probe=buf.append, probe=observe)
    peak = correlation(rom,buf,sample_id)
    print(f"ID {sample_id} expected {expected}, correlation {peak:.3f}")
    assert (peak>.85)==expected
    if sample_id==10:
        assert health==([(75,75),(75,67)] if expected else [(75,75)])
    if sample_id==22:
        assert (75 if expected else 67,0) in health


def opening_cue(rom):
    route=(t.HERE/"gba-first-fight.txt").read_text().splitlines()
    route=route[:route.index("20 round")+1]
    for pause in (False,True):
        audio=[]
        heights=[]
        def observe(frame, memory):
            if 290<=frame<346:
                oam=ctypes.string_at(memory[0x07000000]+22*8,22*8)
                heights.append(max(oam[i] for i in range(0,len(oam),8) if not oam[i+1]&2))
        tape=route+["113 idle","1 input"+(" START" if pause else ""),"125 wait"]
        t.mgba.run(rom,tape,probe=observe,audio_probe=audio.append)
        assert (min(heights)>120)==pause
        assert correlation(rom,audio[240:285],1)>.9
        assert np.max(np.abs(np.frombuffer(b"".join(audio[290:346]),"<i2").astype(int)))<32
    print("Sound Test 2 precedes takeoff and also plays with the jump paused")


if __name__=="__main__":
    rom = Path(sys.argv[1]).read_bytes()
    opening_cue(rom)
    check(rom,10,["4 input DOWN","4 release","4 input DOWN","4 input A","100 wait"],20,True)
    check(rom,10,["4 input DOWN","4 input A","100 wait"],20,False)
    uppercut = ["4 input DOWN","4 input DOWN A","125 wait"]
    # Reptile now connects one tick later. Approach for 43 ticks for
    # grounded contact and the one-in-four voice cue.
    check(rom,3,["43 input RIGHT"]+uppercut,10,True)
    check(rom,3,uppercut[:2]+["55 wait"],10,False)
    punches = ["4 input A","4 wait"]*180
    check(rom,10,["32 input RIGHT"]+punches,22,True)
    check(rom,10,["75 input RIGHT"]+punches,22,False)
