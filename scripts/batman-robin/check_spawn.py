"""Cold-boot direction changes on the first street, on both sides of the input boundary."""
from batman_boot import skip_intro
import argparse
import ctypes
from pathlib import Path
from shutil import rmtree
from struct import pack, unpack_from
from uuid import uuid4

from PIL import Image

import replay_cart
from check_guards import batman_tape, mgba, np, pixel, presets, record
from check_palette_frames import DIAGNOSTIC


def check_intro(builds):
    """Cold boot from the first license column through the complete menu."""
    out = replay_cart.ROOT / "build/batman-robin" / uuid4().hex
    start, end = 1516, 2972
    expected = []
    try:
        replay_cart.replay(["1 intro"]*(end-start+1),out,license_card=True)
        for n in range(start,end+1):
            with Image.open(out/f"{n:06}-intro.png") as screen:
                expected.append(screen.tobytes())
    finally:
        if out.exists():
            rmtree(out)
    for palette, rom, lut in builds:
        seen = 0
        def capture(n,video):
            nonlocal seen
            # mGBA displays the first column on refresh 3 after reset.
            if n < 3:
                return
            raw = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
            assert n == seen+3
            assert lut[raw].tobytes() == expected[seen], (palette,n,start+seen)
            seen += 1
        mgba.run(rom,[f"{len(expected)+2} input"],video_probe=capture)
        assert seen == len(expected)
        print(palette,seen,"consecutive license, title, signal and menu frames matched")


def check_skip(builds):
    """One A edge per screen. Holding A must not skip the moving signal."""
    for palette, rom, lut in builds:
        signal = []
        def reference(n,video):
            if 377 <= n < 457:
                signal.append(bytes(video[2]))
        mgba.run(rom,["456 input"],video_probe=reference)
        held = []
        def capture_held(n,video):
            if n > 220:
                held.append(bytes(video[2]))
        mgba.run(rom,["220 input","80 input A"],video_probe=capture_held)
        assert len(signal) == 80 and len(set(signal)) >= 3 and held == signal, palette
    tail = ["1 menu A"]*5 + ["1 menu"]*44
    for wait,first in ((218,44),(408,37),(851,37),(1312,37),(1420,29)):
        out = replay_cart.ROOT / "build/batman-robin" / uuid4().hex
        try:
            replay_cart.replay([f"{wait} input"]+tail,out,license_card=True)
            frames = []
            for n in range(1,len(tail)+1):
                with Image.open(out/f"{1515+wait+n:06}-menu.png") as screen:
                    frames.append(screen.tobytes())
            menu = frames[-1]
            assert frames.index(menu)+1 == first and all(f == menu for f in frames[first-1:])
        finally:
            if out.exists():
                rmtree(out)
        for palette, rom, lut in builds:
            seen = 0
            def capture(n,video):
                nonlocal seen
                if n <= wait+2:
                    return
                raw = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                assert lut[raw].tobytes() == menu, (palette,wait,n)
                seen += 1
            prefix = [f"{wait+2} input"] if wait >= 375 else ["200 input","5 input A","15 input"]
            mgba.run(rom,prefix+tail,video_probe=capture)
            assert seen == len(tail)
        print("Menu after",wait,"refreshes, cartridge delay",first,"GBA signal skip 1")


def check(builds, robin, direction, late):
    reveal = 2960 if robin else 2355
    steps = batman_tape("robin-street")[:-1] if robin else batman_tape("jump")[:9]
    delay = (9 if robin else 25) + late
    tape = steps + [f"{delay} wait"] + ["1 move " + direction] * 45
    original = []
    out = replay_cart.ROOT / "build/batman-robin" / uuid4().hex
    try:
        replay_cart.replay(tape, out)
        for path in sorted(out.glob("*-move.png")):
            frame = int(path.name[:6])
            with Image.open(path) as image:
                record(original, frame, image.tobytes())
        assert frame - original[0][0] == 44
        ram = (out / f"{reveal:06}-move.ram").read_bytes()
        x = (68 if direction == "LEFT" else 74) + (2 if direction == "LEFT" else -2)*late
        assert unpack_from(">HH", ram, 0x2b0) == (x, 355 if robin else 348)
        assert ram[0xcc] == (1 if late and direction == "LEFT" else 15)
    finally:
        if out.exists():
            rmtree(out)

    for palette, rom, lut in builds:
        actual = []
        def capture(frame, video):
            n = frame + 1668
            if n >= original[0][0]:
                lcd = np.frombuffer(video[2], "<u2").reshape(160, 240)[:, 20:220]
                record(actual, n, lut[lcd].tobytes())

        mgba.run(rom, skip_intro() + tape, video_probe=capture)
        context = ("Robin" if robin else "Batman", direction, late, palette)
        assert len(actual) == len(original), (context, len(actual), len(original))
        shifts = []
        for (f, ref), (g, got) in zip(original, actual):
            assert ref == got and abs(g-f) <= 1, (context, f, g)
            if f != g:
                shifts.append(g-f)
        print(*context, len(original), "poses including reveal,", len(shifts), "one-refresh offsets")


