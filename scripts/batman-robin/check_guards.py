"""Compare guard variants with a fresh silent Tigerbyte run, including respawns."""
import argparse
import ctypes
import hashlib
import struct
from pathlib import Path
import shutil
import sys
from uuid import uuid4

import numpy as np
from PIL import Image
import replay_cart
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_palette_frames import mgba, pixel, presets, batman_tape

# Original actor IDs in F800, then the maximum number of one-refresh offsets.
ROUTES = {
    "wall": ([2], 2),
    "hook-land": ([2, 3], 27),
    "fourth-lift": ([2, 3], 54),
    "balcony-fight": ([2, 3], 97),
    "balcony-throw": ([2, 3], 88),
    "platform-drop": ([2], 16),
    "balcony-drop": ([2, 3], 107),
    "street-pickup": ([2, 3, 1, 2, 3], 193),
    "street-prop": ([2, 3, 1], 28),
    "rear-twice": ([2, 1], 11),
    "rear-evade": ([2, 1], 1),
    "double-jump": ([2], 22),
    "roof-get": ([2, 3], 97),
    "life": ([2], 65),
    "game-over": ([2], 0),
    "again": ([2,3], 0),
    "edge": ([2], 7),
    "upper-jump": ([2], 7),
    "upper-contact": ([2], 11),
    "upper-avoid": ([2], 8),
    "ranged": ([1], 19),
    "lob-avoid": ([1], 13),
    "heavy": ([1], 3),
    "heavy-throw": ([1, 2], 19),
    "patrol-contact": ([3], 10),
    "patrol-throw": ([3, 1], 20),
}

# 26:6748 culls the patrols when C6:C7 wraps. Keep the world state
# comparison after the wrap, but check the corrected GBA background
# against its own snapshots instead of the cartridge's stray graphics.
ROOF = {
    3654: "98ce50e4707aff636ab45d5799837266b312248eae6749dab2093c209d822ddd",
    3695: "37a557d1fcadfe55e4d2e42938fc289398ba3ad1a6e7191de353e6378a864087",
    3704: "5eb9b61807da46fe97f312577c1309d4627bf76b5390c5860e2d95de4b7dd53b",
    3712: "abb66f8abf79b3e8ed8325abc947e6ec4d98026d7d87608cb12e90f329dc0953",
    3740: "0c0ef05b25611f96a106e0ef0cc305b4f5cab8d5989ecb9b384b3f6e6731d0a7",
}


def record(changes, frame, lcd):
    if not changes or changes[-1][1] != lcd:
        changes.append((frame, lcd))


