"""Cross the first upper patrol and compare a rightward hit and a boundary miss."""
from batman_boot import skip_intro
import argparse
import ctypes
from pathlib import Path
import shutil
import struct
from uuid import uuid4

import numpy as np
from PIL import Image

import replay_cart as cart
from check_guards import batman_tape, mgba, pixel, presets, record
from check_palette_frames import DIAGNOSTIC


def changes(frames, first, last, rows):
    result = []
    for frame, pixels in frames.items():
        if first <= frame <= last:
            # The other guard on the lower street is partly visible
            # in the last ten rows and follows a different timer.
            record(result,frame,pixels[rows].tobytes())
    return result


def compare_views(original, actual, first, last, limit, rows=slice(150)):
    wanted = changes(original, first, last, rows)
    shown = changes(actual, first-limit-1, last+limit, rows)
    for start in range(len(shown)-len(wanted)+1):
        window = shown[start:start+len(wanted)]
        if all(a == b and abs(n-m) <= limit for (n,a),(m,b) in zip(wanted,window)):
            return len(wanted),max(abs(n-m) for (n,_),(m,_) in zip(wanted,window))
    raise AssertionError((first,last,[n for n,_ in wanted],[m for m,_ in shown]))


def check(builds, nudge):
    raw = (cart.HERE/"upper-contact.txt").read_text().splitlines()
    split = next(i for i,s in enumerate(raw) if "retreat" in s)
    pre = [" ".join([n,"input",*keys]) for n,_,*keys in (line.split() for line in raw[:split])]
    post = (["15 input RIGHT","5 input C RIGHT"]+["1 air RIGHT"]*57+
            ["1 idle"]*90+["1 move RIGHT"]*nudge+["1 contact"]*50)
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    original, ram = {}, {}
    try:
        cart.replay(pre+post,out)
        for path in sorted(out.glob("*.png")):
            t = int(path.name[:6])
            with Image.open(path) as image:
                original[t] = np.asarray(image)
            ram[t] = path.with_suffix(".ram").read_bytes()
    finally:
        if out.exists():
            shutil.rmtree(out)

    # 21:72E7 keeps the blocked run in pose 52 until 0210 expires.
    for t,count in ((2652,4),(2655,3),(2658,2),(2661,1)):
        d = ram[t]
        assert (d[0xcc],d[0x210],d[0x21b],d[0x21d]) == (52,count,0,0)
    # 26:71FE sets F807 bit 6 on reaching the limit, before the next step.
    turn = {2695:54,2698:52,2701:50,2704:52,2707:54,2728:68,2796:112}
    for t,pos in turn.items():
        d = ram[t]
        assert d[0x2800] == 2 and struct.unpack_from(">H",d,0x2802)[0] == pos
        assert bool(d[0x2807]&64) == (t >= 2701)
    # 26:72D7 uses the preceding guard pose and 20:4B76 excludes X+28.
    x = 126 if nudge else 122
    expected = (x,259 if nudge else 257,1 if nudge else 36,20 if nudge else 19,98,1,11)
    assert ram[2794][0x28cd] == 10 and ram[2794][0x2c0] == 20
    d = ram[2795]
    assert (*struct.unpack_from(">HH",d,0x2b0),d[0xcc],d[0x2c0],
            struct.unpack_from(">H",d,0x28ce)[0],1 if d[0x28d3]&64 else -1,d[0x28cd]) == expected
    assert ram[2815][0x2c0] == expected[3]
    path = [(t, *struct.unpack_from(">HH",d,0x2b0), d[0xcc])
            for t,d in ram.items() if t in (2664,2667,2670,2673,2676,2679,2682,2685)]
    assert path[0][1:] == (76,210,94) and path[-1][1:] == (118,259,1)
    tape = (skip_intro()+batman_tape("upper-contact")[:split]+
            [s.replace(" C "," A ") for s in post])
    for folder,colors in builds:
        lut = np.full(65536,255,dtype=np.uint8)
        lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
        frames, states, lower = {}, {}, {}
        def observe(n,mem):
            if n == 700:
                data = ctypes.string_at(mem[0x03000000],0x7e00)
                observe.offset = data.index(struct.pack("<4i",70,109,0,0))
            if n+1668 < 2640:
                return
            s = (ctypes.c_int*238).from_address(mem[0x03000000]+observe.offset)
            lower[n+1668] = (s[174],s[175],s[177])
            states[n+1668] = (s[0]+s[3],s[1]+s[7],s[4],s[182],s[12],s[14],s[15])

        def capture(n,video):
            if n+1668 >= 2640:
                frames[n+1668] = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]

        mgba.run((folder/"batman-robin.gba").read_bytes(),tape,probe=observe,video_probe=capture)
        for t,px,py,pose in path:
            assert any(states[m][:3] == (px,py,pose) for m in range(t-3,t+4)), (t,px,py,pose)
        hit = next(t for t,s in states.items() if t > 2770 and s[-1] == 11)
        assert abs(hit-2795) <= 2 and states[hit] == expected, (hit,states[hit])
        assert states[hit-1][-1] == 10 and states[hit-1][3] == 20
        assert states[hit+17][3] == expected[3]
        for t,pos in turn.items():
            assert lower[t] == (pos,ram[t][0x2801],2), (t,lower[t])
        patrol = compare_views(original,frames,2690,2799,2,slice(150,None))
        assert patrol[0] == 34
        jump = compare_views(original,frames,2653,2708,4)
        strike = compare_views(original,frames,2775,2826,5)
        print(folder.name,x,"HP",expected[3],"jump, attack and street views with max offsets",jump,strike,patrol)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    args = parser.parse_args()
    colors = presets(args.candidate/"gamecom2gba.exe")
    builds = [(args.candidate,colors["original"])]
    if args.matrix:
        builds += [(args.matrix/"grayscale",colors["grayscale"]),
                   (args.matrix/"diagnostic",DIAGNOSTIC)]
    for nudge in (0,3):
        check(builds,nudge)