def check_kick(builds, robin, delay, wait=0):
    """Compare CPU motion and every displayed pose separately, below the patrol."""
    hero = "Robin" if robin else "Batman"
    first = (2977 if robin else 2372) + wait
    steps = (batman_tape("robin-street")[:-1] + [f"{28+wait} wait"] if robin else
             batman_tape("jump")[:9] + [f"{43+wait} wait", "1 move"])

    def kick(jump, strike):
        return ([f"1 move {jump}"]*6 + ["1 move"]*delay +
                [f"1 move {strike}"]*6 + ["1 move"]*(53-delay))

    def pose(n, action, y, poses):
        if action in (10,55):
            record(poses,n,(action,y))

    original, heights, attacks = [], [], []
    out = replay_cart.ROOT / "build/batman-robin" / uuid4().hex
    try:
        # For some input phases 21:645D and 64CD can advance Y twice
        # between LCD samples. Capture the intervening pose directly.
        paired = wait in (9,12) if wait else delay in (
            (11,17,20,23,29) if robin else (11,14,17,20,26,29))
        boundary = not robin and delay + wait == 23
        replay_cart.replay(steps + kick("C", "D"), out, guard_clock=paired or boundary)
        if boundary:
            arm, = [line.split() for line in (out/"guard.log").read_text().splitlines()
                    if line.startswith("arm ")]
            assert tuple(map(int,arm[1:])) == ((117,1,11) if wait < 9 else (115,0,11)), arm
        for n in range(first, first+65+int(not robin)):
            ram = (out / f"{n:06}-move.ram").read_bytes()
            x, y = unpack_from(">HH", ram, 0x2b0)
            assert x == 70 and ram[0x2c0] == 20
            record(heights, n, y)
            pose(n, ram[0xcc], y, attacks)
            with Image.open(out / f"{n:06}-move.png") as image:
                record(original, n, image.crop((36, 61, 111, 150)).tobytes())
        if paired:
            middle, = [int(line.split()[1]) for line in (out/"guard.log").read_text().splitlines()
                       if line.startswith("kick ")]
            frame, (_, end) = attacks[0]
            index = heights.index((frame,end))
            assert heights[index-1][1] > middle
            assert end-middle in (-6,-2,6)
            # Both updates took place within this refresh. Preserve
            # every observed snapshot and every actual LCD transfer.
            heights.insert(index,(frame,middle))
            attacks.insert(0,(frame,(10,middle)))
    finally:
        if out.exists():
            rmtree(out)

    assert min(y for _,y in heights) == (315 if robin else 311)
    assert heights[-1][1] == (355 if robin else 348)
    if delay == 15:
        assert attacks[0] == (first+22, (10,323 if robin else 319))
    if delay == 12:
        assert attacks[-1][1] == (55,315 if robin else 311)
    for palette, rom, lut in builds:
        actual, trajectory, strikes = [], [], []
        offset = None
        def observe(frame, memory):
            nonlocal offset
            n = frame+1668
            if n < first:
                return
            base = memory[0x03000000]
            if offset is None:
                ram = ctypes.string_at(base, 0x7e00)
                marker = pack("<5i", 70, 116 if robin else 109, 0, 0, 53)
                assert ram.count(marker) == 1
                offset = ram.index(marker)
            st = unpack_from("<183i", ctypes.string_at(base+offset, 732))
            assert st[0]+st[3] == 70 and st[178] == robin and st[182] == 20
            record(trajectory, n, st[1]+st[7])
            pose(n, st[4], st[1]+st[7], strikes)

        def capture(frame, video):
            if frame+1668 >= first:
                lcd = np.frombuffer(video[2], "<u2").reshape(160, 240)[61:150, 56:131]
                record(actual, frame+1668, lut[lcd].tobytes())

        mgba.run(rom, skip_intro() + steps + kick("A", "B"),
                 probe=observe, video_probe=capture)
        for reference, observed, tolerance in ((heights, trajectory, 2), (attacks, strikes, 2),
                                               (original, actual, 1)):
            for (f, ref), (g, got) in zip(reference, observed, strict=True):
                assert ref == got and abs(g-f) <= tolerance, (hero, delay, palette, f, g)
        print(hero, palette, "jump wait", wait, "kick delay", delay, len(actual), "LCD states")


