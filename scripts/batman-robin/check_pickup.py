"""Exercise pickups and the rooftop target in disposable copies."""
import argparse
from pathlib import Path
import shutil
import struct
from uuid import uuid4

from check_guards import mgba, np, Image, pixel, presets, record, replay_cart
from check_palette_frames import DIAGNOSTIC, batman_tape


def compare(image, lut, x):
    # 21:75AE gives Batman a right edge of 84 in action 23 at the start.
    prefix = (replay_cart.HERE/"low-strike.txt").read_text().splitlines()[:17]
    lines = prefix + ["1 stand"]*6 + ["1 down DOWN"]*24 + ["1 rest"]*42
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    original, candidate = [], []
    try:
        replay_cart.replay(lines, out, pickup_xy=(x,381))
        for path in sorted(out.glob("*.png")):
            frame = int(path.name[:6])
            if frame <= 2443:
                continue
            ram = path.with_suffix(".ram").read_bytes()
            taken = x == 84 and frame >= 2450
            assert ram[0x233:0x236] == (bytes(3) if taken else bytes.fromhex("215308"))
            assert ram[0x2c4:0x2c8] == bytes([0x50 if taken else 0,0,0,0])
            assert ram[0x2e2] == int(taken)
            with Image.open(path) as lcd:
                record(original,frame,lcd.tobytes())
    finally:
        if out.exists():
            shutil.rmtree(out)

    def capture(frame, video):
        if frame+1668 > 2443:
            lcd = np.frombuffer(video[2], "<u2").reshape(160,240)[:,20:220]
            record(candidate,frame+1668,lut[lcd].tobytes())

    marker = struct.pack("<2H",63,66)+bytes([226])*13
    assert image.count(marker) == 1
    test = image.replace(marker,struct.pack("<2H",x,381)+marker[4:])
    mgba.run(test,["220 input","5 input A","75 input"]+lines,video_probe=capture)
    assert len(original) == len(candidate), (x,len(original),len(candidate))
    for (a,ref),(b,actual) in zip(original,candidate):
        assert ref == actual and abs(a-b) <= (3 if x == 84 else 2), (x,a,b)
    print("Relocated pickup",x,len(original),"LCD updates matched")


def target(image, lut, punch):
    # Keep both the relative position and original descriptors of records 0 and 7.
    prefix = (replay_cart.HERE/"jump.txt").read_text().splitlines()[:17]
    lines = prefix + ["1 hit D" if punch else "1 shoot B"]*6 + ["1 wait"]*75
    if punch:
        lines += ["1 crouch DOWN"]*51
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    original, candidate = [], []
    try:
        replay_cart.replay(lines, out, target_xy=(74,338))
        for path in sorted(out.glob("*.png")):
            frame = int(path.name[:6])
            if frame <= 2443:
                continue
            ram = path.with_suffix(".ram").read_bytes()
            broken = punch and frame >= 2455
            picked = punch and frame >= 2525
            assert ram[0x21e:0x221] == bytes.fromhex("811e00" if broken else "572400")
            assert ram[0x230:0x233] == bytes.fromhex("000000" if picked else "215207" if broken else "205207")
            assert ram[0x208] & 31 == (20 if picked else 10 if punch else 9)
            assert ram[0x2e2] == int(picked)
            with Image.open(path) as lcd:
                record(original,frame,lcd.tobytes())
    finally:
        if out.exists():
            shutil.rmtree(out)

    def capture(frame, video):
        if frame+1668 > 2443:
            lcd = np.frombuffer(video[2], "<u2").reshape(160,240)[:,20:220]
            record(candidate,frame+1668,lut[lcd].tobytes())

    marker = struct.pack("<HHB",223,42,230)
    assert image.count(marker) == 1
    first = image.index(marker)
    hidden = first + 6*20
    assert image[hidden:hidden+4] == struct.pack("<HH",232,52)
    test = bytearray(image)
    struct.pack_into("<HH",test,first,74,338)
    struct.pack_into("<HH",test,hidden,83,348)
    gba = [line.replace("hit D","hit B").replace("shoot B","shoot R") for line in lines]
    mgba.run(bytes(test),["220 input","5 input A","75 input"]+gba,video_probe=capture)
    assert len(candidate) == len(original), (punch,len(candidate),len(original))
    for (a,ref),(b,actual) in zip(original,candidate):
        assert ref == actual and abs(a-b) <= 2, (punch,a,b)
    print("Relocated target","punch" if punch else "throw",len(original),"LCD updates matched")


