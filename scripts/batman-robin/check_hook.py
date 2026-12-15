"""Grappling hook. Compare every distinct movement and lock transition."""
import argparse
import ctypes
from pathlib import Path
from struct import unpack_from,pack

from check_blink import guard_capture,set_clock
from check_difficulty import route,mgba,np,pixel,presets,DIAGNOSTIC
from check_equipment import hud_mask
from check_supply import locate,short_street,batman_tape
from check_tunnel import route as tunnel_route,FIRST,cart


def boundaries(rom):
    """Run 7045 and 68E0 on the cartridge and compare the compiled game logic."""
    from check_decisions import reference,run_probe
    from uuid import uuid4
    from shutil import rmtree
    from hashlib import sha256
    from zipfile import ZipFile
    with ZipFile(next((cart.ROOT/"originals/batman-robin").glob("*.zip"))) as archive:
        data = next(raw for name in archive.namelist()
                    if sha256(raw:=archive.read(name)).hexdigest()==cart.SHA256)
    limits = unpack_from(">14H",data,0x45ce4)
    marker = pack("<14H",*limits)
    assert rom.count(marker)==1
    base = rom.index(marker)-108
    setups,checks = [],[]
    for k,limit in enumerate(limits):
        setups.append((0x21,0x7045,0x7058,0x705d,
                       f"wb(c,0x28,0x22);wb(c,0xc8,{k});ww(c,0x2b2,{limit}+value-128);",
                       "at==0x7058"))
        checks.append(f"s.section={k};s.view_y={239 if k==1 else 0};s.y={limit}+t-128;"
                      f"if(allowed(&s)!=answer[{k}][t])return 0x10000+{k}*256+t;")
    tables = []
    count = 0
    for k in (0,1,2,3,4,5,7,8,13):
        ptr = base+2*unpack_from("<H",rom,base+(0 if not k else 96 if k==13 else 6+10*k))[0]
        floors = []
        while unpack_from("<H",rom,ptr)[0]!=65535:
            floors.extend(unpack_from("<3H",rom,ptr))
            ptr += 6
        tables.append(f"[{k}]={{"+",".join(map(str,floors+[65535]))+"}")
        shift = 239 if k==1 else 0
        # Both endpoints, inside, outside and exactly touching vs crossing.
        cases = [((edge+dx)&65535,(y-shift-dy)&65535) for l,r,y in zip(*[iter(floors)]*3)
                 for edge in (l,r) for dx in (-1,0,1) for dy in (0,1)]
        count+=len(cases)
        for start in range(0,len(cases),256):
            row=len(setups)
            block=cases[start:start+256]
            points="static const unsigned short p%d[256][2]={"%k+",".join("{%d,%d}"%x for x in block)+"};"
            setups.append((0x21,0x68e0,0x6938,0x6941,
                           "{"+points+f"wb(c,0x28,0x22);wb(c,0xc8,{k});wb(c,0xf9f8,1);"
                           f"ww(c,0x2b0,p{k}[value][0]);ww(c,0x2ba,p{k}[value][1]);wb(c,1,1);}}",
                           "at==0x6938 ? rw(c,0) : 0"))
            checks.append("{"+points+f"s.section={k};s.x=p{k}[t][0];int y=p{k}[t][1]+{shift};"
                          f"int f=landing(&s,y,y+1);if((f?f-{shift}:0)!=answer[{row}][t])"
                          f"return 0x20000+{k}*256+t;}}")
    stage = cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir()
    try:
        values = reference(stage,setups,600)
        street = (cart.ROOT/"gba/batman-robin/street.h").read_text()
        start = street.index("static int landing(")
        landing = street[start:street.index("\n}",start)+2]
        start = street.index("const uint16_t *limits =",street.index("static void hook_step("))
        end = street.index("if (st->action == 29 && ",start)
        condition = street[end:].split(" && ",1)[1].split(") {",1)[0]
        source = """
#include <stdint.h>
typedef struct {int section,view_y,x,y,camera,floor_y;} StreetState;
static const uint16_t thresholds[14]={%s};
#define trajectories() ((const uint8_t *)thresholds)
static int allowed(const StreetState *st){%s return !(%s);}
static const uint16_t floors[14][128]={%s};
#define terrain(s,i) floors[(s)->section]
#define stair_height(s,x) 0
%s
static const unsigned short answer[][256]={%s};
static int check(void){
    StreetState s;
    s.camera=0;
    for(int t=0;t<256;++t){%s}
    return 0x600d;
}
void play(void){*(volatile unsigned *)0x03000000=check();for(;;){}}
"""%(",".join(map(str,limits)),street[start:end].replace("+974+108",""),condition,",".join(tables),landing,
     ",".join("{"+",".join(map(str,values[i:i+256]))+"}" for i in range(0,len(values),256)),
     "\n".join(checks))
        run_probe(stage,source,180)
        print("Anchors",14*256,"floor boundaries",count)
    finally:
        rmtree(stage)


