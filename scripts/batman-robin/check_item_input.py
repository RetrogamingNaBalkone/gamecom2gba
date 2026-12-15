"""Cold boots for item key edges. Stop at dispatch, before testing the projectile."""
import argparse
import ctypes
from pathlib import Path
from struct import pack

from check_blink import guard_capture, mgba
from check_equipment import pair_menu


def key_polls(code):
    """Log changes seen by 20:4197, independently of the result at 21:6D86."""
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor)==1
    return "#include <stdio.h>\n"+code.replace(anchor,anchor+r"""
    extern int capture_frame_number(void);
    static int started, held, frame;
    if (at==0x4a00 && rb(c,0x26)==0x20) started=1;
    if (started && at==0x4197 && frame!=capture_frame_number()) {
        frame=capture_frame_number();
        fprintf(stderr,"scan %d\n",frame);
    }
    if (started && at==0x4197 && (rb(c,0)&128)!=held) {
        held=rb(c,0)&128;
        fprintf(stderr,"poll %d %d %d %d\n",held!=0,rb(c,0xcc),rb(c,0xb4),rb(c,0x216));
    }
    if (started && at==0x6d86 && rb(c,0x27)==0x21)
        fprintf(stderr,"cycle %d %d\n",rb(c,0xcc),rb(c,0x216));
    """)


def scenarios(robin, boundaries, sweep=False):
    recovery = (178,181) if robin else (143,143)
    resume = 182 if robin else 146
    if boundaries:
        # Relative to the observed first standing pose on each system.
        for label,key,(cart,port) in (
                ("landing","C",(55,57) if robin else (53,53)),
                ("punch-end","D",(16,18) if robin else (18,16)),
                ("recovery","",recovery)):
            for delta in (-1,0,1):
                for button in ("A","B"):
                    yield label,button+str(delta),[key]*6,cart+delta,port+delta,[button]*5
        return
    if sweep:
        for label,key,wait in (("step","RIGHT",3),("crouch","DOWN",10),
                               ("hit","",recovery[0]-7),("resume","",resume)):
            for n in range(wait-2,wait+4):
                tap = (key+" A").strip()
                yield label,"double-L",[key]*n,n,n,[tap,key,tap]
        return
    for label,pre in (
            ("opening",[""]*4),("stand",["D"]*5+[""]*20),
            ("step",["RIGHT"]*3),("run",["RIGHT"]*15),
            ("crouch",["DOWN"]*10),("jump",["C"]*6+[""]*3),
            ("fall",["C"]*6+[""]*38),("punch",["D"]*6+[""]*2),
            ("hit",[""]*(recovery[0]-7)),("resume",[""]*resume)):
        for name,keys in (("tap-L",["A"]),("tap-R",["B"]),("hold-L",["A"]*12),
                          ("hold-R",["B"]*12),("double-L",["A","","A"]),
                          ("L+R",["A B"]*5),("L-R",["A"]+["A B"]*5),
                          ("R-L",["B"]+["A B"]*5)):
            if label in ("step","run","crouch"):
                keys = [(pre[-1]+" "+k).strip() for k in keys]
            yield label,name,pre,len(pre),len(pre),keys


def events(rows):
    # Keep every change, including a one-frame intermediate selection.
    return [(i,s,a) for i,(p,s,a) in enumerate(rows)
            if i==0 or rows[i-1][1:]!=(s,a)]


def patrol_contact(capture,path,robin,keep):
    """Unassisted first contact on the same menu route as the recovery probes."""
    from check_equipment import np,save_hit
    steps = pair_menu(robin,(1,))
    end = 300+sum(int(line.split()[0]) for line in steps)
    tail = ["1 view"]*200
    hit = (164,167) if robin else (130,130)
    cart_images = {end+hit[0]+i:None for i in range(-1,5)}
    _,hist = capture(steps+tail,history=True,images=cart_images)
    cart = [(r[0x2801],r[0xcc],r[0x2c0]) for r in (hist[end+i] for i in range(201))]
    actual = []
    def probe(n,memory):
        if n<end:
            return
        if n==end:
            base = memory[0x03000000]
            raw = ctypes.string_at(base,0x7e00)
            marker = pack("<4i",70,116 if robin else 109,0,0)
            assert raw.count(marker)==1
            probe.addr = base+raw.index(marker)
        s = (ctypes.c_int*183).from_address(probe.addr)
        actual.append((s[175],s[4],s[182]))
    if keep:
        from check_equipment import pixel,presets
        colors = presets(path.parent/"gamecom2gba.exe")["original"].split(",")
        lut = np.full(65536,255,dtype=np.uint8)
        lut[list(map(pixel,colors))] = [4,2,1,0]
    def screen(n,video):
        if keep and -1<=n-end-hit[1]<=4:
            lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
            save_hit(keep,robin,n-end,"gba",lut[lcd])
    if keep:
        keep.mkdir(parents=True,exist_ok=True)
        for n,data in cart_images.items():
            save_hit(keep,robin,n-end,"cart",np.frombuffer(data,"u1").reshape(160,200))
    mgba.run(path.read_bytes(),["220 input","5 input A","75 input"]+steps+tail,probe=probe,video_probe=screen)
    for rows,t,stand in zip((cart,actual),hit,(178,181) if robin else (143,143)):
        assert len(rows)==201
        print(int(robin),[(i,r) for i,r in enumerate(rows) if not i or rows[i-1]!=r])
        assert all(r[2]==20 for r in rows[:t])
        assert all(r[1:]==(36,19) for r in rows[t:stand]) and rows[stand][1:]==(1,19)
        if not robin:
            prep = [i for i,r in enumerate(rows[:t]) if r[0]==19]
            assert prep==list(range(prep[0],prep[0]+30))
    if not robin:
        assert cart[88:]==actual[88:]


