"""Cold boots with real menu input and SRAM carry-over in silent mGBA."""
import argparse
import ctypes
from pathlib import Path
from check_palette_frames import mgba
from test_palette_switch import run


def taps(*keys):
    return [step for key in keys for step in ("4 input "+key, "12 input")]


def duke(rom):
    episodes = ["1000 input"]+taps("START", "A")
    full = run(rom, episodes)
    classic = run(rom, episodes+taps("LEFT"))
    assert classic["pixels"] != full["pixels"]
    assert classic["save"][256] == 0xd0
    assert run(rom, episodes, classic["save"])["pixels"] == classic["pixels"]
    assert run(rom, episodes+taps("SELECT RIGHT"))["save"][256] == full["save"][256]
    play = taps("A", "A", "A", "A")+["160 input"]
    first = run(rom, episodes+play, classic["save"])["save"]
    assert first[0:2] == bytes([0xd3, 0])
    second = run(rom, episodes+taps("RIGHT", "DOWN")+play, first)["save"]
    assert second[256] == 0xe7 and second[224:226] == bytes([0xd3, 5])
    assert second[:18] == first[:18]
    assert run(rom, episodes, second)["pixels"] == full["pixels"]


def batman(rom):
    options = ["218 input", "1 input A", "1 input", "5 input A", "75 input",
               "5 input RIGHT", "20 input", "5 input A", "35 input"]+taps("DOWN")
    original = run(rom, options)
    arranged = run(rom, options+taps("RIGHT"))
    assert arranged["pixels"] != original["pixels"]
    assert run(rom, options, arranged["save"])["pixels"] == arranged["pixels"]
    restored = run(rom, options+taps("LEFT"), arranged["save"])
    assert restored["pixels"] == original["pixels"]
    assert run(rom, options+taps("SELECT LEFT"))["save"][:2] == original["save"][:2]

    def intro(save, hold=False):
        tape = ["12 input R" if hold else "12 input", "1500 input"]
        pcm = bytearray()
        # Compare the exact music FIFO before libretro resampling.
        def capture(frame, memory):
            base = memory[0x02000000]
            bank = ctypes.c_uint32.from_address(base+672).value
            pcm.extend(ctypes.string_at(base+784+336*bank, 304))

        mgba.run(rom, tape, initial_sram=save, probe=capture)
        return pcm

    a, b = intro(original["save"]), intro(arranged["save"])
    assert a != b and a == intro(restored["save"])
    assert intro(original["save"], True) == b
    assert intro(arranged["save"], True) == a
    assert run(rom, ["20 input R"], arranged["save"])["save"] == arranged["save"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path)
    args = parser.parse_args()
    for palette in ("original", "grayscale", "diagnostic"):
        for game, test in (("duke3d", duke), ("batman-robin", batman)):
            test((args.matrix/palette/(game+".gba")).read_bytes())
            print(game, palette, "passed")
