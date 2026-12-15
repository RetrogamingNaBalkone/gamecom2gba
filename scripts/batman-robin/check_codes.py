"""Replay the cartridge inventory and lives codes from a cold US boot."""
import argparse
import csv
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

from PIL import Image

import replay_cart as cart


def code(keys):
    return [step for key in keys for step in (f"5 press {key}", "25 wait")]+["135 ready"]


def lives_sequence(exit_entry, valid=True):
    if exit_entry:
        yield from ["5 press RIGHT","25 wait"]*2
    yield from code(("C","LEFT","DOWN" if valid else "UP","B","RIGHT"))
    yield from ["5 press LEFT","25 wait"]*(2 if exit_entry else 1)


def menu_tape(lines):
    from check_audio import SKIP
    yield from SKIP
    mapping = {"D":"B","C":"A","B":"R"}
    for line in lines:
        length,tag,*buttons = line.split()
        yield " ".join([length,tag,*(mapping.get(k,k) for k in buttons)])


def route(items, lives, robin=False, *, guards=False, exit_entry=False):
    if items:
        yield from code(("D","UP","LEFT","LEFT"))
    if lives:
        yield from lives_sequence(exit_entry)
    yield from ["5 press A","100 hero"]
    if robin:
        yield from ["5 press RIGHT","190 hero"]
    yield from ["1 first A","1 suffix A","3 press A"]
    if not items:
        yield from ["35 equip","5 press UP","25 wait","5 press A"]
    if items:
        # Check both text passes and the frame on either side of the
        # first street reveal. All times are relative to hero selection.
        delay = 161 if lives else 159
        yield from [f"{delay-1} card","1 blank",f"{4+robin} street",f"{296-delay-robin} load"]
    else:
        yield "300 load"
    if items and not lives:
        if guards:
            yield from (["1 guard B"]*5+["1 toss B"]+["1 guard"]*65)*12
        else:
            yield from ["6 toss B","65 wait"]*12
        yield from ["6 cycle A","15 wait"]
        yield from ["6 toss B","135 wait"]*12
        for index in range(5):
            if robin and index == 0:
                yield from ["3 before A","1 changed A","2 cycle A"]
            else:
                yield "6 cycle A"
            yield from ["1 released","14 wait"]


def gba_route(robin=False):
    from check_audio import SKIP
    yield from SKIP
    street = False
    for line in route(True,False,robin):
        n,tag,*keys = line.split()
        if tag == "load":
            street = True
        mapping = {"A":"L","B":"R"} if street else {"D":"B"}
        yield " ".join([n,tag,*(mapping.get(key,key) for key in keys)])


def alternate_samples():
    # 20:5764 writes the previous accumulator before decoding a nibble.
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    bursts = []
    last = -1
    try:
        cart.replay(list(route(True,False)),out,dac=True)
        with (out/"dac.csv").open(newline="") as stream:
            for row in csv.DictReader(stream):
                if row["pc"] != "5767" or int(row["frame"]) < 3506:
                    continue
                stamp = int(row["frame"])+int(row["cycle"])/82287
                if stamp-last > 1:
                    bursts.append([stamp,None,bytearray()])
                bursts[-1][1] = last = stamp
                bursts[-1][2].append(int(row["value"],16))
    finally:
        if out.exists():
            rmtree(out)
    assert len(bursts) == 12 and all(len(data) == 11844 for _,_,data in bursts)
    return bursts


def guard_events(trace):
    """Track the front slot through hits, offscreen removal and replacement."""
    events = []
    previous = None
    for frame,(kind,pose,x) in sorted(trace.items()):
        if pose != previous and pose:
            first = (0,11,15,12)[kind]
            if (previous == 0 and pose == 1) or first <= pose <= first+2:
                events.append((frame,kind,pose,x))
        previous = pose
    return events


