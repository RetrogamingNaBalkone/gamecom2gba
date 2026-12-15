"""Gas grenade sweep, damage and scoring in the two Robin menu orders."""
from batman_boot import skip_intro
import argparse
import ctypes
from pathlib import Path
from shutil import rmtree
from uuid import uuid4
from struct import unpack_from
from check_decisions import reference,run_probe,cart
from check_blink import guard_capture
from check_supply import locate,mgba
from check_equipment import pair_menu


def boundaries(rom):
    tests=[]
    for left in (0,1):
        for step in range(1,9):
            tests.append((0x21,0x782a,0x784e,0,f"""
                wb(c,3,192+32*{left}+{step-1}); wb(c,0x20d,value);
                wb(c,0x20e,109); ww(c,0xc4,1000); ww(c,0xc6,239);
            ""","!rb(c,0x20c) ? 0 : rw(c,0x297)==239 && rw(c,0x299)==398 ? "
                "rw(c,0x293)+rw(c,0x295)-2000-value+51 : 999"))
    for left in (0,1):
        for step in (20,30):
            for axis in (0,1):
                tests.append((0x26,0x74b1,0x74f5,0x74f9,f"""
                    ww(c,0,31); ww(c,2,0x293); ww(c,0xf90c,0);
                    ww(c,0xf2,1000+{100 if axis else 'value'});
                    ww(c,0xf4,239+{'value-60' if axis else 90});wb(c,0xfe,24);
                    ww(c,0x293,{1100-step*left});ww(c,0x295,{1100+step*(1-left)});
                    ww(c,0x297,239);ww(c,0x299,398);
                ""","at==0x74f5"))
    stage=cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir()
    try:
        values=reference(stage,tests,200)
        # Read the GBA trajectories directly from the candidate.
        marker=bytes((20,206,30,251,30,10,30,30,30,30,30,30,30,30,30,30,0,0))
        assert rom.count(marker)==1
        data=unpack_from("30b",rom,rom.index(marker)-12)
        street=(cart.ROOT/"gba/batman-robin/street.h").read_text()
        def extract(name):
            start=street.index(name)
            return street[start:street.index("\n}",start)+2]
        source="""
#include <stdint.h>
%s
static const int8_t delta[]={%s};
#define trajectories() delta
%s
%s
static const unsigned short expected[][256]={%s};
static int check(void) {
    StreetState *s=(StreetState*)0x02000000;
    s->shot_kind=2;
    for(int i=0;i<16;++i) for(int t=0;t<256;++t) {
        s->shot_age=2*(1+(i&7));s->shot_dir=i<8?1:-1;
        s->shot_x=t;s->shot_y=109;
        projectile_step(s);
        if((s->shot_age?s->shot_x+51:0)!=expected[i][t])return 0x10000+256*i+t;
    }
    for(int i=0;i<8;++i) for(int t=0;t<256;++t) {
        int step=i&2?30:20;
        s->shot_dir=i<4?1:-1;
        s->shot_x=100+s->shot_dir*step;s->shot_y=66;
        int x=i&1?100:t,y=i&1?t-60:90;
        for(int a=0;a<(step==20?1:2);a++){
            s->shot_age=(i&2?3:2)+a;
            if(shot_hits(s,x-7,x+7,y-24,y+31)!=expected[16+i][t])return 0x20000+256*i+t;
        }
    }
    return 0x600d;
}
void play(void){*(volatile unsigned*)0x03000000=check();for(;;){}}
"""%(street.split("} StreetState;")[0]+"} StreetState;",",".join(map(str,data)),
     extract("static void projectile_step("),extract("static int shot_hits("),
     ",".join("{"+",".join(map(str,values[i:i+256]))+"}" for i in range(0,len(values),256)))
        run_probe(stage,source,180)
    finally:
        rmtree(stage)


