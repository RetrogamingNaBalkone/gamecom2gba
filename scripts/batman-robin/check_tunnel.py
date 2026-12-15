"""First tunnel contact on Normal with Right held and no attack."""
from batman_boot import skip_intro
import argparse
import ctypes
from pathlib import Path
from struct import pack, unpack_from
from shutil import rmtree
from uuid import uuid4

from PIL import Image

from check_exit import cart, route, short_street
from check_blink import check_entry, set_clock
from check_guards import mgba, np, pixel, presets
from check_palette_frames import batman_tape, DIAGNOSTIC

FIRST, LAST = 40855, 41040


def append(seq, n, lcd):
    # The long cartridge run arrives with different lives, HP, ammo and score.
    for left, right in ((24,35),(40,81),(97,111),(120,181)):
        lcd[14:24,left:right] = 0
    data = lcd.tobytes()
    if not seq or seq[-1][1] != data:
        seq.append((n,data))


def reference(dest):
    clock = sum(int(s.split()[0]) for s in cart.BOOT)
    steps = []
    for step in route(False):
        clock += int(step.split()[0])
        steps.append(step.replace("exit","input"))
        if clock == FIRST-1:
            break
    assert clock == FIRST-1
    steps[-1] = steps[-1].replace("input","exit")
    cart.replay(steps+["1 exit RIGHT"]*(LAST-FIRST+1),dest)
    seq = []
    for n in range(FIRST,LAST+1):
        with Image.open(dest/f"{n:06}-exit.png") as im:
            append(seq,n,np.array(im))
        ram = (dest/f"{n:06}-exit.ram").read_bytes()
        assert ram[0x2c0] == (17 if n < 40956 else 16), n
        if n == 40901:
            assert (ram[0x112],ram[0x2800],ram[0x2801]) == (137,2,5)
        if n == 40956:
            assert unpack_from(">2H",ram,0x2b0) == (138,107)
            assert ram[0xcc] == 36 and unpack_from(">BH",ram,0x2801) == (11,170)
    assert len(seq) == 57
    return seq,(dest/f"{FIRST-1:06}-exit.ram").read_bytes()


def compare(folder, colors, reference_data):
    reference_seq,entry = reference_data
    lut = np.full(65536,255,dtype=np.uint8)
    lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
    seq = []
    # Keep the existing shortened tape. It skips most of the first street,
    # so synchronise the timer explicitly before the first tunnel tick.
    steps = skip_intro(100)+batman_tape("jump")[:17]
    steps += ["28 input RIGHT","6 input B"]
    # The approach starts 167 refreshes before the first active tunnel view.
    approach = FIRST-167
    offset = approach-sum(int(s.split()[0]) for s in steps)
    steps.append(f"{LAST-approach} input RIGHT")
    address = None

    def observe(frame, memory):
        nonlocal address
        n = frame+offset
        if n == 40681:
            data = ctypes.string_at(memory[0x03000000],0x7e00)
            marker = pack("<3i",239,389,1)
            assert data.count(marker) == 1
            address = memory[0x03000000]+data.index(marker)-28
        if n == FIRST+1:
            set_clock(memory,entry)
        if FIRST <= n <= LAST:
            s = unpack_from("<208i",ctypes.string_at(address,832))
            assert s[182] == (20 if n < 40957 else 19), n
            if n == FIRST+2:
                check_entry(s[207],s[177])
                assert (s[207],s[177]) == (241,2)
            if n == 40903:
                print("Tunnel diagnostic 26:6B54 cart/GBA",137,s[207])
                assert s[207] >= 128 and (s[177],s[175]) == (2,5)
            if n == 40957:
                assert (s[0]+s[3],s[1],s[4],s[175],s[174]) == (138,107,36,11,170)

    def capture(frame, video):
        n = frame+offset
        if FIRST <= n <= LAST:
            lcd = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            assert 255 not in lcd
            append(seq,n,lcd)

    mgba.run(short_street((folder/"batman-robin.gba").read_bytes()),steps,
             video_probe=capture,probe=observe)
    assert len(seq) == len(reference_seq)
    for (n,a),(m,b) in zip(reference_seq,seq):
        assert a == b and abs(n-m) <= 1, (n,m)
    offsets = sum(n != m for (n,_),(m,_) in zip(reference_seq,seq))
    print(folder.name, "57 tunnel updates matched, one-refresh offsets",offsets)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate",type=Path,required=True)
    parser.add_argument("--matrix",type=Path)
    args = parser.parse_args()
    dest = cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        ref = reference(dest)
        colors = presets(args.candidate/"gamecom2gba.exe")
        compare(args.candidate,colors["original"],ref)
        if args.matrix:
            compare(args.matrix/"grayscale",colors["grayscale"],ref)
            compare(args.matrix/"diagnostic",DIAGNOSTIC,ref)
    finally:
        if dest.exists():
            rmtree(dest)
