"""Record ordinary campaign clocks and score bonuses without modifying RAM.

The first observed initialized tally of each act is retained. Its remaining
bonus may already be one step below the initial (9 - minutes) * 5 amount.
No images, audio or temporary files are written; --report retains JSON.
"""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path

import trace


class ClockAudit:
    """Check the whole action-24 interval, including its entry boundary."""
    def __init__(self):
        self.acts = {}
        self.previous = None

    def observe(self, frame, update, ram):
        level, action = ram[0xde], ram[0xdf]
        clock = list(ram[0x20e:0x210])
        active = action == 0x24 and not ram[0x2c6] & 0x20
        if active:
            if level not in self.acts:
                self.acts[level] = {"level": level, "first_frame": frame, "last_frame": frame,
                                    "first_update": update, "last_update": update,
                                    "first_clock": clock, "last_clock": clock, "samples": 0,
                                    "entry_tick_latched": bool(ram[0xc8] & 1),
                                    "entry_bonus_initialized": bool(ram[0x239] & 0x80),
                                    "changes": [], "entry_changes": []}
            row = self.acts[level]
            if self.previous is not None:
                before_level, before_action, before_clock = self.previous
                if before_level == level and before_action != 0x24 and before_clock != clock:
                    row["entry_changes"].append({"frame": frame, "update": update,
                                                  "before": before_clock, "after": clock})
            if row["last_clock"] != clock:
                row["changes"].append({"frame": frame, "update": update,
                                        "before": row["last_clock"], "after": clock})
            row.update(last_frame=frame, last_update=update, last_clock=clock)
            row["samples"] += 1
        self.previous = (level, action, clock)

    def report(self):
        return list(self.acts.values())

    def check(self):
        assert self.acts, "No tally clock interval observed"
        assert all(r["last_update"] > r["first_update"] for r in self.acts.values()), "Incomplete tally interval"
        assert all(r["last_frame"] - r["first_frame"] >= 48 for r in self.acts.values()), "Tally interval does not span a clock period"
        assert all(not r["changes"] and not r["entry_changes"] for r in self.acts.values()), "Clock advanced on tally entry or during tally"


def tally(frame, update, ram):
    if ram[0xdf] != 0x24 or not ram[0x239] & 0x80 or ram[0x2c6] & 0x20:
        return None
    return {
        "frame": frame, "update": update, "level": ram[0xde],
        "clock_020e_020f": list(ram[0x20e:0x210]),
        "initial_time_bonus": (9 - ram[0x20f]) * 5,
        "remaining_time_bonus_023a": ram[0x23a],
        "score_020b_020d": ram[0x20b:0x20e][::-1].hex(),
        "rings": int.from_bytes(ram[0x25a:0x25c], "big"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("tape", type=Path)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--check-clock", action="store_true", help="require frozen original/native tally clocks, including entry")
    args = parser.parse_args()
    original, native, pointers = {}, {}, {}
    original_clock, native_clock = ClockAudit(), ClockAudit()
    for frame, update, ram in trace.snapshots(args.reference):
        original_clock.observe(frame, update, ram)
        row = tally(frame, update, ram)
        if row is not None:
            original.setdefault(row["level"], row)

    def probe(frame, memory):
        if 0x02000000 not in memory:
            return
        if "state" not in pointers:
            data = ctypes.string_at(memory[0x02000000], 0x40000)
            at = data.find(b"SONIC-JAM-RAM-1\0")
            if at < 0:
                return
            pointers["state"] = memory[0x02000000] + at
        data = ctypes.string_at(pointers["state"] + 16, 4 + 0x400)
        update, ram = int.from_bytes(data[:4], "little"), data[4:]
        native_clock.observe(frame, update, ram)
        row = tally(frame, update, ram)
        if row is not None:
            native.setdefault(row["level"], row)

    rom = args.rom.read_bytes()
    trace.mgba.run(rom, args.tape.read_text(encoding="utf-8-sig").splitlines(), probe=probe)
    result = {
        "sha256": hashlib.sha256(rom).hexdigest(),
        "environment": "mGBA libretro, ordinary controller input; RAM read only",
        "reference": str(args.reference),
        "original": list(original.values()), "native": list(native.values()),
        "tally_clocks": {"original": original_clock.report(), "native": native_clock.report()},
    }
    output = json.dumps(result, indent=2) + "\n"
    print(output, end="")
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(output, encoding="utf-8")
    if args.check_clock:
        original_clock.check()
        native_clock.check()
        assert original_clock.acts.keys() == native_clock.acts.keys(), "Tally acts differ between routes"


if __name__ == "__main__":
    main()