def check_running_strike(builds, delay):
    """Press strike one refresh before, on and after the first idle update."""
    steps = batman_tape("robin-street")[:-1]

    def run(jump, strike):
        return (["1 move RIGHT"]*15 + [f"1 move {jump}"]*6 + ["1 move"]*delay +
                [f"1 move {strike}"]*6 + ["1 move"]*(62-delay))

    def picture(seq, n, lcd):
        # Track the jump below the patrol. Once Robin lands, isolate
        # the punch and the guard at the right edge of the street.
        region = lcd[60:150,34:] if n < 3011 else lcd[82:150,105:]
        record(seq,n,region.tobytes())

    poses, images = [], []
    out = replay_cart.ROOT / "build/batman-robin" / uuid4().hex
    try:
        replay_cart.replay(steps+run("C","D"),out)
        for n in range(2960,3038):
            path = out / f"{n:06}-move.ram"
            ram = path.read_bytes()
            if n <= 3010:
                record(poses,n,(ram[0xcc],*unpack_from(">HH",ram,0x2b0)))
            if delay == 44 and n == 3014:
                assert (ram[0xcc],ram[0x210]) == (4,2)
            with Image.open(path.with_suffix(".png")) as image:
                picture(images,n,np.asarray(image))
    finally:
        if out.exists():
            rmtree(out)
    assert poses[-1] == (3010,(1,154,355))
    for palette, rom, lut in builds:
        actual, motion = [], []
        offset = None

        def observe(frame,memory):
            nonlocal offset
            n = frame+1668
            if n < 2960:
                return
            base = memory[0x03000000]
            if offset is None:
                marker = pack("<5i",74,116,0,0,15)
                offset = ctypes.string_at(base,0x7e00).index(marker)
            st = unpack_from("<189i",ctypes.string_at(base+offset,756))
            if n <= 3011:
                record(motion,n,(st[4],st[0]+st[3],st[1]+st[7]))
            if delay == 44 and n == 3014:
                assert (st[4],st[188]) == (4,2)

        def capture(frame,video):
            n = frame+1668
            if 2960 <= n <= 3037:
                lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                picture(actual,n,lut[lcd])

        mgba.run(rom,skip_intro()+steps+run("A","B"),
                 probe=observe,video_probe=capture)
        for ref,got,limit in ((poses,motion,2),(images,actual,1)):
            for (f,a),(g,b) in zip(ref,got,strict=True):
                assert a == b and abs(f-g) <= limit, (palette,delay,f,g)
        print(palette,"Robin running strike",delay,len(motion),"positions",len(actual),"LCD states")


