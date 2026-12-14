"""Exercise 2A:60AA for every Continue destination after the Nightmare loss."""
import argparse
import ctypes
import struct
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

from PIL import Image

import replay_cart as cart
from check_guards import mgba, np, pixel, presets
from check_palette_frames import DIAGNOSTIC, batman_tape


def reference(section, dest):
    tape = (cart.HERE/"again.txt").read_text().splitlines()
    steps = [" ".join([n,"input",*keys]) for n,_,*keys in (line.split() for line in tape)]
    cart.replay(steps[:-80]+["1 view"]*310,dest,loss_section=section)


def compare(section, root, image, colors):
    lut = np.full(65536,255,dtype=np.uint8)
    lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
    offset = None
    checkpoint = None
    frames = {}

    def observe(frame, memory):
        nonlocal offset, checkpoint
        n = frame+1668
        if n < 3000:
            return
        ram = memory[0x03000000]
        if offset is None:
            data = ctypes.string_at(ram,0x7e00)
            marker = struct.pack("<4i",70,109,0,0)
            assert data.count(marker) == 1
            offset = data.index(marker)
        st = (ctypes.c_int*238).from_address(ram+offset)
        if n == 4970:
            # At the prompt only. Do not select the new area or restore lives.
            assert st[232] == 0
            st[237],st[190] = section,3
        if n == 5150:
            checkpoint = (st[237],st[182],st[232],st[205],st[190])

    def capture(frame, video):
        n = frame+1668
        if n >= 5080:
            lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            assert 255 not in lcd, (section,n)
            frames[n] = lcd

    mgba.run(image,["220 input","5 input A","75 input"]+batman_tape("again")+["230 input"],
             probe=observe,video_probe=capture)
    ram = (root/"005150-view.ram").read_bytes()
    target = 9 if section in (10,11) else 12 if section == 13 else section
    assert ram[0xbf] == 3
    assert checkpoint == (ram[0xc8],ram[0x2c0],ram[0x2c1],int.from_bytes(ram[0x2c4:0x2c8],"big"),
                          ram[0x208]&31) == (target,20,1,0,3), (section,checkpoint)
    with Image.open(root/"005150-view.png") as original:
        anchor = np.array(original)
    hits = [n for n,lcd in frames.items() if np.array_equal(anchor,lcd)]
    assert hits and min(abs(n-5150) for n in hits)<=6, (section,hits[:5])
    if target in (3,5,8,9,12):
        # Check both edges of the card, including the final complete frame.
        expected = []
        for n in range(5081,5260):
            with Image.open(root/f"{n:06}-view.png") as original:
                if np.array_equal(anchor,np.asarray(original)):
                    expected.append(n)
        assert hits == expected, (section,hits[:1],hits[-1:])
    print("Continue",section,"to",target,"anchor",hits[0],hits[-1])


def check_blink(dest,builds):
    # The first switch precedes the first blink. The second comes while
    # NO is inverted. Both use the same Nightmare route as again.txt.
    steps = batman_tape("again")[:320]
    tail = ["1 input RIGHT"]*6+["1 input"]*98+["1 input LEFT"]*6+["1 input"]*136
    cart.replay(steps+[s.replace("input","view") for s in tail],dest)
    original = {}
    for p in sorted(dest.glob("*-view.png")):
        with Image.open(p) as im:
            original[int(p.name[:6])] = im.tobytes()

    def changes(frames):
        result = []
        for n,image in frames.items():
            if not result or image != result[-1][1]:
                result.append((n,image))
        return result

    expected = changes(original)
    assert len(original) == len(tail) and len(expected) == 9
    for path,colors in builds:
        lut = np.full(65536,255,dtype=np.uint8)
        lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
        frames = {}
        def capture(frame,video):
            n = frame+1668
            if n in original:
                lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                frames[n] = lut[lcd].tobytes()
        mgba.run((path/"batman-robin.gba").read_bytes(),
                 ["220 input","5 input A","75 input"]+steps+tail,video_probe=capture)
        actual = changes(frames)
        assert len(actual) == len(expected), [n for n,_ in actual]
        for (n,a),(k,b) in zip(expected,actual):
            assert a == b and abs(n-k) <= 2,(n,k)
        print("Continue NO and YES blink matched",len(actual),"states")


