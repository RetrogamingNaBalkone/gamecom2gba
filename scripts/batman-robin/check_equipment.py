"""Two non-ammunition slots. Compare the first street and diagnostic vault entrance."""
import argparse
import ctypes
import os
import subprocess
from pathlib import Path
from shutil import rmtree
from struct import pack, unpack_from
from uuid import uuid4

from PIL import Image

import replay_cart
from check_guards import batman_tape, mgba, np, pixel, presets
from check_palette_frames import DIAGNOSTIC


def equipment(robin):
    steps = batman_tape("jump")[:4]
    if robin:
        steps[2:2] = ["5 input RIGHT","190 input"]
    for key in ("DOWN","DOWN","A","DOWN","DOWN","A","DOWN"):
        steps += ["5 input "+key,"25 equip"]
    return steps+["5 input A","100 card","80 card","115 wait"]


def check_start(builds, robin, selected, extra=0):
    """Compare every LCD refresh through the equipment flash and first card."""
    if selected:
        prefix = equipment(robin)[:-4]
    else:
        prefix = batman_tape("jump")[:6]
        if robin:
            prefix[2:2] = ["5 input RIGHT","190 input"]
    prefix[1] = f"{100+extra} batman"
    steps = prefix + ["1 confirm A"]*5 + ["1 confirm"]*80
    folder = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    reference = []
    try:
        replay_cart.replay(steps,folder)
        for file in sorted(folder.glob("*-confirm.png")):
            with Image.open(file) as screen:
                reference.append(np.asarray(screen).tobytes())
    finally:
        if folder.exists():
            rmtree(folder)
    assert len(reference) == 85
    edges = [i for i in range(1,len(reference)) if reference[i] != reference[i-1]]
    print("Robin" if robin else "Batman","two items" if selected else "default","Start changes",edges)
    if not extra:
        assert edges == ([14,28,43,57] if robin else [14,29,43,58] if selected else [14,29,43,57,58])
    errors = 0
    for name, rom, lut in builds:
        actual = []
        start = 300 + sum(int(line.split()[0]) for line in prefix)
        def capture(n,video):
            if n <= start:
                return
            lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
            actual.append(lut[lcd].tobytes())
        mgba.run(rom,["220 input","5 input A","75 input"]+steps,video_probe=capture)
        assert len(actual) == len(reference)
        mismatches = [i for i,frame in enumerate(reference) if actual[i] != frame]
        errors += len(mismatches)
        if extra:
            # Only the three blink edges and the card transfer may shift.
            assert set(mismatches) <= {14,15,28,29,42,43,56,57,58}, (robin,selected,extra,mismatches)
            print(name,"extra hero wait",extra,"differing frames",mismatches)
        else:
            assert not mismatches, (name,robin,selected,mismatches)
            print(name,"85 consecutive equipment and level frames matched")
    return errors


