"""Compare BIOS and cartridge-only lettering without replacing the candidate."""
import argparse
import ctypes
from struct import pack
from pathlib import Path
from shutil import copy2, rmtree
from subprocess import check_output
from uuid import uuid4

from check_guards import batman_tape, mgba, np, pixel, presets
from check_palette_frames import DIAGNOSTIC
from replay_cart import ROOT


def screens(folder, colors):
    lut = np.full(65536,255,dtype=np.uint8)
    lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
    result = {}
    for tape, frames in (("pause",(445,580,745,811,847)),
                         ("game-over",(365,625,925,3081,3082,3259,3260,3282,3314))):
        def capture(n,video):
            if n in frames:
                raw = np.frombuffer(video[2],"<u2").reshape(160,240)
                result[n] = lut[raw[:,20:220]]
                assert 255 not in result[n]
        mgba.run((folder/"batman-robin.gba").read_bytes(),
                 ["220 input","5 input A","75 input"]+batman_tape(tape),video_probe=capture)
        assert all(n in result for n in frames)
    # Isolate the timer-expiry drawing branch in both font builds. The
    # uninterrupted countdown is covered by check_vault.py --timeout.
    def prepare(n,memory):
        if n == 3000:
            ram = memory[0x03000000]
            region = ctypes.string_at(ram,0x7e00)
            marker = pack("<4i",70,109,0,0)
            assert region.count(marker) == 1
            prepare.state = (ctypes.c_int*560).from_address(ram+region.index(marker))
        if n == 3250:
            st = prepare.state
            assert st[232] == 0 and st[237] == 0
            st[236],st[237],st[559] = 1,13,0
    partial = result[3260].copy()
    partial[96:112,64:144] = partial[0,0]
    partial[128:144,88:120] = partial[0,0]
    assert not np.array_equal(partial,result[3260])
    checked = []
    def prompt(n,video):
        if n in (3259,3260,3261,3282):
            raw = np.frombuffer(video[2],"<u2").reshape(160,240)
            expected = partial if n == 3260 else result[3260 if n == 3261 else n]
            assert np.array_equal(lut[raw[:,20:220]],expected),n
            checked.append(n)
    mgba.run((folder/"batman-robin.gba").read_bytes(),
             ["220 input","5 input A","75 input"]+batman_tape("game-over"),
             probe=prepare,video_probe=prompt)
    assert checked == [3259,3260,3261,3282]
    return result


def compare(original, fallback):
    stage = [(32,48,16,"LEVEL  1"),(32,80,16,"STAGE  1")]
    pause = [(40,64,8,"Press PAUSE to"),(64,80,8,"continue.")]
    loss = [(32,64,16,"GAME OVER")]
    prompt = [(56,64,8,"Continue ?"),(144,64,8,"1"),(64,96,8,"YES"),
              (128,96,8,"NO"),(80,128,8,"ENTER")]
    fields = {580:stage,811:pause,3082:loss,3259:loss,3260:prompt,3282:prompt}
    glyphs = {}
    for n, ref in original.items():
        other = fallback[n]
        outside = np.ones_like(ref,dtype=bool)
        for left,y,width,text in fields.get(n,()):
            for i,ch in enumerate(text):
                x = left+i*width
                rect = np.s_[y:y+16,x:x+width]
                if ch == " ":
                    continue
                outside[rect] = False
                assert len(np.unique(ref[rect])) > 1, (n,text,ch,"BIOS")
                x += (width-8)//2
                glyph = other[y:y+16,x:x+8]
                assert len(np.unique(glyph)) > 1, (n,text,ch,"cartridge")
                if n != 3282:
                    key = ch.upper()
                    assert np.array_equal(glyphs.setdefault(key,glyph),glyph), (n,ch)
        assert np.array_equal(ref[outside],other[outside]), n


def check(candidate, matrix):
    work = ROOT/"build/batman-robin"/uuid4().hex
    work.mkdir()
    try:
        exe = copy2(candidate/"gamecom2gba.exe",work)
        cart = next((ROOT/"originals/batman-robin").glob("*.zip"))
        colors = presets(exe)
        colors["diagnostic"] = DIAGNOSTIC
        baseline = None
        for key in ("original","grayscale","diagnostic"):
            check_output([exe,cart,"--palette",DIAGNOSTIC if key == "diagnostic" else key])
            original = screens(candidate if key == "original" else matrix/key,colors[key])
            fallback = screens(work,colors[key])
            compare(original,fallback)
            if baseline is None:
                baseline = fallback
            for n,picture in fallback.items():
                assert np.array_equal(picture,baseline[n]), (n,key)
            print(key,"BIOS and cartridge lettering, menus, pause, loss and Continue")
    finally:
        rmtree(work)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path,required=True)
    args = parser.parse_args()
    check(args.candidate,args.matrix)
