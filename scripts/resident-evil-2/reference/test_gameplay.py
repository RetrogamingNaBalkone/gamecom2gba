"""Exercise the inventory and first checkpoint in the mGBA libretro core using buttons."""
import argparse
import ctypes
import hashlib
import os
import struct
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"scripts/duke3d"))
from test_preview import render,unpack_colors
sys.path.insert(0,str(ROOT/"scripts/resident-evil-2"))
from test_port import PALETTE

A,B,SELECT,START,UP,DOWN,LEFT,RIGHT,L,R=8,0,2,3,4,5,6,7,10,11  # libretro ids

NEW_GAME=[(900,906,A),(940,946,A)]


def lcd(pixels,x,y,w,h):
    shades=bytes(PALETTE[pixels[row*240+col+20]] for row in range(y,y+h) for col in range(x,x+w))
    return hashlib.sha256(shades).hexdigest()


def patch_record(memory,signature,values):
    base=memory[0x02000000]
    image=ctypes.string_at(base,262144)
    signature=struct.pack("<"+"I"*len(signature),*signature)
    assert image.count(signature)==1
    raw=struct.pack("<"+"I"*len(values),*(value&0xffffffff for value in values))
    address=base+image.index(signature)
    ctypes.memmove(address,raw,len(raw))
    return address


def depth_walk(core,rom):
    # SHA-256 prefixes of Tigerbyte LCD crops around Leon on the first street.
    # Each group follows the two intermediate poses and the landing pose.
    start=[(2092,2100,A),(2197,2200,A)]
    cases=[
        ([(2245,2375,DOWN),(2420,2590,UP)], {
            2255:"c089888733a2e3a1", 2272:"7efe952fe2f4671a", 2288:"562cef7c45447855",
            2322:"af47a34e8fb8eba1", 2340:"06f61fed935511bd", 2358:"6fefaed936e85c86",
            2440:"cb99a92ef832047a", 2458:"f8af22a1f22b3e53", 2473:"562cef7c45447855",
            2505:"1dc9e577375e82c8", 2522:"bb9d8d2630839f31", 2538:"111f1cc66d1f48db"}),
        ([(2245,2285,LEFT),(2285,2310,UP),(2420,2578,DOWN)], {
            2312:"613a140899e63fe0", 2327:"67471a57266e1906", 2344:"03bee9857b8878e6",
            2431:"0719f5c13ae7c3b3", 2448:"d6a7d7f80c51c874", 2465:"f4f41809bc2f42bc"})]
    for tape,expected in cases:
        observed={}
        def pixels(frame,ptr,pitch,step):
            if frame in expected:
                raw=b"".join(ctypes.string_at(ptr+y*pitch+108*step,27*step) for y in range(40,159))
                shades=bytes(PALETTE[c] for c in unpack_colors(raw,1 if step==4 else 2))
                observed[frame]=hashlib.sha256(shades).hexdigest()[:16]
        render(core,rom,walk=start+tape,final_frame=max(expected),pixel_probe=pixels)
        assert observed==expected,(observed,expected)
    print("Leon matched all 18 depth-walk pose crops in both facings")