def room_reference(dest):
    steps = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
    steps += ["9 input RIGHT"]*5+["9 input"]*40+["4 input D","11 input"]*22
    steps += ["905 input","6 input A"]+["5 view"]*45+["1 view"]*295+["5 view"]*76+["5 view A"]
    steps += ["1 view"]*310+["1 view A"]*5+["1 view"]*430
    cart.replay(steps,dest,aim_loss=True)


def check_room(root,path,palette):
    import check_vault
    events,screens = check_vault.compare(root,path,palette,lift=True,vines=True,
                                         boss=True,aim=True,room_loss=True)
    start = events[0][0]
    def ram(n):
        return (root/f"{n:06}-view.ram").read_bytes()
    assert ram(4429)[0x2c0:0x2c2] == bytes((0,0))
    assert ram(4996)[0x2c0:0x2c2] == bytes((20,3))
    assert ram(5250)[0xd5] == 2 and ram(5400)[0xd5] == 3
    assert ram(5400)[0xea:0xec] == bytes(2) and ram(5400)[0x2cb] == 1
    death = next(n-start for n,hp,*_ in events if not hp)
    # The first side attacker reaches pose 13 with E8:E9 both at 6.
    assert ram(4393)[0x2c0] and not ram(4394)[0x2c0]
    assert abs(death-(4394-4166)) <= 3 and events[death][1:5] == (0,0,6,6)
    assert events[death][-1] == ram(4429)[0xff] == 99
    assert events[936][1:5] == (20,3,*ram(4996)[0xe8:0xea])
    assert events[1250][6] == 1
    assert ram(5400)[0xe8:0xea] == bytes(2)
    assert ram(5488)[0x310] == 11 and ram(5488)[0xff] > 224
    attack = next(e for e in events if e[0] > start+1200 and e[7] == 11)
    assert attack[8] > 224 and attack[5] == 32
    for frame,hp,damage in [(5539,19,1),(5685,18,1),(5708,16,2)]:
        hit = next(e for e in events if e[1] == hp)
        assert ram(frame)[0x2c0] == hp and ram(frame-1)[0x2c0] == hp+damage
        assert abs(hit[0]-start-(frame-4166)) <= 3, (frame,hit)
    # Ordinary loss finishes service 81 in one refresh. The timer
    # expiry in check_vault.py instead catches the first E alone.
    for frame,offset in [(4575,death+178),(4576,death+179),(4577,death+180),(5100,970),(5250,1085)]:
        with Image.open(root/f"{frame:06}-view.png") as original:
            assert np.array_equal(screens[start+offset],np.asarray(original)),frame
    # With E8:E9 reset no stale descriptor obscures the yard.
    prev = None
    last = start+1200
    for frame in range(5400,5712):
        with Image.open(root/f"{frame:06}-view.png") as original:
            lcd = np.array(original)
        if np.array_equal(prev,lcd):
            continue
        tick = start+frame-4166
        matches = [k for k in range(tick-6,tick+7)
                   if k > last and k in screens and np.array_equal(screens[k],lcd)]
        assert matches,frame
        last,prev = matches[0],lcd
    print("Normal Continue from the reticle room, prompt, card, hero, yard attack and three damage events matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    parser.add_argument("--blink",action="store_true",help="Switch between Continue choices and wait")
    parser.add_argument("--room",action="store_true",help="Lose the last life in the first reticle room")
    parser.add_argument("--section",type=int,choices=range(14))
    args = parser.parse_args()
    colors = presets(args.candidate/"gamecom2gba.exe")
    builds = [(args.candidate,colors["original"])]
    if args.matrix:
        builds.extend([(args.matrix/"grayscale",colors["grayscale"]),
                       (args.matrix/"diagnostic",DIAGNOSTIC)])
    if args.room or args.blink:
        dest = cart.ROOT/"build/batman-robin"/uuid4().hex
        try:
            if args.blink:
                check_blink(dest,builds)
            else:
                room_reference(dest)
                for path,palette in builds:
                    check_room(dest,path/"batman-robin.gba",palette)
        finally:
            if dest.exists():
                rmtree(dest)
        raise SystemExit
    for section in range(14) if args.section is None else [args.section]:
        dest = cart.ROOT/"build/batman-robin"/uuid4().hex
        try:
            reference(section,dest)
            for path,palette in builds:
                compare(section,dest,(path/"batman-robin.gba").read_bytes(),palette)
        finally:
            if dest.exists():
                rmtree(dest)
