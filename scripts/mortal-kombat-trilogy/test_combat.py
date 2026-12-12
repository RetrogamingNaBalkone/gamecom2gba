"""Cold-boot game.com and GBA contact checks. Read RAM without changing play."""
import ctypes
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from typing import NamedTuple
from uuid import uuid4

from test_animations import KEYS, ORDER, SLOTS, records, reference
from test_specials import opening, t


class State(NamedTuple):
    move: int
    x: int
    hp: int
    meter: int
    victim_move: int
    victim_hp: int
    opponent: int
    y: int


def cartridge(host, fighter, motion, inspect=None):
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
            if inspect:
                inspect(memoryview(data)[p:p+4096])
            result.append(State(*(data[p+j] for j in (0xcb,0xc4,0x272,0x27b,0xdd,0x273,0xdc,0xc5))))
    return result


def native(rom, fighter, motion, inspect=None, *, instant=False, intro=160, destiny=20):
    lines = ["30 legal","1 input START","4 menu","1 input A","20 select"]
    if instant:
        keys="RIGHT RIGHT A UP L R B RIGHT RIGHT A DOWN RIGHT B RIGHT A LEFT LEFT".split()
        lines[3:3]=[line for key in keys for line in ("2 input "+key,"5 input")]
    for key in KEYS[:ORDER.index(fighter)]:
        lines += ["1 input "+key,"8 settle"]
    lines += ["1 input A",f"{destiny} destiny","1 input A","20 tower","1 input A",f"{intro} idle"]
    start = sum(int(line.split()[0]) for line in lines)
    for length, keys in motion:
        buttons = " ".join({"C":"L","D":"R"}.get(k,k) for k in keys.split())
        lines.append(f"{length} input {buttons}")
    result = []
    offset = None
    guards = {move:b"".join(tile for _,_,tile in next(records(rom,fighter,move),()))
              for move in (13,21)}

    air = {move:{b"".join(tile for _,_,tile in pose) for pose in list(records(rom,fighter,move))[1:]}
           for move in (6,7,9)} if any("UP" in keys for _,keys in motion) else {}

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
        if inspect:
            inspect(a,memory)
        if a[20] in air and result and result[-1].move==a[20]:
            oam = ctypes.string_at(memory[0x07000000],22*8)
            count = sum(not oam[i*8+1]&2 for i in range(22))
            assert ctypes.string_at(memory[0x06000000]+0x10000,512*count) in air[a[20]], (frame,a[20])
        if a[20]==34 and result and result[-1].move==34 and a[22]>2:
            guard = next((s.move for s in reversed(result) if s.move!=34),0)
            if guard in guards:
                oam = ctypes.string_at(memory[0x07000000],22*8)
                count = sum(not oam[i*8+1]&2 for i in range(22))
                assert ctypes.string_at(memory[0x06000000]+0x10000,512*count)==guards[guard], (frame,guard)
        result.append(State(a[20],a[17]//16,a[23],a[25],a[47],a[50],a[36],a[18]//16))

    t.mgba.run(rom,lines,probe=observe)
    return result


def rayden_low_kick(rom, host):
    # Bank 20:524C selects idle before 22:653C reads the held direction.
    # D on game.com maps to R. Only the attack button is released.
    motion = [(8,"DOWN"), (5,"DOWN D"), (70,"DOWN")]
    cart = cartridge(host,2,motion)
    def tiles(move):
        return b"".join(tile for _,_,tile in next(records(rom,2,move)))
    standing, low = tiles(0), tiles(17)
    frames = []
    def watch(actor, memory):
        frames.append(ctypes.string_at(memory[0x06000000]+0x10000,max(len(low),len(standing))))
    idle, = [i for i,state in enumerate(cart) if state.move==0]
    assert [s.move for s in cart[idle-1:idle+2]]==[20,0,17]
    for key,move in (("D",20),("B",19),("A",18)):
        frames.clear()
        gba = native(rom,2,[(8,"DOWN"),(5,"DOWN "+key),(70,"DOWN")],watch)
        assert all(s.move in (17,move) for s in gba)
        end=next(i for i,s in enumerate(gba) if i>8 and s.move==17)
        assert gba[end-1].move==move and frames[end+1].startswith(low)
        assert not any(data.startswith(standing) for data in frames[2:])
        released=native(rom,2,[(8,"DOWN"),(5,"DOWN "+key),(70,"")])
        assert released[end].move==0
    repeat=native(rom,2,[(8,"DOWN"),(5,"DOWN D"),(52,"DOWN"),(5,"DOWN D")])
    assert repeat[-1].move==20 and repeat[-6].move==17
    print("Rayden returns directly to held crouch after both kicks and uppercut",flush=True)


def held_crouch(rom, host):
    # Action 17 includes both the low stance and the rise. Checking CB
    # alone missed a periodic return to the rising pose while holding Down.
    motion = [(44,"DOWN"),(36,"")]
    cart = reference(host,3,17,[f"{n} input {keys}" for n,keys in motion])
    assert all((move,step)==(17,0) for move,step,_ in cart[:44])
    rise = next(i for i,row in enumerate(cart) if row[:2]==(17,1))
    idle = next(i for i,row in enumerate(cart) if row[0]==0)
    for fighter in ORDER:
        if fighter in (9,10):
            continue
        low, high = (b"".join(tile for _,_,tile in pose) for pose in records(rom,fighter,17))
        frames = []

        def watch(a,memory):
            tiles = memory[0x06000000]+0x10000
            frames.append((a[20],a[21],ctypes.string_at(tiles,len(low))==low,
                           ctypes.string_at(tiles,len(high))==high))

        native(rom,fighter,motion,watch)
        assert all(row[:2]==(17,0) for row in frames[:44]), fighter
        assert all(row[2] for row in frames[2:44]), fighter
        up = next(i for i,row in enumerate(frames) if row[:2]==(17,1))
        end = next(i for i,row in enumerate(frames) if row[0]==0)
        assert abs(up-rise)<=2 and abs(end-idle)<=2 and frames[up+2][3], (fighter,up,end)
    frames.clear()
    native(rom,3,[(24,"DOWN"),(14,""),(28,"DOWN")],
           lambda a,m: frames.append((a[20],a[21])))
    assert frames[37]==(17,1) and all(row==(17,0) for row in frames[38:])
    print("Held crouch, release and re-press passed",flush=True)


def jumps(play, gba):
    # Reptile, Novice. On the cart, the diagonal punch writes FC to CB.
    for direction,delay,key,attack in (("UP",30,"B",7),("UP LEFT",22,"B",9),
                                       ("UP",18,"A",6),("UP RIGHT",26,"B",9)):
        trace = play(3,[(delay,direction),(6,key),(50,"")])
        assert trace[delay+1].move==attack, (direction,key,trace[delay:delay+3])
        if direction=="UP" and key=="A":
            continue  # The CPU can interrupt this punch.
        end = next(i for i,s in enumerate(trace) if s.move==0)
        if gba:
            assert end==(39 if direction=="UP" else 58), (direction,end)
        else:
            assert abs(end-(43 if direction=="UP" else 61))<=3, (direction,end)
        flight = trace[:end+1]
        assert min(s.y for s in flight)>35 and flight[-1].y==155
        if direction=="UP LEFT":
            assert max(s.x for s in flight[delay:])<=flight[delay].x
        if gba:
            assert max(b.y-a.y for a,b in zip(flight,flight[1:]))<=13
            if direction=="UP RIGHT":
                hit = next(i for i,s in enumerate(flight) if s.victim_hp<75)
                assert [s.victim_hp for s in flight[hit-1:hit+2]]==[75,70,70]
                assert flight[hit-1].move==9 and flight[hit].victim_move==38
    if not gba:
        return
    for side,move in (("LEFT",4),("RIGHT",10)):
        for delay in (1,3,5,6):
            trace = play(3,[(delay,"UP"),(12,"UP "+side)])
            assert trace[-1].move==(move if delay<=5 else 5), (side,delay,trace)
        assert play(3,[(3,side),(6,side+" UP")])[-1].move==move
    for key,attack in (("A",6),("B",9),("D",9)):
        trace = play(3,[(1,"UP RIGHT "+key),(18,""),(2,"A B"),(8,"")])
        assert all(s.move==attack for s in trace[17:25]), (key,trace)
    trace = play(3,[(4,"UP RIGHT"),(6,"A"),(90,"")])
    land = next(i for i,s in enumerate(trace) if s.move==37)
    assert trace[land-1].move==38 and trace[land-1].y>=145
    for boss in (9,10):
        trace = play(boss,[(8,"UP"),(4,"A"),(4,"B")])
        assert all(s.move==5 for s in trace)
    print("Jump attacks, diagonal rolls, airborne contact and landings passed",flush=True)


def combat_rules(rom,host):
    # Cyrax's original action 19 animates without an active attack bit.
    # The GBA marks the extended leg only. Action 20 already works.
    def kick(walk,key):
        return ([(walk,"RIGHT")] if walk else [])+[(6,"DOWN"),(5,"DOWN "+key),(65,"")]
    original = cartridge(host,6,kick(45,"B"))
    assert original[51].move==19 and all(s.victim_hp==75 for s in original)
    for walk,key,damage,reaction in ((0,"B",0,None),(45,"B",3,34),(35,"B",5,38),(45,"D",3,34)):
        poses = []
        def watch_kick(a,memory):
            if a[20]==19:
                poses.append((a[21],rom[a[0]-0x08000000+6]))
        trace = native(rom,6,kick(walk,key),watch_kick)
        if key=="B":
            # A counterattack can interrupt recovery. The miss plays all five.
            assert (2,1) in poses and all(active==(step==2) for step,active in poses)
            if not walk:
                assert {step for step,_ in poses}==set(range(5))
        hit = walk+6+12
        assert trace[hit].move==(19 if key=="B" else 20)
        assert all(s.victim_hp==75 for s in trace[:hit])
        assert all(s.victim_hp==75-damage for s in trace[hit:])
        if damage:
            assert trace[hit].victim_move==reaction and trace[hit].meter==7
        else:
            assert all(s.meter==0 for s in trace)
    print("Cyrax crouching kicks: original, miss, grounded and airborne contact passed",flush=True)

    # 22:62A3 refuses another special until the previous shot retires.
    # A different opening opponent changes how long the hit reaction lasts.
    for fighter,move,side in ((12,28,"RIGHT"),(11,29,"LEFT")):
        motion = [(5,key) for key in ("DOWN","DOWN "+side,side,"C")]*10
        cart_fx, gba_fx = [], []
        def watch(a,memory):
            # First effect's sequence pointer, after the two fighters.
            gba_fx.append(bool(ctypes.c_uint32.from_address(ctypes.addressof(a)+216+4).value))
        original = cartridge(host,fighter,motion,lambda r:cart_fx.append(bool(r[0xcc]&16)))
        port = native(rom,fighter,motion,watch)
        for trace,fx,damage in ((original,cart_fx,18),(port,gba_fx,8)):
            starts = [i for i in range(1,len(trace)) if trace[i].move==move and trace[i-1].move!=move]
            assert len(starts)>=2 and starts[0]==15, (fighter,starts)
            assert fx[95] and trace[95].move!=move and not fx[starts[1]], (fighter,starts)
            assert trace[95].victim_hp==75-damage, trace[95]
            print("Projectile",fighter,starts,flush=True)

    # Instant Aggressor, Night Wolf on Novice. Replay the same opening special.
    for key,expected in (("C",[(28,3),(15,2)]),("",[(28,8+6)])):
        trace = native(rom,8,[(165,key)],instant=True)
        assert trace[0].opponent==5  # Jade, action 28
        hits = [(b.victim_move,a.hp-b.hp) for a,b in zip(trace,trace[1:]) if b.hp<a.hp]
        assert hits==expected, hits

    # Check each side separately. Use the actual simulated refreshes, excluding
    # pauses. Another hit at full charge must not restart the expiration clock.
    for fighter,keys in ((6,[(5,"RIGHT A"),(5,"RIGHT")]*220),(3,[(1950,"DOWN C")])):
        meters = []
        cartridge(host,fighter,keys,lambda r:meters.append(r[0x27b if fighter==6 else 0x27c]))
        full = meters.index(70)
        end = meters.index(0,full)
        assert 74 in meters[full:end] and 200<=end-full<=210, (fighter,full,end)
        meters.clear()
        if fighter==3:
            keys=[(5050,"DOWN C")]
        trace = native(rom,fighter,keys,lambda a,m:meters.append(a[25 if fighter==6 else 52]))
        start = meters.index(70)
        reset = meters.index(0,start)
        assert reset-start==206 and trace[reset].hp and trace[reset].victim_hp
        hit = meters.index(7 if fighter==6 else 2,reset)
        if fighter==6:
            assert trace[hit-1].victim_hp-trace[hit].victim_hp==5
        else:
            blocks=[i for i in range(1,start+1) if trace[i].hp<trace[i-1].hp]
            assert [meters[i] for i in blocks]==list(range(2,71,2))
            assert trace[start].hp==40 and trace[reset].hp==36
            assert [trace[i-1].hp-trace[i].hp for i in range(start+1,reset)
                    if trace[i].hp<trace[i-1].hp]==[2,2]
            assert trace[hit-1].hp-trace[hit].hp==1
        print("Aggressor",fighter,"cart / GBA",end-full,reset-start,flush=True)


def response(rom):
    # Reptile starts out of range. Try to cancel the miss with Back,
    # Forward, R, then hold guard. Timers are sampled after advance().
    for keys,move,startup,recovery in (("DOWN A",18,9,15),("LEFT B",2,12,32),
                                       ("LEFT D",3,12,50),("DOWN B",19,12,30),
                                       ("DOWN D",20,12,15)):
        frames = []
        def watch(a, memory):
            frames.append((a[10],rom[a[0]-0x08000000+6]))
        motion = [(1,keys),(22,""),(3,"LEFT"),(3,"RIGHT"),(3,"D"),(50,"C")]
        trace = native(rom,3,motion,watch)
        first = next(i for i,(_,active) in enumerate(frames) if active)
        assert first+1==startup and frames[first][0]==12, (keys,first)
        assert frames[first+12][0]==-1
        end = startup+12+recovery-1
        assert all(s.move==move and s.victim_hp==75 for s in trace[:end]), keys
        assert trace[end].move==0 and trace[end+1].move==13, (keys,trace[end:end+2])

    turns = []
    def facing(a, memory):
        flips = tuple(bool(ctypes.c_ushort.from_address(
            memory[0x07000000]+slot*8+2).value&4096) for slot in (21,43))
        turns.append((a[17]>a[44],a[19],a[46],flips))
    trace = native(rom,1,[(32,"RIGHT"),(6,"UP RIGHT"),(60,"")],facing)
    land = next(i for i in range(38,len(trace)) if trace[i].move==0)
    assert trace[land-1].move==10 and trace[land].y==155
    assert turns[land][:3]==(True,-1,1) and turns[land+1][3]==(True,False), turns[land:land+2]

    # Let the CPU win. The first knockout and the expired finish window
    # must both display the cartridge's final defeat pose on the floor.
    fallen = b"".join(tile for _,_,tile in list(records(rom,3,26))[-1])
    visible = []
    def defeat(a, memory):
        visible.append(a[20]==26 and a[18]==155*16 and a[17]>=56*16 and
                       ctypes.string_at(memory[0x06000000]+0x10000,len(fallen))==fallen)
    # A short approach selects a replay where the CPU lets Finish Him expire.
    trace = native(rom,3,[(30,"RIGHT"),(5100,"")],defeat)
    starts = [i for i,s in enumerate(trace) if s.move==26 and trace[i-1].move!=26]
    assert len(starts)==2 and trace[starts[1]-1].move==25, starts
    for i in starts:
        assert trace[i].hp==0 and len(visible)>=i+120 and all(visible[i+60:i+120]), i
    print("Startup, whiff recovery, crossover facing and both defeat poses passed",flush=True)


def verify(play, projectile_damage):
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
        strike(fighter,move,[(5,k) for k in ("DOWN","DOWN "+direction,direction,"C")],projectile_damage,(38,41))


if __name__=="__main__":
    rom = Path(sys.argv[1]).read_bytes()
    stage = t.ROOT/"build/mortal-kombat-trilogy"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        host = t.cartridge_host(stage)
        combat_rules(rom,host)
        held_crouch(rom,host)
        rayden_low_kick(rom,host)
        response(rom)
        jumps(lambda f,m: native(rom,f,m), True)
        jumps(lambda f,m: cartridge(host,f,m), False)
        print("Tigerbyte")
        verify(lambda f,m: cartridge(host,f,m),18)
        print("mGBA")
        verify(lambda f,m: native(rom,f,m),8)
    finally:
        shutil.rmtree(stage)
