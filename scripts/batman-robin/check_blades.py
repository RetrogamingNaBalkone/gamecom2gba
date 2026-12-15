"""Ice Blades on the starting street and the icy floor in section 4."""
import argparse
import ctypes
from pathlib import Path
from struct import unpack_from
from check_blink import guard_capture,cart
from check_supply import locate,mgba
from check_equipment import equipment


def route(robin,ice,mode,port,turn=15):
    cycle,use,jump=("L","R","A") if port else ("A","B","C")
    start=equipment(robin)
    if ice:
        start+=["36 input","6 input "+jump,"221 input"]
    steps=[(4,cycle if mode!="off" else ""),(4,""),(4,use if mode in ("on","swap","turn") else ""),(4,"")]
    if mode=="swap":
        steps+=[(4,cycle),(4,"")]
    if mode in ("air","fall"):
        steps+=[(5,jump),(13 if mode=="air" else 45,""),(5,use),(90,"")]
    else:
        steps+=[(15,"RIGHT")]
        if mode=="late":
            steps+=[(9,""),(4,use)]
        if mode in ("turn","reverse"):
            steps+=[(turn,"LEFT")]
        steps+=[(70,"")]
    return start,["1 step "+key for duration,key in steps for _ in range(duration)]


def motion(rows):
    return [(i,r) for i,r in enumerate(rows) if not i or r!=rows[i-1]]


def run(capture,builds,robin,ice,mode,turn=15):
    start,steps=route(robin,ice,mode,False,turn)
    first=300+sum(int(x.split()[0]) for x in equipment(robin))
    end=300+sum(int(x.split()[0]) for x in start)
    _,h=capture(start+steps,history=True)
    ref=[(unpack_from(">H",r,0x2b0)[0],r[0xcc],r[0xcf]&1,r[0x216],
          unpack_from(">H",r,0x2b2)[0]) for n,r in sorted(h.items()) if n>end]
    def verify(rows):
        active=mode in ("late","turn","on","air","fall","swap")
        assert rows[-1][2:4]==(int(active),3 if mode in ("off","swap") else 4)
        assert all(r[2]==active for r in rows[-25:])
        if mode in ("air","fall"):
            start=next(i for i,r in enumerate(rows) if r[2])
            assert start==(34 if mode=="air" else 66)
            land=next(i for i in range(start,len(rows)) if rows[i][1]==1)
            assert all(r[1]==54 and r[0]==70 for r in rows[start:land])
            assert rows[land][4]==(116 if robin else 109)+(0 if ice else 239)
            return land,list(dict.fromkeys(r[4] for r in rows[start:land+1]))
        if mode=="late":
            enabled=next(r[0] for r in rows if r[2])
            assert 82 < enabled < 122 and rows[-1][0]==122,(enabled,rows[-1])
        x=[r[0] for r in rows]
        assert x[0]==70 and max(x)==(122 if ice and (not active or mode=="late") and mode!="reverse" else 82)
        run=next(i for i,r in enumerate(rows) if r[1]==15)
        assert rows[run][0] in (72,74)
        assert all(abs(a-b)<=2 for a,b in zip(x[run:],x[run+1:]))
        if mode in ("reverse","turn"):
            assert x.index(82)<next(i for i in range(run+1,len(x)) if x[i]<x[i-1])
            assert min(x[x.index(82):])==x[-1] and x[-1] in (70,72,74)
            return x[-1],x[run]
        stop=next(i for i in range(run,len(rows)) if rows[i][1]==1)
        assert x[stop-1]==82
        assert list(dict.fromkeys(x[stop-1:]))==list(range(82,max(x)+1,2))
        return x[-1]-82,x[run]
    expected=verify(ref)
    start,steps=route(robin,ice,mode,True,turn)
    for name,rom in builds:
        rows=[]
        def sample(n,m):
            if n<first:return
            if n==first:sample.addr=locate(m,robin)
            s=(ctypes.c_int*585).from_address(sample.addr)
            if ice and n==first+62:
                assert s[4]==12
                s[237],s[3],s[1]=3,3152-s[0],396-s[7]
            if n>end:
                assert s[237]==(4 if ice else 0)
                rows.append((s[0]+s[3],s[4],s[583],s[180],s[1]+s[7]))
        mgba.run(rom,["220 input","5 input A","75 input"]+start+steps,probe=sample)
        result=verify(rows)
        print(name,robin,ice,mode,expected,result,flush=True)
        if mode in ("air","fall"):
            assert abs(result[0]-expected[0])<=2
            # At the street floor Batman already stands on the cartridge
            # while the last clipped pose 54 remains on GBA for two refreshes.
            if not ice and not robin and mode=="fall":
                assert expected==(66,[348]) and result==(68,[344,348])
            else:
                assert result[1]==expected[1]
        elif mode in ("turn","reverse"):
            if turn==17:
                assert expected[0]==result[0]==70
            else:
                assert abs(expected[0]-result[0])<=2
            if ice and mode=="reverse":
                # Match the left patrol on the approach. At X=50, Y=120
                # (F817/F8D4) it blocks the step from 72 to 70 at 21:7968.
                assert all(unpack_from(">H",h[end+i],0x28d5 if robin else 0x2818)[0]==50
                           for i in range(44,55))
                def aligned(n,m):
                    sample(n,m)
                    if end+43<=n<=end+56:
                        s=(ctypes.c_int*585).from_address(sample.addr)
                        for j in (1,9):
                            if s[15+9*j]:
                                s[12+9*j]=50
                rows.clear()
                mgba.run(rom,["220 input","5 input A","75 input"]+start+steps,probe=aligned)
                assert verify(rows)[0]==expected[0]==72
        else:
            assert expected[0]==result[0]