def actor_poses(core,rom):
    # Controlled first-street states, in the same room and at the same
    # coordinates as the Tigerbyte probes. Positions below are logical X/Y.
    cases=[
        ("back right",100,2,(DOWN,B),[(0x62,1,92,155),(0x62,2,82,155),(0x62,3,72,155)]),
        ("back left",100,6,(DOWN,),[(0x63,1,110,155),(0x63,2,118,155),(0x63,3,128,155)]),
        ("hurt walk",60,2,(UP,B),[(10,1,100,155),(10,0,100,155),(0x64,1,108,155),(0x64,2,111,155)]),
        ("hurt back",30,6,(DOWN,),[(0x16,1,100,155),(0x16,0,100,155),(0x67,1,108,155),(0x67,2,111,155)]),
        ("knife",100,2,(R,),[(0x3a,1,100,155),(0x3a,2,100,155),(0x22,0,100,155)]),
        ("zombie out",100,4,(),[(15,1,60,123),(15,2,60,123),(15,3,56,155),(9,0,56,155)]),
        ("zombie in",100,4,(),[(14,1,60,155),(14,2,60,155),(14,3,64,123)]),
        ("licker in",100,4,(),[(14,1,119,123),(14,2,119,123),
            (19,0,119,123),(19,1,119,123),(19,2,119,123),(19,3,117,97)]),
        ("licker out",100,4,(),[(16,1,100,97),(28,0,100,97),
            (28,1,100,97),(28,2,100,97),(28,3,100,123)])]
    # LCD crop hashes from the same Tigerbyte states.
    crops={
        "back right":{(0x62,1):"72dbac0e4fd6c47a"},
        "back left":{(0x63,1):"27d4ac684a4b4e14"},
        "hurt walk":{(0x64,1):"a6e211c8ce4165ec",(10,1):"2b513529f64d227d",(10,0):"aaba64ee2616d585"},
        "hurt back":{(0x67,1):"89cc13215181566e",(0x16,1):"bbc584085e96a587",(0x16,0):"eb2111720e618695"},
        "knife":{(0x22,0):"78078cf5f5ce83c0"},
        "zombie out":{(15,1):"d12c741ea8c3fce9",(15,2):"22bec6bbd7b136d9",(15,3):"e5577f821cc5f175"},
        "zombie in":{(14,1):"1f64040f5d305d86",(14,2):"dda672abfc3758f6",(14,3):"a2120552deeed6e6"}}
    for name,hp,facing,buttons,expected in cases:
        zombie=name.startswith("zombie")
        licker=name.startswith("licker")
        progress=Progress(bytes.fromhex("01 03 07 00 00 00 01"))
        observed=[]
        remaining=dict(crops.get(name,{}))
        def pixels(frame,ptr,pitch,step):
            if not observed:return
            action=observed[-1][:2]
            if action not in remaining:return
            x,y,width,height=(42,36,41,122) if zombie else (observed[-1][2]-16,48,33,110)
            raw=b"".join(ctypes.string_at(ptr+row*pitch+(20+x)*step,width*step) for row in range(y,y+height))
            shades=bytes(PALETTE[c] for c in unpack_colors(raw,1 if step==4 else 2))
            if hashlib.sha256(shades).hexdigest()[:16]==remaining[action]:
                del remaining[action]
        def probe(frame,memory):
            if frame<2244:return
            if frame==2244:
                plane=int(licker)+int(name=="licker in")
                y=(155,123,97)
                patch_record(memory,(2,4,0,4,0,100,155,100),(2,facing,plane,facing,0,117 if licker else 100,y[plane],hp))
                enemy=(0,)
                if zombie:
                    inward=name=="zombie in"
                    enemy=(1,0 if inward else 4,int(inward),14 if inward else 15,0,60,155 if inward else 123,25)
                if licker:
                    enemy=(10,2,3-plane,8,4,100,y[3-plane],110)
                    # Isolate the perspective sequence from the independently
                    # tested contact sensor (otherwise it may interrupt it).
                    assert progress.read(memory) is not None
                    ctypes.c_uint8.from_address(progress.address+0xd2).value=255
                patch_record(memory,(1,0,0,16),enemy)
                if name=="knife":patch_record(memory,(18,45,0),(0,63,1))
            ram=progress.read(memory)
            if ram is None or frame<2247:return
            offset=0x219 if zombie or licker else 0x234
            x,y,action,phase=ram[offset:offset+4]
            pose=(action,phase,x,y)
            if not observed or observed[-1]!=pose:observed.append(pose)
        tape=[(2092,2100,A),(2197,2200,A)]+[(2272,2370,k) for k in buttons]
        render(core,rom,walk=tape,final_frame=2360,video_probe=probe,pixel_probe=pixels)
        assert not remaining,(name,remaining)
        assert any(observed[i:i+len(expected)]==expected for i in range(len(observed))), (name,observed)
    print("Checked backing up, injuries, knife stances, zombie steps and Licker jumps")


