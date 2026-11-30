"""Check a fixed ordinary controller route after several cold-menu waits.

Only the first released-input wait changes. This samples different audio/input
timer phases while preserving the gameplay tape. Work files are temporary;
--report explicitly retains the measured evidence. No emulator RAM is written.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import shutil
import uuid

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("tape", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    lines = args.tape.read_text(encoding="utf-8-sig").splitlines()
    first = next(i for i, line in enumerate(lines)
                 if line.partition("#")[0].split()
                 and line.split()[0].isdigit())
    words = lines[first].partition("#")[0].split()
    assert words[1:] == ["input"], "The tape must begin with released input"
    records = []
    parent = ROOT / "build/sonic-jam"
    parent.mkdir(parents=True, exist_ok=True)
    stage = parent / ("start-phases-" + uuid.uuid4().hex)
    stage.mkdir()
    try:
        for delay in range(6):
            changed = lines.copy()
            changed[first] = f"{int(words[0]) + delay} input"
            tape = stage / "route.txt"
            tape.write_text("\n".join(changed) + "\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/sonic-jam/performance.py"),
                 str(args.rom), str(tape), "--check", "--window", "1590:1740"],
                capture_output=True, text=True)
            data = json.loads(result.stdout)
            records.append({"extra_menu_periods": delay, "passed": result.returncode == 0,
                            "frame_work": data["frame_work"], "video": data["video"],
                            "terrain_failures": data["terrain_failures"],
                            "measurement_window": data["measurement_window"],
                            "stack": data["stack"], "error": result.stderr.strip()})
            print(f"Menu delay {delay}: {data['frame_work']['max_work_cycles']} cycles; "
                  f"{'PASS' if result.returncode == 0 else 'FAIL'}", flush=True)
    finally:
        assert stage.resolve().parent == parent.resolve()
        shutil.rmtree(stage)
    for row in records[1:]:
        for key in ("first_state", "last_state"):
            assert row["measurement_window"][key] == records[0]["measurement_window"][key], \
                "Changing only the cold wait changed the measured gameplay scenario"
    report = {"rom_sha256": data["sha256"], "rom_bytes": data["rom_bytes"],
              "base_tape": str(args.tape), "environment": "mGBA, ordinary controller input",
              "phases": records}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    assert all(row["passed"] for row in records), "A cold-menu phase exceeded its budget"


if __name__ == "__main__":
    main()
