"""Check keypad uppercuts against the staged cartridge and a live Novice fight."""
import csv
from pathlib import Path
import sys

from audit_timing import gba_trace
from summarize_timing import NAMES, measure
from test_attack_clock import BASELINE
from test_combat import native


def startup(rom):
    with BASELINE.open() as fp:
        expected = {NAMES.index(row["fighter"]): int(row["cart_hit"])
                    for row in csv.DictReader(fp)
                    if row["trial"] == "staged" and row["cart_action"] == "18" and row["gap"] == "20"}
    assert set(expected) == set(range(13)) - {9, 10}
    for fighter, ticks in expected.items():
        for lead in (0, 8):
            motion = ([(lead, "DOWN")] if lead else []) + [(5, "DOWN A"), (90, "C")]
            trace = gba_trace(rom, fighter, motion, 75, 20)
            duration, marker, hit, guard, start = measure({"gba": trace, "move": 18}, "gba")
            assert start == lead and hit == ticks and marker == hit-1, (fighter, lead, marker, hit)
            assert trace[start+hit][4] == 67 and guard == duration+1, (fighter, guard, duration)
        print(NAMES[fighter], ticks)


def jade(rom):
    # The 11-refresh ladder confirmation selects Sektor on a cold boot.
    for key in ("DOWN", "DOWN A"):
        motion = [(44, "RIGHT"), (6, "DOWN"), (5, key), (20, "DOWN")]
        trace = native(rom, 5, motion, intro=169, destiny=11)
        assert trace[0].opponent == 7 and trace[47].victim_move == 20
        assert trace[51].hp == trace[51].victim_hp == 75
        if key == "DOWN A":
            assert trace[50].move == 18
            assert trace[52].victim_move == 38 and trace[52].victim_hp == 67
            assert all(s.hp == 75 for s in trace)
        else:
            assert trace[55].hp == 75 and trace[56].hp == 72
    print("Jade interrupts Sektor at +2. Crouch alone takes damage at +6.")


if __name__ == "__main__":
    rom = Path(sys.argv[1]).read_bytes()
    startup(rom)
    jade(rom)