def menus(core,rom,bios_font=False):
    # Tigerbyte LCD crops, with the GBA underline in the two confirmation crops.
    checks=[
        ("map", [UP,LEFT,A], (0,21,200,139), "9bd7c123f917f52fc0d4134851dc890272e0fa90ecdd03a14cae9b671d389955"),
        ("handgun check", [A,DOWN,A], (2,101,130,44), "5904b8977b7db3f83775ba7a2a71b6231f4ad269cf9494226ea55ec764040b14"),
        ("equipment confirmation YES", [RIGHT,A,A,A], (87,146,42,9), "aa320117b98e8cd664d86f52ed2f7768c410ad5f09e67a0df6ffed2a8eb3ae88"),
        ("equipment confirmation NO", [RIGHT,A,A,A,RIGHT], (87,146,42,9), "543169338d98267f5fb634893d15f3848fffd2043e885dbd673e690d144d62ad"),
        ("equipped knife", [RIGHT,A,A,A,A], (106,15,45,27), "a870b409490d7350523fc9b0fac518b0b3307554960117ad6a215f55b4b89eb3"),
        ("ammunition", [DOWN,A], (31,51,74,40), "d9d7a54224a7482ed3ceda99ea327421bee4c697faa5c3040604171eeec6e8a2"),
    ]
    files=[UP,LEFT,LEFT,A]
    # The framed list is new to the GBA port. Check both fonts and selection at
    # each end of the list, or after returning from a document.
    file_list,file12,exit_row=(
        ("2c5cf15da4b61ab41a45200b5949e2f1623edd069204687d420db7abdfbdc9e8",
         "9e445ea6069bbe3183bacdc17620e2b3623d4531ac8c88a414eba44015eab1ff",
         "914b2a2527276a7b00359c0cd017d6cbb590374986190f40f4a79f27f6b9620e")
        if bios_font else
        ("21b4ad7ee1be33c9af7d8043cbff78358a52126fd7fe7910f6da2ae44b2b7487",
         "2ef00855eae2b5adfe38c56074846f13e0b1ed9fe1dd722f45d7264cf7fffb1a",
         "99c5043fefb121f8c7dd51092f99c2337e0a968582734579b6b1319943fa7154"))
    checks.extend([
        ("file list", files, (0,0,200,160), file_list),
        ("file 12 selected", files+[DOWN]*11, (0,0,200,160), file12),
        ("file 12 after reading", files+[DOWN]*11+[A,B], (0,0,200,160), file12),
        ("file exit selected", files+[DOWN]*12, (0,0,200,160), exit_row),
        ("return to inventory", files+[DOWN]*12+[A], (69,0,31,14),
         "7c051d5980dd052695b3463e461aa8e4127cc5c6dda7fd6905c80af2e27e4ac7"),
    ])
    if bios_font:
        document_hashes = (
            "eb14f06513db9d11488475af9f985851a94034f0fa2b9e411564384a7d584e82",
            "db3504d813fedfd41e7038958e7ceb2734dcaad7119449c68813c50431b8686b",
            "0fc4a65713644f57ae9fa2e9cdb56fd08d55a5212ad83b929d3be8846a0ef337",
            "1a866ca4009d09de479ffdcae296f4e2d1a9e68ee93a63b6534cc99531b93f54",
            "09badf3da267bb4fac16d0e603425001ff4e8678181dff5528f636f2cb6edd22",
            "44d2c4c17fc66ac809dc8f23aa3d55400c17e4b653284922a18fb695304b185a",
            "4da01636cdba73458577328fbbd92a548b814778fa60c444905ca7de3fc97996",
            "22a8b6d09c51d1c2a77b3a2043657fd87f1a87e12d67e1b18dcf3dd02b5cce73",
            "ecf9f4006b40b22e66a32083c999668a15a054b236cc5a75dd3b1b5c967b7fe1",
            "a0b1a144c3122dab3ce2929ca42e615d48b119865949ee0b4fc3baa3c4cca1b6",
            "98765799958eb729297c29736901db95074f84d7ebee0ee8469df10b56aa744d",
            "d2cfbf3a73b5998bb48cf9c5bde7ad60fc5424d3f5f75579895beba29b6200f4",
        )
        for i,digest in enumerate(document_hashes):
            checks.append((f"file {i+1} first page",files+[DOWN]*i+[A],(0,0,200,160),digest))
    for name,buttons,crop,expected in checks:
        tape=NEW_GAME+[(1000,1006,START)]
        f=1040
        for button in buttons:
            tape.append((f,f+5,button));f+=20
        # Opening the list and moving the highlight must respond promptly.
        if name in ("file list","file 12 selected","file exit selected"):
            f=tape[-1][0]+2
        got=lcd(render(core,rom,walk=tape,final_frame=f),*crop)
        assert got==expected,(name,got,expected)
        print("LCD crop matched:",name)


