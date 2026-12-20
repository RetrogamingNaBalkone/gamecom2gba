"""Measure the supplied Yahweasel Longplays MP4 locally, without playback."""
import argparse
from pathlib import Path
import struct
import subprocess

import imageio_ffmpeg
import numpy as np
from sound_gallery import cartridge, decode

RATE = 16000


def wave_fit(track, pcm, onset):
    """Fit a constant playback rate and lag to a complete wave RAM effect."""
    clip = track[round((onset-.06)*RATE):round((onset+len(pcm)/7000+.06)*RATE)]
    size = 1 << (len(clip)-1).bit_length()
    fft = np.fft.rfft(clip, size)
    power = np.cumsum(np.r_[0, clip*clip])

    def score(rate):
        x = np.interp(np.arange(0, len(pcm), rate/RATE), np.arange(len(pcm)), pcm)
        x -= x.mean()
        dots = np.fft.irfft(fft*np.fft.rfft(x, size).conj())[:len(clip)-len(x)+1]
        norm = np.sqrt((power[len(x):]-power[:-len(x)])*np.dot(x, x)+1)
        return float(np.max(np.abs(dots)/norm)), rate

    _, rough = max(score(rate) for rate in range(7000, 7801, 3))
    return max(score(rough+i/10) for i in range(-30, 31))


def compare_mix(track, image):
    """Align the complete mGBA mix with fixed excerpts, without time stretching."""
    from check_audio import SKIP, batman_tape, render, window

    rom = image.read_bytes()
    # Times refer to continuous decoding from the beginning of the file.
    # Seeking each excerpt separately can shift the AAC timeline by a frame.
    for name, times, frame, seconds, tape in [
        ("opening attack", (26.299125, 33.63756), 377, .125, ["550 input"]),
        ("system key", (40.75831,), 221, .080, SKIP),
        ("melee attack", (191.852, 210.93619, 216.41031), 851, .14, SKIP+batman_tape("fight")),
        ("throw", (167.89119, 175.06787), 811, 156*32/7442, SKIP+batman_tape("throw")),
        ("contact", (148.54788, 195.85), 857, 128*32/7442, SKIP+batman_tape("contact")),
    ]:
        stream = render(rom, tape+["60 input"])
        mix = window(stream, frame-5, frame+55)
        mix = np.interp(np.arange(0, len(mix), 65536/RATE), np.arange(len(mix)), mix)
        mix -= mix.mean()
        size = 1 << (len(mix)-1).bit_length()
        fft = np.fft.rfft(mix, size)
        power = np.cumsum(np.r_[0, mix*mix])
        n = round(seconds*RATE)
        sums = np.cumsum(np.r_[0, mix])
        energy = np.maximum(1, power[n:]-power[:-n]-(sums[n:]-sums[:-n])**2/n)
        for t in times:
            k = round(t*RATE)
            ref = track[k:k+n]
            ref = ref-ref.mean()
            dots = np.fft.irfft(fft*np.fft.rfft(ref, size).conj())[:len(mix)-n+1]
            norm = np.sqrt(energy*np.dot(ref, ref)+1)
            corr = np.abs(dots)/norm
            j = corr.argmax()
            print(name, t, "s, mGBA mix correlation", round(float(corr[j]), 3),
                  "mix and recording RMS", round(float(mix[j:j+n].std())), round(float(ref.std())))
    menu = render(rom, SKIP+["400 input"])
    print("Menu RMS", round(float(window(menu, 256, 635).std())),
          round(float(track[round(41.33*RATE):round(47.68*RATE)].std())))


def measure(path, image):
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", str(path),
           "-t", "218", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"]
    track = np.frombuffer(subprocess.check_output(cmd), "<i2").astype(float)
    if len(track) < 217*RATE:
        raise ValueError("Expected the full recording with the opening text.")
    if image:
        compare_mix(track, image)
    audio = decode(cartridge())
    for second, duration in [(41.9, .15), (42.2, .15), (42.5, .15), (47.9, .4),
                             (55.95, .4), (110.42, .5), (112.52, .5), (115.91, .5),
                             (131.08, .5), (135.78, .5)]:
        k = round(second*RATE)
        x = track[k:k+round(duration*RATE)]
        spectrum = abs(np.fft.rfft(x*np.hanning(len(x)), RATE))
        print(second, "s", 400+np.argmax(spectrum[400:1000]), "Hz")
    for effect, starts in [(8, (167.89, 175.07)), (19, (148.55, 195.85))]:
        ptr, = struct.unpack_from("<I", audio, 4*(effect-1))
        n, = struct.unpack_from("<I", audio, ptr)
        pcm = np.frombuffer(audio, "i1", n, ptr+4).astype(float)
        for start in starts:
            corr, rate = wave_fit(track, pcm, start)
            print(start, "s", effect, rate, "samples/s, correlation", round(corr, 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--image", type=Path, help="compare the mixed output from a calibrated ROM")
    args = parser.parse_args()
    measure(args.recording, args.image)
