"""Exercise pause input, all three cartridge codes and the life cap in mGBA.

The route starts cold and uses controller buttons only. RAM is read to
check progress; no state is written. Snapshots are not retained.
"""
import argparse
import ctypes
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("mgba", ROOT / "scripts/indy-500/mgba.py")
mgba = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mgba)


def check(rom):
    tape = ["580 input", "8 input A", "90 input", "8 input A", "120 input",
            "8 input A", "286 stage-entry", "8 input START", "24 paused"]
    checkpoints = {}

    def mark(label):
        tape.append(f"1 {label}")
        checkpoints[sum(int(s.split()[0]) for s in tape)] = label

    mark("before")
    for repeat in range(8):
        for key in ("A", "A", "R", "R"):
            tape.extend((f"8 input {key}", "12 input"))
    mark("nine-lives")
    for key in ("A", "B", "L", "A"):
        tape.extend((f"8 input {key}", "12 input"))
    mark("one-ring-code")
    for key in ("A", "B", "B", "A", "L", "A", "R", "A", "B", "A"):
        tape.extend((f"8 input {key}", "12 input"))
    mark("flight-code")
    tape.extend(("8 input START", "60 input RIGHT", "18 input A", "60 resumed"))
    mark("after")
    states = {}

    def probe(frame, memory):
        if frame not in checkpoints or 0x02000000 not in memory:
            return
        data = ctypes.string_at(memory[0x02000000], 0x40000)
        at = data.find(b"SONIC-JAM-RAM-1\0")
        if at < 0:
            raise AssertionError("The ordinary menu route did not reach gameplay")
        states[checkpoints[frame]] = data[at + 16:at + 20 + 0x400]

    mgba.run(rom.read_bytes(), tape, None, probe=probe)
    assert len(states) == len(checkpoints), states.keys()
    base_updates = states["before"][:4]
    for label in ("nine-lives", "one-ring-code", "flight-code"):
        assert states[label][:4] == base_updates, f"Logic advanced while paused: {label}"
    assert states["nine-lives"][4 + 0x210] == 9, "Extra-life code or cap differs"
    assert states["one-ring-code"][4 + 0x20a] & 4, "Alternate-damage code did not execute"
    ram = states["flight-code"][4:]
    assert ram[0x20a] & 5 == 5 and ram[0x2c0] == 1 and ram[0x2c1] == 0xc8
    assert states["after"][:4] != base_updates, "Start did not resume play"
    print("Cold menus, pause freeze, all three codes, nine-life cap and resume: passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    check(parser.parse_args().rom)
