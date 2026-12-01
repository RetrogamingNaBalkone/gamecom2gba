"""Record the ordinary-input GBA campaign, including its checkpoint reload, to MP4.

Requires FFmpeg on PATH or the user-installed imageio-ffmpeg package.
Temporary video and PCM files are removed even when campaign validation fails.
"""
import argparse
from contextlib import contextmanager
import ctypes
from fractions import Fraction
import functools
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4
import wave

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).with_name("reference")))
import test_gameplay as gameplay


def ffmpeg_path():
    executable = shutil.which("ffmpeg")
    if executable:
        return executable
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


@contextmanager
def staging_directory(parent):
    # Normal inherited ACLs are needed by both Python and FFmpeg on Windows.
    stage = parent / ("recording-" + uuid4().hex)
    stage.mkdir()
    try:
        yield stage
    finally:
        shutil.rmtree(stage)


class Recording:
    def __init__(self, stage, ffmpeg):
        self.stage, self.ffmpeg = stage, ffmpeg
        self.frames = self.samples = 0
        self.fps = self.sample_rate = None
        self.encoder = self.sound = None
        self.error = None
        self.log = (stage / "encoder.log").open("wb")

    def configure(self, fps, sample_rate):
        if self.fps is not None:
            assert (fps, sample_rate) == (self.fps, self.sample_rate)
            return
        self.fps, self.sample_rate = fps, sample_rate
        self.sound = wave.open(str(self.stage / "audio.wav"), "wb")
        self.sound.setparams((2, 2, round(sample_rate), 0, "NONE", "not compressed"))

    def video(self, ptr, width, height, pitch, pixel_format):
        if self.error:
            return
        try:
            if self.encoder is None:
                assert (width, height) == (240, 160)
                self.pixel_format = pixel_format
                self.encoder = subprocess.Popen([
                    self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "rawvideo", "-pixel_format", {0: "rgb555le", 1: "bgr0", 2: "rgb565le"}[pixel_format],
                    "-video_size", "240x160", "-framerate", str(Fraction(self.fps).limit_denominator(1000000)),
                    "-i", "pipe:0", "-an", "-vf", "scale=960:640:flags=neighbor",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
                    str(self.stage / "video.mkv")], stdin=subprocess.PIPE, stderr=self.log)
            assert pixel_format == self.pixel_format
            step = 4 if pixel_format == 1 else 2
            raw = b"".join(ctypes.string_at(ptr + y * pitch, width * step) for y in range(height))
            self.encoder.stdin.write(raw)
            self.frames += 1
            if self.frames % 10000 == 0:
                print(f"Recorded {self.frames / self.fps:.1f} seconds ({self.frames} frames)", flush=True)
        except Exception as exc:
            self.error = exc

    def audio(self, ptr, count):
        if not self.error:
            try:
                self.sound.writeframesraw(ctypes.string_at(ptr, count * 4))
                self.samples += count
            except Exception as exc:
                self.error = exc

    def close(self):
        if self.sound is not None:
            self.sound.close()
            self.sound = None
        if self.encoder is not None:
            try:
                self.encoder.stdin.close()
            except BrokenPipeError:
                pass
            status = self.encoder.wait()
            self.encoder = None
            if status and self.error is None:
                self.error = RuntimeError((self.stage / "encoder.log").read_text())
        self.log.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "dist/resident-evil-2.gba")
    parser.add_argument("--core", type=Path)
    parser.add_argument("--tape", type=Path, default=ROOT / "scripts/resident-evil-2/reference/campaign-gba.txt")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/resident-evil-2/playthrough.mp4")
    args = parser.parse_args()
    assert not args.output.exists(), f"Output already exists: {args.output}"
    core = args.core or os.environ.get("MGBA_LIBRETRO") or next(
        (Path(os.environ["LOCALAPPDATA"]) / "Programs/mGBA").glob("libretro-*/mgba_libretro.dll"))
    rom = args.rom.read_bytes()
    ffmpeg = ffmpeg_path()
    parent = ROOT / "build/resident-evil-2"
    parent.mkdir(parents=True, exist_ok=True)
    with staging_directory(parent) as stage:
        recording = Recording(stage, ffmpeg)
        original_render = gameplay.render
        gameplay.render = functools.partial(original_render, media=recording)
        try:
            save, previous = gameplay.first_checkpoint(core, rom, shotgun=True)
            checkpoint_frame = recording.frames
            gameplay.campaign_replay(core, rom, save, previous, args.tape)
        finally:
            gameplay.render = original_render
            recording.close()
        if recording.error:
            raise recording.error
        duration = recording.frames / recording.fps
        audio_duration = recording.samples / recording.sample_rate
        assert abs(duration - audio_duration) < 0.1, (duration, audio_duration)
        metadata = stage / "chapters.txt"
        split = round(checkpoint_frame * 1000 / recording.fps)
        metadata.write_text(
            ";FFMETADATA1\ntitle=Resident Evil 2 - GBA port full playthrough\n"
            "comment=Recorded in mGBA at native speed using ordinary buttons. New Game, typewriter save, cold restart and Load Game, ending.\n"
            f"[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND={split}\ntitle=New Game to police typewriter\n"
            f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={split}\nEND={round(duration * 1000)}\ntitle=Cold restart and Load Game to ending\n",
            encoding="utf-8")
        result = stage / "playthrough.mp4"
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                        "-i", str(stage / "video.mkv"), "-i", str(stage / "audio.wav"),
                        "-i", str(metadata), "-map", "0:v:0", "-map", "1:a:0", "-map_metadata", "2",
                        "-map_chapters", "2", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-movflags", "+faststart", str(result)], check=True)
        manifest = {
            "rom": str(args.rom.resolve()), "rom_sha256": hashlib.sha256(rom).hexdigest(),
            "core": str(core), "campaign_tape_sha256": hashlib.sha256(args.tape.read_bytes()).hexdigest(),
            "frames": recording.frames, "fps": recording.fps, "duration_seconds": duration,
            "audio_samples": recording.samples, "sample_rate": recording.sample_rate,
            "checkpoint_restart_seconds": checkpoint_frame / recording.fps,
            "resolution": [960, 640], "scaling": "nearest neighbor, 4x",
            "route": "New Game; typewriter save; cold restart; Load Game; crocodile; full-health final boss; THE END; title",
            "validation": "Campaign state, ending image and SRAM clear-time assertions passed",
            "video_sha256": hashlib.sha256(result.read_bytes()).hexdigest(),
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        result.replace(args.output)
        args.output.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(manifest, indent=2), flush=True)
        print(args.output.resolve(), flush=True)


if __name__ == "__main__":
    main()
