"""Exercise the real CLI and verify the entire ROM against a palette-only substitution."""
import argparse
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
GAMES = {
    "batman-robin": ["batman-robin", "batman-robin-arranged"],
    "duke3d": ["duke3d-12-maps", "duke3d-15-maps"],
    "resident-evil-2": ["resident-evil-2"],
    "indy-500": ["indy-500"],
    "sonic-jam": ["sonic-jam"],
    "mortal-kombat-trilogy": ["mortal-kombat-trilogy"],
}
DIAGNOSTIC = "FF0000,00FF00,0000FF,FFFF00"


def hardware(hex_code):
    r, g, b = bytes.fromhex(hex_code)
    return (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)


def block(colors, indy, dark=False):
    values = list(map(hardware, colors.split(",")))
    entries = [values[0] if indy else values[3] if dark else 0, *values, hardware("B3B4AF"), hardware("292A2A"),
               values[1] if indy else 0]
    return struct.pack("<8H16x", *entries)


def bank(palettes, name="original", colors=None):
    rows = list(palettes.values())
    if name not in palettes:
        rows.append(colors)
        index = len(rows)-1
    else:
        index = list(palettes).index(name)
    return (struct.pack("<HH", len(rows), index) +
            b"".join(block(row, False)[2:10] for row in rows)).ljust(92, b"\0")


def presets(exe):
    rows = subprocess.check_output([exe, "--list-palettes"], text=True).splitlines()
    result = {}
    for line in rows:
        name, colors, description = line.split(" ", 2)
        assert description and len(set(map(hardware, colors.split(",")))) == 4
        assert name not in result
        result[name] = colors
    assert set("original gb pocket light grayscale amber sepia blue highcontrast".split()) <= result.keys()
    assert result["olive"] == "B9C48A,84915A,4C5931,192310"
    return result


def test(exe, work, keep, baseline, only=None):
    exe = Path(shutil.copy2(exe, work))
    palettes = presets(exe)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for name, colors in palettes.items():
        row, = [line for line in readme.splitlines() if line.startswith("| `" + name + "` |")]
        assert row.endswith(" | ".join("`" + c + "`" for c in colors.split(",")) + " |")
    assert "--palette" in subprocess.check_output([exe, "--help"], text=True)
    bios = next((ROOT / "originals").glob("*External*.zip"))
    invalid = [[], [""], [" "], ["bogus"], ["--palette"], ["FFFFFF"], ["FFFFFF,000000"],
               ["000000," * 4 + "000000"], ["123,000000,000000,000000"],
               ["12345G,000000,000000,000000"], ["FFFFFF,,555555,000000"],
               ["gb", "--palette", "gb"]]
    for game, titles in GAMES.items():
        if only and game != only:
            continue
        cart = next((ROOT / "originals" / game).glob("*.zip"))
        files = [cart, bios] if game in ("indy-500", "batman-robin") else [cart]
        paths = [work / (title + ".gba") for title in titles]
        indy = game == "indy-500"
        stock = palettes["original"]

        def reject():
            for args in invalid:
                result = subprocess.run([exe, *files, "--palette", *args], capture_output=True)
                assert result.returncode and b"Example:" in result.stderr, args

        reject()
        assert not any(p.exists() for p in paths)
        log = subprocess.check_output([exe, *files], text=True)
        assert "Palette: original " + stock in log
        if indy:
            assert list(work.glob("indy-500*.gba")) == paths
        if game in ("duke3d", "sonic-jam"):
            assert set(work.glob(game+"*.gba")) == set(paths)
        originals = {p: p.read_bytes() for p in paths}
        if baseline and (game != "batman-robin" or (baseline/"batman-robin.gba").is_file()):
            for p, data in originals.items():
                if game == "batman-robin" and (baseline/"batman-robin-calibrated.gba").exists() and not (baseline/"batman-robin-arranged.gba").exists():
                    old_name = "batman-robin.gba" if p.stem.endswith("-arranged") else "batman-robin-calibrated.gba"
                    assert data == (baseline/old_name).read_bytes(), p
                    continue
                if p.stem.endswith(("-calibrated", "-arranged")) and not (baseline / p.name).exists():
                    continue
                if indy and (baseline / "indy-500-calibrated.gba").exists():
                    assert data == (baseline / "indy-500-calibrated.gba").read_bytes()
                    continue
                selected = baseline / (p.stem + "-calibrated.gba")
                if game in ("duke3d", "sonic-jam") and selected.exists():
                    assert selected.read_bytes() == data, p
                    continue
                previous = (baseline / p.name).read_bytes()
                if indy and previous != data:
                    old = block("DFFF8F,8FCF8F,6F8F4F,0F4F2F", True)
                    assert previous.count(old) == 1
                    previous = previous.replace(old, block(stock, True))
                if game == "mortal-kombat-trilogy":
                    # The fixed runtime adds a stationary BG3. All assets must match.
                    start = block(stock, False)
                    assert data[data.index(start):] == previous[previous.index(start):]
                else:
                    assert previous == data, p
        times = [p.stat().st_mtime_ns for p in paths]
        reject()
        assert times == [p.stat().st_mtime_ns for p in paths]
        assert all(p.read_bytes() == data for p, data in originals.items())
        cases = [(key, key.upper(), stock if key == "original" else value)
                 for key, value in palettes.items()]
        cases += [("diagnostic", DIAGNOSTIC, DIAGNOSTIC),
                  (None, " #000000 , 555555, #aaaaaa , #ffffff ", "000000,555555,AAAAAA,FFFFFF"),
                  (None, "123456,123456,123456,123456", "123456,123456,123456,123456")]
        for index, (name, value, colors) in enumerate(cases):
            pos = index % (len(files) + 1)
            log = subprocess.check_output([exe, *files[:pos], "--palette", value, *files[pos:]], text=True)
            assert "Palette: " + (name if name in palettes else "custom") + " " + colors in log
            for path, data in originals.items():
                before = block(stock, indy)
                assert data.count(before) == 1, path
                assert data[192:284] == bank(palettes)
                expected = data.replace(before, block(colors, indy, game == "mortal-kombat-trilogy"))
                assert path.read_bytes() == expected[:192] + bank(palettes, name, colors) + expected[284:], (name, path)
                if keep and name:
                    (keep / name).mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, keep / name)
        if game == "resident-evil-2":
            subprocess.run([exe, cart, bios], check=True)
            font = paths[0].read_bytes()
            subprocess.run([exe, cart, "--palette", "gB", bios], check=True)
            assert font.count(block(stock, False)) == 1
            assert paths[0].read_bytes() == font.replace(block(stock, False), block(palettes["gb"], False)).replace(bank(palettes), bank(palettes, "gb"))
        for path, data in originals.items():
            print(path.name, len(data), hashlib.sha256(data).hexdigest(), len(cases), "passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("--keep", type=Path, help="retain the palette matrix for emulator tests")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--game", choices=GAMES)
    args = parser.parse_args()
    directory = ROOT / "build" / ("palettes-" + uuid4().hex)
    directory.mkdir()
    try:
        test(args.exe, directory, args.keep, args.baseline, args.game)
    finally:
        shutil.rmtree(directory)
