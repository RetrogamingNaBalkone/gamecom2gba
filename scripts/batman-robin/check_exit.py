"""Compare Level 1 routes, including a separate Stage 2 camera diagnostic."""
from batman_boot import skip_intro
import argparse
import sys
import ctypes
from pathlib import Path
from shutil import rmtree
from struct import pack, unpack_from
from uuid import uuid4

from PIL import Image

import replay_cart as cart


def route(stairs, stage2=False, throws=False):
    # Original 30-life code, then the normal Batman and equipment selections.
    steps = []
    for key in ("C", "LEFT", "DOWN", "B", "RIGHT"):
        steps.extend(["5 input "+key, "25 input"])
    steps += ["180 menu", "5 input LEFT", "30 start"]
    steps += (cart.HERE/"jump.txt").read_text().splitlines()[:17]
    attack = ["39 input RIGHT", "6 input D", "6 input"]
    steps += attack*374 + ["150 input RIGHT", "6 input B", "6 input"]*5 + attack*529
    steps += ["240 input RIGHT"] + ["6 input RIGHT C","27 input RIGHT",
                                    "6 input RIGHT C","45 input RIGHT"]*5
    steps += ["45 input LEFT","12 input","6 input C","12 input","6 input C"]
    if stage2:
        steps += ["210 input"] + attack*182
        steps += ["24 input LEFT","6 input B","39 input","6 input B","60 input",
                  "330 input RIGHT","30 input","5 input UP","25 input","5 input A","250 input"]
    elif stairs:
        steps += ["210 input","6 input B","42 input","401 input RIGHT"]
    else:
        steps += ["300 input"]
    frames = {22743,23253,38043,40587,40590,40605,40681,40684,40687,40690,40693,40696}
    frames.update(range(40750,40888))
    frames.update((48294,50331,50376,50409,50513))
    end_frame = 51071 if stairs else 50709
    frames.update(range(50566,end_frame+1))
    if stage2:
        end_frame = 60684
        frames.update(range(60154,end_frame+1))
    if throws:
        # Keep Right held on the first playable frame, then release for
        # each throw. The original C2 still holds Right from the last exit.
        assert steps[-1] == "250 input"
        steps[-1:] = ["109 input"] + ["45 input RIGHT","6 input B","42 input RIGHT"]*2
        end_frame = 60729
        frames.update(range(60685,end_frame+1))
    clock = sum(int(s.split()[0]) for s in cart.BOOT)
    for step in steps:
        length, _, *keys = step.split()
        end = clock+int(length)
        for n in range(clock+1,end+1):
            if n in frames or n == end:
                yield " ".join([str(n-clock),"exit" if n in frames else "input",*keys])
                clock = n
            if n == end_frame:
                return


def gallery_route():
    # Keep the original direction history from Stage 1. Stop before the
    # first throw to take the longer path down to the lower corridor.
    clock = sum(int(s.split()[0]) for s in cart.BOOT)
    for step in route(False,True,True):
        length, _, *keys = step.split()
        clock += int(length)
        yield step
        if clock == 60543:
            break
    assert clock == 60543
    attacks = ["39 input RIGHT","6 input D","6 input"]
    leap = ["6 input RIGHT C","27 input RIGHT","6 input RIGHT C","48 input RIGHT"]
    left = ["9 input","46 input LEFT","6 input LEFT D"]
    steps = ["45 input RIGHT","6 input B","42 input RIGHT"]*5
    steps += attacks*78 + ["39 input RIGHT"] + leap*33
    steps += ["57 input RIGHT","135 input","15 input LEFT"]+["6 input B","84 input LEFT"]*5
    steps += ["39 input LEFT","6 input D","6 input","39 input LEFT"]
    steps += left*45 + left[:2] + left*5 + ["6 input D","42 input"]*3
    steps += ["135 input LEFT","12 switch"]+["6 input D","42 switch"]*11
    steps += ["10 input","38 switch RIGHT","13 corridor RIGHT","6 input RIGHT D"]
    steps += ["10 input","51 corridor RIGHT","6 input RIGHT D"]*35
    for step in steps:
        length, label, *keys = step.split()
        end = clock+int(length)
        for n in (61499,61502,61505,67157,67163,67302,67310,67445,67465,67472,67502,
                  68719,68720,68725,68742,68820,68821,68825,68841):
            if clock < n <= end:
                kind = "stairs" if n < 62000 else "gun" if n < 68000 else "door"
                yield " ".join([str(n-clock),kind,*keys])
                clock = n
        if clock < end:
            yield " ".join([str(end-clock),label,*keys])
        clock = end


def gallery_check(out):
    for frame,pose,hp,box in (
        (67157,25,16,(1,1010,1040,200,269)),
        (67302,23,15,(1,1000,1100,79,179)),
        (67310,23,14,(0,1000,1100,79,179)),
        (67445,28,14,(3,1150,1180,200,269)),
        (67465,28,14,(3,1150,1180,200,269))):
        r = (out/f"{frame:06}-gun.ram").read_bytes()
        assert unpack_from(">B2H",r,0x2a31) == (pose,1096,140)
        assert r[0x2c0] == hp and unpack_from(">B4H",r,0x2965) == box
    effects = (out/"effects.csv").read_text().splitlines()
    for frame in (40697,50411,60051):
        assert any(line.split(",")[:2] == [str(frame),"61f8"] and
                   line.split(",")[4:6] == ["02c8","0e"] for line in effects), frame
    for frame in (67157,67302,67445):
        assert any(line.lower().startswith(f"{frame},6ae1,20,24,02c8,14,") for line in effects)
    for frame,slot,door,x,finish in ((68720,0x2848,0x224,1408,68742),(68821,0x2841,0x21e,1360,68841)):
        before,active,after = [(out/f"{n:06}-door.ram").read_bytes() for n in (frame-1,frame,finish)]
        assert before[slot] == 0 and before[door]&1
        assert unpack_from(">2H",active,0x2b0) == (x,348)
        assert not active[door]&1 and active[door+3]&1
        assert (active[slot],active[slot+5]) == (30,7)
        assert (after[slot],after[slot+5]) == (1,7)
    for i in range(12):
        n = 72039+48*i
        ram = (out/f"{n:06}-switch.ram").read_bytes()
        assert unpack_from(">H",ram,0x2b0)[0] == 702
        assert ram[0x29b] == min(i,10)
        assert ram[0xea] == (11 if i < 10 else 0)
        assert ram[0xd3] == int(i >= 10)
        assert bool(ram[0x260]&1) == (i < 10)
        assert all(bool(ram[j]&1) == (i >= 10) for j in (0x24e,0x251,0x25a,0x25d))
    for n,x,quota in ((74303,1616,25),(74973,1706,24)):
        data = (out/f"{n:06}-corridor.ram").read_bytes()
        assert unpack_from(">2H",data,0x2b0) == (x,348)
        assert data[0xea:0xec] == bytes((0,quota))
    print("Diagnostic Tigerbyte gallery switch, open door and first second-quota defeat matched")


def corridor():
    path = ["45 input RIGHT","6 input R","42 input RIGHT"]*5
    path += ["39 input RIGHT","6 input B","6 input"]*64
    jump = ["6 input RIGHT A","27 input RIGHT","6 input RIGHT A","48 input RIGHT"]
    # Pause before the last double jump so the moving guard clears
    # the 24-pixel door crop before the trigger at world X 1408.
    path += jump*11 + jump[:2] + ["30 input"] + jump[2:]
    path += ["6 input","123 input LEFT"]+["9 input","46 input LEFT","6 input LEFT B"]*27
    punches = ["6 input B","42 input"]
    path += punches*13 + ["12 input LEFT","6 input"] + punches*18
    # Turn back toward the switch after the hit from behind.
    path += ["3 input LEFT","6 input"] + punches*7
    path += ["10 input","51 input RIGHT","6 input RIGHT B"]*36
    return path


def tank_fixture(image,steps):
    from check_guards import mgba
    # Isolate a stationary target at the edge and just inside the right
    # attack, then exercise the upper and central lanes independently.
    cases = [(1150,228,3429,(28,20,3,1,20)), (1152,228,3429,(28,19,0,1,20)),
             (1048,146,3429,(23,19,0,0,20)), (1096,228,3475,(27,19,0,0,20)),
             (1070,146,3434,"B"), (1064,146,3440,"R")]
    for x,y,n,expected in cases:
        seen = []
        def observe(frame,memory):
            nonlocal offset
            k = frame+1668
            ram = memory[0x03000000]
            if k == 2850:
                offset = ctypes.string_at(ram,0x7e00).index(pack("<4i",70,109,0,0))
            if k == 3400:
                s = (ctypes.c_int*591).from_address(ram+offset)
                assert tuple(s[585:591]) == (22,10,1,0,0,0)
                s[0],s[1],s[3],s[7],s[8] = 132,109,x-132,y-109,y+41
            if k == 3411 and expected == "B":
                s = (ctypes.c_int*591).from_address(ram+offset)
                assert (s[585],s[587],s[590],s[205],s[206]) == (22,0,1,0,25)
            if k == n:
                s = (ctypes.c_int*591).from_address(ram+offset)
                effect = ctypes.c_uint32.from_address(memory[0x02000000]+760).value
                seen.append((s[585],s[182],s[588],s[589],effect))
                if isinstance(expected,str):
                    assert (s[205],s[206]) == (500,24)
        offset = None
        if isinstance(expected,str):
            inputs = ["14 input"]+[f"4 input {expected}","18 input"]*3
            result = (0,20,0,0,1 if expected == "B" else 8)
        else:
            inputs = ["145 input"]
            result = expected
        mgba.run(image,steps+inputs,probe=observe)
        assert seen == [result], (x,y,seen)


def upper_patrols(image, colors):
    """Redirect Continue once, then climb using only the hook and D-pad."""
    from hashlib import sha256
    from check_guards import batman_tape, mgba, np, pixel
    lut = np.zeros(65536, np.uint8)
    lut[list(map(pixel, colors.split(",")))] = [4,2,1,0]
    entry = skip_intro()+batman_tape("again")+["310 input"]
    start = sum(int(line.split()[0]) for line in entry)
    hook = ["6 input R","18 input"]
    for section, route, frames in [
        # Above the staircase, including the hit after landing.
        (2, hook*15+["180 input RIGHT"]+hook*16, {
            750:"3ebb5ff55543701bd3a42e75cfca8cb713cb7fbf7ea77c1c577aed34167687c0",
            870:"b483043394f684a68d12c5eb50001a35d8432208b013564010b5b75e7e48021d",
            900:"3b606dbcd1ece7a03c1616bfc0ac9bddaf14467b84674e157f09757ded553aa8",
        }),
        # Upper walkway after the lift, on two consecutive ascents.
        (7, hook*22+["100 input"], {
            360:"9c8c58568d91ef69e4c24f1152027e4bd4e5e5130756f4649406433d01cceade",
            420:"62602ecb3a42ee581781294845d22c14ca3c1c5f9fdde1914ad220705d86d090",
            540:"915a8559b71bc0b7569b726ac3c0e285b09ef8cf89df86f537f3ed8de313da35",
        }),
    ]:
        address = None

        def observe(frame, memory):
            nonlocal address
            if frame+1668 == 2850:
                ram = memory[0x03000000]
                address = ram+ctypes.string_at(ram,0x7e00).index(pack("<4i",70,109,0,0))
            if frame+1668 == 4970:
                (ctypes.c_int*238).from_address(address)[237] = section
            if frame >= start:
                s = (ctypes.c_int*238).from_address(address)
                k = frame-start
                assert s[237] == section and s[7] >= 0, (section,k,s[7])
                if section == 2 and k in (870,900):
                    assert (s[7],s[8],s[182]) == (0,135,16 if k == 870 else 15)

        def capture(frame, video):
            k = frame-start
            if k in frames:
                lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
                assert sha256(lcd.tobytes()).hexdigest() == frames.pop(k), (section,k)

        mgba.run(image,entry+["6 input L","15 input"]+route,probe=observe,video_probe=capture)
        assert not frames, sorted(frames)
        print("Upper patrols visible in section", section)


def gallery_roof(image, steps):
    """Keep F8F0 active through a jump that wraps the cartridge camera."""
    from check_guards import mgba
    address = None
    seen = set()

    def observe(frame, memory):
        nonlocal address
        n = frame+1668
        if n == 2850:
            ram = memory[0x03000000]
            address = ram+ctypes.string_at(ram,0x7e00).index(pack("<4i",70,109,0,0))
        if n < 3400:
            return
        s = (ctypes.c_int*591).from_address(address)
        if n == 3400:
            assert s[237] == 3 and s[57]+20 == 2620 and s[58]+s[7] == 79
            s[236],s[206] = 1,0
            for i in range(18):
                s[13+i*9] += s[7]-1
            s[0],s[1],s[3],s[7],s[8] = 100,67,2520,1,109
        if 3424 <= n <= 3520:
            assert s[7] == 0 and s[58]+s[7] == 79, n
        # The first blow misses in midair. The next connects after landing.
        expected = {3428:(11,20), 3440:(1,20), 3508:(10,20), 3520:(11,19)}
        if n in expected:
            assert (s[60],s[182]) == expected[n], n
            seen.add(n)

    mgba.run(image,steps+["16 input","6 input A","140 input"],probe=observe)
    assert len(seen) == 4