# Plane and facing from the normal police-save.txt cartridge route. For doors
# the interval is a valid interaction range. Movement edges just need a heading.
# Rows are source area/camera, facing, depth, and optional door X interval.
WAYPOINTS={
    (0,0):(6,0), (0,1):(6,0), (0,2):(4,0), (0,3):(2,2,89,95),
    (0,4):(4,0), (0,5):(0,2,101,137), (0,6):(4,0), (0,7):(0,2,110,137),
    (0,9):(4,0), (0,10):(0,2,56,89), (0,12):(4,0), (0,13):(0,2,2,197),
    (0,14):(6,1), (0,15):(0,2), (0,16):(2,2,146,155), (0,17):(2,1),
    (0,18):(0,2,122,137), (0,19):(2,2), (0,20):(0,2,125,158), (0,21):(4,0),
    (0,22):(2,2,101,110), (0,23):(2,2), (0,24):(2,2), (0,25):(2,2),
    (0,26):(0,2,110,158), (0,27):(2,0), (0,30):(2,0), (0,31):(0,2,131,167),
    (1,1):(2,0), (1,2):(6,2), (1,5):(6,1)
}


class Progress:
    def __init__(self,signature):
        self.address=None
        self.signature=signature

    def read(self,memory):
        address=memory.get(0x02000000)
        if address is None: return None
        if self.address is None:
            image=ctypes.string_at(address,262144)
            pos=image.find(self.signature)
            if pos<0:return None
            if image.find(self.signature,pos+1)>=0:return None
            self.address=address+pos-0x262
        return ctypes.string_at(self.address,0x29c)