def check_single(builds):
    """28:7C3B fills a missing partner before 20:4A00 chooses the first icon."""
    stage = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        exe,bios,game = replay_cart.prepare_capture(stage,False,None)
        env = {k:v for k,v in os.environ.items() if not k.startswith("INDY_")}
        for robin in (False,True):
            for row in range(5):
                for remove in (False,True):
                    steps = ["5 input A","100 input"]
                    if robin:
                        steps += ["5 input RIGHT","190 input"]
                    steps += ["5 input A","35 input"]
                    keys = ["DOWN"]*row+["A"]
                    if remove:
                        # Select and then remove a neighbour, keeping the
                        # requested item in the high nibble of 0220.
                        keys += ["UP" if row else "DOWN","A","A","DOWN" if row else "UP"]
                    for key in keys+["DOWN"]*(5-row):
                        steps += ["5 input "+key,"25 input"]
                    steps += ["5 input A","295 view"]
                    def tail(cycle,use):
                        return [f"5 input {cycle}","22 view"]*3 + [f"5 used {use}"]
                    tape,frames = replay_cart.decode_tape(replay_cart.BOOT+steps+tail("A","B"))
                    data = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,
                                          env=env,capture_output=True,check=True).stdout
                    size = replay_cart.SNAPSHOT
                    assert len(frames)==5 and len(data)==5*size
                    partner = (2,2,3,1,4)[row]
                    mask = 2 | (1 << max(2,row+1))
                    expected = {}
                    for i,(frame,label) in enumerate(frames):
                        d = data[i*size:(i+1)*size]
                        ram = d[32000:]
                        if label == "used":
                            used = frame-1668
                            action = (28,28,99,59,1)[row]
                            assert (ram[0x216],ram[0xcc]) == (partner,action)
                            assert ram[0xcf]&1 == int(row==4)
                            assert row != 3 or ram[0x20a] == 0x89
                            continue
                        assert ram[0x208:0x20b] == (b"\x8a\x01\0",b"\x8a\x01\0",b"\x8a\x02\0",
                                                       b"\x8a\0\x8a",b"\x8a\x04\0")[row]
                        assert ram[0x216] == (partner if i%2 else 0)
                        hud = np.frombuffer(d,"u1",32000).reshape(160,200)[10:24,85:116]
                        expected[frame-1668] = ram[0x216],hud
                    for name,rom,lut in builds:
                        samples = []
                        def observe(n,memory):
                            if n == used:
                                state = (ctypes.c_int*584).from_address(memory[0x03000000]+observe.offset)
                                assert (state[180],state[4]) == (partner,action), (row,state[180],state[4])
                                assert state[583] == int(row==4)
                                assert row != 3 or state[191] == 9
                                return
                            if n not in expected:
                                return
                            ram = memory[0x03000000]
                            if not samples:
                                marker = pack("<4i",70,116 if robin else 109,0,0)
                                raw = ctypes.string_at(ram,0x7e00)
                                assert raw.count(marker)==1
                                observe.offset = raw.index(marker)
                            state = (ctypes.c_int*182).from_address(ram+observe.offset)
                            assert (state[180],state[181]) == (expected[n][0],mask), (name,row,n,state[180:182])
                        def capture(n,video):
                            if n in expected:
                                icon = np.frombuffer(video[2],"<u2").reshape(160,240)[10:24,105:136]
                                assert np.array_equal(lut[icon],expected[n][1]), (name,robin,row,remove,n)
                                samples.append(n)
                        mgba.run(rom,["220 input","5 input A","75 input"]+steps+
                                 tail("L","R"),probe=observe,video_probe=capture)
                        assert samples == list(expected)
                print("Robin" if robin else "Batman","single row",row+1,"both orders, HUD, cycling and activation matched")
    finally:
        rmtree(stage)


def check_icon_sweep(build):
    """Measure seven consecutive icon changes at eleven input offsets."""
    name,rom,lut = build
    stage = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        exe,bios,game = replay_cart.prepare_capture(stage,False,None)
        env = {k:v for k,v in os.environ.items() if not k.startswith("INDY_")}
        for robin in (False,True):
            for default in (False,True):
                steps = ["5 input A","100 input"]
                if robin:
                    steps += ["5 input RIGHT","190 input"]
                steps += ["5 input A","35 input"]
                if default:
                    steps += ["5 input UP","25 input"]
                else:
                    steps += ["5 input A","25 input"]+["5 input DOWN","25 input"]*5
                steps += ["5 input A","295 view"]
                errors = []
                for delay in range(11):
                    def taps(key):
                        return ["1 view"]*delay+([f"1 view {key}"]*5+["1 view"]*6)*7
                    tape,frames = replay_cart.decode_tape(replay_cart.BOOT+steps+taps("A"))
                    data = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,
                                          env=env,capture_output=True,check=True).stdout
                    size = replay_cart.SNAPSHOT
                    assert len(data)==size*len(frames)
                    start = frames[0][0]-1668
                    expected,actual = [],[]
                    def record(out,i,lcd):
                        icon = lcd[10:24,85:116].tobytes()
                        if not out or icon!=out[-1][1]:
                            out.append((i,icon))
                    for i in range(len(frames)):
                        record(expected,i,np.frombuffer(data,"u1",32000,i*size).reshape(160,200))
                    def capture(n,video):
                        if start <= n < start+len(frames):
                            lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                            record(actual,n-start,lut[lcd])
                    mgba.run(rom,["220 input","5 input A","75 input"]+steps+taps("L"),
                             video_probe=capture)
                    assert len(expected)==len(actual)==8, (robin,default,delay,len(expected),len(actual))
                    for (a,x),(b,y) in zip(expected[1:],actual[1:]):
                        assert x==y, (robin,default,delay,a,b)
                        errors.append(abs(a-b))
                print(name,"Robin" if robin else "Batman","default" if default else "row 1",
                      len(errors),"switches",errors.count(0),"exact",sum(errors),"total",max(errors),"max")
    finally:
        rmtree(stage)