def retap_direction(lines, state):
    # Release the D-pad during the standing delay after damage, then
    # press it again on recovery. Holding through it queues pose 16.
    # Let the standing continuation play out before resuming the
    # campaign attack pattern. check_equipment --stance separately
    # requires immediate control on the first standing frame.
    delay_age = jump_age = 0
    jump = latched = False
    skipped = set()
    retry = set()
    for line in lines:
        count, label, *keys = line.split()
        skipped.intersection_update(keys)
        for _ in range(int(count)):
            current = state()
            buttons = list(keys)
            waiting = current and current[4] == 1
            delay_age = delay_age+1 if waiting and current[183] == 2 else 0
            jump_age = jump_age+1 if waiting and current[183] == 3 else 0
            # If the attack request fell precisely on the preceding
            # timer boundary, tap on the last standing tick. A rear guard
            # delays B by one poll, as does the normal item handler for R.
            if current and current[4] == 36:
                # The last hit frame can already latch an item request.
                skipped.update(k for k in keys if k == "R")
            if current and current[4] == 1 and current[183] == 1:
                if jump and "B" not in buttons:
                    retry = {"A"}
                buttons.extend(sorted(retry.difference(buttons)))
                skipped.difference_update(retry)
            retry = set()
            # Take off on the last tick if the route requested a jump
            # during the two-tick buffer window in street_tick.
            if current and current[4] == 1 and current[183] in (2,3):
                if "B" in keys and not latched:
                    jump = False  # a subsequent strike clears the buffer
                elif "A" in keys and "A" not in skipped:
                    jump = True
                    # A queued within this actor update precedes B.
                    latched = jump_age >= 3 or current[183] == 2
            else:
                jump = latched = False
            if current and current[4] == 1 and current[183] >= 2:
                # Skip the entire tap. Restoring a held button halfway
                # through would synthesize a fresh press on recovery.
                if current[183] == 2:
                    retry = {k for k in keys if k not in skipped and
                             (k == "R" or (k == "B" and current[217] and delay_age >= 3))}
                # A jump on the third refresh is already latched for
                # the next actor update by main.c (EARLY_JUMP).
                if delay_age >= 3 and "A" in keys and "A" not in skipped:
                    jump = False
                else:
                    skipped.update(k for k in keys if k in ("A","B","R","L"))
                if current[183] == 2:
                    buttons = [k for k in buttons if k not in ("LEFT","RIGHT")]
            yield "1 "+label+" "+" ".join(k for k in buttons if k not in skipped)


def gallery_audio(out):
    """Measure effect 20 in the three moving gunner attacks at 24:6ADB."""
    import csv
    path = out/"gun-audio"
    if not path.exists():
        steps = []
        clock = sum(int(s.split()[0]) for s in cart.BOOT)
        for step in gallery_route():
            count,_,*keys = step.split()
            steps.append(" ".join([count,"input",*keys]))
            clock += int(count)
            if clock >= 67480:
                break
        cart.replay(steps,path,left_camera=True,dac=True,watch_frames=(67150,67480))
    bursts = []
    last = -1
    with (path/"dac.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            if row["pc"] != "5767":
                continue
            frame = int(row["frame"])
            time = frame+int(row["cycle"])/82287
            if frame > last+1:
                bursts.append((frame,time,bytearray()))
            bursts[-1][2].append(int(row["value"],16))
            last = frame
            if len(bursts[-1][2]) == 2730:
                bursts[-1] += (time-bursts[-1][1],)
    assert [b[0] for b in bursts] == [67158,67303,67446]
    assert all(len(b[2]) == 2730 and b[2] == bursts[0][2] for b in bursts)
    return bytes(bursts[0][2]), [b[3] for b in bursts]


# Wait in Equipment before confirming so that 26:60F4 selects the
# cartridge patrol type (T < 80) on the shortened diagnostic route.
GALLERY_WAIT = 6


def doorway_fixture(out,image,lut,steps):
    from check_guards import mgba, np
    # Shorten Stage 1 only. Follow the actual stairs and drop into the corridor.
    sample,spans = gallery_audio(out)
    plays = []
    entry = steps[:-1]+["109 input"]
    tank_fixture(image,entry)
    gallery_roof(image,entry)
    path = entry[:-2]+[f"{GALLERY_WAIT} input"]+entry[-2:]+corridor()
    crops = {6540:67163,6777:67472,6826:67502}
    # One vertical pixel of camera correction reverses the world parity.
    # Compare the exposed background above the actors and below the HUD.
    stairs = {}
    for start,source in ((4216,61499),(4219,61502),(4222,61505)):
        with Image.open(out/f"{source:06}-stairs.png") as original:
            strip = np.asarray(original)[30:80].copy()
        for n in range(start,start+3):
            stairs[n] = strip
    cameras = {}
    checked = set()
    counts, passage = set(), set()
    offset = state = None
    events = []
    matches = set()
    with Image.open(out/"068725-door.png") as original:
        right = np.asarray(original)[43:140,126:150].copy()
    with Image.open(out/"068825-door.png") as original:
        left = np.asarray(original)[43:140,:28].copy()

    def observe(frame,memory):
        nonlocal offset, state
        n = frame+1668-GALLERY_WAIT
        if 6800 <= n <= 7270:
            addr = memory[0x02000000]+756
            ptr,fx,size,pos,rate = unpack_from("<5I",ctypes.string_at(addr,20))
            if fx == 20:
                if not plays or plays[-1][-1][0] != n-1:
                    plays.append([])
                    start = ptr-0x08000000
                    assert size == len(sample) and 0 <= start <= len(image)-size
                    assert bytes(v^128 for v in image[start:start+size]) == sample
                plays[-1].append((n,pos,rate))
        if n < 2850:
            return
        ram = memory[0x03000000]
        if offset is None:
            marker = pack("<4i",70,109,0,0)
            region = ctypes.string_at(ram,0x7e00)
            assert region.count(marker) == 1
            offset = region.index(marker)
        if n < 3386:
            return
        state = s = unpack_from("<238i",ctypes.string_at(ram+offset,952))
        if s[237] != 3:
            return
        counts.add(s[231])
        if n in crops:
            cameras[n] = s[3],s[7],ctypes.c_int.from_address(ram+offset+585*4).value
        assert bool(s[236]) == (s[231] == 10)
        if s[0]+s[3] > 1621:
            assert s[236] and not s[206]
            passage.add(s[234])
        for slot in (159,150):
            if s[slot] == 30 and not any(event[0] == slot for event in events):
                events.append((slot,s[0]+s[3],s[1]+s[7],s[slot+1],s[229],n))
            if s[slot] == 1 and events and events[-1][0] == slot:
                assert s[slot+1] == 7 and abs(n-events[-1][-1]-21) <= 1
                events.append((0,n))

    def capture(frame,video):
        n = frame+1668-GALLERY_WAIT
        if n in stairs:
            lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[30:80,20:220]]
            assert np.array_equal(lcd,stairs.pop(n)), n
        if n in crops:
            g,t,pose = cameras[n]
            file = out/f"{crops[n]:06}-gun.ram"
            r = file.read_bytes()
            u,v = unpack_from(">HH",r,0xc4)
            assert r[0x2a31] == pose
            a,b,y = max(g,u,1068),min(1131,g+200,u+200),max(t,v)+26
            assert b-a >= 48 and 164-y >= 17
            lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            with Image.open(file.with_suffix(".png")) as original:
                assert np.array_equal(lcd[y-t:164-t,a-g:b-g],np.asarray(original)[y-v:164-v,a-u:b-u]), n
            checked.add(n)
        if not events or events[-1][0] == 0:
            return
        lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
        assert 255 not in lcd
        if np.array_equal(lcd[43:140,126:150],right):
            matches.add(159)
        if np.array_equal(lcd[43:140,:28],left):
            matches.add(150)

    mgba.run(image,retap_direction(path,lambda:state),probe=observe,video_probe=capture)
    assert len(plays) >= 3
    for play in plays:
        rate = play[0][2]
        assert all(pos == i*304*rate and step == rate for i,(_,pos,step) in enumerate(play,1))
        assert len(play)*304*rate < len(sample)<<16 <= (len(play)+1)*304*rate
        duration = ((len(sample)-1)<<16)/(304*rate)
        assert all(abs(duration-span) < .06 for span in spans), (duration,spans)
    print("Gunner",len(plays),"complete effects, 2730 samples each, duration",round(duration,3))
    assert not stairs and checked == set(crops)
    assert len(events) == 4 and matches == {159,150}, (events,matches)
    assert events[0][:-1] == (159,1408,348,7,4) and events[2][:-1] == (150,1360,348,7,5)
    assert counts == set(range(11)) and {24,25} <= passage, (counts,passage)
    print("Both doorway triggers, seven-tick poses and clear door crops matched. Passed X 1621 and reduced EB.")


def gallery_fixture(out,image,lut,steps):
    from check_guards import mgba, np
    # In a disposable GBA copy, move the 26 visible columns, object slots
    # and switch bounds together. Keep the actual strikes and gate logic.
    data = bytearray(image)
    marker = pack("<4H",300,389,80,1621)
    assert data.count(marker) == 1
    pos = data.index(marker)-8
    size = unpack_from("<I",data,pos+32)[0]*4
    ids = np.frombuffer(data,dtype="<u2",offset=pos+36,count=20000).reshape(50,400)
    ids[:,:26] = ids[:,81:107].copy()
    slots = pos+40036+size+172
    for p in [slots+20*i for i in range(23)]+[slots+460,slots+462]:
        data[p:p+2] = pack("<H",(unpack_from("<H",data,p)[0]-648)&0xffff)
    assert unpack_from("<4H",data,slots+460) == (28,44,324,336)
    seen, flames = set(), []
    for n in (72519,72567,72615):
        with Image.open(out/f"{n:06}-switch.png") as original:
            flames.append(np.asarray(original)[52:78,:68].copy())
    offset = None

    def observe(frame,memory):
        nonlocal offset
        if frame+1668 < 2850:
            return
        ram = memory[0x03000000]
        if offset is None:
            marker = pack("<4i",70,109,0,0)
            region = ctypes.string_at(ram,0x7e00)
            assert region.count(marker) == 1
            offset = region.index(marker)
        if frame+1668 < 3386:
            return
        state = unpack_from("<238i",ctypes.string_at(ram+offset,952))
        hits = state[231]
        assert bool(state[236]) == (hits == 10)
        assert (state[206] == 0) == (hits == 10)
        seen.add(hits)

    def capture(frame,video):
        if frame+1668 < 3386:
            return
        lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
        assert 255 not in lcd
        if flames and 10 in seen and np.array_equal(lcd[52:78,4:72],flames[0]):
            flames.pop(0)

    steps = steps[:-1]+["109 input","30 input","24 input LEFT","12 input"]
    steps += ["2 input B","3 input"]*154
    mgba.run(bytes(data),steps,probe=observe,video_probe=capture)
    assert seen == set(range(11)) and not flames, (seen,len(flames))
    print("Gallery switch matched all ten hit counts and three flame phases")


def check(out):
    def ram(frame):
        return (out/f"{frame:06}-exit.ram").read_bytes()

    for frame, x, gate, prompt in ((22743,732,1,True),(23253,806,1,False),
                                   (38043,2006,2,True),(40605,2300,2,False)):
        a = ram(frame)
        assert unpack_from(">H",a,0x2b0)[0] == x and a[0xd3] == gate, frame
        assert bool(a[0xd2]&2) == prompt, frame
    for frame, opened in ((40587,0),(40590,1)):
        a = ram(frame)
        assert (a[0x248],a[0x24b]) == (1-opened,opened), frame
    for i, y in enumerate((348,354,360,366,376,396)):
        a = ram(40681+3*i)
        assert unpack_from(">HH",a,0x2b0) == (2332,y), y
        assert a[0xbe] == (4 if y == 396 else 3)

    changes = []
    previous = None
    for frame in range(40750,40856):
        a = ram(frame)
        assert a[0xc8] == int(frame >= 40801), frame
        with Image.open(out/f"{frame:06}-exit.png") as lcd:
            pixels = lcd.tobytes()
        if pixels != previous:
            changes.append(frame)
        previous = pixels
    assert changes == [40750,40756,40768,40775,40782,40788,40795,40801,
                       40812,40819,40826,40833,40840,40847,40853,40854,40855], changes
    a = ram(40854)
    assert a[0xbe] == 1 and a[0xea:0xec] == bytes([9,0])
    assert unpack_from(">HH",a,0x2b0) == (70,109)
    assert ram(48294)[0xea] == 0
    for frame, x, y in ((50331,752,44),(50376,722,44),(50409,720,7),(50513,70,348)):
        assert unpack_from(">HH",ram(frame),0x2b0) == (x,y), frame
    assert ram(50409)[0xbe] == 4 and ram(50513)[0xc8] == 2
    assert ram(50566)[0xea:0xec] == bytes([10,0])
    print("Both street gates, cover, fall and tunnel exit matched the cartridge trace")



def climb_wall():
    # The second ascent after knockback needs a longer hold.
    # Tigerbyte stops the third leftward traverse at LCD X=50.
    for i,line in enumerate((cart.HERE/"cliff.txt").read_text().splitlines()):
        frames,_,*keys = line.split()
        duration = {12:102,32:4}.get(i,int(frames))
        yield " ".join([str(duration),"input",*keys])


# Measured with the reticle sweeps. These are deterministic controller
# checkpoints, independent of the per-attack checks below.
ROOM_HP = ([18,14,13],[18,13,12],[18,9,7],[18,12,19])


def room_health(s):
    # Easy Batman exits room 11 with 12 HP on both the pre-scroll
    # 3790b4e6 image and the separate shaft clock build.
    return [18,14,12] if not s[179] and not s[178] else ROOM_HP[s[179]]


def check_room_damage(before,after):
    """Bank 2A calls 7CFB once per attacking slot, even during a flash."""
    hp = before[182]
    if after[247] != before[247]:
        # 6928, 6A08, 6AE1 and 6B63 compare the incremented pose.
        for offset,pose in zip((254,263,272,281),(13,13,12,16)):
            if not before[offset+8] or before[offset+4] != 1:
                continue
            # The close punch at 6854 can interrupt slot four first.
            if offset == 281 and before[248] == 11 and after[248] == 12 and after[3] <= 96:
                continue
            if before[offset+3]+1 == pose:
                hp -= 1
    if (after[551] & ~before[551]) & 2:
        hp = 20
    assert after[182] == hp, (before[237],before[247],before[182],hp,after[182])