def code_cycle(capture,rom,robin):
    from check_codes import route,gba_route
    steps = []
    for line in route(True,False,robin):
        steps.append(line)
        if line.split()[1]=="load":
            break
    end = 300+sum(int(line.split()[0]) for line in steps)
    def cycle(key):
        return (["1 view "+key]*5+["1 view"]*10)*5
    _,hist = capture(steps+cycle("A"),history=True)
    expected = [hist[n][0x216] for n in range(end,end+76)]
    actual = []
    def probe(n,memory):
        if n<end:
            return
        if n==end:
            base = memory[0x03000000]
            data = ctypes.string_at(base,0x7e00)
            marker = pack("<4i",70,116 if robin else 109,0,0)
            assert data.count(marker)==1
            probe.addr = base+data.index(marker)
        s = (ctypes.c_int*182).from_address(probe.addr)
        assert s[181]==0x3e
        actual.append(s[180])
    mgba.run(rom,list(gba_route(robin))[:len(steps)+3]+cycle("L"),probe=probe)
    for rows in (expected,actual):
        assert [x for i,x in enumerate(rows) if not i or x!=rows[i-1]]==[0,1,2,3,4,0],rows
    print("Code cycle",int(robin),"0 1 2 3 4 0")


def compare(capture,rom,robin,case):
    label,button,pre,c,g,keys = case
    steps = pair_menu(robin,(1,))
    end = 300+sum(int(line.split()[0]) for line in steps)
    def tape(wait):
        return ["1 view "+key for key in pre+[""]*(wait-len(pre))+keys+[""]*14]
    log,history = capture(steps+tape(c),history=True)
    reference = []
    for i in range(len(keys)+15):
        r = history[end+c+i]
        reference.append((r[0xcc],r[0x216],r[0x208]&31))
    actual = []
    def probe(n,memory):
        if n<end:
            return
        if n==end:
            base = memory[0x03000000]
            data = ctypes.string_at(base,0x7e00)
            marker = pack("<4i",70,116 if robin else 109,0,0)
            assert data.count(marker)==1
            probe.addr = base+data.index(marker)
        if n>=end+g:
            s = (ctypes.c_int*191).from_address(probe.addr)
            actual.append((s[4],s[180],s[190]))
    mapping = dict(zip("ABCD","LRAB"))
    port = [" ".join(mapping.get(k,k) for k in line.split()) for line in tape(g)]
    mgba.run(rom,["220 input","5 input A","75 input"]+steps+port,probe=probe)
    assert len(reference)==len(actual)
    def dispatch(rows):
        return [(i,p) for i,(p,_,_) in enumerate(rows) if p in (28,50) and i and rows[i-1][0]!=p]
    a,b = events(reference),events(actual)
    x,y = dispatch(reference),dispatch(actual)
    if button=="double-L":
        scans = {int(row.split()[1])-1668-end-c for row in log if row.startswith("scan ")}
        print("polls",int(robin),label,c,[i for i in range(-4,9) if i not in scans],
              [row for row in log if not row.startswith("scan ")],flush=True)
        # Isolate a missed physical sample from the slot handler. Never
        # substitute this diagnostic trace for the raw-input comparison.
        if any(i not in scans for i in (1,2,3)):
            sampled = port.copy()
            for i in range(1,5):
                if i not in scans:
                    sampled[g+i-1] = sampled[g+i-2]
            actual.clear()
            mgba.run(rom,["220 input","5 input A","75 input"]+steps+sampled,probe=probe)
            print("sampled",int(robin),label,events(actual),flush=True)
            assert [v[1:] for v in events(actual)]==[v[1:] for v in a]
    def charged(changes,actions):
        return [i for (i,_,ammo),prev in zip(changes[1:],changes) if ammo!=prev[2]]==[
            i for i,pose in actions if pose==50]
    ok = (a==b and [p for _,p in x]==[p for _,p in y]
          and charged(a,x) and charged(b,y))
    print("ok" if ok else "DIFF",int(robin),label,button,c,g,reference[0][0],actual[0][0],
          a,b,x,y,flush=True)
    return ok


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom",type=Path)
    parser.add_argument("--boundaries",action="store_true")
    parser.add_argument("--pose")
    parser.add_argument("--code-cycle",action="store_true")
    parser.add_argument("--contact",action="store_true")
    parser.add_argument("--keep-hit",type=Path)
    parser.add_argument("--double",action="store_true",help="Only L, release, L")
    parser.add_argument("--sweep",action="store_true",help="Change the start of double L by -2 to +3 frames")
    args = parser.parse_args()
    image = args.rom.read_bytes()
    with guard_capture(key_polls) as capture:
        if args.contact:
            for r in (False,True):
                patrol_contact(capture,args.rom,r,args.keep_hit)
            raise SystemExit(0)
        if args.code_cycle:
            for r in (False,True):
                code_cycle(capture,image,r)
            raise SystemExit(0)
        results = [compare(capture,image,r,case) for r in (False,True)
                   for case in scenarios(r,args.boundaries,args.sweep) if (not args.pose or case[0]==args.pose)
                   and (not args.double or case[1]=="double-L")]
    print("Matched",sum(results),"of",len(results))
    assert results and all(results)
