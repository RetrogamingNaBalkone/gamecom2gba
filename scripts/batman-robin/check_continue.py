"""Exercise 2A:60AA for every Continue destination after the Nightmare loss."""
import argparse
import ctypes
import os
import subprocess
import struct
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

from PIL import Image

import replay_cart as cart
from check_blink import check_entry, set_clock
from check_guards import mgba, np, pixel, presets
from check_palette_frames import DIAGNOSTIC, batman_tape


def inventory(builds,section):
    """At the Nightmare prompt give both ammo slots different remaining counts."""
    def diagnostic(code):
        anchor = "uint16_t at = c->pc;"
        assert code.count(anchor)==1
        return code.replace(anchor,anchor+f"""
        if (at == 0x60aa && rb(c,0x27) == 0x2a) {{
            wb(c,0xc8,{section});
            wb(c,0x208,0x83);
            wb(c,0x209,0);
            wb(c,0x20a,0x87);
            wb(c,0x216,1);
        }}""")
    stage = cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        exe,bios,game = cart.prepare_capture(stage,False,diagnostic)
        lines = (cart.HERE/"again.txt").read_text().splitlines()[:-80]
        steps = [" ".join([n,"input",*keys]) for n,_,*keys in (line.split() for line in lines)]
        tape,frames = cart.decode_tape(cart.BOOT+steps+["200 view","110 view"])
        data = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,check=True,
                              env={k:v for k,v in os.environ.items() if not k.startswith("INDY_")},
                              capture_output=True).stdout
        assert len(data)==2*cart.SNAPSHOT
        expected = {}
        for i,(frame,_) in enumerate(frames):
            r = data[i*cart.SNAPSHOT+32000:(i+1)*cart.SNAPSHOT]
            expected[frame] = (r[0xc8],r[0x216],r[0x208],r[0x209],r[0x20a])
        from check_equipment import hud_mask
        ref = np.frombuffer(data,"u1",32000,cart.SNAPSHOT).reshape(160,200)
        for folder,palette in builds:
            actual = {}
            lut = np.full(65536,255,dtype=np.uint8)
            lut[list(map(pixel,palette.split(",")))] = [4,2,1,0]
            def probe(n,mem):
                frame = n+1668
                if frame<3000:
                    return
                base = mem[0x03000000]
                if frame==3000:
                    marker = struct.pack("<4i",70,109,0,0)
                    raw = ctypes.string_at(base,0x7e00)
                    assert raw.count(marker)==1
                    probe.offset = raw.index(marker)
                s = (ctypes.c_int*238).from_address(base+probe.offset)
                if frame==4970:
                    assert s[232]==0
                    s[237],s[180],s[181],s[190],s[191] = section,1,18,3,7
                if frame in expected:
                    assert s[181]==18
                    actual[frame] = (s[237],s[180],128+s[190],0,128+s[191])
                    if frame==5390:
                        probe.mask = hud_mask(mem)
            def screen(n,video):
                if n+1668==5390:
                    lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
                    if section in (3,5,9,10,11,12,13):
                        # NEXT_CARD goes to equipment (3) or hero selection.
                        # There is no gameplay BG0 until the next selection.
                        assert np.array_equal(lcd,ref),(section,np.count_nonzero(lcd!=ref))
                        return
                    mask = probe.mask
                    assert mask.any() and np.array_equal(lcd[10:24,85:116][mask],
                                                         ref[10:24,85:116][mask]),(section,folder)
            mgba.run((folder/"batman-robin.gba").read_bytes(),
                     ["220 input","5 input A","75 input"]+batman_tape("again")+["230 input"],
                     probe=probe,video_probe=screen)
            assert actual==expected,(folder.name,section,expected,actual)
        print("Continue inventory",section,expected)
    finally:
        rmtree(stage)


def reference(section, dest):
    tape = (cart.HERE/"again.txt").read_text().splitlines()
    steps = [" ".join([n,"input",*keys]) for n,_,*keys in (line.split() for line in tape)]
    cart.replay(steps[:-80]+["1 view"]*310,dest,loss_section=section)


