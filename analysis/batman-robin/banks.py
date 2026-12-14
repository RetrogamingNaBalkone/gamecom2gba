"""Prepare isolated 8 KiB code banks for Ghidra. All output stays under build."""
import argparse
from hashlib import sha1, sha256
from pathlib import Path
from zipfile import ZipFile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--bios",action="store_true",help="Include the external kernel and service page 5")
args = parser.parse_args()
root = Path(__file__).resolve().parents[2]
with ZipFile(root / "originals/batman-robin/Batman & Robin (USA).zip") as archive:
    data = archive.read("Batman & Robin (USA).tgc")
if len(data) != 2097152 or sha256(data).hexdigest() != "30b889c30ede7f5994d96cf6a4cccbb5bc2b78864758f0a3ed5147555c768c47":
    raise ValueError("Unrecognized Batman & Robin ROM")
out = root / "build/batman-robin/ghidra"
out.mkdir(parents=True, exist_ok=True)
for bank, name in [(0x20, "startup"), (0x21, "play"), (0x24, "intro"), (0x26, "actors"), (0x28, "menu"), (0x2a, "stage")]:
    (out / (name + ".bin")).write_bytes(data[bank * 8192:(bank + 1) * 8192])

if args.bios:
    with ZipFile(root / "originals/[BIOS] Tiger Game.com (USA) (External).zip") as archive:
        bios = archive.read("[BIOS] Tiger Game.com (USA) (External).tgc")
    if len(bios) != 262144 or sha1(bios).hexdigest() != "97f782e72d738f4d7b861363266bf46b438d9b50":
        raise ValueError("Unrecognized game.com external BIOS")
    # Service 1C maps page 5 at 4000 while the kernel remains at 2000.
    (out / "service.bin").write_bytes(bios[0x4000:0x6000] + bios[0xa000:0xc000])
