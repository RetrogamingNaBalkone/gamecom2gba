"""Verify the traffic mixer against a Tigerbyte `traffic.csv` capture."""

import argparse
from collections import Counter
import csv
from pathlib import Path


def mix(f0, f1, r1, r2, carry, reverse):
    def rotate(value):
        nonlocal carry
        if reverse:
            result = (value >> 1) | (carry << 7)
            carry = value & 1
        else:
            result = ((value << 1) | carry) & 255
            carry = value >> 7
        return result

    r1, r2 = rotate(r1), rotate(r2)
    low = rotate(rotate(f0)) + (r2 if reverse else r1) + carry
    carry = low >> 8
    high = rotate(rotate(f1))
    high = high - r2 - carry - 1 if reverse else high + r2 + carry + 1
    return low & 255, high & 255


def verify(path):
    counts = Counter()
    entry = prepared = None
    draw_ready = False
    phase_entry = phase_before_decrement = None
    with path.open(newline="") as capture:
        for row in csv.DictReader(capture):
            if row["bank"] == "80":
                pc = int(row["pc"], 16)
                phase = int(row["ea"])
                if pc in (0x4188, 0x4227):
                    draw_ready = bool(int(row["carry"]))
                elif pc == 0x5098:
                    phase_entry = phase, int(row["speed"]), draw_ready
                    phase_before_decrement = None
                elif pc == 0x50d7 and phase_entry is not None:
                    old, speed, _ = phase_entry
                    expected = old
                    if not old and speed:
                        expected = 4 if speed <= 64 else 3 if speed <= 128 else 2 if speed <= 160 else 1
                    if phase != expected:
                        raise ValueError(f"frame {row['frame']}: expected EA={expected} before decrement, got {phase}")
                    phase_before_decrement = phase
                elif pc == 0x50d9 and phase_entry is not None:
                    if phase_before_decrement is not None:
                        expected = (phase_before_decrement - 1) & 255
                        if phase != expected:
                            raise ValueError(f"frame {row['frame']}: expected EA={expected} after decrement, got {phase}")
                        old, _, ready = phase_entry
                        counts["EA updates"] += 1
                        counts["EA updates after a ready draw check"] += ready
                        counts["EA direction changes"] += bool((old ^ phase) & 2)
                    phase_entry = phase_before_decrement = None
            if row["bank"] != "83":
                continue
            pc = int(row["pc"], 16)
            frame = row["frame"]
            f0, f1, ea, r1, r2, clock1, clock2, carry = (
                int(row[key]) for key in ("f0", "f1", "ea", "r1", "r2", "clock1", "clock2", "carry")
            )
            if pc == 0x768e:
                if entry is not None:
                    raise ValueError(f"frame {frame}: missing mixer return before next call")
                entry = f0, f1, bool(ea & 2)
            elif entry is not None and pc in (0x7696, 0x76b0):
                old_f0, old_f1, reverse = entry
                expected_f0 = (old_f0 + (-1 if reverse else 1)) & 255
                if (reverse != (pc == 0x76b0) or (f0, f1) != (expected_f0, old_f1)
                        or (r1, r2, carry) != (clock1, clock2, 0)):
                    raise ValueError(f"frame {frame}: unexpected mixer inputs at {pc:04x}")
                prepared = mix(f0, f1, r1, r2, carry, reverse)
            elif entry is not None and pc in (0x76aa, 0x76c4):
                reverse = pc == 0x76c4
                if entry[2] != reverse or prepared != (f0, f1):
                    raise ValueError(f"frame {frame}: predicted {prepared}, got {(f0, f1)} at {pc:04x}")
                counts["right" if reverse else "left"] += 1
                entry = prepared = None
    if not counts["left"] and not counts["right"]:
        raise ValueError("No complete traffic mixer calls in the capture")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    counts = verify(args.capture)
    print(f"Matched {counts['left'] + counts['right']} calls: {counts['left']} left, {counts['right']} right")
    if counts["EA updates"]:
        print(f"EA updates: {counts['EA updates']}, "
              f"{counts['EA updates after a ready draw check']} after a ready draw check, "
              f"{counts['EA direction changes']} direction changes")


if __name__ == "__main__":
    main()