def street_start(robin):
    steps = ["5 input A","100 input"]
    if robin:
        steps += ["5 input RIGHT","190 input"]
    steps += ["5 input A","35 input","5 input A","25 input"]
    return steps + ["5 input DOWN","25 input"]*5+["5 input A","295 view"]


def check_kick_contact(builds,exe,bios,game,env,robin,run,hit):
    """Cold input reaches the first patrol on either side of the kick boundary."""
    steps = street_start(robin)
    def inputs(jump,strike):
        return (["1 view RIGHT"]*run + ["1 view RIGHT "+jump]*15 +
                ["1 view "+strike]*6 + ["1 view"]*25)
    tape,frames = replay_cart.decode_tape(replay_cart.BOOT+steps+inputs("C","D"))
    data = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,
                          env=env,capture_output=True,check=True).stdout
    size = replay_cart.SNAPSHOT
    assert len(data)==size*len(frames)
    ram = [data[i*size+32000:(i+1)*size] for i in range(len(frames))]
    reaction = 15 if robin else 11
    def contacts(rows):
        return [i for i,(pose,guard) in enumerate(rows) if pose==10 and guard==reaction]
    expected = contacts((r[0xcc],r[0x2801]) for r in ram)
    assert bool(expected)==hit,(robin,run,expected)
    # 21:76EF sets the active flag before writing the four coordinates.
    # A snapshot can split those writes on the first frame (Batman, run 36).
    strikes = [unpack_from(">2H",r,0x28a) for r in ram if r[0xcc]==10 and r[0x289]==3]
    assert len(strikes)>1 and len(set(strikes[1:]))==1,(robin,run,strikes)
    left,right = strikes[-1]
    assert right-left==(32 if robin else 30)
    positions = {left}
    # The guard reacts on contact. For a miss inspect the last kick and recovery.
    at = expected[0] if hit else run+30
    samples = (at-2,at+1,at+5)
    def area(lcd):
        return lcd[36:151,90:190].tobytes()
    refs = [area(np.frombuffer(data,"u1",32000,i*size).reshape(160,200)) for i in samples]
    start = frames[0][0]-1668
    for name,rom,lut in builds:
        case = (name,robin,run)
        rows,images,anchors = [],[],set()
        def observe(n,memory):
            if n<start:
                return
            base = memory[0x03000000]
            if n==start:
                marker = pack("<4i",70,116 if robin else 109,0,0)
                raw = ctypes.string_at(base,0x7e00)
                assert raw.count(marker)==1
                observe.offset = raw.index(marker)
            st = (ctypes.c_int*574).from_address(base+observe.offset)
            rows.append((st[4],st[175]))
            if st[4]==10:
                anchors.add(st[572])
        def capture(n,video):
            if n>=start:
                lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                images.append(area(lut[lcd]))
        mgba.run(rom,["220 input","5 input A","75 input"]+steps+inputs("A","B"),
                 probe=observe,video_probe=capture)
        actual = contacts(rows)
        assert bool(actual)==hit and anchors==positions,(case,actual,expected,anchors,positions)
        if hit:
            assert abs(actual[0]-at)<=2,(case,actual,expected)
        for i,ref in zip(samples,refs):
            assert ref in images[i-2:i+3],(case,i)
        print(case,"kick contact" if hit else "miss",actual[:1],expected[:1])


