"""Win two rounds by keypad, then branch from the same mGBA state for each finish."""
import argparse
from itertools import groupby
import ctypes
import os
from pathlib import Path
from test_animations import ORDER, KEYS, records, t

WAITS = {3:28,8:12,2:24,12:24,9:24}
COMMANDS = {30:"F - F DOWN DOWN+A",31:"DOWN F - F - F L",33:"A - A L R B L R B L A L"}


def fight(rom, core, fighter):
    wait = WAITS.get(fighter,20)
    lines = ["30 legal","1 input START","4 menu","1 input A","20 select"]
    for key in KEYS[:ORDER.index(fighter)]:
        lines += ["1 input "+key,"8 settle"]
    lines += ["1 input A",f"{wait} destiny","1 input A","20 tower","1 input A","160 idle"]
    start = sum(int(l.split()[0]) for l in lines)
    hp = (75,75)
    wins = losses = 0
    direction,distance = "RIGHT",120
    attack = "B" if fighter==8 else "A"
    trace = None
    fx = []
    victims = []
    def art(move):
        return [b"".join(tile for x,y,tile in pose) for pose in records(rom,fighter,move)]
    victory = art(27)
    def tape():
        nonlocal trace
        yield from lines
        for i in range(2600):
            if wins==2 or losses==2:
                break
            key = direction if distance>32 else (attack if i%2 else "")
            yield "4 input "+key
        assert wins==2,(fighter,wins,losses)
        yield "24 release"
        if fighter in (9,10):
            trace = []
            yield "80 result"
            assert any(x in victory for x in trace)
            print(fighter,"boss victory, no finisher records",flush=True)
            return
        size = core.retro_serialize_size()
        state = ctypes.create_string_buffer(size)
        assert core.retro_serialize(state,size)
        for move,sequence in COMMANDS.items():
            assert core.retro_unserialize(state,size)
            trace = []
            fx.clear()
            victims.clear()
            for token in sequence.split():
                key = token.replace("F",direction).replace("-","").replace("+"," ")
                yield "4 input "+key
            yield "780 result"
            poses = art(move)
            matched = []
            for p in trace:
                if p in poses:
                    step = poses.index(p)
                    if not matched or matched[-1]!=step:
                        matched.append(step)
            expected = [n for n,_ in groupby(poses.index(p) for p in poses)]
            assert any(matched[i:i+len(expected)]==expected for i in range(len(matched))), (fighter,move,expected,matched)
            end = max(i for i,p in enumerate(trace) if p in victory)
            assert not fx[end], (fighter,move,"effect frozen at victory")
            effects = art(move+14) if move!=33 else []
            if effects and (fighter,move)!=(12,30):
                assert effects[-1] in fx[:end], (fighter,move,"missing last effect pose")
            assert len(set(victims[:end]))>1, (fighter,move,"frozen victim")
            print(fighter,move,len(expected),"pose changes, victory, effect cleared",flush=True)
            trace = None
    def observe(f,m):
        nonlocal wins,losses,hp,direction,distance
        if trace is not None:
            oam = ctypes.string_at(m[0x07000000],22*8)
            count = sum(not oam[i*8+1]&2 for i in range(22))
            for first,arr in ((22,victims),(50,fx)):
                data=ctypes.string_at(m[0x07000000]+first*8,12*8 if first==50 else 22*8)
                active=sum(not data[i+1]&2 for i in range(0,len(data),8))
                arr.append(ctypes.string_at(m[0x06000000]+(0x13000 if first==50 else 0x11800),512*active))
            trace.append(ctypes.string_at(m[0x06000000]+0x10000,512*count))
            return
        if f<start or (f-start)%4:
            return
        row = ctypes.string_at(m[0x06000000]+0x8c00+2*30*32,30*32)
        now = tuple(sum((row[x//8*32+(x%8)//2]>>((x&1)*4)&15)==3 for x in range(z,z+75)) for z in [28,141])
        if now[0]==0 and hp[0]: losses+=1
        if now[1]==0 and hp[1]: wins+=1
        hp = now
        x,y = [ctypes.c_ushort.from_address(m[0x07000000]+i*8+2).value&511 for i in (21,43)]
        direction = "RIGHT" if x<y else "LEFT"
        distance = abs(x-y)-(1 if x<y else -1)*20
        if x>400:
            direction,distance = "RIGHT",y
    t.mgba.run(rom,tape(),probe=observe)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom",type=Path)
    parser.add_argument("fighters",type=int,nargs="*")
    args = parser.parse_args()
    path = os.environ.get("MGBA_LIBRETRO") or next((Path(os.environ["LOCALAPPDATA"])/"Programs/mGBA").glob("libretro-*/mgba_libretro.dll"))
    core = ctypes.CDLL(str(path))
    core.retro_serialize.restype = core.retro_unserialize.restype = ctypes.c_bool
    for fighter in args.fighters or ORDER:
        fight(args.rom.read_bytes(),core,fighter)
