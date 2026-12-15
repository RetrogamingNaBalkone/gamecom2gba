"""Ordinary life loss and a new game after refusing Continue."""
from batman_boot import skip_intro
import argparse
import ctypes
from pathlib import Path

from check_blink import cart, guard_capture
from check_equipment import pair_menu, hud_mask
from check_guards import mgba, np, pixel, presets
from check_palette_frames import DIAGNOSTIC
from check_supply import locate


def tape(robin,new,port):
    lines = []
    if new:
        for line in (cart.HERE/"game-over.txt").read_text().splitlines():
            length,_,*keys = line.split()
            lines.append(" ".join([length,"input",*keys]))
        lines += ["160 input","5 input A","90 input"]
    lines += pair_menu(robin,(4,5))
    end = 300+sum(int(line.split()[0]) for line in lines)
    use,cycle = ("R","L") if port else ("B","A")
    lines += ["5 use "+use,"56 wait","5 cycle "+cycle,"10 wait","5 use "+use]
    lines += ["30 check"]*(3 if new else 105)
    return lines,end


def scenario(capture,builds,robin,new):
    lines,end = tape(robin,new,False)
    images = {end+i:None for i in [0,61,111]}
    _,history = capture(lines,history=True,images=images)
    def phases(rows):
        result = []
        for n,state in rows.items():
            if not result or state!=result[-1]:
                result.append(state)
        return result
    expected = {}
    for n,r in sorted(history.items()):
        if n<end:
            continue
        assert (r[0xc0]&1,r[0xbf]&15,r[0xc8])==(robin,1,0),(n,r[0xc0],r[0xbf],r[0xc8])
        assert r[0x208]==0 and r[0x209]==4 and r[0x20a]&128
        expected[n]=(r[0x216],r[0x20a]&31,r[207]&1,r[0x2c1],int(bool(r[0xc0]&2)))
    reference = [(1,10,0,3,0),(1,9,0,3,0),(4,9,0,3,0),(4,9,1,3,0)]
    if not new:
        reference += [(4,9,1,2,0),(4,9,1,2,1),(4,9,1,2,0)]
    assert phases(expected)==reference,(robin,new,phases(expected))
    lines,_ = tape(robin,new,True)
    for name,rom,lut in builds:
        states = {}
        masks = {}
        def probe(n,mem):
            if n<end:
                return
            if n==end:
                probe.address = locate(mem,robin)
            s = (ctypes.c_int*585).from_address(probe.address)
            assert (s[178],s[179],s[237],s[181])==(robin,1,0,48),(n,s[178:182],s[237])
            assert ctypes.c_uint32.from_address(mem[0x02000000]+684).value==2,n
            states[n] = (s[180],s[191],s[583],s[232],int(bool(s[233])))
            if n in images or n==end+3200:
                masks[n]=hud_mask(mem)
        def video(n,frame):
            if n not in masks:
                return
            lcd=lut[np.frombuffer(frame[2],"<u2").reshape(160,240)[:,20:220]]
            ref=np.frombuffer(images[n if n in images else end+111],"u1").reshape(160,200)
            mask=masks[n]
            assert mask.any() and np.array_equal(lcd[10:24,85:116][mask],ref[10:24,85:116][mask]),(robin,new,n)
        mgba.run(rom,skip_intro()+lines,probe=probe,video_probe=video)
        assert phases(states)==reference,(robin,new,phases(states))
        print(name,robin,"new" if new else "life",[(n,v) for n,v in states.items() if states.get(n-1)!=v])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    args=parser.parse_args()
    colors=presets(args.candidate/"gamecom2gba.exe")
    colors["diagnostic"]=DIAGNOSTIC
    paths={"original":args.candidate}
    if args.matrix:
        paths.update({key:args.matrix/key for key in ("grayscale","diagnostic")})
    builds=[]
    for name,folder in paths.items():
        lut=np.full(65536,255,dtype=np.uint8)
        lut[list(map(pixel,colors[name].split(",")))]=[4,2,1,0]
        builds.append((name,(folder/"batman-robin.gba").read_bytes(),lut))
    with guard_capture(None) as capture:
        for new in (True,False):
            for robin in (False,True):
                scenario(capture,builds,robin,new)