def check_stride(builds):
    """Compare running kick entry, recovery and landing around stride expiry."""
    def record(path,n,pose,x,y):
        if not path and pose!=52:
            return
        if path and (path[-1][1]==1 or path[-1][1:]==(pose,x,y)):
            return
        path.append((n,pose,x,y))

    def image(images,n,lcd):
        area = lcd[32:150,:86] if left else lcd[32:140,61:130]
        area = area.tobytes()
        if not images or images[-1][1]!=area:
            images.append((n,area))

    def edges(path):
        return [row for i,row in enumerate(path) if not i or row[1]!=path[i-1][1]]

    stage = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        exe,bios,game = replay_cart.prepare_capture(stage,False,None)
        env = {k:v for k,v in os.environ.items() if not k.startswith("INDY_")}
        for robin in (False,True):
            steps = street_start(robin)
            cases = ((41,False),(42,False),(43,True),(45,False),(46,True)) if robin else (
                (35,False),(36,False),(38,False),(39,True),(42,True))
            for run,hit in cases:
                check_kick_contact(builds,exe,bios,game,env,robin,run,hit)
            # At 22:8EA5 the first step is positive in both directions.
            # Test a spent stride and a renewed one facing left as well.
            for direction,delay in [("LEFT",12),("LEFT",15)]+[("RIGHT",d) for d in range(8,16)]:
                left = direction == "LEFT"
                run = 12 if robin or left else 10
                # Stop before Batman's next idle update at 79 or 82.
                release = 48 if left and not robin else 49
                def inputs(jump,strike):
                    return ([f"1 view {direction}"]*run + [f"1 view {direction} "+jump]*delay +
                            ["1 view "+strike]*6 + ["1 view"]*release)
                tape,frames = replay_cart.decode_tape(replay_cart.BOOT+steps+inputs("C","D"))
                data = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,
                                      env=env,capture_output=True,check=True).stdout
                size = replay_cart.SNAPSHOT
                assert len(data)==size*len(frames)
                expected,reference = [],[]
                boxes = set()
                for i in range(len(frames)):
                    ram = data[i*size+32000:(i+1)*size]
                    record(expected,i,ram[0xcc],*unpack_from(">HH",ram,0x2b0))
                    image(reference,i,np.frombuffer(data,"u1",32000,i*size).reshape(160,200))
                    if ram[0xcc]==10:
                        assert ram[0x289]==3
                        boxes.add(unpack_from(">4H",ram,0x28a))
                        if delay==12:
                            assert ram[0x21b]==0
                assert len(boxes)==1,(robin,delay,boxes)
                end = 50 if left else 100 if robin else 98
                if delay==12 and not left:
                    path = [(52,end-d) for d in (12,8,4,0)]+[(p,end) for p in (10,55,54,1)]
                    assert len(reference)==(27 if robin else 24)
                ref = edges(expected)
                assert [row[1] for row in ref] in ([52,10,55,54,1],[52,10,54,1])
                assert ref[-1][2]==end+(-16 if left else 16)*(delay>=(13 if robin else 14))
                start = frames[0][0]-1668
                for name,rom,lut in builds:
                    actual,images = [],[]
                    anchors = set()
                    case = (name,robin,direction,delay)
                    def observe(n,memory):
                        if n<start:
                            return
                        base = memory[0x03000000]
                        if n==start:
                            marker = pack("<4i",70,116 if robin else 109,0,0)
                            raw = ctypes.string_at(base,0x7e00)
                            assert raw.count(marker)==1
                            observe.offset = raw.index(marker)
                        st = (ctypes.c_int*574).from_address(base+observe.offset)
                        if st[4]==10:
                            assert st[2] == left, case
                            anchors.add((st[572],st[573]))
                        record(actual,n-start,st[4],st[0]+st[3],st[1]+st[7])
                    def capture(n,video):
                        if n>=start:
                            lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                            image(images,n-start,lut[lcd])
                    mgba.run(rom,["220 input","5 input A","75 input"]+steps+inputs("A","B"),
                             probe=observe,video_probe=capture)
                    # Pose 10, cartridge attack tables at 23:9E03 and 23:9E3A.
                    width,dy = (32,-14) if robin else (30,-4)
                    if left:
                        anchors = {(x-width,y) for x,y in anchors}
                    assert {(x,x+width,y+dy,y+16) for x,y in anchors}==boxes,(case,anchors,boxes)
                    result = edges(actual)
                    assert [row[1] for row in ref]==[row[1] for row in result],(case,ref,result)
                    for a,b in zip(ref[2:],result[2:]):
                        assert a[2:]==b[2:] and abs(a[0]-b[0])<=2,(case,a,b)
                    if delay==12 and not left:
                        for trace in (expected,actual):
                            xy = [(p,x) for _,p,x,y in trace]
                            assert [pt for j,pt in enumerate(xy) if not j or pt!=xy[j-1]]==path
                    # Batman's first GBA frame precedes the initial cartridge image.
                    # At delay 8 one more idle image arrives at the very end.
                    start_image = int(not robin)
                    assert len(images)==len(reference)+start_image+int(not robin and delay==8),(case,len(images),len(reference))
                    for (a,x),(b,y) in zip(reference,images[start_image:]):
                        assert x==y and abs(a-b)<=1,(case,a,b)
                    print(case,"kick Y",ref[1][3],result[1][3],"landing",result[-1])
    finally:
        rmtree(stage)