def check_landing(builds, wait):
    """Late kick, including a natural counterattack directly after landing."""
    steps = batman_tape("jump")[:17]
    if wait:
        steps.append(f"{wait} wait")
    def kick(a,b):
        return [f"1 move {a}"]*5 + ["1 move"]*31 + [f"1 move {b}"]*6

    out = replay_cart.ROOT / "build/batman-robin" / uuid4().hex
    expected = {}
    pictures, timers, feet, hero = {}, {}, {}, {}
    try:
        replay_cart.replay(steps+kick("C","D")+["1 move"]*65,out)
        for path in sorted(out.glob("*-move.ram")):
            n = int(path.name[:6])
            ram = path.read_bytes()
            expected[n] = (unpack_from(">H",ram,0x2b2)[0],ram[0xcc],ram[0x2c0])
            feet[n] = (unpack_from(">HH",ram,0xc4),unpack_from(">H",ram,0x2ba)[0])
            if not wait and n == 2480:
                assert (ram[0x210],ram[0x21d]) == (6,0)
            if ram[0xcc] == 10 and ram[0x21d] >= 96:
                timers[expected[n][0]] = ram[0x210]
            with Image.open(path.with_suffix(".png")) as image:
                pictures[n] = image.crop((34,60,164,150)).tobytes()
                hero[n] = image.crop((34,36,96,150)).tobytes()
    finally:
        if out.exists():
            rmtree(out)
    def anchors(states):
        start = next(n for n,(_,act,_) in states.items() if act == 10)
        down = next(n for n in states if n>start and states[n] == (348,1,20))
        times = [start,down]
        if wait:
            hit = next(n for n in states if states[n] == (346,36,19))
            times += [hit,next(n for n in states if n>hit and states[n]==(348,1,19))]
        return times
    original = anchors(expected)
    def descent(states, geometry, events):
        path = []
        for n in range(events[0],events[-1]+1):
            y,pose,hp = states[n]
            camera,bottom = geometry[n]
            assert camera == (0,239) and bottom <= 389, (n,states[n],geometry[n])
            if n >= events[1]:
                assert bottom == 389, (n,states[n],bottom)
            record(path,n,(y,pose,hp,bottom))
        return [row for _,row in path]
    reference = descent(expected,feet,original)
    # Tigerbyte can sample 021D before the first six-pixel descent.
    # With no wait, frame 2480 has timer 6 and 021D=0 at the apex.
    if not wait:
        assert original[0] == 2480 and reference[0] == (311,10,20,342)
        reference = reference[1:]
    assert timers == {317:5,323:4,329:3,335:2,341:1}, timers
    for palette, rom, lut in builds:
        # street.h floor_anchor, Batman facing right. Read the actual sprite
        # heights so a bad pose offset cannot hide behind an in-range anchor.
        limits = pack("<4H",800,2300,65535,2290)
        assert rom.count(limits) == 1
        poses = rom.index(limits)+8
        scene = poses-341*4  # street.h POSE_DATA, in 32-bit words
        offset = None
        for tap in (("",) if wait else ("","A","B")):
            states,frames,counts = {},{},{}
            geometry,visible = {},{}
            def observe(frame,memory):
                nonlocal offset
                n = frame+1668
                if n < 2443:
                    return
                base = memory[0x03000000]
                if offset is None:
                    marker = pack("<5i",70,109,0,0,53)
                    ram = ctypes.string_at(base,0x7e00)
                    assert ram.count(marker) == 1
                    offset = ram.index(marker)
                s = unpack_from("<189i",ctypes.string_at(base+offset,756))
                assert s[8] == 389 and 0 < s[1] < 160, (palette,n,s[:9])
                states[n] = (s[1]+s[7],s[4],s[182])
                if n in expected:
                    assert not s[2] and not s[178]
                    sprite = rom[poses+2*s[4]-1]
                    height = rom[scene+unpack_from("<I",rom,scene+4*sprite)[0]+1]
                    bottom = s[1]+s[7]-rom[poses+201+2*sprite]+height
                    geometry[n] = ((s[3],s[7]),bottom)
                if s[4] == 10 and s[1]+s[7] <= 347:
                    counts[s[1]+s[7]] = s[188]
            def capture(frame,video):
                n = frame+1668
                if n in expected:
                    lcd = np.frombuffer(video[2],"<u2").reshape(160,240)
                    frames[n] = lut[lcd[60:150,54:184]].tobytes()
                    visible[n] = lut[lcd[36:150,54:116]].tobytes()
            tail = ["9 input","1 input "+tap,"55 input"]
            mgba.run(rom,skip_intro()+steps+kick("A","B")+tail,
                     probe=observe,video_probe=capture)
            observed = anchors(states)
            actual = descent(states,geometry,observed)
            assert actual == reference, (palette,wait,actual,reference)
            if not tap:
                for src,dst,events in ((visible,hero,observed),(hero,visible,original)):
                    for n in range(events[0]-1,events[-1]+3):
                        assert any(src[n] == dst[k] for k in range(n-2,n+3)), (palette,wait,n)
            assert counts == timers, (palette,counts,timers)
            assert abs(observed[1]-original[1]) <= 1
            for a,b in zip(original,observed,strict=True):
                assert abs(a-b) <= 4, (palette,original,observed)
            if tap:
                assert states[observed[1]+3][1] == (11 if tap=="A" else 4)
            elif wait:
                # Include the guard and both landing poses. A crop of
                # Batman alone misses the gap between the actors.
                for n in (2598,2601,2604,2607,2609,2613,2615):
                    assert pictures[n] in [frames[k] for k in range(n-1,n+2)], (palette,n)
                n = original[3]+3
                assert pictures[n] in [frames[k] for k in range(n-4,n+6)], (palette,n)
            print(palette,"kick, floor, contact and recovery",observed,"tap",tap)


