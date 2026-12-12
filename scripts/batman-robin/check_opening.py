"""Compare the original-palette preview with Tigerbyte LCD shade hashes."""
import argparse
import hashlib
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_palette_frames import mgba, pixel, presets

# Tigerbyte frame numbers relative to the first complete card, plus menu input.
PHASES = [29, 219, 375, 401, 427, 452, 478, 503, 529, 554, 580, 606, 632, 657, 683, 708, 734, 759, 785, 811, 836, 862, 889, 924, 950, 975, 1001, 1026, 1052, 1078, 1103, 1129, 1155, 1180, 1206, 1231, 1257, 1283, 1308, 1334, 1360, 1385, 1448]
MENU = [1460, 1485, 1510, 1535, 1560]
EXPECTED = "639538fef76d44be0407fdbfe4bdb9d61e97b6de576c89f60e6c4976f538128c"

def check(exe, image):
    lut = np.full(65536, 255, dtype=np.uint8)
    lut[list(map(pixel, presets(exe)["original"].split(",")))] = [4, 2, 1, 0]
    digest = hashlib.sha256()
    observed = []

    def probe(n, video):
        if n in PHASES or n in MENU:
            lcd = np.frombuffer(video[2], "<u2").reshape(160, 240)[:, 20:220]
            digest.update(lut[lcd].tobytes())
            observed.append(n)

    tape = ["1460 start"]
    for direction in ("RIGHT", "RIGHT", "RIGHT", "LEFT"):
        tape += ["5 input " + direction, "20 menu"]
    mgba.run(image.read_bytes(), tape, video_probe=probe)
    assert observed == PHASES + MENU
    assert digest.hexdigest() == EXPECTED, digest.hexdigest()
    print(len(observed), "reference frames passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    check(args.exe, args.image)
