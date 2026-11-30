"""Compare opening/menu LCD pixels with a normal-input Tigerbyte capture.

Run reference/capture.py reference/presentation.txt first. Native snapshots
are temporary by default; --keep retains only those used by the comparison.
No RAM is changed by this test.
"""
import argparse
import ctypes
import importlib.util
import json
from pathlib import Path
import shutil
import struct
from uuid import uuid4

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("mgba", ROOT / "scripts/indy-500/mgba.py")
mgba = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mgba)


def shades(path, crop=False):
    image = Image.open(path).convert("RGB")
    if crop:
        image = image.crop((20, 0, 220, 160))
    return shade_pixels(image)


def shade_pixels(image):
    # Both capture tools use four fixed LCD colours. Compare shade indices,
    # allowing the libretro core's RGB quantization of the GBA palette.
    colours = sorted(set(image.get_flattened_data()), key=lambda p: sum(p), reverse=True)
    if len(colours) > 4:
        raise ValueError(f"Unexpected LCD palette: {len(colours)} colours")
    # Fixed palettes, since a black-only opening pass has fewer than 4 shades.
    palette = ((223, 255, 143), (111, 143, 79), (15, 79, 47), (0, 0, 0))
    mapping = {p: min(range(4), key=lambda i: sum((p[j] - palette[i][j]) ** 2 for j in range(3)))
               for p in colours}
    return bytes(mapping[p] for p in image.get_flattened_data())


def first_boot_frame(rom, reference):
    expected = shades(next(reference.glob("*-boot.png")))
    found = []

    def video(frame, shot):
        width, height, raw = shot
        if len(raw) == width * height * 4:
            native = Image.frombytes("RGB", (width, height), raw, "raw", "BGRX")
        else:
            rgb = b"".join(bytes(((v >> 11 & 31) << 3, (v >> 5 & 63) << 2, (v & 31) << 3))
                           for (v,) in struct.iter_unpack("<H", raw))
            native = Image.frombytes("RGB", (width, height), rgb)
        try:
            actual = shade_pixels(native.crop((20, 0, 220, 160)))
        except ValueError:
            return
        if actual == expected:
            found.append(frame)

    def tape():
        for _ in range(180):
            if found:
                return
            yield "1 input"

    mgba.run(rom, tape(), video_probe=video)
    assert found, "The cold boot picture was not displayed"
    return found[0]


