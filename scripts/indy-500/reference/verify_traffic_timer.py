"""Check ranked timer slot 2 and measure the ordering of its consumers."""

import argparse
from collections import Counter, defaultdict
import csv
from heapq import merge
from pathlib import Path
from statistics import median


CYCLES_PER_PERIOD = 82_287
TIMER_START = 0x156
DRAW_ENTRY = (0x80, 0x4224)
DRAW_CHECK = (0x80, 0x4227)
ARM_SLOT = (0x80, 0x4E30)
STEERING_CHECK = (0x81, 0x745E)
REAR_ENTRY = (0x81, 0x6F96)
REAR_TIMER_CHECKS = {(0x81, 0x6FA1), (0x81, 0x6FD4)}
REAR_CHECK = (0x81, 0x6FAB)
REAR_ATTEMPT = (0x81, 0x6FBC)
TICK_SOURCES = {(0x02, 0x3666): "BIOS", (0x80, 0x5D69): "PCM"}
EXPIRY_SOURCES = {(0x02, 0x369C): "BIOS", (0x80, 0x5D9F): "PCM"}
CHECKS = {DRAW_ENTRY, DRAW_CHECK, STEERING_CHECK, REAR_ENTRY, REAR_CHECK, REAR_ATTEMPT} | REAR_TIMER_CHECKS


def draw_profile(row):
    if "timer1_reload" not in row or "impact_count" not in row:
        return None
    speed = int(row["speed"])
    path = ("roll" if int(row["lap"]) == 0 else "hold" if int(row["impact_count"]) else
            "stopped" if speed == 0 else "low speed" if speed <= 60 else "driving")
    source = "PCM" if int(row["timer1_reload"]) == 208 else "BIOS"
    return f"{path}, {source}"


def read_rows(path, watch):
    with path.open(newline="") as trace:
        for row in csv.DictReader(trace):
            time = int(row["frame"]) * CYCLES_PER_PERIOD + int(row["cycle"])
            address = int(row["pc"], 16)
            if watch:
                location = int(row["address"], 16)
                if TIMER_START <= location <= TIMER_START + 2:
                    operation = int(row["mmu2"], 16), address
                    yield time, 0, (location, int(row["value"], 16), operation)
            else:
                operation = int(row["bank"], 16), address
                if operation in CHECKS:
                    yield time, 1, (row, operation)


