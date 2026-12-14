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
from check_guards import mgba


@contextmanager
def guard_capture():
    """Share verified files and compiler output, cold boot each input tape."""
    stage = cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        exe,bios,game = cart.prepare_capture(stage,False,cart.guard_clock_diagnostic)
        env = {k:v for k,v in os.environ.items() if not k.startswith("INDY_")}
        def capture(lines):
            tape,frames = cart.decode_tape(cart.BOOT+lines+["1 idle"])
            result = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,
                                    env=env,capture_output=True,check=True)
            assert len(result.stdout) == len(frames)*cart.SNAPSHOT
            return result.stderr.decode().splitlines(),result.stdout[-(cart.SNAPSHOT-32000):]
        yield capture
    finally:
        shutil.rmtree(stage)


def measure_entry(capture,rom, hero, equipment, start, switches=0, alternate=False):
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
    log,ram = capture(steps)
    timer, = [int(line.split()[2]) for line in log if line.startswith("guard 60f4 ")]
    cues = [line.split() for line in log if line.startswith("cue ")]
    assert [r[1] for r in cues] == ["7ecc"]*(3+2*alternate)+["4a00"]
    count, divider = map(int,cues[-1][2:])
    # 20:5819 gates entry on the ten-event divider in every menu route.
    assert 1 <= divider <= 10
    (events,remaining), = [tuple(map(int,line.split()[1:])) for line in log if line.startswith("entry ")]
    assert remaining == 10 and (events-divider)%10 == 0
    assert timer == (count+events)%256
    # The three-scroll route can hit the first boundary at 501,
    # whereas the direct selection reaches it one divider later.
    assert 501 <= events <= 511
    if not switches:
        assert timer == (count-1-(11-divider)%10)%256, (hero,equipment,start,count,divider,timer)
    kind = ram[0x2800]
    assert kind == (3 if timer < 80 else 1 if timer < 160 else 2)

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
    assert guard == (3 if sample < 80 else 1 if sample < 160 else 2)
    return timer,sample,kind,guard,count,divider


def switch_sweep(capture,rom):
    """Include repeated horizontal scrolling and both opening throw slots."""
    misses = wrong = distance = 0
    for wait in (0,10,20,30,40,70):
        for switches in range(6):
            for alternate in (False,True):
                timer,sample,kind,guard,_,_ = measure_entry(capture,rom,wait,0,0,switches,alternate)
                misses += timer != sample
                wrong += kind != guard
                distance += abs((timer-sample+128)%256-128)
                if switches == 3 and wait == 20:
                    assert timer == sample == (229 if alternate else 25)
            print("Hero wait",100+wait,"switches",switches,"cumulative misses",misses,wrong,flush=True)
    print("72 runs, timer misses",misses,"wrong guards",wrong,"total absolute error",distance)
    assert misses <= 45 and wrong <= 7 and distance <= 690


def spawn_sweep(capture,rom, label, delays, route, limits):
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
    if label == "hero":
        assert dividers == {i:{-1-(11-i)%10} for i in range(1,11)}
        print("Timer differences (delay, cartridge, GBA, exit clock, divider)",errors)
    print("Guard differences (delay, cartridge, GBA)",changes)
    print(label,len(delays),"waits,",len(errors),"timer and",len(changes),"guard differences",flush=True)
    if limits:
        assert len(errors) <= limits[0] and len(changes) <= limits[1]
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
    counts = [spawn_sweep(capture,rom,*group,None) for group in groups]
    errors, changes = map(sum,zip(*counts))
    print("Combined Start waits",errors,"timer and",changes,"guard differences")
    # Baseline 922cf409 gives 253 timer and 38 guard errors across these
    # 391 waits. Keep each group visible when the clock estimate changes.
    assert errors <= 230 and changes <= 35


def compare(capture,rom, delay):
    lines = (cart.HERE/"life.txt").read_text().splitlines()[:17]
    lines[1] = f"{100+delay} batman"
    log,ram = capture(lines+["3600 input"])
    spawn = next(int(line.split()[2]) for line in log if line.startswith("guard 60f4 "))
    walks = [int(line.split()[1]) for line in log if line.startswith("walk ")]
    reads = [line.split() for line in log if line.startswith("blink ")]
    expected = {int(k): bool(int(t)&0x18) for _,k,t in reads}
    assert len(reads) == 90 and list(expected) == list(range(90,0,-1)), (delay,reads)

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
        if n < 2300+delay:
            return
        remaining = ctypes.c_uint.from_address(ram+probe.offset+233*4).value
        if remaining and remaining not in actual:
            # A lob occupies OBJ 0 ahead of the hero. Require the complete
            # idle sprite column, so the projectile cannot count as a head.
            objects = [(y,x&511) for y,x in struct.iter_unpack(
                "<HH4x",ctypes.string_at(mem[0x07000000],32))]
            actual[remaining] = any(objects[i:i+3] == [(81,x),(113,x),(145,x)]
                                    for i in (0,1) for x in (76,78))

    mgba.run(rom,["220 input","5 input A","75 input"]+lines+["3600 input"],probe=probe)
    # 26:60F4 has an empty rear slot at the entrance. Only type 2
    # consults 26:6B54 when it finishes its initial walk.
    kind = 3 if spawn < 80 else 1 if spawn < 160 else 2
    print(f"Wait +{delay}, cartridge timer {spawn}, GBA {opening}",flush=True)
    if delay != 15:
        assert opening["type"] == kind and opening["timer"] == spawn, (delay,spawn,opening)
        if kind == 2:
            assert opening["attack"] == (5 if walks[0] >= 128 else 11), (delay,walks,opening)
    else:
        assert spawn == 253 and opening["timer"] in (253,7)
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
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    with guard_capture() as capture:
        if args.switches:
            switch_sweep(capture,rom)
            raise SystemExit
        if args.sweep or args.menus:
            spawn_sweep(capture,rom,"hero",range(101),lambda d:(d,0,0),(16,3))
            if args.menus:
                spawn_sweep(capture,rom,"late hero",range(101,201),lambda d:(d,0,0),(21,1))
                spawn_sweep(capture,rom,"first item",range(0,181,3),lambda d:(0,d,0),(23,3))
                equipment_sweeps(capture,rom)
            raise SystemExit
        # Cross both thresholds and the 8-bit wrap on the Start row.
        for extra in (122,148,430):
            timer,sample,kind,guard,_,_ = measure_entry(capture,rom,0,0,extra)
            assert (timer,kind) == (sample,guard), (extra,timer,sample,kind,guard)
            print("Extra Start wait",extra,"timer",timer,"guard",guard)
        waits = [*range(7),7,10,15,20,25,30,40]
        errors = [compare(capture,rom,i) for i in waits]
        # Guard selection or timer phase can diverge at the longer waits.
        # Keep these in the comparison and report any further loss of agreement.
        limits = [3]*7+[3,3,51,3,3,3,3]
        assert all(n <= limit for n,limit in zip(errors,limits)), errors
        print(f"Visibility differs on {sum(errors)}/{90*len(waits)} ticks")
