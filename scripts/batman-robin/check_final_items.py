"""Exercise the five final-fight items after the shortened wall route."""
import argparse
import ctypes
from pathlib import Path
from struct import pack

from check_blink import guard_capture
from check_equipment import save_hit, hud_mask
from check_guards import np, presets, pixel
from check_palette_frames import DIAGNOSTIC
from check_vault import cart, check_exit, gba_route, mgba, shortened_image


def reference(slot,keep,robin,difficulty):
    def diagnostic(code):
        anchor = "uint16_t at = c->pc;"
        return cart.finale_diagnostic(code).replace(anchor,anchor+"""
        if (rb(c,0xc8)==12) wb(c,0xbf,(rb(c,0xbf)&240)|%d);
        if (rb(c,0xc8)==13 && %d) wb(c,0xc0,rb(c,0xc0)|1);
        if (at==0x7174 && rb(c,0x27)==0x24 && rb(c,0xc8)==13) wb(c,0x112,200);
        if (at==0x6000 && rb(c,0x27)==0x21 && rb(c,0xc8)==13) {
            static int once;
            if (!once++) {
                wb(c,0x208,0x8a); wb(c,0x209,7); wb(c,0x20a,0x8a);
                wb(c,0x216,%d);
            }
        }""" % (difficulty,robin,slot))

    entry = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
    entry += ["45 input RIGHT","360 input"]+["4 input D","11 input"]*22
    entry += ["905 input","6 input A","539 input","6 input UP","24 input","6 input A",
              "486 input","6 input A","42 input","5 input UP","24 input","5 input A","105 input"]
    climb = ["104 input UP","74 input RIGHT","30 input LEFT","277 input","5 input UP",
             "24 input","5 input A","150 input","94 input RIGHT"]
    with guard_capture(diagnostic) as cap:
        start = 306+sum(int(line.split()[0]) for line in entry+climb)
        images = {start+i:None for i in range(62)}
        _,history = cap(entry+climb+["6 start","1 throw B"]+["1 step"]*60,history=True,images=images)
        for n,image in images.items():
            if keep: save_hit(keep,robin,n-start,"cart",np.frombuffer(image,"u1").reshape(160,200))
        return [np.frombuffer(frame,'u1').reshape(160,200) for frame in images.values()],[(r[204],r[0x216],r[0x208]&31,r[0x20a]&31,r[207]&1,
                 r[0x20c]>>7,r[0x29f8],r[0x29ff],r[0x2c0],int.from_bytes(r[0x2b2:0x2b4],'big'),
                 int.from_bytes(r[0x2b0:0x2b2],'big'),r[0x29fa],r[0x29fd]) for r in history.values() if r[200]==13]


def port(path,slot,keep,lut,robin,src,cart_frames,difficulty):
    state = upper = None
    samples = []
    screens = []
    ref = cart_frames[52]
    address = None
    def observe(frame,memory):
        nonlocal state,upper,address
        n = frame+1668
        if n < 2850:
            return
        if address is None:
            ram = memory[0x03000000]
            region = ctypes.string_at(ram,0x7e00)
            marker = pack("<4i",70,109,0,0)
            assert region.count(marker)==1
            address = ram+region.index(marker)
        state = (ctypes.c_int*612).from_address(address)
        s = state
        if s[237]==7:
            if upper is None:
                upper = n
            if not s[3] and n-upper>25:
                s[0],s[3] = 110,3800
                s[206] = s[234] = 0
            if n-upper==65:
                s[164] = s[173] = 1
        if s[237]==8:
            if n-upper==810:
                s[159],s[164],s[160] = 21,0,1
            if s[231]==1 and s[168]==1:
                s[168],s[173],s[169] = 28,0,1
        if 9<=s[237]<12 and n-upper>1455 and s[275]==(2,4,2)[s[237]-9]:
            for i in range(4):
                s[262+i*9] = 0
        if s[237]==12 and s[236]:
            # Seed before the reveal so the actual HUD is built with this item.
            s[179] = difficulty
            s[178],s[180],s[181],s[190],s[191] = int(robin),slot,(6,18,6,10,34)[slot],10,10
        if s[237]==13 and not samples and not s[305]:
            s[178] = int(robin)
            s[1] = 116 if robin else 109
        if s[237]==13 and s[305]<10 and not samples:
            ctypes.c_uint8.from_address(memory[0x02000000]+1460).value = 200
        if s[237]==13 and samples:
            if len(samples)==53: observe.mask = hud_mask(memory)
            samples.append((s[4],s[180],s[190],s[191],s[583],int(bool(s[203])),s[305],s[310],s[182],s[1]+s[7],s[0]+s[3],s[302],s[306]))

    def route():
        for line in gba_route(lambda:state,lift=True,boss=True,aim=True,yard=True,ledge=True,finale=True):
            yield line
            if line=="103 input RIGHT":
                assert state[237]==13, state[237]
                state[182] = 9
                assert state[180]==slot and state[178]==robin
                samples.append(None)
                # Match 02B0, C4 and the standing pose after the opening run.
                state[0],state[3],state[4],state[584] = src[0 if slot==4 else 3][10],0,1,0
                yield "1 input"
                if slot==4:
                    state[0],state[584] = src[0][10],20
                state[302],state[305],state[306] = src[0][11],src[0][6],src[0][12]
                yield from ["1 input","4 input R","56 input"]
                return
        raise AssertionError("Finale unavailable")

    def capture(frame,video):
        if len(samples)<2:
            return
        lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
        assert 255 not in lcd
        screens.append(lcd)
        if len(samples)==54:
            assert np.array_equal(lcd[10:24,85:116][observe.mask],ref[10:24,85:116][observe.mask]),slot
            if src[-1][7]<src[0][7]:
                # Include the two pixels outside the ordinary left edge.
                assert np.array_equal(lcd[150:156,108:184],ref[150:156,108:184]),difficulty
        if keep:
            save_hit(keep,robin,len(samples)-2,"gba",lcd)

    image = shortened_image(path,True,True,True)
    mgba.run(image,check_exit.retap_direction(route(),lambda:state),probe=observe,video_probe=capture)
    playfield(cart_frames,screens,slot)
    return samples[1:]


