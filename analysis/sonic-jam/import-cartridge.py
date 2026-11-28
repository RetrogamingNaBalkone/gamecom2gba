"""Import traced Sonic Jam code banks into a new private Ghidra project."""
import argparse
import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

from cartridge import DEFAULT_CART, ROOT, SIZE, read_cartridge


HERE = Path(__file__).resolve().parent
BANK_SIZE = 0x2000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path, nargs="+", help="Tigerbyte capture directories")
    parser.add_argument("--cart", type=Path, default=DEFAULT_CART)
    parser.add_argument("--ghidra", type=Path, default=os.environ.get("GHIDRA_HOME"))
    parser.add_argument("--project", default="SonicJam", help="new project name under build/sonic-jam/ghidra")
    parser.add_argument("--follow-flow", action="store_true",
                        help="also disassemble untraced branch targets reachable from traced code")
    parser.add_argument("--entry", action="append", default=[], metavar="BANK:ADDRESS",
                        help="also disassemble from this untraced address, e.g. 29:7997")
    args = parser.parse_args()
    if not args.project or not args.project.replace("-", "").replace("_", "").isalnum():
        parser.error("invalid project name")
    image = read_cartridge(args.cart)
    code = bytearray(4 * SIZE)
    entries = set()
    for capture in args.captures:
        coverage = (capture / "coverage.bin").read_bytes()
        if len(coverage) != len(code):
            raise ValueError(f"Invalid cartridge coverage in {capture}")
        code = bytearray(a | b for a, b in zip(code, coverage))
        with (capture / "functions.csv").open(newline="") as source:
            for row in csv.DictReader(source):
                entries.add(tuple(int(row[key], 16) for key in ("from_bank", "from_pc", "bank", "pc")))
    if not code[SIZE + 0x40020]:
        raise ValueError("Capture did not execute Sonic Jam's entry point")

    out = ROOT / "build/sonic-jam/ghidra"
    out.mkdir(parents=True, exist_ok=True)
    if (out / (args.project + ".gpr")).exists() or (out / (args.project + ".rep")).exists():
        parser.error("project exists, select a new --project name")
    home = args.ghidra or Path(os.environ["LOCALAPPDATA"]) / "Programs/Ghidra/ghidra_12.1.2_PUBLIC"
    headless = home / "support" / ("analyzeHeadless.bat" if os.name == "nt" else "analyzeHeadless")
    env = os.environ.copy()
    for variable, directory in (("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache")):
        private = out / directory
        private.mkdir(exist_ok=True)
        env[variable] = str(private)
    if not env.get("JAVA_HOME"):
        candidates = sorted((home.parent / "java").glob("jdk-*"))
        if candidates:
            env["JAVA_HOME"] = str(candidates[-1])
    stage = out / ("import-" + uuid4().hex)
    stage.mkdir()
    try:
        main_bank = stage / "SonicJam.bin"
        main_bank.write_bytes(image[0x40000:0x42000])
        rom = stage / "cart.bin"
        rom.write_bytes(image)
        seeds = stage / "seeds.txt"
        with seeds.open("w", encoding="ascii") as target:
            for win in range(4):
                for bank in range(0x20, 0x100):
                    start = win * SIZE + bank * BANK_SIZE
                    for rel, flag in enumerate(code[start:start+BANK_SIZE]):
                        if flag:
                            target.write(f"{bank:02x} {(win+1)*BANK_SIZE+rel:04x}\n")
            for entry in args.entry:
                bank, address = (int(part, 16) for part in entry.split(":"))
                target.write(f"{bank:02x} {address:04x}\n")
        calls = stage / "calls.txt"
        calls.write_text("".join(" ".join(f"{v:x}" for v in edge) + "\n" for edge in sorted(entries)),
                         encoding="ascii")
        result = subprocess.run(
            [headless, out, args.project, "-import", main_bank, "-processor", "SM8500:BE:16:cart",
             "-loader", "BinaryLoader", "-loader-baseAddr", "4000", "-noanalysis",
             "-scriptPath", HERE / "ghidra", "-postScript", "SonicJam.java",
             rom, seeds, calls, HERE / "symbols.txt", out / args.project]
            + (["flow"] if args.follow_flow else []),
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
    finally:
        shutil.rmtree(stage)
    (out / (args.project + ".log")).write_bytes(result.stdout)
    sys.stdout.buffer.write(result.stdout[-4500:])
    result.check_returncode()
    if b"Sonic Jam analysis exported" not in result.stdout:
        raise RuntimeError("Ghidra analysis script did not complete")


if __name__ == "__main__":
    main()