def prop(image, lut, index, low):
    # Keep the original height. The standing punch ends at world Y 339,
    # so it connects at Y 335 and passes above the prop at Y 342.
    x,y = {5:(586,335), 6:(1740,342)}[index]
    prefix = (replay_cart.HERE/"jump.txt").read_text().splitlines()[:17]
    attack = ["1 down DOWN"]*6 + ["1 strike DOWN D"]*6 if low else ["1 strike D"]*6
    lines = prefix + attack + ["1 wait"]*((100 if low else 90)-len(attack))
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    original, candidate = [], []
    try:
        replay_cart.replay(lines,out,fixture_id=index,fixture_xy=(74,y))
        for path in sorted(out.glob("*.png")):
            frame = int(path.name[:6])
            if frame <= 2443:
                continue
            ram = path.with_suffix(".ram").read_bytes()
            slot = 0x22a+3*(index-5)
            hit = frame >= (2450 if low else 2454) and (low or index == 5)
            expected = bytes((3,0x55,index)) if hit else bytes((0x11,0x0e,index))
            assert ram[slot:slot+3] == expected and not ram[0x2ca], (index,low,frame)
            if not low and frame == 2455:
                assert struct.unpack_from(">4H",ram,0x28a) == (70,90,329,339)
            with Image.open(path) as lcd:
                record(original,frame,lcd.tobytes())
    finally:
        if out.exists():
            shutil.rmtree(out)

    def capture(frame, video):
        if frame+1668 > 2443:
            lcd = np.frombuffer(video[2], "<u2").reshape(160,240)[:,20:220]
            record(candidate,frame+1668,lut[lcd].tobytes())

    marker = struct.pack("<HH",x,y)+bytes([234])*13
    assert image.count(marker) == 1
    test = image.replace(marker,struct.pack("<HH",74,y)+marker[4:])
    # Translate only the trailing D, keeping DOWN intact.
    gba = [line[:-1]+"B" if line.endswith(" D") else line for line in lines]
    mgba.run(test,["220 input","5 input A","75 input"]+gba,video_probe=capture)
    assert len(candidate) == len(original), (index,low,len(original),len(candidate))
    for (a,ref),(b,actual) in zip(original,candidate):
        assert ref == actual and abs(a-b) <= 2, (index,low,a,b)
    print("Relocated object", index, "low" if low else "standing", len(original),"LCD updates matched")


def gate(image, lut, quota):
    """Isolate the camera cap and GO in separate cartridge and GBA copies."""
    lines = (replay_cart.HERE/"fight.txt").read_text().splitlines()
    steps = batman_tape("fight")
    if quota:
        args = {"first_quota":1}
        # Stage 2 has the same quota bytes followed by a different gate.
        # The street record ends with a zero alignment word.
        marker = bytes([20,20,25,25,30,30,35,35,0,0])
        replacement = bytes([20,20,1,25,30,30,35,35,0,0])
        lines += ["1 wait"]*465
        # Allow the final LCD change to arrive up to two refreshes late.
        steps += ["467 wait"]
    else:
        args = {"first_limit":202}
        marker = struct.pack("<4H",800,2300,65535,2290)
        replacement = struct.pack("<4H",202,2300,65535,2290)
    assert image.count(marker) == 1
    test = image.replace(marker,replacement)
    original, candidate = [], []
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        replay_cart.replay(lines,out,**args)
        for path in sorted(out.glob("*.png")):
            frame = int(path.name[:6])
            if frame <= 2443:
                continue
            ram = path.with_suffix(".ram").read_bytes()
            if quota:
                assert ram[0xd3] == int(frame >= 2553)
                assert ram[0xea:0xec] == bytes([int(frame < 2553),25])
                assert bool(ram[0xd2]&2) == (frame >= 2553)
            elif frame >= 2490:
                assert ram[0xc4:0xc6] == bytes([0,6])
            with Image.open(path) as lcd:
                record(original,frame,lcd.tobytes())
    finally:
        if out.exists():
            shutil.rmtree(out)

    def capture(frame, video):
        if frame+1668 > 2443:
            lcd = np.frombuffer(video[2], "<u2").reshape(160,240)[:,20:220]
            record(candidate,frame+1668,lut[lcd].tobytes())

    mgba.run(test,["220 input","5 input A","75 input"]+steps,video_probe=capture)
    assert len(candidate) == len(original), (args,len(original),len(candidate))
    for (a,ref),(b,actual) in zip(original,candidate):
        assert ref == actual and abs(a-b) <= 2, (args,a,b)
    print(args,len(original),"LCD updates matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe",type=Path)
    parser.add_argument("image",type=Path)
    parser.add_argument("--matrix",type=Path,help="Also verify the target on grayscale and diagnostic builds")
    args = parser.parse_args()
    lut = np.full(65536,255,dtype=np.uint8)
    lut[list(map(pixel,presets(args.exe)["original"].split(",")))] = [4,2,1,0]
    for x in (84,85):
        compare(args.image.read_bytes(),lut,x)
    for punch in (True,False):
        target(args.image.read_bytes(),lut,punch)
    for index,low in ((5,False),(6,False),(6,True)):
        prop(args.image.read_bytes(),lut,index,low)
    for quota in (True,False):
        gate(args.image.read_bytes(),lut,quota)
    if args.matrix:
        for key, colors in (("grayscale",presets(args.exe)["grayscale"]), ("diagnostic",DIAGNOSTIC)):
            lut.fill(255)
            lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
            target((args.matrix/key/"batman-robin.gba").read_bytes(),lut,True)
            gate((args.matrix/key/"batman-robin.gba").read_bytes(),lut,True)