def playfield(cart_frames,gba_frames,slot):
    # Match the entire 200x134 area before, during and after contact.
    # Hook frame 21 includes the narrow tether from the top of the room.
    last = -1
    for i in ((18,21,24,34,44) if slot==2 else (18,24,34,44)):
        matches = [j for j in range(i-6,i+7) if j>last and
                   np.array_equal(cart_frames[i][26:],gba_frames[j][26:])]
        assert matches,(slot,i)
        last = min(matches)


def changes(rows):
    return [row for i,row in enumerate(rows) if not i or rows[i-1]!=row]


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    parser.add_argument("--slot",type=int,choices=range(5))
    parser.add_argument("--keep-hit",type=Path)
    parser.add_argument("--robin",action="store_true")
    parser.add_argument("--difficulty",type=int,choices=range(4),default=1)
    args = parser.parse_args()
    hp = (7,9,12,14)[args.difficulty]
    colors = presets(args.candidate/"gamecom2gba.exe")
    colors["diagnostic"] = DIAGNOSTIC
    folders = [args.candidate]
    if args.matrix:
        folders += [args.matrix/name for name in ("grayscale","diagnostic")]
    for item in range(5) if args.slot is None else [args.slot]:
        keep = args.keep_hit/str(item) if args.keep_hit else None
        if keep:
            keep.mkdir(exist_ok=True,parents=True)
        cart_frames,src = reference(item,keep,args.robin,args.difficulty)
        for folder in folders:
            lut = np.full(65536,255,dtype=np.uint8)
            name = "original" if folder==args.candidate else folder.name
            lut[list(map(pixel,colors[name].split(",")))] = [4,2,1,0]
            dst = port(folder/"batman-robin.gba",item,keep if name=="original" else None,lut,args.robin,src,cart_frames,args.difficulty)
            for rows in (src,dst):
                assert all(r[1]==item for r in rows)
                assert rows[0][2:6]==(10,10,0,0) and rows[0][7:10]==(hp,9,339 if args.robin else 332) and rows[0][6] in (3,10),rows[0]
                assert rows[-1][2:6]==(10-(item==0),10-(item==1),int(item==4),0),rows[-1]
                # At X=128 the ice blast interrupts Robin before pose 61.
                interrupted = args.robin and item==1
                assert rows[-1][7:9]==(hp-int(item<2 and not interrupted),9 if item==3 else 2),changes(rows)
                assert (50,59,28,99,1)[item] in [r[0] for r in rows]
                if item!=3:
                    assert {r[9] for r in rows if r[0]==36}=={341 if args.robin else 330},changes(rows)
            if item==4:
                print("coast",changes([r[10] for r in src]),changes([r[10] for r in dst]))
                assert src[-1][10]==dst[-1][10]==140
            for col in (2,3,4,5,6,7,8):
                a,b = (changes([r[col] for r in rows]) for rows in (src,dst))
                if col==6:
                    a,b = a[a.index(10):],b[b.index(10):]
                assert a==b,(item,col,a,b)
            print(name,item,"poses",changes([r[0] for r in dst]),"health",dst[-1][7:9])
