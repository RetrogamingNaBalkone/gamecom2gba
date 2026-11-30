"""Replay an ordinary GBA controller tape and report display-period budgets.

Reads diagnostics only. Saves no screenshots, sound, or working files.
"""
import argparse
import ctypes
import hashlib
import importlib.util
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sonic_mgba", ROOT / "scripts/indy-500/mgba.py")
mgba = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mgba)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("tape", type=Path)
    parser.add_argument("--check", action="store_true", help="fail for allocation/OAM drops or measured frame budget overruns")
    parser.add_argument("--expect-level", type=lambda value: int(value, 16), help="also require the final cartridge level ID (hex)")
    parser.add_argument("--details", action="store_true", help="read current runtime's retained peak phase and upload counters")
    parser.add_argument("--window", help="measure visible changes and logic pace over FIRST:LAST update numbers")
    args = parser.parse_args()
    interval = tuple(map(int, args.window.split(":"))) if args.window else None
    if interval and (len(interval) != 2 or interval[0] > interval[1]):
        parser.error("--window requires FIRST:LAST")
    pointers = {}
    rom = args.rom.read_bytes()
    tape = args.tape.read_bytes()
    result = {"sha256": hashlib.sha256(rom).hexdigest(), "rom_bytes": len(rom),
              "tape_sha256": hashlib.sha256(tape).hexdigest(),
              "peak_parts": [0] * 4, "max_period": 0, "frames": 0}
    stack = {}
    visible = {}

    def probe(frame, memory):
        if 0x02000000 not in memory:
            return
        result["frames"] = frame
        if len(pointers) < 3:
            data = ctypes.string_at(memory[0x02000000], 0x40000)
            for key, magic in (("state", b"SONIC-JAM-RAM-1\0"), ("audio", b"SONIC-AUDIO-V1"),
                               ("video", b"SONIC-VIDEO-V1")):
                at = data.find(magic)
                if at >= 0:
                    pointers[key] = memory[0x02000000] + at
        if "state" in pointers:
            data = ctypes.string_at(pointers["state"], 16 + 4 + 0x400 + 16)
            result["updates"] = int.from_bytes(data[16:20], "little")
            result["level"] = data[20 + 0xde]
            if interval and interval[0] <= result["updates"] <= interval[1]:
                visible["current_frame"] = frame
                r = data[20:20 + 0x400]
                pose = {"update": result["updates"], "level": r[0xde], "action": r[0xdf],
                        "x": int.from_bytes(r[0xf8:0xfa], "big", signed=True) + r[0xe8],
                        "y": int.from_bytes(r[0xfa:0xfc], "big", signed=True) + r[0xe9]}
                visible.setdefault("first_state", pose)
                visible["last_state"] = pose
            values = struct.unpack_from("<4I", data, 16 + 4 + 0x400)
            result["peak_parts"] = [max(a, b) for a, b in zip(result["peak_parts"], values)]
            # drawing_pass occupies the period after player+objects; sprites
            # run every period. Stored values are conservative when a part is
            # retained from the previous update.
            result["max_period"] = max(result["max_period"], max(values[0] + values[1], values[2]) + values[3])
        if "audio" in pointers:
            values = struct.unpack("<13I", ctypes.string_at(pointers["audio"] + 16, 52))
            result["audio"] = dict(zip(("samples", "ticks", "notes0", "notes1", "effects", "last_effect",
                                        "max_cycles", "pitch0", "pitch1", "volume0", "volume1",
                                        "total_cycles", "interrupts"), values))
        if "video" in pointers:
            result["video"] = list(struct.unpack("<4I", ctypes.string_at(pointers["video"] + 16, 16)))
            result["frame_work"] = dict(zip(("max_work_cycles", "max_vblank_cycles", "compactions"),
                struct.unpack("<3I", ctypes.string_at(pointers["video"] + 32 + 1003 * 4, 12))))
            result["terrain_failures"] = int.from_bytes(ctypes.string_at(pointers["video"] + 32 + 1003 * 4 + 16, 4), "little")
            result["peak_context"] = dict(zip(("update", "camera_cycles", "active_cycles", "commit_cycles"),
                struct.unpack("<4I", ctypes.string_at(pointers["video"] + 32 + 1003 * 4 + 28, 16))))
            result["peak_context"]["view_step"] = list(struct.unpack("<2i", ctypes.string_at(pointers["video"] + 4092, 8)))
            if args.details:
                result["peak_context"]["parts"] = dict(zip(("player", "hazards", "drawing", "sprites"),
                    struct.unpack("<4I", ctypes.string_at(pointers["video"] + 8148, 16))))
                result["peak_context"]["commit_parts"] = dict(zip(("objects_ui", "background_tiles", "background_maps"),
                    struct.unpack("<3I", ctypes.string_at(pointers["video"] + 4124, 12))))
            floor = int.from_bytes(ctypes.string_at(pointers["video"] + 4088, 4), "little")
            if 0x03000000 in memory and 0x03004000 <= floor < 0x03007e00:
                stack["data"] = ctypes.string_at(memory[0x03000000] + floor - 0x03000000, 0x03007e00 - floor)
                stack["floor"] = floor

    def video(frame, shot):
        if visible.get("current_frame") != frame:
            return
        width, height, raw = shot
        pixel_bytes = len(raw) // (width * height)
        lcd = b"".join(raw[(y * width + 20) * pixel_bytes:(y * width + 220) * pixel_bytes]
                       for y in range(160))
        digest = hashlib.blake2b(lcd, digest_size=16).digest()
        if "previous" in visible:
            visible["changes"] += digest != visible["previous"]
        else:
            visible["changes"] = 0
            visible["first_frame"] = frame
        visible["previous"] = digest
        visible["last_frame"] = frame

    mgba.run(rom, tape.decode("utf-8-sig").splitlines(), probe=probe,
             video_probe=video if interval else None)
    if interval:
        periods = visible.get("last_frame", 0) - visible.get("first_frame", 0)
        assert periods > 0, "The requested measurement window was not reached"
        seconds = periods * 280896 / 16777216
        result["measurement_window"] = {
            "first_state": visible["first_state"], "last_state": visible["last_state"],
            "display_periods": periods, "visible_changes": visible["changes"],
            "visible_updates_hz": round(visible["changes"] / seconds, 3),
            "logic_updates_hz": round((visible["last_state"]["update"] - visible["first_state"]["update"]) / seconds, 3),
            "environment": "mGBA display periods, not a physical GBA capture"}
    if stack:
        unused = 0
        for (word,) in struct.iter_unpack("<I", stack["data"]):
            if word != 0x5354414b:
                break
            unused += 4
        result["stack"] = {"used_bytes": len(stack["data"]) - unused, "unused_above_code": unused}
    print(json.dumps(result, indent=2))
    if args.expect_level is not None:
        assert result.get("level") == args.expect_level, "Controller route did not reach the required level"
    if args.check:
        assert result.get("video"), "Missing native video diagnostics"
        assert not any(result["video"][:2]), "OBJ allocation failure or dropped OAM pieces"
        assert not result["terrain_failures"], "Visible background tiles exhausted VRAM"
        assert result["frame_work"]["max_work_cycles"] <= 280896, "Active frame work exceeds one display period"
        assert result["frame_work"]["max_vblank_cycles"] <= 83776, "Video commits exceed VBlank"
        assert result.get("stack", {}).get("unused_above_code", 0) >= 512, "Insufficient measured stack margin"


if __name__ == "__main__":
    main()