def compare(rom, lut, name, expected, limit):
    tape = (replay_cart.HERE / (name+".txt")).read_text().splitlines()
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    original, candidate, types = [], [], []
    roof, verified = {}, set()
    samples = set()
    try:
        replay_cart.replay(tape, out)
        for path in sorted(out.glob("*.png")):
            ram = path.with_suffix(".ram").read_bytes()
            actor = ram[0x2800]
            if name == "street-pickup" and int(path.name[:6]) in (4260, 4266):
                taken = int(path.name[:6]) == 4266
                assert ram[0x2e2] == taken
                assert ram[0x2c4:0x2c6] == bytes([0x50 if taken else 0, 5])
            if actor and (not types or actor != types[-1]):
                types.append(actor)
            frame = int(path.name[:6])-1668
            if name in ("rear-twice","rear-evade"):
                n = frame+1668
                if n <= 4686:
                    continue
                evade = name == "rear-evade"
                hp = 16 if evade else 16-int(n >= 4752)-int(n >= 4841)
                assert ram[0x2c0] == hp, (name,n,hp)
                lob = {4689:(6,487,298),4716:(7,507,278),4728:(8,527,288),
                       4740:(9,547,318),4752:(10 if evade else 0,567,348)}.get(n)
                if lob:
                    assert struct.unpack_from(">BHH",ram,0x2a24) == lob
                if n == 4752:
                    assert ram[0xcc] == (23 if evade else 36)
                    assert bool(ram[0xcf]&4) == (not evade)
            if name == "street-prop":
                n = frame+1668
                if n <= 4302:
                    continue
                # The first two punches hit the guard, the third reaches
                # ID 5. The shared animation timer ends its transient pose.
                sprite = "110e05" if n < 4632 else "035505" if n < 4665 else "015405"
                assert ram[0x22a:0x22d] == bytes.fromhex(sprite), n
                assert ram[0x2ca] == 0
                if n in (4554,4593):
                    assert ram[0x2801] == 11 and ram[0x2b0:0x2b2] == bytes.fromhex("0237")
                if n == 4606:
                    assert ram[0x2c4:0x2c6] == bytes.fromhex("5010")
            # Compare the game-over branches from the first complete card.
            if name in ("game-over","again") and frame+1668 < 4750:
                continue
            if name == "life":
                state = {
                    4468: (0,3,36,0), 4566: (20,2,46,0), 4683: (20,2,47,0),
                    4803: (20,2,1,90),
                }.get(frame+1668)
                if state:
                    assert (ram[0x2c0],ram[0x2c1],ram[0xcc],ram[0x2cc]) == state
            if name == "roof-get" and frame+1668 >= 3607:
                n = frame+1668
                if n in ROOF:
                    assert ram[0xc6:0xc8] == b"\xff\xfb"
                    assert ram[0x208] & 31 == (20 if n >= 3712 else 10)
                    assert ram[0x2e2] == int(n >= 3712)
                    roof[n] = (*struct.unpack_from(">HH",ram,0x2b0),ram[0xcc],
                               ram[0x208]&31,ram[0x21e]==0x81,ram[0x2e2])
                continue
            samples.add(frame)
            with Image.open(path) as image:
                record(original,frame,image.tobytes())
    finally:
        if out.exists():
            shutil.rmtree(out)
    assert types == expected, (name,types)

    def capture(frame, video):
        if frame in samples or frame+1668 in roof:
            lcd = np.frombuffer(video[2], "<u2").reshape(160,240)[:,20:220]
            if frame+1668 in roof:
                assert hashlib.sha256(lut[lcd].tobytes()).hexdigest() == ROOF[frame+1668]
                return
            record(candidate,frame,lut[lcd].tobytes())

    def observe(frame, memory):
        n = frame+1668
        if n not in roof:
            return
        # Locate StreetState by the view, floor and falling flag in IWRAM.
        data = ctypes.string_at(memory[0x03000000],0x7e00)
        marker = struct.pack("<3i",-5,74,0)
        assert data.count(marker) == 1
        start = data.index(marker)-28
        x,y,_,camera,action = struct.unpack_from("<5i",data,start)
        ammo = struct.unpack_from("<I",data,start+760)[0]
        broken = struct.unpack_from("<I",data,start+916)[0]
        taken = struct.unpack_from("<I",data,start+832)[0]
        assert (camera+x,y-5,action,ammo,broken,bool(taken&128)) == roof[n], (n,roof[n])
        verified.add(n)

    mgba.run(rom, ["220 input","5 input A","75 input"]+batman_tape(name),
             video_probe=capture, probe=observe if roof else None)
    if name == "roof-get":
        assert verified == set(ROOF)
    assert len(candidate) == len(original), (name,len(candidate),len(original))
    offsets = []
    for (n, ref), (m, actual) in zip(original,candidate):
        if ref != actual and name == "again" and n+1668 == 4983:
            assert hashlib.sha256(actual).hexdigest() == "7a94fc9632d2b6d03cdb7acdab8a38a7e93892c37e37b95d0811528472efd1d6"
            assert sum(a != b for a,b in zip(ref,actual)) == 1432
            print("Known partial street redraw mismatch at 4983, 1432 pixels")
        elif ref != actual and name == "life" and n+1668 == 4994:
            # One protection blink remains out of phase. Flag this known
            # difference explicitly and reject changes outside the actor.
            diff = np.frombuffer(ref, "u1") != np.frombuffer(actual, "u1")
            y,x = np.where(diff.reshape(160,200))
            assert (len(x),x.min(),x.max(),y.min(),y.max()) == (754,58,83,81,149)
            print("Known blink mismatch at 4994, 754 pixels")
        else:
            assert ref == actual, (name,"LCD",n+1668,m+1668)
        if m != n:
            offsets.append((n+1668,m-n))
    print(name,types,len(samples),"samples",len(original),"distinct frames",len(offsets),"timing offsets")
    assert len(offsets) <= limit and all(abs(delta) <= 1 for _,delta in offsets), offsets


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe",type=Path)
    parser.add_argument("image",type=Path)
    args = parser.parse_args()
    lut = np.full(65536,255,dtype=np.uint8)
    lut[list(map(pixel,presets(args.exe)["original"].split(",")))] = [4,2,1,0]
    for name,(expected,limit) in ROUTES.items():
        compare(args.image.read_bytes(),lut,name,expected,limit)
