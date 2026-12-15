"""Check both heroes and all difficulty settings against the cartridge."""
import argparse
import ctypes
from pathlib import Path
from shutil import rmtree
from struct import pack, unpack_from
from uuid import uuid4

from PIL import Image

import replay_cart as cart
from check_blink import check_entry
from check_guards import mgba, np, pixel, presets
from check_palette_frames import batman_tape, DIAGNOSTIC


def options(difficulty):
    steps = ["5 input RIGHT","20 input","5 input A","35 input"]
    if difficulty == 0:
        steps += ["5 input LEFT","20 input"]
    else:
        steps += ["5 input RIGHT","20 input"]*(difficulty-1)
    steps += ["5 input A","25 input","5 input LEFT","25 input"]
    return steps


def route(difficulty, robin):
    steps = options(difficulty)
    tape = batman_tape("jump")[:17]
    if robin:
        tape[2:2] = ["5 input RIGHT","190 input"]
    steps += [" ".join([n,"input",*keys]) for n,_,*keys in (line.split() for line in tape)]
    return steps


def check(builds, difficulty, robin):
    steps = route(difficulty,robin)
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        cart.replay(steps+["1 view"],out,guard_clock=True)
        spawn, = [int(line.split()[2]) for line in (out/"guard.log").read_text().splitlines()
                  if line.startswith("guard 60f4 ")]
        frame = next(out.glob("*.ram"))
        ram = frame.read_bytes()
        with Image.open(frame.with_suffix(".png")) as lcd:
            reference = np.array(lcd)
    finally:
        if out.exists():
            rmtree(out)

    # 24:7E03 packs credits and difficulty into BF. 24:6540 reads both
    # quotas through 25:90AC. F807 also carries the walking half-step.
    assert ram[0xbf] == (0x50,0x31,0x12,0x13)[difficulty]
    assert unpack_from(">2H",ram,0x2b0) == (70,355 if robin else 348)
    quota = 20+5*difficulty
    expected = (ram[0xbf]&15,ram[0x2c1],ram[0xea],ram[0xeb],ram[0x2807]&3)
    assert expected == (difficulty,(5,3,3,1)[difficulty],quota,quota,difficulty)
    end = int(frame.name[:6])-1668
    for folder, colors in builds:
        lut = np.full(65536,255,dtype=np.uint8)
        lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
        verified = set()

        def observe(n,memory):
            if n < end-100 or (n != end and "spawn" in verified):
                return
            data = ctypes.string_at(memory[0x03000000],0x7e00)
            marker = pack("<4i",70,116 if robin else 109,0,0)
            if n < end and marker not in data:
                return
            assert data.count(marker) == 1
            s = unpack_from("<238i",data,data.index(marker))
            if "spawn" not in verified:
                check_entry(spawn,ram[0x2800])
                check_entry(s[207],s[177])
                print(folder.name,difficulty,robin,"26:60F4 cart/GBA",
                      (spawn,ram[0x2800]),(s[207],s[177]))
                verified.add("spawn")
            if n != end:
                return
            assert s[178] == robin and s[182] == ram[0x2c0] == 20
            assert (s[179],s[232],s[206],s[234],s[195]) == expected
            verified.add("state")

        def capture(n,video):
            if n == end:
                lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
                assert np.array_equal(lcd,reference), (folder,difficulty,robin,n)
                verified.add("lcd")

        mgba.run((folder/"batman-robin.gba").read_bytes(),
                 ["220 input","5 input A","75 input"]+steps+["1 input"],
                 probe=observe,video_probe=capture)
        assert verified == {"spawn","state","lcd"}
    print("Robin" if robin else "Batman",expected,"matched on",len(builds),"palettes")


