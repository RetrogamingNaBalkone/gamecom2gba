"""Compare an original 200x160 LCD PNG with the centered LCD in a GBA PNG."""
import argparse
from collections import Counter
from pathlib import Path

from PIL import Image


def shades(image):
    pixels = list(image.convert("RGB").get_flattened_data())
    palette = sorted(Counter(pixels), key=sum, reverse=True)
    if len(palette) != 4:
        raise ValueError(f"Expected four LCD shades, found {len(palette)}")
    indices = {color: index for index, color in enumerate(palette)}
    return [indices[color] for color in pixels]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("native", type=Path)
    args = parser.parse_args()
    original, native = Image.open(args.original), Image.open(args.native)
    if original.size != (200, 160) or native.size != (240, 160):
        raise ValueError(f"Unexpected image sizes: {original.size}, {native.size}")
    before = shades(original)
    after = shades(native.crop((20, 0, 220, 160)))
    differences = [(i % 200, i // 200) for i, (a, b) in enumerate(zip(before, after)) if a != b]
    print(f"LCD shade differences: {len(differences)} / 32000")
    if differences:
        xs, ys = zip(*differences)
        print(f"Bounds: ({min(xs)}, {min(ys)})..({max(xs)}, {max(ys)})")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
