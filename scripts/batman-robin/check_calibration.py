"""Compare both music modes in silent mGBA, including the audible FIFO."""
import argparse
import ctypes
import csv
import hashlib
import shutil
import zipfile
from uuid import uuid4
from functools import lru_cache
from pathlib import Path
from struct import unpack_from

import numpy as np

from sound_gallery import ROOT, cartridge
from check_audio import boot_mix, SKIP, batman_tape, check_loops, check_mix, mgba, render, replay_cart, window


@lru_cache(maxsize=2)
def expected_wave(effect):
    cart = cartridge()
    ptr = 0x47e80+3*(effect-1)
    start = int.from_bytes(cart[ptr:ptr+3], "big")
    count = {2: 54, 8: 156, 19: 128}[effect]
    records = np.frombuffer(cart, "u1", count*34, start).reshape(count, 34).astype(int)
    # Sign-extend both four-bit channels independently, low nibble first.
    pairs = ((records[:, :32, None] >> [0, 4]) & 15).reshape(count, 2, 32)
    pairs[pairs >= 8] -= 16
    wave = (31*pairs[:, 0]+2*pairs[:, 1])/2
    raw = np.column_stack((records[:, 32]-128, wave, records[:, 33]-128))
    return np.rint(raw.ravel()*{2: .58, 8: .56, 19: .73}[effect]).astype(int)


def trace(rom, name, arranged):
    frames, events = [], []
    waves = set()

    def observe(frame, memory):
        base = memory[0x02000000]
        ptr, effect, length, pos = unpack_from("<4I", ctypes.string_at(base+756, 16))
        bank = ctypes.c_uint32.from_address(base+672).value
        events.append((effect, length, pos, ctypes.string_at(base+336*bank, 304)))
        if effect not in (8, 19):
            return
        rate = 7442
        assert length == {8: 156, 19: 128}[effect]*32
        length = length//32*34
        tick = rate*34*924//(32*256)
        elapsed = pos // ctypes.c_uint32.from_address(base+772).value
        cursor = np.arange(elapsed-304, elapsed)*tick
        source = np.frombuffer(rom, "i1", length+1, ptr-0x08000000).astype(int)
        if effect not in waves:
            assert np.array_equal(source[:-1], expected_wave(effect)), effect
            assert source[-1] == 0
        waves.add(effect)
        idx = np.minimum(cursor >> 16, length-1)
        expected = source[idx]+(((source[idx+1]-source[idx])*(cursor & 65535)) >> 16)
        expected[cursor >= length << 16] = 0
        bank = ctypes.c_uint32.from_address(base+672).value
        data = np.frombuffer(ctypes.string_at(base+336*bank, 304), "i1")
        assert np.array_equal(data, expected), (name, frame, effect, rate)

    def capture(frame, video):
        raw = np.frombuffer(video[2], "<u2").reshape(160,240).copy()
        if name == "options":
            raw[49:65,132:196] = 0  # mix name differs
        frames.append(hashlib.sha256(raw.tobytes()).digest())

    if name == "grenade":
        from check_equipment import pair_menu
        tape = pair_menu(False,(2,4))+["5 input R","35 input","5 input R","110 input",
                                        "5 input L","22 input","5 input R","110 input"]
    else:
        tape = batman_tape(name)
    mgba.run(rom, boot_mix(SKIP+tape, arranged), probe=observe, video_probe=capture)
    if name == "grenade":
        assert any(effect == 11 and any(data) for effect, _, _, data in events)
    if name in ("throw", "contact"):
        assert {"throw": 8, "contact": 19}[name] in waves
    return frames, events


def peaks(rom, steps, times, arranged):
    audio = render(rom, boot_mix(SKIP+steps, arranged))
    result = []
    for frame in times:
        a = window(audio, frame, frame+16)
        spectrum = abs(np.fft.rfft(a*np.hanning(len(a)), 65536))
        result.append(int(spectrum[400:1000].argmax())+400)
    return result


def decode_dac(bios, data, index):
    # Independent reference, using the BIOS step bytes at 02:36D4.
    value = 128
    pcm = []
    for byte in data:
        for code in (byte & 15, byte >> 4):
            pcm.append(value-128)
            p = 0x56d4+2*((index | (code >> 1)) & 127)
            delta, index = bios[p:p+2]
            value = max(0, min(255, value+(-delta if code & 1 else delta)))
    return np.array(pcm)


