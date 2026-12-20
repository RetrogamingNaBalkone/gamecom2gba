"""Audit live wave tables and compare the non-Batman converter outputs in silent mGBA."""
from pathlib import Path
import ctypes
import hashlib
import re
import shutil
import subprocess
import sys
import zipfile
from uuid import uuid4

import numpy as np
from check_palette_frames import mgba, routes
from test_palettes import ROOT, GAMES


def read_checked(path, digest):
    with zipfile.ZipFile(path) as archive:
        for entry in archive.namelist():
            data = archive.read(entry)
            if hashlib.sha256(data).hexdigest() == digest:
                return data
    raise ValueError(f"Unknown input: {path}")


def capture(rom, game, table, diagnostic=False, converted=False):
    if game == "sonic-jam":
        levels = np.arange(16)[:, None]
    else:
        levels = np.array([16, 31])[:, None]

    def expanded(w):
        values = w*levels
        if game == "sonic-jam":
            values += np.trunc(values/2).astype(int)
        return values.astype("<i2").tobytes()

    levels_in_rom = (table+8)%16-8 if converted else table-8
    original = expanded(levels_in_rom)
    signed = (table+8)%16-8
    changed = expanded(signed)
    found = []
    audio = bytearray()
    frames = hashlib.sha256()
    poses = []
    state = None

    def probe(frame, memory):
        nonlocal state
        if game == "sonic-jam":
            if state is None:
                base = memory[0x02000000]
                at = ctypes.string_at(base, 0x40000).find(b"SONIC-JAM-RAM-1\0")
                if at >= 0:
                    state = base + at
            if state is not None:
                data = ctypes.string_at(state+16, 4+0x100)
                # Update counter, level, action, local and camera coordinates.
                poses.append((frame, data[:4], data[0xe2:0xe4], data[0xec:0xee], data[0xfc:0x100]))
        if found:
            return
        base = memory[0x03000000]
        block = ctypes.string_at(base, 0x8000)
        if original in block:
            idx = block.index(original)
            assert block.count(original) == 1
            if diagnostic:
                ctypes.memmove(base+idx, changed, len(changed))
            found.append((frame, hex(0x03000000+idx)))
            if game == "indy-500":
                impact = levels_in_rom.astype("i1").tobytes()
                assert block.count(impact) == 1
                offset = block.index(impact)
                if diagnostic:
                    ctypes.memmove(base+offset, signed.astype("i1").tobytes(), 32)
                found.append((frame, hex(0x03000000+offset)))

    tape = next(routes(game))
    mgba.run(rom, tape, probe=probe, video_probe=lambda f, v: frames.update(v[2]), audio_probe=audio.extend)
    assert found, game
    return np.frombuffer(audio, "<i2")[::2].astype(float), frames.hexdigest(), found, poses


def run(candidate, previous, work):
    hashes = re.findall(r'new Cartridge\("([^"]+)",\s*\d+,\s*"([0-9a-f]{64})"', (ROOT/"converter/Program.cs").read_text())
    bios = next((ROOT/"originals").glob("*External*.zip"))
    carts = {g: next((ROOT/"originals"/g).glob("*.zip")) for g in GAMES}
    data = {g: read_checked(p, dict(hashes)[p.stem]) for g, p in carts.items()}
    data["bios"] = read_checked(bios, dict(hashes)["game.com US external BIOS"])
    raw = data["batman-robin"][0x41f70:0x41f80]
    for g, addr in [("sonic-jam", 0x41ed1), ("bios", 0x5aa9), ("duke3d", 0x41038)]:
        assert data[g][addr:addr+16] == raw
        print(g, hex(addr), "identical to Batman")
    table = ((np.frombuffer(raw, "u1")[:, None] >> [0,4]) & 15).ravel().astype(int)
    for model in [table-8, (table+8)%16-8]:
        spectrum = abs(np.fft.rfft(model))
        print("third harmonic/fundamental", round(float(spectrum[3]/spectrum[1]), 4))
    programs = []
    for name, exe in (("current", candidate), ("previous", previous)):
        dest = work/name
        dest.mkdir()
        programs.append(Path(shutil.copy2(exe, dest)))
    for g, titles in GAMES.items():
        if g == "batman-robin":
            continue
        for with_bios in ([True, False] if g=="resident-evil-2" else [g=="indy-500"]):
            for exe in programs:
                subprocess.check_output([exe,carts[g]]+([bios] if with_bios else []))
            for title in titles:
                if title.endswith("-calibrated"):
                    continue
                images = [(exe.parent/(title+".gba")).read_bytes() for exe in programs]
                if g == "duke3d":
                    prior = programs[1].parent / (title+"-calibrated.gba")
                    assert not (programs[0].parent / prior.name).exists()
                    assert images[0] == (prior.read_bytes() if prior.exists() else images[1])
                elif g in ("indy-500", "sonic-jam"):
                    converted = images[0]
                    assert not (programs[0].parent / (title+"-calibrated.gba")).exists()
                    signed = bytes(v ^ 0x88 for v in raw)
                    assert converted.count(signed) == 1
                    # Recreate the legacy input only in memory for the A/B test.
                    original = converted.replace(signed, raw)
                    previous = programs[1].parent / (title+"-calibrated.gba")
                    if previous.exists():
                        assert previous.read_bytes() == converted
                        if g == "indy-500":
                            assert images[1] == original
                    else:
                        assert images[1] in (original, converted)
                else:
                    original = images[0]
                    assert original == images[1], title
                print(title, with_bios, "verified", hashlib.sha256(images[0]).hexdigest(), flush=True)
                if g in ("sonic-jam", "indy-500"):
                    a,video,located,poses = capture(original,g,table,False)
                    b,other,check,_ = capture(original,g,table,True)
                    assert video==other and located==check and len(a)==len(b)
                    signed = bytes(v ^ 0x88 for v in raw)
                    assert original.count(raw) == converted.count(signed) == 1
                    assert converted == original.replace(raw, signed)
                    actual,screen,locations,played = capture(converted,g,table,converted=True)
                    if g == "sonic-jam":
                        assert poses and played==poses
                    assert video==screen and locations==located and len(actual)==len(b)
                    # Sonic has already queued the first FIFO block when
                    # the frame probe can first see its expanded table.
                    start = (located[0][0]+1)*1098 if g=="sonic-jam" else 0
                    assert np.array_equal(actual[start:], b[start:])
                    print(g, "converted vs RAM patch, startup differences", np.count_nonzero(actual[:start]!=b[:start]))
                    diff = np.flatnonzero(a!=b)
                    assert len(diff)>1000
                    print(g, located, "changed audio", len(diff), "/", len(a), "same video", video,
                          "RMS delta", round(float(np.std(a-b)),1))


if __name__ == "__main__":
    work = ROOT/"build"/("wave-audit-"+uuid4().hex)
    work.mkdir()
    try:
        run(Path(sys.argv[1]),Path(sys.argv[2]),work)
    finally:
        shutil.rmtree(work)
