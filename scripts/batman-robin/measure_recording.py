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


def measure(path):
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", str(path),
           "-t", "200", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"]
    track = np.frombuffer(subprocess.check_output(cmd), "<i2").astype(float)
    if len(track) < 198*RATE:
        raise ValueError("Expected the full recording with the opening text.")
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
    measure(parser.parse_args().recording)
