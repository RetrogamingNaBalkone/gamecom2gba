"""Check the vault fight and Level 2 handoff with two separate console diagnostics."""
from batman_boot import skip_intro
import argparse
from collections import Counter
import csv
import ctypes
import os
from pathlib import Path
from shutil import rmtree
from struct import pack, unpack_from
from uuid import uuid4

from PIL import Image

import check_exit
import replay_cart as cart
from check_guards import mgba, np, pixel, presets
from check_palette_frames import DIAGNOSTIC, batman_tape, check_batman_bezel


def token_replay(entry,out,section):
    cart.replay(entry+["1 view"]*8+["1 view RIGHT"]*6+["1 view DOWN"]*26+["1 view"]*8,
                out/"token",token=section,effects=True)


# Room, slot in 0300..0305, initial counter, aim from center.
PROP_ROUTES = {
    "09-left": (0,6,["30 view LEFT DOWN"]),
    # 2A:743C ends at Y 148. Another downward poll reaches 149.
    "09-middle": (1,6,["12 view LEFT DOWN","5 view LEFT"]),
    "09-right": (2,6,["30 view RIGHT DOWN"]),
    "09-high-left": (3,8,["30 view LEFT"]),
    "09-high-center": (4,10,["9 view UP"]),
    "09-low-right": (5,6,["10 view RIGHT DOWN","7 view RIGHT","6 view DOWN"]),
    "10-low-right": (0,6,["12 view RIGHT DOWN","11 view RIGHT"]),
}


VEHICLES = ("10-tractor-first","10-truck-first")


def yard_shots(item, button):
    def held(steps):
        # Capture DA, DD and DE every refresh during the approach.
        frames = []
        for step in steps:
            count,keys = step.split(" ",1)
            frames.extend(["1 "+keys]*int(count))
        return frames

    if item in VEHICLES:
        fire = ["1 view "+button]*5+["1 view"]*25
        if item == "10-tractor-first":
            return (held(["5 view DOWN LEFT","31 view LEFT"])+fire*18+
                    held(["13 view RIGHT UP","17 view RIGHT"])+fire*17)
        return (held(["10 view UP"])+fire*14+
                held(["15 view DOWN LEFT","21 view LEFT"])+fire*15)
    if item in PROP_ROUTES:
        aim = held(PROP_ROUTES[item][2])
        return aim+(["1 view "+button]*5+["1 view"]*25)*17
    if item == "10-truck":
        # Release after the seventh hit is in flight so the next throw
        # cannot cover the windshield during the final comparison.
        return (held(["10 view UP"])+(["1 view "+button]*5+["1 view"]*25)*12+
                ["1 view UP"]*10+["1 view"]*205)
    if item == "11-crate":
        return held(["3 view LEFT UP","5 view LEFT"])+(["1 view "+button]*5+["1 view"]*25)*11
    side = "RIGHT" if item.endswith("health") else "LEFT"
    down = 8 if side == "RIGHT" else 5
    aim = held([f"{down} view DOWN {side}",f"{36-down} view {side}"])
    if item == "11-health":
        # Release before a third throw can obscure the post-contact view.
        return aim+(["1 view "+button]*5+["1 view"]*25)*2+["1 view"]*120
    return aim+(["1 view "+button]*5+["1 view"]*25)*(18 if item == "10-auto" else 11)


SPENT_YARD = object()
# On the shortened yard route, direct entry advances the first playable
# last-room refresh by 127 frames relative to confirming the default pair.
YARD_SKIP = 127


def reference(out, lift=False, vines=False, boss=False,aim=False,yard=False,ledge=False,cover=False,cliff=False,finale=False,duo=False,ending=False,timeout=False,ray=False,shards=False,grille=None,token=None,reward=None,wall_loss=False,vine_return=False,vine_mouth=False):
    if reward:
        entry = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
        cart.replay(entry+["45 input RIGHT","303 input"]+["1 view"]*22+
                    ["1 view RIGHT"]*6+["1 view DOWN"]*20,out/"reward",reward=reward,effects=True)
        return
    if token == 7:
        entry = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
        token_replay(entry+["45 input RIGHT","317 input"],out,token)
        return
    if boss:
        entry = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
        steps = entry+["9 input RIGHT"]*5+["9 input"]*40+["4 input D","11 input"]*22
        if duo:
            # Leave F9E8 and F9F0 untouched. Use all ten throws after landing.
            cycle = ["4 view D","9 view"]*4+["13 view RIGHT"]
            steps += ["550 input"]
            # Sample every refresh through the first recoil, keeping the
            # same D edges and directional holds as the full fight.
            steps += ["1 "+line.split(" ",1)[1] for line in cycle*3
                      for _ in range(int(line.split()[0]))]
            steps += cycle*22
            steps += ["21 view LEFT","45 view"]+["4 view B","7 view"]*42+["1 view"]*490
            cart.replay(steps,out/"duo",boss=True)
            return
        if cover:
            steps += ["905 input","6 input A","138 input"]
            steps += ["1 view LEFT DOWN"]*15+["1 view LEFT"]*15+["1 view B"]*9+["1 view"]*48
            steps += (["1 view B"]*5+["1 view"]*25)*8+["1 view B"]*120
            cart.replay(steps,out/"cover",cover=True)
            return
        if yard:
            if isinstance(yard,str):
                room = int(yard[:2])
                steps += ["905 input","6 input A","138 input"]
                if room == 9:
                    cart.replay(steps+yard_shots(yard,"B"),out/"items",cover=True)
                    return
                steps += ["228 input"] if room == 10 else ["401 input","6 input UP","24 input","6 input A","152 input"]
                cart.replay(steps+yard_shots(yard,"B"),out/"items",yard=room)
                return
            steps += ["905 input","6 input A","138 input"]+["1 view"]*401
            steps += ["6 input UP","24 input","6 input A"]+["1 view"]*486
            steps += ["6 input A","42 input","5 input UP","24 input","5 input A","105 input"]
            if cliff:
                if wall_loss:
                    # Sample the slow damage cycle sparsely and every refresh of each fall.
                    steps = [line.split()[0]+" input"+"".join(" "+k for k in line.split()[2:]) for line in steps]
                    last = 5337
                    for n in range(5338,8910):
                        if n-last >= 12 or any(-3 <= n-start <= 125 for start in (6249,7464,8673)):
                            steps.append(f"{n-last} fall")
                            last = n
                    cart.replay(steps,out/"loss",cliff=True)
                    return
                steps += ["32 input"]+(cart.HERE/"cliff.txt").read_text().splitlines()
                i = steps.index("888 climb UP")
                # At 6449 the LCD is one two-pixel climb step behind C6.
                # Refresh 6451 shows Y 2917 before the next timer event.
                steps[i:i+1] = ["770 wall UP","118 climb UP"]
                cart.replay(steps,out/"cliff",cliff=True)
                return
            if ledge:
                steps += ["2 view UP"]*52+["2 view RIGHT"]*37+["2 view LEFT"]*15+["1 view"]*277
                steps += ["5 input UP","24 input","5 input A"]
                if finale:
                    steps += ["150 input","94 input RIGHT"]
                    if shards:
                        cart.replay(steps+["1 view"]*245,out/"shards",shards=True)
                        return
                    if ray:
                        held = 66 if ray == "right" else 27
                        cart.replay(steps+["1 view RIGHT"]*held+["1 view"]*(98-held),out/"ray",
                                    ray=ray,effects=True,watch_frames=(6100,6190))
                        return
                    if timeout:
                        # Stop attacking during pose 24. Wait through all 179
                        # half-seconds and the entire GAME OVER message.
                        steps += ["4 view D","12 view"]*98
                        steps += ["1 view"]*400+["12 view"]*475+["1 view"]*1000
                        cart.replay(steps,out/"finale",finale=True)
                        return
                    steps += ["4 view D","12 view"]*104
                    steps += ["57 input RIGHT"]+["4 view D","9 view"]*35
                    steps += ["270 input RIGHT","75 input"]+["4 view D","9 view"]*36
                    steps += ["585 input LEFT","30 input"]+["4 view C","22 view","4 view C","144 view"]*2
                    steps += ["41 input RIGHT","15 input"]+["4 view C","22 view","4 view C","4 view D","102 view"]*11
                    steps += ["5 input RIGHT","5 input C","150 view","27 input RIGHT","16 input"]
                    steps += ["4 view C","22 view","4 view C","6 view","4 view D","96 view"]*9
                    steps += ["4 view C","22 view","4 view C","6 view","4 view D"]+["1 view"]*(2100 if ending else 190)
                    cart.replay(steps,out/"finale",finale=True,effects=not ending)
                    return
                steps += ["2 view"]*230
                cart.replay(steps,out/"ledge",ledge=True)
                return
            steps += ["1 view"]*32+["2 view UP"]*38
            cart.replay(steps,out/"yard",yard="spent" if yard is SPENT_YARD else True)
            if yard is SPENT_YARD:
                return
            # Keep the independent wall tape on its original CPU timing.
            wall = [line.replace(" view"," input") for line in steps[:-108]]
            cart.replay(wall+steps[-108:],out/"wall",yard="wall")
            return
        if aim:
            cart.replay(steps+["1 view"]*905+["1 view A"]*6+["1 view"]*385,out/"aim",aim="cleared")
            cart.replay(steps+["905 input","6 input A"]+["1 view"]*90,out/"stock",aim=True)
            return
        cart.replay(steps+["1 view"]*850,out/"boss",boss=True,effects=True,watch_frames=(3880,4026))
        with (out/"boss/effects.csv").open(newline="") as stream:
            log = [(int(r["frame"]),r["pc"],r["value"]) for r in csv.DictReader(stream)]
        assert log == [(3985,"7c5d","13"),(3986,"4b09","00")],log
        for n in (3984,3985,3986):
            ram = (out/f"boss/{n:06}-view.ram").read_bytes()
            assert ram[0x2c0] == 17 and ram[0x2c8] == (19 if n == 3985 else 0)

        # Defeat the first boss, then walk into the second boss's grab.
        release = steps+["550 input"]+(["4 input D","9 input"]*4+["13 input RIGHT"])*25
        cart.replay(release+["12 input LEFT","665 input RIGHT"]+["1 view RIGHT"]*120,
                    out/"release",boss=True,effects=True,watch_frames=(6030,6148))
        with (out/"release/effects.csv").open(newline="") as stream:
            log = [(int(r["frame"]),r["pc"],r["value"]) for r in csv.DictReader(stream)]
        assert log == [(6088,"4c7c","13"),(6089,"4b09","00")],log
        for n,hero,enemy in ((6036,38,25),(6058,39,26),(6087,39,26),(6088,40,27),
                             (6104,41,27),(6117,42,4),(6128,42,4),(6129,1,4)):
            ram = (out/f"release/{n:06}-view.ram").read_bytes()
            assert (ram[0xcc],ram[0x29f0]) == (hero,enemy),n
            assert ram[0x2c0] == (13 if n < 6129 else 6) and ram[0x2c8] == (19 if n == 6088 else 0),n
        for n,stage,door in ((3179,7,1),(3187,7,0),(3355,8,0)):
            ram = (out/f"boss/{n:06}-view.ram").read_bytes()
            assert (ram[0xc8],ram[0x21e]) == (stage,door)
        return
    if grille:
        entry = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
        cart.replay(entry+["9 input RIGHT"]*5+["300 input"]+["1 view"]*190,out/"grille",grille=grille)
        return
    if vines:
        entry = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
        if vine_mouth:
            cart.replay(entry+["9 input RIGHT"]*5+["9 input"]*32+["3 view"]*50,
                        out/"vines",vine_mouth=True)
            return
        if vine_return:
            cart.replay(entry+["9 input RIGHT"]*5+["9 input"]*32+["3 view"]*65,
                        out/"vines",vine_return=True)
            return
        cart.replay(entry+["9 input RIGHT"]*5+["9 input"]*32+["3 view"]*140,out/"vines",vines=True)
        return
    if lift:
        entry = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
        cart.replay(entry+["9 input RIGHT"]*5+["1 view"]*270,out/"lift",lift=True)
        cart.replay(entry+["9 input RIGHT"]*5+["3 view"]*51,out/"fall",falling_guard=True)
        for n in range(2614,2642,3):
            ram = (out/f"fall/{n:06}-view.ram").read_bytes()
            for slot,x in ((0x2810,140),(0x28d4,55)):
                assert unpack_from(">BHH",ram,slot) == (
                    15 if n < 2641 else 1,x,min(104,53+2*(n-2614))
                ), (n,slot)
        cart.replay(entry+["9 input RIGHT"]*5+["9 view"]*62,out/"upper",upper=True)
        return
    # First run keeps three lives and spawns the smaller pair of guards.
    entry = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
    if not token:
        cart.replay(entry+["36 input","6 input C"]+["1 view"]*285,out/"entry",vault=True)
    # The long fight uses the stock menu code for extra lives on game.com.
    steps = list(check_exit.route(False))[:30]
    steps += ["36 input","6 input C","240 input"]+["4 input D","10 input"]*15
    for direction, count in (("RIGHT",58),("LEFT",100),("RIGHT",70)):
        steps += ["33 input "+direction,"5 input D","12 input"]*count
    clock = 1968
    tape = []
    for step in steps:
        length, _, *keys = step.split()
        end = min(clock+int(length),10910)
        while clock < end:
            n = min(end,max(clock+1,10319))
            tape.append(" ".join([str(n-clock),"hit" if n >= 10320 else "input",*keys]))
            clock = n
        if clock == 10910:
            break
    if token == 5:
        token_replay(tape+["480 input","4 input","6 input A","40 input","5 input UP",
                           "24 input","6 input A","135 input"],out,token)
        return
    tape += ["1 scene"]*480+["4 input","6 input A","40 input","5 input UP","24 input","6 input A","110 level"]
    cart.replay(tape,out/"fight",vault=True)
    for n,lock in ((10320,3),(10343,4),(10444,5),(10545,6),(10794,7),(10883,8),(10897,2)):
        a = (out/f"fight/{n:06}-hit.ram").read_bytes()
        assert a[0x2a38] == 20 and a[0x222] == lock and a[0xd3] == (n > 10320), n
    assert (out/"fight/010910-hit.ram").read_bytes()[0xbe] == 4



