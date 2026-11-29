"""Replay the first lap and measure the acceleration stretch in mGBA."""
import argparse
import array
import ctypes
from pathlib import Path
import zlib

from mgba import run
from symbols import COMPATIBILITY_ELF, symbols


def test(rom, elf, screenshots):
    addresses = symbols(elf)
    image = rom.read_bytes()
    state = {}
    marks = {}
    visible_updates = 0
    last_image = None
    audio_peak = 0
    audible_frames = 0
    first_lap = None

    def read(frame, memory):
        nonlocal first_lap
        def bytes_at(name, size):
            address = addresses[name]
            base = address & 0xff000000
            return ctypes.string_at(memory[base] + address - base, size)

        ram = bytes_at("gc_ram", 0x100)
        state.update(gba_frame=frame, period=int.from_bytes(bytes_at("gc_frames", 4), "little"),
                     lap=ram[0xca], position=int.from_bytes(ram[0xc8:0xca], "big"),
                     speed=ram[0xce], car=ram[0xf6], screen=ram[0xd5])
        if first_lap is None and state["lap"] == 2:
            first_lap = state["period"]
        trap = int.from_bytes(bytes_at("indy_trap_pc", 4), "little")
        if trap:
            raise RuntimeError(f"Indy 500 trapped at {trap:04x} after {frame} GBA frames")

    def picture(_frame, image):
        nonlocal last_image, visible_updates
        signature = zlib.crc32(image[2])
        if signature != last_image:
            visible_updates += 1
            last_image = signature

    def sound(chunk):
        nonlocal audio_peak, audible_frames
        if 2443 <= state.get("period", 0) < 2623:
            peak = max(map(abs, array.array("h", chunk)), default=0)
            audio_peak = max(audio_peak, peak)
            audible_frames += peak > 96

    def tape():
        # START, car A, default transmission, intro, then hold A.
        steps = [(1287, "", "input")]
        steps += [(8, "A", "input"), (120, "", "input")] * 5
        steps += [(16, "A", "input"), (200, "", "input"), (300, "", "acceleration-start")]
        steps += [(180, "A", "acceleration-end"), (1800, "A", "lap")]
        target = 0
        for periods, key, label in steps:
            target += periods
            while state.get("period", 0) < target:
                if state.get("gba_frame", 0) >= 200000:
                    raise RuntimeError(f"Replay did not reach period {target}: {state}")
                if label == "lap" and first_lap is not None and state["period"] >= first_lap + 12:
                    break
                yield f"1 input {key}"
            if label != "input":
                marks[label] = dict(state, visible_updates=visible_updates)
                print(label, marks[label], flush=True)
                yield f"0 {label}"

    run(image, tape(), screenshots, probe=read, video_probe=picture, audio_probe=sound)
    start, end, lap = (marks[label] for label in ("acceleration-start", "acceleration-end", "lap"))
    if start["screen"] != 4 or start["speed"] != 60 or end["speed"] != 226 or lap["lap"] < 2 or lap["car"] != 0:
        raise RuntimeError("The replay did not accelerate and complete a lap with car A")
    if first_lap != 3491:
        raise RuntimeError(f"Lap 2 began at period {first_lap}; Tigerbyte reached it at period 3491")
    if audio_peak < 500 or audible_frames < 100:
        raise RuntimeError("The engine did not produce Direct Sound output during acceleration")
    frames = end["gba_frame"] - start["gba_frame"]
    updates = end["visible_updates"] - start["visible_updates"]
    print(f"{len(image)} ROM bytes, {frames} GBA frames for 180 game.com periods, "
          f"{updates} visible updates, audio peak {audio_peak} across {audible_frames} batches")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=COMPATIBILITY_ELF.with_name("indy-500-compat.gba"))
    parser.add_argument("--elf", type=Path, default=COMPATIBILITY_ELF)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    test(args.rom, args.elf, args.screenshots)