def compare(builds, out, robin):
    import ctypes
    from struct import pack, unpack_from
    from check_guards import mgba, np
    targets = {int(p.stem[:6]):p for p in out.glob("*.png")}
    first = min(f for f,p in targets.items() if p.stem.endswith("-guard"))
    reference = {f:unpack_from(">BBH",targets[f].with_suffix(".ram").read_bytes(),0x2800)
                 for f in range(first,first+12*71)}
    expected_events = guard_events(reference)
    assert len(expected_events) == (46 if robin else 42)
    assert sum(pose == 1 for _,_,pose,_ in expected_events) == 10+robin
    from check_blink import check_entry
    replacements = []
    for f,kind,pose,x in expected_events:
        if pose==1:
            ram = targets[f].with_suffix(".ram").read_bytes()
            timer = (ram[0x112]+ram[0xb4]-10)&255
            check_entry(timer,kind)
            replacements.append((f,timer,kind))
    print("Cartridge replacements",replacements)
    # First replacement after both heroes have entered the street. The
    # diagnostic resamples 0112 once here, never a type, pose or hit.
    anchor = next(i for i,(f,_,_) in enumerate(replacements) if f>=2829)
    with (out/"effects.csv").open(newline="") as stream:
        commands = [(int(r["frame"]),int(r["value"],16)) for r in csv.DictReader(stream)
                    if r["value"] != "00" and int(r["frame"]) > 1968]
    bursts = [] if robin else alternate_samples()
    for name,rom,lut in builds:
        natural = []
        def verify_roll(frame,memory):
            n = frame+1668
            base = memory[0x03000000]
            if n==(2692 if robin else 2496):
                verify_roll.addr = base+ctypes.string_at(base,0x7e00).index(pack("<4i",70,116 if robin else 109,0,0))
            if n<first:
                return
            s = (ctypes.c_int*224).from_address(verify_roll.addr)
            assert s[181]==0x3e and s[190:192]==[10,10]
            if n not in reference:
                return
            if s[175]==1 and getattr(verify_roll,"prev",None)==0:
                assert s[174]==220 and not s[223]
                check_entry(s[207],s[177])
                natural.append((n,s[207],s[177]))
            verify_roll.prev = s[175]
        at = None
        offset = None
        sounds, slots, checked = [], [], set()
        guards = {}
        last = pos = 0
        advances = set()

        def observe(frame,memory):
            nonlocal offset,last,pos
            n = frame+1668
            effect = ctypes.c_uint32.from_address(memory[0x02000000]+760).value
            if effect and effect != last and n > 1968:
                sounds.append((n,effect))
            if effect == 11:
                ptr,_,size,current = unpack_from("<4I",ctypes.string_at(memory[0x02000000]+756,16))
                if last == 11:
                    advances.add(current-pos)
                elif bursts:
                    start = ptr-0x08000000
                    data = (np.frombuffer(rom,np.uint8,size,start)^128).tobytes()
                    assert all(data == ref for _,_,ref in bursts)
                pos = current
            last = effect
            ram = memory[0x03000000]
            if at is None:
                verify_roll(frame,memory)
            if n==at:
                value = ctypes.c_uint8.from_address(memory[0x02000000]+1460)
                value.value = (value.value+replacements[anchor][1]-sample)&255
            if n == (2692 if robin else 2496):
                offset = ctypes.string_at(ram,0x7e00).index(pack("<4i",70,116 if robin else 109,0,0))
            if offset is not None and n in targets:
                st = unpack_from("<192i",ctypes.string_at(ram+offset,768))
                if n in reference:
                    guards[n] = (st[177],st[175],st[174])
                assert st[178] == robin and st[181] == 0x3e and st[190:192] == (10,10)
                if targets[n].stem.endswith("-cycle"):
                    slots.append(st[180])

        def capture(frame,video):
            n = frame+1668
            if n not in targets:
                return
            lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            assert 255 not in lcd
            with Image.open(targets[n]) as image:
                expected = np.asarray(image)
                if n <= (2692 if robin else 2633):
                    assert np.array_equal(lcd,expected), (name,n)
                elif targets[n].stem.endswith("-load"):
                    # Robin encounters the heavy guard on the right.
                    assert np.array_equal(lcd[:,:140],expected[:,:140]), (name,n)
                elif targets[n].stem.endswith(("-cycle","-released","-before","-changed")):
                    if robin and (n in (5397,5399) or (n==5396 and at is None)):
                        # GBA shows the new icon on the logic tick. The
                        # cartridge LCD catches up on the release refresh.
                        with Image.open(targets[5400]) as released:
                            expected = np.asarray(released)
                    # Motion behind transparent HUD pixels varies, but the
                    # opaque icon and the absent digits must match.
                    assert np.array_equal(lcd[:26,85:115],expected[:26,85:115]), (name,n)
            checked.add(n)

        mgba.run(rom,list(gba_route(robin)),probe=observe,video_probe=capture)
        print(name,"ordinary replacements",natural)
        assert len(natural)==len(replacements)
        assert slots==[1,2,3,4,0,1] and checked==set(targets)
        assert [v for _,v in sounds]==[v for _,v in commands]
        print(name,"ordinary sound offsets",[f-g for (f,_),(g,_) in zip(sounds,commands)])
        at,sample,kind = natural[anchor]
        assert kind==replacements[anchor][2]
        sounds.clear()
        slots.clear()
        checked.clear()
        guards.clear()
        offset = None
        last = pos = 0
        mgba.run(rom,list(gba_route(robin)),probe=observe,video_probe=capture)
        actual_events = guard_events(guards)
        assert len(actual_events) == len(expected_events), (name,actual_events)
        for actual,expected in zip(actual_events,expected_events):
            f,kind,pose,x = expected
            g,k,p,y = actual
            assert (k,p) == (kind,pose) and abs(g-f) <= 5, (name,actual,expected)
            assert abs(y-x) <= 4 and (y > 240) == (x > 240), (name,actual,expected)
        print(name,"aligned at",at,len(actual_events),"recoil and replacement events matched")
        advance, = advances
        if bursts:
            error = max(abs(((len(data)-1)<<16)/advance-(end-start)) for start,end,data in bursts)
            print(name,"alternate throw maximum duration error",round(error,4))
            assert error < .2
        assert slots == [1,2,3,4,0,1] and checked == set(targets)
        assert len(sounds) == len(commands), (sounds,commands)
        for (f,actual),(g,expected) in zip(sounds,commands):
            limit = {14:1,17:1,8:3 if robin else 4,11:2 if robin else 3}.get(actual,4)
            assert actual == expected and abs(f-g) <= limit, (name,f,g,actual,expected)
        print(name,"Robin" if robin else "Batman","inventory code, direct card, street,",23+robin,"throws and all five slots matched")