def check_walk(builds):
    """Compare 21:71B7, 7336 and 7264 with the cartridge on the first street."""
    stage = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    routes = [
        ("run",[("RIGHT",10),("RIGHT DOWN",30)],(15,16)),
        ("down-jump",[("RIGHT",10),("RIGHT DOWN C",30)],(15,16)),
        ("crouch",[("DOWN",8),("DOWN RIGHT",12)],(8,8)),
        ("turn",[("DOWN",8),("DOWN LEFT",12),("DOWN",5),("DOWN LEFT",18)],(11,11)),
        ("strike",[("RIGHT",10),("RIGHT DOWN",8),("RIGHT DOWN D",8)],(11,11)),
        ("stop",[("RIGHT",10),("RIGHT DOWN",8),("DOWN",8)],(9,9)),
        ("diagonal",[("RIGHT DOWN",15)],(3,3)),
    ]
    def record(images,t,lcd):
        area = lcd[78:152,26:128].tobytes()
        if not images or images[-1][1]!=area:
            images.append((t,area))
    try:
        exe,bios,game = replay_cart.prepare_capture(stage,False,None)
        env = {k:v for k,v in os.environ.items() if not k.startswith("INDY_")}
        for robin in (False,True):
            steps = street_start(robin)
            for route,seq,counts in routes:
                tail = [f"1 view {key}" for key,count in seq for _ in range(count)]+["1 view"]*25
                tape,frames = replay_cart.decode_tape(replay_cart.BOOT+steps+tail)
                data = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,
                                      env=env,capture_output=True,check=True).stdout
                size = replay_cart.SNAPSHOT
                assert len(data)==size*len(frames)
                expected = []
                for i in range(len(frames)):
                    record(expected,i,np.frombuffer(data,"u1",32000,i*size).reshape(160,200))
                assert len(expected)==counts[robin], (robin,route,len(expected))
                ram = data[len(data)-size+32000:]
                target = (*unpack_from(">HH",ram,0x2b0),int(bool(ram[0xcf]&4)))
                start,end = frames[0][0]-1668,frames[-1][0]-1668
                for name,rom,lut in builds:
                    actual = []
                    case = (name,robin,route)
                    def observe(n,memory):
                        if n==start:
                            marker = pack("<4i",70,116 if robin else 109,0,0)
                            raw = ctypes.string_at(memory[0x03000000],0x7e00)
                            assert raw.count(marker)==1
                            observe.offset = raw.index(marker)
                        if n==end:
                            st = (ctypes.c_int*9).from_address(memory[0x03000000]+observe.offset)
                            pos = (st[0]+st[3],st[1]+st[7],st[2])
                            assert pos==target, (case,pos,target)
                    def capture(n,video):
                        if start<=n<=end:
                            lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                            record(actual,n-start,lut[lcd])
                    gba = [line[:-1]+"B" if line.endswith(" D") else line.replace(" C"," A") for line in tail]
                    mgba.run(rom,["220 input","5 input A","75 input"]+steps+gba,
                             probe=observe,video_probe=capture)
                    assert len(actual)==len(expected), (case,len(actual),len(expected))
                    for (a,x),(b,y) in zip(expected,actual):
                        assert x==y and abs(a-b)<=3, (case,a,b)
                print("Robin" if robin else "Batman",route,target,len(expected),"LCD states matched")
    finally:
        rmtree(stage)