def check_assets(rom, fallback, calibrated=True):
    cart = cartridge()
    with zipfile.ZipFile(next((ROOT/"originals").glob("*External*.zip"))) as archive:
        bios = archive.read(archive.namelist()[0])
    assert hashlib.sha256(bios).hexdigest() == "4cade226b44f09ebf5897b137d5564e5579b4d11b23dcabacd308fb0d18e7077"
    table = np.frombuffer(cart, "u1", 16, 0x41f70)
    wave = ((table[:, None] >> [0, 4]) & 15).astype("i1").ravel()
    if calibrated:
        wave[wave >= 8] -= 16
    else:
        wave -= 8
    assert rom.count(wave.tobytes()) == 1
    base = rom.index(wave.tobytes())-128
    offsets = unpack_from("<32I", rom, base)
    if not calibrated:
        assert offsets[:20] == (0,)*20 and offsets[20] == 192
        return
    assert offsets[0] == 832
    key = np.frombuffer(rom, "i1", 638, base+192).astype(int)
    reference = decode_dac(bios, bios[0x3fdc9:0x3ff08], 0x7f)
    if fallback:
        assert 18 < key.std() < 32 and key.max() <= 50 and key.min() >= -50
        assert not np.array_equal(key, np.rint(reference*.40))
    else:
        assert np.array_equal(key, np.rint(reference*.40))
    for effect in range(1, 21):
        p = base+offsets[effect-1]
        n, = unpack_from("<I", rom, p)
        if effect in (2, 8, 19):
            expected = expected_wave(effect)
            assert n*34 == len(expected)*32
        else:
            ptr = 0x47e80+3*(effect-1)
            start = int.from_bytes(cart[ptr:ptr+3], "big")
            size = int.from_bytes(cart[start:start+3], "big")
            assert n == size*2
            gain = {1: .48, 14: .50, 18: .60}.get(effect, 1)
            raw = decode_dac(bios, cart[start+3:start+size], 0x55)
            expected = np.r_[np.rint(raw*gain), np.zeros(6)]
        assert p+4+len(expected) < base+offsets[effect]
        assert np.array_equal(np.frombuffer(rom, "i1", len(expected), p+4), expected), effect
        assert rom[p+4+len(expected)] == 0
    print("Music table, 17 ADPCM streams and 3 paired waves matched the verified ROMs")
    return key, reference


def check_keys(rom, key, reference, original, arranged=False):
    pos = np.arange(0, 638 << 16, 7930*924//256)
    i = pos >> 16
    samples = np.r_[key, 0]
    rendered = (samples[i]+(((samples[i+1]-samples[i])*(pos & 65535)) >> 16)).astype("i1").tobytes()
    for name, tape, frames, count, interval in [
        ("natural", ["1500 input"], [1414], 1, (2920, 2940)),
        ("skip", SKIP, [221], 2, (1870, 1910)),
        ("again", SKIP+batman_tape("again"), [221, 3276, 3292, 3308], 5, (4930, 5000)),
    ]:
        blocks = {}

        def observe(frame, memory):
            base = memory[0x02000000]
            bank = ctypes.c_uint32.from_address(base+672).value
            blocks[frame] = ctypes.string_at(base+336*bank, 304)

        mgba.run(rom, boot_mix(tape, arranged), probe=observe)
        assert [f for f, data in blocks.items() if data == rendered[:304]] == frames
        assert b"".join(blocks.values()).count(rendered) == count
        if original:
            out = ROOT/"build/batman-robin"/uuid4().hex
            steps = ([" ".join([n, "input", *keys]) for n, _, *keys in
                      map(str.split, batman_tape("again"))] if name == "again" else
                     ["1200 input" if name == "natural" else "20 input"])
            try:
                replay_cart.replay(steps, out, dac=True, opening=name == "natural", watch_frames=interval)
                with (out/"dac.csv").open(newline="") as stream:
                    writes = [int(r["value"], 16)-128 for r in csv.DictReader(stream)
                              if r["pc"] == "3591" and r["address"] == "004e"]
                assert np.array_equal(writes, np.tile(reference, 3 if name == "again" else count))
            finally:
                if out.exists():
                    shutil.rmtree(out)
        print(name, "key sounds", count, "starts", frames)


def check_harmonics(rom):
    audio = render(rom, SKIP+["200 input"])
    for frame, hz in [(300, 781), (320, 737), (340, 620)]:
        a = window(audio, frame, frame+10)
        spec = abs(np.fft.rfft(a*np.hanning(len(a)), 65536))
        ratio = spec[3*hz-12:3*hz+13].max()/spec[hz-12:hz+13].max()
        assert ratio < .06, (frame, hz, ratio)
        print(hz, "Hz, third harmonic", round(float(ratio), 3))


def check(directory, fallback=False, full=False):
    rom = (directory/"batman-robin.gba").read_bytes()
    key, reference = check_assets(rom, fallback)
    check_assets(rom, fallback, False)
    check_keys(rom, key, reference, False, arranged=True)
    check_keys(rom, key, reference, full)
    check_harmonics(rom)
    if full:
        check_mix(rom)
        check_loops(rom, calibrated=True)
    for name in ("options", "equipment", "throw", "contact", "fight", "street-prop", "grenade"):
        (a, x), (b, y) = [trace(rom, name, mode) for mode in (True, False)]
        assert x == y, (name, "logical audio cursor")
        assert a == b, (name, "video", next(i for i, p in enumerate(zip(a, b)) if p[0]!=p[1]))
        print(name, len(a), "matching frames outside mix label and identical FIFO A blocks")
    for steps, times, expected in [
        (["200 input"], [300, 320, 340], [[776, 731, 614], [781, 737, 620]]),
        (batman_tape("options")[:3]+["100 input"], [343], [[695], [695]]),
        (batman_tape("equipment")[:5]+["100 input"], [305, 410, 450],
         [[669, 575, 575], [669, 575, 575]])]:
        measured = [peaks(rom, steps, times, mode) for mode in (True, False)]
        print(times, measured, "Hz")
        assert np.max(np.abs(np.subtract(measured, expected))) <= 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fallback", action="store_true", help="check the cartridge-only key chirp")
    parser.add_argument("--full", action="store_true", help="also replay BIOS events and all scores in Tigerbyte")
    args = parser.parse_args()
    check(args.directory, args.fallback, args.full)
