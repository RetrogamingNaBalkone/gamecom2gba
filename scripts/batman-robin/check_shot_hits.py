"""Single ordinary hits at cold boot and a second target moved into the same sweep."""
import argparse
import ctypes
from pathlib import Path

from check_blink import guard_capture
from check_difficulty import route,mgba,np,pixel,presets,DIAGNOSTIC
from check_equipment import save_hit
from check_supply import locate


def relocate(code):
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor)==1
    return code.replace(anchor,anchor+"""
    static int moved;
    if (!moved && at==0x784f && rb(c,0x27)==0x21) {
        moved=1;
        ww(c,0xf8ce,110); ww(c,0xf8d0,358); wb(c,0xf8d2,6);
    }
    """)


def verify(rows,double,difficulty):
    kind = rows[0][0]
    reaction = (0,11,15,12)[kind]
    points = 750 if kind==2 else 500
    quota = 20+5*difficulty
    assert rows[0][2]==difficulty and rows[0][4:6]==(quota,0)
    assert rows[-1][6]==9 and all(r[6] in (9,10) for r in rows)
    first = next(i for i,r in enumerate(rows) if r[7])
    assert any(r[8]==8 for r in rows[first:first+2])
    contact = next(i for i,r in enumerate(rows) if r[1]==reaction and r[0]==kind)
    assert contact>=first and rows[contact][2]==0
    events = [i for i in range(1,len(rows)) if rows[i][5]!=rows[i-1][5]]
    expected = [(quota-1,500),(quota-2,500+points)] if double else [(quota-1,points)]
    assert [rows[i][4:6] for i in events]==expected,(events,expected)
    assert rows[-1][4:6]==expected[-1]
    if double:
        assert rows[-1][3]==0
        patrol = next(i for i,r in enumerate(rows) if r[3]==12)
        assert patrol<contact
    return [first]+([patrol] if double else [])+[contact]+events


def run(capture,builds,robin,difficulty,double,keep):
    steps = route(difficulty,robin)
    end = 300+sum(int(x.split()[0]) for x in steps)
    images = {end+i:None for i in range(1,111)} if keep else {}
    _,history = capture(steps+["1 shot B"]*5+["1 shot"]*105,history=True,images=images)
    reference = []
    for n,r in sorted(history.items()):
        if n>end:
            reference.append((r[0x2800],r[0x2801],r[0x2807]&3,r[0x28cd],r[0xea],
                              int(r[0x2c4:0x2c8][::-1].hex()),r[0x208]&31,r[0x20c]&128,r[0x2c8]))
    ref = verify(reference,double,difficulty)
    def save(source,frames,events):
        if not keep:
            return
        folder = keep/("double" if double else "single")/str(difficulty)
        folder.mkdir(parents=True,exist_ok=True)
        for event in events:
            for n in range(end+event,end+event+3):
                save_hit(folder,robin,n,source,np.frombuffer(frames[n],"u1").reshape(160,200))
    save("cart",images,ref)
    prefix = ["220 input","5 input A","75 input"]+steps
    for name,rom,lut in builds:
        rows,frames,music = [],{},[]
        def score(mem):
            base = mem[0x02000000]
            bank = ctypes.c_uint32.from_address(base+672).value ^ 1
            return ctypes.string_at(base+684,72),ctypes.string_at(base+784+336*bank,304)
        def probe(n,mem):
            if n<end:
                return
            if n==end:
                probe.addr = locate(mem,robin)
                probe.moved = False
                return
            s = (ctypes.c_int*240).from_address(probe.addr)
            if double and s[203] and not probe.moved:
                probe.moved = True
                s[12],s[13],s[16] = 110,358-s[7],6
            effect = ctypes.c_uint32.from_address(mem[0x02000000]+760).value
            rows.append((s[177],s[175],s[195],s[15],s[206],s[205],s[190],s[203],effect))
            music.append(score(mem))
        def picture(n,video):
            if keep and name=="original" and n>end:
                frames[n] = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]].tobytes()
        mgba.run(rom,prefix+["5 input R","105 input"],probe=probe,video_probe=picture)
        events = verify(rows,double,difficulty)
        assert reference[0][0]==rows[0][0],(reference[0],rows[0])
        assert all(abs(a-b)<=4 for a,b in zip(ref,events,strict=True)),(ref,events)
        if name=="original":
            save("gba",frames,events)
            silent = []
            mgba.run(rom,prefix+["110 input"],probe=lambda n,m:silent.append(score(m)) if n>end else None)
            assert music==silent
            assert any(any(block) for _,block in music[events[0]:events[-1]])
        print(name,int(robin),difficulty,double,rows[0][0],ref,events,rows[-1][4:6],flush=True)