def check_lives_option(builds, difficulty, valid):
    """24:7E03 keeps the chosen difficulty but skips the initial lives store."""
    import ctypes
    from struct import pack
    from check_guards import mgba
    from check_difficulty import options
    steps = options(difficulty)+list(lives_sequence(True,valid))+list(route(False,False))
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        cart.replay(steps,out)
        load, = out.glob("*-load.ram")
        d = load.read_bytes()
        expected = 30 if valid else (5,3,3,1)[difficulty]
        assert d[0xbf]&15 == difficulty and d[0x2c1] == expected, (difficulty,valid,d[0xbf],d[0x2c1])
        assert bool(d[0xd0]&4) == valid
    finally:
        if out.exists():
            rmtree(out)
    steps = list(menu_tape(steps))
    end = sum(int(s.split()[0]) for s in steps)
    for name,rom,_ in builds:
        seen = []
        def observe(n,memory):
            if n == end:
                data = ctypes.string_at(memory[0x03000000],0x7e00)
                marker = pack("<4i",70,109,0,0)
                assert data.count(marker) == 1
                offset = data.index(marker)
                seen.append((data[offset+179*4],data[offset+232*4]))
        mgba.run(rom,steps,probe=observe)
        assert seen == [(difficulty,expected)], (name,difficulty,valid,seen)
    print("Options",difficulty,"valid",valid,"lives",expected)


