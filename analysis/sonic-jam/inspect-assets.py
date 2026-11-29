"""List level and audio descriptors, and summarize observed ROM/DMA use."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import struct

from cartridge import DEFAULT_CART, SIZE, read_cartridge


def offset(bank, pc):
    return (bank << 13) + (pc & 0x1fff)


def levels(image):
    modes = ("Sonic 3", "Sonic 2", "Sonic & Knuckles")
    print("Level descriptors at 27:8630; dimensions in original pixels:")
    for index in range(12):
        entry = 0x8630 + index * 13
        bank, terrain, *pointers = struct.unpack_from(">B6H", image, offset(0x27, entry))
        width, height, sections = struct.unpack_from(">HHB", image, offset(bank, terrain))
        print(f"{index:02x} {modes[index // 4]:17} 27:{entry:04x}  "
              f"terrain={bank:02x}:{terrain:04x} {width:5}x{height:<4} sections={sections:2}  "
              + " ".join(f"{p:04x}" for p in pointers))


def effects(image, observed):
    print("PCM table entries; * indicates an observed selector value:")
    for table, count, high in ((0x527c, 10, 0), (0x529a, 28, 0x80)):
        for index in range(count):
            entry = table + index * 3
            bank, address = struct.unpack_from(">BH", image, offset(0x20, entry))
            selector = high + index
            mark = "*" if selector in observed else " "
            print(f"{mark}{selector:02x} 20:{entry:04x} -> {bank:02x}:{address:04x}")


def inspect_capture(path):
    def rows(name):
        with (path / f"{name}.csv").open(newline="") as source:
            yield from csv.DictReader(source)

    events = list(rows("events"))
    entered = next((int(r["frame"]) for r in events
                    if r["event"] == "entry" and r["id"] == "00"), None)
    if entered is None:
        raise ValueError(f"No game launch in {path}")
    blits = Counter()
    has_dma = (path / "dma.csv").is_file()
    if has_dma:
        for row in rows("dma"):
            page = int(row["dmbr"], 16)
            if int(row["frame"]) >= entered and page >= 0x10 and int(row["dmc"], 16) & 6 == 2:
                blits[page] += 1

    reads = (path / "reads.bin").read_bytes()
    if len(reads) != SIZE:
        raise ValueError(f"Invalid ROM read trace in {path}")
    counts = Counter((r["event"], int(r["id"], 16)) for r in events)
    print(f"\n{path.name}, game launched at display period {entered}")
    for event in ("stage-init", "music", "effect"):
        print(f"  {event}: " + ", ".join(f"{i:02x} ({n})" for (kind, i), n in sorted(counts.items())
                                         if kind == event))
    if has_dma:
        print("  DMA pages: " + ", ".join(f"{p:02x} ({n})" for p, n in sorted(blits.items())))
    print("  CPU banks read: " + ", ".join(
        f"{bank:02x}" for bank in range(0x20, 0x100) if 1 in reads[offset(bank, 0):offset(bank + 1, 0)]
    ))
    return {i for kind, i in counts if kind == "effect"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path, nargs="*")
    parser.add_argument("--cart", type=Path, default=DEFAULT_CART)
    args = parser.parse_args()
    image = read_cartridge(args.cart)
    levels(image)
    observed = set()
    for capture in args.captures:
        observed.update(inspect_capture(capture))
    effects(image, observed)


if __name__ == "__main__":
    main()
