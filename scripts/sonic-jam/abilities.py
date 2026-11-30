"""Check ordinary air-input routes and compare them per update with Tigerbyte."""
import argparse
import ctypes
from pathlib import Path

import trace


def check(rom, name, capture, expected):
    tape = trace.ROOT / f"scripts/sonic-jam/{name}.txt"
    reference_tape = trace.ROOT / f"scripts/sonic-jam/reference/{name}.txt"
    original = trace.original(capture, reference_tape)
    native = trace.port(rom, tape, trace.inputs(capture))
    by_update = {row[1]: row for row in native}
    differences = [row[1] for row in original if row[1] > 0 and
                   (row[1] not in by_update or row[2:] != by_update[row[1]][2:])]
    assert not differences, f"{name}: first differing updates {differences[:10]}"
    original_actions = {row[2] for row in original}
    assert expected <= original_actions, f"Original did not exercise expected actions: {name}"
    observed, location = set(), {}

    def probe(frame, memory):
        if 0x02000000 not in memory:
            return
        if "base" not in location:
            at = ctypes.string_at(memory[0x02000000], 0x40000).find(b"SONIC-JAM-RAM-1\0")
            if at < 0:
                return
            location["base"] = memory[0x02000000] + at + 20
        observed.add(ctypes.string_at(location["base"] + 0xdf, 1)[0])

    # A second run uses only controller buttons and read-only observation.
    trace.mgba.run(rom.read_bytes(), tape.read_text().splitlines(), probe=probe)
    assert expected <= observed, f"Ordinary controller tape missed expected actions: {name}"
    if name == "knuckles-air":
        assert not ({0x21, 0x22, 0x23} & (observed | original_actions)), "Knuckles gained unearned flight"
    print(f"{name}: updates 1-{max(row[1] for row in original)} match; ordinary input actions exercised")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--tails", type=Path, default=trace.ROOT / "build/sonic-jam/reference-tails-strokes")
    parser.add_argument("--knuckles", type=Path, default=trace.ROOT / "build/sonic-jam/reference-knuckles-air")
    args = parser.parse_args()
    check(args.rom, "tails-flight", args.tails, {0x21, 0x22, 0x23})
    check(args.rom, "knuckles-air", args.knuckles, {7, 8})