def contacts(builds, difficulty, robin, hold=315, repress=False, keep_hit=False):
    """Hold Right into the first attacks, optionally releasing around hit two."""
    steps = route(difficulty,robin)
    end = sum(int(s.split()[0]) for s in steps)+1968
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    reference = []
    hp = 20
    length = 315 if hold == 315 else 202
    if repress:
        tape = [(92," RIGHT"),(11,""),(99," RIGHT")]
    else:
        tape = [(hold," RIGHT"),(length-hold,"")]
    recovery = []
    queued = []
    approach = {}
    try:
        cart.replay(steps+["1 contact"+key for n,key in tape for _ in range(n)],out)
        for tick in range(1,length+1):
            ram = (out/f"{end+tick:06}-contact.ram").read_bytes()
            if keep_hit:
                approach[tick] = (unpack_from(">H",ram,0x2b0)[0],ram[0xcc],ram[0x211],
                                  unpack_from(">H",ram,0x2802)[0],ram[0x2801],ram[0x2c0])
            if len(recovery) < len(reference) and ram[0xcc] != 36:
                recovery.append((tick,ram[0xcc]))
            if ram[0x2c0] == hp:
                continue
            hp -= 1
            assert ram[0x2c0] == hp and ram[0xcc] == 36
            poses = (ram[0x2800],ram[0x2801],unpack_from(">H",ram,0x2802)[0],
                     unpack_from(">H",ram,0x2b0)[0],ram[0xcc],hp)
            reference.append((tick,poses))
            queued.append(ram[0x211])
        # 24:770C keeps the action queued by 21:6EFD. The timer
        # expires at 21:6F8D and consumes that action at 21:6FD1.
        expected = [0,0] if repress else {315:[0,16,0],155:[0,0],170:[0,16]}[hold]
        assert queued == expected, queued
        assert [pose for _,pose in recovery] == [q or 1 for q in queued]
        snapshots = {}
        for (t,_),(r,_) in zip(reference,recovery):
            for k in (*range(t-4,t+8),*range(r+1,r+6)):
                with Image.open(out/f"{end+k:06}-contact.png") as lcd:
                    snapshots[k] = lcd.tobytes()
    finally:
        if out.exists():
            rmtree(out)

    for folder,colors in builds:
        lut = np.full(65536,255,dtype=np.uint8)
        lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
        frames = {}

        def capture(n,video):
            tick = n+1668-end
            if any(abs(tick-t)<=16 for t,_ in reference+recovery):
                frames[tick] = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]].tobytes()

        address = None
        observed = []
        resumed = []
        hp = 20
        trace = {}

        def observe(n,memory):
            nonlocal address,hp
            tick = n+1668-end
            if tick < 0:
                return
            if tick == 0:
                data = ctypes.string_at(memory[0x03000000],0x7e00)
                marker = pack("<4i",70,116 if robin else 109,0,0)
                assert data.count(marker) == 1
                address = memory[0x03000000]+data.index(marker)
            s = unpack_from("<238i",ctypes.string_at(address,952))
            if keep_hit:
                trace[tick] = (s[0]+s[3],s[4],s[174],s[175],s[182])
            if len(resumed) < len(observed) and s[4] != 36:
                resumed.append((tick,s[4]))
            if s[182] != hp:
                hp = s[182]
                observed.append((tick,(s[177],s[175],s[174],s[0]+s[3],s[4],hp)))

        mgba.run((folder/"batman-robin.gba").read_bytes(),
                 ["220 input","5 input A","75 input"]+steps+
                 [f"{n} input{key}" for n,key in tape if n],probe=observe,video_probe=capture)
        missing = []
        if keep_hit:
            target = folder/"contacts"/f"{difficulty}-{int(robin)}-{'repress' if repress else hold}"
            target.mkdir(parents=True,exist_ok=True)
            with (target/"motion.txt").open("w") as log:
                print("frame cart(x pose queued enemyX enemyPose hp) gba(x pose enemyX enemyPose hp)",file=log)
                for i in sorted(snapshots):
                    print(i,approach[i],trace[i],file=log)
                    for label,data in (("cart",snapshots),("gba",frames)):
                        img = Image.frombytes("L",(200,160),data[i])
                        img.point([min(255,85*v) for v in range(256)]).save(target/f"{i:03}-{label}.png")
        assert len(observed) == len(reference) == len(resumed)
        for idx,((t,a),(k,b)) in enumerate(zip(recovery,resumed)):
            # Compare the five-tick recovery relative to the hit, separately
            # from the accumulated offset during the approach.
            duration = t-reference[idx][0]
            actual = k-observed[idx][0]
            assert a == b and abs(actual-duration) <= 1, (difficulty,robin,hold,recovery,resumed)
            # LCD updates can repeat. Match the first five recovery views
            # in order and never skip a distinct cartridge pose.
            cursor = t-5
            for i in range(t+1,t+6):
                found = next((j for j in range(max(cursor,i-6),i+7)
                              if frames.get(j) == snapshots[i]),None)
                assert found is not None, (difficulty,robin,tape,i,"recovery")
                cursor = found
        for (t,a),(k,b) in zip(reference,observed):
            assert a == b and abs(k-t) <= 6, (difficulty,robin,t,a,k,b)
            # RAM changes before the hit is visible on the cartridge LCD.
            # Compare the preceding stride separately from the visible hit.
            for i in range(t-4,t+8):
                if not any(abs(j-i) <= 6 and lcd == snapshots[i] for j,lcd in frames.items()):
                    assert i <= t, (difficulty,robin,i)
                    missing.append(i)
        # 20:4194 clears Right for one poll at X=90 during this approach.
        # A fresh press after recovery must reproduce the second stride.
        allowed = range(76,81) if difficulty == 2 and robin else ()
        assert all(i in allowed for i in missing), missing
        if difficulty == 2 and robin:
            print("Hard Robin (hit, recovery, HP) cart/GBA",
                  [(t,r,a[-1]) for (t,a),(r,_) in zip(reference,recovery)],
                  [(t,r,a[-1]) for (t,a),(r,_) in zip(observed,resumed)])
        print(folder.name,difficulty,robin,"repress" if repress else hold,"damage offsets",
              [j-i for (i,_),(j,_) in zip(reference,observed)],"unmatched approach",missing)


