"""Follow three Down+A drops from a clean start, including a held crouch."""
import argparse
import ctypes
from pathlib import Path
import struct

from check_audio import boot_mix, SKIP, batman_tape, mgba


def check(rom, held, arranged):
    tape = batman_tape("balcony-drop") + ["15 input DOWN", "7 input DOWN A"]
    tape += (["140 input DOWN", "15 input DOWN A"] if held else
             ["110 input", "12 input DOWN", "7 input DOWN A"])
    tape += ["150 input DOWN", "6 input B", "55 input"]
    state = None
    drops = []
    end = 0

    def observe(frame, memory):
        nonlocal state, end
        if frame == 820:
            base = memory[0x03000000]
            marker = struct.pack("<2i", 239, 389)
            ram = ctypes.string_at(base, 0x7e00)
            assert ram.count(marker) == 1
            state = (ctypes.c_int * 618).from_address(base + ram.index(marker) - 28)
        if frame < 1900:
            return
        y, floor, falling = state[7:10]
        if falling:
            end = frame
        elif end:
            assert floor-y == 150, (frame, floor, y)
            drops.append((frame, floor, y))
            end = 0
        if drops and not falling:
            at, level, target = drops[-1]
            assert floor == level and y == target
            if frame >= at+2:
                assert state[616] == target, (frame, state[616], target)

    mgba.run(rom, boot_mix(SKIP+tape, arranged), probe=observe)
    assert [(level,y) for _,level,y in drops] == [(231,81),(305,155),(389,239)], drops
    print("held" if held else "released", drops)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path)
    args = parser.parse_args()
    for palette in ("original", "grayscale", "diagnostic"):
        for arranged in (False, True):
            image = args.matrix / palette / "batman-robin.gba"
            for held in (False, True):
                check(image.read_bytes(), held, arranged)
