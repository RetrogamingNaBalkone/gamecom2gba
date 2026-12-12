"""Prepare isolated 8 KiB code banks for Ghidra. All output stays under build."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parents[2]
with ZipFile(root / "originals/batman-robin/Batman & Robin (USA).zip") as archive:
    data = archive.read("Batman & Robin (USA).tgc")
if len(data) != 2097152 or sha256(data).hexdigest() != "30b889c30ede7f5994d96cf6a4cccbb5bc2b78864758f0a3ed5147555c768c47":
    raise ValueError("Unrecognized Batman & Robin ROM")
out = root / "build/batman-robin/ghidra"
out.mkdir(parents=True, exist_ok=True)
for bank, name in [(0x20, "startup"), (0x24, "intro"), (0x28, "menu")]:
    (out / (name + ".bin")).write_bytes(data[bank * 8192:(bank + 1) * 8192])