def zombie_combat(core,rom):
    start=[(2092,2100,A),(2197,2200,A)]
    for case in ("rise","edge","offscreen","grab","shot"):
        progress=Progress(bytes.fromhex("01 03 07 00 00 00 01"))
        states=[]
        right=set()
        injected=False

        def probe(frame,memory):
            nonlocal injected
            if frame<2244:return
            ram=progress.read(memory)
            assert ram is not None
            if frame==2244:
                enemy=(1,2,0,0x19,0,60,155,7,0,0)
                if case=="edge":enemy=(1,2,0,0x26,0,5,155,7,0,8)
                if case=="offscreen":enemy=(1,2,0,0x19,0,-4,155,0,0,0)
                if case in ("grab","shot"):enemy=(0,)
                patch_record(memory,(1,0,0,16),enemy)
                if case in ("rise","offscreen"):
                    ctypes.c_uint8.from_address(progress.address+0xc3).value=ram[0xc3]|0x20
                if case in ("edge","grab","shot"):
                    patch_record(memory,(2,4,0,4,0,100,155,100),(2,6,0,6,0,100,155,100))
                return
            if case in ("grab","shot") and not injected and ram[0x236:0x238]==bytes([0x4e,1]):
                patch_record(memory,(0,0,0,16),
                             (1,2,0,0x15,0,75 if case=="grab" else 45,155,25,0,0))
                injected=True
            state=tuple(ram[i] for i in (0x219,0x21b,0x21c,0x21d,0x236,0x237,0x295))
            if not states or states[-1][1]!=state:states.append((frame,state))

        def pixels(frame,ptr,pitch,step):
            if (case in ("edge","offscreen") and 2260<=frame<=2520) or frame==2243:
                right.add(b"".join(ctypes.string_at(ptr+row*pitch+190*step,30*step)
                                   for row in range(70,156)))

        tape=start+([(2250,2254,R),(2330,2338,A)] if case in ("edge","grab","shot") else [])
        render(core,rom,walk=tape,final_frame=3700 if case=="rise" else 2520,
               video_probe=probe,pixel_probe=pixels)
        if case=="rise":
            poses=[state[1:3] for _,state in states]
            first=poses.index((0x3b,0))
            rise=[]
            for action,phase in poses[first:]:
                if action!=0x3b:break
                if not rise or rise[-1]!=phase:rise.append(phase)
            assert rise==[0,1,2,3,4],rise
        elif case in ("edge","offscreen"):
            assert len(right)==1,(case,len(right))
            if case=="edge":
                pushed=list(dict.fromkeys(state[0] for _,state in states if state[1]==0x26))
                assert pushed==[5,1,0],states
                assert any(state[:4]==(0,0x46,0,0) for _,state in states),states
        elif case=="grab":
            attack=next(f for f,s in states if s[1]==0x24 and s[4:6]==(0x4e,1))
            grabbed=next(f for f,s in states if s[4:6]==(0x6f,1))
            assert attack<grabbed and not any(s[4:6]==(0x4e,2) for _,s in states),states
            assert states[-1][1][-1]==18,states
        else:
            phases=list(dict.fromkeys(s[5] for _,s in states if s[4]==0x4e))
            assert phases==[1,2,3],states
            assert states[-1][1][-1]==17 and min(s[3] for _,s in states[1:])==19,states
    print("Checked zombie recovery, push and death at the left edge, and handgun shots with and without a grab")


def combine_navigation(core,rom):
    tape=NEW_GAME+[(1000,1006,START)]
    buttons=[DOWN,UP,DOWN,A,A,DOWN,A,UP,DOWN,RIGHT,UP,LEFT,A,START]
    for index,key in enumerate(buttons):
        frame=1040+20*index
        tape.append((frame,frame+5,key))
    expected={0:(158,79),1:(158,48),6:(158,79),7:(158,48),
              8:(158,79),9:(188,79),10:(188,48),11:(158,48)}
    checks={1047+20*index:position for index,position in expected.items()}
    seen={}
    ammunition=None
    counts=None

    def probe(frame,memory):
        nonlocal ammunition,counts
        if frame==980:
            ammunition=patch_record(memory,(18,45,0),(12,45,0))
        if frame in checks:
            y,x,tile=struct.unpack("<3H",ctypes.string_at(memory[0x07000000],6))
            seen[frame]=(x&511,y&255,tile&1023)
        if frame==1340:
            counts=struct.unpack("<2I",ctypes.string_at(ammunition,8))

    render(core,rom,walk=tape,final_frame=1340,video_probe=probe)
    assert seen=={frame:(*position,768) for frame,position in checks.items()},(seen,checks)
    assert counts==(18,39),counts
    print("Checked matching item grid navigation and handgun reload via Combine")


def inventory_pause(core,rom):
    progress=Progress(bytes.fromhex("01 03 07 00 00 00 01"))
    states={}
    firing=set()
    def observe(frame,memory):
        if frame in (1020,1200,1375,1470):
            states[frame]=progress.read(memory)
        if 1300<=frame<=1470 and 0x48<=progress.read(memory)[0x236]<0x50:
            firing.add(1300 if frame<1390 else 1390)

    tape=NEW_GAME+[(1000,1006,START),(1040,1150,L),(1220,1226,START),
                   (1250,1255,R),(1300,1310,A),(1390,1400,A)]
    for i,key in enumerate([B]*5+[SELECT,B]):
        tape.append((1050+12*i,1055+12*i,key))
    render(core,rom,walk=tape,final_frame=1470,video_probe=observe)
    opened,waiting,first,second=(states[f] for f in (1020,1200,1375,1470))
    assert opened[0xd7:0xdb]==waiting[0xd7:0xdb]
    assert opened[0x208:0x241]==waiting[0x208:0x241]
    assert not opened[0xd6]&4 and waiting[0xd6]&4
    assert second[0xd7:0xdb]!=waiting[0xd7:0xdb]
    assert firing=={1300,1390} and all(0x18<=state[0x236]<0x20 for state in (first,second))
    assert first[0x295:0x297]==second[0x295:0x297]==bytes([1,45])
    print("Start froze and resumed play; the ammunition code kept one loaded round and all 45 in reserve")


