"""Replay the selector and opening attacks on the verified USA cart and in mGBA."""
import argparse
import ctypes
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path
import shutil
import struct
import subprocess
from uuid import uuid4

import test_port as t

ORDER = (3, 4, 8, 0, 2, 1, 12, 11, 5, 7, 10, 9, 6)
KEYS = "RIGHT RIGHT RIGHT RIGHT DOWN LEFT LEFT LEFT DOWN RIGHT RIGHT RIGHT".split()
SLOTS = (3, 4, 8, 0, 2, 5, 11, 12, 1, 7, 10, 9, 6)
MOVES = {5: "UP", 12: "A", 14: "B", 15: "D"}


def reference(host, fighter, move, motion=None):
    # Each dragon needs its own code. RAM CA alone also identifies a locked slot.
    if fighter == 12:
        lines = (t.HERE/"original-noob.txt").read_text().split("18 noob")[0].splitlines()
    else:
        lines = (t.HERE/"original-ermac.txt").read_text().split("5 input LEFT")[0].splitlines()
        for key in KEYS[:ORDER.index(fighter)]:
            lines += ["5 input "+key, "18 input"]
    if move == 0:
        lines += ["10 input"] + ["2 model"]*80
    else:
        lines += ["18 input", "8 input A", "220 input", "8 input A", "278 input"]
        if motion:
            for line in motion:
                duration, _, *keys = line.split()
                lines += ["1 action "+" ".join(keys)]*int(duration)
        else:
            lines += ["1 action "+MOVES[move]]*6 + ["1 action"]*70
    tape, shots = t.reference.decode_tape(lines)
    data = subprocess.check_output(host, input=tape)
    result = []
    for i, (_, label) in enumerate(shots):
        if label not in ("action", "model"):
            continue
        p = i*t.reference.SNAPSHOT
        ram = data[p+32000:p+36096]
        assert ram[0xca] == fighter
        if move:
            result.append((ram[0xcb], ram[0xce]-2, ram[0xc4 if motion else 0xc5]))
        else:
            result.append(b"".join(data[p+y*200:p+y*200+43] for y in range(42,137)))
    return result


def records(rom, fighter, move):
    # Locate the combat directory using its length and first sequence offset.
    header = 4*(13*55+4)
    start = rom.index(struct.pack("<I", header), 320000)-4
    pool = start+struct.unpack_from("<I", rom, start)[0]
    entry = 55*SLOTS.index(fighter)+move
    p = start+struct.unpack_from("<I", rom, start+4+4*entry)[0]
    if p == start:
        return
    count = rom[p]
    p += 1
    for _ in range(count):
        parts = []
        for j in range(rom[p+5]):
            x, y, tile = struct.unpack_from("<bBH", rom, p+16+4*j)
            if tile&0x8000:
                x += 256
            if y:
                y -= 256
            pos = pool+512*(tile&32767)
            parts.append((x, y, rom[pos:pos+512]))
        yield parts
        p += 16+4*rom[p+5]


def native(rom, fighter, move, motion=None):
    lines = ["30 legal", "1 input START", "4 menu", "1 input A", "20 select"]
    for key in KEYS[:ORDER.index(fighter)]:
        lines += ["1 input "+key, "8 settle"]
    if move:
        lines += ["1 input A", "20 destiny", "1 input A", "20 tower", "1 input A", "160 idle"]
    start = sum(int(line.split()[0]) for line in lines)
    result = []
    poses = list(records(rom, fighter, move))

    def objects(frame, memory):
        if frame <= start:
            return
        oam = ctypes.string_at(memory[0x07000000], 22*8)
        blocks = []
        for slot in reversed(range(22)):
            y, x, attr = struct.unpack_from("<HHH", oam, slot*8)
            if y&512:
                continue
            tiles = ctypes.string_at(memory[0x06000000]+0x10000+32*(attr&1023),512)
            blocks.append((x&511,y&255,tiles))
        for i, parts in enumerate(poses):
            if len(parts)!=len(blocks) or not parts:
                continue
            feet = (blocks[0][1]-parts[0][1])&255
            origin=(blocks[0][0]-parts[0][0])&511 if motion else 60
            if all(x==(origin+dx)&511 and y==(feet+dy)&255 and art==expected
                   for (x,y,art),(dx,dy,expected) in zip(blocks,parts)):
                result.append((move,i,origin-20 if motion else feet))
                return
        result.append((0,0,155))

    def video(frame, image):
        if frame <= start:
            return
        w,h,raw = image
        size = len(raw)//(w*h)
        pixels = memoryview(raw).cast("H" if size==2 else "I")
        crop = [pixels[w*y+x] for y in range(42,137) for x in range(20,63)]
        shades = dict(zip(sorted(set(crop)), (0,1,2,4), strict=True))
        result.append(bytes(shades[x] for x in crop))

    if motion:
        t.mgba.run(rom, lines+motion, probe=objects)
    elif move:
        key = "R" if move==15 else MOVES[move]
        t.mgba.run(rom, lines+["6 attack "+key, "70 rest"], probe=objects)
    else:
        t.mgba.run(rom, lines+["160 model"], video_probe=video)
    return result