def capture_card_frames(tape):
    """Capture both BIOS text passes and the last complete street card."""
    first = tape.index("1 first A") if "1 blank" in tape else len(tape)-2
    frames = []
    for line in tape[first:]:
        n,tag,*buttons = line.split()
        frames.extend([" ".join(["1","text",*buttons])]*(int(n)-1))
        frames.append(" ".join(["1",tag,*buttons]))
    tape[first:] = frames


def compare_life_loss(builds, items, robin, hud, expected, out):
    """Use the inactive Exit entry to enter C with the normal GBA A binding."""
    import ctypes
    from struct import pack
    from check_guards import mgba, np
    from check_palette_frames import check_batman_bezel
    steps = list(menu_tape(route(items,True,robin,exit_entry=True)))
    loaded = sum(int(s.split()[0]) for s in steps)
    steps += ["3100 input"]
    # Locate the complete card independently of the first partial glyphs.
    anchor = loaded+1668-(210 if items else 180)
    with Image.open(next(out.glob(f"{anchor:06}-*.png"))) as image:
        card = image.tobytes()
    full = []
    for path in sorted(out.glob("*.png")):
        n = int(path.name[:6])
        if anchor-120 <= n <= loaded+1668:
            with Image.open(path) as image:
                if image.tobytes() == card:
                    full.append(n)
    assert len(full) >= 145 and full == list(range(full[0],full[-1]+1)), full
    for name,rom,lut in builds:
        actual = []
        cues = []
        previous = loss = 0
        lives = None
        checked = []
        def probe(n,mem):
            nonlocal lives,loss,previous
            cue = ctypes.c_uint32.from_address(mem[0x02000000]+760).value
            if cue == 17 and cue != previous:
                cues.append(n)
            previous = cue
            if n == loaded:
                data = ctypes.string_at(mem[0x03000000],0x7e00)
                marker = pack("<4i",70,116 if robin else 109,0,0)
                assert data.count(marker) == 1, (name,n,items,robin,cues)
                offset = data.index(marker)
                lives = ctypes.c_uint.from_address(mem[0x03000000]+offset+232*4)
                assert lives.value == 30, (name,n,lives.value)
                assert (data[offset+181*4] == 0x3e) == items
            if lives is not None and lives.value == 29 and not loss:
                loss = n
        def capture(n,video):
            raw = np.frombuffer(video[2],"<u2").reshape(160,240)
            check_batman_bezel(n,raw)
            if anchor-120 <= n+1668 <= loaded+1668 and lut[raw[:,20:220]].tobytes() == card:
                actual.append(n+1668)
            if n == loaded or (loss and n == loss+2):
                lcd = lut[raw[16:23,44:56]]
                assert lcd.tobytes() == (hud.crop((24,16,36,23)).tobytes() if n == loaded else expected), (name,n,lcd)
                if n == loaded:
                    assert lut[raw[14:21,117:131]].tobytes() == hud.crop((97,14,111,21)).tobytes()
                checked.append(n)
        mgba.run(rom,steps,probe=probe,video_probe=capture)
        assert actual and actual == list(range(actual[0],actual[-1]+1))
        assert max(abs(full[i]-actual[i]) for i in (0,-1)) <= 1, (name,full,actual)
        print("Full Level 1 card",full[0],full[-1],"GBA",actual[0],actual[-1])
        assert len(cues) == 1+items and checked == [loaded,loss+2], (name,cues,checked,loss)
        print(name,"Robin" if robin else "Batman","inventory",items,"30 to 29 by input",checked)