def low_guard(builds, difficulty, robin):
    """Compare all guard decisions during a 27-strike crouching sequence."""
    steps = route(difficulty,robin)
    keys = [" RIGHT"]*75+([" DOWN D"]*3+[" DOWN"]*3)*27
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    guard = 8 if robin else 34
    resistance = 3 if robin else 2
    stagger = 12 if robin else 11

    def decisions(states):
        return [(i,s[2]) for i,s in states.items()
                if i > 75 and s[2] in (guard,stagger) and states[i-1][2] != s[2]]

    reference = {}
    try:
        cart.replay(steps+["1 low"+k for k in keys],out,guard_clock=True)
        reads = [line.split() for line in (out/"guard.log").read_text().splitlines()
                 if line.startswith("guard ")]
        assert [r[1] for r in reads] == ["60f4"]+["748f"]*7
        timers = [int(r[2]) for r in reads[1:]]
        for i,path in enumerate(sorted(out.glob("*.ram")),1):
            ram = path.read_bytes()
            reference[i] = (ram[0xcc],unpack_from(">H",ram,0x2b0)[0],ram[0x2801],
                            unpack_from(">H",ram,0x2802)[0],ram[0x2807]&3,ram[0x2c0],
                            ram[0x2806])
            if ram[0x2801] == guard:
                assert unpack_from(">H",ram,0x2804)[0] == 343
        first = next(i for i,s in reference.items() if s[2] == guard)
        assert first == (90 if robin else 88)
        assert reference[first] == (48,122,guard,148,resistance,20,6)
        assert reference[first+18][2] == 1
        damage = next(i for i,s in reference.items() if s[4] < resistance)
        assert damage == (227 if robin else 124)
        expected = decisions(reference)
        threshold = 10 if robin else 30
        assert [pose for _,pose in expected] == [guard if t >= threshold else stagger for t in timers]
        assert reference[len(keys)][4:6] == (resistance-1,20)
        # Tigerbyte changes RAM before drawing the corresponding image.
        frames = sorted(out.glob("*.ram"))
        views = []
        for tick in range(first+1,first+18):
            with Image.open(frames[tick-1].with_suffix(".png")) as lcd:
                views.append(np.asarray(lcd)[36:150,90:180].tobytes())
    finally:
        if out.exists():
            rmtree(out)

    start = ["220 input","5 input A","75 input"]+steps
    end = sum(int(s.split()[0]) for s in start)
    for folder,colors in builds:
        lut = np.full(65536,255,dtype=np.uint8)
        lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
        address = None
        observed,images,clock = {},{},{}
        def observe(n,memory):
            nonlocal address
            i = n-end
            if i < 0:
                return
            if not i:
                data = ctypes.string_at(memory[0x03000000],0x7e00)
                marker = pack("<4i",70,116 if robin else 109,0,0)
                assert data.count(marker) == 1
                address = memory[0x03000000]+data.index(marker)
                return
            s = unpack_from("<238i",ctypes.string_at(address,952))
            observed[i] = (s[4],s[0]+s[3],s[175],s[174],s[195],s[182],s[176])
            # Last byte of StreetState, immediately after held_direction.
            clock[i] = ctypes.c_uint8.from_address(address+2371).value
        def capture(n,video):
            i = n-end
            if first-2 <= i <= first+21:
                images[i] = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[36:150,110:200]].tobytes()

        mgba.run((folder/"batman-robin.gba").read_bytes(),
                 start+["1 input"+k.replace("DOWN D","DOWN B") for k in keys],
                 probe=observe,video_probe=capture)
        dodge = next(i for i,s in observed.items() if s[2] == guard)
        assert abs(dodge-first) <= 1 and observed[dodge] == reference[first]
        assert all(observed[i][2:6] == reference[first][2:6] for i in range(dodge,dodge+18))
        assert observed[dodge+18][2] == 1
        assert any(observed[i][0] == 23 for i in range(76,dodge))
        assert all(observed[i][0] not in range(4,10) for i in range(76,dodge))
        cursor = first-2
        for i,view in enumerate(views,first+1):
            match = next((k for k in range(max(cursor,i-3),i+4) if images[k] == view),None)
            assert match is not None, (folder,i)
            cursor = match
        hit = next(i for i,s in observed.items() if s[4] < resistance)
        assert abs(hit-damage) <= 6 and observed[hit][2:6] == reference[damage][2:6]
        events = decisions(observed)
        assert len(events) == len(expected), (events,expected)
        assert observed[len(keys)][4:6] == reference[len(keys)][4:6]
        for (tick,pose),(ref_tick,ref_pose) in zip(events,expected,strict=True):
            assert pose == ref_pose and abs(tick-ref_tick) <= 2, (tick,pose,ref_tick,ref_pose)
            assert observed[tick][1:6] == reference[ref_tick][1:6]
            assert (clock[tick] >= threshold) == (pose == guard)
        samples = [(timer,clock[t]) for timer,(t,_) in zip(timers,events)]
        print(folder.name,difficulty,"seven guard decisions",events,"first damage",hit,
              "26:748F cart/GBA",samples)


