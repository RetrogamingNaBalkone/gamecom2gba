"""Compare first street protection with the cartridge at different hero selection times."""
import argparse
from contextlib import contextmanager
import ctypes
import os
import subprocess
from pathlib import Path
import random
import shutil
import struct
from uuid import uuid4

import replay_cart as cart
from check_guards import batman_tape, mgba


@contextmanager
def guard_capture(diagnostic=cart.guard_clock_diagnostic):
    """Share verified files and compiler output, cold boot each input tape."""
    stage = cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        exe,bios,game = cart.prepare_capture(stage,False,diagnostic)
        env = {k:v for k,v in os.environ.items() if not k.startswith("INDY_")}
        def capture(lines,*,history=False,images=None):
            tape,frames = cart.decode_tape(cart.BOOT+lines+["1 idle"])
            result = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,
                                    env=env,capture_output=True,check=True)
            assert len(result.stdout) == len(frames)*cart.SNAPSHOT
            if images is not None:
                for i,(n,_) in enumerate(frames):
                    if n-1668 in images:
                        images[n-1668] = result.stdout[i*cart.SNAPSHOT:i*cart.SNAPSHOT+32000]
            if history:
                return result.stderr.decode().splitlines(), {
                    n-1668:result.stdout[i*cart.SNAPSHOT+32000:(i+1)*cart.SNAPSHOT]
                    for i,(n,_) in enumerate(frames)}
            return result.stderr.decode().splitlines(),result.stdout[-(cart.SNAPSHOT-32000):]
        yield capture
    finally:
        shutil.rmtree(stage)


def set_clock(memory, ram):
    """Diagnostic only. Copy the reference 0112 and B4 before an actor update."""
    address = memory[0x02000000]+1456
    period,elapsed,_,divider = struct.unpack("<HHBB",ctypes.string_at(address,6))
    assert period == 24576 and elapsed < period and 1 <= divider <= 10
    assert 1 <= ram[0xb4] <= 10
    ctypes.memmove(address+4,bytes((ram[0x112],ram[0xb4])),2)


def check_entry(timer, kind):
    """26:60F4 with empty F808 and C8=0."""
    assert 0 <= timer <= 255
    assert kind == (3 if timer < 80 else 1 if timer < 160 else 2), (timer,kind)


def entry_tape(hero,equipment,start,switches=0,alternate=False):
    """Wait on Batman, the first item and Start independently before confirming."""
    steps = (cart.HERE/"life.txt").read_text().splitlines()[:17]
    for i,extra in ((1,hero),(3,equipment),(5,start)):
        steps[i] = f"{int(steps[i].split()[0])+extra} input"
    steps = [" ".join([n,"input",*keys]) for n,_,*keys in (line.split() for line in steps)]
    if alternate:
        # Select the second and fourth rows and stop on Start.
        steps[4:5] = [step for key in ("DOWN","A","DOWN","DOWN","A","DOWN","DOWN")
                      for step in (f"5 input {key}","25 input")][:-1]
    steps[2:2] = [step for i in range(switches)
                  for step in ("5 input LEFT" if i%2 else "5 input RIGHT","190 input")]
    reveal = 687+hero+equipment+start+195*switches+180*alternate
    return steps,reveal


def gba_entry(rom,steps,reveal,switches):
    result = []
    def probe(n,mem):
        if n == reveal:
            data = ctypes.string_at(mem[0x03000000],0x7e00)
            marker = struct.pack("<4i",70,116 if switches%2 else 109,0,0)
            assert data.count(marker) == 1
            state = struct.unpack_from("<208i",data,data.index(marker))
            result.append((state[207],state[177]))

    mgba.run(rom,["220 input","5 input A","75 input"]+steps,probe=probe)
    (sample,guard), = result
    check_entry(sample,guard)
    return sample,guard


