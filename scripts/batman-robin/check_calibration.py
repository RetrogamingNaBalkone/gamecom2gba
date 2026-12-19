"""Compare both US BIOS builds in silent mGBA, including the audible FIFO."""
import argparse
import ctypes
import hashlib
from pathlib import Path
from struct import unpack_from

import numpy as np
from check_audio import SKIP, batman_tape, mgba, render, window


def trace(rom, name, calibrated):
    frames, events = [], []
    waves = set()

    def observe(frame, memory):
        base = memory[0x02000000]
        ptr, effect, length, pos = unpack_from("<4I", ctypes.string_at(base+756, 16))
        events.append((effect, length, pos))
        if effect not in (8, 19):
            return
        waves.add(effect)
        rate = 7442 if calibrated else {8: 7240, 19: 7257}[effect]
        tick = rate*924//256
        elapsed = pos // ctypes.c_uint32.from_address(base+772).value
        cursor = np.arange(elapsed-304, elapsed)*tick
        source = np.frombuffer(rom, "i1", length+1, ptr-0x08000000).astype(int)
        idx = np.minimum(cursor >> 16, length-1)
        expected = source[idx]+(((source[idx+1]-source[idx])*(cursor & 65535)) >> 16)
        expected[cursor >= length << 16] = 0
        bank = ctypes.c_uint32.from_address(base+672).value
        data = np.frombuffer(ctypes.string_at(base+336*bank, 304), "i1")
        assert np.array_equal(data, expected), (name, frame, effect, rate)

    def capture(frame, video):
        frames.append(hashlib.sha256(video[2]).digest())

    mgba.run(rom, SKIP+batman_tape(name), probe=observe, video_probe=capture)
    if name in ("throw", "contact"):
        assert {"throw": 8, "contact": 19}[name] in waves
    return frames, events


def peaks(rom, steps, times):
    audio = render(rom, SKIP+steps)
    result = []
    for frame in times:
        a = window(audio, frame, frame+16)
        spectrum = abs(np.fft.rfft(a*np.hanning(len(a)), 65536))
        result.append(int(spectrum[400:1000].argmax())+400)
    return result


def check(directory):
    pair = [(directory / ("batman-robin"+suffix+".gba")).read_bytes()
            for suffix in ("", "-calibrated")]
    for name in ("options", "equipment", "throw", "contact", "fight", "street-prop"):
        (a, x), (b, y) = [trace(rom, name, bool(i)) for i, rom in enumerate(pair)]
        assert x == y, (name, "logical audio cursor")
        assert a == b, (name, "video", next(i for i, p in enumerate(zip(a, b)) if p[0]!=p[1]))
        print(name, len(a), "identical frames and effect states")
    for steps, times, expected in [
        (["200 input"], [300, 320, 340], [[776, 731, 614], [781, 737, 620]]),
        (batman_tape("options")[:3]+["100 input"], [343], [[514], [696]]),
        (batman_tape("equipment")[:5]+["100 input"], [305, 410, 450],
         [[501, 486, 486], [670, 575, 575]])]:
        measured = [peaks(rom, steps, times) for rom in pair]
        print(times, measured, "Hz")
        assert np.max(np.abs(np.subtract(measured, expected))) <= 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    check(parser.parse_args().directory)
