"""Compare sixteen waterfall phases using each renderer's actual camera.

The cartridge routes are ordinary fixed inputs. This renderer diagnostic feeds
their recorded input and clock to GBA; it changes no camera or animation RAM.
World-coordinate crops account for the port's intermediate scroll positions.
"""
import argparse
import ctypes
import hashlib
import importlib.util
import json
from pathlib import Path
import struct

from PIL import Image
import trace

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = Path(__file__).with_name("reference") / "waterfalls.json"
spec = importlib.util.spec_from_file_location("scenery", Path(__file__).with_name("check-scenery.py"))
scenery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scenery)


def check(rom_path, level, keep):
    case = json.loads(MANIFEST.read_text())[level]
    assert len(case["samples"]) == 16 and {s["phase"] for s in case["samples"]} == set(range(16))
    capture = ROOT / "build/sonic-jam" / case["capture"]
    samples = case["samples"] + case.get("edges", [])
    for sample in samples:
        if not (capture / sample["original"]).is_file():
            raise FileNotFoundError(capture / sample["original"])
    reference = {n: r for _, n, r in trace.snapshots(capture)}
    feed = trace.inputs(capture)
    wanted = {sample["update"]: sample for sample in samples}
    state = {"base": None, "commit": None, "last": -1, "samples": {}}

    def probe(frame, memory):
        if 0x02000000 not in memory:
            return
        base = memory[0x02000000]
        if state["base"] is None:
            offset = ctypes.string_at(base, 0x40000).find(b"SONIC-JAM-RAM-1\0")
            if offset < 0:
                return
            state["base"] = base + offset
        if state["commit"] is None:
            offset = ctypes.string_at(base, 0x40000).find(b"SONIC-COMMIT-V1\0")
            if offset < 0:
                raise RuntimeError("ROM lacks committed-camera diagnostics; rebuild the current runtime")
            state["commit"] = base + offset + 16
        update = int.from_bytes(ctypes.string_at(state["base"] + 16, 4), "little")
        state["new"] = update != state["last"]
        state["update"] = update
        committed = struct.unpack("<iiII", ctypes.string_at(state["commit"], 16))
        state["camera"] = list(committed[:3])
        state["committed_update"] = committed[3]
        if state["new"]:
            state["last"] = update
            word = 0x100 | feed.get(update + 1, 0)
            ctypes.memmove(state["base"] + trace.FEED, word.to_bytes(4, "little"), 4)

    def video(frame, shot):
        update = state.get("committed_update")
        if update not in wanted or update in state["samples"]:
            return
        width, height, raw = shot
        if len(raw) == width * height * 4:
            native = Image.frombytes("RGB", (width, height), raw, "raw", "BGRX")
        else:
            rgb = b"".join(bytes(((value >> 11 & 31) << 3, (value >> 5 & 63) << 2, (value & 31) << 3))
                           for (value,) in struct.iter_unpack("<H", raw))
            native = Image.frombytes("RGB", (width, height), rgb)
        state["samples"][update] = (native, frame, state["camera"][:])

    menus = (Path(__file__).parent / case["menu"]).read_text().splitlines()
    menus = menus[:trace.gameplay_line(menus)]

    def tape():
        yield from menus
        for _ in range(max(wanted) * 10):
            if len(state["samples"]) == len(wanted):
                return
            yield "1 input"
        raise AssertionError("Native route did not reach every waterfall sample")

    trace.mgba.run(rom_path.read_bytes(), tape(), probe=probe, video_probe=video)
    results = []
    for sample in samples:
        update = sample["update"]
        native, frame, camera = state["samples"][update]
        original = Image.open(capture / sample["original"]).convert("RGB")
        assert original.size == (200, 160) and native.size == (240, 160)
        before, after = scenery.shades(original), scenery.shades(native.crop((20, 0, 220, 160)))
        ram = reference[update]
        assert ram[0x258] // 4 == sample["phase"], "Cartridge phase no longer matches the checkpoint"
        source_camera = [int.from_bytes(ram[0xf8:0xfa], "big", signed=True),
                         int.from_bytes(ram[0xfa:0xfc], "big", signed=True)]
        dx, dy = source_camera[0] - camera[0], source_camera[1] - camera[1]
        left, top, right, bottom = sample.get("region", case["region"])
        assert 0 <= left + dx < right + dx <= 200 and 0 <= top + dy < bottom + dy <= 160
        differences = [(x, y) for y in range(top, bottom) for x in range(left, right)
                       if before[y * 200 + x] != after[(y + dy) * 200 + x + dx]]
        results.append({"update": update, "original": sample["original"], "region": [left, top, right, bottom],
                        "original_frame": sample["frame"], "native_frame": frame,
                        "reference_camera": source_camera, "native_camera": camera[:2],
                        "reference_phase": ram[0x258] // 4, "native_phase": camera[2],
                        "pixel_differences": len(differences), "first_differences": differences[:8]})
        if keep:
            keep.mkdir(parents=True, exist_ok=True)
            native.save(keep / f"waterfall{level}-update{update}.png")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("level", choices=("02", "03"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--keep", type=Path)
    args = parser.parse_args()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    results = check(args.rom, args.level, args.keep)
    region = json.loads(MANIFEST.read_text())[args.level]["region"]
    report = {"sha256": hashlib.sha256(args.rom.read_bytes()).hexdigest(), "level": args.level,
              "region": region, "results": results}
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return int(any(r["pixel_differences"] or r["reference_phase"] != r["native_phase"] for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