def ride(state,boss,aim,yard,ledge,cover,cliff,finale,duo,timeout):
    stops = set()
    for i in range(16000):
        s = state()
        if s[237] == 7:
            assert stops == {(y,n) for y in (964,484) for n in range(4)}, stops
            assert s[206] == s[234] == 30
            if boss:
                yield from ["106 input"]+["4 input B","11 input"]*22
                if yard:
                    if isinstance(yard,str):
                        # The shortened boss tape reaches the yard one
                        # refresh early. Move that wait to the menu, keeping
                        # the first reticle input and all throw times fixed.
                        wait = int(yard == "10-truck" or yard in VEHICLES)
                        yield from [f"{904+wait} input","6 input A"]
                        if yard.startswith("09"):
                            yield "138 input"
                        elif yard.startswith("10"):
                            yield f"{369-wait} input"
                        else:
                            yield f"{730-YARD_SKIP} input"
                        yield from yard_shots(yard,"R")
                        return
                    yield from ["904 input","6 input A",f"{578-YARD_SKIP} input"]
                    yield from ["490 input","6 input A","42 input","5 input UP","24 input","5 input A"]
                    if cliff:
                        yield "137 input"
                        yield from check_exit.climb_wall()
                        yield "165 input"
                        yield "5 input UP"
                        yield "24 input"
                        yield "5 input A"
                        yield "170 input"
                    elif ledge:
                        yield from ["105 input","104 input UP","74 input RIGHT","30 input LEFT",
                                    "277 input","5 input UP","24 input","5 input A"]
                        if finale:
                            yield from ["150 input","103 input RIGHT"]
                            attacks = (["4 input B","9 input"]*4+["6 input RIGHT"])*27
                            recovered = set()
                            for line in attacks+["4 input B","9 input"]*38:
                                if timeout and state()[305] == 24:
                                    # Move the hero clear of the blinking arrow and
                                    # stop the coast before measuring the timer.
                                    for _ in range(60):
                                        if state()[3] >= 66:
                                            break
                                        yield "1 input RIGHT"
                                    assert state()[3] == 66
                                    yield from ["6 input DOWN","6918 input"]
                                    return
                                # A zigzag during each knockdown now takes
                                # five fewer refreshes. Resume the same combo
                                # on the same actor tick after getting up.
                                if line == "9 input" and state()[4] == 47 and state()[232] not in recovered:
                                    recovered.add(state()[232])
                                    line = "4 input"
                                yield line
                            yield from ["282 input RIGHT","30 input"]
                            yield from check_exit.finish_panels(state)
                        else:
                            yield "500 input"
                    else:
                        # Press Up with two counts left on the first lob
                        # (FA29), after the same idle ticks on both systems.
                        yield from ["136 input","150 input UP","80 input"]
                elif duo:
                    # Align the first punch to cartridge refresh 3729.
                    yield "544 input"
                    yield from (["4 input B","9 input"]*4+["13 input RIGHT"])*24
                    yield from ["85 input RIGHT","15 input"]
                    yield from ["21 input LEFT","45 input"]+["4 input R","7 input"]*56
                    # The reduced shaft route enters the yard with a different
                    # health and timer history than the complete campaign.
                    yield from check_exit.clear_rooms(state,expected=[18,13,12])
                    yield from check_exit.dodge_boss(state,health=9)
                elif cover:
                    yield from ["904 input","6 input A","138 input","15 input LEFT DOWN",
                                "15 input LEFT","9 input R","48 input"]
                    yield from ["5 input R","25 input"]*8+["120 input R"]
                elif aim:
                    yield from ["904 input","6 input A","410 input"]
                else:
                    yield "890 input"
            else:
                yield "520 input"
            return
        yield check_exit.lift_input(s,i-1,stops)
    raise AssertionError("Elevator did not reach the upper street")


def room_approach(state):
    """Controller-only approach from the shortened gallery to the vault."""
    assert state()[237] == 3
    for i in range(5000):
        s = state()
        x = s[0]+s[3]
        if x >= 1550 and s[8] == 389:
            break
        key = "RIGHT"
        if s[190] and s[175] and 26 < s[174]-x < 90 and not s[203] and i%8 == 1:
            key += " R"
        elif 15 <= s[4] <= 22 and i%14 == 1:
            key += " A"
        elif s[4] in (54,55,94,52) and s[175] and 0 < s[174]-x <= 50 and i%6 == 1:
            key += " B"
        yield "1 input "+key
    assert (x,s[8],s[182],s[232]) == (1556,389,18,3)
    for i in range(5000):
        s = state()
        if s[236]:
            break
        x = s[0]+s[3]
        key = "LEFT" if x>704 else "RIGHT" if x<698 else "LEFT" if not s[2] else "B" if i%3==1 else ""
        yield "1 input "+key
    assert (s[231],s[236],s[182],s[232]) == (10,1,13,3)
    for i in range(8000):
        s = state()
        if s[237] == 4 or not s[232]:
            break
        key = "RIGHT"
        if i%6 == 1:
            if 15 <= s[4] <= 22:
                key += " A"
            elif s[4] in (54,55,94,52):
                key += " B"
        yield "1 input "+key
    assert (s[237],s[232],s[182],s[234]) == (4,3,11,0)


def gba_route(state,lift=False,boss=False,aim=False,yard=False,ledge=False,cover=False,cliff=False,finale=False,duo=False,timeout=False,room_loss=False):
    yield from skip_intro()+batman_tape("jump")[:17]
    yield from ["28 input RIGHT","6 input B","172 input","6 input A","12 input","6 input A",
                "232 input","24 input RIGHT","313 input","5 input UP","25 input","5 input A","109 input"]
    yield from room_approach(state)
    yield "203 input" if lift else "187 input"
    yield from check_exit.open_vault(state,lift)
    if lift:
        yield "96 input"
        yield from ride(state,boss,aim,yard,ledge,cover,cliff,finale,duo,timeout)
    else:
        assert state()[237] == 5


