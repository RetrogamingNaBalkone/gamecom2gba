"""Compare player state per level update between Tigerbyte and the GBA port.

The original timeline comes from a reference capture's state.csv (the last
frame before each entry into 23:6053). The port timeline is read from the
SONIC-JAM-RAM-1 block in EWRAM. Both are aligned on the frame where the tape
first holds RIGHT.
"""
import argparse
import csv
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("mgba", ROOT / "scripts/indy-500/mgba.py")
mgba = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mgba)

FIELDS = ("upd", "act", "frm", "x", "y", "vx", "vy", "dx", "dy", "state", "ground", "rings")


def row(updates, ram):
    def b(a):
        return ram[a]

    def w(a):
        v = ram[a] << 8 | ram[a + 1]
        return v - 0x10000 if v & 0x8000 else v
    return (updates, b(0xdf), b(0xe7), w(0xf8) + b(0xe8), w(0xfa) + b(0xe9), b(0xe1), b(0xe2),
            b(0xe3), b(0xe4), b(0xec), b(0xee), w(0x25a))


def tape_start(lines):
    frame = 0
    for line in lines:
        words = line.partition("#")[0].split()
        if not words:
            continue
        if "RIGHT" in (k.upper() for k in words[2:]):
            return frame
        frame += int(words[0])
    raise ValueError("tape never holds RIGHT")


def original(capture, tape):
    start = tape_start(tape.read_text().splitlines())
    rows = list(csv.DictReader((capture / "state.csv").open(newline="")))
    out = []
    for i in range(1, len(rows)):
        if rows[i]["updates"] != rows[i - 1]["updates"] and int(rows[i - 1]["updates"]):
            prev = rows[i - 1]
            ram = bytearray(0x400)
            ram[0xc0:0x100] = bytes.fromhex(prev["ram_00c0_00ff"])
            ram[0x200:0x300] = bytes.fromhex(prev["ram_0200_02ff"])
            out.append((int(prev["frame"]) - start,) + row(int(prev["updates"]), ram))
    return out


def port(rom, tape):
    lines = tape.read_text().splitlines()
    start = tape_start(lines)
    out, seen = [], {"base": None, "last": -1}
    magic = b"SONIC-JAM-RAM-1\0"

    def probe(frame, memory):
        import ctypes
        if 0x02000000 not in memory:
            return
        if seen["base"] is None:
            data = ctypes.string_at(memory[0x02000000], 0x40000)
            at = data.find(magic)
            if at < 0:
                return
            seen["base"] = memory[0x02000000] + at
        block = ctypes.string_at(seen["base"], 16 + 4 + 0x400)
        if block[:16] != magic:
            return
        updates = int.from_bytes(block[16:20], "little")
        if updates != seen["last"]:
            seen["last"] = updates
            out.append((frame - start,) + row(updates, block[20:]))
    mgba.run(rom.read_bytes(), lines, None, probe=probe)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "dist/sonic-jam.gba")
    parser.add_argument("--tape", type=Path, default=ROOT / "scripts/sonic-jam/sonic3.txt")
    parser.add_argument("--capture", type=Path, default=ROOT / "build/sonic-jam/reference-sonic3")
    parser.add_argument("--reference-tape", type=Path, default=ROOT / "scripts/sonic-jam/reference/sonic3.txt")
    parser.add_argument("--from", dest="first", type=int, default=-20)
    parser.add_argument("--to", dest="last", type=int, default=200)
    args = parser.parse_args()
    a = [r for r in original(args.capture, args.reference_tape) if args.first <= r[0] <= args.last]
    b = [r for r in port(args.rom, args.tape) if args.first <= r[0] <= args.last]
    header = "frame " + " ".join(f"{f:>6}" for f in FIELDS)
    for name, rows in (("original", a), ("port", b)):
        print(name)
        print(header)
        for r in rows:
            print(f"{r[0]:5} " + " ".join(f"{v:6x}" if i in (1, 2, 5, 6, 7, 8, 9, 10) else f"{v:6}"
                                          for i, v in enumerate(r[1:])))


if __name__ == "__main__":
    main()