def clear_rooms(state,expected=None):
    """Use only the controller from the Level 3 hero screen onward."""
    robin = state()[178]
    lives = state()[232]  # Verified immediately after the second boss.
    yield "365 input"
    if robin:
        yield from ["5 input RIGHT","190 input"]
    yield from ["6 input A","126 input"]
    completed = []
    for i in range(26000):
        s = state()
        stage = s[237]
        assert stage == 9+len(completed) and s[232] == lives, (i,stage,s[232])
        actors = [s[k:k+9] for k in (254,263,272,281)]
        f = [a[3] for a in actors]
        counts = [a[8] for a in actors]
        if not sum(counts):
            completed.append(s[182])
            if stage in (9,10):
                yield "160 input"
                continue
            yield "300 input"
            if robin and stage == 11:
                yield from ["5 input RIGHT","190 input"]
            yield from ["6 input A","42 input","5 input UP","24 input","5 input A"]
            break
        # Break the right crate for health. On Nightmare also collect
        # the exposed refill before climbing the wall. Punch the close attacker
        # when visible and track the other three with the reticle.
        x=s[0]+s[3]+10
        y=s[1]+10
        tx,ty=x,y
        if stage==9 and i<310:tx,ty=289,143
        elif stage==11 and s[179]==3 and not (s[551]&2):tx,ty=289,107
        elif counts[3] and 9<=f[3]<20 and s[3]>96:tx=140
        elif counts[2] and 6<=f[2]<20:tx,ty=actors[2][0]+10,78
        elif counts[1] and (2<=f[1]<7 or f[1]>=11):tx,ty=actors[1][0]+14,70
        elif counts[0] and (1<=f[0]<7 or f[0]>=11):tx,ty=actors[0][0]+14,actors[0][1]+34
        buttons=[]
        if abs(tx-x)>3:buttons.append('LEFT' if x>tx else 'RIGHT')
        if abs(ty-y)>3:buttons.append('UP' if y>ty else 'DOWN')
        if i%2==0:
            if counts[3] and 9<=f[3]<20 and s[3]<=96:buttons.append('B')
            elif abs(tx-x)<6 and abs(ty-y)<6 and sum(counts[:3]):buttons.append('R')
        yield '1 input '+' '.join(buttons)
        check_room_damage(s,state())

    assert completed == (room_health(state()) if expected is None else expected), completed
    yield "137 input"
    yield from climb_wall()
    assert state()[182] == (completed[-1]-3-robin) and state()[232] == lives
    yield from ["165 input","5 input UP","24 input","5 input A","149 input" if robin else "150 input"]
    assert state()[237] == 13 and state()[232] == lives
    print("Room exit HP",completed,"and arrival at the final fight with",state()[182],"HP")



def kick_panel(state,index):
    # Register a single kick on the second ascent. The rectangle stays
    # at the launch point even as the character continues to rise.
    for left in range(10,0,-1):
        assert state()[555+index] == left
        yield from ["4 input A","22 input","4 input A"]
        for _ in range(40):
            s = state()
            if s[4] == 55 and s[1]+s[7] <= 62:
                break
            yield "1 input"
        else:
            raise AssertionError(("No second ascent",index,left,s[:9]))
        yield "4 input B"
        for _ in range(180):
            s = state()
            if s[236] == 2 or s[4] in (1,2,3,56):
                break
            yield "1 input"
        else:
            raise AssertionError(("No landing",index,left,s[:9]))
        assert s[555+index] == left-1,(index,left,s[:9],s[555:559])


def finish_panels(state,lower_right=True):
    if lower_right:
        yield from ["4 input B","9 input"]*32
    yield from ["548 input LEFT","30 input"]
    yield from ["4 input A","22 input","4 input A","136 input"]
    # Release early and use the coast to align with the upper panels.
    yield from ["4 input A","22 input","4 input A","144 input","25 input RIGHT","15 input"]
    yield from kick_panel(state,2)
    yield from ["5 input RIGHT","5 input A","150 input","11 input RIGHT","16 input"]
    yield from kick_panel(state,3)
    yield "200 input"


def robin_finale(state):
    health = room_health(state())[-1]-4
    lives = state()[232]
    if state()[179] >= 2:
        yield "30 input" if state()[179] == 2 else "9 input"
    yield from fight_final_boss(state,health,lives)
    yield from lower_panels(state)
    assert state()[236] == 2 and state()[232] == lives and not any(state()[555:560])
    assert state()[182] == health
    print("Robin cleared all four panels with",health,"health")


def lower_panels(state):
    for target,direction in [(218,"LEFT"),(366,"RIGHT")]:
        for _ in range(500):
            if state()[0]+state()[3] == target:
                break
            yield "1 input "+direction
        else:
            raise AssertionError(("Lower panel",target))
        yield "32 input"
        yield from ["4 input B","9 input"]*(24 if state()[179] == 3 else 30)
    assert state()[555:559] == (0,0,10,10)
    # Align the double jump with the platform edge after the lower panels.
    yield "1 input"
    yield from finish_panels(state,lower_right=False)


def fight_final_boss(state,health,lives):
    # Running leap past the first shot, then vertical jumps on each wind-up.
    for i in range(1500):
        s = state()
        assert (s[182],s[232]) == (health,lives)
        if s[236]:
            break
        jump = 7 if s[178] and not s[179] else 4
        if jump <= i < jump+5:
            keys = "RIGHT A"
        elif s[305] == 10 and s[1] >= 109:
            keys = "A"
        elif s[302]-s[0]-s[3] > 22:
            keys = "RIGHT"
        elif i%6 < 3 and s[4] not in range(4,10) and s[1] >= 109:
            keys = "B"
        else:
            keys = ""
        yield "1 input "+keys
    assert state()[236] == 1


def dodge_boss(state,health=None):
    lives = state()[232]
    yield from fight_final_boss(state,room_health(state())[-1]-3 if health is None else health,lives)
    if health is None:
        yield from lower_panels(state)
    else:
        yield from ["38 input LEFT","30 input"]+["4 input B","9 input"]*32+["218 input RIGHT","30 input"]
        yield from finish_panels(state)
    assert state()[236] == 2 and state()[232] == lives and not any(state()[555:560]),state()[555:560]
    print("Final boss without damage, all four panels destroyed")



def upper_reward(state,life):
    """Double jump to a middle-floor pickup after unlocking it."""
    if life:
        for _ in range(3000):
            s = state()
            assert s[237] == 7
            if s[0]+s[3] <= 2320:
                break
            yield "1 input LEFT"
    s = state()
    x = s[0]+s[3]
    nightmare = s[179] == 3
    takeoff = 3272 if nightmare else 3268
    assert x == (2320 if life else takeoff) and s[8] == 389
    if nightmare:
        assert not life and s[206] == s[234] == 0
        assert (s[182],s[232]) == (6 if s[178] else 5,1)
        assert s[205] == (74250 + 91*500 if s[178] else 72000 + 99*500)
    health,lives = s[182],s[232]
    assert lives > 0 and (life or health < 20), (health,lives)
    before = s[205]
    taken = s[208]
    reward_bits = (1<<8)|(1<<14) if life else 1<<13
    assert not taken & reward_bits, (taken,reward_bits)
    if nightmare:
        assert not taken
    yield from ["12 input","4 input A","22 input","4 input A"]
    for _ in range(180):
        s = state()
        x = s[0]+s[3]
        if s[208] != taken:
            break
        yield "1 input DOWN" if life or x >= 3282 else "1 input RIGHT"
    assert s[8] == 271 and s[4] == 23
    assert (s[182],s[232]) == ((health,lives+1) if life else (20,lives))
    assert s[208] == taken | reward_bits, (taken,s[208])
    assert s[205] == before + (50 if life else 0)
    print(("Easy","Normal","Hard","Nightmare")[s[179]],"reward at",x,"health",s[182],"lives",s[232],"score gain",s[205]-before)


def refill_plants(state):
    robin = state()[178]
    for slot in (164,173):
        if slot == 164:
            yield "2 input RIGHT" if robin else "5 input RIGHT"
        else:
            yield "1 input LEFT"
        for tick in range(4000):
            s = state()
            assert s[232] and s[237] == 7
            if not s[slot]:
                break
            x = s[0]+s[3]
            # On Nightmare follow the left head as each hit pushes it
            # back by 15 pixels. Stop within the 26-pixel punch range.
            target = (3938 if robin else 3940) if slot == 164 else s[165]+26
            if slot == 164 and (x < target or s[2]):
                key = "RIGHT"
            elif slot == 173 and (x > target or not s[2]):
                key = "LEFT"
            else:
                key = "B" if tick%4 == 1 else ""
            yield "1 input "+key
        else:
            raise AssertionError(("Plant still active",slot))
    assert (s[182],s[232]) == (18 if robin else 19,1)
    print("Both plants cleared on the last life",state()[182],"HP")
    # A double jump before the snake at X 2412 reaches the middle
    # floor from the right. Slot 14 and token 8 overlap at the railing.
    for _ in range(3000):
        s = state()
        if s[0]+s[3] <= 2550:
            break
        yield "1 input LEFT"
    assert s[232] and s[8] == 389 and not s[173]
    yield from ["12 input","4 input A","22 input","4 input A"]
    for _ in range(700):
        g = state()
        x = g[0]+g[3]
        if g[208] & 1<<14:
            break
        yield "1 input LEFT" if x > 2320 else "1 input DOWN"
    assert (x,g[8],g[232],g[182]) == (2318,271,2,17 if robin else 18)
    assert g[208] == s[208] | (1<<8) | (1<<14)
    print("Extra life after the plants",x,g[182],"HP")
    yield "2 input" if robin else "1 input"
    for tick in range(5500):
        s = state()
        if s[237] != 7:
            break
        key = "RIGHT"
        if 15 <= s[4] <= 22 and tick%18 == 1:
            key += " A"
        elif s[4] in (54,55,94,52) and tick%6 == 1:
            key += " B"
        yield "1 input "+key
    assert (s[237],s[232],s[182]) == (8,2,15 if robin else 18)


def fight_plants(state,life):
    normal = state()[179] == 1
    hard = state()[179] == 2
    if hard:
        yield "1 input RIGHT"
        left = 3890
    else:
        left = 3894 if normal else 3890
    right = 3942 if normal or hard else 3946
    # 24:6D72 moves the left mouth 15 pixels back on each hit.
    # Follow it instead of punching from the initial position.
    follow = hard or (normal and not state()[178])
    period = 4 if hard or follow else 5
    for j in range(6700):
        g = state()
        if g[237] != 7:
            break
        x = g[0]+g[3]
        if g[164] and (x<right or g[2]):
            key = "RIGHT"
        elif not g[164] and g[173] and (x>(g[165]+26 if follow else left) or not g[2]):
            key = "LEFT"
        elif not g[164] and not g[173]:
            if life:
                yield from upper_reward(state,True)
                return
            key = "RIGHT" if x<3910 else ""
        else:
            key = "B" if j%period==1 else ""
        yield "1 input "+key


def campaign_bosses(state,edge=False,life=False):
    difficulty = state()[179]
    normal, hard, nightmare = difficulty == 1, difficulty == 2, difficulty == 3
    if nightmare:
        yield from refill_plants(state)
    else:
        if hard and not state()[178]:
            yield "1 input"
        yield from fight_plants(state,life)
        if life:
            return
    assert state()[237] == 8 and state()[232] > 0
    if hard:
        assert (state()[182],state()[232]) == (11 if state()[178] else 17,1), (state()[182],state()[205])
    yield "165 input"
    for j in range(45):
        if state()[231]:
            break
        # During the first boss's collapse, run across the centre so
        # the second opponent enters on the left, outside grab range.
        if state()[159] in (22,23,24,26,27,28) and state()[0] < 132:
            yield "65 input RIGHT"
            continue
        yield from ["4 input B","9 input"]*4+["13 input RIGHT"]
    if edge:
        # Keep fighting in melee range to provoke a throw near the left wall.
        yield "12 input LEFT"
        positions = []
        for j in range(1600):
            g = state()
            x = g[0]+g[3]
            positions.append(x)
            d = g[165]-x
            key = "LEFT" if d< -28 else "RIGHT" if d>28 else "B" if j%5==1 else ""
            yield "1 input "+key
        assert min(positions) == 30 and max(positions) <= 225
        print("Boss throw bounds",min(positions),max(positions))
        return
    assert state()[231] and state()[190:192] == ((10,10) if nightmare else (0,10))
    yield from ["21 input LEFT","5 input L","40 input"]+["4 input R","7 input"]*56
    if hard or nightmare:
        # 26:7CE5 branches on underflow. Zero still needs one more hit.
        robin = state()[178]
        assert (state()[173],state()[191],state()[182]) == ((5,0,15 if robin else 18) if nightmare else (3,0,11 if robin else 17))
        yield from ["5 input" if nightmare and robin else "6 input","4 input LEFT A",
                    "25 input LEFT","4 input LEFT B"]
        for i in range(1400):
            s = state()
            assert s[232] in ((1,2) if nightmare else (1,))
            if not s[168]:
                break
            d = s[165]-s[0]-s[3]
            key = "LEFT" if d < -26 else "RIGHT" if d > 26 else "B" if i%4 == 1 else ""
            if hard and not robin:
                if i >= 40 and 15 <= s[4] <= 22 and abs(d) > 23 and i%6 == 1:
                    key += " A"
                if s[4] in (54,55,94,52) and i%6 == 1:
                    key = "B"
            yield "1 input "+key
        else:
            raise AssertionError("Second boss still active")
        yield "160 input"
    assert state()[173] == 0 and state()[191] == (0 if difficulty else 1)
    # The plant fight determines the health carried into the boss room.
    if nightmare:
        expected = (20,1)
    elif hard:
        expected = (4 if state()[178] else 3,1)
    elif normal:
        expected = (13 if state()[178] else 19,1)
    else:
        expected = (6 if state()[178] else 11,2)
    assert (state()[182],state()[232]) == expected, (state()[182],state()[232])
    print("Both plants and bosses defeated, remaining lives",state()[232])
    yield from clear_rooms(state)
    if state()[178]:
        yield from robin_finale(state)
    else:
        yield from dodge_boss(state)
    yield "1850 input"