def stable(images, step):
    return [(image,n) for image,frames in groupby(images) if (n:=step*len(list(frames)))>=6]


def check_run(host, rom):
    # Reptile, Novice, facing right. Compare cartridge action/pose/X with
    # visible sprite tiles and their reconstructed origin, before AI contact.
    for gap in (8,52,53):
        length = 18 if gap==8 else 4
        motion = ["8 walk RIGHT",f"{gap} release",f"{length} second RIGHT","4 stop"]
        move = 16 if gap<=52 else 11
        start = 8+gap
        original = reference(host,3,move,motion)
        port = native(rom,3,move,motion)
        for trace in (original,port):
            assert trace[start+2][0]==move, (gap,trace[start:])
        if gap==8:
            for trace in (original,port):
                assert all(a!=16 for a,_,_ in trace[:start]), trace
                assert trace[-1][0]!=16, trace
                assert [p for p,_ in groupby(i for a,i,x in trace if a==16)]==[0,1], trace
            distances = [trace[start+16][2]-trace[start][2] for trace in (original,port)]
            assert abs(distances[0]-distances[1])<=1 and distances[1]==16, distances
            print("Reptile run over 16 refreshes (game.com, GBA):",distances)
    for fighter in ORDER:
        move = 11 if fighter in (9,10) else 16
        trace = native(rom,fighter,move,["8 walk RIGHT","8 release","5 second RIGHT"])
        assert trace[-1][0]==move, (fighter,trace)
    # A running start must not consume the prefix of a special.
    from test_specials import COMMANDS
    buttons = dict(f="RIGHT",b="LEFT",C="L",D="R")
    for fighter,pair in enumerate(COMMANDS):
        for move,sequence in zip((29,28),pair):
            if "f - f" not in sequence:
                continue
            motion = ["5 input "+" ".join(buttons.get(c,c) for c in token if c!="-")
                      for token in sequence.split()]
            trace = native(rom,fighter,move,motion+["12 rest"])
            assert trace[-1][0]==move, (fighter,sequence,trace)
    print("Forward taps: 52/53 boundary, release and all 13 GBA fighters passed")


def check(original, rom, fighter, move):
    port = native(rom, fighter, move)
    if not move:
        a,b = stable(original,2),stable(port,1)
        assert {x for x,_ in a}=={x for x,_ in b}, (fighter,"selector pixels")
        assert all(abs(n-m)<=3 for _,n in a[1:-1] for _,m in b[1:-1])
        return (fighter,move,[n for _,n in a[1:-1]],[n for _,n in b[1:-1]])
    def measure(trace):
        active = [(i,step,y) for i,(action,step,y) in enumerate(trace) if action==move]
        assert active, (fighter,move,trace)
        return active[-1][0]-active[0][0]+1, min(x[2] for x in active), [s for s,_ in groupby(x[1] for x in active)]
    a,b = measure(original),measure(port)
    # Several poses use identical tiles and offsets. Compare visible transitions.
    poses = list(records(rom, fighter, move))
    expected = [s for s,_ in groupby(poses.index(poses[j]) for j in a[2])]
    assert expected==b[2], (fighter,move,expected,b)
    if move==5:
        assert abs(a[0]-b[0])<=4, (fighter,move,a,b)
    else:
        # The live six-refresh command can be slower than a stationary
        # opponent. Require the fastest observed ceiling and intact poses.
        import csv
        with (t.ROOT/"docs/mortal-kombat-trilogy/attack-timing.csv").open() as fp:
            rows=list(csv.DictReader(fp))
        name=list(dict.fromkeys(r["fighter"] for r in rows))[fighter]
        limit=min(int(r[k]) for r in rows if r["fighter"]==name and int(r["cart_action"])==move
                  for k in ("cart_duration","cart_guard_duration","gba_duration","gba_guard_duration") if r[k])
        assert b[0]==limit and b[0]<=a[0], (fighter,move,a,b,limit)
    assert abs(a[1]-b[1])<=3, (fighter,move,a,b)
    return fighter,move,a[:2],b[:2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    stage = t.ROOT/"build/mortal-kombat-trilogy"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        host = t.cartridge_host(stage)
        with ThreadPoolExecutor(4) as pool:
            jobs = [pool.submit(reference,host,f,m) for m in (0,*MOVES) for f in ORDER]
            for i,job in enumerate(jobs):
                fighter = ORDER[i%13]
                move = (0,*MOVES)[i//13]
                print(check(job.result(),rom,fighter,move),flush=True)
    finally:
        shutil.rmtree(stage)


if __name__=="__main__":
    main()
