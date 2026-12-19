"""Compare street 1-1 to the previous BIOS build and two unmodified cartridge encounters."""
import argparse
import ctypes
from hashlib import sha256
from pathlib import Path
import struct
import shutil
from uuid import uuid4

import numpy as np
from PIL import Image

from check_guards import batman_tape, mgba, pixel, presets, replay_cart, skip_intro


def trace(rom, name, candidate, lut, robin=False):
    start = 732 if name in ("lob-avoid", "ranged") else 687
    steps = skip_intro() + batman_tape(name)
    if robin:
        # Select Robin after the title and before confirming the hero.
        steps[7:7] = ["5 input RIGHT", "190 input"]
        start += 195
    addr = None
    rows = {}
    frames = {}
    hero = {}

    def observe(n, memory):
        nonlocal addr
        if n < start:
            return
        ram = memory[0x03000000]
        if addr is None:
            data = ctypes.string_at(ram, 0x7e00)
            marker = struct.pack("<4i", 70, 116 if robin else 109, 0, 0)
            assert data.count(marker) == 1
            addr = ram + data.index(marker)
        sound = memory[0x02000000]
        bank = ctypes.c_uint32.from_address(sound + 672).value
        assert bank in (0, 1)
        pcm = sound + 336 * (1 - bank)
        state = struct.unpack("<238i", ctypes.string_at(addr, 952))
        pose = ctypes.c_int.from_address(addr + 578*4).value or state[4]
        # A tether, foreground rail, projectile, GO sign or spark can
        # precede the hero in OAM. Avoid reading them as the first tile.
        if (pose not in (28, 29, 30) and state[4] not in (28, 29, 30)
                and state[227] == 4 and not any(state[i] for i in (203, 212, 230, 233, 235))):
            y, x = struct.unpack("<HH", ctypes.string_at(memory[0x07000000], 4))
            hero[n] = (pose, (x & 511)-20, y & 255)
        left = ctypes.c_int.from_address(addr + 617*4).value if candidate else 0
        rows[n] = (state, bank, ctypes.string_at(pcm, 304), ctypes.string_at(pcm+784, 304), left)

    def capture(n, video):
        if n in rows:
            lcd = np.frombuffer(video[2], "<u2").reshape(160, 240)[:, 20:220]
            frames[n] = sha256(lut[lcd].tobytes()).digest()

    mgba.run(rom, steps, probe=observe, video_probe=capture)
    assert rows and rows.keys() == frames.keys()
    return rows, frames, hero


def pose_routes(old, new, lut):
    names = ("duck low-strike punch combo fight jump jump-strike double-jump run-jump "
             "hook-land stagger contact avoid edge throw cycle upper-jump upper-contact "
             "upper-avoid balcony-drop platform-drop wall street-prop").split()
    for robin in (False, True):
        poses = set()
        checked = 0
        for name in names:
            before, original, target = trace(old, name, False, lut, robin)
            after, frames, hero = trace(new, name, True, lut, robin)
            assert before.keys() == after.keys() and target.keys() == hero.keys()
            for n, row in after.items():
                assert row[:-1] == before[n][:-1], (robin, name, n)
                if not row[-1]:
                    assert frames[n] == original[n], (robin, name, n)
                if n not in hero or n-1 not in hero:
                    continue
                poses.add(hero[n][0])
                checked += 1
                # Each axis must stay between the last displayed position
                # and the cartridge pose's target on the unsmoothed port.
                for a, b, c in zip(hero[n-1][1:], hero[n][1:], target[n][1:]):
                    assert min(a, c) <= b <= max(a, c), (robin, name, n, hero[n], a, b, c)
        assert (set(range(15, 23)) | {10, 52, 54, 55}) <= poses, sorted(poses)
        print("Robin" if robin else "Batman", checked, "OBJ positions", sorted(poses), flush=True)