def reset(capture,builds,robin):
    steps=equipment(robin)
    end=300+sum(int(x.split()[0]) for x in steps)
    _,h=capture(steps+["4 cycle A","4 wait","4 use B","24 wait","6 jump C"]+["1 view"]*221,history=True)
    ref=[(m[0xc8],m[0xcf]&1,m[0x216]) for n,m in sorted(h.items()) if n>=end]
    expected=[(0,0,3),(0,0,4),(0,1,4),(3,1,4),(4,0,4)]
    assert [r for _,r in motion(ref)]==expected
    for name,rom in builds:
        rows=[]
        def sample(n,m):
            if n<end:return
            if n==end:sample.addr=locate(m,robin)
            s=(ctypes.c_int*585).from_address(sample.addr)
            if n==end+62:
                assert s[4]==12
                s[237],s[3],s[1]=3,3152-s[0],396-s[7]
            rows.append((s[237],s[583],s[180]))
        mgba.run(rom,["220 input","5 input A","75 input"]+steps+
                 ["4 cycle L","4 wait","4 use R","24 wait","6 jump A","221 view"],probe=sample)
        assert [r for _,r in motion(rows)]==expected
        print(name,robin,"reset",motion(rows),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    args=parser.parse_args()
    paths=[args.candidate]
    if args.matrix:
        paths.extend(args.matrix/k for k in ("grayscale","diagnostic"))
    builds=[(p.name,(p/"batman-robin.gba").read_bytes()) for p in paths]
    from check_shot_hits import blink_throw,blink_hook
    with guard_capture(lambda code:blink_hook(code,1)) as capture:
        for robin in (False,True):
            blink_throw(capture,[(name,rom,None) for name,rom in builds],robin,blades=True)
    for ice in (False,True):
        with guard_capture(cart.vault_diagnostic if ice else None) as capture:
            for robin in (False,True):
                if ice:
                    reset(capture,builds,robin)
                    run(capture,builds,robin,ice,"late")
                for mode in ("air","fall","turn","reverse","off","select","on","swap"):
                    run(capture,builds,robin,ice,mode)
                    if not ice and mode in ('reverse','turn'):
                        run(capture,builds,robin,ice,mode,17)