def run(capture,builds,robin,choices,delay=0,difficulty=None):
    from check_difficulty import options
    steps=pair_menu(robin,choices)
    if delay:
        steps[1]=f"{100+delay} input"
    if difficulty is not None:
        steps=options(difficulty)+steps
    end=300+sum(int(x.split()[0]) for x in steps)
    def tape(button,cycle):
        return ([f"1 use {button}"]*5+["1 view"]*35+[f"1 repeat {button}"]*5+
                ["1 view"]*110+[f"1 select {cycle}"]*5+["1 view"]*22+
                [f"1 grab {button}"]*5+["1 view"]*190)
    _,h=capture(steps+tape("B","A"),history=True)
    ref=[]
    for n,r in sorted(h.items()):
        if n<end:
            continue
        shot=unpack_from(">4H",r,0x293) if r[0x20c]&128 else None
        ref.append((r[0xcc],r[0x20a]&31,r[0x28cd],r[0x2800],r[0x2801],r[0xea],
                    int(r[0x2c4:0x2c8][::-1].hex()),unpack_from(">H",r,0x2b2)[0],
                    r[0x2807]&3,shot))
    def report(name,rows):
        kind=rows[0][3]
        events=[(i,r[5],r[6]) for i,r in enumerate(rows[:156]) if i and r[6]!=rows[i-1][6]]
        landing=next((r[7] for r in rows[186:] if r[0]==1),None)
        flight=list(dict.fromkeys(r[9] for r in rows if r[9]))
        print(name,robin,choices,delay,difficulty,kind,events,rows[155][2],landing,flight,flush=True)
        assert [i for i in range(1,len(rows)) if rows[i][1]!=rows[i-1][1]]==[next(i for i,r in enumerate(rows) if r[0]==59)]
        assert rows[0][1]==10 and rows[-1][1]==9
        level=1 if difficulty is None else difficulty
        quota=20+level*5
        assert rows[0][8]==level and rows[0][5:7]==(quota,0)
        points=750 if kind==2 else 500
        expected=[(quota-1,500),(quota-2,500+points)] if level else [(quota-1,points)]
        assert [(q,p) for _,q,p in events]==expected
        assert bool(rows[155][2])==(level==0)
        assert any(r[0]==28 for r in rows[183:])
        assert landing==(355 if robin and level else 266 if robin else 259)
        pose=(0,11,15,12)[kind]
        hit=next(i for i,r in enumerate(rows[:100]) if r[4]==pose and r[8]==0)
        assert 11<=events[-1][0]-hit<=14
        assert all(r[4]==pose for r in rows[hit:events[-1][0]])
        if level:
            upper=next(i for i,r in enumerate(rows) if r[2]==12)
            assert 11<=events[0][0]-upper<=14
        if delay:
            assert kind==3 and events==[(53,24,500),(74,23,1000)]
        if choices==(4,2):
            assert kind==1
        assert rows[41][9] and rows[155][9] is None
        return flight
    expected=report("cart",ref)
    for name,rom in builds:
        rows=[]
        effects=[]
        def sample(n,mem):
            if n<end:return
            if n==end:sample.addr=locate(mem,robin)
            s=(ctypes.c_int*240).from_address(sample.addr)
            shot=None
            if s[203]:
                x=s[200]+s[3]
                shot=(x-(20 if s[203]==2 else 30),x,s[7],s[7]+159)
            rows.append((s[4],s[191],s[15],s[177],s[175],s[206],s[205],s[1]+s[7],s[195],shot))
            effects.append(ctypes.c_uint32.from_address(mem[0x02000000]+760).value)
        mgba.run(rom,skip_intro()+steps+tape("R","L"),probe=sample)
        assert report(name,rows)==expected
        assert 11 in effects


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    args=parser.parse_args()
    paths=[args.candidate]
    if args.matrix:
        paths.extend(args.matrix/k for k in ("grayscale","diagnostic"))
    builds=[(p.name,(p/"batman-robin.gba").read_bytes()) for p in paths]
    boundaries(builds[0][1])
    from check_shot_hits import blink_throw,blink_hook
    with guard_capture(lambda code:blink_hook(code,59)) as capture:
        for robin in (False,True):
            blink_throw(capture,[(name,rom,None) for name,rom in builds],robin,gas=True)
    with guard_capture(None) as capture:
        for choices,delay in [((2,4),0),((4,2),0),((2,4),1)]:
            run(capture,builds,True,choices,delay)
        for robin in (False,True):
            for difficulty in range(4):
                run(capture,builds,robin,(2,4),difficulty=difficulty)