def check_throw(builds, alternate, robin):
    """Track the original sweeps even after X passes the right edge."""
    if alternate:
        # Select rows two and four to make the alternate projectile active.
        steps = batman_tape("robin-street")[:10] if robin else batman_tape("jump")[:4]
        for k in ("DOWN","A","DOWN","DOWN","A","DOWN","DOWN"):
            steps += ["5 input "+k,"25 input"]
        steps += ["5 input A","100 card","80 card","115 wait"]
        start, length, effect = (3229 if robin else 2624),86,11
        reaction = (2,15,176 if robin else 160,0)
    else:
        steps = (batman_tape("robin-street")[:-1] + ["28 wait"] if robin else
                 batman_tape("jump")[:9] + ["43 wait"])
        start, length, effect = (2977 if robin else 2372),60,8
        reaction = (3,12,194,0) if robin else (2,15,198,0)
    # Include the preceding idle transfers so an immediate throw cannot hide
    # a missing pose or erase the interval before the ammunition redraw.
    steps[-1:] = [f"{int(steps[-1].split()[0])-7} wait"]+["1 move"]*7
    guards = []
    def throw(key):
        return [f"1 move {key}"]*6 + ["1 move"]*(length-6)

    original, sweeps, sounds = [], [], []
    out = replay_cart.ROOT / "build/batman-robin" / uuid4().hex
    try:
        replay_cart.replay(steps + throw("B"), out)
        for n in range(start-7,start+length):
            ram = (out / f"{n:06}-move.ram").read_bytes()
            kind,pose,x = unpack_from(">BBH",ram,0x2800)
            record(guards,n,(kind,pose,x,ram[0x2807] & 3))
            if ram[0x2c8] == effect:
                sounds.append(n)
            if ram[0x20c] & 128:
                left,right,top,bottom = unpack_from(">4H",ram,0x293)
                assert (top,bottom) == ((239,398) if alternate else (350,360) if robin else (338,348))
                assert ram[0x20d] == min(right,200)
                record(sweeps,n,(left,right,239+ram[0x20e]))
            with Image.open(out / f"{n:06}-move.png") as image:
                record(original,n,image.tobytes())
    finally:
        if out.exists():
            rmtree(out)
    if alternate and robin:
        assert [s for _,s in sweeps] == [(70,90,305),(90,120,300),(120,150,310),
                                         (150,180,340),(180,210,370)]
    elif alternate:
        assert [s for _,s in sweeps] == [(70,90,298),(90,120,293),(120,150,303),
                                         (150,180,333),(180,210,363)]
    elif robin:
        assert [s for _,s in sweeps] == [(70,90,360),(90,130,360),(130,180,360),(180,230,360)]
    else:
        assert [s for _,s in sweeps] == [(70,90,348),(90,130,348),(130,180,348),(180,230,348)]
    assert sounds[0] == sweeps[0][0]
    assert reaction in [state for _,state in guards]
    split = alternate and robin
    if split:
        from check_blink import guard_capture,check_walks,set_clock
        # Replay the same edge with both 26:6B54 decisions. The first
        # guard remains type 2 on both sides of the walk threshold.
        def fast(code):
            anchor = "uint16_t at = c->pc;"
            return replay_cart.guard_clock_diagnostic(code).replace(anchor,anchor+
                " if(at==0x60f4 && rb(c,0x27)==0x26) wb(c,0x112,239);")
        for hook in (replay_cart.guard_clock_diagnostic,fast):
            with guard_capture(hook) as cap:
                log,h = cap(steps[:-8]+["1 move"]*115+throw("B"),history=True)
            walks = check_walks(log)
            print("Robin grenade, cartridge walk timers",walks)
            slow = hook is not fast
            assert (walks[0]<128)==slow
            assert h[3229-1668][0x210]==(3 if slow else 4)
            if slow:
                boundary = h[3185-1668]
                assert boundary[0x112]==walks[0]
            else:
                fast_sound = min(n+1668 for n,r in h.items() if n+1668>=3229 and r[0x2c8]==11)
                contact = next((n+1668,r) for n,r in sorted(h.items()) if n+1668>=3229 and r[0x2801]==15)
                assert unpack_from(">BBH",contact[1],0x2800)==(2,15,146) and not contact[1][0x2807]&3
    for palette, rom, lut, aligned in ((p,r,l,a) for p,r,l in builds for a in range(1+split)):
        actual, flight, effects, targets = [], [], [], []
        offset = None
        def observe(frame,memory):
            nonlocal offset
            n = frame+1668
            if split and n==3185:
                base = memory[0x03000000]
                observe.addr = base+ctypes.string_at(base,0x7e00).index(pack("<5i",70,116,0,0,53))
                if aligned:
                    set_clock(memory,boundary)
            if split and n in (3186,3229):
                s = (ctypes.c_int*208).from_address(observe.addr)
                if n==3186:
                    assert s[174]==204 and s[175]==(11 if s[207]<128 else 5)
                    observe.slow = s[207]<128
                    print(palette,"aligned",aligned,"26:6B54",s[207],s[175])
                else:
                    assert s[4]==59 and s[188]==(3 if observe.slow else 4) and s[191]==9
            if n < start-7:
                return
            base = memory[0x03000000]
            if offset is None:
                marker = pack("<5i",70,116 if robin else 109,0,0,53)
                ram = ctypes.string_at(base,0x7e00)
                assert ram.count(marker) == 1
                offset = ram.index(marker)
            st = unpack_from("<205i",ctypes.string_at(base+offset,820))
            if ctypes.c_uint32.from_address(memory[0x02000000]+760).value == effect:
                effects.append(n)
            record(targets,n,(st[177],st[175],st[174],st[195]))
            if st[203] and (not flight or flight[-1][1][1] != st[200]):
                left = flight[-1][1][1] if flight else st[0]
                flight.append((n,(left,st[200],st[201]+st[7])))

        def capture(frame,video):
            if frame+1668 >= start-7:
                lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                record(actual,frame+1668,lut[lcd].tobytes())

        mgba.run(rom,skip_intro()+steps+throw("R"),
                 probe=observe,video_probe=capture)
        if split and not observe.slow:
            assert not aligned and effects[0]==flight[0][0] and abs(effects[0]-fast_sound)<=1
            assert [v for _,v in flight]==[v for _,v in sweeps]
            hit = next(f for f,t in targets if t==(2,15,146,0))
            assert abs(hit-contact[0])<=1
            print(palette,"fast walk, Robin grenade",effects[0],hit)
            continue
        assert effects[0] == flight[0][0] == sounds[0]
        for ref,got,limit in ((original,actual,2),(sweeps,flight,1),(guards,targets,1)):
            for (f,a),(g,b) in zip(ref,got,strict=True):
                # The approach before the button edge can differ by two
                # refreshes. Keep the one-refresh combat limit from R on.
                tolerance = 2 if ref is guards and f < start else limit
                assert a == b and abs(f-g) <= tolerance, (palette,f,g)
        print(palette,len(actual),"LCD changes, guard",reaction,"throw",flight,"effect",effect,"at",effects[0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--matrix", type=Path)
    args = parser.parse_args()
    colors = presets(args.candidate / "gamecom2gba.exe")
    colors["diagnostic"] = DIAGNOSTIC
    paths = {"original": args.candidate}
    if args.matrix:
        paths.update({key: args.matrix / key for key in ("grayscale", "diagnostic")})
    builds = []
    for name, folder in paths.items():
        lut = np.full(65536, 255, dtype=np.uint8)
        lut[list(map(pixel, colors[name].split(",")))] = [4, 2, 1, 0]
        builds.append((name, (folder / "batman-robin.gba").read_bytes(), lut))
    check_intro(builds)
    check_skip(builds)
    for delay in (43,44,45):
        check_running_strike(builds,delay)
    for wait in (0,107):
        check_landing(builds,wait)
    for alternate in (False,True):
        for robin in (False,True):
            check_throw(builds,alternate,robin)
    # Move takeoff while keeping D at the same absolute refresh. At
    # 21:727A the earlier two starts still have C0.4 set, the later two do not.
    for wait in (3,6,9,12):
        check_kick(builds, False, 23-wait, wait)
    for hero in (False, True):
        for delay in range(9,31):
            check_kick(builds, hero, delay)
        for key in ("LEFT", "RIGHT"):
            for delay in (0, 1):
                check(builds, hero, key, delay)
