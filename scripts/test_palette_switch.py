"""Live palette changes, input isolation and cold SRAM reload in silent mGBA."""
import argparse
import ctypes as c
from pathlib import Path
import struct
from check_palette_frames import mgba, routes, indy, batman_tape
from test_palettes import GAMES


def start(game):
    if game == "batman-robin":
        street = batman_tape("street")
        return ["218 title", "1 input A", "1 signal", "5 input A", "75 menu"] + street[:street.index("20 idle")+1]
    if game == "indy-500":
        return indy.AT_LAUNCH
    if game == "mortal-kombat-trilogy":
        fight = list(routes(game))[1]
        return fight[:fight.index("160 idle")+1]
    if game == "sonic-jam":
        return next(routes(game))[:9]
    if game == "resident-evil-2":
        return next(routes(game))[:5]
    return next(routes(game))[:14]


def run(rom, steps, save=None):
    result = {}
    last = sum(int(s.split()[0]) for s in steps)

    def capture(frame, memory):
        if frame == last:
            result["save"] = c.string_at(memory[0xe000000], 32768)
            result["pal"] = c.string_at(memory[0x5000000], 1024)
            result["items"] = struct.unpack("<2I", c.string_at(memory[0x3000000]+496, 8))

    def screen(frame, video):
        if frame == last:
            result["pixels"] = video[2]

    mgba.run(rom, steps, probe=capture, video_probe=screen, initial_sram=save)
    return result


def effect(rom, prefix, saved):
    # Both runs reach the effect naturally. Change in the middle of it,
    # then compare the affected frame and the return to normal colors.
    for duration in (8, 40):
        live = run(rom, prefix+[f"{duration} input SELECT RIGHT"])
        fixed = run(rom, prefix+[f"{duration} input"], saved)
        assert live["pixels"] == fixed["pixels"]
        assert live["pal"][2:10] == fixed["pal"][2:10]


def check(rom, game):
    count, initial = struct.unpack_from("<HH", rom, 192)
    prefix = start(game)
    steps = []
    expected = initial
    marks = {}
    for direction in ["UP", "LEFT", "RIGHT"] + ["RIGHT"] * count + ["UP", "RIGHT"]:
        expected = (expected + {"LEFT": -1, "RIGHT": 1, "UP": -expected}[direction]) % count
        steps += ["10 input SELECT "+direction, "5 input SELECT"]
        marks[sum(int(s.split()[0]) for s in prefix+steps)] = expected

    def probe(n, m):
        if n in marks:
            i = marks[n]
            data = c.string_at(m[0xe000000]+0x7ff8, 4)
            if n != min(marks) or initial:
                assert data == bytes([80, 1, i, 255-i]), (game, n, data, i)
            pal = c.string_at(m[0x5000000]+2, 8)
            assert pal == rom[196+i*8:204+i*8], (game, n, i, pal.hex())

    mgba.run(rom, prefix+steps, probe=probe)
    test = ["6 input SELECT", "20 input SELECT RIGHT", "12 input RIGHT",
            "4 input", "10 input SELECT DOWN", "6 input"]
    idle = ["58 input"]
    control = run(rom, prefix+idle)
    changed = run(rom, prefix+test)
    i = (initial+1) % count
    assert changed["save"][0x7ff8:0x7ffc] == bytes([80, 1, i, 255-i])
    assert changed["save"][:0x7ff8] == control["save"][:0x7ff8]
    assert changed["pal"][10:14] == control["pal"][10:14]
    restored = run(rom, ["100 input"], changed["save"])
    assert restored["pal"][2:10] == rom[196+i*8:204+i*8], game
    # Compare against a clean boot with that palette already selected.
    # This catches movement, menu navigation, bezel changes and stale OBJ colors.
    saved = bytearray(b"\xff"*32768)
    saved[0x7ff8:0x7ffc] = changed["save"][0x7ff8:0x7ffc]
    base = run(rom, prefix+idle, bytes(saved))
    assert changed["pixels"] == base["pixels"], game
    if game == "batman-robin":
        effect(rom, prefix+["30 idle", "6 pause START", "15 held"], bytes(saved))
    if game == "duke3d":
        effect(rom, prefix[:-1]+["60 card", "2 input START", "405 damage"], bytes(saved))
    for invalid in [bytes([80, 1, 2, 0]), bytes([80, 1, count, 255-count])]:
        saved[0x7ff8:0x7ffc] = invalid
        boot = run(rom, ["100 input"], bytes(saved))
        assert boot["pal"][2:10] == rom[196+initial*8:204+initial*8], game
    if game == "duke3d":
        code = ["6 input START", "40 pause"]
        for key in ["A", "L", "SELECT LEFT", "B", "L", "SELECT", "SELECT"]:
            code.extend(["4 input "+key, "4 input"])
        assert run(rom, prefix+code)["items"] == (1, 100)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path)
    parser.add_argument("--game", choices=GAMES)
    args = parser.parse_args()
    for game, titles in GAMES.items():
        if args.game and args.game != game:
            continue
        for title in titles:
            for name in ("original", "diagnostic"):
                check((args.matrix/name/(title+".gba")).read_bytes(), game)
                print(title, name, "passed", flush=True)