def first_checkpoint(core,rom,shotgun=False):
    from campaign_shotgun import ShotgunExercise
    shotgun_run=ShotgunExercise() if shotgun else None
    start=2220
    tape={}
    def add(frame,duration,*keys):
        for n in range(frame,frame+duration):
            tape.setdefault(n,set()).update(keys)
    add(2092,8,A);add(start,3,A)
    turn=start+25
    add(turn,20,RIGHT)
    aim=turn+20
    add(aim,630,R)
    for i in range(12):add(aim+30+50*i,25,A)
    add(aim+630,260,UP,B)
    state=Progress(bytes.fromhex("01 03 07 00 00 00 01"))
    rooms=[]
    last_room=None;since=0;armed=True;last_action=-100
    checkpoint=None
    def control(frame,memory):
        nonlocal last_room,since,armed,last_action,checkpoint
        if frame<=start:return tape.get(frame,())
        data=state.read(memory)
        if data is None:return tape.get(frame,())
        room=tuple(data[0x208:0x20a]);facing,lane=divmod(data[0x233],16)
        x=data[0x234];action=data[0x236]
        if room!=last_room:
            rooms.append(room);last_room=room;since=frame
        assert frame-since<3000 and data[0x238],(frame,room,x,lane,facing,action,data[0x235],data[0x262:0x269].hex(),data[0x270],
            (shotgun_run.phase,shotgun_run.shots,shotgun_run.damage) if shotgun_run else None)
        if data[0xcc]==29 and data[0x298]==3:
            if checkpoint is None: checkpoint=(frame,data)
            if frame-checkpoint[0]>=20:return None
            return ()
        if frame<aim+830:return tape.get(frame,())
        if data[0x270]:return (A,) if frame%12<3 else ()
        if data[0x20b]&2:return ()
        if 0x6e<=action<=0x75:
            if shotgun_run is not None:shotgun_run.armed=False
            if frame%10==1:
                armed=False
                return (R,)
            return ()
        if action in (0x76,0x77):
            if shotgun_run is not None:shotgun_run.armed=False
            return ()
        def turn_to(target):
            return (RIGHT if (target-facing)%8<=4 else LEFT,)
        def walk(target,run=False):
            if target!=facing:return turn_to(target)
            return (UP,B) if run else (UP,)
        def interact():
            nonlocal armed,last_action
            if armed:
                if frame-last_action<12:return ()
                armed=False;last_action=frame
                return (R,)
            return (A,) if frame%24<8 else ()
        if shotgun_run is not None:
            keys=shotgun_run.opening(data,frame,walk,interact)
            if keys is not None:return keys
        if room==(1,4):
            if not data[0x298]:
                if lane and 140<x<177:return walk(4)
                if x<150:return walk(2)
                if x>171:return walk(6)
                if lane:return walk(4)
                return interact()
            if lane<2:return walk(0)
            if x<130:return walk(2)
            if x>=145:return walk(6)
            return turn_to(2) if facing!=2 else interact()
        assert room in WAYPOINTS,room
        d,depth,*window=WAYPOINTS[room]
        if room==(0,5) and data[0x290]&2 and lane==0:
            if x<149:return walk(2,True)
            if x>175:return walk(6)
            return interact()
        if room==(0,13) and lane==0 and x<76:return walk(2,True)
        if depth!=lane:return walk(0 if depth>lane else 4)
        if window:
            lo,hi=window
            if x<lo:return walk(2,lo-x>20)
            if x>hi:return walk(6,x-hi>20)
            return turn_to(d) if facing!=d else interact()
        return walk(d,True)
    save=bytearray()
    image=render(core,rom,final_frame=45000,controller=control,save=save)
    assert checkpoint and rooms[-1]==(1,4) and len(rooms)>=32,rooms
    data=checkpoint[1]
    assert data[0x298]==3 and 11 in data[0x262:0x268] and data[0x296]>=40, data[0x290:0x29c].hex()
    assert save[:4]==bytes([0xa5,ord('R'),ord('2'),1])
    if shotgun_run is not None:
        assert shotgun_run.shots>=2 and shotgun_run.damage and 2 in data[0x262:0x268], \
            (shotgun_run.phase,shotgun_run.shots,shotgun_run.damage,data[0x262:0x269].hex())
        print('Picked up the shotgun and damaged street enemies with it using ordinary controls')
    # Same TIME legend as the original typewriter. The six dynamic digits are
    # the session's actual elapsed time; independent routes can take different times.
    assert lcd(image,32,140,44,14)=="fe8798103fda7f9539e4db3fa5923af1fbc11dbc18326c8fba155f0287a26c13"
    print("Police typewriter reached at frame",checkpoint[0],"with TIME",
          "%02d:%02d:%02d"%tuple(data[0x284:0x287]))
    return save,data


