"""Replay cold boots in silent mGBA libretro. Requires NumPy and test_palettes.py --keep."""
import argparse
import hashlib
from pathlib import Path
import sys
import shutil
import subprocess
from uuid import uuid4
import numpy as np
from test_palettes import ROOT, GAMES, DIAGNOSTIC, hardware, presets, block

SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS / "indy-500"))
import mgba
import test_native as indy


def routes(game):
    if game == "indy-500-compat":
        # LCD off at startup, then a DMA fill at the split logo.
        yield ["5500 input"]
        return

    def tape(name):
        return (SCRIPTS / game / (name + ".txt")).read_text().splitlines()

    if game == "batman-robin":
        yield ["1460 menu", "5 input RIGHT", "10 options", "5 input RIGHT", "10 exit", "5 input LEFT", "10 back"]
        yield ["220 title", "4 input A", "20 menu"]
    elif game == "duke3d":
        yield ["1000 opening"] + [step for key in ["START"] + ["A"] * 5
                                 for step in ("4 input " + key, "4 menu")] + [
            "170 play", "6 input START", "68 pause", "6 input START", "30 resume",
            "110 walk UP", "65 fire B", "85 strafe RIGHT"]
    elif game == "resident-evil-2":
        yield ["2092 intro", "8 input A", "97 menu", "5 input A", "43 street", "95 walk RIGHT",
               "6 input START", "55 inventory", "6 input START", "30 resume", "390 walk RIGHT"]
    elif game == "sonic-jam":
        yield tape("sonic2")
        yield tape("sonic3")
        yield tape("sonic-knuckles-tails") + ["290 entry", "180 run RIGHT", "60 jump RIGHT A"]
    elif game == "mortal-kombat-trilogy":
        yield ["1500 story"]
        fight = tape("gba-first-fight")
        yield fight[:fight.index("160 idle")] + ["160 idle", "1 input START", "40 pause",
                                                "1 input START", "10 resume"] + fight[-5:]
        roster = tape("gba-roster")
        yield roster[:roster.index("10 ermac")+1] + ["1 input A", "30 destiny"]
        yield fight + ["900 moving RIGHT A"]
    elif game == "indy-500":
        yield ["1055 opening"] + indy.OPEN_OPTIONS[3:] + indy.BACK_TO_START + indy.RACE_SETUP + indy.AT_ENTRY + [
            "60 chase A", "60 cockpit A UP", "10 input A", "12 chase A UP", "2 input START",
            "40 pause", "2 input START", "60 resume A", "300 crash A RIGHT"]
        for car in (3, 4):
            yield indy.SKIP_STARTUP + ["2 input A", "4 cars"] + ["2 input LEFT", "4 car"] * (5-car) + [
                "2 input A", "4 gearbox"] + indy.AT_ENTRY + ["160 drive A"]
        yield None  # The existing full-race test drives through the standings.
    else:
        raise ValueError("Missing acceptance route for " + game)


def pixel(code):
    v = hardware(code)
    return (v & 31) << 11 | (v & 992) << 1 | (v >> 10)