def measure_entry(capture,rom, hero, equipment, start, switches=0, alternate=False, trace=False):
    """Wait on Batman, the first item and Start independently before confirming."""
    steps,reveal = entry_tape(hero,equipment,start,switches,alternate)
    log,ram = capture(steps)
    timer, = [int(line.split()[2]) for line in log if line.startswith("guard 60f4 ")]
    cues = [line.split() for line in log if line.startswith("cue ")]
    assert [r[1] for r in cues] == ["7ecc"]*(3+2*alternate)+["4a00"]
    count, divider = map(int,cues[-1][2:])
    phases = [tuple(map(int,line.split()[1:])) for line in log if line.startswith("phase ")]
    assert len(phases) == len(cues)
    for previous,current,(_,_,ticks) in zip(cues,cues[1:],phases[1:]):
        value,left = map(int,previous[2:])
        assert (int(current[2]),int(current[3])) == ((value+ticks)&255,(left-ticks-1)%10+1)
    # 20:5819 gates entry on the ten-event divider in every menu route.
    assert 1 <= divider <= 10
    (events,remaining), = [tuple(map(int,line.split()[1:])) for line in log if line.startswith("entry ")]
    assert remaining == 10 and (events-divider)%10 == 0
    assert timer == (count+events)%256
    kind = ram[0x2800]
    check_entry(timer,kind)

    sample,guard = gba_entry(rom,steps,reveal,switches)
    print("Route",100+hero,35+equipment,25+start,"switches",switches,
          "pair","2-4" if alternate else "default","exit",count,divider,
          "entry",events,"cart/GBA",(timer,kind),(sample,guard),flush=True)
    if trace:
        print("Hero",100+hero,"switches",switches,"Start",25+start,
              "cue (0112,B4,polls,DAC,ticks)",[(int(c[2]),int(c[3]),*p)
              for c,p in zip(cues[1:],phases[1:])],"entry",events,
              "cart/GBA",(timer,kind),(sample,guard),flush=True)
    return timer,sample,kind,guard,count,divider


def switch_sweep(capture,rom):
    """Include repeated horizontal scrolling and both opening throw slots."""
    misses = changes = distance = 0
    for wait in (0,10,20,30,40,70):
        for switches in range(6):
            for alternate in (False,True):
                timer,sample,kind,guard,_,_ = measure_entry(capture,rom,wait,0,0,switches,alternate)
                misses += timer != sample
                changes += kind != guard
                distance += abs((timer-sample+128)%256-128)
            print("Hero wait",100+wait,"switches",switches,"cumulative differences",misses,changes,flush=True)
    print("72 runs, timer differences",misses,"guard differences",changes,"total absolute error",distance)


def spawn_sweep(capture,rom, label, delays, route):
    errors, changes, dividers = [], [], {}
    for delay in delays:
        timer,sample,kind,guard,count,divider = measure_entry(capture,rom,*route(delay))
        gap = (timer-count+128)%256-128
        dividers.setdefault(divider,set()).add(gap)
        if timer != sample:
            errors.append((delay,timer,sample,count,divider))
        if guard != kind:
            changes.append((delay,kind,guard))
    print("Equipment divider and signed clock change to spawn", sorted(dividers.items()))
    print("Timer differences (delay, cartridge, GBA, exit clock, divider)",errors)
    print("Guard differences (delay, cartridge, GBA)",changes)
    print(label,len(delays),"waits,",len(errors),"timer and",len(changes),"guard differences",flush=True)
    return len(errors),len(changes)


def equipment_sweeps(capture,rom):
    # Compare timing across different waits, including cases where one
    # extra timer tick changes which of the three guards enters.
    rng = random.Random(0x7d8b)
    mixed = [(rng.randrange(201),0,rng.randrange(301)) for _ in range(120)]
    groups = (
        ("Start",range(201),lambda d:(0,0,d)),
        ("late Start",range(210,501,10),lambda d:(0,0,d)),
        ("late hero and Start",range(0,200,5),lambda d:(100,0,d)),
        ("mixed",range(len(mixed)),mixed.__getitem__),
    )
    counts = [spawn_sweep(capture,rom,*group) for group in groups]
    errors, changes = map(sum,zip(*counts))
    print("Combined Start waits",errors,"timer and",changes,"guard differences")


