"""Cold-boot game.com and GBA contact checks. Read RAM without changing play."""
import ctypes
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from typing import NamedTuple
from uuid import uuid4

from test_animations import KEYS, ORDER, SLOTS, records
from test_specials import opening, t


class State(NamedTuple):
    move: int
    x: int
    hp: int
    meter: int
    victim_move: int
    victim_hp: int
    opponent: int


def cartridge(host, fighter, motion):
    lines = opening(fighter)
    for length, keys in motion:
        lines += ["1 watch "+keys]*length
    tape, shots = t.reference.decode_tape(lines)
    data = subprocess.check_output(host, input=tape)
    result = []
    for i, (_, label) in enumerate(shots):
        if label == "watch":
            p = i*t.reference.SNAPSHOT+32000
            assert data[p+0xca] == fighter
            result.append(State(*(data[p+j] for j in (0xcb,0xc4,0x272,0x27b,0xdd,0x273,0xdc))))
    return result


def native(rom, fighter, motion):
    lines = ["30 legal","1 input START","4 menu","1 input A","20 select"]
    for key in KEYS[:ORDER.index(fighter)]:
        lines += ["1 input "+key,"8 settle"]
    lines += ["1 input A","20 destiny","1 input A","20 tower","1 input A","160 idle"]
    start = sum(int(line.split()[0]) for line in lines)
    for length, keys in motion:
        buttons = " ".join({"C":"L","D":"R"}.get(k,k) for k in keys.split())
        lines.append(f"{length} input {buttons}")
    result = []
    offset = None
    guards = {move:b"".join(tile for _,_,tile in next(records(rom,fighter,move)))
              for move in (13,21)}

    def observe(frame, memory):
        nonlocal offset
        if frame <= start:
            return
        bank = memory[0x03000000]
        if offset is None:
            # Match both 108-byte Fighter records before reading their fields.
            ram = ctypes.string_at(bank,32768)
            matches = []
            for p in range(0,len(ram)-215,4):
                if struct.unpack_from("<i",ram,p+36)[0] != fighter:
                    continue
                a = struct.unpack_from("<54i",ram,p)
                if (a[16],a[19],a[23],a[46],a[50]) == (SLOTS.index(fighter),1,75,-1,75):
                    matches.append(p)
            assert len(matches)==1, matches
            offset = matches[0]
        a = (ctypes.c_int32*54).from_address(bank+offset)
        if a[20]==34 and result and result[-1].move==34 and a[22]>2:
            guard = next((s.move for s in reversed(result) if s.move!=34),0)
            if guard in guards:
                oam = ctypes.string_at(memory[0x07000000],22*8)
                count = sum(not oam[i*8+1]&2 for i in range(22))
                assert ctypes.string_at(memory[0x06000000]+0x10000,512*count)==guards[guard], (frame,guard)
        result.append(State(a[20],a[17]//16,a[23],a[25],a[47],a[50],a[36]))

    t.mgba.run(rom,lines,probe=observe)
    return result


def verify(play):
    # 22:69E9 and 22:69F6 accept either guard on a connected low kick.
    for guard, motion in ((13, [(125,"C")]), (21, [(6,"DOWN"),(119,"DOWN C")])):
        trace = play(8, motion)
        hit = next(i for i,s in enumerate(trace) if s.hp<75)
        before, contact, after = trace[hit-1:hit+2]
        assert before.move == guard and before.hp == 75, before
        assert contact.victim_move == 15 and contact.move == 34, contact
        assert contact.hp == after.hp == 74 and after.move == 34, after
        print("Low kick against guard", guard, hit, contact, flush=True)

    for low in (False,True):
        motion = [(6,"DOWN"),(320,"DOWN C")] if low else [(250,"C")]
        trace = play(3,motion)
        hit = next(i for i,s in enumerate(trace) if s.hp<75)
        assert trace[0].opponent==12 and hit>40
        assert all(s.move==(21 if low else 13) for s in trace[9:hit])
        assert trace[hit].hp==74 and trace[hit].move==34, trace[hit]
        end = next(i for i in range(hit,len(trace)) if trace[i].move!=34)
        assert trace[end].move==0 and trace[end].x<trace[hit-1].x and trace[end+1].move==13
        if not low:
            assert (end-hit,trace[hit-1].x,trace[end].x,trace[end+1].move)==(18,40,29,13)
        print("low" if low else "standing","block",hit,end,trace[end].x,flush=True)

    for key, move in (("A",18),("B",19),("D",20),("C",21)):
        for held in (False,True):
            trace = play(3,[(8,"DOWN"),(6,("DOWN " if held else "")+key),(45,"")])
            assert trace[7].move==17
            if held:
                assert trace[12].move==move, (key,trace[12])
            else:
                assert all(s.move==17 for s in trace[8:14])
                assert all(s.move in (17,0) for s in trace[14:40]) and trace[39].move==0
    print("Crouch and release passed for all four buttons",flush=True)

    def strike(fighter, move, motion, damage, reactions):
        trace = play(fighter,motion+[(85,"")])
        hit = next(i for i,s in enumerate(trace) if s.victim_hp<75)
        before, contact, after = trace[hit-1:hit+2]
        assert before.move==move and before.meter==0 and before.victim_hp==75, before
        assert contact.victim_move in reactions and contact.victim_hp==75-damage, contact
        assert contact.meter==after.meter==7 and after.victim_hp==contact.victim_hp, after
        print(fighter,move,"hit",hit,contact,flush=True)

    for fighter in (2,5):
        for key, move in (("B",19),("D",20)):
            strike(fighter,move,[(55,"RIGHT"),(6,"DOWN"),(5,"DOWN "+key)],3,(34,))
    for fighter, move, direction in ((11,29,"LEFT"),(12,28,"RIGHT")):
        strike(fighter,move,[(5,k) for k in ("DOWN","DOWN "+direction,direction,"C")],18,(38,41))


if __name__=="__main__":
    rom = Path(sys.argv[1]).read_bytes()
    stage = t.ROOT/"build/mortal-kombat-trilogy"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        host = t.cartridge_host(stage)
        print("Tigerbyte")
        verify(lambda f,m: cartridge(host,f,m))
        print("mGBA")
        verify(lambda f,m: native(rom,f,m))
    finally:
        shutil.rmtree(stage)
