"""Compare the two unlocked slots against the original cartridge, then play into a fight.

Uses a silent Tigerbyte host and mGBA libretro. Pass --screenshots to retain evidence.
"""
import argparse
import ctypes
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import shutil
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DIGEST = "8b7a4382d1a4042b5d693a0b6694d949c3f818ca762d713c4b7b7659a8ba3044"


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


reference = module("reference_capture", ROOT / "scripts/indy-500/reference/capture.py")
mgba = module("gba_capture", ROOT / "scripts/indy-500/mgba.py")


def cartridge_host(stage):
    home = Path(os.environ.get("TIGERBYTE_HOME") or Path(os.environ["LOCALAPPDATA"]) / "Programs/Tigerbyte")
    exe = reference.build(stage, home, os.environ.get("ZIG_EXE", "zig"), False)
    paths = []
    for role, digest in (("Internal", "03368237e8fed4a8724f3b4a1596cf4b17c96d33"),
                         ("External", "97f782e72d738f4d7b861363266bf46b438d9b50")):
        path = stage / (role + ".bin")
        reference.unpack(ROOT / f"originals/[BIOS] Tiger Game.com (USA) ({role}).zip", "sha1", digest, path)
        paths.append(path)
    cart = stage / "cart.bin"
    reference.unpack(ROOT / "originals/mortal-kombat-trilogy/Mortal Kombat Trilogy (USA).zip",
                     "sha256", DIGEST, cart, 2097152)
    return [exe, *paths, cart, "-", "-", "-"]


def original(host, name, pictures):
    stop=name.lower()
    lines=(HERE/f"original-{stop}.txt").read_text().splitlines()
    tape, shots = reference.decode_tape(lines)
    data = subprocess.check_output(host, input=tape)
    assert len(data) == reference.SNAPSHOT * len(shots)
    result = {}
    for i, (frame, label) in enumerate(shots):
        block = data[i*reference.SNAPSHOT:(i+1)*reference.SNAPSHOT]
        if label in (stop, "round"):
            result[label] = block[:32000]
            if pictures:
                reference.png(block[:32000], pictures / f"{name}-original-{label}-{frame}.png")
        if label == "round":
            assert block[32000+0xca] == (11 if name == "Ermac" else 12), "Original selected another fighter"
    return result


