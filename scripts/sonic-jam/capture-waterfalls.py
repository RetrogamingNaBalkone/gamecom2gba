"""Capture the ordinary cartridge waterfall routes and their sixteen phases."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import shutil
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = Path(__file__).with_name("reference") / "waterfalls.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("level", choices=("02", "03"))
    parser.add_argument("--edges-only", action="store_true", help="capture the finite group-boundary checkpoints")
    args = parser.parse_args()
    case = json.loads(MANIFEST.read_text())[args.level]
    samples = case.get("edges", []) if args.edges_only else case["samples"]
    if args.edges_only:
        samples = [sample for sample in samples if ".." in Path(sample["original"]).parts]
    assert samples, "No capture checkpoints"
    periods = max(s["frame"] for s in samples) + 1 if args.edges_only else case["periods"]
    points = {sample["frame"]: Path(sample["original"]).stem.split("-", 1)[1] for sample in samples}
    lines, elapsed = [], 0
    for line in (MANIFEST.parent / case["route"]).read_text().splitlines():
        words = line.partition("#")[0].split()
        if not words:
            continue
        stop = min(elapsed + int(words[0]), periods)
        cuts = sorted({frame for frame in points if elapsed < frame <= stop} | {stop})
        for frame in cuts:
            if frame > elapsed:
                label = points.get(frame, "route-end" if frame == periods else "input")
                lines.append(" ".join([str(frame - elapsed), label, *words[2:]]))
                elapsed = frame
        if elapsed == periods:
            break
    assert elapsed == periods, "Source route ends before its last checkpoint"
    build = ROOT / "build/sonic-jam"
    build.mkdir(parents=True, exist_ok=True)
    # Path.mkdir inherits the workspace ACL on Windows; tempfile's private
    # directory mode can exclude the restricted process creating the tape.
    stage = build / ("waterfall-capture-" + uuid4().hex)
    stage.mkdir()
    try:
        tape = stage / "route.txt"
        tape.write_text("\n".join(lines) + "\n")
        output = build / (case["capture"] + ("-edges" if args.edges_only else ""))
        command = [sys.executable, MANIFEST.parent / "capture.py", tape, output]
        if not args.edges_only:
            command.append("--updates")  # check-waterfalls reads the main route for both sets of frames.
        subprocess.run(command, check=True)
    finally:
        shutil.rmtree(stage)


if __name__ == "__main__":
    main()
