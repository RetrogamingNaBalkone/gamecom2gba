"""Compare player state per level update between Tigerbyte and the GBA port.

The original timeline comes from a reference capture: the RAM at each entry
into 23:6053 (updates.csv), or the last frame before it (state.csv). The port timeline is read from the
SONIC-JAM-RAM-1 block in EWRAM. Both are aligned on the frame where the tape
first holds RIGHT.

With --feed, the port does not follow the tape after the stage entry.
Before each of its level updates, the harness writes the input bits that the
original read in the update with the same number (00EA) and its clock. Both timelines are
then compared by update number, independent of the update pace.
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


def gameplay_line(lines):
    """Find movement after the stage-entry marker, excluding menu RIGHTs."""
    entered = False
    has_entry = any(any(label in line.split() for label in ("stage-entry", "entered")) for line in lines)
    for i, line in enumerate(lines):
        words = line.partition("#")[0].split()
        if len(words) < 2:
            continue
        if words[1] in ("stage-entry", "entered"):
            entered = True
        if (entered or not has_entry) and "RIGHT" in (k.upper() for k in words[2:]):
            return i
    raise ValueError("tape never holds RIGHT during gameplay")


def tape_start(lines):
    frame = 0
    start = gameplay_line(lines)
    for i, line in enumerate(lines):
        words = line.partition("#")[0].split()
        if not words:
            continue
        if i == start:
            return frame
        frame += int(words[0])
    raise ValueError("tape never holds RIGHT")


def snapshots(capture):
    """(frame, update number, RAM) after each original level update.

    updates.csv holds the RAM at each entry into 23:6053, the exact state
    after the previous update. Older captures only have state.csv, whose
    frame-end rows can fall inside an update (for example during 23:6220).
    """
    exact = capture / "updates.csv"
    if exact.exists():
        for r in csv.DictReader(exact.open(newline="")):
            if int(r["updates"]):
                yield int(r["frame"]), int(r["updates"]), bytes.fromhex(r["ram_0000_03ff"])
        return
    if not (capture / "state.csv").exists():
        raise FileNotFoundError(f"{exact} missing. Run reference/capture.py with --updates.")
    rows = list(csv.DictReader((capture / "state.csv").open(newline="")))
    for i in range(1, len(rows)):
        if rows[i]["updates"] != rows[i - 1]["updates"] and int(rows[i - 1]["updates"]):
            prev = rows[i - 1]
            ram = bytearray(0x400)
            ram[0xc0:0x100] = bytes.fromhex(prev["ram_00c0_00ff"])
            ram[0x200:0x300] = bytes.fromhex(prev["ram_0200_02ff"])
            yield int(prev["frame"]), int(prev["updates"]), bytes(ram)


def inputs(capture):
    """The feed word for each original level update, by update number: 00EA
    in bits 0-7 and, with bit 9, the clock 020E/020F in bits 16-31. The
    clock follows the update pace, which the feed decouples, and the stage
    clear tally (23:7E1F) scores the minutes."""
    feed, previous = {}, None
    for _, n, ram in snapshots(capture):
        bits = ram[0xea]
        if ram[0xdf] == 0x24 and previous is not None:
            # The victory pose suppresses decoded EA, while 23:7E8A/7EA9
            # still read BIOS A at 0213/0214 to accelerate the tally. At
            # entry 6053 those raw keys already belong to the next pass,
            # so the previous snapshot supplies A for the completed pass.
            bits = (bits & ~0x80) | (0x80 if previous[0x213] & 0x10 else 0)
        feed[n] = bits | 0x200 | ram[0x20e] << 16 | ram[0x20f] << 24
        previous = ram
    return feed


def original(capture, tape, memory=None):
    start = tape_start(tape.read_text().splitlines())
    out = []
    for frame, n, ram in snapshots(capture):
        if memory is not None:
            memory[n] = ram
        out.append((frame - start,) + row(n, ram))
    return out


FEED = 16 + 4 + 0x400 + 16


def port(rom, tape, feed=None, snapshot=None):
    lines = tape.read_text().splitlines()
    start = tape_start(lines)
    if feed is not None:
        # Keep the menus of the tape; the level input comes from the feed.
        lines = lines[:gameplay_line(lines)]
        lines.append(f"{len(feed) * 12 + 600} fed")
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
            if snapshot is not None:
                snapshot[updates] = block[20:]
            if feed is not None:
                bits = feed.get(updates + 1, 0)
                ctypes.memmove(seen["base"] + FEED, (0x100 | bits).to_bytes(4, "little"), 4)
    mgba.run(rom.read_bytes(), lines, None, probe=probe)
    return out


def compare(a, b, ram=None):
    """Rows with the same update number side by side; * marks a difference.

    ram = (first, end, original RAM, port RAM by update) adds a line with
    the differing bytes of that range (address original/port)."""
    by_update = {r[1]: r for r in b}
    print("upd   " + " ".join(f"{f:>13}" for f in FIELDS[1:]))
    for r in a:
        p = by_update.get(r[1])
        cells = []
        for i in range(2, len(r)):
            hexa = i in (2, 3, 6, 7, 8, 9, 10, 11)
            fmt = (lambda v: f"{v:x}") if hexa else str
            o = fmt(r[i])
            q = fmt(p[i]) if p else "-"
            cells.append(f"{o:>6}{'*' if p and p[i] != r[i] else ' '}{q:>6}")
        print(f"{r[1]:<5} " + " ".join(cells))
        if ram and r[1] in ram[2] and r[1] in ram[3]:
            first, end, o, q = ram
            diff = [f"{i:04x} {o[r[1]][i]:02x}/{q[r[1]][i]:02x}" for i in range(first, end)
                    if o[r[1]][i] != q[r[1]][i]]
            if diff:
                print("      ram: " + ", ".join(diff))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "dist/sonic-jam.gba")
    parser.add_argument("--tape", type=Path, default=ROOT / "scripts/sonic-jam/sonic3.txt")
    parser.add_argument("--capture", type=Path, default=ROOT / "build/sonic-jam/reference-sonic3")
    parser.add_argument("--reference-tape", type=Path, default=ROOT / "scripts/sonic-jam/reference/sonic3.txt")
    parser.add_argument("--from", dest="first", type=int, default=-20)
    parser.add_argument("--to", dest="last", type=int, default=200)
    parser.add_argument("--feed", action="store_true",
                        help="give the port the original input per update; --from/--to select updates")
    parser.add_argument("--ram", metavar="FIRST:END",
                        help="with --feed, also list differing RAM bytes in FIRST..END-1 (hex)")
    parser.add_argument("--check", action="store_true",
                        help="with --feed, print a summary and fail on differences or missing gameplay updates")
    args = parser.parse_args()
    if args.check and not args.feed:
        parser.error("--check requires --feed")
    if args.feed:
        o, q = {}, {}
        a = [r for r in original(args.capture, args.reference_tape, o) if args.first <= r[1] <= args.last]
        feed = {n: value for n, value in inputs(args.capture).items() if n <= args.last}
        b = [r for r in port(args.rom, args.tape, feed, q) if args.first <= r[1] <= args.last]
        ram = None
        if args.ram:
            first, end = (int(v, 16) for v in args.ram.split(":"))
            ram = (first, end, o, q)
        if args.check:
            by_update = {r[1]: r for r in b}
            differences, missing, compared = [], [], 0
            for r in a:
                actual = by_update.get(r[1])
                if actual is None:
                    # CLEAR/GAME OVER can execute multiple passes within a
                    # display period, beyond the frame-level probe cadence.
                    if not o[r[1]][0x2c6] & 0xa0:
                        missing.append(r[1])
                    continue
                compared += 1
                if r[2:] != actual[2:]:
                    differences.append(r[1])
                if ram and ram[2][r[1]][ram[0]:ram[1]] != ram[3][r[1]][ram[0]:ram[1]]:
                    differences.append(r[1])
            print(f"Compared {compared} updates; differing: {len(set(differences))}; missing gameplay: {len(missing)}")
            if not compared:
                raise SystemExit("No original/native updates were compared")
            if differences or missing:
                raise SystemExit(f"First differing update: {next(iter(differences), None)}; first missing: {next(iter(missing), None)}")
        else:
            compare(a, b, ram)
        return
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