def compare(game, title, args, palettes, matrix):
    sources = [(matrix / key, palettes[key]) for key in ("original", "grayscale", "diagnostic")]
    if args.baseline and game == "indy-500":
        sources.append((args.baseline, "DFFF8F,8FCF8F,6F8F4F,0F4F2F"))
    for number, steps in enumerate(routes(game)):
        if steps is None and args.short:
            continue
        reference = []
        for directory, colors in sources:
            image = (directory / (title + ".gba")).read_bytes()
            # mGBA RGB565 with green expanded from five bits. Compare the entire panel
            # and both side strips, including hardware forced blank during boot.
            lut = np.full(65536, 255, dtype=np.uint8)
            lut[list(map(pixel, colors.split(",")))] = range(4)
            lut[pixel("B3B4AF")] = 4
            lut[pixel("292A2A")] = 5

            frames = []

            def check(frame, video):
                raw = np.frombuffer(video[2], "<u2").reshape(160, 240)
                normalized = lut[raw]
                # Forced blank also covers the bezel. Sonic can switch mid-frame.
                blank = np.all(raw == 0xffdf, axis=1)
                normalized[blank] = 6
                lcd = normalized[:, 20:220]
                assert lcd[~blank].max(initial=0) <= 3, (title, directory, frame, np.unique(raw[:, 20:220]))
                # Compare the bezel literally, even if a game color matches a logo.
                normalized[:, :20] = normalized[:, 220:] = 0
                digest = hashlib.sha256(normalized.tobytes() + raw[:, :20].tobytes() +
                                        raw[:, 220:].tobytes()).digest()
                if reference:
                    assert digest == reference[frame-1], (title, directory, number, frame, np.unique(raw))
                frames.append(digest)

            if steps is None:
                indy.test_finish(image, indy.symbols(), None, compare_frame=check)
            else:
                mgba.run(image, steps, video_probe=check)
            assert frames and (not reference or frames == reference)
            reference = frames
            print(title, number, directory.name, len(frames), len(set(frames)), flush=True)

        if args.baseline and game == "mortal-kombat-trilogy":
            # Compare LCD pixels and the number of visible updates through combat.
            captures = []
            for folder in (args.baseline, matrix / "original"):
                hashes = []

                def capture(frame, video):
                    raw = np.frombuffer(video[2], "<u2").reshape(160, 240)
                    hashes.append((hashlib.sha256(raw[:, 20:220].tobytes()).digest(),
                                   hashlib.sha256(video[2]).digest()))

                mgba.run((folder / (title + ".gba")).read_bytes(), steps, video_probe=capture)
                captures.append(hashes)
            before, after = captures
            assert [v[0] for v in before] == [v[0] for v in after]
            changed = [i for i, (a, b) in enumerate(zip(before, after), 1) if a != b]
            assert set(changed) <= {137, 138}, changed
            print("LCD updates", sum(a[0] != b[0] for a, b in zip(after, after[1:])), "bezel fixes", changed)


def check_compatibility(args, palettes):
    # This separate historical build has a reverse LCD lookup after the bezel.
    import struct
    directory = ROOT / "build" / ("compat-" + uuid4().hex)
    directory.mkdir()
    try:
        exe = Path(shutil.copy2(args.compat, directory))
        cart = next((ROOT / "originals/indy-500").glob("*.zip"))
        bios = next((ROOT / "originals").glob("*External*.zip"))
        title = "indy-500-compat"
        path = directory / (title + ".gba")
        subprocess.check_output([exe, cart, bios])
        original = path.read_bytes()

        def table(colors):
            a, b, c, d = map(hardware, colors.split(","))
            return block(colors, False, True)[:16] + struct.pack("<5H6x", d, c, b, b, a)

        old = table(palettes["original"])
        assert original.count(old) == 1
        for name, colors in palettes.items():
            value = colors if name == "diagnostic" else name
            subprocess.check_output([exe, cart, bios, "--palette", value])
            assert path.read_bytes() == original.replace(old, table(colors))
            (directory / name).mkdir()
            path.rename(directory / name / path.name)
        compare(title, title, args, palettes, directory)
    finally:
        shutil.rmtree(directory)


def gallery(matrix, palettes):
    out = ROOT / "docs/images/duke3d"
    out.mkdir(parents=True, exist_ok=True)
    tape = next(routes("duke3d"))
    tape = tape[:tape.index("110 walk UP") + 1]
    reference = None
    for name, colors in palettes.items():
        if name == "diagnostic":
            continue
        image = (matrix / name / "duke3d-12-maps.gba").read_bytes()
        final = []

        def capture(frame, video):
            if frame == 1438:
                final.append(np.frombuffer(video[2], "<u2").reshape(160, 240))

        mgba.run(image, tape, video_probe=capture)
        raw, = final
        shades = list(map(pixel, colors.split(",")))
        assert set(np.unique(raw[:, 20:220])) == set(shades)
        indices = raw.copy()
        for index, value in enumerate(shades):
            indices[raw == value] = index
        if reference is not None:
            assert np.array_equal(indices, reference)
        reference = indices
        rgb = np.stack((raw >> 8 & 248, raw >> 3 & 252, raw << 3 & 248), axis=-1)
        mgba.png(out / ("palette-" + name + ".png"), 240, 160, rgb.astype("uint8").tobytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("matrix", type=Path)
    parser.add_argument("--compat", type=Path, help="also check the Indy compatibility converter")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--gallery", action="store_true", help="also save README screenshots")
    parser.add_argument("--short", action="store_true")
    parser.add_argument("--game", choices=GAMES)
    args = parser.parse_args()
    palettes = dict(presets(args.exe), diagnostic=DIAGNOSTIC)
    if args.compat:
        check_compatibility(args, palettes)
    if args.gallery:
        gallery(args.matrix, palettes)
    for game, titles in GAMES.items():
        if not args.game or game == args.game:
            for title in titles:
                compare(game, title, args, palettes, args.matrix)