def check_timeout(folder,events,screens):
    from collections import defaultdict
    def lcd(n):
        with Image.open(folder/f"{n:06}-view.png") as original:
            return np.array(original)

    times = defaultdict(list)
    phases = {}
    for p in sorted(folder.glob("*-view.ram")):
        n = int(p.name[:6])
        if n < 7705 or n > 14172:
            continue
        ram = p.read_bytes()
        assert ram[0x2d5:0x2d9] == bytes([10]*4)
        times[ram[0x2e3]].append(n)
        phases[n] = ram[0xd1]
    assert [row[1] for row in events] == list(times) == list(range(179,-1,-1))
    assert all(lives == 1 and hp == (10,)*4 for _,_,_,lives,hp,_ in events)
    start,end = events[0][0],events[-1][0]
    assert times[179][0] == 7705 and times[0][0] == 14172
    # The final hit occurs at different points in the free-running
    # twelve-tick divider. Compare the 178 complete intervals separately.
    span = end-events[1][0]
    assert abs(span-(times[0][0]-times[178][0])) <= 3,span
    assert abs(end-start-6467) <= 36
    backdrop = lcd(7907)[80:98,176:]
    # 28:6F69 checks D1, which cycles independently of the countdown.
    # A different boss defeat tick can invert the parity of visible values.
    assert all(r[5] == (events[0][5]+i)%12 for i,r in enumerate(events[:-1]))
    # Last two-pixel step before the crouch. No movement during countdown.
    assert events[0][2] in (66,68)
    assert {r[2] for r in events[1:-1]} == {events[0][2]}
    blank = next(screens[r[0]+17][0] for r in events[1:4] if not r[5]&1)
    labels,arrows = {},{}
    for value in range(178,0,-1):
        frames = times[value]
        sample = frames[len(frames)//2]
        ref = lcd(sample)
        phase = phases[sample]
        arrows[phase] = ref[97:108,163:174]
        if phase&1:
            labels[value//2] = ref[80:98,176:]
        else:
            assert np.array_equal(ref[80:98,176:],backdrop)
    assert set(labels) == set(range(1,90)) and len(arrows) == 12
    # The reference exits before showing 00. Take each zero from its own column.
    labels[0] = np.hstack((labels[9][:,:12],labels[10][:,12:]))
    arrow = lcd(7907)[97:108,163:174] != lcd(7945)[97:108,163:174]
    assert arrow.sum() == 69
    visible = []
    for i,(frame,value,_,_,_,phase) in enumerate(events[:-1]):
        if i:
            assert events[i+1][0]-frame in (36,37)
        # On the partial interval the camera stops at +12. The moving
        # cape clears the hint at +15 and crosses the timer corner then.
        digits = screens[frame+(17 if i else 12)][0]
        hint = screens[frame+17][1]
        assert frame+17 < events[i+1][0]
        if phase&1:
            visible.append(value//2)
            area = labels[value//2]
            mask = (area != backdrop) | (digits != blank)
            assert mask.any() and np.array_equal(area[mask],digits[mask]),(value,phase)
        else:
            assert np.array_equal(digits,blank),(value,phase)
        assert np.array_equal(hint[arrow],arrows[phase][arrow]),(value,phase)
    assert visible == list(range(89, -1 if events[0][5]&1 else 0, -1)),visible

    message = lcd(14173)
    hits = [n for n in range(end,end+200) if np.array_equal(screens[n],message)]
    assert hits == list(range(end+1,end+179)),hits[:3]
    assert all(np.array_equal(lcd(n),message) for n in range(14173,14351))
    assert not np.array_equal(lcd(14351),message)
    # At 2A:6094 only the first E is present beneath the question.
    partial,complete = lcd(14351),lcd(14352)
    expected = complete.copy()
    expected[96:112,64:144] = complete[0,0]
    expected[128:144,88:120] = complete[0,0]
    assert np.array_equal(partial,expected) and np.count_nonzero(partial!=complete) == 193
    for offset in range(181):
        assert np.array_equal(screens[end+179+offset],lcd(14351+offset)),offset
    print("Normal timeout",span,"refreshes, 179 digit and hint intervals, 178 GAME OVER frames and Continue matched")


class FightEffects:
    """Track retriggers as well as changes of the active sample ID."""
    def __init__(self,ref):
        with (ref/"effects.csv").open(newline="") as stream:
            commands = [(r["pc"],int(r["value"],16)) for r in csv.DictReader(stream)
                        if int(r["frame"]) >= 5900 and r["value"] != "00"]
        # Tigerbyte records the PC after the write to 02C8.
        assert Counter(commands) == {("7aa7",1):10,("7b62",1):40,("76a3",19):6}
        assert commands[-40:] == [("7b62",1)]*40
        self.previous = None
        self.counts = Counter()

    def observe(self,n,ram,t):
        effect,_,position = (ctypes.c_uint32*3).from_address(ram+760)
        hp,pose,panels = t[182],t[305],tuple(t[555:559])
        if self.previous is not None:
            old,sample,health,boss,targets = self.previous
            start = effect if effect != old or position < sample else 0
            if health != hp:
                event = "damage"
            elif pose == 22 and boss != 22:
                event = "boss"
            elif any(x < y for x,y in zip(panels,targets)):
                event = "panel"
            else:
                event = None
            expected = 19 if event == "damage" else 1 if event else 0
            assert start == expected,(n,event,start,expected)
            if event:
                self.counts[event] += 1
        self.previous = effect,position,hp,pose,panels


class PanelFrames:
    """Compare world-space crops at matching D1 phases on the two routes."""
    def __init__(self,ref):
        self.pending = {}
        # 2B:992A positions, 2B:996E phases. Pairs show each hint on
        # and off, triples cover all three frames of a broken panel.
        for i,x,y,frames in ((4,401,320,(8790,8651)),(5,163,320,(7860,7825)),
                             (6,37,65,(11336,11064)),(7,165,40,(11502,11604)),
                             (1,183,283,(8276,8202,9708)),(2,69,41,(12659,12799,13071))):
            for phase,n in enumerate(frames):
                data = (ref/f"{n:06}-view.ram").read_bytes()
                assert data[0xd1]%len(frames) == phase
                assert bool(data[0x2d5+i%4]) == (i>=4)
                cx,cy = unpack_from(">HH",data,0xc4)
                w,h = (11,11) if i>=4 else ((8,27),(11,31),(12,34))[(phase+i)%3]
                # The player's cape crosses the top of the rightmost hint.
                with Image.open(ref/f"{n:06}-view.png") as original:
                    crop = np.asarray(original)[y-cy:y-cy+h,x-cx:x-cx+w].copy()
                assert crop.shape == (h,w)
                self.pending[i,phase] = x,y,crop

    def observe(self,state,phase,screen):
        for (i,p),(x,y,crop) in list(self.pending.items()):
            if bool(state[555+i%4]) != (i>=4) or phase%(2 if i>=4 else 3) != p:
                continue
            x -= state[3]
            y -= state[7]
            h,w = crop.shape
            if x<0 or y<25 or x+w>200 or y+h>160:
                continue
            diff = screen[y:y+h,x:x+w] != crop
            if i == 4:
                diff[0,:5] = False
                diff[1,0] = False
            if not diff.any():
                del self.pending[i,p]


def reference_rom():
    from hashlib import sha256
    from zipfile import ZipFile
    with ZipFile(cart.ROOT/"originals/batman-robin/Batman & Robin (USA).zip") as archive:
        source = archive.read(archive.namelist()[0])
    assert sha256(source).hexdigest() == cart.SHA256
    return source


def opaque(source,left,top,width,height):
    mask = np.zeros((height,width),bool)
    for y in range(height):
        for x in range(width):
            p = (left+x)*64+(top+y)//4
            bits = source[0x71*16384+p] | source[0x72*16384+p]
            mask[y,x] = bool(bits & (192 >> (2*((top+y)%4))))
    return mask


def check_reward(ref,quota,events,screens):
    life = quota == 2
    slot = 14 if life else 13
    at = 2820 if life else 2822
    with (ref/"effects.csv").open() as stream:
        sounds = [int(row["frame"]) for row in csv.DictReader(stream)
                  if row["value"] == "07" and int(row["frame"]) >= 2800]
    assert sounds == [at]*quota
    result = (8,4,50,(1<<14)|(1<<8)) if life else (20,3,0,1<<13)
    for n in range(2812,2837):
        a = (ref/f"{n:06}-view.ram").read_bytes()
        taken = n >= at
        assert a[0x21e+3*slot] == (0 if taken else 0x21)
        assert a[0x236] == (0 if taken and life else 0x21)
        assert a[0x2e2] == int(taken and life)
        assert (*a[0x2c0:0x2c2],int(a[0x2c4:0x2c8][::-1].hex())) == (
            result[:3] if taken else (8,3,0))
    pick = next(i for i,e in enumerate(events) if e[5])
    assert all(e[2:6] == (8,3,0,0) for e in events[1:pick])
    assert events[pick][6] == 7 and 23 <= events[pick][1] <= 27
    assert all(e[2:6] == result for e in events[pick:pick+15])
    source = reference_rom()
    with Image.open(ref/"002812-view.png") as original:
        top = 132 if life else 130
        region = np.s_[top:top+18,80:100]
        mask = opaque(source,35,81 if life else 63,20,18)
        assert mask.sum() == 336
        icon = np.asarray(original)[region][mask]
        for e in events[5:12]:
            assert np.array_equal(screens[e[0]][region][mask],icon)
    with Image.open(ref/"002836-view.png") as original:
        region = np.s_[16:23,30:36] if life else np.s_[14:24,40:82]
        mask = opaque(source,24,0,6,7) if life else np.ones((10,42),bool)
        expected = np.asarray(original)[region][mask]
        assert any(np.array_equal(screens[e[0]][region][mask],expected) for e in events[pick:pick+10])
    print("Reward",slot,"behind railing, HUD and collection matched",result)


def check_token(ref,section,events,screens):
    upper = section == 7
    slot = 2 if upper else 8
    score = 0 if upper else 9500
    start = 2820 if upper else 11626
    with (ref/"effects.csv").open() as stream:
        sounds = [int(row["frame"]) for row in csv.DictReader(stream)
                  if row["value"] == "07" and int(row["frame"]) >= start-12]
    assert sounds == [start]
    for n in range(start-6,start+15):
        data = (ref/f"{n:06}-view.ram").read_bytes()
        taken = int(n >= start)
        assert data[0x21e+3*slot] == (0 if taken else 0x21)
        assert data[0x2e2] == taken
        assert int(data[0x2c4:0x2c8][::-1].hex()) == score+50*taken
    with Image.open(ref/f"{start+12:06}-view.png") as original:
        digits = np.asarray(original)[16:23,120:182]
    pickup = next(f for f,x,action,points,bits,sound in events if bits)
    for f,x,action,points,bits,sound in events[1:]:
        assert bits == ((1<<slot) if f >= pickup else 0)
        assert points == score+50*(f >= pickup)
        if f == pickup:
            assert 23 <= action <= 27 and sound == 7
        elif f < pickup:
            assert sound != 7
    # The diagnostic cameras move over different tile backgrounds. Read
    # the real ink and opacity pages independently of the converter.
    source = reference_rom()
    mask = np.zeros(digits.shape,bool)
    for j,digit in enumerate(f"{score+50:08}"):
        mask[:,8*j:8*j+6] = opaque(source,6*int(digit),0,6,7)
    assert mask.sum() == (305 if upper else 306)
    assert any(np.array_equal(screens[pickup+i][16:23,120:182][mask],digits[mask])
               for i in range(10))
    print("Level 2 section",section,"token",slot,"one sound, cleared slot and score",score+50)


def check_grille(ref,distance,events,screens):
    hit = distance == 20
    stop = 2841 if hit else 2966
    expected = []
    for n in range(2803,stop+1):
        data = (ref/f"{n:06}-view.ram").read_bytes()
        y = data[0x2a4d] if data[0x2a49] else 0
        assert data[0x2c0] == 20-int(hit and n == stop)
        if not expected or expected[-1][1] != y:
            expected.append((n,y,data[0xcc]))
    assert [v[1] for v in expected] == list(range(53,79 if hit else 161,2))+[0]
    assert len(events) == len(expected), events
    delay = events[1][0]-expected[1][0]
    for (n,y,pose),(f,actual,hp,action) in zip(expected,events):
        assert y == actual and hp == events[0][2]-int(hit and n == stop), (n,events)
        if n > 2803:
            assert abs(f-n-delay) <= (1 if hit else 2), (n,f-delay)
    if hit:
        assert action == pose == 36
        with Image.open(ref/"002842-view.png") as original:
            clear = np.asarray(original).copy()
        # The LCD update can lag the RAM write by two refreshes.
        # Sample each position after its redraw has finished.
        for i,(_,y,_) in enumerate(expected[:-1]):
            n = 2803+3*i
            box = np.s_[y-24:y+3,94:166]
            with Image.open(ref/f"{n:06}-view.png") as original:
                pixels = np.asarray(original)[box]
            mask = pixels != clear[box]
            assert mask.sum() == 891
            start = events[i][0] if i else events[1][0]-3
            assert any(np.array_equal(screens[start+d][box][mask],pixels[mask])
                       for d in (0,1,2,3)), n
    print("Grille distance",distance,"positions",len(events),"health loss",events[0][2]-hp)


def check_shards(ref,events,screens):
    from itertools import groupby
    source = []
    for n in range(6126,6335):
        a = (ref/f"{n:06}-view.ram").read_bytes()
        source.append((n,a[0x2a00],*unpack_from(">HH",a,0x2a01),
                       sum(bool(a[0x2a81+7*i])<<i for i in range(10)),a[0x2c0]))
    def shots(rows):
        return [next(g) for k,g in groupby(rows,lambda r:r[1]) if k][:12]
    original,port = shots(source),shots(events)
    assert [r[1] for r in original] == [r[1] for r in port] == list(range(9,21))
    assert [r[1:4] for r in original] == [r[1:4] for r in port]
    for i,(a,b) in enumerate(zip(original,port)):
        # Compare the exposed beam above the characters. The left shot
        # overlaps Batman's head at its base. The right shot is unobscured.
        delay = 1 if i == 11 else 7
        top = 26
        bottom = 72 if i < 7 else 84
        left,right = (74,134) if i < 7 else (144,200)
        with Image.open(ref/f"{a[0]+delay:06}-view.png") as img:
            expected = np.asarray(img)[top:bottom,left:right]
            actual = screens[b[0]+delay][top:bottom,left:right]
            assert np.array_equal(expected,actual), (a,b,np.count_nonzero(expected!=actual))
    def phases(rows):
        start = next(r for r in rows if r[4] == 1023)
        hit = next(r for r in rows if r[0] > start[0] and not r[4])
        assert start[5] == 20 and hit[5] == 13
        edge = next(r for r in rows if r[1] == 20)
        assert edge[2] > 200
        after = [r for r in rows if edge[0]+4 <= r[0] <= edge[0]+5]
        assert len(after) == 2 and all(not r[4] and not r[1] for r in after)
        return start[0],hit[0]
    sa,ha = phases(source)
    sb,hb = phases(events)
    assert abs((sa-original[0][0])-(sb-port[0][0])) <= 3
    assert abs((ha-sa)-(hb-sb)) <= 2
    # Compare each visible 6x10 sprite immediately before contact.
    with Image.open(ref/f"{ha-1:06}-view.png") as img:
        expected = np.asarray(img)
        actual = screens[hb-1]
        a = (ref/f"{ha-1:06}-view.ram").read_bytes()
        for i in range(10):
            x,y = unpack_from(">HH",a,0x2a82+7*i)
            y -= 223
            assert np.array_equal(expected[y-5:y+5,x-3:x+3],actual[y-5:y+5,x-3:x+3]),i
    print("Both diagonals, ten falling shards, 20 to 13 health and offscreen cancellation",sa,ha,sb,hb)


def check_ray_right(ref,events,screens):
    from itertools import groupby
    def ram(n):
        return (ref/f"{n:06}-view.ram").read_bytes()
    with (ref/"effects.csv").open(newline="") as stream:
        calls = [(int(r["frame"]),r["pc"],r["value"]) for r in csv.DictReader(stream)]
    assert calls == [(6166,"76a3","13"),(6166,"4b09","00")],calls
    source = [(n,ram(n)) for n in range(6101,6191)]
    a = [next(g) for k,g in groupby(source,lambda e:e[1][0x2ac7])]
    b = [next(g) for k,g in groupby(events,lambda e:e[1])]
    assert [r[0] for r in a[1:]] == [6110,6138,6148,6157,6166]
    assert [r[1][0x2ac7] for r in a] == [0,8,9,10,11,0]
    assert [r[1] for r in b] == [0,1,2,3,4,0],b
    for (n,d),r in zip(a[1:],b[1:]):
        assert abs(n-6110-(r[0]-b[1][0])) <= 2,(n,r)
        assert r[13:] == (102,1),r
        assert r[2:5] == (d[0x2c0],unpack_from(">H",d,0x2b0)[0],d[0xc5]),(n,r)
    hit = b[-1]
    assert hit[6] == 36 and hit[8] == 19 and hit[9] == 304*hit[10],hit
    assert ram(6166)[0x295a:0x2965] == bytes.fromhex("02 008e 00a2 016d 0170 fac7")
    assert hit[12] == 3 and all(not r[1] for r in events if r[0]>=hit[0]),hit
    # Check the vertical segment before and after the owner is cleared.
    for n,r in ((6152,b[3][0]+4),(6176,hit[0]+10)):
        x = 119-ram(n)[0xc5]
        with Image.open(ref/f"{n:06}-view.png") as original:
            expected = np.asarray(original)[84:98,x:x+3]
        port = next(e for e in events if e[0] == r)
        u = 119-port[4]
        actual = screens[r][84:98,u:u+3]
        assert np.all(expected==1) == (n < 6166),(n,expected)
        assert np.array_equal(expected,actual),(n,expected,actual)
    print("Rightward ray cancelled at X 160, 20 to 13 health",b[1][0],hit[0])


def check_ray(ref,events,screens):
    from itertools import groupby
    source = []
    for path in sorted(ref.glob("*-view.ram")):
        data = path.read_bytes()
        source.append((int(path.name[:6]),data[0x2ac7],data[0x2c0],
                       unpack_from(">H",data,0x2b0)[0],unpack_from(">H",data,0xc4)[0],
                       data[0x2acc],data[0xcc],unpack_from(">H",data,0x2b2)[0]))
    def changes(rows):
        return [next(group) for _,group in groupby(rows,lambda row:row[1])][:9]
    a,b = changes(source),changes(events)
    assert [r[1] for r in a] == [r[1] for r in b] == [0,1,2,3,4,5,6,7,0], b
    for rows in (source,events):
        hit = next(r for r in rows if r[2] == 13)
        assert hit[1:4] == (1,13,134),hit
    delta = [(y[0]-b[1][0])-(x[0]-a[1][0]) for x,y in zip(a[1:],b[1:])]
    assert max(map(abs,delta)) <= 1, delta
    with (ref/"effects.csv").open(newline="") as stream:
        calls = [(int(r["frame"]),r["pc"],r["value"]) for r in csv.DictReader(stream)]
    assert calls == [(6127,"76a3","13"),(6127,"4b09","00")],calls
    hit = next(r for r in events if r[2] == 13)
    assert hit[8] == 19 and hit[9] == 304*hit[10],hit
    # Compare all 28 actor updates including the five hit poses,
    # four recovery ticks, world position and camera after release.
    def ticks(rows):
        return [next(g) for k,g in groupby(rows,lambda r:(r[1],r[5])) if k[0]][:28]
    left,right = ticks(source),ticks(events)
    assert len(left) == len(right) == 28
    for x,y in zip(left,right):
        assert x[1:] == y[1:8],(x,y)
        assert abs((x[0]-left[0][0])-(y[0]-right[0][0])) <= 1,(x,y)
    # Compare visible strokes away from the character and the boss.
    for i,(left,top,width,height) in enumerate(((139,102,10,3),(132,83,3,8),
            (112,82,18,3),(112,90,3,52),(95,139,17,3),(95,99,3,40),(65,99,30,3)),1):
        # The recovering hero covers the second strip after frame 6139.
        original_frame = a[i][0]+2 if i == 2 else a[i+1][0]-2
        sa = next(r for r in source if r[0] == original_frame)
        port_frame = b[i][0]+2 if i == 2 else b[i+1][0]-2
        sb = next(r for r in events if r[0] == port_frame)
        def strip(pixels,camera):
            return pixels[top:top+height,left-camera:left-camera+width]
        with Image.open(ref/f"{sa[0]:06}-view.png") as original:
            expected = strip(np.asarray(original),sa[4])
            actual = strip(screens[sb[0]],sb[4])
            assert np.all(expected==1) and np.array_equal(expected,actual), (i,sa,sb,expected,actual)
    print("Seven segments, hit at X 134, 20 to 13 health, timing offsets",delta)


def check_wall_loss(folder, samples, screens):
    original = {}
    audio = {}
    for path in sorted(folder.glob("*-fall.ram")):
        ram = path.read_bytes()
        x,y = unpack_from(">HH",ram,0x2b0)
        audio[int(path.stem.split("-")[0])] = (ram[0x2cb],ram[0x2c8])
        original[int(path.stem.split("-")[0])] = (x,y,ram[0xcc],ram[0x2c0],
            *unpack_from(">HH",ram,0xc4),ram[0x20f],ram[0x2c1])
    sound = {n:t[8:] for n,t in samples.items()}
    samples = {n:t[:8] for n,t in samples.items()}
    def changes(data):
        result = []
        for n,t in data.items():
            if not result or t[3] != result[-1][1]:
                result.append((n,t[3]))
        return result
    expected,actual = changes(original),changes(samples)
    assert [hp for _,hp in expected] == [hp for _,hp in actual], (expected,actual)
    starts = []
    for data in (original,samples):
        starts.append([n for n,t in data.items() if t[2]==84 and data[n-1][2]!=84])
    assert len(starts[0]) == len(starts[1]) == 3, starts
    worst = 0
    def tick(data,start,timer):
        return next(n for n in range(start,start+90) if data[n][6]==timer)
    for lives,(a,b) in enumerate(zip(*starts)):
        assert audio[a] == sound[b] == (2,19), (a,audio[a],sound[b])
        for timer in range(30,0,-1):
            i,j = tick(original,a,timer),tick(samples,b,timer)
            # A refresh can cut between 20:4242 and the Y update at 21:6C23.
            settled = i+1 if original[i+1][6] == timer else i
            assert original[settled] == samples[j], (settled,j,original[settled],samples[j])
            worst = max(worst,abs(i-a-j+b))
        for data,start in ((original,a),(samples,b)):
            end = next(n for n in range(start,start+92) if data[n][7]==2-lives)
            assert 85 <= end-start <= 89 and data[end]==(110,3530,62,20,0,3421,0,2-lives)
            track = (audio if data is original else sound)[end][0]
            assert track == (6 if lives == 2 else 2), (end,track)
        drift = b-starts[1][0]-a+starts[0][0]
        assert abs(drift) <= 12, drift
        for off in (30,60,78,100):
            with Image.open(folder/f"{a+off:06}-fall.png") as img:
                # The earlier shortcuts award different scores. Compare the
                # climber first, then the wall and life digit, then Game Over.
                def matches(screen):
                    diff = screen != np.asarray(img)
                    if off == 30:
                        return not diff[60:,80:140].any()
                    if off == 100 and lives == 2:
                        return not diff.any()
                    return not diff[30:].any() and not diff[16:23,30:36].any()
                assert any(matches(screens[n]) for n in range(b+off-6,b+off+7)), (a,b,off)
    assert worst <= 3, worst
    print("Three wall losses, 90 fall ticks, max timing error",worst)


def shortened_image(path,lift,vines,ledge):
    image = path.read_bytes()
    if ledge:
        assert image.count(pack("<I",3421)) == 1
        image = image.replace(pack("<I",3421),pack("<I",436))
    # The lift test also moves the Level 2 gate. Keep the actual shaft,
    # stops, opponents and transition to the upper street intact.
    if lift:
        gate = pack("<4H",0,399,1520,43550)
        assert image.count(gate) == 1
        image = image.replace(gate,pack("<4H",0,399,70,43550))
    for a,b in (((800,2300,65535,2290),(800,2300,65535,60)),
                ((2313,2390,390,750),(76,110,390,750)),
                ((0,2331,389,42,133,300),(0,89,389,42,133,300)),
                ((700,738,13,750),(60,130,13,750)),
                ((141,259,690,1621),(300,389,80,1621))):
        fmt = "<"+"H"*len(a)
        assert image.count(pack(fmt,*a)) == 1
        image = image.replace(pack(fmt,*a),pack(fmt,*b))
    if vines:
        # Seed the 25-column visible part of BG1 with the last viewport.
        image = bytearray(image)
        gate = pack("<2H",2000,3787)
        assert image.count(gate) == 1
        loc = image.index(gate)
        for j in range(50):
            p = loc+8+1000*j
            image[p:p+50] = image[p+950:p+1000]
        image = bytes(image)
    return image


SCENERY = object()


def scenery_room(st, lcd, core):
    """Isolate one collision slot at a time in the live ARM room loop."""
    room = st[237]
    # Inclusive bounds, bank 2A:7437, 7446, 74DD, 749C and restored 741E.
    # Tick 2 keeps the moving parts on the first frame of their cycles.
    records = {
        9: [(545,6,0,111,32,159),(546,6,34,119,63,148),(547,6,275,117,299,159),
            (596,8,0,41,55,108),(597,10,75,22,161,75),(598,6,238,129,261,159)],
        10: [(545,6,260,116,283,153),(546,6,272,88,327,153),
             (547,10,0,10,65,140),(597,10,125,20,151,78)],
        11: [(545,6,0,33,60,153),(546,6,97,49,120,81)],
    }[room]
    size = core.retro_serialize_size()
    snap = ctypes.create_string_buffer(size)
    assert size and core.retro_serialize(snap,size)

    def throw(x,y):
        camera = min(100,max(0,x-100))
        st[290:295] = 14,x-camera,y,camera,0

    for hero in (0,1):
        for slot,hp,x,y,r,b in records:
            assert core.retro_unserialize(snap,size)
            assert st[slot] == hp
            st[178] = hero
            # Keep one guard alive but offscreen, so no enemy absorbs a hit.
            for j in range(4):
                p = 254+9*j
                st[p],st[p+4],st[p+8] = 440,10000,int(j==0)
            for k,*_ in records:
                st[k] = 0
            st[3] = 100 if x >= 200 else 0
            for health,left,top,right,bottom in ([(hp,x,y,r,b)]+
                    ([(5,0,50,78,135)] if room==10 and slot==547 else [])):
                mid,cy = (left+right)//2,(top+bottom)//2
                for a,c,dx,dy in ((left,cy,-1,0),(right,cy,1,0),(mid,top,0,-1),(mid,bottom,0,1)):
                    for miss in (1,0):
                        st[247],st[slot],st[551] = 1,health,0
                        throw(a+dx*miss,c+dy*miss)
                        yield "1 input"
                        assert st[slot] == health-1+miss,(room,hero,slot,a,c,miss,st[slot])
            st[290],st[slot],st[551] = 0,hp,0
            st[548:551] = 0,0,0
            st[599:602] = 0,0,0
            # Restore the normal map after the boundary hits have flashed.
            if room == 11:
                st[slot+3] = 1
            yield "9 input"
            before = lcd().copy()
            score = st[205]
            for h in range(hp-1,2,-1):
                throw((x+r)//2,(y+b)//2)
                yield "1 input"
                assert st[slot] == h,(room,hero,slot,h,st[slot])
                if h == hp-1:
                    yield "5 input"
                    during = lcd().copy()
            assert st[205] == score+100*(hp-3)
            steps = []
            for _ in range(26):
                if not steps or steps[-1] != st[slot]:
                    steps.append(st[slot])
                yield "1 input"
            assert steps == [3,2,1,0],(room,hero,slot,steps)
            if room == 11:
                box = np.s_[40:116,:60] if slot == 545 else np.s_[46:84,93:122]
                after = lcd()[box]
                for a,c in ((before[box],during[box]),(before[box],after),(during[box],after)):
                    assert np.count_nonzero(a!=c)>50,(hero,slot)
        assert core.retro_unserialize(snap,size)
        st[178] = hero
        for p in range(254,290,9):
            st[p],st[p+4] = 440,10000
        st[182] = 12
        for x,y,flag in ((10,103 if room!=9 else 140,1),(289,107 if room!=9 else 140,3)):
            for _ in range(10):
                throw(x,y)
                yield "1 input"
                if st[551] == flag:
                    break
            assert st[551] == flag,(room,hero,x,st[551])
        assert st[182] == 20
    assert core.retro_unserialize(snap,size)
    print("Room",room,len(records),"props, both heroes: edges, damage, debris and pickups")


class LiftPacing:
    """Measure the regular --lift route, including both closed street wipes."""
    def __init__(self):
        self.bank = self.previous = self.last_step = self.last_pixels = None
        self.moving = False
        self.steps = self.frames = self.updates = self.between_ticks = 0

    def observe(self, frame, memory, base, state):
        if state[237] not in (5,6,7):
            return
        bank = ctypes.c_uint32.from_address(memory[0x02000000]+672).value
        assert bank != self.bank, ("missed audio swap",frame,state[237])
        self.bank = bank
        self.moving = False
        if state[237] != 6:
            return
        y = ctypes.c_int.from_address(base+613*4).value
        if state[236]:
            assert y == state[206] and y in (964,484), (frame,y,state[206])
        if self.previous:
            old, tick = self.previous
            if old != y and y < 1424:
                assert old-y == 1, (frame,old,y)
                if self.last_step is not None:
                    assert frame-self.last_step in (3,4), (frame,self.last_step)
                self.steps += 1
                self.between_ticks += tick == state[6]
                self.last_step = frame
        if state[236]:
            self.last_step = None
        self.moving = 4 < y < 1424 and not state[236]
        self.previous = y,state[6]

    def video(self, pixels):
        if self.moving:
            self.frames += 1
            self.updates += pixels != self.last_pixels
        self.last_pixels = pixels

    def check(self):
        assert self.steps == 1420 and self.between_ticks > 700, (self.steps,self.between_ticks)
        assert self.updates * 60 > 22 * self.frames, (self.updates,self.frames)
        print("Moving lift:",self.updates,"updates in",self.frames,"refreshes,",
              self.between_ticks,"shaft steps between actor ticks")


def compare(out,path,colors,lift=False,vines=False,boss=False,aim=False,yard=False,ledge=False,cover=False,cliff=False,finale=False,duo=False,room_loss=False,timeout=False,ray=False,shards=False,grille=None,token=None,reward=None,wall_loss=False,vine_return=False,vine_mouth=False,record_yard=None):
    image = shortened_image(path,lift,vines,ledge)
    lut = np.full(65536,255,dtype=np.uint8)
    lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
    offset = state = upper = opened = entrance = None
    pacing = LiftPacing() if lift and not (vines or grille or token or reward) else None
    counts,locks,quota = set(),set(),set()
    plant_hp = set()
    cover_changes = []
    item_room = int(yard[:2]) if isinstance(yard,str) else 12
    direct_yard = yard and yard is not SCENERY and item_room >= 11
    spent = yard is SPENT_YARD
    stocks = {}
    item_frames = []
    cadence = {}
    scroll_port = {}
    truck_port = []
    vehicle_port = {}
    if item_room < 12:
        slot = PROP_ROUTES[yard][0] if yard in PROP_ROUTES else {"10-truck":4,"10-auto":3,"11-auto":0}.get(yard,1)
    wall_detail = []
    wall = []
    losses = {}
    fight = []
    victory = []
    encounters = []
    opening_hits = []
    room_steps = []
    panels_ui = PanelFrames(out/"finale") if finale and not (timeout or ray or shards) else None
    fight_audio = FightEffects(out/"finale") if panels_ui is not None else None
    panel_phase = 0
    protection = []
    airborne = []
    events = []
    screens = {}
    thrown = []
    diagnostic = False

    def reference_frame(frame):
        n = frame+1668
        if direct_yard and upper is not None and n-upper+2740 >= 4594:
            return n+YARD_SKIP
        return n
    live = latest = None
    def observe(frame,memory):
        nonlocal live
        if diagnostic:
            return
        nonlocal offset,state,opened,panel_phase,upper,entrance
        n = reference_frame(frame)
        if n < 2850:
            return
        ram = memory[0x03000000]
        if offset is None:
            marker = pack("<4i",70,109,0,0)
            region = ctypes.string_at(ram,0x7e00)
            assert region.count(marker) == 1
            offset = region.index(marker)
        if yard is SCENERY:
            live = (ctypes.c_int*602).from_address(ram+offset)
        state = unpack_from("<561i",ctypes.string_at(ram+offset,2244))
        if pacing:
            pacing.observe(frame,memory,ram+offset,state)
        if state[237] == 7 and upper is None:
            upper = n
            assert upper-opened == 6933, upper-opened
        if reward and state[237] == 7 and n-upper >= 61:
            if not events:
                st = (ctypes.c_int*238).from_address(ram+offset)
                st[3] = 3203 if reward == 1 else 2231
                st[7],st[8],st[182],st[232] = 121,271,8,3
                st[205],st[206] = 0,0
                if reward == 2:
                    st[234],st[229] = 0,2
            sound = ctypes.c_uint32.from_address(memory[0x02000000]+760).value
            events.append((n,state[4],state[182],state[232],state[205],state[208],sound))
        if token and state[237] == token and n >= (upper+65 if lift else opened+700):
            if not events:
                st = (ctypes.c_int*238).from_address(ram+offset)
                st[3] = 120 if lift else 201
                # Match the cartridge score once to compare its eight digits.
                st[205] = 0 if lift else 9500
            sound = ctypes.c_uint32.from_address(memory[0x02000000]+760).value
            events.append((n,state[0]+state[3],state[4],state[205],state[208],sound))
        if grille and state[237] == 7 and n-upper > 25:
            if state[3] == 0:
                st = (ctypes.c_int*238).from_address(ram+offset)
                st[0],st[3],st[7],st[8] = 110,381-grille,11,161
                st[206] = st[234] = 0
            y = ctypes.c_uint8.from_address(ram+offset+574*4).value
            if not events or events[-1][1] != y:
                events.append((n,y,state[182],state[4]))
        if vines and state[237] == 7 and state[3] == 0 and n-upper > 25:
            # Wait for the streamed map to finish loading under the wipe.
            # Shift its ring indices with the camera. The patrol and fight
            # code still read actual section 7 world coordinates.
            st = (ctypes.c_int*238).from_address(ram+offset)
            bg = memory[0x06000000]+0xd800
            ids = np.frombuffer(ctypes.string_at(bg,2048),"<u2").reshape(32,32)
            ctypes.memmove(bg,np.roll(ids,475,axis=1).tobytes(),2048)
            st[0],st[3] = 110,3800
            st[206] = st[234] = 0
        # Force the active frame of Batman's standing punch. Hold the
        # timer at 30 until one logic update has processed the contact.
        if vine_mouth and state[237] == 7 and n-upper >= 70 and len(events) < 16:
            st = (ctypes.c_int*238).from_address(ram+offset)
            if state[188] == 29:
                assert state[4] == (6 if len(events)<8 else 50) and state[0]+state[3] == 3910
                events.append((state[156],state[159],state[164]))
            if len(events) < 16:
                i = len(events)%8
                shot = len(events)>=8
                st[4],st[188],st[2] = 50 if shot else 6,30,0
                st[156] = 3910+(-3,-2,46,47,-29,-28,48,49)[i]
                st[157] = st[1]+st[7]-16
                st[158],st[159],st[160],st[164] = (1 if i>=4 else -1),4,2,9
                if shot:
                    st[200],st[201],st[202],st[203],st[204] = 130,st[157]-st[7],1,2,i&1
        if vine_return and state[237] == 7 and n-upper >= 65:
            if n-upper == 65:
                assert (state[158],state[167]) == (-1,1)
                st = (ctypes.c_int*238).from_address(ram+offset)
                st[156],st[165] = 3998,3815
            elif not events or events[-1] != (state[156],state[165]):
                events.append((state[156],state[165]))
        if boss and not (duo or aim) and state[237] == 8 and n-upper+2748 == 3879:
            # Start the grab with the cartridge's actual health. The shortened
            # street and lift route skips part of the damage before this fight.
            hp = (out/"boss/003879-view.ram").read_bytes()[0x2c0]
            assert hp == 17
            (ctypes.c_int*238).from_address(ram+offset)[182] = hp
        if boss and not (duo or aim) and state[237] == 8 and 3880 <= n-upper+2748 <= 4026:
            effect,size,pos,rate = unpack_from("<4I",ctypes.string_at(memory[0x02000000]+760,16))
            thrown.append((n-upper+2748,state[4],state[182],effect,size,pos,rate))
        if boss and state[237] == 7 and n-upper >= 65:
            if n-upper == 65:
                assert state[164] == state[173] == 9
                st = (ctypes.c_int*238).from_address(ram+offset)
                st[164] = st[173] = 1
            else:
                plant_hp.add((state[164],state[173]))
        if duo and state[237] == 9 and state[247]:
            tick = state[247]
            if not room_steps or tick != room_steps[-1][1]:
                if room_steps:
                    prior, step, flight = room_steps[-1]
                    interval = 3
                    if step % 5 == 0:
                        if flight:
                            interval = 2
                        elif 18 < step < 72:
                            interval = 4
                    assert tick == step+1 and n-prior == interval, (prior,step,n,tick)
                room_steps.append((n,tick,bool(state[290] or state[295])))
        if duo and state[237] == 8:
            if 3729 <= n-upper+2748 <= 3923:
                opening_hits.append((state[4],state[0]+state[3],state[159],state[156],state[164]))
            encounters.append((n,state[164],state[173],state[182],state[232],state[190],state[205],state[231],state[168]))
        if aim and state[237] == 8:
            st = (ctypes.c_int*238).from_address(ram+offset)
            if n-upper == 810:
                st[159],st[164],st[160] = 21,0,1
                if spent:
                    st[180],st[181],st[190],st[191] = 1,18,3,7
            if state[231] == 1 and state[168] == 1:
                st[168],st[173],st[169] = 28,0,1
        if direct_yard and upper and n-upper+2740 == 4594+YARD_SKIP:
            # No Up or A between the second room and this reveal.
            assert state[237] == 11, state[237]
        if spent and upper and n-upper+2740 in (4266,4460,4851,5404):
            from check_equipment import hud_mask
            stocks[n] = (state[237],state[180],state[181],state[190],state[191]),hud_mask(memory)
        if room_loss and state[237] in (9,10,11):
            st = (ctypes.c_int*562).from_address(ram+offset)
            if not events:
                st[182] = st[232] = 1
            song = ctypes.c_uint32.from_address(memory[0x02000000]+684).value
            events.append((n,st[182],st[232],st[275],st[284],st[247],song,st[266],(st[561]//18)&255))
        if item_room < 12 and state[237] == item_room:
            if not item_frames:
                # The boss shortcut leaves GBA with 7 HP. Restore the
                # reference 17 HP so both heroes survive the idle tail.
                ctypes.c_int.from_address(ram+offset+182*4).value = 17
                if yard in VEHICLES:
                    # This longer tape crosses the first life boundary.
                    ctypes.c_int.from_address(ram+offset+232*4).value = 3
            if yard in VEHICLES:
                truck = ctypes.c_int.from_address(ram+offset+597*4).value
                vehicle_port[n-upper+2740] = (state[547],truck,state[3],state[0],state[1],state[232])
            index = 547 if item_room == 10 and slot == 3 else 545+slot if slot < 3 else 596+slot-3
            hp = ctypes.c_int.from_address(ram+offset+index*4).value
            item_frames.append((n-upper+2740,hp,state[551],state[182],state[0]+state[3]+10,state[1]+10))
            if record_yard:
                cadence[n-upper+2740] = state[247:249]
            scroll_port[n-upper+2740] = (state[3],state[0],state[1])
            if yard == "10-truck" or yard in VEHICLES:
                truck_port.append((n-upper+2740,state[250],state[248],state[290],state[295]))
        if yard and 9 <= state[237] < item_room and n-upper > 1455:
            st = (ctypes.c_int*290).from_address(ram+offset)
            if st[275] == (2,4,2)[state[237]-9]:
                for i in range(4):
                    st[262+i*9] = 0
        if cover and state[237] == 9:
            st = (ctypes.c_int*552).from_address(ram+offset)
            current = (st[545],st[551])
            if not cover_changes or current != cover_changes[-1][1]:
                cover_changes.append((n-upper+2743,current))
            if n-upper+2743 >= 4555:
                airborne.append((st[290],st[295]))
        if ledge and not finale and state[237] == 13 and state[305] == 1 and not events:
            # Synchronize once, just before 7E4A chooses the opening move.
            from check_blink import set_clock
            ram_tick = (out/"ledge/005964-view.ram").read_bytes()
            assert ram_tick[0x29f8] == 1
            set_clock(memory,ram_tick)
            events.append((n,state[207],ram_tick[0x112]))
        if finale and state[237] == 13:
            t = (ctypes.c_int*561).from_address(ram+offset)
            if panels_ui is not None:
                panel_phase = ctypes.c_uint32.from_address(ram+offset+562*4).value
                fight_audio.observe(n,memory[0x02000000],t)
            if timeout and (not protection or t[233] != protection[-1]):
                protection.append(t[233])
            if shards:
                t = (ctypes.c_int*612).from_address(ram+offset)
                if not events:
                    t[182] = 20
                if t[305] < 10:
                    ctypes.c_uint8.from_address(memory[0x02000000]+1460).value = 100
                if t[305] == 14 and not any(e[1] for e in events):
                    t[302],t[0],t[187] = 150,130,2
                events.append((n,t[610],t[607],t[608],t[571],t[182],t[570]))
            if ray:
                t = (ctypes.c_int*569).from_address(ram+offset)
                if not events:
                    t[182] = 20
                if t[305] < 10 and not any(e[1] for e in events):
                    ctypes.c_uint8.from_address(memory[0x02000000]+1460).value = 0
                if t[305] == 19 and events[-1][11] != 19:
                    t[0] = 114
                    if ray == "right":
                        t[302] = 84
                fx,_,pos,rate = unpack_from("<4I",ctypes.string_at(memory[0x02000000]+760,16))
                events.append((n,t[566],t[182],t[0]+t[3],t[3],t[567],t[4],t[1]+t[7],fx,pos,rate,t[305],t[568],t[563],t[565]))
            if not fight:
                t[232] = 3
            if timeout and t[236] == 1 and (not events or events[-1][1] != t[559]):
                phase = ctypes.c_uint32.from_address(ram+offset+562*4).value
                events.append((n,t[559],t[3],t[232],tuple(t[555:559]),phase))
            current = (t[305],t[310],t[232],t[182],tuple(t[555:559]))
            if not fight or current != fight[-1]:
                fight.append(current)
            if t[236] == 2 and not victory:
                victory.append(n)
        if ledge and state[237] == 12 and not wall:
            # The shortcut arrives with 6 HP, the cartridge has 16.
            (ctypes.c_int*238).from_address(ram+offset)[182] = 16
            wall.append((n,state[232]))
        if cliff and state[237] == 12 and not wall:
            # Match the diagnostic cartridge route once, before the first hit.
            (ctypes.c_int*238).from_address(ram+offset)[182] = 16
            wall.append((n,state[232]))
            if wall_loss:
                (ctypes.c_int*238).from_address(ram+offset)[232] = 3
        elif wall_loss and wall:
            audio = memory[0x02000000]
            losses[n] = (state[0]+state[3],state[1]+state[7],state[4],state[182],
                         state[3],state[7],state[183],state[232],
                         ctypes.c_uint32.from_address(audio+684).value,
                         ctypes.c_uint32.from_address(audio+760).value)
        if state[237] == 3:
            quota.add(state[234])
        if state[237] == 4:
            if entrance is None:
                entrance = n
            # Only the drop comparison uses the shortened cartridge
            # entrance. Align the clock immediately before 26:63D2.
            if not lift and not token and n-entrance==57:
                from check_blink import set_clock
                assert not state[15] and not state[87]
                set_clock(memory,(out/"entry/002680-view.ram").read_bytes())
            if not lift and not token and n-entrance==58:
                assert state[207]>=128 and state[15]==state[24]==15
                print("Vault entry clock aligned to 2680, T",state[207])
            counts.add(state[231])
            locks.add(state[229])
            if state[229]:
                assert state[235] and state[231] == 20
            if state[229] == 6 and not state[236] and opened is None:
                opened = n

    def capture(frame,video):
        nonlocal latest
        if pacing:
            pacing.video(video[2])
        if diagnostic:
            latest = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            assert 255 not in latest
            return
        n = reference_frame(frame)
        if aim and upper is not None and 4084 <= n-upper+2743 <= 4204:
            check_batman_bezel(n-upper+2743,np.frombuffer(video[2],"<u2").reshape(160,240))
        if cliff and not wall_loss and state and state[237] == 12 and state[3] == 68 and state[7] == 2917:
            wall_detail.append(lut[np.frombuffer(video[2],"<u2").reshape(160,240)[83:99,167:188]])
        if wall_loss and losses:
            if state[4] == 84 or not state[232] or state[182] == 20:
                screens[n] = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            return
        if (token or reward) and events:
            screens[n] = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            return
        if lift:
            if not state or state[237] not in (6,7,8,9,10,11,12,13):
                return
        elif not (entrance and 42 <= n-entrance <= 137 or opened and opened+100 <= n <= opened+687):
            return
        if duo and (state[237] > 9 or not encounters or encounters[-1][7:] != (1,0)):
            return
        if timeout:
            if not events:
                return
            lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            assert 255 not in lcd,n
            if events[-1][1]:
                x = 163-state[3]
                screens[n] = (lcd[80:98,176:].copy(),lcd[97:108,x:x+11].copy())
            else:
                screens[n] = lcd
            return
        if (ray or shards) and events:
            screen = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            assert 255 not in screen
            screens[n] = screen
            return
        if panels_ui is not None and state[236] and panels_ui.pending:
            panel_screen = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            panels_ui.observe(state,panel_phase,panel_screen)
        if finale and (not victory or n > victory[0]+230):
            return
        if cliff and (not wall or not state[236] or state[237] != 12):
            return
        if not lift or opened+835 <= n < opened+1120 or state[237] >= 7:
            screen = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            assert 255 not in screen, n
            screens[n] = screen

    def route():
        start = None
        for line in gba_route(lambda:state,lift,boss,aim,yard,ledge,cover,cliff,finale,duo,timeout,room_loss):
            if shards and ledge and wall and line == "150 input":
                yield "365 input"
                return
            if ray and ledge and wall and line == "150 input":
                yield "100 input"
                for _ in range(210):
                    yield "1 input RIGHT"
                    if events and events[-1][2] == 13:
                        break
                yield "71 input"
                return
            if (token or reward) and opened and state[237] == (token or 7):
                break
            yield line
            if wall_loss and wall:
                yield "3650 input"
                return
            if not cliff or not wall:
                continue
            if start is None:
                start = 5369
                continue
            i = len(wall)-1
            if i >= len(tape):
                continue
            start += int(tape[i].split()[0])
            ram = (out/f"cliff/{start:06}-climb.ram").read_bytes()
            x,y = unpack_from(">HH",ram,0x2b0)
            assert state[232] == wall[0][1] and state[182] == ram[0x2c0], (start,state[182],ram[0x2c0])
            wall.append((state[0]+state[3]-x,state[1]+state[7]-y))
        if token or reward:
            for _ in range(500):
                if events:
                    break
                yield "1 input"
            assert events
            yield from ["12 input" if reward else "8 input","6 input RIGHT","26 input DOWN","8 input"]
        if room_loss:
            yield from ["490 input","5 input A","310 input","5 input A","438 input"]
    if cliff:
        tape = (cart.HERE/"cliff.txt").read_text().splitlines()
    inputs = check_exit.retap_direction(route(),lambda:state)
    if yard is SCENERY:
        path = os.environ.get("MGBA_LIBRETRO") or next(
            (Path(os.environ["LOCALAPPDATA"])/"Programs/mGBA").glob("libretro-*/mgba_libretro.dll"))
        core = ctypes.CDLL(str(path))
        core.retro_serialize_size.restype = ctypes.c_size_t
        core.retro_serialize.restype = core.retro_unserialize.restype = ctypes.c_bool
        def sweep():
            nonlocal diagnostic
            room = 9
            for line in inputs:
                yield line
                if live is not None and live[237]==room and live[247]==2 and room<=11:
                    diagnostic = True
                    yield from scenery_room(live,lambda:latest,core)
                    diagnostic = False
                    room += 1
            assert room == 12 and live[237] == 12,(room,live[237])
        return mgba.run(image,sweep(),probe=observe,video_probe=capture,core_path=path)
    mgba.run(image,inputs,probe=observe,video_probe=capture)
    if wall_loss:
        return check_wall_loss(out/"loss",losses,screens)
    assert quota == set(range(26)) and locks == set(range(7)) and max(counts) == 20
    if item_room < 12:
        if record_yard:
            return {k:(screens[upper-2740+k],cadence[k],hp,flags,x,y)
                    for k,hp,flags,_,x,y in item_frames}
        src = []
        truck_source = []
        vehicle_source = {}
        scroll_source = []
        for path in sorted((out/"items").glob("*view.ram")):
            d = path.read_bytes()
            assert d[0xc8] == item_room and d[0xd5] == item_room-7
            if not src:
                assert d[0x2c0] == item_frames[1][3] == 17
            if item_room == 10:
                if yard in VEHICLES:
                    vehicle_source[int(path.name[:6])] = (d[0x303],d[0x304],d[0xda],d[0xdd],d[0xde],d[0x2c1])
                assert d[0xeb] == 0 and d[0xea] in (0,1)
                if d[0x303] != 5:
                    assert d[0xea] == int(d[0x303] < 5)
            src.append((int(path.name[:6]),d[0x300+slot],d[0xfc]>>6,d[0x2c0],d[0xda]+d[0xdd]+10,d[0xde]+10))
            scroll_source.append((d[0xda],d[0xdd],d[0xde]))
            if yard == "10-truck" or yard in VEHICLES:
                truck_source.append((src[-1][0],d[0xd6],d[0xdf],d[0xe0],d[0xe1]))
        if yard in VEHICLES:
            first = int(yard == "10-truck-first")
            turn, duration = (4886,36) if first else (5032,30)
            for rows in (vehicle_source,vehicle_port):
                assert rows[4456][:2] == (10,10) and rows[4456][-1] == 3
                assert rows[turn-1][first] == 0 and rows[turn-1][1-first] == 10
                assert rows[max(rows)][-1] == (3 if first else 2)
            for n in range(turn,turn+duration):
                a,b = vehicle_source[n],vehicle_port[n]
                assert a[2] == b[2] and a[4] == b[4] and abs(a[3]-b[3]) <= (4 if first else 0), (yard,n,a,b)
            assert vehicle_source[n][2:5] == vehicle_port[n][2:5]
            phase = 0
            if not first:
                # Anchor the second target to the first DF=7 on the return
                # sweep. At 2A:6830 this clears D6 after three EE ticks.
                cart_hand,port_hand = ({r[0]:r[1:] for r in rows}
                                       for rows in (truck_source,truck_port))
                assert all(cart_hand[n]==port_hand[n]==(1,6,2,11) for n in range(5032,5037))
                assert cart_hand[5037]==(1,6,2,11)
                assert cart_hand[5038]==port_hand[5037]==(0,7,3,12)
                phase = 1
                # FC.6 repeats the held press at 2A:6FB2. D6, not E1,
                # blocks it until the hand releases. Count actual releases.
                assert cart_hand[5272]==port_hand[5272]==(1,6,2,0)
                assert port_hand[5273]==cart_hand[5277]==(0,7,3,0)
                assert port_hand[5274]==(1,7,3,0) and cart_hand[5274]==(1,6,2,0)
                for rows in (truck_source,truck_port):
                    releases = [r[0] for p,r in zip(rows,rows[1:])
                                if r[0]>=5062 and p[2]!=5 and r[2]==5]
                    assert len(releases)==10, releases
                    print("Tractor to truck hand releases",releases)
            for slot in (first,1-first):
                def changes(data):
                    return [(n,data[n][slot]) for n in vehicle_source
                            if n == 4456 or data[n][slot] != data[n-1][slot]]
                a,b = changes(vehicle_source),changes(vehicle_port)
                print(yard,slot,a,b,flush=True)
                assert [v for _,v in a] == [v for _,v in b] == list(range(10,-1,-1))
                limit = (1,2)[slot] if first else 4
                offset = phase if slot==1 else 0
                assert max(abs(x-y-offset) for (x,_),(y,_) in zip(a,b)) <= limit, (yard,slot,a,b)
                if offset:
                    assert [x-y for (x,_),(y,_) in zip(a,b)] == [0,2,2,4,5,2,3,5,5,4,4]
            if first:
                # The last hit must free a slot for a new throw before
                # moving left. Both slots then reject the press at 4922.
                for samples in (truck_source,truck_port):
                    accepted = [a[0] for prev,a in zip(samples,samples[1:])
                                if not prev[1] and a[1] and a[0] <= 5012]
                    assert accepted == [4466,4496,4556,4586,4646,4676,
                                        4736,4766,4826,4856,4952,5012], accepted
                    busy = next(a for a in samples if a[0] == 4922)
                    assert busy[3:] == (11,6) and not busy[1], busy
                    print("Truck to tractor",accepted,"slots at 4922",busy[3:])
            # Both BG layers must stay clear after the second destruction.
            # Sample the cab and the rear windshield in world coordinates.
            end = max(vehicle_source)
            cam = vehicle_source[end][2]
            contact = None
            if not first:
                # The cartridge displays the flash one refresh after
                # damage. GBA shows it on the contact refresh itself.
                contact = next(r[0] for p,r in zip(src,src[1:])
                               if end-16<=r[0]<end-1 and r[3]<p[3])
                assert contact == 5561
                for rows in (src,item_frames):
                    assert [hp for n,_,_,hp,*_ in rows if contact-1<=n<=contact+1]==[19,18,18]
            for frame in range(end-16,end-1):
                with Image.open(out/f"items/{frame:06}-view.png") as im:
                    ref = np.asarray(im)
                    lcd = screens[upper-2740+frame-(frame==contact)]
                    for box in (np.s_[48:85,19-cam:55-cam],np.s_[30:76,130-cam:148-cam]):
                        assert np.array_equal(ref[box],lcd[box]), (yard,frame,box)
                        if contact is not None and frame==contact+1:
                            assert np.array_equal(ref[box],screens[upper-2740+contact][box])
                            assert not np.array_equal(ref[box],screens[upper-2740+contact-1][box])
            return
        count = 10 if yard == "10-truck" else 8 if yard == "11-crate" else 36
        if yard in PROP_ROUTES:
            count = sum(int(step.split()[0]) for step in PROP_ROUTES[yard][2])
        start = src[0][0]-(3 if item_room == 9 else 0)
        actual = [scroll_port[start+j] for j in range(count)]
        expected = scroll_source[:count]
        delta = np.abs(np.subtract(actual,expected))
        print(yard,"camera and reticle",count,"refreshes, peak errors",delta.max(axis=0),
              "final",expected[-1],actual[-1])
        # DA (scroll) agrees for the full hold. The intermediate reticle
        # can differ by one horizontal poll or one upward poll at the truck.
        dx = 4 if yard in ("09-left","09-right","09-high-left","10-health") else 0
        dy = 4 if yard == "10-truck" else 0
        assert actual[-1] == expected[-1] and np.all(delta <= (0,dx,dy))
        # Avoid the passing guards and the reticle. Select the same
        # cartridge area before and after each change of the BG or OBJ.
        regions = {
            "09-high-left": (np.s_[50:75,28:52], (4290,4580)),
            "09-high-center": (np.s_[45:62,69:89], (4250,4612,4670)),
            "09-low-right": (np.s_[122:160,156:162], (4250,4400)),
            "10-auto": (np.s_[48:140,:56], (4495,4800,4950)),
            "10-truck": (np.s_[30:76,80:98], (4510,4790,4908)),
        }
        if yard in regions:
            region, samples = regions[yard]
            previous = None
            for frame in samples:
                with Image.open(out/f"items/{frame:06}-view.png") as im:
                    expected = np.asarray(im)[region].copy()
                assert not np.array_equal(previous,expected), (yard,frame)
                assert any(np.array_equal(expected,screens[upper-2740+frame+dt][region])
                           for dt in range(-12,13)), (yard,frame)
                previous = expected
        if yard in PROP_ROUTES:
            for rows in (src,item_frames):
                changes = [(n,hp) for i,(n,hp,*_) in enumerate(rows) if not i or hp != rows[i-1][1]]
                print(yard,rows[-1][4:],changes)
                assert [v for _,v in changes] == list(range(PROP_ROUTES[yard][1],-1,-1)), changes
            return
        if yard == "10-truck":
            assert src[0][3] == item_frames[1][3] == 17
            # D6 accepts an input before DF reaches the release pose.
            # Both slots are still occupied at the press on refresh 4586.
            launches = [[],[]]
            for index,value in ((1,1),(2,5),(3,2),(4,2)):
                original,actual = ([r[0] for p,r in zip(rows,rows[1:])
                                    if r[index] == value and p[index] != value]
                                   for rows in (truck_source,truck_port))
                assert len(original) == len(actual) == (8 if index < 3 else 4)
                tolerance = 0 if index == 1 else 2
                assert all(abs(a-b) <= tolerance for a,b in zip(original,actual)), (index,original,actual)
                print("Truck input, hand or slot",index,original,actual)
                if index in (3,4):
                    launches[0].extend(original)
                    launches[1].extend(actual)
            damage = []
            for rows in (src,item_frames):
                changes = [(n,hp) for i,(n,hp,*_) in enumerate(rows) if not i or hp != rows[i-1][1]]
                damage.append([n for n,hp in changes[1:]])
                assert [v for _,v in changes] == list(range(10,-1,-1)), changes
                # The last projectile is already in flight when the
                # reticle moves up. The preceding six land at Y 31.
                assert [row[4:] for i,row in enumerate(rows)
                        if i and 3 <= row[1] < rows[i-1][1]] == [(149,31)]*6+[(149,10)]
                assert rows[-1][4:] == (149,10), rows[-1]
                print("Truck damage",changes)
            # Slot age 2 is the first common flight sample. The first
            # projectile hits a guard, the next seven hit the windshield.
            # Separate hand timing from flight and automatic debris ticks.
            flight = [[hit-start for hit,start in zip(hits,sorted(times)[1:])]
                      for hits,times in zip(damage,launches)]
            assert all(len(times)==7 for times in flight)
            # Only the last flight includes moving the reticle up.
            assert all(abs(a-b)<=1 for a,b in list(zip(*flight))[:6]), flight
            assert abs(flight[0][6]-flight[1][6])<=2, flight
            assert all(abs(a-b)<=2 for a,b in zip(*damage)), damage
            for i in range(7,10):
                assert abs((damage[0][i]-damage[0][6])-(damage[1][i]-damage[1][6]))<=1,damage
            # The counter outlasts the visible debris. Check the first
            # clear windshield region independently, before the next guard.
            with Image.open(out/"items/004908-view.png") as im:
                clear = np.asarray(im)[region].copy()
            cleared = [[],[]]
            for n in range(4850,4881):
                with Image.open(out/f"items/{n:06}-view.png") as im:
                    if np.array_equal(np.asarray(im)[region],clear):
                        cleared[0].append(n)
                if np.array_equal(screens[upper-2740+n][region],clear):
                    cleared[1].append(n)
            assert cleared[0] == list(range(4876,4881)), cleared
            assert abs(cleared[1][0]-4876) <= 3 and cleared[1] == list(range(cleared[1][0],4881)), cleared
            print("Truck area cleared",cleared[0][0],cleared[1][0])
            return
        if yard == "11-crate":
            assert all(row[1:3] == (0x50,0) for row in src)
            changes = [r for p,r in zip(item_frames,item_frames[1:]) if p[1]!=r[1]]
            assert item_frames[0][1] == 6 and [r[1] for r in changes] == list(range(5,-1,-1)),changes
            assert all(97<=r[4]<=120 and 49<=r[5]<=81 and not r[2] for r in changes)
            print(yard,"restored crate",changes)
            return
        flag = 2 if yard.endswith("health") else 1
        transitions = []
        for frames in (src,item_frames):
            events = [row for i,row in enumerate(frames) if not i or row[1:3]!=frames[i-1][1:3]]
            transitions.append(events[1:])
            assert frames[-1][2] == flag
            if flag == 2:
                i = next(i for i,row in enumerate(frames) if row[2])
                assert frames[i-1][3] < 20 and frames[i][3] == 20
            if item_room == 10 and flag == 2:
                assert [v[1] for v in events] == [6,5,4,3,2,1,0,0]
        original,actual = transitions
        if yard == "11-auto":
            # D5=4 reads instructions, so the cartridge passes the first
            # hit straight through the panel. The port uses D5=0 slot 0.
            assert len(original) == 1 and original[0][1:3] == (0x49,1), original
            assert [v[1:3] for v in actual] == [(h,0) for h in range(5,-1,-1)]+[(0,1)],actual
            assert abs(original[0][0]-actual[0][0]) <= 10 and original[0][4:] == actual[-1][4:]
            print(yard,"cartridge direct pickup",original,"restored panel",actual)
            return
        if yard == "10-auto":
            for changes in transitions:
                assert [v[1] for v in changes] == list(range(9,-1,-1))+[0], changes
        else:
            assert len(original) == len(actual) == (7 if yard=="10-health" else 1)
        assert original[-1][4:] == actual[-1][4:]
        assert all(abs(a[0]-b[0]) <= 10 for a,b in zip(original,actual)), transitions
        if yard == "10-auto":
            # At the left stop the 81-pixel tractor starts at LCD X 0.
            # Include the adjacent pipes and the full bottom edge.
            for n in (4491,4495,4500,4506,4510):
                with Image.open(out/f"items/{n:06}-view.png") as im:
                    tractor = np.asarray(im)[26:,:113]
                    assert any(np.array_equal(tractor,screens[upper-2740+n+dt][26:,:113])
                               for dt in range(-12,13)), (yard,n)
        # Compare the pickup area once the throw and damage flash clear.
        x,y = (179,97) if flag == 2 else (6,89)
        frame = original[-1][0]+38
        with Image.open(out/f"items/{frame:06}-view.png") as im:
            expected = np.asarray(im)[y:y+18,x:x+20]
            assert any(np.array_equal(expected,screens[upper-2740+frame+dt][y:y+18,x:x+20])
                       for dt in range(-12,13)), (yard,frame)
        print(yard,"pickup at",original[-1][4:],"cartridge",original[-1][0],"GBA",actual[-1][0])
        return
    if reward:
        return check_reward(out/"reward",reward,events,screens)
    if token:
        return check_token(out/"token",token,events,screens)
    if grille:
        return check_grille(out/"grille",grille,events,screens)
    if shards:
        return check_shards(out/"shards",events,screens)
    if ray == "right":
        return check_ray_right(out/"ray",events,screens)
    if ray:
        return check_ray(out/"ray",events,screens)
    if timeout:
        assert protection == [0]+list(range(90,-1,-1))*2,protection
        return check_timeout(out/"finale",events,screens)
    if room_loss:
        return events,screens
    if boss:
        assert plant_hp == {(1,1),(0,1),(0,0)}, plant_hp
        if duo:
            from itertools import groupby
            assert state[237] == 13 and encounters[-1][7:] == (1,0), encounters[-1]
            assert len(room_steps) > 900 and room_steps[0][1] == 1
            assert len({row[3:5] for row in encounters}) == 1
            assert encounters[0][5] == 10 and encounters[-1][5] == 0
            assert encounters[-1][6]-encounters[0][6] == 15000
            source = [p.read_bytes() for p in sorted((out/"duo").glob("*-view.ram"))]
            opening = [(a[0xcc],int.from_bytes(a[0x2b0:0x2b2],"big"),a[0x29e8],
                        int.from_bytes(a[0x29e9:0x29eb],"big"),a[0x29ef]) for a in source[:195]]
            assert len(opening_hits) == len(opening) == 195
            def transitions(rows):
                return [(i,row[0]) for i,row in enumerate(rows[:65]) if not i or rows[i-1][0]!=row[0]]
            expected_moves, actual_moves = transitions(opening), transitions(opening_hits)
            assert len(expected_moves) == len(actual_moves)
            for (i,a),(j,b) in zip(expected_moves,actual_moves):
                assert a == b and abs(i-j) <= 1, (expected_moves,actual_moves)
            for rows in (opening,opening_hits):
                assert all(row[1] == 70 for row in rows[:161])
                assert rows[159][2:4] == (8,94) and rows[160][2:4] == (21,114)
                assert 20 <= next(i for i,row in enumerate(rows) if row[4]==8)-160 <= 21
            assert all((a[0x2c0],a[0x2c1]) == (17,3) for a in source if a[0xc8]==8)
            for i,slot in enumerate((0x29e8,0x29f0)):
                actual = [v for v,_ in groupby(row[1+i] for row in encounters if row[7]==i)]
                expected = [v for v,_ in groupby(a[slot+7] for a in source if a[slot])]
                assert actual == expected == list(range(9,-1,-1)), (actual,expected)
            first = next(row[0] for row in encounters if row[7:] == (1,0))
            with Image.open(out/"duo/005982-view.png") as original:
                card = np.asarray(original)
                times = [n for n,s in screens.items() if np.array_equal(s,card)]
            print("Level 3 card",times[0]-first,len(times))
            assert times == list(range(times[0],times[0]+150))
            print("Two full fights, ten throws, no damage and entry into Level 3")
            return
        if aim:
            if finale:
                assert not panels_ui.pending, list(panels_ui.pending)
                assert fight_audio.counts == {"boss":10,"panel":40,"damage":6},fight_audio.counts
                assert victory and min(s[2] for s in fight) == 1, fight[-4:]
                assert [s[0] for i,s in enumerate(fight) if s[0] == 22 and fight[i-1][0]!=22] == [22]*10
                expected = [(10,10,10,10)]
                for i in (1,0,2,3):
                    for left in range(9,-1,-1):
                        hp = list(expected[-1])
                        hp[i] = left
                        expected.append(tuple(hp))
                assert [s[4] for i,s in enumerate(fight) if i and s[4]!=fight[i-1][4]] == expected
                ref = out/"finale"
                panels = []
                losses = []
                for p in sorted(ref.glob("*-view.ram")):
                    frame = int(p.name[:6])
                    if not 6100 <= frame <= 13071:
                        continue
                    ram = p.read_bytes()
                    hp = tuple(ram[0x2d5:0x2d9])
                    if not panels or hp != panels[-1]:
                        panels.append(hp)
                    if not losses or losses[-1] != ram[0x2c1]:
                        losses.append(ram[0x2c1])
                assert panels == expected and losses == [3,2,1], (panels,losses)
                a = (ref/"013071-view.ram").read_bytes()
                assert a[0x2d5:0x2d9] == bytes(4) and a[0x2c1] == 1
                seen = []
                for p in sorted(ref.glob("013*-view.png")):
                    n = int(p.name[:6])
                    if n < 13113: continue
                    with Image.open(p) as original:
                        pixels = np.asarray(original)
                        if seen and np.array_equal(seen[-1],pixels): continue
                        seen.append(pixels.copy())
                assert len(seen) == 13
                k = victory[0]
                for i,pixels in enumerate(seen):
                    while k in screens and not np.array_equal(screens[k],pixels):
                        k += 1
                    assert k in screens, (i,k-victory[0])
                print("Ten boss hits, two lives lost, forty panel hits, ending poses",len(seen))
                return
            if cliff:
                assert len(wall) == 47 and state[237] == 13, (len(wall),state[237])
                assert wall[-1] == (0,0) and state[182] == 13
                with Image.open(out/"cliff/006451-wall.png") as original:
                    detail = np.asarray(original)[83:99,147:168]
                    assert any(np.array_equal(detail,a) for a in wall_detail), len(wall_detail)
                with Image.open(out/"cliff/011880-climb.png") as original:
                    assert any(np.array_equal(s,np.asarray(original)) for s in screens.values())
                assert all(abs(dx) <= 10 and abs(dy) <= (23 if i == 43 else 14)
                           for i,(dx,dy) in enumerate(wall[1:],1)), wall
                print("46 climb checkpoints, 13 HP at X 148 Y 471, Stage 2 card and boss entry")
                return
            if cover:
                expected = []
                for n in range(4228,4675):
                    a = (out/f"cover/{n:06}-view.ram").read_bytes()
                    current = (a[0x300],(a[0xfc]>>6)&1)
                    if not expected or expected[-1][1] != current:
                        expected.append((n,current))
                assert [v for _,v in cover_changes] == [v for _,v in expected], cover_changes
                drift = max(abs(a[0]-b[0]) for a,b in zip(cover_changes[1:],expected[1:]))
                assert drift <= 12, (cover_changes,expected)
                assert any(a and b for a,b in airborne)
                for n in (4314,4344,4404,4434,4439):
                    with Image.open(out/f"cover/{n:06}-view.png") as original:
                        crate = np.asarray(original)[111:, :48]
                    k = upper-2743+n
                    diff = min(np.count_nonzero(crate != screens[k+d][111:, :48]) for d in range(-10,11))
                    assert diff <= 1, (n,diff)
                print("Three impacts, break sequence and repeated-fire pickup",cover_changes)
                return
            if ledge:
                assert state[237] == 13 and state[0] == 114
                for n in range(5644,5823):
                    with Image.open(out/f"ledge/{n:06}-view.png") as original:
                        assert np.array_equal(np.asarray(original),screens[upper-2737+n]), n
                for seq in (range(5345,5547,2),range(5548,5644),range(5964,6240,2)):
                    last,prev,changes,worst = 0,None,0,0
                    for n in seq:
                        with Image.open(out/f"ledge/{n:06}-view.png") as original:
                            a = np.asarray(original)[26:].copy()
                        if np.array_equal(a,prev):
                            continue
                        k = upper-2737+n
                        matches = [d for d in range(-8,9) if k+d > last and
                                   np.array_equal(a,screens[k+d][26:])]
                        assert matches, n
                        delay = min(matches,key=abs)
                        last,prev = k+delay,a
                        worst = max(worst,abs(delay))
                        changes += 1
                    print(seq.start,seq.stop-1,changes,"changes, maximum absolute timing error",worst)
                return
            assert state[237] == (12 if yard else 9)
            if spent:
                # First two rooms retain the spent slots. After the menu,
                # the regular pair starts at full stock through the wall.
                for section,n,delta in ((9,4270,-4),(10,4460,0),(11,4850,1),(12,5401,3)):
                    k = upper-2740+n+delta
                    stock,mask = stocks[k]
                    assert stock == ((section,1,18,3,7) if section<11 else (section,0,6,10,10)),stock
                    with Image.open(out/f"yard/{n:06}-view.png") as original:
                        assert mask.any() and np.array_equal(np.asarray(original)[10:24,85:116][mask],
                                                             screens[k][10:24,85:116][mask]),(n,stock)
                print("Spent grenade and stock 3/7 retained until automatic refill, fresh pair on wall")
                return
            if yard:
                assert state[7] == 3381
                last = worst = 0
                for n in list(range(5340,5370,2))+list(range(5371,5447,2)):
                    with Image.open(out/f"wall/{n:06}-view.png") as original:
                        a = np.asarray(original)[26:].copy()
                    k = upper-2737+n
                    matches = [d for d in range(-4,5)
                               if k+d > last and np.array_equal(a,screens[k+d][26:])]
                    assert matches, n
                    # Reserve later refreshes for repeated identical
                    # samples. The nearest local match can strand the
                    # last sample of a held pose.
                    delta = min(matches)
                    worst = max(worst,abs(delta))
                    last = k+delta
                print("53 wall and climb samples, maximum absolute timing error",worst)
            intervals = ((4241,4596),(4768,4839),(4839,4903),(4903,5151)) if yard else (
                (3557,3878),(3878,4108),(4170,4470))
            folder = "yard" if yard else "aim"
            if not yard:
                # The stock interpreter retains the street poses.
                for name,poses in (("stock",b"\x0e\xcb"),("aim",b"\0\0")):
                    d = (out/name/"004108-view.ram").read_bytes()
                    assert d[0xe8:0xea] == poses, (name,d[0xe8:0xea])
                for n in range(4108,4170):
                    with Image.open(out/f"aim/{n:06}-view.png") as original:
                        assert np.array_equal(np.asarray(original)[26:],screens[upper-2743+n][26:]), n
                print("62 consecutive gate reveal frames matched below the HUD with cleared preview poses")
            for first,stop in intervals:
                last = None
                prev = count = worst = 0
                for n in range(first,stop):
                    top = 0 if first in (3878,4903) else 26
                    with Image.open(out/f"{folder}/{n:06}-view.png") as original:
                        a = np.asarray(original)[top:].copy()
                    k = upper-2743+n if not yard else upper-2740+n
                    if yard:
                        # Anchor each wipe to the first complete view.
                        if n < 4303:
                            k -= 4
                        elif 4768 <= n < 4839:
                            k += 1
                        if 4346 <= n <= 4355:
                            # The edge of the old view turns light during
                            # the transfer. Check every other pixel and
                            # require an intact mask on GBA.
                            mask = screens[upper-2740+4342][26:]
                            y,x = np.nonzero(a!=mask)
                            assert len(x)==(1860 if n==4346 else 7504)
                            assert x.min()==144 and x.max()==(157 if n==4346 else 199)
                            assert np.all(a[y,x]==4)
                            with Image.open(out/"yard/004356-view.png") as after:
                                assert np.array_equal(screens[k][26:],np.asarray(after)[26:])
                            continue
                        if n == 4807:
                            # Transient left-edge redraw between two
                            # identical complete images.
                            with Image.open(out/"yard/004808-view.png") as after:
                                assert np.array_equal(last,np.asarray(after)[26:])
                            y,x = np.nonzero(last!=a)
                            assert (len(x),x.min(),x.max(),y.min(),y.max()) == (63,0,24,0,61)
                            assert np.array_equal(screens[k][26:],last)
                            continue
                    if top == 0:
                        assert np.array_equal(a,screens[k]), n
                    if np.array_equal(last,a):
                        continue
                    matches = [d for d in range(-4,5)
                               if k+d > prev and k+d in screens and np.array_equal(a,screens[k+d][top:])]
                    assert matches, n
                    shift = min(matches,key=abs)
                    worst = max(worst,abs(shift))
                    prev = k+shift
                    count += 1
                    last = a
                print(first,stop-1,count,"changes, maximum absolute timing error",worst)
            return
        assert state[237] == 8 and state[164] == 9
        # The sample starts at release, before the seven points are lost.
        release = next(n for n,pose,*_ in thrown if pose == 40)
        assert abs(release-3985) <= 1, release
        assert thrown[0][0] == 3880 and thrown[-1][0] == 4026
        for n,pose,hp,fx,size,pos,rate in thrown:
            if release <= n < release+33:
                assert (hp,fx,size,pos) == (17,19,4096,(n-release+1)*304*rate), (n,hp,fx,pos)
            else:
                assert not fx, (n,fx)
        assert thrown[-1][2] == (out/"boss/004026-view.ram").read_bytes()[0x2c0] == 10
        # Both tests finish the preceding encounter with a different score,
        # ammo, lives and health. Compare the entire card, then the playfield.
        prior = None
        changes = shifted = 0
        for n in range(3355,4027):
            with Image.open(out/f"boss/{n:06}-view.png") as original:
                a = np.asarray(original).copy()
            k = upper-2748+n
            if n < 3516:
                assert np.array_equal(a,screens[k]), n
                continue
            if np.array_equal(a[26:],prior):
                continue
            prior = a[26:]
            changes += 1
            if not np.array_equal(screens[k][26:],prior):
                assert any(np.array_equal(screens[k+d][26:],prior) for d in (-1,1)), n
                shifted += 1
        print("Plant finish, 161 card frames, boss approach and throw",changes,"changes",shifted,"shifted")
        return
    if vine_mouth:
        source = []
        for f in sorted((out/"vines").glob("*-view.ram")):
            data = f.read_bytes()
            x = unpack_from(">H",data,0x2a3a)[0]
            sample = x,data[0x2a39],data[0x2a40]
            if x and (not source or sample != source[-1]):
                source.append(sample)
        # World X after recoil, animation pose, remaining health.
        expected = [(3907,4,9),(3933,8,8),(3981,8,8),(3957,4,9),
                    (3881,4,9),(3907,8,8),(3983,8,8),(3959,4,9)]
        assert source[:16] == expected*2, source[:16]
        assert events == source[:16], events
        print("Matched punch and projectile boundaries, both plant directions, recoil and health")
        return
    if vine_return:
        # Bank 24:6BFF and 6C46 check the edge ahead only. Track changes
        # rather than time since the two diagnostics inject at different ticks.
        source = []
        for f in sorted((out/"vines").glob("*-view.ram")):
            data = f.read_bytes()
            pair = unpack_from(">H6xH",data,0x2a3a)
            if pair != (0,0) and (not source or pair != source[-1]):
                source.append(pair)
        expected = [(3998-3*i,3815+3*i) for i in range(15)]
        assert source[:15] == expected, source[:15]
        assert events[:15] == expected, events[:15]
        print("Matched 15 plant positions after knockback beyond both patrol limits")
        return
    if vines:
        last = 0
        matched = 0
        for n in range(2809,3170,3):
            with Image.open(out/f"vines/{n:06}-view.png") as original:
                a = np.asarray(original)[26:]
            same = [k for k in range(n-2751,n-2736)
                    if k >= last and np.array_equal(a,screens[upper+k][26:])]
            assert same, (n,last)
            matched += 1
            last = min(same)
        assert matched == 121
        print("Matched",matched,"plant and snake samples")
        return
    if lift:
        if pacing:
            pacing.check()
        for n,delta in ((2604,887),(2614,899),(2632,917),(2650,932)):
            with Image.open(out/f"lift/{n:06}-view.png") as original:
                assert np.array_equal(screens[opened+delta][26:],np.asarray(original)[26:]), n
        # Sample the original approach every nine LCD refreshes.
        # The entry and attack poses span more than one sample.
        offsets = (64,82,91,94,103,112,121,130,139,148,157,166,175,184,184,184,216,216,216,243,243)
        for n,delta in zip(range(2812,2993,9),offsets,strict=True):
            with Image.open(out/f"upper/{n:06}-view.png") as original:
                assert np.array_equal(screens[upper+delta][26:],np.asarray(original)[26:]), n
        print("Four elevator views, both stops, six door guards, 21 upper street samples with both quotas")
        return
    # Compare every distinct pose under the variable HUD during the drop.
    prior = None
    matched = 0
    for n in range(2672,2752):
        with Image.open(out/f"entry/{n:06}-view.png") as original:
            a = np.asarray(original)[26:].copy()
        if np.array_equal(a,prior):
            continue
        prior = a
        assert any(np.array_equal(a,screens[entrance+n-2672+d][26:]) for d in range(45,54)), n
        matched += 1
    assert matched == 21
    for n in range(11016,11391):
        with Image.open(out/f"fight/{n:06}-scene.png") as original:
            assert np.array_equal(screens[opened+n-10911],np.asarray(original)), n
    with Image.open(out/"fight/011585-level.png") as original:
        diff = np.asarray(original) != screens[opened+675]
        for x,y in ((24,36),(40,81),(97,111),(120,182)):
            diff[14:24,x:y] = False
        assert not diff.any(), diff.sum()
    print("Vault reached, 21 entry poses, 20 arrivals, six hits, 375 card and hero frames, Level 2 street")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    parser.add_argument("--lift",action="store_true")
    parser.add_argument("--reward",type=int,choices=(1,2))
    parser.add_argument("--token",type=int,choices=(5,7))
    parser.add_argument("--grille",type=int,choices=(20,40))
    parser.add_argument("--vine-mouth",action="store_true",help="Check punch bounds for each plant direction")
    parser.add_argument("--vine-return",action="store_true",help="Check inward movement after plant knockback")
    parser.add_argument("--vines",action="store_true")
    parser.add_argument("--boss",action="store_true")
    parser.add_argument("--aim",action="store_true")
    parser.add_argument("--scenery",action="store_true")
    parser.add_argument("--yard",action="store_true")
    parser.add_argument("--yard-stock",action="store_true",help="Carry spent ammo across the reticle rooms")
    parser.add_argument("--yard-item",choices=(*PROP_ROUTES,"10-health","10-auto","11-health","11-auto","11-crate","10-truck",*VEHICLES))
    parser.add_argument("--ledge",action="store_true")
    parser.add_argument("--cover",action="store_true")
    parser.add_argument("--wall-loss",action="store_true")
    parser.add_argument("--cliff",action="store_true")
    parser.add_argument("--finale",action="store_true")
    parser.add_argument("--timeout",action="store_true",help="Let the panel timer expire on Normal")
    parser.add_argument("--duo",action="store_true")
    parser.add_argument("--shards",action="store_true",help="Check diagonal shots and the ten falling ice shards")
    parser.add_argument("--ray-right",dest="ray",action="store_const",const="right",help="Provoke contact with the third horizontal segment")
    parser.add_argument("--ray",action="store_true",help="Check all seven segments of the third boss attack")
    args = parser.parse_args()
    if sum((bool(args.ray),args.timeout,args.shards)) > 1:
        parser.error("--ray, --shards and --timeout use separate fixtures")
    args.finale |= args.timeout or bool(args.ray) or args.shards
    args.cliff |= args.wall_loss
    if args.duo and (args.aim or args.yard or args.ledge or args.cliff or args.finale or args.cover):
        parser.error("--duo plays both Level 2 bosses without the Level 3 shortcut")
    args.boss |= args.duo
    args.ledge |= args.finale
    if args.cliff and args.ledge:
        parser.error("--cliff uses the entire wall")
    args.yard |= args.cliff
    if args.cover and (args.ledge or args.yard):
        parser.error("--cover uses a separate Level 3 diagnostic")
    args.aim |= args.cover
    args.yard |= args.ledge
    if args.yard_item:
        if args.yard or args.duo or args.cover:
            parser.error("--yard-item uses an independent room diagnostic")
        args.yard = args.yard_item
    if args.yard_stock:
        if args.yard or args.duo or args.cover:
            parser.error("--yard-stock uses an independent inventory diagnostic")
        args.yard = SPENT_YARD
    if args.scenery:
        args.yard = SCENERY
    args.aim |= bool(args.yard)
    args.boss |= args.aim
    if args.vine_mouth and (args.boss or args.vine_return):
        parser.error("--vine-mouth requires a separate plant fixture")
    if args.vine_return and args.boss:
        parser.error("--vine-return needs both plants at full health")
    args.vines |= args.boss or args.vine_return or args.vine_mouth
    if args.grille and args.vines:
        parser.error("--grille uses the upper floor at the start of the street")
    if (args.reward or args.token) and (args.grille or args.vines or args.lift or (args.reward and args.token)):
        parser.error("--reward and --token each select their own street")
    args.lift |= args.vines or bool(args.grille) or args.token == 7 or bool(args.reward)
    root = cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        root.mkdir()
        if not args.scenery:
            reference(root,args.lift,args.vines,args.boss,args.aim,args.yard,args.ledge,args.cover,args.cliff,args.finale,args.duo,timeout=args.timeout,ray=args.ray,shards=args.shards,grille=args.grille,token=args.token,reward=args.reward,wall_loss=args.wall_loss,vine_return=args.vine_return,vine_mouth=args.vine_mouth)
        colors = presets(args.candidate/"gamecom2gba.exe")
        compare(root,args.candidate/"batman-robin.gba",colors["original"],args.lift,args.vines,args.boss,args.aim,args.yard,args.ledge,args.cover,args.cliff,args.finale,args.duo,timeout=args.timeout,ray=args.ray,shards=args.shards,grille=args.grille,token=args.token,reward=args.reward,wall_loss=args.wall_loss,vine_return=args.vine_return,vine_mouth=args.vine_mouth)
        if args.matrix:
            for key, palette in (("grayscale",colors["grayscale"]),("diagnostic",DIAGNOSTIC)):
                compare(root,args.matrix/key/"batman-robin.gba",palette,args.lift,args.vines,args.boss,args.aim,args.yard,args.ledge,args.cover,args.cliff,args.finale,args.duo,timeout=args.timeout,ray=args.ray,shards=args.shards,grille=args.grille,token=args.token,reward=args.reward,wall_loss=args.wall_loss,vine_return=args.vine_return,vine_mouth=args.vine_mouth)
    finally:
        if root.exists():
            rmtree(root)
