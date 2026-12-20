"""Check converted audio against the cartridge and the original's note log.

No audio or pictures are written. --notes accepts the compact original
20:5AAC/5B3B event log retained under build/sonic-jam. The port comparison
uses ordinary cold boot and read-only audio diagnostics in mGBA.
"""
import argparse
import csv
import ctypes
import hashlib
import importlib.util
from pathlib import Path
import statistics
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis/sonic-jam"))
from cartridge import DEFAULT_CART, read_cartridge
from audio_tables import music_tables


def check_resources(rom, cart):
    tables = rom.find(music_tables(cart))
    assert tables >= 0, "cartridge table section not found"
    base = tables + 0x20000
    # This user-supplied BIOS is a verification oracle, never an output asset.
    with zipfile.ZipFile(ROOT / "originals/[BIOS] Tiger Game.com (USA) (External).zip") as archive:
        bios = next(archive.read(n) for n in archive.namelist() if archive.getinfo(n).file_size == 262144)
    assert hashlib.sha256(bios).hexdigest() == "4cade226b44f09ebf5897b137d5564e5579b4d11b23dcabacd308fb0d18e7077"
    sample_count = 0
    for effect in [*range(10), *range(0x80, 0x8d)]:
        entry = 0x40000 + ((0x527c + effect * 3 if effect < 10 else 0x529a + (effect - 0x80) * 3) & 8191)
        bank, word = cart[entry], int.from_bytes(cart[entry + 1:entry + 3], "big")
        source = (bank << 16) + word if effect < 10 else (bank << 13) + (word & 8191)
        length = int.from_bytes(cart[source:source + 3], "big")
        data = cart[source + 3:source + length]
        if effect < 10:
            level, code, expected = 128, 0x19, bytearray()
            for byte in data:
                for nibble in (byte & 15, byte >> 4):
                    expected.append(level ^ 128)
                    index = (((nibble >> 1) | code) << 1) & 255
                    delta, code = bios[0x56d4 + index:0x56d6 + index]
                    level = max(0, min(255, level + (-delta if nibble & 1 else delta)))
            period = 832
        else:
            expected = bytes(x ^ 128 for x in data)
            period = 510
        offset = struct.unpack_from("<I", rom, base + effect * 4)[0]
        assert offset, f"missing effect {effect:02x}"
        size, clock = struct.unpack_from("<II", rom, base + offset)
        assert (size, clock) == (len(expected), period), f"effect {effect:02x} header differs"
        assert rom[base + offset + 8:base + offset + 8 + size] == expected, f"effect {effect:02x} PCM differs"
        sample_count += size
    for song in range(8):
        primary_time = 0
        for channel in range(2):
            at = 0x40000 + ((0x5f5d + song * 2 + channel * 16) & 8191)
            pc = int.from_bytes(cart[at:at + 2], "big")
            elapsed = 0
            for _ in range(1024):
                at = 0x42000 + (pc & 8191)
                pitch, volume, duration = cart[at:at + 3]
                if pitch == 0:
                    assert channel == 0 or elapsed >= primary_time
                    break
                assert pitch == 128 or 0x10 <= pitch < 0x56
                assert 0 < duration and volume <= 31
                elapsed += duration
                pc += 3
                # The second channel need not have its own end event: its
                # trailing rest lasts until the primary channel restarts both.
                if channel and elapsed >= primary_time:
                    break
            else:
                raise AssertionError(f"invalid song {song + 1}, channel {channel}")
            if not channel:
                primary_time = elapsed
    print(f"23 effects: {sample_count} PCM bytes match; all eight two-channel music streams use supported commands")



def check_port(rom, notes):
    spec = importlib.util.spec_from_file_location("sonic_mgba", ROOT / "scripts/indy-500/mgba.py")
    mgba = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mgba)
    seen, captured, audio_energy = {}, [[], []], []

    def probe(frame, memory):
        if 0x02000000 not in memory:
            return
        if "base" not in seen:
            data = ctypes.string_at(memory[0x02000000], 0x40000)
            offset = data.find(b"SONIC-AUDIO-V1")
            if offset < 0:
                return
            seen["base"] = memory[0x02000000] + offset
        values = struct.unpack("<11I", ctypes.string_at(seen["base"] + 16, 44))
        for ch in range(2):
            if values[2 + ch] != seen.get(ch):
                seen[ch] = values[2 + ch]
                captured[ch].append((frame, values[7 + ch]))
        seen["last"] = values

    def sound(data):
        samples = struct.unpack(f"<{len(data) // 2}h", data)[::2]
        audio_energy.extend(value * value for value in samples)

    mgba.run(rom, ["300 input"], probe=probe, audio_probe=sound)
    assert audio_energy and sum(audio_energy) > 0, "silent output"
    ticks, samples = seen["last"][1], seen["last"][0]
    speed = 24576 / 13981  # Restored Angel Island tempo; PCM/pitch keep their clock.
    assert abs(ticks / (samples / 8192) - 200 * speed) < 1
    if notes:
        original = list(csv.DictReader(notes.open(newline="")))
        # This ordinary reference changes music at the intro/menu boundary,
        # then starts 01 again on level entry. Compare only the first run;
        # concatenating both runs invents a note transition at the boundary.
        first = next(i for i, row in enumerate(original) if row["music"] == "01")
        end = next((i for i in range(first, len(original)) if original[i]["music"] != "01"), len(original))
        original = original[first:end]
        max_error = 0
        for ch in range(2):
            reference = [(int(r["frame"]), int(r["pitch"], 16)) for r in original
                         if int(r["channel"]) == ch and r["music"] == "01"]
            port = captured[ch]
            assert reference and port
            for a, b in zip(reference, port):
                assert a[1] == b[1], f"channel {ch} note differs: {a}/{b}"
                error = abs((a[0] - reference[0][0]) - (b[0] - port[0][0]) * speed)
                max_error = max(error, max_error)
            assert len(port) >= 10
        assert max_error <= 3, f"normalized note timing differs by {max_error} display periods"
        print(f"Cold-boot music: pitches match; tempo-normalized error <= {max_error:.2f} display periods")
    print(f"Sequencer {ticks / (samples / 8192):.3f} Hz; mGBA output RMS {statistics.mean(audio_energy) ** .5:.1f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--notes", type=Path)
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    check_resources(rom, read_cartridge(DEFAULT_CART))
    check_port(rom, args.notes)


if __name__ == "__main__":
    main()