def lift_bars(builds, difficulty):
    """Match the first melee health bar sequence in the lift."""
    steps = route(difficulty,False)
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    reference = {}
    try:
        tape = ["9 input RIGHT"]*5+["155 input"]+["4 view D","9 view"]*25
        cart.replay(steps+tape,out,lift=True)
        for path in sorted(out.glob("*.ram")):
            ram = path.read_bytes()
            if ram[0xc8] != 6 or not ram[0xd4]:
                continue
            # 26:6A89 sets the side flag. 28:6FD5 draws the six rows.
            x = 10 if ram[0xcf]&0x20 else 110
            with Image.open(path.with_suffix(".png")) as lcd:
                bar = np.asarray(lcd)[150:156,x:x+74]
            width = int((bar[1] == 0).sum())
            reference.setdefault(width,bar.tobytes())
            if width == 0:
                break
    finally:
        if out.exists():
            rmtree(out)
    expected = ([36,0],[48,24,0],[54,36,18,0],[54,36,18,0])[difficulty]
    assert list(reference) == expected, (difficulty,list(reference))
    tape = ["220 input","5 input A","75 input"]+steps
    end = sum(int(s.split()[0]) for s in tape)
    for folder,colors in builds:
        lut = np.full(65536,255,dtype=np.uint8)
        lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
        address = None
        matched = []
        active = None

        def watch(n,memory):
            nonlocal address,active
            if n < end:
                return
            if n == end:
                address = enter_lift(memory)
            s = (ctypes.c_int*238).from_address(address)
            if s[237] == 6 and s[196]:
                active = (s[198],10 if s[197] else 110)
            else:
                active = None

        def capture(n,video):
            if active is None or len(matched) == len(expected):
                return
            width,x = active
            if width == expected[len(matched)]:
                lcd = np.frombuffer(video[2],"<u2").reshape(160,240)
                if lut[lcd[150:156,20+x:94+x]].tobytes() == reference[width]:
                    matched.append(width)

        mgba.run((folder/"batman-robin.gba").read_bytes(),
                 tape+["200 input"]+["4 input B","9 input"]*25,
                 probe=watch,video_probe=capture)
        assert matched == expected, (folder,difficulty,matched)
    print("Lift health bar widths",difficulty,expected)