def open_vault(state,lift=False,campaign=False,edge=False,roof=False):
    # Ice changes the approach. Split the lock strikes into two combos
    # and keep the Level 2 actor and spawn phases of the reference runs.
    robin = state()[178]
    strikes, rest, hero_wait, item_wait = (
        (2,114,71,37) if robin else
        (2,63,54,37) if campaign or edge else (4,189,65,19))
    if state()[179] == 2:
        # Wait for the first vault guard before the approach.
        yield "60 input" if robin else "12 input"
        if robin:
            rest = 30
    nightmare = state()[179] == 3
    if nightmare:
        # The vault restarts directly at 20:4959. Take the loss here so
        # the only credit restores health before the 30 arrivals.
        for _ in range(4000):
            if not state()[232]:
                break
            yield "1 input"
        assert not state()[232]
        # Resume on the same actor-clock phase after the changed Stage 1 fights.
        yield from ["665 input" if robin else "1041 input","6 input A","179 input"]
        s = state()
        assert (s[237],s[232],s[182],s[178],s[205]) == (4,1,20,robin,0)
        yield "1 input RIGHT"
        strikes = 6
    if nightmare:
        periods = (
            (
                6,4,3,4,7,5,4,3,5,3,6,4,5,6,7,7,
                4,5,3,6,7,6,5,7,7,3,4,6,7,5,7,3,
                3,5,
            ),
            (
                6,4,3,7,4,5,4,3,3,5,6,6,6,6,7,3,
                4,5,4,7,3,7,5,6,6,3,4,4,7,5,7,3,
                3,4,6,
            ),
        )[state()[178]]
    for frame in range(150*len(periods)+1 if nightmare else 5400):
        s = state()
        assert s[237] == 4
        if s[229] >= strikes and (not nightmare or not s[236]):
            break
        if nightmare:
            block,j = divmod(frame,150)
            if j == 0:
                yield "1 input"
                continue
            j -= 1
            period = periods[block]
        else:
            period,j = 5,frame
        x = s[0]+s[3]
        enemies = [s[i]-x for i in (12,21,84,93) if s[i+3] and s[i+1] >= 85]
        d = min(enemies,key=abs,default=200)
        key = "RIGHT" if x < 112 else "LEFT" if x > 118 else ""
        if s[235] and 108 <= x <= 115:
            key = "RIGHT" if s[2] else ("B" if j%period == 1 else "")
        elif abs(d) < 43:
            if (d < 0) != s[2]:
                key = "LEFT" if d < 0 else "RIGHT"
            else:
                key = "B" if j%period == 1 else ""
        elif s[235]:
            key = "RIGHT" if x < 108 else "LEFT"
        elif abs(d) < 130:
            key = "LEFT" if d < 0 else "RIGHT"
        yield "1 input "+key
    else:
        raise AssertionError("Vault did not open")
    if nightmare:
        assert state()[231] == 30
    else:
        yield f"{rest} input"
    for j in range(700 if campaign else 150):
        if state()[229] == 6 and not state()[236]:
            break
        yield "1 input B" if j%5 == 1 else "1 input"
    else:
        raise AssertionError("Vault lock did not clear")
    yield "447 input" if lift else "483 input"
    if campaign and state()[178]:
        yield from ["5 input RIGHT","190 input"]
    if campaign:
        yield f"{hero_wait} input"
    elif edge or lift:
        yield f"{hero_wait+13} input"
    yield from ["5 input A","40 input"]
    if roof:
        # Confirm with no selection to keep the hook in slot two.
        yield from ["5 input UP","24 input"]
    elif campaign:
        # Choose slots 1 and 4 for separate ammunition reserves.
        yield from ["2 input A","2 input"]+["2 input UP","2 input"]*3
        yield from ["2 input A","2 input","2 input DOWN","2 input","2 input DOWN","3 input"]
    elif edge or lift:
        # Explicitly select batarangs. The empty slot takes the hook.
        yield from ["2 input A","2 input","5 input UP","7 input"]
    else:
        yield from ["5 input UP","24 input"]
    if campaign or edge or lift:
        if campaign and state()[179] == 1 and robin:
            item_wait += 4
        yield f"{item_wait} input"
    yield from ["5 input A","250 input"]



def lift_input(s,i,stops,period=5):
    assert s[237] == 6 and s[232] > 0
    for k in (12,21,84,93):
        if s[k+3] and 41 <= s[k+1] < 104:
            assert s[k+3] == 15, (i,k,s[k:k+9])
    if s[236]:
        stops.add((s[206],s[229]))
    x = s[0]
    enemies = [s[k]-x for k in (12,21,84,93,102) if s[k+3] and s[k+1] > 70]
    d = min(enemies,key=abs,default=200)
    key = "RIGHT" if x < 96 else "LEFT" if x > 104 else ""
    if abs(d) < 43:
        if (d < 0) != s[2]:
            key = "LEFT" if d < 0 else "RIGHT"
        else:
            key = "B" if i%period == 1 else ""
    elif abs(d) < 130:
        key = "LEFT" if d < 0 else "RIGHT"
    return "1 input "+key


def lift_sequence(state):
    # Each entry controls 150 refreshes. Positive values set the time
    # between punches, zero selects crouching punches every four frames,
    # and negative values give the interval between running jump kicks.
    hard = state()[179] == 2
    if hard:
        periods = (4,-12,4,-15,4,4,4,4,-12,0,-12,4,4,4,4,4,-9,-9,4,-18,4,-18,4,4,4,-12,4,4,4,4,4,4,4,4,-12,-15,-15,-15,-12,-15,-12,-15,-12,4)
    else:
        periods = (
            (
                -9,-12,-18,0,-12,-9,-12,-12,-12,-18,-15,-15,-18,5,-15,-9,
                5,-12,4,-12,-18,5,-9,-18,5,-18,4,0,-18,4,0,-9,
                0,4,5,4,5,5,4,-15,-18,4,-18,-15,-9,5,-15,0,
                -15,5,4,5,
            ),
            (
                -12,-9,-18,0,-9,-12,-15,5,-12,-18,0,-15,-18,5,-15,-18,
                5,-12,-18,5,-18,-18,-9,5,5,4,-18,5,-18,-15,5,-12,
                -12,0,-12,-9,-12,-12,5,4,-12,-18,-9,4,
            ),
        )[state()[178]]
    stops = set()
    for period in periods:
        yield "1 input"
        for i in range(149):
            s = state()
            if s[237] != 6:
                break
            key = lift_input(s,i,stops,max(period,4))
            if period == 0:
                key = key.replace(" B"," DOWN B")
            elif period < 0:
                key = "1 input RIGHT" if s[0] < 90 else "1 input LEFT"
                if i%(-period) == 1:
                    key += " A"
                elif i%(-period) == 3:
                    key += " B"
            yield key
    s = state()
    print("Upper street",s[237],s[232],s[182],s[206],s[234],sorted(stops))
    assert stops == {(y,n) for y in (964,484) for n in range(4)}
    assert s[237] == 7 and s[206] == s[234] == (35 if hard else 40)
    assert (s[182],s[232]) == ((16,1) if hard else (6 if s[178] else 5,1))
    if not hard:
        assert s[205] == (53250 if s[178] else 51000) + 42*500
    yield "100 input"


def jump_guard(s,x,key):
    if s[175] and s[177] == 2 and x >= 120:
        if 48 <= s[174]-x <= 75 and 15 <= s[4] <= 22:
            return "RIGHT A"
        if s[4] in (54,55) and 0 <= s[174]-x <= 40:
            return "RIGHT B"
    return key


def street_roof(state):
    """Normal Robin, hook up the building at X 588 and fight on floor 73."""
    for line in campaign_lift(state,27):
        s = state()
        if s[0]+s[3] >= 588:
            break
        yield line
    assert (s[237],s[0]+s[3],s[181]) == (5,588,6)
    yield from ["12 input","6 input L","15 input","30 input R"]
    for i in range(650):
        s = state()
        assert s[7] >= 0, (i,s[7])
        if i == 468:
            assert (s[7],s[8],s[4]) == (1,153,30)
        if 480 <= i <= 648:
            assert s[7] == 0 and s[42] and s[60], (i,s[7],s[42],s[60])
        if i in (528,540,576,588):
            hp = {528:19,540:18,576:18,588:17}[i]
            assert s[182] == hp, (i,s[182])
            if i >= 540:
                assert s[8] == 73
        key = " R" if i<450 and i%24==4 else " B" if i>=555 and i%22==0 else ""
        yield "1 input"+key


def campaign_lift(state,reach,edge=False):
    difficulty = state()[179]
    normal, hard = difficulty == 1, difficulty == 2
    nightmare = difficulty == 3
    if difficulty <= 1 and state()[178] and not edge:
        yield "2 input"
    back = False
    if nightmare:
        robin = state()[178]
        tactics = (
            (
                -18,-6,-12,-6,-24,-18,-18,-6,-14,-18,24,-6,-18,-24,24,27,
                -18,27,-24,-6,-6,-6,-18,-24,-18,27,-14,-12,-14,24,27,-14,
                -12,-24,-6,-12,-6,-6,-18,27,-18,-12,-14,27,-14,27,-18,-6,
                24,27,-18,24,-14,-12,-24,-12,-6,-6,-18,-18,-24,-24,-24,24,
                -14,24,-6,-6,24,-18,-18,24,-12,-18,24,-24,27,-6,27,24,
                24,-24,-12,27,-14,-14,-6,-12,27,-6,24,-24,-6,-14,27,-6,
                -24,-24,27,-12,24,-6,-24,-24,-18,-12,-24,27,-6,-6,-24,-6,
                -14,24,24,-6,27,-12,27,-12,24,24,-12,-14,-24,-6,-14,24,
                -18,-14,-14,-6,-18,
            ),
            (
                -12,-6,27,24,-12,-12,-12,27,-24,-18,-14,27,-18,-24,27,-12,
                -24,-14,-6,-6,27,-6,-6,24,-12,-24,27,-6,24,27,24,-6,
                -24,24,24,-14,-6,-24,-12,-6,-18,24,-6,-6,-6,-12,-12,27,
                24,-18,24,-12,-18,-24,27,24,-12,-18,27,-12,-24,27,-18,24,
                -12,24,-24,-24,-24,-18,-6,-6,-14,-6,-14,27,-24,-12,-24,-12,
                24,-6,-6,24,-14,-24,-12,-24,-6,-14,-12,-12,27,-24,27,-14,
                -6,-12,-12,-24,-24,-24,-6,-24,-12,-6,-18,-24,27,-6,-12,-12,
                27,-12,24,-18,24,-6,-14,24,-12,24,-24,-12,-12,-18,-12,-14,
                24,-18,24,-6,-18,-6,
            ),
        )[state()[178]]
        for tactic in tactics:
            back = yield from street_block(state,back,tactic,False)
        g = state()
        expected = (6,1,8,1439,53250) if robin else (6,1,7,1439,51000)
        assert (g[237],g[232],g[182],g[206],g[205]) == expected
        assert g[190:192] == (10,10)
        yield "100 input"
        yield from lift_sequence(state)
        return
    if hard:
        yield "6 input" if state()[178] else "1 input RIGHT"
    for i in range(15000):
        g = state()
        if g[237] != 5 or not g[232]:
            break
        x = g[0]+g[3]
        enemies = [a-x for a,f in ((g[174],g[175]),(g[214],g[217])) if f]
        enemies.extend(g[k]-x for k in range(12,156,9) if g[k+3] and abs(g[k+1]-g[1])<35)
        d = min(enemies,key=abs,default=200)
        key = "RIGHT"
        if hard:
            if (x >= 620 and g[206]) or (x >= 1340 and g[234]):
                back = True
            if x < 390 or (not g[206] and x < 1000) or not g[234]:
                back = False
            if back:
                key = "LEFT"
        if abs(d)<reach:
            if (d<0)!=g[2]:
                key = "LEFT" if d<0 else "RIGHT"
            else:
                key = "B" if i%4==1 else ""
        if x>200 and 0<d<85 and g[190] and not g[203] and i%14==1 and not g[2]:
            key = "R"
        if (normal and not g[178]) or hard:
            key = jump_guard(g,x,key)
        # After the tenth throw, draw both groups away from the closed
        # gates and use running kicks on the return passes.
        if hard and not g[190]:
            key = "LEFT" if back else "RIGHT"
            if 15 <= g[4] <= 22 and i%(6 if g[178] else 8) == 1:
                key += " A"
            elif g[4] in (54,55,94,52) and i%6 == (0 if g[178] else 3):
                key += " B"
        yield "1 input "+key
    if hard:
        assert (g[237],g[232],g[182],g[206],g[190]) == ((6,3,0,1439,0) if g[178] else (6,2,18,1439,0))
    if hard and not g[178]:
        assert g[205] == 45000
        yield "100 input"
        yield from lift_sequence(state)
        assert state()[205] == 45000 + 37*500
        return
    stops = set()
    resumed = False
    if hard:
        assert g[205] == 47750
    lost_at = []
    lives = state()[232]
    for i in range(16000):
        s = state()
        if hard and s[232] != lives:
            lost_at.append((s[206],s[232],s[182]))
            lives = s[232]
        if normal and not s[232]:
            # Check which stops have been cleared before Continue.
            robin = s[178]
            assert not resumed and (s[237],s[206]) == (6,964 if robin else 1179)
            assert stops == ({(964,0)} if robin else set())
            yield from ["490 input","6 input A","179 input"]
            s = state()
            assert (s[237],s[232],s[206],s[229],s[178]) == (6,3,1434,0,robin)
            resumed = True
            stops.clear()
        if s[237] == 7:
            break
        phase = 1 if edge else -1 if s[178] else 0
        # On Normal, let Robin lose the first stop to exercise the
        # original Continue screen and the full four-frame comparison.
        key = lift_input(s,i+phase,stops,8 if normal and not s[178] else 5)
        yield "1 input" if normal and s[178] and not resumed and s[206] <= 964 else key
    assert resumed == normal
    assert stops == {(y,n) for y in (964,484) for n in range(4)}
    assert state()[237] == 7 and state()[206] == state()[234] == 25+5*difficulty
    if hard:
        # 24:7E03 gives Hard one credit, spent in the vault.
        assert lost_at == [(1394,2,20),(9,1,20)] and state()[205] == 47750 + 42*500
        expected = (20,1)
    elif normal:
        expected = (0 if state()[178] else 1,3)
    else:
        expected = (1 if state()[178] else 5,3)
    assert (state()[182],state()[232]) == expected, (state()[182],state()[232])
    print("Upper street after both elevator stops",state()[182],"HP",state()[232],"lives")