def encounter(name, rows, frames):
    tape = (replay_cart.HERE / (name + ".txt")).read_text().splitlines()
    out = replay_cart.ROOT / "build/batman-robin" / uuid4().hex
    try:
        replay_cart.replay(tape, out)
        cart = {}
        for path in out.glob("*.png"):
            n = int(path.name[:6]) - 1668
            with Image.open(path) as image:
                cart[n] = (path.with_suffix(".ram").read_bytes()[0x2c0], sha256(image.tobytes()).digest())
        hp = 19 if name == "upper-contact" else 20
        assert rows[972][0][182] == 20 and rows[973][0][182] == hp
        assert cart[max(cart)][0] == hp
        # Compare completed positions around the attack, allowing the same
        # one-refresh phase difference as the cartridge guard test.
        for n in (972, 973, 974) if hp == 19 else (972, 975, 978):
            assert frames[n] in [cart[k][1] for k in range(n-1, n+2) if k in cart], (name, n)
    finally:
        if out.exists():
            shutil.rmtree(out)


def updates(frames):
    return sum(frames[n] != frames[n-1] for n in frames if n-1 in frames)


def scrolling_kick(rom):
    """Normal Batman. Press B on the running stride at frame 1633."""
    steps = skip_intro() + ["5 input A", "100 input", "5 input A", "35 input",
                            "5 input UP", "25 input", "5 input A", "310 input"]
    for length in (49, 15, 15, 31, 15, 111, 15, 15, 31, 15):
        steps += [f"{length} input RIGHT", "1 input R"]
    steps += ["13 input RIGHT", "102 input LEFT"] + ["1 input B", "3 input"] * 12
    steps += ["1 input B", "1 input", "44 input LEFT", "18 input RIGHT", "57 input LEFT"]
    steps += ["3 input", "1 input B"] * 13 + ["44 input LEFT"]
    for length in (83, 15, 15):
        steps += [f"{length} input RIGHT", "1 input R"]
    steps += ["5 input RIGHT", "3 input RIGHT A", "16 input RIGHT", "6 input B", "15 input"]
    assert sum(int(s.split()[0]) for s in steps[:-2]) == 1632
    positions = []

    def observe(n, memory):
        if 1633 <= n <= 1635:
            y, x = struct.unpack("<HH", ctypes.string_at(memory[0x07000000], 4))
            positions.append(((x & 511)-20, y & 255))

    mgba.run(rom, steps, probe=observe)
    assert positions == [(99, 54)] * 3, positions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--poses", action="store_true", help="Audit both heroes across 23 routes")
    args = parser.parse_args()
    old = args.baseline.read_bytes()
    new = (args.candidate / "batman-robin.gba").read_bytes()
    scrolling_kick(old)
    scrolling_kick(new)
    colors = presets(args.candidate / "gamecom2gba.exe")["original"]
    lut = np.full(65536, 255, dtype=np.uint8)
    lut[list(map(pixel, colors.split(",")))] = [4, 2, 1, 0]
    if args.poses:
        pose_routes(old, new, lut)
        return
    for name in ("upper-contact", "upper-avoid", "fight", "combo", "throw", "ranged",
                 "lob-avoid", "run-jump", "street-prop", "rear-twice", "roof-get",
                 "balcony-throw", "balcony-fight", "fourth-lift"):
        before, original, _ = trace(old, name, False, lut)
        after, frames, _ = trace(new, name, True, lut)
        assert before.keys() == after.keys()
        for n, row in after.items():
            assert row[:-1] == before[n][:-1], (name, n)
            state, bank, _, _, left = row
            assert left in (0, 1, 2)
            if n-1 in after:
                previous = after[n-1]
                assert bank != previous[1], (name, n)
                if state[182] != previous[0][182] or state[196] == 15:
                    assert not left, (name, n)
            if not left:
                assert frames[n] == original[n], (name, n)
        if name.startswith("upper-"):
            encounter(name, after, frames)
        assert updates(frames) > updates(original), name
        print(name, len(after), updates(original), updates(frames), flush=True)


if __name__ == "__main__":
    main()