def enter_lift(memory):
    data = ctypes.string_at(memory[0x03000000],0x7e00)
    marker = pack("<4i",70,109,0,0)
    assert data.count(marker) == 1
    address = memory[0x03000000]+data.index(marker)
    s = (ctypes.c_int*238).from_address(address)
    s[237],s[3] = 5,1466
    return address


def level_two(builds, difficulty):
    """Match lift and upper street resistance without playing both quotas."""
    steps = route(difficulty,False)
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    expected = min(3,difficulty+1)
    try:
        # Same two cartridge shortcuts as check_vault --lift.
        cart.replay(steps+["9 input RIGHT"]*5+["9 view"]*66,out,upper=True)
        reference = {}
        for path in sorted(out.glob("*.ram")):
            ram = path.read_bytes()
            if ram[0xc8] == 6:
                for slot in (0x2810,0x28cd):
                    if ram[slot] == 15:
                        reference.setdefault("lift",ram[slot+6]&3)
            elif ram[0xc8] == 7 and ram[0x2801] and ram[0x28cd]:
                reference["edge"] = ram[0x2807]&3
                reference["patrol"] = ram[0x28d3]&3
                break
    finally:
        if out.exists():
            rmtree(out)
    assert reference == dict.fromkeys(("lift","edge","patrol"),expected), reference

    tape = ["220 input","5 input A","75 input"]+steps
    end = sum(int(s.split()[0]) for s in tape)
    for folder,_ in builds:
        address = None
        observed = {}

        def observe(n,memory):
            nonlocal address
            if n < end:
                return
            if n == end:
                address = enter_lift(memory)
            s = (ctypes.c_int*238).from_address(address)
            # Advance the shaft after two scrolls, preserving the actors.
            if s[237] == 6:
                for slot in (12,84):
                    if s[slot+3] == 15:
                        observed.setdefault("lift",s[slot+8])
                if s[206] == 1429:
                    s[206] = 4
            if s[237] == 7 and s[175] and s[87]:
                observed.setdefault("edge",s[195])
                observed.setdefault("patrol",s[92])

        mgba.run((folder/"batman-robin.gba").read_bytes(),tape+["650 input"],probe=observe)
        assert observed == reference, (folder,difficulty,observed,reference)
    print("Level 2",difficulty,reference,"matched on",len(builds),"palettes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    parser.add_argument("--keep-hit",action="store_true",help="Save contact frames and positions under each build")
    args = parser.parse_args()
    colors = presets(args.candidate/"gamecom2gba.exe")
    builds = [(args.candidate,colors["original"])]
    if args.matrix:
        builds += [(args.matrix/"grayscale",colors["grayscale"]),
                   (args.matrix/"diagnostic",DIAGNOSTIC)]
    for difficulty in range(4):
        for robin in (False,True):
            check(builds,difficulty,robin)
            if difficulty >= 2:
                contacts(builds,difficulty,robin,keep_hit=args.keep_hit)
                if difficulty == 2 and robin:
                    for hold in (155,170):
                        contacts(builds,difficulty,robin,hold,keep_hit=args.keep_hit)
                    contacts(builds,difficulty,robin,92,repress=True,keep_hit=args.keep_hit)
        level_two(builds,difficulty)
        if difficulty >= 2:
            low_guard(builds,difficulty,difficulty == 3)
        lift_bars(builds,difficulty)