def street_block(state,back,tactic,upper):
    """Release for one frame, then punch within range or jump at a fixed interval."""
    turn,limit,first,second = (1550,3000,1010,2690) if upper else (620,1340,390,1000)
    yield "1 input"
    for i in range(99):
        g = state()
        x = g[0]+g[3]
        if g[237] != (7 if upper else 5) or (upper and x >= 3268 and not g[234]):
            return back
        assert g[232]
        if (x >= turn and g[206]) or (x >= limit and g[234]):
            back = True
        if x < first or (not g[206] and x < second) or not g[234]:
            back = False
        key = "LEFT" if back else "RIGHT"
        if upper and not g[206]:
            if 1720 <= x <= 1770 and 15 <= g[4] <= 22 and not g[2]:
                key = "RIGHT A"
            if 1772 <= x <= 1830 and g[4] in (1,15,16,17):
                key = "LEFT"
        if tactic > 0:
            enemies = [a-x for a,f in ((g[174],g[175]),(g[214],g[217])) if f]
            enemies.extend(g[k]-x for k in range(12,147,9) if g[k+3] and abs(g[k+1]-g[1]-g[7]) < 35)
            d = min(enemies,key=abs,default=200)
            if abs(d) < tactic:
                if (d < 0) != g[2]:
                    key = "LEFT" if d < 0 else "RIGHT"
                else:
                    key = "B" if i%4 == 1 else ""
        elif 15 <= g[4] <= 22 and i%(-tactic) == 1:
            key += " A"
        elif g[4] in (54,55,94,52) and i%6 == 1:
            key += " B"
        yield "1 input "+key
    return back


def upper_refill(state):
    """Clear the guards before collecting the health refill on the middle floor."""
    # Each block starts with a release and lasts up to 100 refreshes.
    # Positive entries set the reach for a punch, negative entries the
    # number of refreshes between jump attempts when passing enemies.
    assert state()[179] == 3
    tactics = (
        (
            24,-6,27,24,-12,-12,-12,27,-24,-18,-14,27,-18,-24,27,-12,
            -24,-14,27,-24,-14,-18,-14,24,-12,-24,-14,-6,-6,-24,-12,24,
            24,-6,24,-12,-6,-6,-12,-14,27,-18,27,-18,-6,-18,-24,-12,
            24,-12,-12,-14,-12,-24,-6,-18,24,24,24,-24,-24,-24,-18,24,
            -6,-14,-6,24,27,-24,-12,-24,-12,24,-6,-6,-24,-6,-24,-12,
            -24,27,-14,-18,27,27,27,-12,24,-24,-24,-6,-14,-14,-18,-14,
            -12,-24,-24,-12,-14,24,-12,-12,-6,-24,-24,24,-14,-12,-14,27,
            -14,-18,27,-12,-24,-6,24,-6,-24,-12,-6,-18,-24,24,-12,24,
            -14,-14,27,-18,-6,24,-12,-12,27,-12,-12,-14,27,-24,-14,24,
            24,-18,-6,-12,-12,-24,-24,-14,-24,-14,-6,-6,-6,-14,-6,-14,
            -12,-14,-6,-6,-18,24,24,24,-24,-6,-6,-12,24,-14,-24,-6,
            -12,-24,-24,-14,-24,-24,-12,-24,27,-14,-24,-24,-12,24,27,24,
            -24,-6,-18,-14,-18,-6,-6,-14,24,-6,-6,-12,-18,-6,-14,24,
            -18,24,-6,-18,-6,27,-18,-12,-12,-6,-12,-6,27,-6,-24,-14,
            27,-12,-6,24,27,-24,-6,-12,
        ),
        (
            24,-6,27,24,-12,-12,-12,27,-24,-18,-14,27,-18,-24,-24,-12,
            -24,-14,27,-24,-14,-18,-14,-6,-12,-24,24,-6,-12,27,24,-24,
            -12,24,-6,-24,-12,24,24,-6,24,-12,-6,-14,-12,-12,-6,-6,
            -12,-12,27,24,27,-18,-12,-18,-6,27,-18,-24,-12,-14,-12,-24,
            27,-18,24,-12,24,-24,-24,-24,-18,24,-6,-6,-6,24,-12,-24,
            24,-6,-6,-24,-6,-24,-12,-24,-18,-14,-18,27,27,27,-12,24,
            -24,-24,-6,27,-14,27,-14,-12,-6,-24,27,27,24,-12,24,27,
            27,-24,-14,-14,-24,24,-14,-14,-6,-12,-18,-24,24,-6,-6,-24,
            -18,-6,-18,-24,-12,-6,-14,-12,-12,27,-14,-24,27,-18,27,-14,
            -12,27,-18,-12,-12,-14,27,-24,-14,24,24,-18,-6,-6,-12,-12,
            -24,-14,-24,-18,27,-6,-6,-18,24,-6,-18,-12,-24,24,-6,-14,
            -12,-12,-6,-6,-18,-14,-24,-14,-24,-6,-6,-12,24,-14,-24,-24,
            -12,-24,-24,
        ),
    )[state()[178]]
    back = False
    for tactic in tactics:
        back = yield from street_block(state,back,tactic,True)
    assert state()[206] == state()[234] == 0
    yield from upper_reward(state,False)


def upper_street(state,reach,refill=False):
    back = False
    run_up = False
    nightmare = state()[179] == 3
    first_turn, first_return = (1560,1050) if nightmare and state()[178] else (1830,1560)
    second_turn, second_return = ((3000 if state()[178] else 3030),2690) if nightmare else (3718,3440)
    for i in range(28000 if nightmare else 18000):
        g = state()
        x = g[0]+g[3]
        if refill and x >= 3268:
            yield from upper_reward(state,False)
            return
        if x >= 3910:
            break
        enemies = [a-x for a,f in ((g[174],g[175]),(g[214],g[217])) if f]
        enemies.extend(g[k]-x for k in range(12,147,9) if g[k+3] and abs(g[k+1]-g[1]-g[7])<35)
        d = min(enemies,key=abs,default=200)
        # Walk back into the spawn windows if the last opponents are behind us.
        if x>=first_turn and g[206] or x>=second_turn and g[234]:
            back = True
        if x<=first_return or not g[206] and x<=second_return or not g[234]:
            back = False
        chase = (x>=1800 and g[206] or x>=3750 and g[234]) and d<0
        key = "LEFT" if back or chase else "RIGHT"
        # Run up to the low obstacle at 1830. A standing jump cannot cross it.
        # On Hard the last guard can fall beyond the takeoff window.
        if refill and g[179] == 2 and x == 1830 and not g[206] and 15 <= g[4] <= 22:
            run_up = True
        if x <= 1700:
            run_up = False
        if run_up:
            yield "1 input LEFT"
            continue
        if 1760<=x<=1770 and not g[206] and 15 <= g[4] <= 22 and i%5==1:
            key = "RIGHT A"
        if abs(d)<reach:
            if (d<0)!=g[2]:
                key = "LEFT" if d<0 else "RIGHT"
            else:
                key = "B" if i%4==1 else ""
        yield "1 input "+key
    assert x == 3910 and g[206] == g[234] == 0
    assert g[164] == g[173] == (7,9,12,14)[g[179]]
    print("Both upper street quotas cleared, plants at full health")


STAIR_JUMP = [(358,299,94,389),(364,307,94,389),(370,315,94,389),
              (376,323,94,389),(376,324,1,365),(378,322,15,363)]


def stair_reference(dest):
    steps = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
    cart.replay(steps+["18 input RIGHT","6 step RIGHT C"]+["3 step RIGHT"]*12,
                dest,stair_jump=True)
    for n,(x,y,pose,floor) in enumerate(STAIR_JUMP):
        ram = (dest/f"{2488+3*n:06}-step.ram").read_bytes()
        assert (ram[0xc8],ram[0xcc],*unpack_from(">2H",ram,0x2b0)) == (3,pose,x,y)
        assert unpack_from(">H",ram,0x2ba)[0] == (y+40 if pose == 94 else floor)


def jump_gallery(state):
    """Use running jumps to pass the tank and return to the lower switch."""
    robin = state()[178]
    difficulty = state()[179]
    nightmare = difficulty == 3
    stairs = []
    rate = 4 if nightmare and not robin else 6 if robin else 14
    # Start Robin's run between patrol steps. Preserve the landing
    # and health checkpoints with the shorter running kick.
    kick = 1
    if nightmare:
        if robin:
            yield "1 input"
        kick = 4 if robin else 3
    elif robin:
        yield f"{(1,2,12)[difficulty]} input"
        kick = (2,4,1)[difficulty]
    yield "1 input RIGHT"
    for i in range(3500):
        s = state()
        x = s[0]+s[3]
        assert s[232] == (3,3 if robin else 2,1,1)[difficulty]
        if not difficulty and not robin and 358 <= x <= 378:
            sample = (x,s[1]+s[7],s[4],s[8])
            if not stairs or stairs[-1] != sample:
                stairs.append(sample)
        if x >= (1400 if nightmare else 1550) and s[8] == 389:
            break
        key = "RIGHT"
        if s[190] and s[175] and 26 < s[174]-x < 90 and not s[203] and i%8 == 1:
            key = "RIGHT R"
        # Use the same takeoff point as the Tigerbyte staircase sample.
        elif 15 <= s[4] <= 22 and (x == 316 if not difficulty and not robin and 298 <= x <= 320 else i%rate == 1):
            key = "RIGHT A"
        elif s[4] in (54,55,94,52) and s[175] and 0 < s[174]-x <= 50 and i%6 == kick:
            key = "RIGHT B"
        yield "1 input "+key
    else:
        raise AssertionError("Failed to descend to the lower gallery")
    if nightmare:
        assert (x,s[182]) == ((1556,10) if robin else (1554,6))
    elif difficulty == 1:
        assert (x,s[182]) == ((1558,12) if robin else (1556,10))
    elif difficulty == 2:
        assert (x,s[182]) == (1558,18 if robin else 7)
    else:
        assert (x,s[182]) == ((1556,17) if robin else (1558,18))
        if not robin:
            # Tigerbyte 21:6947. The landing cancels the last six pixels of travel.
            assert stairs == STAIR_JUMP, stairs


def campaign_gallery(state,edge=False,normal=False,roof=False):
    hard = state()[179] == 2
    nightmare = state()[179] == 3
    yield from jump_gallery(state)
    for j in range(5000):
        s = state()
        x = s[0]+s[3]
        if s[236]:
            break
        # A stride can cross the old two-pixel window without stopping.
        punch = j%3 == (1-s[178] if hard else 1)
        key = "LEFT" if x>704 else "RIGHT" if x<698 else "LEFT" if not s[2] else "B" if punch else ""
        if s[178] and 15 <= s[4] <= 22 and ((normal and 1496 < x <= 1500) or
                                              (nightmare and 856 < x <= 860)):
            key = "LEFT A"
        yield "1 input "+key
    assert state()[231] == 10 and state()[236] == 1
    if nightmare or normal or hard:
        robin = state()[178]
        if nightmare:
            assert (state()[182],state()[232]) == (8 if robin else 5,1)
        elif normal:
            assert (state()[182],state()[232]) == ((11,3) if robin else (8,2))
        else:
            assert (state()[182],state()[232]) == (17 if robin else 6,1)
        # Turn before leaving the lower-floor spawn interval (26:762F).
        # Leave time for the next stride before kicking past the guards.
        # A kick at zero travel now stays over the same spot.
        if nightmare:
            period = 4
        elif hard:
            period = 4 if robin else 6
        else:
            period = 7 if robin else 6
        lives = state()[232]
        back = False
        yield "1 input RIGHT"
        for k in range(16000):
            s = state()
            x = s[0]+s[3]
            if s[237] != 3:
                break
            assert 0 < s[232] <= lives
            if x >= 2700 and s[234]:
                back = True
            if x < 2190 or not s[234]:
                back = False
            key = "LEFT" if back else "RIGHT"
            if 15 <= s[4] <= 22 and k%period == 1:
                key += " A"
            elif s[4] in (54,55,94,52) and k%6 == (3 if nightmare and not robin else 1):
                key += " B"
            yield "1 input "+key
        if normal or hard:
            assert s[237] == 4 and s[234] == 0
            if normal:
                assert (s[232],s[182]) == ((3,7) if robin else (2,4))
            else:
                assert (s[232],s[182]) == (1,12 if robin else 3)
                for _ in range(5000):
                    if not state()[232]:
                        break
                    yield "1 input RIGHT"
                assert not state()[232]
                if robin:
                    assert (state()[237],state()[0]+state()[3],state()[205]) == (4,168,100500)
                yield from ["490 input","6 input A","179 input"]
                assert (state()[237],state()[232],state()[182],state()[205]) == (4,3,20,0)
            yield from open_vault(state,campaign=True,roof=roof)
            assert state()[237] == 5
            return
        assert (s[237],s[232],s[182],s[234]) == (4,1,5 if robin else 3,0)
        print("Nightmare vault",s[182],"HP")
        yield from open_vault(state,campaign=True)
        s = state()
        assert (s[237],s[178],s[179],s[232]) == (5,robin,3,1)
        assert s[206] == s[234] == 28 and s[181] == 18
        assert s[182] == (11 if robin else 10) and s[205] == (30 if robin else 29)*500
        print("Nightmare Level 2",s[182],"HP")
        return
    yield "8 input" if state()[178] else "2 input"
    # Finish a standing punch before crouching. Pressing Down and B
    # together on a running step now enters the low attack path.
    for line in ["14 input RIGHT" if state()[178] else "15 input RIGHT","4 input B","11 input DOWN"]*400:
        if state()[237] != 3 or not state()[232]:
            break
        yield line
    yield "230 input"
    assert state()[237] == 4
    if state()[178]:
        yield "18 input"
    yield from open_vault(state,campaign=not edge,edge=edge)
    assert state()[237] == 5 and state()[232] == 3
    print("Unmodified Easy Level 1 cleared, Level 2 health",state()[182],"lives",state()[232])