def sound(code):
    anchor="uint16_t at = c->pc;"
    return "#include <stdio.h>\n"+code.replace(anchor,anchor+"""
    if(at==0x624c && rb(c,0x27)==0x21)
        fprintf(stderr,"hook %d\\n",rb(c,0x2c8));
    """)


def interrupt(capture,builds,robin):
    steps = route(1,robin)
    delay = 102 if robin else 200
    first = 300+sum(int(x.split()[0]) for x in steps)
    end = first+6+delay
    actions = ["1 grab B"]*6+["1 view"]*26+["1 cycle A"]*3+["1 view"]*17+["1 cycle A"]*4+["1 view"]*11
    _,h=capture(steps+["6 input A",f"{delay} input"]+actions,history=True)
    ref = [(m[0xcc],m[0x2c0],m[0x216],bool(m[0xcf]&8)) for n,m in sorted(h.items()) if n>end]
    def changes(rows):
        return [(i,x) for i,x in enumerate(rows) if not i or x!=rows[i-1]]
    print("Interrupted",robin,changes(ref))
    prefix=["220 input","5 input A","75 input"]+steps+["6 input L",f"{delay} input"]
    for name,rom,lut in builds:
        rows=[]
        def sample(n,m):
            if n==first:
                sample.addr=locate(m,robin)
            if n>end:
                s=(ctypes.c_int*620).from_address(sample.addr)
                rows.append((s[4],s[182],s[180]))
        mgba.run(rom,prefix+["6 grab R","26 view","3 cycle L","17 view","4 cycle L","11 view"],probe=sample)
        print(name,changes(rows),flush=True)
        assert [x for i,x in changes(ref) if i<=52]==[
            (28,20,2,True),(29,20,2,True),(36,19,2,True),(1,19,2,False),
            *([(2,19,2,False)] if robin else []),(2 if robin else 1,19,0,False)]
        expected = [(i,r[:3]) for i,r in changes(ref) if i<=52]
        actual = [(i,r) for i,r in changes(rows) if i<=52]
        assert all(x==y and abs(a-b)<=4 for (a,x),(b,y) in zip(expected,actual,strict=True))
        assert rows[52][2]==0 and all(x[2]==2 for x in rows[:52])


def motion(rows):
    result = []
    for n,r in enumerate(rows):
        if not result and r[0]!=28:
            continue
        if not result or r!=result[-1][1]:
            result.append((n,r))
        if not r[1]:
            break
    return result