def compare(section, root, image, colors, aligned=False):
    lut = np.full(65536,255,dtype=np.uint8)
    lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
    offset = None
    checkpoint = None
    frames = {}
    spawn = []
    # First actor update after the wipe on each direct restart. Align
    # only in a separate replay, after validating both independent rolls.
    first,cart_frame = {0:(5143,5142),4:(5140,5140),6:(5141,5140),
                        7:(5146,5145)}.get(section,(None,None))
    if first:
        before = (root/f"{cart_frame-1:06}-view.ram").read_bytes()
        entry = (root/f"{cart_frame:06}-view.ram").read_bytes()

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
        if first and n == first-1 and aligned:
            set_clock(memory,before)
        if n == first:
            if section in (4,6):
                assert (st[15],st[24],st[87],st[96]) == (
                    (0,0,15,15) if st[207]<128 else (15,15,0,0))
                spawn.append((st[207],int(st[87]==15)))
            else:
                if section == 7:
                    assert st[177] == (3 if st[207]<128 else 1)
                else:
                    check_entry(st[207],st[177])
                spawn.append((st[207],st[177]))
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
    if first:
        roll = (entry[0x112]+entry[0xb4]-10)&255
        kind = entry[0x2800]
        if section in (4,6):
            kind = int(entry[0x2810]==15)
            assert kind == int(roll<128) and (entry[0x28cd]==15) != bool(kind)
        elif section == 7:
            assert kind == (3 if roll<128 else 1)
        else:
            check_entry(roll,kind)
        print("Continue",section,"cart/GBA (T, choice)",(roll,kind),spawn[0],"aligned",aligned)
        if aligned:
            assert spawn[0] == (roll,kind)
        elif spawn[0][1] != kind:
            return compare(section,root,image,colors,aligned=True)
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


def isolated_room(path,palette):
    """Diagnostic. Skip to the end of the second boss fight, then use Normal menus."""
    events,screens = [],{}
    lut = np.full(65536,255,dtype=np.uint8)
    lut[list(map(pixel,palette.split(",")))] = [4,2,1,0]
    intro = ["220 input","5 input A","75 input"]+batman_tape("jump")[:17]
    end = sum(int(s.split()[0]) for s in intro)
    def observe(n,memory):
        if n < end:
            return
        if n == end:
            base = memory[0x03000000]
            marker = struct.pack("<4i",70,109,0,0)
            data = ctypes.string_at(base,0x7e00)
            assert data.count(marker)==1
            observe.addr = base+data.index(marker)
        s = (ctypes.c_int*562).from_address(observe.addr)
        if n == end:
            s[237],s[231],s[168] = 8,1,0
        if s[237] not in (9,10,11):
            return
        if not events:
            s[182] = s[232] = 1
        song = ctypes.c_uint32.from_address(memory[0x02000000]+684).value
        events.append((n,s[182],s[232],s[275],s[284],s[247],song,s[266],(s[561]//18)&255))
    def capture(n,video):
        if events:
            screens[n] = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
    def route():
        yield from intro+["310 input","6 input A"]
        for _ in range(150):
            if events:
                break
            yield "1 input"
        assert events
        # Match the confirmation on cartridge frame 4990 relative to 4166.
        yield from ["824 input","5 input A","310 input","5 input A","438 input"]
    mgba.run(path.read_bytes(),route(),probe=observe,video_probe=capture)
    return events,screens


def check_room(root,path,palette,isolated=False):
    if isolated:
        events,screens = isolated_room(path,palette)
    else:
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
    parser.add_argument("--isolated-room",action="store_true",help="Start the room test from boss defeat")
    parser.add_argument("--section",type=int,choices=range(14))
    parser.add_argument("--inventory",action="store_true",help="Compare two partly spent slots after Continue")
    args = parser.parse_args()
    colors = presets(args.candidate/"gamecom2gba.exe")
    builds = [(args.candidate,colors["original"])]
    if args.matrix:
        builds.extend([(args.matrix/"grayscale",colors["grayscale"]),
                       (args.matrix/"diagnostic",DIAGNOSTIC)])
    if args.room or args.blink or args.isolated_room:
        dest = cart.ROOT/"build/batman-robin"/uuid4().hex
        try:
            if args.blink:
                check_blink(dest,builds)
            else:
                room_reference(dest)
                for path,palette in builds:
                    check_room(dest,path/"batman-robin.gba",palette,args.isolated_room)
        finally:
            if dest.exists():
                rmtree(dest)
        raise SystemExit
    for section in range(14) if args.section is None else [args.section]:
        if args.inventory:
            inventory(builds,section)
            continue
        dest = cart.ROOT/"build/batman-robin"/uuid4().hex
        try:
            reference(section,dest)
            for path,palette in builds:
                compare(section,dest,(path/"batman-robin.gba").read_bytes(),palette)
        finally:
            if dest.exists():
                rmtree(dest)
