"""Identify the supported Sonic Jam cartridge before reading game resources."""
import hashlib
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CART = ROOT / "originals/sonic-jam/Sonic Jam (USA).zip"
SIZE = 0x200000
SHA256 = "72ec035f7225ad962639dbc07a9ad712d1e94a07c30ea7714fc5d772b3f06abe"


def read_cartridge(path):
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as source:
            for member in source.infolist():
                if member.file_size == SIZE:
                    image = source.read(member)
                    if hashlib.sha256(image).hexdigest() == SHA256:
                        return image
    elif path.stat().st_size == SIZE:
        image = path.read_bytes()
        if hashlib.sha256(image).hexdigest() == SHA256:
            return image
    raise ValueError(f"Unsupported Sonic Jam cartridge: {path}")