def blink_throw(capture,builds,robin,*,hook=False,cape=False,gas=False,blades=False):
    # Enable the post-respawn flag at the first launch pose. Observe
    # every LCD branch while the shot is prepared and in flight.
    from check_equipment import equipment,pair_menu
    steps = equipment(robin) if cape or blades else route(1,robin)
    if gas:
        steps = pair_menu(robin,(2,4))
    if hook or blades:
        steps += ["6 input A","20 input"]
    end = 300+sum(int(row.split()[0]) for row in steps)
    log,ram = capture(steps+["5 input B","60 wait"])
    ticks = [int(x.split()[2]) for x in log if x.startswith("blink ")]
    visible = [int(x.split()[1]) for x in log if x.startswith("visible ")]
    assert visible==[bool(t&24) for t in ticks] and set(visible)=={0,1}
    ammo = 10 if cape or hook or blades else 9
    assert ram[0x20a if gas else 0x208]==(0 if cape or blades else 0x80+ammo)
    if blades:
        assert ram[0xcf]&1
    gba_steps = steps[:-2]+["6 input L","20 input"] if hook or blades else steps
    tape = ["220 input","5 input A","75 input"]+gba_steps+["5 input R","60 input"]
    for name,rom,_ in builds:
        base,actual,music = {},{},[]
        def score(mem):
            address=mem[0x02000000]
            bank=ctypes.c_uint32.from_address(address+672).value ^ 1
            return ctypes.string_at(address+784+336*bank,304)
        def run(protected):
            def probe(n,mem):
                if n<end:
                    return
                if n==end:
                    probe.addr = locate(mem,robin)
                s = (ctypes.c_int*595).from_address(probe.addr)
                if n==end and protected:
                    s[233]=90
                    probe.tick=s[6]
                if n>end:
                    assert s[191 if gas else 190]==ammo
                    if (cape or blades) and not protected:
                        assert s[181]==40 and s[191]==10
                        assert s[583] if blades else s[4]==99
                        assert not ctypes.c_uint32.from_address(mem[0x02000000]+760).value
                    if (cape or gas or blades) and not protected:
                        music.append(score(mem))
                    if protected:
                        actual[n]=s[6]==probe.tick or bool(s[594]&24)
            def screen(n,video):
                if n<=end:
                    return
                lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                if not protected:
                    base[n]=lcd.copy()
                else:
                    diff = lcd!=base[n]
                    assert bool(diff.any())!=actual[n],(name,robin,n-end,actual[n])
                    assert not diff[:(0 if hook else 47 if cape else 60)].any() and not diff[:,110:].any()
            mgba.run(rom,tape,probe=probe,video_probe=screen)
        run(False)
        run(True)
        if cape or gas or blades:
            baseline=[]
            mgba.run(rom,tape[:-2]+["65 input"],probe=lambda n,m:baseline.append(score(m)) if n>end else None)
            assert baseline==music and any(any(block) for block in music)
        assert set(actual.values())=={False,True}
        print(name,int(robin),"blink",len(ticks),len(actual))


def blink_hook(code,pose=50):
    from check_blink import cart
    anchor = "uint16_t at = c->pc;"
    return cart.guard_clock_diagnostic(code).replace(anchor,anchor+"""
    static int marked;
    if (!marked && at==0x6120 && rb(c,0x27)==0x28 && rb(c,0xcc)==%d &&
        (rb(c,0xcc)!=1 || (rb(c,0xcf)&1))) {
        wb(c,0xc0,rb(c,0xc0)|2);
        wb(c,0x2cc,90);
        marked=1;
    }
    """ % pose)


def rear_target(code):
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor)==1
    return code.replace(anchor,anchor+"""
    static int moved;
    if (!moved && at==0x784f && rb(c,0x27)==0x21) {
        moved=1;
        wb(c,0xf808,2); wb(c,0xf809,1); ww(c,0xf80a,35);
        ww(c,0xf80c,358); wb(c,0xf80e,8); wb(c,0xf80f,65);
    }
    """)


def rear_hit(capture,builds,robin,keep):
    steps = route(1,robin)
    end = 300+sum(int(row.split()[0]) for row in steps)
    steps += ["8 input LEFT","25 facing"]
    start = end+33
    images = {start+i:None for i in range(1,111)} if keep else {}
    _,history = capture(steps+["1 shot B"]*5+["1 shot"]*105,history=True,images=images)
    def sequence(trace,source,frames):
        expected = [(1,35,1,25,0),(18,35,0,25,0),(19,15,0,24,750),
                    (20,15,0,24,750),(0,15,0,24,750)]
        events = []
        last = None
        for n,row in trace.items():
            if row!=last:
                events.append(n)
                last = row
        assert [trace[n] for n in events]==expected,(source,[trace[n] for n in events])
        if keep and frames:
            folder = keep/"rear"
            folder.mkdir(parents=True,exist_ok=True)
            for event in events[1:]:
                for n in range(event-1,event+2):
                    save_hit(folder,robin,n,source,np.frombuffer(frames[n],"u1").reshape(160,200))
        return [n-start for n in events]
    source = {n:(r[0x2809],int.from_bytes(r[0x280a:0x280c],"big"),r[0x280f]&3,
                 r[0xea],int(r[0x2c4:0x2c8][::-1].hex()))
              for n,r in sorted(history.items()) if n>start and r[0x2808]==2}
    ref = sequence(source,"cart",images)
    for name,rom,lut in builds:
        trace,frames = {},{}
        def observe(n,mem):
            if n<end:
                return
            if n==end:
                observe.addr = locate(mem,robin)
            s = (ctypes.c_int*240).from_address(observe.addr)
            if s[203] and not trace:
                s[214:224] = [35,119,1,1,8,0,0,0,1,2]
            if s[203] or trace:
                trace[n] = (s[217],s[214],s[222],s[206],s[205])
        def picture(n,video):
            if keep and name=="original" and n>start:
                frames[n] = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]].tobytes()
        mgba.run(rom,["220 input","5 input A","75 input"]+steps+["5 input R","105 input"],
                 probe=observe,video_probe=picture)
        events = sequence(trace,"gba",frames)
        assert all(abs(a-b)<=4 for a,b in zip(ref,events,strict=True)),(ref,events)
        print(name,int(robin),"rear",ref,events,flush=True)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    parser.add_argument("--keep-hit",type=Path)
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
    with guard_capture(blink_hook) as capture:
        for robin in (False,True):
            blink_throw(capture,builds,robin)
    with guard_capture(rear_target) as capture:
        for robin in (False,True):
            rear_hit(capture,builds,robin,args.keep_hit)
    for double in (True,False):
        with guard_capture(relocate if double else None) as capture:
            for robin in (False,True):
                for difficulty in range(4):
                    run(capture,builds,robin,difficulty,double,args.keep_hit)