def verify(traffic, watch):
    slot = bytearray(3)
    initialized = set()
    counts = Counter()
    gaps = defaultdict(list)
    last_tick = None
    draw_entry_time = None
    last_draw = None
    last_draw_profile = None
    last_rearm = None
    expiry_time = None
    expiry_source = None
    expiry_seen_by_draw = False
    expiry_seen_by_rear = False
    speed = damage = 0
    expiry_group = None
    for time, kind, event in merge(read_rows(traffic, False), read_rows(watch, True), key=lambda item: item[:2]):
        if kind == 0:
            address, value, operation = event
            slot[address - TIMER_START] = value
            initialized.add(address)
            source = TICK_SOURCES.get(operation)
            if counts["timer samples"] and address == TIMER_START + 2 and source:
                if last_tick and last_tick[1] == source:
                    gaps[source].append(time - last_tick[0])
                last_tick = time, source
            if address == TIMER_START:
                if operation == ARM_SLOT:
                    if slot != b"\x01\x00\x02":
                        raise ValueError(f"cycle {time}: expected arming for two ticks, got {slot.hex()}")
                    if last_draw and last_draw[1]:
                        delay = time - last_draw[0]
                        gaps["ready draw to rearm"].append(delay)
                        if last_draw_profile:
                            gaps[f"ready draw to rearm ({last_draw_profile})"].append(delay)
                        last_rearm = time, last_draw_profile
                expiry_source = EXPIRY_SOURCES.get(operation) if value == 0 else None
                expiry_time = time if expiry_source else None
                expiry_seen_by_draw = False
                expiry_seen_by_rear = False
                expiry_group = None
                if counts["timer samples"] and expiry_source:
                    counts[f"{expiry_source} expiries"] += 1
                    driving = "damaged" if damage >= 32 else "moving" if speed else "stopped"
                    expiry_group = f"{expiry_source} {driving}"
                    counts[f"{expiry_group} expiries"] += 1
            continue

        row, operation = event
        frame = row["frame"]
        if len(initialized) != len(slot):
            raise ValueError(f"frame {frame}: missing initial writes for timer slot 2")
        expected = slot[0], int.from_bytes(slot[1:], "big")
        recorded = int(row["timer_state"]), int(row["timer_ticks"])
        if expected != recorded:
            raise ValueError(f"frame {frame} at {row['pc']}: expected timer {expected}, got {recorded}")
        counts["timer samples"] += 1
        speed, damage = int(row["speed"]), int(row["damage"])
        if operation == DRAW_ENTRY:
            draw_entry_time = time
        elif operation == DRAW_CHECK:
            if last_rearm:
                rearmed, profile = last_rearm
                delay = time - rearmed
                gaps["rearm to next draw check"].append(delay)
                if profile:
                    gaps[f"rearm to next draw check ({profile})"].append(delay)
                last_rearm = None
            draw_ready = bool(int(row["carry"]))
            last_draw = time, draw_ready, expected, draw_entry_time
            last_draw_profile = draw_profile(row) if draw_ready else None
            draw_entry_time = None
            if draw_ready and expiry_source and not expiry_seen_by_draw:
                counts["expiries seen by drawing"] += 1
                expiry_seen_by_draw = True
        elif operation == STEERING_CHECK and int(row["carry"]):
            if expected != (0, 0):
                raise ValueError(f"frame {frame}: steering ready with timer {expected}")
            counts["ready steering checks"] += 1
            if int(row["curvature"]) >= 4:
                counts["ready steering checks in strong bends"] += 1
        elif operation in REAR_TIMER_CHECKS:
            if not int(row["carry"]):
                if last_draw and not last_draw[1] and last_draw[2] == expected == (1, 1):
                    gaps["busy draw to busy rear"].append(time - last_draw[0])
            elif expiry_source and not expiry_seen_by_rear:
                counts[f"{expiry_source} expiries seen by rear"] += 1
                if expiry_group is not None:
                    counts[f"{expiry_group} expiries seen by rear"] += 1
                expiry_seen_by_rear = True
                if last_draw and not last_draw[1]:
                    draw_time, _, draw_slot, entry_time = last_draw
                    gaps[f"busy draw to ready rear ({expiry_source})"].append(time - draw_time)
                    if draw_slot == (1, 1) and draw_time <= expiry_time:
                        counts[f"{expiry_source} expired between draw and rear"] += 1
                    elif draw_slot == (0, 0) and entry_time is not None and entry_time <= expiry_time < draw_time:
                        counts[f"{expiry_source} expired inside draw check"] += 1
                    else:
                        counts[f"{expiry_source} other busy-draw rear expiries"] += 1
        elif operation == REAR_CHECK:
            if expected != (0, 0):
                raise ValueError(f"frame {frame}: damaged rear check with timer {expected}")
            counts["eligible damaged rear checks"] += 1
            if last_draw:
                counts["damaged rear checks after a ready drawing check"] += last_draw[1]
        elif operation == REAR_ATTEMPT:
            if int(row["rear_checks"]) != 8:
                raise ValueError(f"frame {frame}: damaged rear attempt without eight checks")
            counts["eighth-check attempts"] += 1
    if not counts["timer samples"]:
        raise ValueError("No ranked timer samples in the trace")
    return counts, gaps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="directory with traffic.csv and a watch of 0156-0158")
    args = parser.parse_args()
    counts, gaps = verify(args.capture / "traffic.csv", args.capture / "watch.csv")
    for label, count in counts.items():
        print(f"{label}: {count}")
    for label, cycles in gaps.items():
        description = f"{label} tick gap" if label in ("BIOS", "PCM") else label
        print(f"{description}: {min(cycles)} / {median(cycles):g} / {max(cycles)} cycles "
              f"(min/median/max, {len(cycles)} intervals)")


if __name__ == "__main__":
    main()