def robin_double_hit(folders=()):
    """Compare the two independent 26:6C85 calls with the campaign probe."""
    from check_codes import menu_tape, route as inventory_route
    from check_guards import mgba
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        tape = list(inventory_route(True,False,True,guards=True))
        tape = tape[:tape.index("1 guard B")+56]
        for layout,x,y,quota in (("front",72,92,16),("split",96,68,31),("third",92,82,31)):
            frames = out/layout
            pose,delay,points = (12,7,1000) if layout=="third" else (15,10,1250)
            cart.replay(tape,frames,double_hit=layout)
            reference = {}
            for frame,timer in ((2865,3),(2868,2),(2871,1),(2874,0)):
                ram = next(frames.glob(f"{frame:06}-*.ram")).read_bytes()
                front = unpack_from(">BHHB",ram,0x2801)
                fixed = unpack_from(">BHHB",ram,0x2810)
                if timer:
                    assert front == (pose,x,358,timer) and fixed == (11,y,358,timer)
                    assert ram[0xea] == quota and ram[0x2c4:0x2c8] == bytes(4)
                else:
                    assert front == (pose+1,x+20,358,delay) and fixed == (12,y+20,358,7)
                    bcd = bytes.fromhex(f"{points:08d}")[::-1]
                    assert ram[0xea] == quota-2 and ram[0x2c4:0x2c8] == bcd
                score = int(ram[0x2c4:0x2c8][::-1].hex())
                reference[frame-1668] = ((front[0],front[1],front[3]),fixed,ram[0xea],score)
            print("Cartridge double hit at",x,y,"two defeats for",points,"points")
            for folder in folders:
                actual = {}
                def observe(n,memory):
                    if n < 1195:
                        return
                    base = memory[0x03000000]
                    if n == 1195:
                        marker = pack("<5i",70,121,0,0,58)
                        raw = ctypes.string_at(base,0x7e00)
                        assert raw.count(marker) == 1
                        observe.offset = raw.index(marker)
                    s = (ctypes.c_int*238).from_address(base+observe.offset)
                    if n == 1195:
                        # Last pose before release. Align the same two actors
                        # as double_hit_diagnostic. Slot 10 is the heavy patrol
                        # seen on the unmodified Nightmare route at X 428.
                        assert (s[4],s[7],s[178],s[203],s[205]) == (58,239,1,0,0)
                        s[174:178] = [x,9,3,3] if layout=="third" else [x,13,7,2]
                        s[195],s[206] = s[177],quota
                        s[102:107] = [y,358-s[7],-1,1,4]
                        s[110] = 2
                    if n in reference:
                        assert s[237] == 0  # guard_height is fixed on the first street
                        actual[n] = ((s[175],s[174],s[176]),
                                     (s[105],s[102],s[103]+s[7],s[106]),s[206],s[205])
                mgba.run((folder/"batman-robin.gba").read_bytes(),list(menu_tape(tape)),probe=observe)
                assert actual == reference, (folder,layout,actual,reference)
                print(folder.name,layout,"both reactions, timers, quota and score matched")
    finally:
        if out.exists():
            rmtree(out)


def robin_lift_reference(dest):
    """Normal Robin, natural loss on the street, redirect Continue to the lift."""
    steps = [" ".join([n,"input",*keys]) for n,_,*keys in
             (line.split() for line in (cart.HERE/"jump.txt").read_text().splitlines()[:17])]
    steps[2:2] = ["5 input RIGHT","190 input"]
    steps += ["4900 input RIGHT","550 input","6 input A","156 input"]+["1 view"]*4
    cart.replay(steps,dest,loss_section=6,loss_ammo=0)
    frames = []
    for n in range(8251,8255):
        ram = (dest/f"{n:06}-view.ram").read_bytes()
        assert (ram[0xbf],ram[0xc8],ram[0xcc],ram[0x2cb]) == (0x21,6,53,2)
        assert tuple(ram[0x2c0:0x2c2]) == (20,3) and ram[0x208] == 0x80
        assert unpack_from(">2H",ram,0x2b0) == (70,1539)
        with Image.open(dest/f"{n:06}-view.png") as lcd:
            frames.append(lcd.tobytes())
    return frames


def defeat_awards(before,after):
    """Score only a completed lethal stagger, including simultaneous defeats."""
    # 04A064, indexed by actor type and direction. F801, F809 and
    # F8CD have independent timers, even when two expire together.
    stagger = ((),(11,16),(15,18),(12,16))
    for kind,x,pose,timer,hp in [(before[177],174,175,176,195),
                                (before[223],214,217,218,222),
                                *((3 if j<8 else 1,i,i+3,i+4,i+8)
                                  for j,i in enumerate(range(12,147,9)))]:
        if before[pose] not in stagger[kind] or before[timer]!=1 or before[hp]:
            continue
        # 24:6F9B can exchange the moving slots before the timer expires.
        slots = ((174,175,177),(214,217,223)) if x in (174,214) else ((x,pose,None),)
        for dest,frame,actor in slots:
            if (actor is None or after[actor]==kind) and after[frame]==before[pose]+1 and abs(before[x]-after[dest])==20:
                yield kind,pose,750 if kind==2 else 500
                break


# On Nightmare a kick above a sprint no longer stops the approaching
# guard. Release the pad or jump past him before reaching the closed gate.
# Each entry is (start refresh, length, buttons) from first street input.
NIGHTMARE_STREET = (
    ((8080,7,""), (19240,14,"RIGHT"), (20320,8,"RIGHT A"),
     (21040,14,"RIGHT"), (21760,8,"RIGHT A"), (22120,8,"RIGHT A"),
     (24640,8,"RIGHT A")),
    ((3140,14,"RIGHT"), (3500,8,"RIGHT A"), (4580,8,"RIGHT A"),
     (6740,12,"LEFT"), (12140,8,"RIGHT A"), (13580,8,"RIGHT A"),
     (18620,24,""), (18980,7,""), (24380,14,"RIGHT"), (27620,12,"LEFT"),
     (27980,8,"RIGHT A"), (29060,7,""), (29420,18,""), (33380,12,"LEFT")),
)