def reload_checkpoint(core,rom,save,previous):
    progress=Progress(previous[0x262:0x269])
    loaded=[]
    def observe(frame,memory):
        if frame==2290:
            data=progress.read(memory)
            assert data
            loaded.append(data)
    render(core,rom,walk=[(2092,2100,A),(2170,2178,DOWN),(2220,2228,A)],
           final_frame=2290,save=save,video_probe=observe)
    assert loaded
    data=loaded[0]
    assert data[0x238]==100  # The original LOAD routine sets full health.
    for lo,hi in [(0x208,0x20a),(0x262,0x269),(0x290,0x29c)]:
        assert data[lo:hi]==previous[lo:hi],(hex(lo),data[lo:hi],previous[lo:hi])
    print("Load Game restored camera, carried items, pickup flags and ammunition, and set health to 100.")


def campaign_replay(core,rom,save,previous,tape=None):
    """Replay the post-load button tape and observe campaign state without modifying RAM."""
    buttons={"A":A,"B":B,"SELECT":SELECT,"UP":UP,"DOWN":DOWN,"LEFT":LEFT,"RIGHT":RIGHT,"R":R}
    tape=tape or Path(__file__).with_name("campaign-gba.txt")
    spans=[]
    stop=0
    for line in tape.read_text(encoding="ascii").splitlines():
        fields=line.partition("#")[0].split()
        if fields:
            stop+=int(fields[0])
            spans.append((stop,tuple(buttons[k] for k in fields[1:])))
    index=0
    progress=Progress(previous[0x262:0x269])
    areas=set()
    items=set()
    final=None
    crocodile_frame=None
    boss_entry=None
    title_frame=None
    end_picture_frame=None
    previous_weapon=None
    shotgun_shots=shotgun_reloads=0
    def controls(frame,memory):
        nonlocal index,final,title_frame,end_picture_frame,crocodile_frame,boss_entry
        nonlocal previous_weapon,shotgun_shots,shotgun_reloads
        if frame>2250:
            state=progress.read(memory)
            if state:
                weapon=(state[0x268],state[0x295],state[0x297])
                if previous_weapon and weapon[0]==previous_weapon[0]==2:
                    spent=previous_weapon[1]+previous_weapon[2]-weapon[1]-weapon[2]
                    if spent>0:shotgun_shots+=spent
                    if weapon[1]>previous_weapon[1] and weapon[2]<previous_weapon[2]:shotgun_reloads+=1
                previous_weapon=weapon
                if crocodile_frame is None and state[0x208:0x20a]==bytes([6,25]) and state[0xc2]&64:
                    crocodile_frame=frame
                if boss_entry is None and state[0x208:0x20a]==bytes([4,107]) and state[0x217]==12:
                    boss_entry=(frame,state[0x21d],state[0x238])
                areas.add(state[0x208])
                items.update(state[0x262:0x268])
                if final and state[0xc2]==0 and state[0x208:0x20a]==bytes(2):
                    title_frame=frame
                    return None
                if final is None and state[0xcc]==0x28 and state[0xcd]>=30 and state[0xc2]&4:
                    final=frame,state
                if final and end_picture_frame is None and state[0xcd]==33:
                    end_picture_frame=frame+2
        while index<len(spans) and frame>=spans[index][0]:
            index+=1
        return spans[index][1] if index<len(spans) else ()
    ending_image=[]
    def capture_ending(frame,ptr,pitch,step):
        if frame==end_picture_frame:
            raw=b"".join(ctypes.string_at(ptr+y*pitch+20*step,200*step) for y in range(160))
            ending_image.append((raw,step))
    render(core,rom,save=save,controller=controls,pixel_probe=capture_ending,final_frame=stop+8000)
    assert set(range(1,7))<=areas,sorted(areas)
    assert {0x11,0x14,0x15,0x16,0x17,0x18,0x1a,0x1b,0x1c}<=items,sorted(items)
    assert crocodile_frame,"The crocodile encounter did not finish"
    assert boss_entry and boss_entry[1]==125,"Final boss did not spawn with full health"
    assert shotgun_shots>=6 and shotgun_reloads>=1,(shotgun_shots,shotgun_reloads)
    print('Post-load shotgun fire consumed',shotgun_shots,'shells and reloaded',shotgun_reloads,'times')
    print("Defeated the crocodile on frame",crocodile_frame,"and reached the final boss on frame",boss_entry[0])
    assert final,"The gameplay tape did not reach the ending"
    frame,state=final
    raw,step=ending_image[0]
    hashes=[]
    for pixel_format in ((1,) if step==4 else (0,2)):
        colors=unpack_colors(raw,pixel_format)
        if set(colors)<=PALETTE.keys():
            hashes.append(hashlib.sha256(bytes(PALETTE[c] for c in colors)).hexdigest())
    assert "84ac973156d3f3169e420eaae99511607d3a879292acecf68d8adda3600b1b3c" in hashes,hashes
    print("Original LCD matched: THE END")
    assert title_frame,"The ending did not return to the title"
    assert save[128:132]==bytes([0x2a])+state[0x284:0x287],"SRAM clear time differs from TIME"
    print("Ending returned to the title at frame",title_frame,"and recorded the clear time in SRAM.")
    print("Final cinematic reached on frame",frame,"with TIME","%02d:%02d:%02d"%tuple(state[0x284:0x287]))
    print("GBA SHA-256",hashlib.sha256(rom).hexdigest())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,default=ROOT/"dist/resident-evil-2.gba")
    p.add_argument("--core",type=Path,default=os.environ.get("MGBA_LIBRETRO"))
    p.add_argument("--bios-font",action="store_true",help="verify the external BIOS text against Tigerbyte")
    p.add_argument("--campaign",action="store_true",help="play the post-load campaign tape through the finale")
    p.add_argument("--campaign-tape",type=Path,help="replay a candidate's recorded ordinary-input campaign")
    args=p.parse_args()
    core=args.core or next((Path(os.environ["LOCALAPPDATA"])/"Programs/mGBA").glob("libretro-*/mgba_libretro.dll"))
    rom=args.rom.read_bytes()
    depth_walk(core,rom)
    actor_poses(core,rom)
    zombie_combat(core,rom)
    menus(core,rom,args.bios_font)
    combine_navigation(core,rom)
    inventory_pause(core,rom)
    save,state=first_checkpoint(core,rom,shotgun=args.campaign or bool(args.campaign_tape))
    reload_checkpoint(core,rom,save,state)
    if args.campaign or args.campaign_tape:
        campaign_replay(core,rom,save,state,args.campaign_tape)


if __name__=="__main__":
    main()
