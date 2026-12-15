"""Compare opening decisions for fixed input sets. Only actual walk opportunities count."""
from batman_boot import skip_intro
import argparse
from collections import Counter
import ctypes
from math import sqrt
from pathlib import Path
import re
import struct

from check_blink import check_entry, check_walks, guard_capture, mgba, entry_tape, gba_entry
from check_difficulty import route
from check_equipment import pair_menu


def rates(label,cart,gba,choices):
    counts = Counter(cart),Counter(gba)
    print(label,"opportunities",len(cart),len(gba),flush=True)
    for choice in choices:
        n,m = len(cart),len(gba)
        a,b = (c[choice] for c in counts)
        if not n or not m:
            print(choice,a,b,"no estimate")
            continue
        p = a/n
        z = 1.96
        center = (a+z*z/2)/(n+z*z)
        radius = z*sqrt(n*p*(1-p)+z*z/4)/(n+z*z)
        print(choice,f"{a}/{n} vs {b}/{m}",f"[{center-radius:.3f},{center+radius:.3f}]",
              "review" if abs(center-b/m)>radius+1e-10 else "")


def replay_entries(rom,logs):
    """Reuse the unmodified cartridge readings from the 64.2 cold boot logs."""
    seen = {}
    pattern = (r"Route (\d+) (\d+) (\d+) switches (\d+) pair (default|2-4) "
               r"exit (\d+) (\d+) entry (\d+) cart/GBA \((\d+), (\d+)\) .*")
    for path in logs:
        raw = path.read_bytes()
        lines = raw.decode("utf-16" if raw.startswith(b"\xff\xfe") else "utf-8").splitlines()
        count = misses = changes = 0
        for line in lines:
            if not line.startswith("Route "):
                continue
            a,b,c,d,p,x,y,z,t,k = re.fullmatch(pattern,line).groups()
            hero,item,start,switches = map(int,(a,b,c,d))
            timer,kind = int(t),int(k)
            check_entry(timer,kind)
            assert (int(x)+int(z))%256==timer and (int(z)-int(y))%10==0
            steps,reveal = entry_tape(hero-100,item-35,start-25,switches,p=="2-4")
            key = tuple(steps)
            if key not in seen:
                sample,guard = gba_entry(rom,steps,reveal,switches)
                seen[key] = (timer,kind,sample,guard,switches%2)
            else:
                prev,other,sample,guard,_ = seen[key]
                assert (timer,kind)==(prev,other)
            misses += sample!=timer
            changes += guard!=kind
            count += 1
            print(line.rsplit(" (",1)[0],(sample,guard),flush=True)
        assert count
        print(path.name,count,"different timer",misses,"different guard",changes)
    for hero in (0,1):
        group = [r for r in seen.values() if r[-1]==hero]
        if group:
            rates(("unique",hero),[r[1] for r in group],[r[3] for r in group],(1,2,3))
    print("Distinct tapes",len(seen))


def observe(capture,rom,steps,robin):
    # The final idle segment on the standard tape ends 88 frames after reveal.
    end = 300+sum(int(line.split()[0]) for line in steps)
    first = end-88
    lines = []
    n = 300
    for step in steps:
        length,_,*keys = step.split()
        length = int(length)
        if n+length < first-6:
            lines.append(" ".join([str(length),"input",*keys]))
        else:
            lines.extend([" ".join(["1","view",*keys])]*length)
        n += length
    log,history = capture(lines,history=True)
    roll = next(int(l.split()[2]) for l in log if l.startswith("guard 60f4 "))
    kind = history[end][0x2800]
    check_entry(roll,kind)
    walks = check_walks(log)
    cart_pose = (5 if walks[0]>=128 else 11) if walks and kind==2 else None
    original = {n-first:struct.unpack_from(">H",r,0x28ce)[0] for n,r in history.items()
                if r[0x28cd] and first-6<=n<=end}
    actual = {}
    observed = {}
    def probe(n,mem):
        if n<first:
            return
        base = mem[0x03000000]
        if n==first:
            data = ctypes.string_at(base,0x7e00)
            marker = struct.pack("<4i",70,116 if robin else 109,0,0)
            assert data.count(marker)==1,(first,steps)
            probe.address = base+data.index(marker)
        s = (ctypes.c_int*595).from_address(probe.address)
        actual[n-first] = s[12]
        if n==first:
            observed["roll"],observed["kind"] = s[207],s[177]
            check_entry(s[207],s[177])
        if s[177]==2 and s[175] in (5,11) and "pose" not in observed:
            observed["pose"] = s[175]
            assert s[175] == (5 if s[207]>=128 else 11)
    mgba.run(rom,skip_intro()+steps,probe=probe)
    def movement(rows):
        return next((i,x) for i,x in rows.items() if x<90)
    spawned = next(n-first for n,r in history.items() if first-6<=n<=end and r[0x2801])
    assert movement(original)[1] == movement(actual)[1] == 88
    print("cart/GBA",(roll,kind,cart_pose),(observed["roll"],observed["kind"],observed.get("pose")),
          "F8CD",movement(original),movement(actual),"X at 70",original[70],actual[70],
          "from guard spawn",movement(original)[0]-spawned,movement(actual)[0],flush=True)
    return kind,observed["kind"],cart_pose,observed.get("pose")


def compare(rom,patrol):
    with guard_capture() as capture:
        if patrol:
            for switches in (1,3):
                for pair in ((2,4),(4,2)):
                    steps=pair_menu(True,pair)
                    steps[4:4]=["5 input LEFT","190 input","5 input RIGHT","190 input"]*(switches//2)
                    print(switches,pair,end=" ")
                    observe(capture,rom,steps,True)
            return
        for difficulty in range(4):
            for robin in (False,True):
                group=[]
                for wait in range(100,180,5):
                    steps=route(difficulty,robin)
                    steps[steps.index("100 input")]=f"{wait} input"
                    print(difficulty,int(robin),wait,end=" ")
                    group.append(observe(capture,rom,steps,robin))
                a,b,c,d=zip(*group)
                rates((difficulty,int(robin),"spawn"),a,b,(1,2,3))
                rates((difficulty,int(robin),"walk"),list(filter(None,c)),list(filter(None,d)),(5,11))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom",type=Path)
    parser.add_argument("--patrol",action="store_true")
    parser.add_argument("--entries",nargs="+",type=Path,help="Replay reference Route logs on a new build")
    args=parser.parse_args()
    if args.entries:
        replay_entries(args.rom.read_bytes(),args.entries)
    else:
        compare(args.rom.read_bytes(),args.patrol)