def street_clear(image, campaign=False, reference=None, colors=None, edge=False, robin=False, reward=None, normal=False, inventory=False, lift_reference=None, hard=False, nightmare=False, roof=False):
    """Use only controller input on the unchanged GBA image from cold boot."""
    from check_guards import mgba
    from check_palette_frames import batman_tape

    campaign = campaign or edge or bool(reward) or normal or hard or nightmare
    offset = state = None
    observed = []
    awards = [[0,0,0] for _ in range(3)]
    losses = [0,0,0]
    songs, wipes = [], []
    throws = []

    last_bank = None
    def observe(frame, memory):
        nonlocal offset, state, last_bank
        first = (1174 if robin else 978) if inventory else ((790 if normal else 951 if nightmare else 926)+195*robin)
        if frame < first:
            return
        ram = memory[0x03000000]
        if offset is None:
            marker = pack("<4i",70,116 if robin else 109,0,0)
            data = ctypes.string_at(ram,0x7e00)
            assert data.count(marker) == 1
            offset = data.index(marker)
        # Read the StreetState structure. No writes to ROM or emulator RAM.
        targets = []
        before = state
        state = unpack_from("<618i",ctypes.string_at(ram+offset,2472))
        bank = ctypes.c_uint32.from_address(memory[0x02000000]+672).value
        if state[237] in (5,7) and state[3] == 0 and state[4] == 53:
            assert bank != last_bank, ("street load missed audio swap",frame,state[237])
        last_bank = bank
        if before and before[237]==state[237]<3 and state[6]!=before[6]:
            delta = state[205]-before[205]
            targets = list(defeat_awards(before,state))
            assert delta==sum(points for _,_,points in targets),(
                frame,delta,targets,[(s[237],s[174:178],s[195],s[214:224]) for s in (before,state)])
            for kind,slot,points in targets:
                print("Defeat",frame,"section",state[237],"slot",slot,"type",kind,"points",points)
            if inventory or campaign:
                for kind,slot,points in targets:
                    awards[state[237]][int(kind==2)] += 1
            if inventory:
                if before[182]!=state[182]:
                    losses[state[237]]+=1
                    assert (state[182],state[232])==((before[182]-1,before[232]) if before[182]
                                                    else (20,before[232]-1)),frame
                # F801 and F809 use different fallbacks if type 2 is busy.
                for pose,x,kind,other in ((175,174,177,223),(217,214,223,177)):
                    if before[pose] or state[pose]!=1 or state[x]-state[3]!=(220 if pose==175 else -20):
                        continue
                    t = state[207]
                    blocked = state[other]==2 and (pose==175 or state[175])
                    chosen = 3 if t<80 else 1 if t<160 else 2 if not blocked else 1 if pose==175 else 3
                    assert state[kind]==chosen,(frame,pose,t,state[kind],state[other])
        # Sound.song follows the two FIFO buffers and three words.
        song = ctypes.c_uint32.from_address(memory[0x02000000]+684).value
        if not songs or songs[-1] != (state[237],song):
            if song and state[237] <= 13:
                assert state[178] == int(robin), (state[237],state[178])
            songs.append((state[237],song))
        # 2A:61F8 issues sound 14 with ten idle refreshes before
        # playback. The first mixed block has consumed one of them.
        base = memory[0x02000000]
        effect,_,position,rate,gap = unpack_from("<5I",ctypes.string_at(base+760,20))
        if edge and state[237] == 8 and state[231]:
            # 20:4C76 sets 02C8 to 13h as the second boss lets go.
            if state[4] == 40 and getattr(observe,"pose",None) != 40:
                assert effect == 19 and position == 304*rate, (frame,effect,position)
                throws.append((frame,state[182],state[232],rate))
            if getattr(observe,"pose",None) == 42 and state[4] != 42:
                start,hp,lives,step = throws[-1]
                assert state[182] == (hp-7 if hp >= 7 else 20), (start,hp,frame,state[182])
                assert state[232] == lives-(hp < 7), (frame,lives,state[232])
                # Against the wall the hero can land before the sample ends.
                end = (frame-start+1)*304*step
                if not state[232]:
                    # GAME_OVER stops both the sample and its cursor.
                    assert song == 6 and effect == position == 0, (frame,song,effect,position)
                elif end < 4096 << 16:
                    assert effect == 19 and position == end, (start,frame,effect,position)
                else:
                    assert not effect, (start,frame,effect,position)
                throws[-1] = (start,hp,frame,state[182])
            observe.pose = state[4]
        if effect == 14 and gap == 9*304:
            wipes.append((state[237],frame))
        if wipes and frame == wipes[-1][1]+10:
            assert effect == 14 and position > 0 and not gap, (frame,effect,position,gap)
        counters = state[206], state[234]
        if not state[237] and (not observed or observed[-1] != counters):
            if observed:
                # 26:6C85 counts both kills on a simultaneous defeat.
                # A patrol between waves still scores without using EB.
                a,b = observed[-1]
                count = min(a or b,len(targets))
                for _ in range(count):
                    if a:
                        a -= 1
                    else:
                        b -= 1
                    observed.append((a,b))
                assert counters == (a,b), (frame,counters,targets,observed[-2:])
            else:
                observed.append(counters)
        if nightmare and robin:
            # 21:6D31 reads a positive initial stride even when facing left.
            if 2608 <= frame <= 2612:
                expected = (586,15,0) if frame == 2608 else (584,52,12) if frame == 2612 else (588,52,16)
                assert state[2] and (state[0]+state[3],state[4],state[193]) == expected, frame
            if 1995 <= frame < 2004:
                assert state[0]+state[3] == 430 and state[205] == 2250 and counters == (31,35)
                assert (state[174:176],state[177],state[102],state[105]) == ((452,11),1,440,11)
                assert state[176] == state[106] == 3-(frame-1995)//3
            if frame == 2004:
                assert counters == (29,35) and state[205] == 2250+500+500
                assert (state[174:177],state[102],state[105:107]) == ((472,12,7),460,(12,7))

    def inputs():
        yield from skip_intro()
        if not normal:
            yield from ["5 input RIGHT","20 input","5 input A","35 input"]
            direction = "RIGHT" if hard or nightmare else "LEFT"
            yield from [f"5 input {direction}","20 input"]*(2 if nightmare else 1)
            yield from ["5 input A","25 input","5 input LEFT","25 input"]
        if inventory:
            from check_codes import gba_route
            from check_audio import SKIP
            for line in list(gba_route(robin))[len(SKIP):]:
                yield line
                if line.endswith(" street"):
                    break
        else:
            tape = batman_tape("jump")[:17]
            if robin:
                tape[2:2] = ["5 input RIGHT","190 input"]
            yield from tape
        while state is None:
            yield "1 input"
        assert (state[179],state[232]) == ((3,1) if nightmare else (2,3) if hard else (1,3) if normal else (0,5))
        reach = 26 if robin and nightmare else 27 if normal or hard or nightmare or inventory else 25 if campaign and not robin else 24
        back = False
        if nightmare:
            taps = {t+i:k for t,d,k in NIGHTMARE_STREET[robin] for i in range(d)}
            regroup = 1700 if robin else 7000
        for tick in range(48000 if nightmare else 55000 if hard else 24500):
            if not state[232] or state[237] >= 3:
                break
            x = state[0]+state[3]
            actors = ((state[174],state[175]),(state[214],state[217]))
            distance = min((pos-x for pos,pose in actors if pose),key=abs,default=200)
            key = "RIGHT"
            if nightmare:
                if tick >= regroup and (tick-regroup)%360 == 0:
                    back = False
                # Stay away from the closed gate. Type 2 can strike from
                # 35 pixels while a standing punch cannot reach that far.
                if state[237] == 0:
                    if (x >= 630 and state[206]) or (x >= (976 if robin else 1020) and state[234]):
                        back = True
                    if x < 390 or (not state[206] and x < 882) or not state[234]:
                        back = False
                elif state[237] == 2 and x >= 341:
                    if x >= 530 and state[206]:
                        back = True
                    if x < 390 or not state[206]:
                        back = False
                if back:
                    key = "LEFT"
            if state[237] == 2:
                if (hard or nightmare or normal or inventory) and x >= 341 and (state[206] or x < 680):
                    # Ignore patrols on other floors. Turn to engage pursuers
                    # before attempting the jump at the right edge.
                    targets = [pos-x for pos,pose in actors if pose]
                    targets += [state[i]-x for i in (21,30,84)
                                if state[i+3] and abs(state[i+1]-state[1]) < 40]
                    d = min(targets,key=abs,default=200)
                    if abs(d) < 27:
                        if (d < 0) != state[2]:
                            key = "LEFT" if d < 0 else "RIGHT"
                        else:
                            key = "B" if tick%4 == 1 else ""
                    elif state[206] and x >= 620 and d < 0:
                        key = "LEFT"
                elif x >= 680:
                    key = "UP" if tick%140 == 10 else "A" if tick%140 == 30 else "RIGHT"
                elif x < 341:
                    if state[15] and 0 <= state[12]-x <= 30:
                        key = "B" if tick%4 == 1 else ""
                else:
                    # Three upper patrols and the two moving opponents.
                    targets = [pos-x for pos,pose in actors if pose]
                    targets += [state[i]-x for i in (21,30,84) if state[i+3]]
                    if any(0 <= d <= 36 for d in targets):
                        key = "B" if tick%4 == 1 else ""
            elif state[237] == 1 and not state[206]:
                # Jump past the last guards. Double jump into the ceiling gap.
                key = "RIGHT " if x < 718 else "LEFT " if x > 736 else ""
                # Let the first stride start before jumping again. A tap
                # on descent is now buffered and gives a standing jump.
                # The last type 2 can block the path at X 328 after
                # the counter reaches zero. Jump before entering its reach.
                takeoff = 320 if nightmare or (hard and not robin) else 400 if inventory and not robin else 486
                if (x >= 670 and state[4] not in (10,54,55) and not state[183] and tick%18 == 1 or
                        takeoff <= x < 670 and 15 <= state[4] <= 22 and tick%7 == 1):
                    key += "A"
            elif 0 < distance < 79 and state[190] and tick%16 == 1 and not state[203]:
                key = "R"
            elif (campaign or not inventory) and -150 < distance <= -reach and (state[206] or state[234]):
                key = "LEFT"
            elif abs(distance) < (30 if inventory and not campaign else reach):
                if (distance < 0) != state[2]:
                    key = "LEFT" if distance < 0 else "RIGHT"
                elif campaign or inventory:
                    key = "B" if tick%4 == 1 else ""
                else:
                    key = "DOWN B" if tick%4 == 1 else "DOWN"
            if (normal or nightmare or hard and robin) and (state[237] == 0 or state[237] == 2 and x >= 341):
                key = jump_guard(state,x,key)
                if nightmare:
                    if (15 <= state[4] <= 22 and 32 <= abs(distance) <= 90 and
                            (distance < 0) == state[2] and tick%2 == 1):
                        key = "LEFT A" if state[2] else "RIGHT A"
                    if state[4] in (54,55,94,52) and abs(distance) <= 50 and tick%6 == 1:
                        key = "B"
            if nightmare and robin:
                # Let the fixed patrol and approaching guard enter the throw together.
                if 440 <= tick < 467 or 813 < tick < 858:
                    key = ""
                elif 735 <= tick < 813:
                    key = "RIGHT"
                elif tick == 813:
                    key = "R"
            if nightmare and not robin and state[237] == 1 and not state[206] and 15 <= state[4] <= 22 and tick%6 == 1:
                key = "RIGHT A"
            if nightmare:
                if state[237]==1 and state[206] and x>=485 and key=="RIGHT":
                    key = "LEFT"
                key = taps.get(tick,key)
                # Wait on the equipment screen before confirming the
                # selection to resume the gallery on the same timer phase.
                if tick == (34890 if robin else 28170):
                    assert state[237] == 2 and state[206] == 0 and key == "A"
                    yield "297 input RIGHT" if robin else "214 input RIGHT"
            yield "1 input "+key
        if nightmare:
            assert awards == ([[90,42,0],[11,3,0],[11,6,0]] if robin else
                              [[69,34,0],[11,3,0],[8,9,0]]), awards
            expected = (3,14,1,94250) if robin else (3,7,1,78500)
            assert (state[237],state[182],state[232],state[205]) == expected
            print("Nightmare gallery",expected)
            yield "70 input" if robin else "76 input"
            yield from campaign_gallery(lambda:state)
            yield from campaign_lift(lambda:state,25 if robin else 27)
            yield "1 input RIGHT"
            yield from upper_refill(lambda:state)
            yield from ["5 input DOWN A","70 input DOWN"]
            assert state[8] == 389
            # Clear the last patrol before approaching the first plant.
            yield "29 input" if robin else "12 input"
            yield "1 input RIGHT"
            yield from upper_street(lambda:state,27)
            yield from campaign_bosses(lambda:state)
            return
        if campaign:
            # Street, tunnel and interior. Count awards separately from
            # quotas because patrols can still score between waves.
            counts,health,lives = (
                (((36,17),(5,2),(6,2)),20,3),
                (((28,17),(5,2),(6,2)),19,3),
                (((32,20),(6,3),(4,6)),12,2),
                (((50,15),(1,8),(8,2)),14,3),
                (((108,46),(10,2),(11,2)),7,1),
                (((53,33),(8,4),(12,1)),18,1),
            )[2*state[179]+robin]
            assert awards == [[a,b,0] for a,b in counts], awards
            score = sum(500*a+750*b for a,b in counts)
            assert (state[237],state[182],state[232],state[205]) == (3,health,lives,score)
        yield "70 input"
        if campaign:
            if hard and not robin:
                yield "21 input"
            # Keep the regular Easy approach for the throw test. The
            # single-item route reached the boss with only one HP.
            yield from campaign_gallery(lambda:state,normal=normal,roof=roof)
            if roof:
                yield from street_roof(lambda:state)
                return
            if hard:
                yield from campaign_lift(lambda:state,27)
                yield "1 input RIGHT"
                # Start the punch before the front guard pins Robin at X 1800.
                yield from upper_street(lambda:state,27,True)
                yield from ["5 input DOWN A","70 input DOWN"]
                if robin:
                    yield "4 input"
                else:
                    yield from ["1 input RIGHT","2 input"]
                yield from upper_street(lambda:state,28 if robin else 27)
                assert (state[182],state[232]) == (13 if robin else 18,1), (state[182],state[232],state[205])
                if robin:
                    assert state[205] == 68750 + 72*500
                else:
                    # One patrol scores outside the two quotas of 35.
                    assert state[205] == 63500 + 71*500
                yield from campaign_bosses(lambda:state)
                return
            if normal:
                # The first guard hits the stationary hero before control
                # returns from the equipment tape. No defeat has scored yet.
                assert (state[182],state[232],state[206],state[234]) == (20 if robin else 2,2,20,20), state[182:183]
            # 23:9E03/9E3A extend the punch 20 pixels. The opponent's
            # seven-pixel half-width leaves room to start at 24 or 26.
            reach = 27
            yield from campaign_lift(lambda:state,reach)
            if normal and not robin:
                # Release the lift input before the first street patrol.
                yield "1 input"
            yield from upper_street(lambda:state,reach,reward == "health")
            if normal and not robin:
                assert (state[182],state[232]) == (20,1)
            if reward != "health":
                if robin and not edge and not reward:
                    yield "13 input" if normal else "17 input"
                yield from campaign_bosses(lambda:state,edge,reward == "life")
        else:
            yield "100 input RIGHT"

    controls = retap_direction(inputs(),lambda:state) if campaign else inputs()

    if campaign and not edge and not reward:
        from check_guards import np, pixel
        from check_palette_frames import check_batman_bezel
        from hashlib import sha256
        lut = np.full(65536,255,dtype=np.uint8)
        lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
        actual = []
        resumed = []
        # Camera X -> (LCD X, width, Tigerbyte shade hash), Y 93..159.
        # Keep the strips clear of opponents on both routes. Compare on
        # camera position so changes to earlier fights do not move the test.
        cars = {
            1398:(87,20,"d03aea0cd2ba0fe7537f2522bc185a9fd13f1afa1a65ee0d838c8c6d1ff828a0"),
            1430:(174,20,"8eccca3d0098f63d40b26a9248e54a2204c60d2cf1001cb7ff83ffc4219d37ea"),
            1506:(25,20,"0727d47c5c13544f40828d03b1031afdb0f2aa94224da19a8934096fb1e40b01"),
            1574:(40,20,"fad3abb3c37034921b05860f1da4d8e296dc73806475f423f11add1b00cf69aa"),
            1588:(19,22,"e4c4f3a4be6ed8a38856ac0589ffbf5a17d75f4e6a71f819a92f060fffbdfda7"),
            1616:(12,20,"12d00ece9d2a1f7d7fa8c6e45d820aee7c116ae18ae98707ed53d4fc6215822b"),
            1634:(10,20,"63e2c201b9de2cc856c862eeb5f79724409fffea47b1ddb1c893fd7ec2b48073"),
            1694:(2,20,"921ef7cc9030a616b59631d3943f5a951bd8c9a5e772ceb898ff19cdf13a8ce8"),
        }

        # Visible patrols during the hook, landing and both attack directions.
        roof_frames = {
            37225:"6eb2eff0d1a11d4849ff805a41f9a0e3b73521d48473c99114f1ca6158819065",
            37237:"971d7690823dbfd0d81f6a133debef1d52dc2023b9b0e1d03c36279f99183e8a",
            37285:"350211915a2b818dba2443eb6266e8c297b8e9588c3586afa6e316c18e185e88",
            37291:"b38ce9adddcb1388a66411f7c2fc4d36e72c3a7cb631546cce720917f2489fc0",
            37297:"7ada7fa9d29c9dde109f1cfb1768b23fe854393f5b694a7219b4492e1f3f8aa6",
            37333:"4991094791aa5b8785adffc147019fcf3b1afa44132fee15f38d7dcdd996c613",
            37345:"cb1957de5e9e2e7d82b231e67116199bab15f1db7fe5d728ec342c8288cd1106",
        } if roof else {}

        def capture(frame,video):
            if frame in roof_frames:
                lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
                assert sha256(lcd.tobytes()).hexdigest() == roof_frames.pop(frame), frame
            check_batman_bezel(frame,np.frombuffer(video[2],"<u2").reshape(160,240))
            # Check each strip at the displayed camera position.
            if difficulty_easy_batman and state and state[237]==0 and state[615] in cars:
                x,width,digest = cars.pop(state[615])
                assert state[616] == 239
                car = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[93:,20+x:20+x+width]]
                assert sha256(car.tobytes()).hexdigest() == digest, (frame,state[615],x)
            if (normal and robin and wipes and wipes[-1][0] == 6 and
                    153 <= frame-wipes[-1][1] <= 156 and len(resumed) < 4):
                assert (state[237],state[178],state[182],state[232]) == (6,1,20,3)
                assert state[190:192] == (0,10) and state[205] == 0
                assert (state[0],state[1]+state[206],state[4]) == (70,1539,53)
                lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
                resumed.append(lcd.tobytes())
            if state and state[237] == 13 and state[236] == 2:
                lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
                assert 255 not in lcd, frame
                actual.append(sha256(lcd.tobytes()).digest())

        difficulty_easy_batman = not (robin or normal or hard or nightmare)
        mgba.run(image,controls,probe=observe,video_probe=capture)
        if roof:
            assert not roof_frames, sorted(roof_frames)
            print("Level 2 rooftop patrols visible through the hook and both hits")
            return
        if difficulty_easy_batman:
            assert not cars, sorted(cars)
        if normal and robin:
            assert len(resumed) == 4 and resumed == lift_reference
            print("Robin lift Continue matched four complete cartridge frames")
        start = actual.index(reference[0])
        assert len(actual)-start >= len(reference)
        differences = [13113+i for i,f in enumerate(reference) if actual[start+i]!=f]
        assert not differences, (len(differences),differences[:12])
        print("Campaign ending, title reveal and signal matched",len(reference),"cartridge frames")
        # Score IDs at 02CB. The port skips the equipment menu between
        # rooms 10 and 11, so there is no intervening menu theme there.
        # 2A:6035 plays song 6 on loss. Normal Robin resumes in the lift.
        # Hard and Nightmare use the vault restart.
        # Both sections restart song 2.
        expected = list(range(13))
        themes = [
            (0,2),(1,3),(2,2),(2,1),(3,3),(4,2),(4,1),(5,3),
            (6,2),(7,3),(8,2),(8,1),(9,1),(10,2),(11,3),
            (11,1),(12,2),(12,1),(13,3),(13,5)]
        losses = [4] if nightmare or hard else [6] if normal else []
        for loss in losses:
            expected.insert(loss,loss)
            pos = themes.index((loss,2))+1
            themes[pos:pos] = [(loss,6),(loss,2)]
        assert [area for area,_ in wipes] == expected, wipes
        print("Transition cues",wipes)
        assert [(area,song) for area,song in songs if song] == themes, songs
    else:
        mgba.run(image,controls,probe=observe)
    quota = 35 if nightmare else 30 if hard else 25 if normal else 20
    first = [(n,quota) for n in range(quota,-1,-1)]
    assert observed == first+[(0,n) for n in range(quota-1,-1,-1)]
    if edge:
        assert throws and all(len(t) == 4 for t in throws), throws
        print("Second boss release and landing frames with health",throws)
    if campaign:
        return
    assert state[237] == 3 and state[206] == 20 and state[0] > 70, state[232:]
    if inventory:
        assert state[180:182] == (0,0x3e) and state[190:192] == (10,10)
        assert [song for _,song in songs if song] == [2,3,2,3], songs
        # IRQ clock including throw effects. Check each wave and each
        # contact as well as the final totals, independently of colour.
        counts = [[36,22,0],[5,2,0],[5,2,0]] if robin else [[43,18,0],[4,3,0],[5,2,0]]
        assert awards==counts and losses==([21,21,0] if robin else [22,0,0]),(awards,losses)
        checkpoint = (state[205],state[232],state[182])
        assert checkpoint == ((42500,3,20) if robin else (43250,4,19)), checkpoint
    print("Unmodified Easy Stage 1 cleared, Stage 2 X",state[0],"score",state[205],"lives",state[232])


