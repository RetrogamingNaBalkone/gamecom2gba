"""Track the visible Sonic 3 cloud band during the initial run to the right."""
import argparse
from pathlib import Path

from PIL import Image
import trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--keep", type=Path, help="retain the 40 measured frames")
    args = parser.parse_args()
    if args.keep:
        args.keep.mkdir(parents=True, exist_ok=True)
    tape = (trace.ROOT / "scripts/sonic-jam/sonic3.txt").read_text().splitlines()
    previous = None
    motion = []

    def video(frame, shot):
        nonlocal previous
        if not 1131 <= frame <= 1170:
            return
        w, h, raw = shot
        fmt = "BGRX" if len(raw) == w * h * 4 else "BGR;16"
        image = Image.frombytes("RGB", (w, h), raw, "raw", fmt)
        if args.keep:
            image.save(args.keep / f"{frame:06}.png")
        if previous is not None:
            # HUD-free crop in GBA coordinates. Require a unique exact
            # pixel translation, so missing or blank scenery fails too.
            crop = image.crop((115, 5, 205, 40)).tobytes()
            matches = [dx for dx in range(-12, 13)
                       if previous.crop((115 - dx, 5, 205 - dx, 40)).tobytes() == crop]
            assert len(matches) == 1, (frame, matches)
            motion.append(matches[0])
        previous = image

    trace.mgba.run(args.rom.read_bytes(), tape, video_probe=video)
    print(f"{len(motion)} cloud displacements: {motion}")
    assert len(motion) == 39 and sum(motion) < 0, "Cloud band missing or stationary"
    assert min(motion) >= -3 and max(motion) <= 0, "Clouds jumped or reversed"


if __name__ == "__main__":
    main()