def check_walks(log):
    timers = [int(line.split()[1]) for line in log if line.startswith("walk ")]
    poses = [int(line.split()[1]) for line in log if line.startswith("walk_pose ")]
    assert poses == [5 if t >= 128 else 11 for t in timers], (timers,poses)
    return timers


def walk_sample(state):
    # The old dist stored a running counter at 184. The shared clock
    # stores the B4 divider and a snapshot of 0112 at the actor boundary.
    return state[207] if 1 <= state[184] <= 10 else (state[594]-3)&255


def pause_walk(capture,rom):
    """Observe the two slow walks bracketing the pause, without changing RAM."""
    for paused in (False,True):
        lines = (cart.HERE/"pause.txt").read_text().splitlines()
        steps = batman_tape("pause")
        if not paused:
            lines,steps = lines[:17],steps[:17]
        log,_ = capture(lines+["500 input"])
        walks = check_walks(log)
        observed = []
        frozen = []
        def probe(n,mem):
            if n < 687:
                return
            base = mem[0x03000000]
            if n == 687:
                probe.offset = ctypes.string_at(base,0x7e00).index(struct.pack("<4i",70,109,0,0))
                probe.pose = 0
            state = (ctypes.c_int*595).from_address(base+probe.offset)
            if paused and 783 <= n <= 819 and 1 <= state[184] <= 10:
                # The BIOS cue reloads the divider even though A8 masks T.
                timer = ctypes.string_at(mem[0x02000000]+1456,9)
                frozen.append((timer[4],timer[5],timer[8]))
            pose = state[175]
            if pose in (5,11) and pose != probe.pose:
                observed.append((n,state[174],walk_sample(state),pose))
            probe.pose = pose
        mgba.run(rom,["220 input","5 input A","75 input"]+steps+["500 input"],probe=probe)
        print("Pause",paused,"26:6B54",walks,"GBA (frame,x,timer,pose)",observed,flush=True)
        assert walks[:3] == ([107,29,199] if paused else [107,21,191])
        if frozen:
            assert len(frozen)==37 and len(set(frozen))==1 and frozen[0][1:]==(10,16),frozen
        assert [x for _,x,_,_ in observed[:3]] == [204,188,172]
        for _,_,timer,pose in observed[:3]:
            assert pose == (5 if timer >= 128 else 11), (timer,pose)


