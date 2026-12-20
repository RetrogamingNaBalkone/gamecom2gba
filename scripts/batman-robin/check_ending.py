"""Exercise the cartridge ending code and compare all LCD frames and the music onset."""
import argparse
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

import numpy as np
from PIL import Image

import replay_cart
from check_audio import MGBA_SAMPLES_PER_FRAME, SKIP, spectrum, window
from check_guards import mgba, pixel, presets
from check_palette_frames import DIAGNOSTIC


def keys(first, second):
    return [f"5 input {first}", "25 input", f"5 input {second}", "25 input"] * 3


def compare(out, rom, colors, sound):
    lut = np.full(65536, 255, dtype=np.uint8)
    lut[list(map(pixel, colors.split(",")))] = [4, 2, 1, 0]
    audio = bytearray()
    count = 0

    def capture(frame, video):
        nonlocal count
        n = frame + 1668
        if not 2149 <= n <= 3968:
            return
        actual = lut[np.frombuffer(video[2], "<u2").reshape(160, 240)[:, 20:220]]
        with Image.open(out / f"{n:06}-ending.png") as original:
            assert np.array_equal(actual, np.asarray(original)), n
        count += 1

    steps = SKIP + keys("R", "B") + ["1820 input"]
    mgba.run(rom.read_bytes(), steps, video_probe=capture, audio_probe=audio.extend)
    assert count == 1820
    print(rom, "110 menu frames, 1677 ending frames and 33 menu frames matched")
    if sound:
        reference = np.fromfile(out / "audio.pcm", "<i2")[::2].astype(float), 738
        samples = np.frombuffer(audio, "<i2")[::2].astype(float)
        candidate = samples, MGBA_SAMPLES_PER_FRAME
        assert window(candidate, 454, 459).std() < 10
        for start, stop, threshold in ((2120, 2240, .75), (2260, 2460, .89)):
            scores = [spectrum(reference, n) @ spectrum(candidate, n-1668)
                      for n in range(start, stop, 20)]
            print(start, "minimum spectral similarity", round(min(scores), 3))
            assert min(scores) > threshold, scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--matrix", type=Path)
    args = parser.parse_args()
    root = replay_cart.ROOT / "build/batman-robin" / uuid4().hex
    try:
        replay_cart.replay(keys("B", "D") + ["1 ending"]*1820, root, audio=True, ram=False)
        colors = presets(args.candidate / "gamecom2gba.exe")
        compare(root, args.candidate / "batman-robin.gba", colors["original"], True)
        if args.matrix:
            for key, palette in (("grayscale", colors["grayscale"]), ("diagnostic", DIAGNOSTIC)):
                compare(root, args.matrix / key / "batman-robin.gba", palette, False)
    finally:
        if root.exists():
            rmtree(root)
