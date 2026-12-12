"""Replay Sonic Jam on Tigerbyte and record the original display and bank activity."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "analysis/sonic-jam"))
from cartridge import DEFAULT_CART, read_cartridge

sys.path.insert(0, str(ROOT / "scripts/resident-evil-2/reference"))
from capture import capture_output, decode_tape, png, staging_directory, unpack


def instrument(stage, source, relative, anchor, hook, declaration):
    original = source / relative
    code = original.read_text(encoding="utf-8")
    if code.count(anchor) != 1:
        raise RuntimeError(f"Unsupported Tigerbyte source in {relative}")
    copy = stage / original.name
    copy.write_text(declaration + "\n" + code.replace(anchor, anchor + hook), encoding="utf-8")
    return original, copy


def build(stage, source, zig):
    sources = sorted((source / "cpu").glob("*.c")) + sorted((source / "sys").glob("*.c"))
    for original, copy in (
        instrument(stage, source, "cpu/sm8521.c", "   uint16_t at = c->pc;\n",
                   "   capture_pc(at, extra);\n",
                   "#include <stdint.h>\nextern void capture_pc(uint16_t, int);"),
        instrument(stage, source, "sys/gcbus.c", "static void gcbus_dma(gcbus_t *b)\n{\n",
                   "   capture_dma_begin();\n", "extern void capture_dma_begin(void);"),
    ):
        sources[sources.index(original)] = copy
    executable = stage / ("capture.exe" if os.name == "nt" else "capture")
    subprocess.run(
        [zig, "cc", "-O2", f"-I{source}", f"-I{source / 'cpu'}", f"-I{source / 'sys'}",
         Path(__file__).with_suffix(".c"), *sources, "-o", executable],
        check=True, env=dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(ROOT / "build/zig-cache")),
    )
    return executable


def trace_paths(stage, *, coverage=False, full_state=False, dma=False, sound=False, updates=False):
    # Positional arguments shared by capture.c and the instrumented test runners.
    outputs = [("coverage.bin", coverage), ("reads.bin", coverage), ("functions.csv", True),
               ("state.csv", full_state), ("dma.csv", dma), ("sound.csv", sound),
               ("events.csv", True), ("updates.csv", updates)]
    return [stage / name if enabled else "-" for name, enabled in outputs]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape", type=Path)
    parser.add_argument("output", type=Path, help="new output directory under build/sonic-jam")
    parser.add_argument("--cart", type=Path, default=DEFAULT_CART)
    parser.add_argument("--tigerbyte", type=Path,
                        default=Path(os.environ.get("TIGERBYTE_HOME") or
                                     Path(os.environ.get("LOCALAPPDATA", ".")) / "Programs/Tigerbyte"))
    parser.add_argument("--zig", default=os.environ.get("ZIG_EXE") or "zig")
    parser.add_argument("--dma", action="store_true", help="retain the per-blit DMA trace")
    parser.add_argument("--full-state", action="store_true", help="retain RAM state for every display frame")
    parser.add_argument("--coverage", action="store_true", help="save execution and read maps for cartridge analysis")
    parser.add_argument("--sound", action="store_true", help="save sound register writes")
    parser.add_argument("--updates", action="store_true", help="save per-update RAM for trace and gameplay checks")
    args = parser.parse_args()
    parent = ROOT / "build/sonic-jam"
    output = args.output.resolve()
    if not output.is_relative_to(parent) or output == parent or output.exists():
        parser.error("output must be a new directory under build/sonic-jam")
    tape, snapshots = decode_tape(args.tape, checkpoints_only=True)
    image = read_cartridge(args.cart)
    parent.mkdir(parents=True, exist_ok=True)
    with staging_directory(parent) as stage:
        exe = build(stage, args.tigerbyte / "src", args.zig)
        bios = []
        for role, digest in (("Internal", "03368237e8fed4a8724f3b4a1596cf4b17c96d33"),
                             ("External", "97f782e72d738f4d7b861363266bf46b438d9b50")):
            path = stage / (role + ".bin")
            unpack(ROOT / f"originals/[BIOS] Tiger Game.com (USA) ({role}).zip", "sha1", digest, path)
            bios.append(path)
        cart = stage / "cart.tgc"
        cart.write_bytes(image)
        requested = trace_paths(stage, coverage=args.coverage, full_state=args.full_state,
                                dma=args.dma, sound=args.sound, updates=args.updates)
        result = subprocess.run([exe, *bios, cart, *requested], input=tape, stdout=subprocess.PIPE, check=True)
        if len(result.stdout) != 32000 * len(snapshots):
            raise RuntimeError("Incomplete LCD capture")
        with capture_output(output) as target:
            for file in requested:
                if file != "-":
                    file.replace(target / file.name)
            for i, (frame, label) in enumerate(snapshots):
                (target / f"{frame:06}-{label}.png").write_bytes(png(result.stdout[32000*i:32000*(i+1)]))
    print(f"{len(snapshots)} LCD checkpoints; traces in {output}")


if __name__ == "__main__":
    main()