def gba(rom, name, original_screen, pictures):
    route = (HERE / "gba-first-fight.txt").read_text().splitlines()
    # Keep the original walk and exchange even if the opening jump kick hits.
    route[route.index("20 destiny")] = "29 destiny" if name=="Ermac" else "38 destiny"
    if name == "Ermac":
        pos = route.index("10 ermac")
        del route[pos+1:route.index("10 noob")+1]
    frame_by_label = {}
    frame = 0
    for line in route:
        n, label, *_ = line.split()
        frame += int(n)
        frame_by_label[label] = frame
    selected = frame_by_label[name.lower()]
    start = frame_by_label["close"] - 60
    images, health = [], []
    selected_pixels = []
    audio_peak = [0]
    selected_tiles = []
    scenery=[]

    def observe_video(frame, video):
        w, h, raw = video
        if start < frame <= start+60:
            images.append(hashlib.sha256(raw).digest())
        if frame == frame_by_label["round"]:
            pixel_bytes=len(raw)//(w*h)
            # Sample rear masonry and the foreground floor, clear of fighters and HUD.
            for x0,x1,y0,y1 in ((58,132,90,149),(58,132,30,44)):
                pairs=[]
                for y in range(y0,y1):
                    for x in range(x0,x1):
                        pos=(w*y+x+20)*pixel_bytes
                        pairs.append((int.from_bytes(raw[pos:pos+pixel_bytes],"little"),
                                      original_screen["round"][y*200+x]))
                colors=sorted(set(a for a,_ in pairs))
                shades=sorted(set(b for _,b in pairs))
                assert len(colors)==len(shades)==4
                mapping=dict(zip(colors,shades))
                scenery.append(sum(mapping[a]==b for a,b in pairs)/len(pairs))
        if frame == selected:
            assert (w,h) == (240,160)
            pixel_bytes = len(raw)//(w*h)
            # Both LCD palettes use zero for the black ink in this label.
            for y in range(118,124):
                for x in range(45,105):
                    i = (w*y+x+20)*pixel_bytes
                    selected_pixels.append(not any(raw[i:i+min(3,pixel_bytes)]))

    def observe_memory(frame, memory):
        if frame == selected:
            selected_tiles.append(ctypes.string_at(memory[0x06000000]+0x15a00,256))
        if frame == frame_by_label["round"]:
            assert ctypes.string_at(memory[0x06000000]+0x16000,256)==selected_tiles[0], "Fighter changed on entering the arena"
        if frame < frame_by_label["round"]:
            return
        vram = ctypes.string_at(memory[0x06000000]+0x8c00+2*30*32,30*32)
        def shade(x):
            return vram[(x//8)*32+(x%8)//2] >> ((x%2)*4) & 15
        health.append(tuple(sum(shade(x+i)==3 for i in range(75)) for x in (28,141)))

    dest = pictures / name if pictures else None
    if dest: dest.mkdir(exist_ok=True)
    def audio(data):
        samples=memoryview(data).cast("h")
        if samples: audio_peak[0]=max(audio_peak[0],max(samples))
    mgba.run(rom,route,dest,probe=observe_memory,video_probe=observe_video,audio_probe=audio)
    assert audio_peak[0]>100, "Silent first-fight route"
    expected = [original_screen[name.lower()][y*200+x]==0 for y in range(118,124) for x in range(45,105)]
    assert any(expected) and selected_pixels==expected, f"{name} name does not match the cartridge"
    assert health[0]==(75,75), "Missing initial health bars"
    assert min(p2 for _,p2 in health)<75, "The player's attack did not damage the opponent"
    assert min(p1 for p1,_ in health)<75, "The opponent did not land an attack"
    distinct = sum(a!=b for a,b in zip(images,images[1:]))
    assert distinct>=49, f"{name}: repeated frames during the interrupted walk"
    assert min(scenery)>.95, f"{name}: opening arena mismatch {scenery}"
    # Check continuous movement separately. A hit can hold a hurt pose during
    # the walk. The forward jump still has to change on every refresh.
    images.clear()
    route[route.index("60 close RIGHT")]="60 close RIGHT UP"
    mgba.run(rom,route,video_probe=observe_video)
    assert len(images)==60 and all(a!=b for a,b in zip(images,images[1:])), name
    print(f"{name}: both dealt damage, walk {distinct}/59, forward jump 59/59")


def approach(host, rom):
    source = (HERE / "original-ermac.txt").read_text().splitlines() + ["120 ready"]
    def replay(extra):
        tape, shots = reference.decode_tape(source + extra)
        data = subprocess.check_output(host, input=tape)
        return {label: data[i*reference.SNAPSHOT+32000:i*reference.SNAPSHOT+36096]
                for i, (_, label) in enumerate(shots)}

    sample = replay(["4 start RIGHT", "16 end RIGHT"])
    original_distance = sample["end"][0xc4] - sample["start"][0xc4]
    missed = replay(["5 punch A", "16 after"])
    assert missed["punch"][0xcb] == 12 and missed["after"][0x273] == 75

    route = (HERE / "gba-first-fight.txt").read_text().splitlines()
    del route[route.index("10 ermac")+1:route.index("10 noob")+1]
    route = route[:route.index("160 idle")+1]
    start = sum(int(line.split()[0]) for line in route)
    positions = []
    def observe(frame, memory):
        if frame in (start+4, start+20):
            attr1 = ctypes.string_at(memory[0x07000000]+8*21+2, 2)
            positions.append(int.from_bytes(attr1, "little") & 511)
    mgba.run(rom, route+["20 approach RIGHT"], probe=observe)
    distance = positions[1] - positions[0]
    assert original_distance > 0 and abs(distance-original_distance) <= 1
    print(f"Ermac forward walk over 16 refreshes: {original_distance} game.com / {distance} GBA pixels")


def special_route(host, rom, name):
    direction = "LEFT" if name == "Ermac" else "RIGHT"
    action = 29 if name == "Ermac" else 28
    motion = ["5 input DOWN", f"5 input DOWN {direction}", f"5 input {direction}"]
    route = (HERE / f"original-{name.lower()}.txt").read_text().splitlines()
    tape, shots = reference.decode_tape(route + ["120 ready"] + motion + ["5 trigger C"] + ["1 watch"] * 70)
    recording = subprocess.check_output(host, input=tape)
    original_onset = None
    for i, (frame, label) in enumerate(shots):
        ram = recording[i * reference.SNAPSHOT + 32000:][:4096]
        if label == "trigger":
            assert ram[0xcb] == action, f"{name}: original command failed"
            trigger = frame - 4
        if label == "watch" and ram[0x21e] and original_onset is None:
            original_onset = frame - trigger
    assert original_onset is not None, f"{name}: original effect did not spawn"

    route = (HERE / "gba-first-fight.txt").read_text().splitlines()
    route = route[:route.index("160 idle") + 1]
    if name == "Ermac":
        del route[route.index("10 ermac")+1:route.index("10 noob")+1]
    route += motion
    trigger = sum(int(line.split()[0]) for line in route) + 1
    route += ["5 trigger L", "120 effect"]
    visible = []
    damaged = []
    def observe(frame, memory):
        if frame >= trigger:
            row = ctypes.string_at(memory[0x06000000]+0x8c00+2*960,960)
            if any(row[x//8*32+(x%8)//2] >> ((x%2)*4) & 15 != 3 for x in range(141,216)):
                damaged.append(frame)
            objects = ctypes.string_at(memory[0x07000000]+50*8, 12*8)
            xs = tuple(int.from_bytes(objects[i+2:i+4], "little") & 511
                       for i in range(0,len(objects),8) if not objects[i+1]&2)
            if xs:
                visible.append((frame,xs))
    mgba.run(rom,route,probe=observe)
    # These opponents jump into the cast. A point-blank hit can have
    # no travel before contact. Check movement at range in test_combat.
    assert visible and damaged, (name,visible,damaged)
    assert abs(visible[-1][0]-damaged[0])<=4, (name,visible,damaged[0])
    assert len({xs for f,xs in visible if f>=damaged[0]})<=1, (name,visible)
    onset = visible[0][0]-trigger
    assert abs(onset-original_onset)<=6, f"{name}: effect timing {onset} vs {original_onset}"
    print(f"{name}: special {action}, effect onset {original_onset} cartridge / {onset} GBA refreshes")


def intro(rom):
    letters, levels = [], []
    screens = {}
    def observe(frame, video):
        if frame in (673, 1390):
            screens[frame] = video[2]
        if 673 < frame <= 1375:
            assert video[2] == screens[673], ("Story disappeared early", frame)
        if frame not in (555, 610, 673):
            return
        width, height, raw = video
        stride = len(raw)//(width*height)
        letters.append([int.from_bytes(raw[i:i+stride], "little")
                        for y in range(40,135) for x in range(20,220)
                        for i in [(y*width+x)*stride]])

    def listen(data):
        samples = memoryview(data).cast("h")
        levels.append(max(samples, default=0)-min(samples, default=0))

    mgba.run(rom, ["1390 intro"], video_probe=observe, audio_probe=listen)
    assert sum(a < b < c for a,b,c in zip(*letters)) > 800, "Missing story fade"
    assert screens[1390] != screens[673], "Story never ended"
    for key in ("A", "START"):
        skipped = []
        mgba.run(rom, ["800 story", f"1 input {key}", "6 menu"],
                 video_probe=lambda frame, video: skipped.append(video[2]) if frame == 807 else None)
        assert skipped == [screens[1390]], f"{key} did not skip to the menu"
    assert min(max(levels[i:i+60]) for i in range(240,660,60)) > 100, "Silent intro"


def cyrax(rom):
    route = ["30 legal", "1 input START", "4 menu", "1 input A", "20 reptile",
             "1 input RIGHT", "10 input"] + ["1 input RIGHT", "4 input"]*3
    route += ["1 input DOWN", "4 input"]*2
    route += ["1 input A", "28 destiny", "1 input A", "20 tower", "1 input A",
              "20 round", "160 idle", "65 walk RIGHT"] + ["4 punch A", "4 wait"]*515
    route += ["30 rest", "25 crouch DOWN", "20 rest", "55 jump UP",
              "65 walk RIGHT", "10 attack A", "60 rest"]
    updates = []
    finish_jump = []
    def observe(frame, video):
        if not 340 <= frame <= 1500:
            return
        width, height, raw = video
        stride = len(raw)//(width*height)
        def filled(x, y, length):
            start = (width*y+x)*stride
            return sum(not any(raw[i:i+stride]) for i in range(start,start+stride*length,stride))
        # The fighter name occupies rows 17 through 22.
        hp = {filled(141,y,75) for y in (16,23)}
        meter = {filled(27,y,20) for y in range(26,30)}
        assert len(hp)==len(meter)==1, ("Torn HUD",frame,hp,meter)
        state = (hp.pop(),meter.pop())
        if not updates or updates[-1]!=state:
            updates.append(state)

    def objects(frame, memory):
        if 4584 <= frame <= 4638:
            finish_jump.append(ctypes.c_ubyte.from_address(memory[0x07000000]+21*8).value)
        if not 390 <= frame <= 1500:
            return
        oam = ctypes.string_at(memory[0x07000000],44*8)
        for first in (0,22):
            xs = []
            for slot in range(first,first+22):
                p = slot*8
                if oam[p+1]&2:
                    continue
                assert oam[p+5]&12 == 4, "Fighter covers BG1"
                xs.append(int.from_bytes(oam[p+2:p+4],"little")&511)
            assert max(xs)-min(xs)<64, ("Detached fighter part",frame,xs)

    mgba.run(rom,route,video_probe=observe,probe=objects)
    assert updates[:11]==[(5*i,2*i) for i in range(11)], updates
    assert min(finish_jump)<75 and finish_jump[-1]>100, "Jump ignored during Finish Him"
    print("Cyrax vs Ermac: ten hits, intact sprites, synchronized bars and Finish Him jump")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    if args.screenshots: args.screenshots.mkdir(parents=True,exist_ok=True)
    parent = ROOT / "build/mortal-kombat-trilogy"
    parent.mkdir(parents=True,exist_ok=True)
    stage=parent/("test-"+uuid4().hex)
    stage.mkdir()
    try:
        intro(rom)
        cyrax(rom)
        host = cartridge_host(stage)
        approach(host,rom)
        from test_animations import check_run
        check_run(host,rom)
        for name in ("Ermac","Noob"):
            gba(rom,name,original(host,name,args.screenshots),args.screenshots)
            special_route(host,rom,name)
    finally:
        shutil.rmtree(stage)
    print(f"{len(rom)} bytes, SHA-256 {hashlib.sha256(rom).hexdigest()}")


if __name__=="__main__":
    main()
