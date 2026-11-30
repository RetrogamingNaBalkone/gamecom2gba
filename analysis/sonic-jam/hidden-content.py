"""Audit cartridge resource references; print metadata, never extracted assets."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path

from cartridge import DEFAULT_CART, read_cartridge


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", nargs="*", type=Path)
    parser.add_argument("--cart", type=Path, default=DEFAULT_CART)
    args = parser.parse_args()
    image = read_cartridge(args.cart)

    def byte(bank, pc):
        return image[(bank << 13) | (pc & 0x1fff)]

    def word(bank, pc):
        return byte(bank, pc) << 8 | byte(bank, pc + 1)

    print("Level music IDs (24:63CE):")
    print(" ".join(f"{level:02X}:{byte(0x24, 0x63ce + level):02X}" for level in range(12)))
    print("Boss sub-object frame-end handlers (26:7B04):")
    print(" ".join(f"{level:02X}:{word(0x26, 0x7b04 + 2 * level):04X}" for level in range(12)))
    print("Main-step flags for levels with zero sub-object handlers:")
    # Active, alternate-phase and defeated frame directories selected by
    # 26:6629 for these arenas. Each frame has a three-byte header, then
    # seven-byte steps terminated by FF. 26:77EE requires flag bit 20.
    for directory, count in ((0x85ff, 21), (0x89a0, 3), (0x89c6, 1),
                             (0x8c1e, 1), (0x8c3a, 1), (0x8cb8, 3),
                             (0x8cee, 9), (0x8f02, 1), (0x8f17, 1)):
        flags = set()
        for index in range(count):
            step = word(0x2b, directory + 2 * index) + 3
            for _ in range(16):
                if byte(0x2b, step) == 0xff:
                    break
                flags.add(byte(0x2b, step + 1))
                step += 7
            else:
                raise ValueError(f"Unterminated boss frame in directory {directory:04X}")
        print(f"2B:{directory:04X}, {count} frames: " +
              ",".join(f"{flag:02X}" for flag in sorted(flags)) +
              f"; sub-object bit set: {any(flag & 0x20 for flag in flags)}")

    objects = defaultdict(list)
    for level in range(12):
        pointer = word(0x27, 0x8630 + 13 * level + 5)
        for group in range(byte(0x27, pointer)):
            box = word(0x27, pointer + 1 + 6 * group)
            for index in range(byte(0x27, box + 4)):
                record = box + 5 + 5 * index
                kind = byte(0x27, record)
                if kind in (0x0d, 0x0e, 0x10, 0x11, 0x12, 0x13, 0x14):
                    objects[kind].append((level, record, word(0x27, record + 1), word(0x27, record + 3)))
    print("Scenery object references (level, bank27 address, X/Y):")
    for kind, entries in sorted(objects.items()):
        print(f"{kind:02X}: " + "; ".join(f"{level:02X} 27:{record:04X} ({x},{y})"
                                          for level, record, x, y in entries))

    print("Direct PASSWORD address pointers in cartridge code/table banks20–2F:")
    found = [offset for offset in range(0x40000, 0x60000 - 1)
             if image[offset:offset + 2] == b"\x65\x76"]
    print(", ".join(f"file {offset:06X}" for offset in found) or "none")
    referenced = defaultdict(list)
    for descriptor in range(0x801e, 0x9301, 5):
        referenced[byte(0x22, descriptor + 4)].append(descriptor)
    observed = set()
    for capture in args.captures:
        with (capture / "dma.csv").open(newline="") as source:
            for row in csv.DictReader(source):
                if int(row["dmc"], 16) & 6 == 2:
                    observed.add(int(row["dmbr"], 16))
    print("Descriptor pages not observed by DMA in the supplied captures (not proof of non-use):")
    for page in sorted(referenced.keys() - observed):
        descriptors = referenced[page]
        print(f"page {page:02X}, {len(descriptors)} descriptors, first 22:{descriptors[0]:04X}")


if __name__ == "__main__":
    main()