def check_combat(builds,stance=False):
    """Compare 21:6116 selection, action order and ammunition with the cartridge."""
    stage = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    # Cartridge notation. A selects, B uses, C jumps and D strikes.
    activate = [("A",6),("",15),("B",6),("",10),("A",6)]
    routes = [
        # Two separate edges may land between consecutive actor ticks.
        ("double-use",0,[("",1),("A",1),("",1),("A",1),("",1),("B",6)],(50,57,58)),
        ("double-select",0,[("",2),("A",1),("",1),("A",1)],(53,)),
        ("select-use",0,[("A B",6)],(53,)),
        ("select-jump",0,[("A C",6)],(53,)),
        ("select-punch",0,[("A D",6)],(53,)),
        ("first-select",0,[("A",1),("A B",6)],(28,)),
        ("first-use",0,[("",1),("B",1),("A B",6)],(50,57)),
        ("jump",0,[("C",6),("",10),("A",6)],(11,12)),
        ("punch",0,[("D",6),("",4),("A",6)],(4,5,6)),
        ("throw",0,[("B",6),("",25),("A",6)],(50,57,58)),
        ("hook",0,activate,(28,29)),
        ("cape",2,activate,(99,)),
    ]

    def events(rows,column):
        return [(i,r[column]) for i,r in enumerate(rows) if not i or rows[i-1][column]!=r[column]]

    try:
        exe,bios,game = replay_cart.prepare_capture(stage,False,None)
        env = {k:v for k,v in os.environ.items() if not k.startswith("INDY_")}
        for robin in (False,True):
            if stance:
                # The first natural hit lands later on Robin. The first
                # standing frame in the port is 145 or 181 respectively.
                recovered = 181 if robin else 145
                routes = [
                    ("crouch",0,[("DOWN",10),("DOWN B",5)],(23,50,57,58)),
                    ("rise",0,[("DOWN",6),("B",6)],(23,50,57,58)),
                    ("low",0,[("DOWN",8),("DOWN D",6),("DOWN B",5)],(23,48,23,50,57,58)),
                    ("crouch-hook",0,[("A",5),("",3),("DOWN",10),("DOWN B",6)],(23,28,29)),
                    ("jump-block",0,[("C",5),("",3),("B",6)],(11,12)),
                    ("punch-block",0,[("D",5),("",3),("B",6)],(4,5,6)),
                    ("hit-block",0,[("",recovered-10),("B",5)],(36,1,2)),
                ]
                for key,actions in zip("ABCD",[(2,3),(50,57,58),(11,12),(4,5,6)]):
                    routes.append(("recover-"+key,0,[("",recovered),(key,5)],(36,1,*actions)))
            for route,row,seq,poses in routes:
                steps = ["5 input A","100 input"]
                if robin:
                    steps += ["5 input RIGHT","190 input"]
                steps += ["5 input A","35 input"]+["5 input DOWN","25 input"]*row
                steps += ["5 input A","25 input"]+["5 input DOWN","25 input"]*(5-row)
                steps += ["5 input A","295 view"]
                tail = [f"1 view {key}" for key,count in seq for _ in range(count)]+["1 view"]*25
                tape,frames = replay_cart.decode_tape(replay_cart.BOOT+steps+tail)
                data = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,
                                      env=env,capture_output=True,check=True).stdout
                size = replay_cart.SNAPSHOT
                assert len(data)==len(frames)*size
                original = []
                for i in range(len(frames)):
                    ram = data[i*size+32000:(i+1)*size]
                    original.append((ram[0x216],ram[0xcc],ram[0x208]&31))
                hud = np.frombuffer(data,"u1",32000,len(data)-size).reshape(160,200)[10:24,85:116]
                start,end = frames[0][0]-1668,frames[-1][0]-1668
                mapping = dict(zip("ABCD","LRAB"))
                gba = [" ".join(mapping.get(k,k) for k in line.split()) for line in tail]
                # Compare the visible release separately from the earlier
                # pose write to CC. The projectile exits this region to the right.
                def record(images,t,lcd):
                    area = lcd[64:156,43:110]
                    if not images or not np.array_equal(area,images[-1][1]):
                        images.append((t,area.copy()))
                reference = []
                pose_count = {"double-use":4,"crouch":5,"low":7}.get(route)
                if pose_count:
                    for i in range(len(frames)):
                        record(reference,i,np.frombuffer(data,"u1",32000,i*size).reshape(160,200))
                    assert len(reference)==pose_count
                for name,rom,lut in builds:
                    images = []
                    case = (name,robin,route)
                    actual,icons = [],[]
                    # A moving guard shows through transparent icon pixels
                    # after contact. Compare the whole region within the
                    # measured guard lag, keeping every earlier route exact.
                    lag = 3 if route.startswith("recover-") or route=="hit-block" else 0
                    def observe(n,memory):
                        if not start <= n <= end:
                            return
                        ram = memory[0x03000000]
                        if n == start:
                            marker = pack("<4i",70,116 if robin else 109,0,0)
                            raw = ctypes.string_at(ram,0x7e00)
                            assert raw.count(marker)==1
                            observe.offset = raw.index(marker)
                        st = (ctypes.c_int*191).from_address(ram+observe.offset)
                        actual.append((st[180],st[4],st[190]))
                    # Before the throw changes the ammo digits, compare
                    # every icon, including a hook visible for only three
                    # refreshes on Batman's double press.
                    def capture(n,video):
                        if not start <= n <= end+lag:
                            return
                        lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                        if reference:
                            record(images,n-start,lut[lcd])
                        if route=="double-select" or (route=="double-use" and n-start<=6) or (
                                route.startswith("select-") and n-start<=6):
                            src = np.frombuffer(data,"u1",32000,(n-start)*size).reshape(160,200)
                            icon = np.s_[10:24,85:116]
                            assert np.array_equal(lut[lcd[icon]],src[icon]), (case,"icon",n-start)
                        if n >= end:
                            icons.append(lut[lcd[10:24,85:116]])
                    mgba.run(rom,["220 input","5 input A","75 input"]+steps+gba+["1 view"]*lag,
                             probe=observe,video_probe=capture)
                    assert len(actual)==len(original)
                    assert len(images)==len(reference), (case,len(images))
                    for (a,x),(b,y) in zip(reference,images):
                        assert np.array_equal(x,y) and abs(a-b)<=3, (case,"throw LCD",a,b)
                    for col in (0,2):
                        expected,seen = events(original,col),events(actual,col)
                        assert len(expected)==len(seen), (case,expected,seen)
                        for (a,x),(b,y) in zip(expected,seen):
                            assert x==y and abs(a-b)<=(0 if col==0 else 4), (case,expected,seen)
                    for rows in (original,actual):
                        actions = [v for _,v in events(rows,1)]
                        assert actions[0]==53
                        if poses==(53,):
                            assert actions==[53], (case,actions)
                        else:
                            assert tuple(actions[1:1+len(poses)])==poses, (case,actions)
                    assert len(icons)==1+lag and any(np.array_equal(i,hud) for i in icons), (case,"HUD")
                print("Robin" if robin else "Batman",route,"selection, action, ammo and icon matched")
    finally:
        rmtree(stage)