def check(items, lives, builds=(), robin=False):
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        exit_entry = bool(lives and builds)
        tape = list(route(items,lives,robin,guards=bool(builds),exit_entry=exit_entry))
        if lives and builds:
            capture_card_frames(tape)
            tape += ["2600 loss"]
        cart.replay(tape,out,effects=True)
        with (out/"effects.csv").open(newline="") as stream:
            commands = [(r["pc"],int(r["value"],16)) for r in csv.DictReader(stream)
                        if r["value"] != "00"]
        assert commands.count(("461f",17)) == items+lives
        assert commands.count(("7ed0",14)) == (2 if items else 3)
        # 2A:630B bypasses equipment selection when D0.1 is set.
        load, = out.glob("*-load.ram")
        state = load.read_bytes()
        assert state[0xcc] == 53 and state[0x2c0] == 20
        assert state[0xd0]&6 == (2*items+4*lives)
        assert state[0x2c1] == (30 if lives else 3)
        assert state[0x208:0x20b] == bytes.fromhex("c007c0" if items else "8a0100")
        with Image.open(load.with_suffix(".png")) as image:
            hud = image.crop((0,0,200,26))
        if items:
            frames = []
            for label in ("first","suffix","card","blank","street"):
                with Image.open(next(out.glob(f"*-{label}.png"))) as image:
                    frames.append(image.tobytes())
                    if label == "street":
                        rect = (24,16,36,23)
                        assert image.crop(rect).tobytes() == hud.crop(rect).tobytes()
            changes = [sum(x != y for x,y in zip(a,b)) for a,b in zip(frames,frames[1:])]
            if exit_entry:
                # The two extra cursor moves each way shift the BIOS text pass.
                assert changes == [28236 if robin else 35,590,0,29740 if robin else 29726], changes
            else:
                assert changes == [0 if lives or robin else 387,0,590,29740 if robin else 29726], changes
        if items and not lives:
            # Batman loses one press during hit recovery. Robin avoids the hit.
            assert commands.count(("7012",8)) == 11+robin and commands.count(("703e",11)) == 12
            for path in out.glob("*-toss.ram"):
                assert path.read_bytes()[0x208:0x20b] == bytes.fromhex("c007c0")
            assert [p.read_bytes()[0x216] for p in sorted(out.glob("*-cycle.ram"))] == [1,2,3,4,0,1]
        print("Cartridge inventory",state[0x208:0x20b].hex(),"lives",state[0x2c1])
        if lives and builds:
            loss, = out.glob("*-loss.ram")
            assert loss.read_bytes()[0x2c1] == 29
            with Image.open(loss.with_suffix(".png")) as image:
                compare_life_loss(builds,items,robin,hud,image.crop((24,16,36,23)).tobytes(),out)
        elif builds:
            compare(builds,out,robin)
        return hud
    finally:
        if out.exists():
            rmtree(out)


def menu_codes(builds):
    """Compare code effects in all four 28:7E14 callers after a cold boot."""
    from check_guards import mgba
    from check_audio import SKIP
    import ctypes
    from struct import pack, unpack_from

    def taps(*keys):
        return [s for k in keys for s in ("5 press "+k,"100 wait")]

    for menu,entry,finish in (
        ("Start",[],taps("A","A")),
        ("Options cursor",taps("RIGHT"),taps("A","A")),
        ("Options",taps("RIGHT","A"),taps("A","LEFT","A","A")),
        ("Hero",taps("A"),taps("A")),
        ("Equipment",taps("A","A"),taps("UP","A"))):
        # Lives ends on Right. Inventory sends Up and two Lefts.
        # On Options this returns to the difficulty row. On Equipment
        # the extra Up reaches Start, which rewrites 0208..020A.
        seq = entry+code(("C","LEFT","DOWN","B","RIGHT"))+code(("D","UP","LEFT","LEFT"))
        if menu == "Hero":
            finish = ["190 wait"]+finish
        lines = seq+finish+["240 load"]
        out = cart.ROOT/"build/batman-robin"/uuid4().hex
        try:
            cart.replay(lines,out,effects=True)
            data = next(out.glob("*-load.ram")).read_bytes()
            assert data[0x2c1] == 30 and data[0xd0]&6 == 6, menu
            equipment = menu == "Equipment"
            assert data[0x208:0x20b].hex() == ("8a0100" if equipment else "c007c0"), menu
            expected = (data[0xbf]&15,data[0x2c1],6 if equipment else 62,0)
        finally:
            if out.exists():
                rmtree(out)
        mapping = {"C":"L","D":"B","B":"R"}
        steps = SKIP+[" ".join([n,tag,*(mapping.get(k,k) for k in keys)])
                      for n,tag,*keys in map(str.split,lines)]
        for name,rom,_ in builds:
            end = sum(int(step.split()[0]) for step in steps)
            seen = []
            def probe(n,mem):
                if n < end-150 or seen:
                    return
                ram = ctypes.string_at(mem[0x03000000],0x7e00)
                i = ram.find(pack("<4i",70,109,0,0))
                if i >= 0:
                    s = unpack_from("<238i",ram,i)
                    seen.append((s[179],s[232],s[181],s[178]))
            mgba.run(rom,steps,probe=probe)
            assert seen == [expected], (menu,name,seen,expected)
            print(name,menu,"both codes",seen[0])