def compare(capture,builds,robin,difficulty,tunnel=False,delay=0):
    if tunnel:
        clock = sum(int(s.split()[0]) for s in cart.BOOT)
        steps = []
        for line in tunnel_route(False):
            clock += int(line.split()[0])
            steps.append(line.replace("exit","input"))
            if clock==FIRST-1:
                break
        assert clock==FIRST-1
        steps[-1] = steps[-1].replace("input","start")
        prefix = ["220 input","5 input A","100 input"]+batman_tape("jump")[:17]
        prefix += ["28 input RIGHT","6 input B","171 input RIGHT","30 input"]
        steps.append("35 input")
    else:
        steps = route(difficulty,robin)
        prefix = ["220 input","5 input A","75 input"]+steps
    if delay:
        steps=steps+[f"{delay} input"]
        prefix=prefix+[f"{delay} input"]
    steps=steps+["6 input A","20 input"]
    prefix=prefix+["6 input L","20 input"]
    end = 300+sum(int(x.split()[0]) for x in steps)
    first = sum(int(x.split()[0]) for x in prefix)
    images = {end+i:None for i in range(1,187)}
    log,history = capture(steps+["1 grab B"]*6+["1 view"]*180+["1 back A"]*8,history=True,images=images)
    ref = []
    for n,m in sorted(history.items()):
        if n<=end:
            continue
        x,y = unpack_from(">hh",m,0x2b0)
        ref.append((m[0xcc],bool(m[0xcf]&8),x,y,*unpack_from(">hh",m,0xc4)))
    events = motion(ref)
    assert events[0][0]==0 and events[-1][1][0]==1
    assert history[end+194][0x216]==0
    assert log[-1]=="hook 9"
    print("cart",robin,difficulty,tunnel,delay,len(events),events[-1],flush=True)
    for name,rom,lut in builds:
        rows,effects,music = [],[],[]
        def score(mem):
            base = mem[0x02000000]
            bank = ctypes.c_uint32.from_address(base+672).value ^ 1
            return ctypes.string_at(base+684,72),ctypes.string_at(base+784+336*bank,304)
        def video_probe(n,video):
            if first<n<=first+180:
                lcd=lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
                assert 255 not in lcd
                src=np.frombuffer(images[end+n-first],"u1").reshape(160,200)
                icon= np.s_[10:24,85:116]
                mask=probe.mask
                assert mask.any() and not mask.all()
                assert np.array_equal(lcd[icon][mask],src[icon][mask]),(name,n-first)
                if n==first+1:
                    assert np.array_equal(lcd[icon],src[icon])
        def probe(n,mem):
            if tunnel and n==first-201-26-7:
                ram = ctypes.string_at(mem[0x03000000],0x7e00)
                probe.addr = mem[0x03000000]+ram.index(pack("<3i",239,389,1))-28
            if tunnel and n==first-26-29:
                set_clock(mem,history[FIRST-1-1668])
            if n<first:
                return
            if n==first:
                probe.mask=hud_mask(mem)
                if not tunnel:
                    probe.addr = locate(mem,robin)
                return
            s = (ctypes.c_int*240).from_address(probe.addr)
            view = s[7]-(239 if tunnel else 0)
            rows.append((s[4],28<=s[4]<=35,s[0]+s[3],view+s[1],s[3],view))
            if n==first+194:
                assert s[180]==0
            if n<=first+100:
                music.append(score(mem))
            effects.append(ctypes.c_uint32.from_address(mem[0x02000000]+760).value)
        mgba.run(short_street(rom) if tunnel else rom,prefix+["6 grab R","180 view","8 back L"],probe=probe,video_probe=video_probe)
        actual = motion(rows)
        print(name,actual[0],actual[-1],flush=True)
        if name=="original" and not tunnel:
            silent=[]
            mgba.run(rom,prefix+["100 view"],probe=lambda n,m:silent.append(score(m)) if n>first else None)
            assert silent==music and any(any(block) for _,block in music)
        assert 9 in effects and actual[0][0]==0
        assert max(abs(i-j) for (i,_),(j,_) in zip(events,actual,strict=True))<=5
        assert [x for _,x in events]==[x for _,x in actual]


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    parser.add_argument("--tunnel",action="store_true")
    args = parser.parse_args()
    colors = presets(args.candidate/"gamecom2gba.exe")
    colors["diagnostic"] = DIAGNOSTIC
    paths = {"original":args.candidate}
    if args.matrix:
        paths.update({key:args.matrix/key for key in ("grayscale","diagnostic")})
    builds = []
    for name,folder in paths.items():
        lut = np.full(65536,255,dtype=np.uint8)
        lut[list(map(pixel,colors[name].split(",")))] = [4,2,1,0]
        builds.append((name,(folder/"batman-robin.gba").read_bytes(),lut))
    if not args.tunnel:
        boundaries(builds[0][1])
        from check_shot_hits import blink_throw,blink_hook
        with guard_capture(lambda code:blink_hook(code,28)) as capture:
            for robin in (False,True):
                blink_throw(capture,builds,robin,hook=True)
    with guard_capture(sound) as capture:
        if args.tunnel:
            compare(capture,builds,False,1,True)
        else:
            for robin in (False,True):
                interrupt(capture,builds,robin)
                for difficulty in range(4):
                    compare(capture,builds,robin,difficulty)