def check(rom, reference, output):
    # Count presentation periods from the first visible boot picture;
    # clearing a larger native BSS changes startup latency, not animation.
    first = first_boot_frame(rom.read_bytes(), reference)
    print(f"First visible boot picture: display period {first}")
    tape = [f"{first + 300} boot", "7 intro-00"]
    tape += [f"12 intro-{i:02}" for i in range(1, 19)]
    # At the nineteenth pass the cartridge dispatches to the menu. The
    # remaining two checkpoints are intentionally not compared by phase.
    tape += ["64 title", "8 input A", "90 game-00", "8 input DOWN", "80 game-01",
             "8 input DOWN", "80 game-02", "8 input UP", "80 game-01-up",
             "8 input A", "90 sonic", "8 input RIGHT", "80 knuckles",
             "8 input RIGHT", "80 tails", "8 input A", "286 input"]
    state = {}

    def probe(frame, memory):
        pointer = memory.get(0x02000000)
        if not pointer:
            return
        if "base" not in state:
            at = ctypes.string_at(pointer, 0x40000).find(b"SONIC-JAM-RAM-1\0")
            if at < 0:
                return
            state["base"] = pointer + at + 20
        state["ram"] = ctypes.string_at(state["base"], 0x400)

    mgba.run(rom.read_bytes(), tape, output, probe=probe)
    labels = ["boot"] + [f"intro-{i:02}" for i in range(19)]
    labels += ["game-00", "game-01", "game-02", "game-01-up", "sonic", "knuckles", "tails"]
    failures = []
    for label in labels:
        original = next(reference.glob(f"*-{label}.png"))
        native = next(output.glob(f"*-{label}.png"))
        a, b = shades(original), shades(native, True)
        differences = sum(x != y for x, y in zip(a, b))
        print(f"{label}: {differences} differing LCD pixels")
        if differences:
            failures.append(label)
    ram = state.get("ram", b"")
    if not ram or ram[0xde] != 8 or ram[0xe0] != 2:
        failures.append("selected Sonic & Knuckles / Tails entry")
    else:
        print("selected Sonic & Knuckles / Tails: level 08, character 02")
    for button in ("A", "B", "START"):
        label = f"skip-{button}"
        # Holding the skip button must leave the menu title waiting for a
        # fresh press, rather than also confirming the next menu.
        mgba.run(rom.read_bytes(), ["340 input", f"120 input {button}", "30 input",
                 f"8 input {button}", f"90 {label}"], output)
        native = next(output.glob(f"*-{label}.png"))
        original = next(reference.glob("*-game-00.png"))
        differences = sum(a != b for a, b in zip(shades(original), shades(native, True)))
        print(f"{label}: {differences} differing LCD pixels")
        if differences:
            failures.append(label)
    if failures:
        raise SystemExit("Presentation differs: " + ", ".join(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--reference", type=Path, default=ROOT / "build/sonic-jam/reference-presentation")
    parser.add_argument("--return-reference", type=Path, help="ordinary GAME OVER return capture")
    parser.add_argument("--title-reference", type=Path, default=ROOT / "build/sonic-jam/reference-title-cycle",
                        help="ordinary reference/title-cycle.txt capture for all three title pictures")
    parser.add_argument("--keep", type=Path, help="retain snapshots under build/sonic-jam")
    args = parser.parse_args()
    parent = ROOT / "build/sonic-jam"
    if args.keep:
        output = args.keep.resolve()
        if not output.is_relative_to(parent) or output == parent or output.exists():
            parser.error("--keep must be a new directory under build/sonic-jam")
        output.mkdir(parents=True)
        check(args.rom, args.reference, output)
        if args.return_reference:
            check_return(args.rom, args.return_reference, output, args.title_reference)
    else:
        stage = parent / ("presentation-" + uuid4().hex)
        stage.mkdir()
        try:
            check(args.rom, args.reference, stage)
            if args.return_reference:
                check_return(args.rom, args.return_reference, stage, args.title_reference)
        finally:
            shutil.rmtree(stage)


def check_return(rom, reference, output, title_reference):
    titles = [shades(path) for path in title_reference.glob("*-title-*.png")]
    assert len(set(titles)) == 3, "Run reference/capture.py reference/title-cycle.txt first"
    grid = shades(next(reference.glob("*-returned-game-select.png")))
    character = shades(next(reference.glob("*-returned-character-select.png")))
    state = {}

    def reset(press_at=None):
        state.clear()
        state.update(base=None, game_over=False, audio=None, holding=False,
                     press_at=press_at)

    def probe(frame, memory):
        if 0x02000000 not in memory:
            return
        if state["base"] is None:
            data = ctypes.string_at(memory[0x02000000], 0x40000)
            at = data.find(b"SONIC-JAM-RAM-1\0")
            if at < 0:
                return
            state["base"] = memory[0x02000000] + at + 20
            audio_at = data.find(b"SONIC-AUDIO-V1")
            if audio_at >= 0:
                state["audio"] = memory[0x02000000] + audio_at
        r = ctypes.string_at(state["base"], 0x400)
        state["game_over"] |= r[0x210] == 0 and bool(r[0x2c6] & 0x80)
        if r[0xdf] == 0x0d and r[0x210] == 0:
            state["holding"] = True
        if state["audio"] is not None:
            effects = int.from_bytes(ctypes.string_at(state["audio"] + 32, 4), "little")
            state["effects"] = effects
            state["last_effect"] = int.from_bytes(ctypes.string_at(state["audio"] + 36, 4), "little")
            if frame == state["press_at"]:
                state["before_return"] = effects

    def pixels(label):
        return shades(next(output.glob(f"*-{label}.png")), True)

    def check_pixels(label, expected):
        different = sum(a != b for a, b in zip(pixels(label), expected))
        print(f"{label}: {different} differing LCD pixels")
        assert not different, f"Menu return differs: {label}"

    prefix = ["580 input", "8 input A", "90 input", "8 input LEFT", "70 input",
              "8 input A", "120 input", "8 input A"]
    found, phases = {}, []
    # Native timing legitimately changes the BIOS scanner phase. Search a
    # bounded family of ordinary input delays, requiring BOTH original
    # destinations and exact effect06 dispatch rather than assuming one.
    for delay in range(12):
        label = f"return-phase-{delay}"
        approach = prefix + [f"{6000 + delay} input RIGHT"]
        start = sum(int(line.split()[0]) for line in approach)
        reset(start)
        mgba.run(rom.read_bytes(), approach + ["8 input A", f"90 {label}"], output, probe=probe)
        assert state["game_over"], "The ordinary return route did not reach GAME OVER"
        actual = pixels(label)
        destination = "game-select" if actual == grid else "title" if actual in titles else None
        assert destination, f"Blank or incorrect return picture at delay {delay}"
        count = state["effects"] - state["before_return"]
        crossed = destination == "game-select"
        assert count == int(crossed) and (not crossed or state["last_effect"] == 6), \
            f"Effect06 must occur exactly when A crosses the title: delay {delay}"
        phases.append({"extra_return_periods": delay, "destination": destination,
                       "pixel_differences": 0, "confirmation_effects": count,
                       "ordinary_tape": approach + ["8 input A", f"90 {label}"]})
        found.setdefault(destination, delay)
        next(output.glob(f"*-{label}.png")).unlink()
        print(f"Return delay {delay}: {destination}, {count} confirmation effects, 0 pixel differences")
        if len(found) == 2:
            break
    assert len(found) == 2, "Both scanner-phase return outcomes must be reachable within delays 0-11"
    (output / "return-input.json").write_text(
        json.dumps({"chosen_delays": found, "phases": phases}, indent=2) + "\n",
        encoding="utf-8")

    grid_tape = prefix + [f"{6000 + found['game-select']} input RIGHT", "8 input A",
                         "90 returned-game-select", "8 input A", "90 returned-character-select"]
    reset()
    mgba.run(rom.read_bytes(), grid_tape, output, probe=probe)
    check_pixels("returned-game-select", grid)
    check_pixels("returned-character-select", character)

    title_tape = prefix + [f"{6000 + found['title']} input RIGHT", "8 input A",
                          "180 returned-title", "8 input A", "90 title-fresh-game-select"]
    start = sum(int(line.split()[0]) for line in title_tape[:-3])
    visible = []

    def title_video(frame, shot):
        if not start < frame <= start + 180:
            return
        width, height, raw = shot
        if len(raw) == width * height * 4:
            image = Image.frombytes("RGB", (width, height), raw, "raw", "BGRX")
        else:
            rgb = b"".join(bytes(((v >> 11 & 31) << 3, (v >> 5 & 63) << 2, (v & 31) << 3))
                           for (v,) in struct.iter_unpack("<H", raw))
            image = Image.frombytes("RGB", (width, height), rgb)
        actual = shade_pixels(image.crop((20, 0, 220, 160)))
        assert actual in titles, f"Warm title has blank or incorrect pixels at period {frame}"
        visible.append(actual)

    mgba.run(rom.read_bytes(), title_tape, output, video_probe=title_video)
    assert len(visible) == 180 and len(set(visible)) == 3
    assert pixels("returned-title") in titles
    print("returned-title: 0 differing LCD pixels; 180 consecutive periods match all three title pictures")
    check_pixels("title-fresh-game-select", grid)

    # Raw polling stops inside the blocking death animation. A pressed
    # during it is fresh when polling resumes, even if it remains held.
    reset()

    def held_tape():
        yield from prefix
        for _ in range(6000):
            yield "1 input " + ("A" if state["holding"] else "RIGHT")
        yield "90 held-return"

    mgba.run(rom.read_bytes(), held_tape(), output, probe=probe)
    assert state["holding"], "The held-confirmation route did not reach the final death"
    actual = pixels("held-return")
    assert actual in titles or actual == grid, "New confirmation during death must reach a valid menu"
    print("held-during-death menu: 0 differing LCD pixels")

    # Hold A during the last life's ordinary play, BEFORE its fatal
    # collision: this previously polled edge must not confirm defeat.
    reset()

    def before_probe(frame, memory):
        probe(frame, memory)
        if state["base"] is not None:
            r = ctypes.string_at(state["base"], 0x400)
            if r[0x210] == 1 and r[0xdf] != 0x0d and not (r[0x2c6] & 0x80):
                state["holding"] = True

    def before_tape():
        yield from prefix
        for _ in range(7000):
            yield "1 input RIGHT" + (" A" if state["holding"] else "")
        yield "91 held-before-fatal"

    mgba.run(rom.read_bytes(), before_tape(), output, probe=before_probe)
    assert state["holding"] and state["game_over"]
    original = shades(next(reference.glob("*-defeat.png")))
    actual = pixels("held-before-fatal")
    # Jump input changes the route and score. Keep the original defeat art
    # comparison exact outside its separately verified six score digits.
    differences = sum(a != b for i, (a, b) in enumerate(zip(original, actual))
                      if not (32 <= i % 200 < 168 and 48 <= i // 200 < 64))
    print(f"held-before-fatal GAME OVER: {differences} differing pixels outside score digits")
    assert not differences, "A held before the fatal collision must not confirm GAME OVER"


if __name__ == "__main__":
    main()