def tunnel_reference(dest):
    # Stop at the blank frame. The diagnostic changes only the two stale
    # sprite sources, keeping their dimensions, clipping and DMA timing.
    clock = sum(int(s.split()[0]) for s in cart.BOOT)
    steps = []
    for step in route(False):
        clock += int(step.split()[0])
        steps.append(step if clock >= 40812 else step.replace("exit","input"))
        if clock == 40854:
            break
    assert clock == 40854
    cart.replay(steps,dest,tunnel_art=True)


def short_street(image):
    """Move the first exit in a disposable copy without altering the tunnel."""
    for old, new in (((800,2300,65535,2290),(800,2300,65535,60)),
                     ((2313,2390,390,750),(76,110,390,750)),
                     ((0,2331,389,42,133,300),(0,89,389,42,133,300))):
        fmt = "<"+"H"*len(old)
        key = pack(fmt,*old)
        assert image.count(key) == 1
        image = image.replace(key,pack(fmt,*new))
    return image


def tunnel(out, image, colors, stairs, stage2=False, throws=False, gallery=False):
    """Relocate the exit in a disposable GBA copy, keeping the original tunnel."""
    from check_guards import mgba, np, pixel
    from check_palette_frames import batman_tape

    image = short_street(image)
    lut = np.full(65536,255,dtype=np.uint8)
    lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
    samples = {}

    def capture(frame, video):
        n = frame+1668+38211
        if 40756 <= n <= 40887:
            lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
            samples[n] = lut[lcd]
            assert 255 not in samples[n], n

    verified = set()

    def observe(frame, memory):
        n = frame+1668+38211
        if 40697 <= n <= 40707:
            effect,size,pos,rate,gap = unpack_from("<5I",ctypes.string_at(memory[0x02000000]+760,20))
            assert (effect,size) == (14,5840)
            assert gap == max(0,40706-n)*304
            assert pos == max(0,1+(n-40706)*304)*rate
        if n not in range(40681,40697,3):
            return
        a = (out/f"{n:06}-exit.ram").read_bytes()
        data = ctypes.string_at(memory[0x03000000],0x7e00)
        marker = pack("<3i",239,389,1)
        assert data.count(marker) == 1
        x,y,_,camera,action = unpack_from("<5i",data,data.index(marker)-28)
        assert (camera+x,y+239,action) == (90,unpack_from(">H",a,0x2b2)[0],a[0xcc]), n
        verified.add(n)

    steps = skip_intro()+batman_tape("jump")[:17]
    steps += ["28 input RIGHT","6 input B","205 input RIGHT"]
    mgba.run(image,steps,video_probe=capture,probe=observe)
    assert len(verified) == 6 and len(samples) == 132
    # 24:6272 draws two street actors through the tunnel descriptor table.
    # Preserve the measured delta against the untouched cartridge as well.
    delta = [0]*7 + [5]*7 + [147]*7 + [360]*7 + [1076]*7 + [1468]*6 + [1884]
    clean = out/"clean-reveal"
    for n, expected in enumerate(delta,40812):
        with Image.open(out/f"{n:06}-exit.png") as lcd:
            difference = int((samples[n] != np.asarray(lcd)).sum())
        assert difference == expected, (n,difference,expected)
        if clean.exists():
            with Image.open(clean/f"{n:06}-exit.png") as lcd:
                assert np.array_equal(samples[n],np.asarray(lcd)), n
    if clean.exists():
        print("All 42 reveal frames matched with stale sprite sources blanked")
    for n in range(40854,40888):
        with Image.open(out/f"{n:06}-exit.png") as lcd:
            different = samples[n] != np.asarray(lcd)
        # The long cartridge route has 14 lives, wounded Batman, 5 shots
        # and a nonzero score. Only these HUD fields differ at entry.
        if n >= 40855:
            assert different.sum() == 117, n
            for left,right in ((24,35),(40,81),(97,111),(120,181)):
                different[14:24,left:right] = False
        assert not different.any(), n
    print("Tunnel flash and 33 consecutive running frames matched outside variable HUD fields")

    upper = pack("<4H",700,738,13,750)
    assert image.count(upper) == 1
    image = image.replace(upper,pack("<4H",60,130,13,750))
    verified.clear()

    reference, candidate = [], []

    def record(seq,n,frame):
        frame = frame.copy()
        for left,right in ((24,35),(97,111),(120,181)):
            frame[14:24,left:right] = 0
        data = frame.tobytes()
        if not seq or seq[-1][1] != data:
            seq.append((n,data))

    def plant(frame, video):
        n = frame+1668+50567-2850
        if not 50409 <= n <= (51071 if stairs else 50709):
            return
        lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
        screen = lut[lcd]
        assert 255 not in screen, n
        if n < 50566:
            return
        with Image.open(out/f"{n:06}-exit.png") as original:
            if stairs and n >= 50619:
                record(reference,n,np.asarray(original))
                record(candidate,n,screen)
                return
            different = screen != np.asarray(original)
        if n >= 50567:
            assert different.sum() == 80, n
            for left,right in ((24,35),(97,111),(120,181)):
                different[14:24,left:right] = False
        assert not different.any(), n
        verified.add(n)

    steps = steps[:-1]+["172 input","6 input A","12 input","6 input A"]
    if stage2:
        # Keep the actual scene data, moving only the interior exit test
        # to the lower floor. The original replay clears all three areas.
        key = pack("<4H",141,259,690,1621)
        assert image.count(key) == 1
        image = image.replace(key,pack("<4H",300,389,80,1621))
        steps += ["232 input","24 input RIGHT","313 input","5 input UP",
                  "25 input","5 input A","250 input"]

        if gallery:
            doorway_fixture(out,image,lut,steps)
            gallery_fixture(out,image,lut,steps)
            return
        confirm = sum(int(line.split()[0]) for line in steps[:-2])+1668
        steps.insert(-2,f"{GALLERY_WAIT} input")
        if throws:
            steps[-1:] = ["109 input"] + ["45 input RIGHT","6 input R","42 input RIGHT"]*2

        def stage_entry(frame, video):
            k = frame+1668
            if confirm < k <= confirm+GALLERY_WAIT:
                return
            if k > confirm:
                k -= GALLERY_WAIT
            if k < 3024:
                return
            # The shorter route spends 27 fewer frames waiting in Equipment.
            n = k + (57130 if k < 3243 else 57157)
            lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
            screen = lut[lcd]
            assert 255 not in screen, n
            with Image.open(out/f"{n:06}-exit.png") as original:
                if n < 60543:
                    assert np.array_equal(screen,np.asarray(original)), n
                    verified.add(n)
                    return
                for target, pixels in ((reference,np.asarray(original)),(candidate,screen)):
                    pixels = pixels.copy()
                    # Health, lives and score differ after the long fight.
                    for left,right in ((24,36),(40,81),(120,182)):
                        pixels[14:24,left:right] = 0
                    data = pixels.tobytes()
                    if not target or target[-1][1] != data:
                        target.append((n,data))

        mgba.run(image,steps,video_probe=stage_entry)
        assert len(verified) == 362, len(verified)
        assert len(reference) == len(candidate) == (46 if throws else 25), (len(reference),len(candidate))
        for (n,a),(m,b) in zip(reference,candidate):
            assert a == b and abs(n-m) <= 1, (n,m)
        print("Stage 2 title, equipment and reveal matched 362 frames, then",len(reference),"updates with",
              sum(n != m for (n,_),(m,_) in zip(reference,candidate)),"one-refresh offsets")
        return
    if stairs:
        steps += ["232 input","6 input R","42 input","401 input RIGHT"]
    else:
        steps += ["370 input"]
    mgba.run(image,steps,video_probe=plant)
    if stairs:
        assert len(verified) == 53
        assert len(reference) == len(candidate) == 148, (len(reference),len(candidate))
        for (n,a),(m,b) in zip(reference,candidate):
            assert a == b and abs(n-m) <= 1, (n,m)
        print("Interior throw and staircase matched 148 LCD updates with",
              sum(n != m for (n,_),(m,_) in zip(reference,candidate)),"one-refresh offsets")
        return
    assert len(verified) == 144
    print("Interior redraw and guard approach matched for 144 frames outside variable HUD fields")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate",type=Path,help="Directory with converter and original-palette GBA")
    parser.add_argument("--matrix",type=Path,help="Also test grayscale and diagnostic GBA copies")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--roof21",action="store_true",help="Cold boot Normal Robin and fight on the Level 2 rooftop")
    mode.add_argument("--upper",action="store_true",help="Check patrols above the stairs and after the lift")
    mode.add_argument("--stage2",action="store_true",help="Play through the interior and enter Stage 2")
    mode.add_argument("--stairs",action="store_true",help="Throw and climb after the tunnel instead of waiting")
    mode.add_argument("--throws",action="store_true",help="Hold Right across the Stage 2 reveal and throw twice")
    mode.add_argument("--gallery",action="store_true",help="Stage 2 switch with the left-camera CPU diagnostic")
    mode.add_argument("--nightmare",action="store_true",help="Cold boot on Nightmare through the ending")
    mode.add_argument("--hard",action="store_true",help="Cold boot on Hard through both bosses and the ending")
    mode.add_argument("--normal",action="store_true",help="Cold boot Normal through Continue, both elevator stops and the ending")
    mode.add_argument("--reward",choices=("health","life"),help="Reach a conditional upper street pickup on Easy")
    mode.add_argument("--boss-edge",action="store_true",help="Provoke a throw against the Level 2 boss room wall")
    mode.add_argument("--campaign",action="store_true",help="Cold boot on Easy and play through the ending")
    mode.add_argument("--street",action="store_true",help="Cold boot the unmodified GBA and reach Stage 2 on Easy")
    parser.add_argument("--robin",action="store_true",help="Choose Robin at each hero screen during --campaign, --normal, --hard or --nightmare")
    args = parser.parse_args()
    if args.roof21 or args.upper:
        if not args.candidate:
            parser.error("--roof21 and --upper require --candidate")
        from check_guards import presets
        from check_palette_frames import DIAGNOSTIC
        colors = dict(presets(args.candidate/"gamecom2gba.exe"),diagnostic=DIAGNOSTIC)
        for key in (("original","grayscale","diagnostic") if args.matrix else ("original",)):
            folder = args.candidate if key=="original" else args.matrix/key
            image = (folder/"batman-robin.gba").read_bytes()
            if args.upper:
                upper_patrols(image,colors[key])
            else:
                street_clear(image,colors=colors[key],normal=True,robin=True,roof=True)
        sys.exit(0)
    if args.robin and not (args.campaign or args.normal or args.hard or args.nightmare):
        parser.error("--robin requires --campaign, --normal, --hard or --nightmare")
    if args.throws or args.gallery:
        args.stage2 = True
    if args.street or args.campaign or args.boss_edge or args.reward or args.normal or args.hard or args.nightmare:
        if not args.candidate:
            parser.error("This route requires --candidate")
        from check_guards import presets
        from check_palette_frames import DIAGNOSTIC
        from check_vault import reference as play_cartridge
        from hashlib import sha256
        colors = presets(args.candidate/"gamecom2gba.exe")
        reference = []
        lift_reference = None
        if args.nightmare and args.robin:
            folders = [args.candidate]
            if args.matrix:
                folders.extend(args.matrix/key for key in ("grayscale","diagnostic"))
            robin_double_hit(folders)
        if args.campaign or args.normal or args.hard or args.nightmare:
            dest = cart.ROOT/"build/batman-robin"/uuid4().hex
            try:
                dest.mkdir()
                if args.campaign and not args.robin:
                    stair_reference(dest/"stair-jump")
                if args.normal and args.robin:
                    lift_reference = robin_lift_reference(dest/"lift-resume")
                play_cartridge(dest,lift=True,vines=True,boss=True,aim=True,yard=True,
                               ledge=True,finale=True,ending=True)
                for n in range(13113,15100):
                    with Image.open(dest/f"finale/{n:06}-view.png") as original:
                        reference.append(sha256(original.tobytes()).digest())
            finally:
                if dest.exists():
                    rmtree(dest)
        street_clear((args.candidate/"batman-robin.gba").read_bytes(),args.campaign,reference,colors["original"],args.boss_edge,args.robin,args.reward,args.normal,lift_reference=lift_reference,hard=args.hard,nightmare=args.nightmare)
        if args.matrix:
            for key,palette in (("grayscale",colors["grayscale"]),("diagnostic",DIAGNOSTIC)):
                street_clear((args.matrix/key/"batman-robin.gba").read_bytes(),args.campaign,reference,palette,args.boss_edge,args.robin,args.reward,args.normal,lift_reference=lift_reference,hard=args.hard,nightmare=args.nightmare)
        raise SystemExit(0)
    if args.matrix and not args.candidate:
        parser.error("--matrix requires --candidate")
    dest = cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        if args.gallery:
            cart.replay(list(gallery_route()),dest,left_camera=True,effects=True)
            gallery_check(dest)
        else:
            cart.replay(list(route(args.stairs,args.stage2,args.throws)),dest)
        check(dest)
        if args.candidate:
            from check_guards import presets
            from check_palette_frames import DIAGNOSTIC
            colors = presets(args.candidate/"gamecom2gba.exe")
            if not (args.stage2 or args.stairs):
                tunnel_reference(dest/"clean-reveal")
            tunnel(dest,(args.candidate/"batman-robin.gba").read_bytes(),colors["original"],args.stairs,args.stage2,args.throws,args.gallery)
            if args.matrix:
                for key, palette in (("grayscale",colors["grayscale"]),("diagnostic",DIAGNOSTIC)):
                    tunnel(dest,(args.matrix/key/"batman-robin.gba").read_bytes(),palette,args.stairs,args.stage2,args.throws,args.gallery)
    finally:
        if dest.exists():
            rmtree(dest)
