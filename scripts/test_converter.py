"""Run Windows converter UX regressions in an isolated folder using local dumps."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
from uuid import uuid4
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def cartridge(slug):
    with zipfile.ZipFile(next((ROOT / "originals" / slug).glob("*.zip"))) as archive:
        return archive.read(next(n for n in archive.namelist() if n.lower().endswith(".tgc")))


def check(source, work):
    name = "RE2 & [a] # % ! ' (USA) \u65e5\u672c \U0001f600 "
    # Cross the old 260-character temporary path limit regardless of checkout depth.
    folder = work / name.ljust(max(len(name), 204 - len(str(work))), "x")
    folder.mkdir()
    exe = Path(shutil.copy2(source, folder))
    output = folder / "resident-evil-2.gba"
    report = folder / "gamecom2gba-error.log"
    env = dict(os.environ, TMP=str(work), TEMP=str(work))
    assert len(str(output)) + 37 >= 260

    def run(*args, code=0):
        proc = subprocess.run([exe, *args], cwd=work, capture_output=True, timeout=60, env=env)
        assert proc.returncode == code, (args, proc.stderr)
        assert b"Press any key" not in proc.stderr
        return proc.stderr

    assert b"Drag" in run(code=2)
    data = cartridge("resident-evil-2")
    raw = work / "--RE2.bin"
    raw.write_bytes(data)
    run("--", raw.name)
    reference = output.read_bytes()
    assert len(reference) > len(data)
    print("RE2 without BIOS:", hashlib.sha256(reference).hexdigest())
    tgc = work / "RE2 [!].tgc"
    tgc.write_bytes(data)
    run(tgc)
    assert output.read_bytes() == reference
    archive = work / "RE2 # & (USA).ZIP"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("renamed.bin", data, compress_type=zipfile.ZIP_LZMA)
        z.writestr("nested/\u65e5\u672c.tgc", data, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("duplicate.bin", data)
    assert b"Skipped" in run(archive)
    assert output.read_bytes() == reference and not report.exists()

    def reject(path, reason):
        assert reason.encode() in run(path, code=1)
        log = report.read_text(encoding="utf-8-sig")
        assert reason in log and "Version:" in log and "Exception" in log
        assert output.read_bytes() == reference
        assert set(folder.iterdir()) == {exe, output, report}
        return log

    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("a", data)
        z.writestr("b", cartridge("sonic-jam"))
    reject(archive, "Multiple supported games")
    for bad in (data[:-1], data[:-1] + bytes([data[-1] ^ 1])):
        raw.write_bytes(bad)
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("game.tgc", bad)
        for path in (raw, archive):
            log = reject(path, hashlib.sha256(bad).hexdigest())
            assert str(len(bad)) + " bytes" in log
    output.chmod(stat.S_IREAD)
    try:
        reject(tgc, "read-only")
    finally:
        output.chmod(stat.S_IWRITE)
    with output.open("rb"):
        reject(tgc, "Close any emulator")
    report.write_text("unrelated file", encoding="ascii")
    assert b"Error log:" in run(raw, code=1)
    assert report.read_text() == "unrelated file"
    assert len(list(work.glob("gamecom2gba-*.log"))) == 1
    print("Long paths, Unicode, ZIP selection, diagnostics and output preservation passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    args = parser.parse_args()
    work = ROOT / "build" / ("ux-" + uuid4().hex)
    work.mkdir(parents=True)
    try:
        check(args.exe, work)
    finally:
        shutil.rmtree(work)
