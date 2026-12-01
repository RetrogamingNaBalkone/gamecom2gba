"""Record all twelve acts with sound in mGBA using ordinary controller tapes.

Each of the three campaigns starts cold. No emulator RAM is written.
Temporary video/audio and snapshots are removed on success or failure.
"""
import argparse
import ctypes
from fractions import Fraction
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4
import wave

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sonic_record_mgba", ROOT / "scripts/indy-500/mgba.py")
mgba = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mgba)


class Recording:
    def __init__(self, stage, ffmpeg):
        self.stage, self.ffmpeg = stage, ffmpeg
        self.frames = self.samples = 0
        self.fps = self.rate = self.encoder = self.sound = None
        self.error = None
        self.log = (stage / "encoder.log").open("wb")

    def configure(self, fps, rate):
        if self.fps is not None:
            assert (fps, rate) == (self.fps, self.rate)
            return
        self.fps, self.rate = fps, rate
        self.sound = wave.open(str(self.stage / "audio.wav"), "wb")
        self.sound.setparams((2, 2, round(rate), 0, "NONE", "not compressed"))

    def video(self, width, height, raw, pixel_format):
        if self.error:
            raise self.error
        assert (width, height) == (240, 160)
        if self.encoder is None:
            self.encoder = subprocess.Popen([
                self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
                "-pixel_format", {0: "rgb555le", 1: "bgr0", 2: "rgb565le"}[pixel_format],
                "-video_size", "240x160", "-framerate", str(Fraction(self.fps).limit_denominator(1000000)),
                "-i", "pipe:0", "-an", "-vf", "scale=960:640:flags=neighbor",
                "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
                str(self.stage / "video.mkv")], stdin=subprocess.PIPE, stderr=self.log)
            self.pixel_format = pixel_format
        assert self.pixel_format == pixel_format
        self.encoder.stdin.write(raw)
        self.frames += 1
        if self.frames % 3000 == 0:
            print(f"Recorded {self.frames / self.fps:.1f} seconds ({self.frames} frames)", flush=True)

    def audio(self, ptr, count):
        if self.error:
            return
        try:
            self.sound.writeframesraw(ctypes.string_at(ptr, count * 4))
            self.samples += count
        except Exception as exc:
            self.error = exc

    def close(self):
        try:
            if self.sound:
                self.sound.close()
            if self.encoder:
                try:
                    self.encoder.stdin.close()
                except BrokenPipeError:
                    pass
                if self.encoder.wait() and self.error is None:
                    self.error = RuntimeError((self.stage / "encoder.log").read_text())
        finally:
            self.log.close()


def replay(rom, core, tape, first, recording, shots):
    state = {"base": None, "levels": [], "final_prompt": False}

    def probe(frame, memory):
        if 0x02000000 not in memory:
            return
        if state["base"] is None:
            data = ctypes.string_at(memory[0x02000000], 0x40000)
            at = data.find(b"SONIC-JAM-RAM-1\0")
            if at < 0:
                return
            state["base"] = memory[0x02000000] + at
        data = ctypes.string_at(state["base"], 20 + 0x400)
        updates = int.from_bytes(data[16:20], "little")
        r = data[20:]
        if not updates:
            return
        level = r[0xde]
        if level not in state["levels"]:
            state["levels"].append(level)
            print(f"{tape.stem}: level {level:02x}, frame {frame}", flush=True)
        if level == first + 4 and r[0x2c6] & 0x20 and r[0x2c7] > 0xf0:
            state["final_prompt"] = True

    lines = tape.read_text().splitlines()
    frames = sum(int(w[0]) for line in lines if (w := line.partition("#")[0].split()))
    start = recording.frames
    mgba.run(rom, lines, shots, core_path=core, probe=probe, media=recording)
    assert recording.frames - start == frames, "Video frame loss"
    assert set(range(first, first + 5)) <= set(state["levels"]), state
    assert state["final_prompt"], f"Final result prompt not reached: {state}"
    return {"tape": str(tape.relative_to(ROOT)), "tape_sha256": hashlib.sha256(tape.read_bytes()).hexdigest(),
            "start_frame": start, "frames": frames, "levels": state["levels"], "final_prompt": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "dist/sonic-jam.gba")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/sonic-jam/playthrough.mp4")
    parser.add_argument("--core", type=Path)
    args = parser.parse_args()
    assert not args.output.exists(), f"Output exists: {args.output}"
    core = args.core or os.environ.get("MGBA_LIBRETRO") or next(
        (Path(os.environ["LOCALAPPDATA"]) / "Programs/mGBA").glob("libretro-*/mgba_libretro.dll"))
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    rom = args.rom.read_bytes()
    stage = ROOT / "build/sonic-jam" / ("recording-" + uuid4().hex)
    stage.mkdir(parents=True)
    try:
        recording = Recording(stage, ffmpeg)
        routes = []
        try:
            for name, first, title in (("sonic3", 0, "Sonic 3 - Tails"), ("sonic2", 4, "Sonic 2 - Sonic"),
                                       ("sonic-knuckles", 8, "Sonic & Knuckles - Tails")):
                shots = stage / name
                shots.mkdir()
                route = replay(rom, core, ROOT / f"scripts/sonic-jam/{name}-campaign.txt", first, recording, shots)
                route["title"] = title
                routes.append(route)
        finally:
            recording.close()
        if recording.error:
            raise recording.error
        duration = recording.frames / recording.fps
        assert abs(duration - recording.samples / recording.rate) < 0.1, "Audio/video duration mismatch"
        metadata = [";FFMETADATA1", "title=Sonic Jam - all twelve acts", "comment=mGBA; ordinary controller input; three cold-start campaigns; native speed"]
        for route in routes:
            start = round(route["start_frame"] / recording.fps * 1000)
            end = round((route["start_frame"] + route["frames"]) / recording.fps * 1000)
            metadata.extend(("[CHAPTER]", "TIMEBASE=1/1000", f"START={start}", f"END={end}", f"title={route['title']}"))
        (stage / "chapters.txt").write_text("\n".join(metadata) + "\n", encoding="utf-8")
        result = stage / "playthrough.mp4"
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(stage / "video.mkv"),
                        "-i", str(stage / "audio.wav"), "-i", str(stage / "chapters.txt"), "-map", "0:v:0",
                        "-map", "1:a:0", "-map_metadata", "2", "-map_chapters", "2", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(result)], check=True)
        manifest = {"rom_sha256": hashlib.sha256(rom).hexdigest(), "core": str(core),
                    "core_sha256": hashlib.sha256(Path(core).read_bytes()).hexdigest(),
                    "frames": recording.frames, "fps": recording.fps, "duration_seconds": duration,
                    "audio_samples": recording.samples, "sample_rate": recording.rate,
                    "resolution": [960, 640], "scaling": "nearest neighbor, 4x", "campaigns": routes,
                    "validation": "All twelve acts and three final result prompts reached; no RAM writes; no video frame loss",
                    "video_sha256": hashlib.sha256(result.read_bytes()).hexdigest()}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        result.replace(args.output)
        args.output.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        # Retain only the result and menu images cited by the recording verification.
        for shots in stage.iterdir():
            if shots.is_dir():
                for shot in shots.glob("*.png"):
                    if any(label in shot.name for label in ("final-prompt", "final-return", "game-select")):
                        shutil.copy2(shot, args.output.parent / f"{shots.name}-{shot.name}")
        print(json.dumps(manifest, indent=2), flush=True)
        print(args.output.resolve(), flush=True)
    finally:
        shutil.rmtree(stage)


if __name__ == "__main__":
    main()
