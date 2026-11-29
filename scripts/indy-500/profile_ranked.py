"""Write the ranked camera replay's timing markers or race state to CSV."""
import argparse
import csv
from pathlib import Path
import struct
import sys

from test_native import RECORD_WITH_LANE_BYTE, RANKED_LAUNCH, RANKED_READY, ROOT, read_symbol, run, symbols


SAMPLE = struct.Struct("<4I")
CAPACITY = 128
STAGES = ("step", "player_ready", "bounds", "contact", "race_ready", "audio", "video",
          "rear_schedule", "draw_schedule", "rear_check", "draw_passes", "motion_passes")
STATE_COLUMNS = ("period", "position", "speed_q8", "lateral_q4", "contacts", "wall_hold", "rival_hold",
                 "impact", "f0", "f1", "place", "ea", "rear_checks", "tick_in", "rearm_in", "draw_in",
                 "rear_in", "ready_in", "timer_ticks", "pcm", "damage", "finished")


def write_race_state(writer, elf, period, memory, finished):
    race = read_symbol(memory, elf, "native_race", "<IHh2xH4xB5xBB")
    random, place, direction, rear = read_symbol(memory, elf, "native_grid", "<36xH2xB3xBB")
    timer = read_symbol(memory, elf, "native_grid", "<52xIIIHHBB")
    damage, = read_symbol(memory, elf, "native_damage", "<B")
    data, = read_symbol(memory, elf, "native_grid", f"<{3 * RECORD_WITH_LANE_BYTE.size}s")
    records = []
    for position, lane, speed, lane_byte in RECORD_WITH_LANE_BYTE.iter_unpack(data):
        records.extend((None, None, None) if lane == -128 else (position, speed, lane_byte))
    writer.writerow((period, *race, random & 255, random >> 8, place, direction, rear, *timer,
                     damage, finished, *records))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "build/indy-500/native-stored-contacts-profile")
    parser.add_argument("--chase", action="store_true", help="keep the chase camera selected")
    parser.add_argument("--state", action="store_true", help="record one row of race state per display period")
    parser.add_argument("--finish", action="store_true", help="continue the state replay through the finish")
    args = parser.parse_args()
    if args.finish and not args.state:
        parser.error("--finish requires --state")
    elf = symbols(args.directory / "runtime.elf")
    if args.state and "advance_traffic_mixes" not in elf:
        parser.error("race state requires a runtime with ordered traffic and mixer timing")
    if not args.state and "indy_ranked_profile" not in elf:
        parser.error("runtime was built without -IndyProfileRanked")
    image = (args.directory / "indy-500.gba").read_bytes()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    if args.state:
        writer.writerow((*STATE_COLUMNS, *(f"rival{i}_{field}" for i in range(3)
                                           for field in ("position", "speed", "lane_byte"))))
    else:
        writer.writerow(("period", "cycle", "step", "stage", "value"))
    previous = 0
    finished = 0

    def probe(frame, memory):
        nonlocal previous, finished
        if frame < RANKED_READY:
            return
        if args.state:
            if not (args.finish and finished):
                finished, = read_symbol(memory, elf, "native_finished", "<B")
                write_race_state(writer, elf, frame - RANKED_READY, memory, finished)
            return
        count, = read_symbol(memory, elf, "indy_ranked_profile_count", "<I")
        if frame > RANKED_READY:
            if count - previous > CAPACITY:
                raise RuntimeError(f"Profile ring overflow at frame {frame}")
            data = read_symbol(memory, elf, "indy_ranked_profile", f"<{CAPACITY * SAMPLE.size}s")[0]
            for index in range(previous, count):
                cycle, step, value, stage = SAMPLE.unpack_from(data, (index % CAPACITY) * SAMPLE.size)
                writer.writerow((frame - RANKED_READY, cycle, step, STAGES[stage], value))
        previous = count

    first = "1 input A" if args.chase else "1 input A UP"

    def tape():
        yield from RANKED_LAUNCH
        yield first
        if args.finish:
            for _ in range(140):
                if finished:
                    return
                yield "300 input A"
            if not finished:
                raise RuntimeError("The ranked race did not reach the finish")
        else:
            yield "2519 input A"

    run(image, tape(), probe=probe)


if __name__ == "__main__":
    main()
