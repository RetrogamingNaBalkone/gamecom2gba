"""Replay an input tape on the original Indy 500 cartridge in Tigerbyte.

Each tape line: DURATION LABEL [inputs...]. Inputs are game.com keys (UP DOWN LEFT RIGHT
MENU PAUSE SOUND A B C D) or a touch cell @column,row on the 13x10 BIOS grid.
A line labelled `input` advances without a snapshot. Every other label writes
FRAME-LABEL.png. Pass --ram to also save FRAME-LABEL.ram (RAM 0000-0FFF followed by E000-FFFF).
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
from uuid import uuid4
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SIZE = 0x100000
SHA256 = "58cc3a3a4c33fec49bb9260ae83650a6d22b1004b4767a61307d197f6e423d5a"
KEYS = {"UP": (0, 1), "DOWN": (0, 2), "LEFT": (0, 4), "RIGHT": (0, 8),
        "MENU": (0, 16), "PAUSE": (0, 32), "SOUND": (0, 64), "A": (0, 128),
        "B": (1, 1), "C": (1, 2), "D": (2, 2)}
SNAPSHOT = 32000 + 4096 + 8192


def decode_tape(lines):
    rows, snapshots, frame = [], [], 0
    for line in lines:
        words = line.partition("#")[0].split()
        if not words:
            continue
        duration, label, *inputs = words
        ports, column, row = [255, 255, 255], -1, 0
        for key in inputs:
            if key.startswith("@"):
                column, row = map(int, key[1:].split(","))
                if not (0 <= column < 13 and 0 <= row < 10):
                    raise ValueError(key)
            else:
                port, mask = KEYS[key.upper()]
                ports[port] &= ~mask
        ticks = int(duration)
        if ticks <= 0:
            raise ValueError(duration)
        frame += ticks
        observe = label != "input"
        rows.append(f"{ticks if observe else -ticks} {ports[0]:x} {ports[1]:x} {ports[2]:x} {column} {row}")
        if observe:
            snapshots.append((frame, label))
    return "\n".join(rows).encode() + b"\n", snapshots


def read_verified_archive(archive, algorithm, expected, size=None):
    with zipfile.ZipFile(archive) as source:
        for member in source.infolist():
            if member.is_dir() or (size and member.file_size != size):
                continue
            data = source.read(member)
            if hashlib.new(algorithm, data).hexdigest() == expected:
                return data
    raise ValueError(f"Unrecognized contents in {archive}")


def unpack(archive, algorithm, expected, destination, size=None):
    destination.write_bytes(read_verified_archive(archive, algorithm, expected, size))


def png(shades, path):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))
    palette = bytes.fromhex("000000 0f4f2f 6f8f4f 8fcf8f dfff8f".replace(" ", ""))
    scan = b"".join(b"\0" + shades[y:y + 200] for y in range(0, len(shades), 200))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 200, 160, 8, 3, 0, 0, 0))
                     + chunk(b"PLTE", palette) + chunk(b"IDAT", zlib.compress(scan)) + chunk(b"IEND", b""))


def build(stage, tigerbyte, zig, dma, coverage=False, traffic=False, rtc_carry=False, pcm_latch=False,
          cpu_diagnostic=None):
    source = tigerbyte / "src"
    executable = stage / "capture.exe"
    sources = sorted((source / "cpu").glob("*.c")) + sorted((source / "sys").glob("*.c"))
    compiler = [zig, "cc", "-O2", f"-I{source}", str(HERE / "capture.c")]
    if dma or pcm_latch:
        original = source / "sys/gcbus.c"
        code = original.read_text(encoding="utf-8")
        if dma:
            anchor = "static void gcbus_dma(gcbus_t *b)\n{"
            if code.count(anchor) != 1:
                raise RuntimeError("Unsupported Tigerbyte DMA entry point")
            code = code.replace(anchor, "extern void capture_dma_begin(void);\n" + anchor +
                                "\n   capture_dma_begin();")
        if pcm_latch:
            anchor = "if (ie && gie && prio && b->irq) {"
            if code.count(anchor) != 1:
                raise RuntimeError("Unsupported Tigerbyte timer overflow handler")
            # Latch PCM overflows with the source enabled. The CPU still decides when to vector.
            code = code.replace(anchor, "if (ie && ((t == 1 && tm->reload == 208) || (gie && prio)) && b->irq) {")
        shim = stage / "gcbus.c"
        shim.write_text(code, encoding="utf-8")
        sources[sources.index(original)] = shim
        compiler.append(f"-I{source / 'sys'}")
    if coverage or traffic or rtc_carry or cpu_diagnostic:
        original = source / "cpu/sm8521.c"
        code = original.read_text(encoding="utf-8")
        if coverage or traffic:
            anchor = "   uint16_t at = c->pc;\n"
            if code.count(anchor) != 1:
                raise RuntimeError("Unsupported Tigerbyte CPU step")
            code = code.replace(anchor, anchor + "   capture_pc(at);\n").replace(
                "int sm8521_step(sm8521_t *c)", "extern void capture_pc(uint16_t);\nint sm8521_step(sm8521_t *c)")
        if rtc_carry:
            # Isolate the BIOS clock helper from unrelated DECW instructions.
            anchor = "ww(c, r, sub16(c, rw(c, r), 1, 0, 1)); } /* decw */"
            if code.count(anchor) != 1:
                raise RuntimeError("Unsupported Tigerbyte DECW implementation")
            code = code.replace(anchor, "uint8_t carry = c->ps1 & FC;\n"
                                "       ww(c, r, sub16(c, rw(c, r), 1, 0, 1));\n"
                                "       if (at == 0x21fb) c->ps1 = (c->ps1 & ~FC) | carry; } /* decw */")
        if cpu_diagnostic:
            code = cpu_diagnostic(code)
        shim = stage / "sm8521.c"
        shim.write_text(code, encoding="utf-8")
        sources[sources.index(original)] = shim
        compiler.append(f"-I{source / 'cpu'}")
        if coverage:
            compiler.append("-DINDY_COVERAGE")
        if traffic:
            compiler.append("-DINDY_TRAFFIC")
    subprocess.run([*compiler, *sources, "-o", executable], check=True,
                   env=dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(ROOT / "build/zig-cache")))
    return executable


def capture(tape_lines, output, originals=ROOT / "originals", tigerbyte=None, zig="zig",
            dma=False, trace=None, audio=False, coverage=False, watch=None, traffic_from=None, rtc_carry=False,
            pcm_latch=False, contact_from=None, trace_through=None, ram=False):
    if any(start is not None and (start < 1 or (trace_through is not None and trace_through < start))
           for start in (traffic_from, contact_from)):
        raise ValueError("Trace end must be at or after its positive start frame")
    if trace_through is not None and trace_through < 1:
        raise ValueError("Trace end must be positive")
    if output.exists():
        raise FileExistsError(output)
    tigerbyte = tigerbyte or Path(os.environ.get("TIGERBYTE_HOME") or
                                  Path(os.environ.get("LOCALAPPDATA", ".")) / "Programs/Tigerbyte")
    tape, snapshots = decode_tape(tape_lines)
    parent = ROOT / "build/indy-500"
    parent.mkdir(parents=True, exist_ok=True)
    stage = parent / ("reference-" + uuid4().hex)
    stage.mkdir()
    try:
        trace_ranked = traffic_from is not None or contact_from is not None
        executable = build(stage, tigerbyte, zig, dma, coverage, trace_ranked, rtc_carry, pcm_latch)
        bios = []
        for role, digest in (("Internal", "03368237e8fed4a8724f3b4a1596cf4b17c96d33"),
                             ("External", "97f782e72d738f4d7b861363266bf46b438d9b50")):
            raw = stage / (role + ".bin")
            unpack(originals / f"[BIOS] Tiger Game.com (USA) ({role}).zip", "sha1", digest, raw)
            bios.append(raw)
        cart = stage / "cart.tgc"
        unpack(originals / "indy-500/Indy 500 (USA).zip", "sha256", SHA256, cart, SIZE)
        env = os.environ.copy()
        for name in ("INDY_TRACE", "INDY_WATCH", "INDY_COVERAGE", "INDY_ENTRY_STATE",
                     "INDY_TRAFFIC", "INDY_TRAFFIC_FROM", "INDY_CONTACTS", "INDY_CONTACT_FROM", "INDY_TRACE_THROUGH"):
            env.pop(name, None)
        if trace_through is not None:
            env["INDY_TRACE_THROUGH"] = str(trace_through)
        if trace:
            env["INDY_TRACE"] = trace
        if watch:
            env["INDY_WATCH"] = f"{watch}:{stage / 'watch.csv'}"
        if coverage:
            env["INDY_COVERAGE"] = str(stage / "coverage.bin")
            env["INDY_ENTRY_STATE"] = str(stage / "entry-state.bin")
        if traffic_from is not None:
            env["INDY_TRAFFIC"] = str(stage / "traffic.csv")
            env["INDY_TRAFFIC_FROM"] = str(traffic_from)
        if contact_from is not None:
            env["INDY_CONTACTS"] = str(stage / "contacts.csv")
            env["INDY_CONTACT_FROM"] = str(contact_from)
        run = subprocess.run([executable, *bios, cart,
                              stage / "trace.csv" if trace else "-",
                              stage / "dma.csv" if dma else "-",
                              stage / "audio.pcm" if audio else "-"],
                             input=tape, stdout=subprocess.PIPE, env=env, check=True)
        if len(run.stdout) != SNAPSHOT * len(snapshots):
            raise RuntimeError("Incomplete capture")
        output.mkdir(parents=True, exist_ok=False)
        try:
            for name in ("trace.csv", "dma.csv", "audio.pcm", "coverage.bin", "watch.csv", "traffic.csv",
                         "contacts.csv", "entry-state.bin", "entry-state.bin.phase"):
                if (stage / name).exists():
                    shutil.move(stage / name, output / name)
            for i, (frame, label) in enumerate(snapshots):
                block = run.stdout[i * SNAPSHOT:(i + 1) * SNAPSHOT]
                png(block[:32000], output / f"{frame:06}-{label}.png")
                if ram:
                    (output / f"{frame:06}-{label}.ram").write_bytes(block[32000:])
        except BaseException:
            shutil.rmtree(output)
            raise
        return snapshots
    finally:
        shutil.rmtree(stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape", type=Path)
    parser.add_argument("output", type=Path, help="new directory for private captures")
    parser.add_argument("--zig", default=os.environ.get("ZIG_EXE") or "zig")
    parser.add_argument("--dma", action="store_true")
    parser.add_argument("--trace", help="RAM range traced every frame, e.g. 0200-02ff")
    parser.add_argument("--ram", action="store_true", help="save a RAM dump alongside each screenshot")
    parser.add_argument("--audio", action="store_true")
    parser.add_argument("--watch", help="log CPU writes to a RAM range, e.g. 00cd-00ce")
    parser.add_argument("--rtc-carry", action="store_true",
                        help="preserve carry on the BIOS clock helper's DECW in a diagnostic build")
    parser.add_argument("--pcm-latch", action="store_true",
                        help="latch Timer 1 PCM overflow requests before CPU interrupt checks in a diagnostic build")
    parser.add_argument("--traffic-from", type=int, metavar="FRAME",
                        help="write traffic.csv with ranked traffic routine entries from this video frame")
    parser.add_argument("--contact-from", type=int, metavar="FRAME",
                        help="write contacts.csv with rectangle updates, collision scans and impact branches")
    limit = parser.add_mutually_exclusive_group()
    limit.add_argument("--trace-through", type=int, metavar="FRAME",
                       help="stop writing diagnostic traces and PCM after this inclusive frame")
    limit.add_argument("--trace-to-end", action="store_true",
                       help="explicitly retain detailed traces through the end of the tape")
    parser.add_argument("--coverage", action="store_true",
                        help="write coverage.bin: one byte per cartridge offset, 1 = instruction start executed")
    args = parser.parse_args()
    if args.traffic_from is not None and args.traffic_from < 1:
        parser.error("--traffic-from requires a positive frame number")
    if args.contact_from is not None and args.contact_from < 1:
        parser.error("--contact-from requires a positive frame number")
    starts = [start for start in (args.traffic_from, args.contact_from) if start is not None]
    if starts and args.trace_through is None and not args.trace_to_end:
        parser.error("detailed traces require --trace-through FRAME or --trace-to-end")
    if args.trace_through is not None and args.trace_through < max(starts, default=1):
        parser.error("--trace-through must be positive and at or after each trace start")
    capture(args.tape.read_text().splitlines(), args.output, zig=args.zig, dma=args.dma,
            trace=args.trace, ram=args.ram, audio=args.audio, coverage=args.coverage, watch=args.watch,
            traffic_from=args.traffic_from, rtc_carry=args.rtc_carry, pcm_latch=args.pcm_latch,
            contact_from=args.contact_from, trace_through=args.trace_through)


if __name__ == "__main__":
    main()