def ending_menus(builds):
    """The ending must restore the menu that invoked it, including its cursor."""
    from check_audio import SKIP
    from check_guards import mgba
    from hashlib import sha256
    for name,rom,_ in builds:
        reference = None
        for keys in ((),("RIGHT","A","DOWN"),("A","RIGHT"),("A","A","DOWN","A")):
            prefix = SKIP+[s for k in keys for s in ("5 press "+k,"215 wait")]
            end = sum(int(step.split()[0]) for step in prefix)
            images = {}
            def capture(n,video):
                if n-end in (0,310,365,466):
                    images[n-end] = sha256(video[2]).digest()
            mgba.run(rom,prefix+code(("R","B")*3)+["50 wait","5 press A","110 wait"],
                     video_probe=capture)
            assert images[0] == images[466], (name,keys)
            animation = images[310],images[365]
            assert animation[0] != animation[1]
            if reference is None:
                reference = animation
            assert animation == reference, (name,keys)
        print(name,"ending and return in all four menus")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",nargs="?",type=Path)
    parser.add_argument("--matrix",type=Path)
    args = parser.parse_args()
    builds = []
    if args.candidate:
        from check_guards import np, pixel, presets
        from check_palette_frames import DIAGNOSTIC
        colors = presets(args.candidate/"gamecom2gba.exe")
        colors["diagnostic"] = DIAGNOSTIC
        paths = {"original":args.candidate}
        if args.matrix:
            paths.update({key:args.matrix/key for key in ("grayscale","diagnostic")})
        for name,folder in paths.items():
            lut = np.full(65536,255,dtype=np.uint8)
            lut[list(map(pixel,colors[name].split(",")))] = [4,2,1,0]
            builds.append((name,(folder/"batman-robin.gba").read_bytes(),lut))
    if builds:
        menu_codes(builds)
        ending_menus(builds)
        from check_exit import street_clear
        for name,rom,_ in builds:
            for robin in (False,True):
                print(name,"Robin" if robin else "Batman","unlimited throws")
                street_clear(rom,robin=robin,inventory=True)
    normal = check(False,False)
    inventory = check(True,False,builds)
    check(True,False,builds,True)
    lives = check(False,True,builds)
    both = check(True,True,builds)
    if builds:
        check(False,True,builds,True)
        check(True,True,builds,True)
        for difficulty in range(4):
            check_lives_option(builds,difficulty,True)
        check_lives_option(builds,3,False)
    # 28:6F0C draws two six-pixel digits. The code hides the ammo
    # numbers at 28:6E6E while retaining the item icon.
    for rect,a,b,c,d in (((24,16,36,23),normal,inventory,lives,both),
                         ((97,14,111,21),normal,lives,inventory,both)):
        images = [image.crop(rect).tobytes() for image in (a,b,c,d)]
        assert images[0] == images[1] != images[2] == images[3]
