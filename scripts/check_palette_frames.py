"""Replay cold boots in silent mGBA libretro. Omit the matrix path to generate and discard test ROMs."""
import argparse
import hashlib
from pathlib import Path
import sys
import shutil
import subprocess
from uuid import uuid4
import numpy as np
from test_palettes import ROOT, GAMES, DIAGNOSTIC, hardware, presets, block, bank

SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS / "indy-500"))
import mgba
import test_native as indy


def batman_tape(name):
    # Keep tapes in cartridge notation so Tigerbyte replays the same actions.
    buttons = {"A": "L", "B": "R", "C": "A", "D": "B", "PAUSE": "START"}
    steps = []
    gameplay = False
    for line in (SCRIPTS / "batman-robin" / (name + ".txt")).read_text().splitlines():
        ticks, label, *keys = line.split()
        if label in ("init", "loading", "street"):
            gameplay = True
        if label == "over":
            gameplay = False
        if gameplay:
            keys = [buttons.get(k, k) for k in keys]
        # Cross the extra Music row within the original settling interval.
        if name == "options" and label == "bgm":
            steps.extend(["5 input", "5 input DOWN"])
            ticks = str(int(ticks)-10)
        steps.append(" ".join([ticks, label, *keys]))
    return steps


def routes(game):
    if game == "indy-500-compat":
        # LCD off at startup, then a DMA fill at the split logo.
        yield ["5500 input"]
        return

    def tape(name):
        return (SCRIPTS / game / (name + ".txt")).read_text().splitlines()

    if game == "batman-robin":
        yield ["1460 menu", "5 input RIGHT", "10 options", "5 input RIGHT", "10 exit", "5 input LEFT", "10 back"]
        for path in ("options", "heroes", "equipment", "robin",
                     "lettering", "street", "contact", "avoid", "robin-street",
                     "jump", "punch", "duck", "throw", "pause", "cycle",
                     "run-jump", "combo", "jump-strike", "low-strike", "fight", "stagger",
                     "heavy", "heavy-throw", "patrol-contact", "patrol-throw",
                     "ranged", "lob-avoid", "wall", "hook-land", "edge", "upper-jump",
                     "upper-contact", "upper-avoid", "fourth-lift", "balcony-fight", "balcony-throw",
                     "platform-drop", "balcony-drop", "street-pickup", "double-jump", "roof-get", "life",
                     "game-over", "again", "street-prop", "rear-twice", "rear-evade"):
            yield ["218 title", "1 input A", "1 signal", "5 input A", "75 menu"] + batman_tape(path)
    elif game == "duke3d":
        yield ["1000 opening"] + [step for key in ["START"] + ["A"] * 5
                                 for step in ("4 input " + key, "4 menu")] + [
            "170 play", "6 input START", "68 pause", "6 input START", "30 resume",
            "110 walk UP", "65 fire B", "85 strafe RIGHT"]
        yield ["1000 opening"] + [step for key in ["START"] + ["A"] * 5
                                 for step in ("4 input " + key, "4 menu")] + [
            "60 card", "2 input START", "1258 damage"]
        # Match the first street kill in test_preview.check_enemy_death.
        yield ["1000 opening"] + [step for key in ["START"] + ["A"] * 5
                                 for step in ("4 input " + key, "4 menu")] + [
            "60 card", "2 input START", "23 idle", "12 walk UP", "7 idle", "156 fire B"]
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


def check_batman_bezel(frame, raw):
    # RGB565 from the shared Bezel.Draw masks, B3B4AF case and 292A2A ink.
    # Only the first two cold boot refreshes precede video initialization.
    if frame <= 2 and np.all(raw == 0xffdf):
        return
    for side, strip, expected in (
        ("game.com", raw[:, :20], "a1b953bf37f6cf47a8549925640d529ed841832fb7ed5e840cdf170f1badbca4"),
        ("tiger", raw[:, 220:], "81a16b688b369418929ee0ee5172f6493450c0d191b4f7d4fbda2fd9dfa9c3e8"),
    ):
        assert hashlib.sha256(strip.tobytes()).hexdigest() == expected, (
            "bezel", side, frame, np.unique(strip))


def compare(game, title, args, palettes, matrix):
    sources = [(matrix / key, palettes[key]) for key in ("original", "olive", "grayscale", "diagnostic")]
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
                if game == "batman-robin":
                    check_batman_bezel(frame, raw)
                normalized = lut[raw]
                # Forced blank also covers the bezel. Sonic can switch mid-frame.
                blank = np.all(raw == 0xffdf, axis=1)
                normalized[blank] = 6
                lcd = normalized[:, 20:220]
                if game == "duke3d" and number == 1:
                    elapsed = frame - 1049
                    if 450 <= elapsed <= 500 or 1268 <= elapsed <= 1295:
                        expected = 1 if 463 <= elapsed < 488 else 3
                        assert lcd.max() == expected and lcd[136:].max() == expected, (
                            title, directory, elapsed, lcd.max(), lcd[136:].max())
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

        builtins = presets(exe)
        old = table(palettes["original"])
        assert original.count(old) == 1
        for name, colors in palettes.items():
            value = colors if name == "diagnostic" else name
            subprocess.check_output([exe, cart, bios, "--palette", value])
            assert path.read_bytes() == original.replace(old, table(colors)).replace(
                bank(builtins), bank(builtins, name, colors))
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
        image = (matrix / name / "duke3d.gba").read_bytes()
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
    parser.add_argument("matrix", type=Path, nargs="?", help="reuse a matrix from test_palettes.py --keep")
    parser.add_argument("--compat", type=Path, help="also check the Indy compatibility converter")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--gallery", action="store_true", help="also save README screenshots")
    parser.add_argument("--short", action="store_true")
    parser.add_argument("--game", choices=GAMES)
    args = parser.parse_args()
    palettes = dict(presets(args.exe), diagnostic=DIAGNOSTIC)
    if args.compat:
        check_compatibility(args, palettes)
    temporary = args.matrix is None
    if temporary:
        args.matrix = ROOT / "build" / ("frames-" + uuid4().hex)
        args.matrix.mkdir(parents=True)
    try:
        if temporary:
            command = [sys.executable, SCRIPTS / "test_palettes.py", args.exe, "--keep", args.matrix]
            if args.game and not args.gallery:
                command.extend(["--game", args.game])
            subprocess.run(command, check=True)
        if args.gallery:
            gallery(args.matrix, palettes)
        for game, titles in GAMES.items():
            if not args.game or game == args.game:
                for title in titles:
                    compare(game, title, args, palettes, args.matrix)
    finally:
        if temporary:
            shutil.rmtree(args.matrix)