def run(builds, robin, mode):
    vault = mode in ("ice","blades")
    start = 2624+195*robin
    def route(gba):
        jump, cycle, use = ("A","L","R") if gba else ("C","A","B")
        inputs = [(90,""),(5,use),(40,""),(5,use),(160,"")]
        if mode == "swap":
            inputs = [(5,use),(10,""),(6,cycle),(5,""),(6,use),(25,"")]
        if vault:
            inputs = [(4,cycle),(4,""),(4,use if mode=="blades" else ""),(4,""),(15,"RIGHT"),(70,"")]
        steps = equipment(robin)
        if vault:
            steps += ["36 input","6 input "+jump,"221 input"]
        return steps+["1 sample "+key for duration,key in inputs for _ in range(duration)]

    original = {}
    folder = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        replay_cart.replay(route(False),folder,vault=vault)
        for file in sorted(folder.glob("*-sample.ram")):
            r = file.read_bytes()
            n = int(file.name[:6])
            original[n] = (unpack_from(">H",r,0x2b0)[0],r[0xcc],r[0x216],r[0x2c0])
        if not vault:
            pic = start+(8 if mode=="swap" else 100)
            with Image.open(folder/f"{pic:06}-sample.png") as screen:
                reference = np.asarray(screen).copy()
    finally:
        if folder.exists():
            rmtree(folder)

    for name, rom, lut in builds:
        offset = None
        actual = {}
        def observe(frame,memory):
            nonlocal offset
            n = frame+1668
            if n < start-8:
                return
            base = memory[0x03000000]
            if offset is None:
                marker = pack("<5i",70,116 if robin else 109,0,0,53)
                data = ctypes.string_at(base,0x7e00)
                assert data.count(marker)==1
                offset = data.index(marker)
            st = (ctypes.c_int*238).from_address(base+offset)
            if vault and n == start+61:
                # Match replay_cart.vault_diagnostic just before the exit check.
                assert st[4] == 12
                st[237],st[3],st[1] = 3,3152-st[0],396-st[7]
            if n >= min(original):
                assert st[237] == (4 if vault else 0)
                actual[n] = (st[0],st[4],st[180],st[182])

        def capture(frame,video):
            if not vault and frame+1668 == pic:
                lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
                assert np.array_equal(lcd[:25],reference[:25])
                # The approaching guard can enter the right side of the crop.
                edge = 94 if mode=="cape" else 100
                assert np.array_equal(lcd[47:150,41:edge],reference[47:150,41:edge])

        mgba.run(rom,["220 input","5 input A","75 input"]+route(True),probe=observe,video_probe=capture)
        assert actual.keys() == original.keys()
        if vault:
            for data in (original,actual):
                stop = next(n for n,s in data.items() if s[1]==1 and data[n-1][1]==17)
                end = 122 if mode=="ice" else 82
                assert data[stop-1][0] == 82
                assert data[max(data)][0] == end and data[stop][2] == 4
                positions = sorted({s[0] for n,s in data.items() if n>=stop})
                assert positions == list(range(84 if mode=="ice" else 82,end+1,2))
                assert data[max(data)][3] == (20 if mode=="ice" else 19)
        else:
            spans = []
            for data in (original,actual):
                phases = [n for n,s in data.items() if s[1]==99]
                assert phases == list(range(min(phases),max(phases)+1))
                assert all(data[n][3]==20 and data[n][0]==70 for n in phases)
                assert data[max(phases)+1][1]==1
                if mode=="swap":
                    assert data[max(phases)][2]==4 and 25<=len(phases)<=28
                else:
                    assert 119<=len(phases)<=123 and data[max(data)][3]==19
                spans.append((min(phases),len(phases)))
            assert all(abs(a-b)<=3 for a,b in zip(*spans)),spans
            if mode=="cape":
                # The type 2 guard samples 0112 at 26:6B54 before
                # activation. Restarting its clock delays contact by 27 frames.
                hits = [next(n for n,s in data.items() if s[3]<20) for data in (original,actual)]
                assert hits == ([3044,3049] if robin else [2857,2857]),hits
        print(name,"Robin" if robin else "Batman",mode,end if vault else spans)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--matrix", type=Path)
    parser.add_argument("--icon-sweep",action="store_true",help="Measure repeated HUD changes at eleven offsets")
    parser.add_argument("--walk",action="store_true",help="Compare crouching steps, turns and a low strike")
    parser.add_argument("--stride",action="store_true",help="Compare running kick travel and landing")
    parser.add_argument("--stance",action="store_true",help="Check crouch items and the first action after a hit")
    parser.add_argument("--combat",action="store_true",help="Compare combat item selection and button priority")
    parser.add_argument("--single",action="store_true",help="Check each single selection and its automatic partner")
    parser.add_argument("--flash-sweep", action="store_true",
                        help="Measure the opening Start flash at 14 selection delays on the original palette")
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
    if args.icon_sweep:
        check_icon_sweep(builds[0])
        raise SystemExit
    if args.stride:
        check_stride(builds)
        raise SystemExit
    if args.walk:
        check_walk(builds)
        raise SystemExit
    if args.combat or args.stance:
        check_combat(builds,args.stance)
        raise SystemExit
    if args.single:
        check_single(builds)
        raise SystemExit
    if args.flash_sweep:
        waits = (0,1,7,12,13,14,15,16,17,20,30,60,100,150)
        results = [sum(check_start(builds[:1],r,s,d) for d in waits)
                   for r in (False,True) for s in (False,True)]
        print("Differing frames by hero and loadout",results,"total",sum(results))
        assert sum(results) <= 144
        raise SystemExit
    for robin in (False,True):
        for selected in (False,True):
            check_start(builds,robin,selected)
        for mode in ("cape","swap","ice","blades"):
            run(builds,robin,mode)