def compare(capture,rom, delay):
    lines = (cart.HERE/"life.txt").read_text().splitlines()[:17]
    lines[1] = f"{100+delay} batman"
    log,ram = capture(lines+["3600 input"])
    spawn = next(int(line.split()[2]) for line in log if line.startswith("guard 60f4 "))
    walks = check_walks(log)
    reads = [line.split() for line in log if line.startswith("blink ")]
    expected = {int(k): bool(int(t)&0x18) for _,k,t in reads}
    assert len(reads) == 90 and list(expected) == list(range(90,0,-1)), (delay,reads)
    visible = [bool(int(line.split()[1])) for line in log if line.startswith("visible ")]
    assert visible == list(expected.values()), (delay,visible)

    actual, opening = {}, {}
    def probe(n,mem):
        ram = mem[0x03000000]
        if n == 687+delay:
            probe.offset = ctypes.string_at(ram,0x7e00).index(struct.pack("<4i",70,109,0,0))
            opening["type"] = ctypes.c_uint.from_address(ram+probe.offset+177*4).value
            opening["timer"] = ctypes.c_uint.from_address(ram+probe.offset+207*4).value
        if n < 687+delay:
            return
        if "attack" not in opening and opening["type"] == 2:
            pose = ctypes.c_uint.from_address(ram+probe.offset+175*4).value
            if pose in (5,11):
                opening["attack"] = pose
                opening["walk"] = walk_sample((ctypes.c_uint*595).from_address(ram+probe.offset))
        if n < 2300+delay:
            return
        remaining = ctypes.c_uint.from_address(ram+probe.offset+233*4).value
        if remaining and remaining not in actual:
            # A lob occupies OBJ 0 ahead of the hero. Require the complete
            # idle sprite column, so the projectile cannot count as a head.
            objects = [(y,x&511) for y,x in struct.iter_unpack(
                "<HH4x",ctypes.string_at(mem[0x07000000],32))]
            blink = ctypes.c_uint.from_address(ram+probe.offset+594*4).value
            actual[remaining] = any(objects[i:i+3] == [(81,x),(113,x),(145,x)]
                                    for i in (0,1) for x in (76,78))
            assert actual[remaining] == bool(blink & 0x18), (delay,n,remaining,blink,objects)

    mgba.run(rom,["220 input","5 input A","75 input"]+lines+["3600 input"],probe=probe)
    # 26:60F4 has an empty rear slot at the entrance. Only type 2
    # consults 26:6B54 when it finishes its initial walk.
    print(f"Wait +{delay}, cartridge timer {spawn}, walks {walks}, GBA {opening}",flush=True)
    check_entry(opening["timer"],opening["type"])
    if opening["type"] == 2:
        assert opening["attack"] == (5 if opening["walk"] >= 128 else 11), opening
    assert list(actual) == list(expected), (delay,list(actual))
    errors = sum(actual[k] != expected[k] for k in expected)
    print(f"Hero wait +{delay} refreshes, visibility differs on {errors}/90 ticks",flush=True)
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom",type=Path)
    parser.add_argument("--sweep",action="store_true",help="Compare 101 spawn times only")
    parser.add_argument("--menus",action="store_true",help="Sweep separate waits on the hero, first item and Start")
    parser.add_argument("--switches",action="store_true",help="Compare 72 hero and loadout choices")
    parser.add_argument("--phase",action="store_true",help="Trace menu polls and IRQs around divider changes")
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    with guard_capture() as capture:
        if args.phase:
            pause_walk(capture,rom)
            # Two full equipment cues put Robin just past the 0112 wrap.
            # A type 2 guard here adds 250 points to the grenade double hit.
            measure_entry(capture,rom,0,0,0,1,True,trace=True)
            for switches,centers in enumerate(((15,39,55,67),(9,25,35,67))):
                delays = {0,13,14,15,16,51,52,53,54,59,60,65,66,67}
                for center in centers:
                    delays.update(range(center-3,center+4))
                results = {d:measure_entry(capture,rom,d,0,0,switches,trace=True)
                           for d in sorted(delays)}
                errors = [abs((t-s+128)%256-128) for t,s,*_ in results.values() if t != s]
                wrong = {d+100 for d,(_,_,a,b,_,_) in results.items() if a != b}
                print("Phase differences",switches,len(errors),"guard differences",sorted(wrong))
                for edge in (80,128,160,256):
                    def relative(t):
                        return (t-edge+128)%256-128
                    crossings = [d for d in results if d+1 in results and
                                 -25 <= relative(results[d][0]) < 0 <= relative(results[d+1][0]) <= 25]
                    assert crossings,(switches,edge)
                    print("Switches",switches,"boundary",edge,"hero waits",
                          [(100+d,101+d) for d in crossings],flush=True)
            raise SystemExit
        if args.switches:
            switch_sweep(capture,rom)
            raise SystemExit
        if args.sweep or args.menus:
            spawn_sweep(capture,rom,"hero",range(101),lambda d:(d,0,0))
            if args.menus:
                spawn_sweep(capture,rom,"late hero",range(101,201),lambda d:(d,0,0))
                spawn_sweep(capture,rom,"first item",range(0,181,3),lambda d:(0,d,0))
                equipment_sweeps(capture,rom)
            raise SystemExit
        # Cross both thresholds and the 8-bit wrap on the Start row.
        for extra in (122,148,430):
            measure_entry(capture,rom,0,0,extra)
        waits = [*range(7),7,10,15,20,25,30,40]
        errors = [compare(capture,rom,i) for i in waits]
        print(f"Visibility differs on {sum(errors)}/{90*len(waits)} ticks")
