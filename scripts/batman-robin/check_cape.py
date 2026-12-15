"""First and last protected polls, with controlled incoming contacts."""
from batman_boot import skip_intro
import argparse
import ctypes
from pathlib import Path
from check_blink import guard_capture,cart
from check_equipment import equipment
from check_supply import locate,mgba

# 26:7368 strike, 26:7003 thrown object, 24:69B2 falling grille.
def contact(slot):
    def instrument(code):
        anchor="uint16_t at = c->pc;"
        return "#include <stdio.h>\n"+code.replace(anchor,anchor+"""
        extern int capture_frame_number(void);
        static int last=-1;
        if(at==0x765b && rb(c,0x27)==0x24 && rb(c,0xc8)==0 &&
           capture_frame_number()>=(rb(c,0xc0)&1 ? 2819 : 2624) && rb(c,0x2c0)==20) {
            unsigned p=%d;
            unsigned x=rw(c,0x2b0), y=rw(c,0x2ba);
            wb(c,p,1);
            ww(c,p+1,x-(p==0xf96e ? 16 : p==0xf95a ? 10 : 18));
            ww(c,p+3,x+(p==0xf96e ? 56 : p==0xf95a ? 10 : 6));
            ww(c,p+5,y-(p==0xf96e ? 30 : p==0xf95a ? 11 : 31));
            ww(c,p+7,y-(p==0xf96e ? 17 : p==0xf95a ? 31 : 21));
            ww(c,p+9,0xfa24);
            int timer=rb(c,0xcc)==99 ? rb(c,0x210) : 0;
            if(timer!=last) {
                last=timer;
                fprintf(stderr,"%%d %%d %%d\\n",capture_frame_number(),rb(c,0xcc),timer);
            }
        }
        """%slot)
    return instrument


def compare(capture,builds,slot,robin,active):
    steps=equipment(robin)
    first=300+sum(int(x.split()[0]) for x in steps)
    attack=["1 view B" if active and (i<5 or 45<=i<50) else "1 view" for i in range(135)]
    log,h=capture(steps+attack,history=True)
    ref=[(m[0xcc],m[0x2c0],m[0x210]) for n,m in sorted(h.items()) if n>first]
    timers=[int(row.split()[2]) for row in log]
    print(hex(slot),robin,active,log[:2],log[-2:],ref[0],ref[-1],flush=True)
    expected=list(range(40,-1,-1)) if active else [0]
    assert timers==expected,timers
    def verify(rows):
        hit=next(i for i,row in enumerate(rows) if row[1]<20)
        assert rows[hit][:2]==(36,19)
        if active:
            # Robin finishes 21:6ECE one refresh before the cartridge's
            # first unprotected 24:765B pass. The port runs both together.
            end=hit-int(rows is ref and robin)
            assert all(p==99 and hp==20 for p,hp,t in rows[:end])
            assert rows[0][2]==40 and rows[end-1][2]==1
            if end!=hit:
                assert rows[end]==(1,20,4)
            assert {t for _,_,t in rows[:end]}==set(range(1,41))
        return hit
    hit=verify(ref)
    for name,rom in builds:
        rows=[]
        def observe(n,m):
            if n<first:
                return
            if n==first:
                observe.addr=locate(m,robin)
            s=(ctypes.c_int*610).from_address(observe.addr)
            if n>first:
                rows.append((s[4],s[182],s[188]))
            if s[182]!=20:
                return
            # Hold the same test rectangle across each actor update.
            if slot==0xf944:
                s[174],s[175],s[176],s[177],s[10]=90,11,10,2,1
            if slot==0xf95a:
                s[210],s[211],s[212],s[213]=70,129,2,4
            if slot==0xf96e:
                # The actual section-7 grille at world X=491. Isolate
                # its active step, 118 -> 120, with the hero at X=471.
                if n==first:
                    s[237]=7
                    s[0],s[3],s[7],s[8]=110,361,11,161
                    s[206]=s[234]=0
                    for i in range(18):
                        s[15+9*i]=0
                    s[175]=0
                grille=(ctypes.c_uint8*10).from_address(observe.addr+574*4)
                grille[0],grille[8],grille[9]=118,1,1
        tape=skip_intro()+steps+[s.replace(" B"," R") for s in attack]
        mgba.run(rom,tape,probe=observe)
        actual=verify(rows)
        print(name,hit,actual,rows[actual-1:actual+1],flush=True)
        assert abs(actual-hit)<=3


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
    with guard_capture(lambda code:blink_hook(code,99)) as capture:
        for robin in (False,True):
            blink_throw(capture,[(name,rom,None) for name,rom in builds],robin,cape=True)
    for slot in (0xf944,0xf95a,0xf96e):
        with guard_capture(contact(slot)) as capture:
            for robin in (False,True):
                for active in (False,True):
                    compare(capture,builds,slot,robin,active)

