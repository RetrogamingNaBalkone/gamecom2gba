"""Measure the first two street redraws after confirming Continue on Nightmare."""
from batman_boot import skip_intro
import argparse
import csv
from hashlib import sha256
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

from PIL import Image

import replay_cart as cart
from check_guards import batman_tape, mgba, np, pixel, presets


def measure(rom, lut, delay, output):
    tape = (cart.HERE/"again.txt").read_text().splitlines()
    confirm = tape.index("1 ok A")
    steps = [" ".join([n,"input",*keys]) for n,_,*keys in (line.split() for line in tape[:confirm])]
    tail = ["1 input"]*delay + ["1 view A"]*6 + ["1 view"]*25
    cart.replay(steps+tail,output,dma=(4978+delay,4995+delay))
    with (output/"dma.csv").open(newline="") as stream:
        transfers = list(csv.DictReader(stream))
    # 28:671F copies the skyline from page 66 before the foreground.
    start = next(int(r["frame"]) for r in transfers if r["r3c"] == "66")
    copies = [r for r in transfers if int(r["frame"]) == start]
    with Image.open(output/f"{start:06}-view.png") as original:
        partial = np.array(original)
    last = max(int(r["frame"]) for r in transfers)
    with Image.open(output/f"{last:06}-view.png") as original:
        full = np.array(original)
    frames = {}
    def capture(frame,video):
        n = frame+1668
        if start-2 <= n <= start+5:
            frames[n] = lut[np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]]
            assert 255 not in frames[n]
    mgba.run(rom,skip_intro()+batman_tape("again")[:confirm]+tail,
             video_probe=capture)
    same = [n for n,img in frames.items() if np.array_equal(img,full)]
    changes = [n for n,img in frames.items() if n-1 in frames and not np.array_equal(frames[n-1],img)]
    assert changes,delay
    first = changes[0]
    diff = np.count_nonzero(frames[first]!=partial)
    print(delay,start,first,len(copies),copies[0]["cycle"],diff,last,same[0] if same else "none",flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    args = parser.parse_args()
    rom = (args.candidate/"batman-robin.gba").read_bytes()
    colors = presets(args.candidate/"gamecom2gba.exe")["original"]
    lut = np.full(65536,255,dtype=np.uint8)
    lut[list(map(pixel,colors.split(",")))] = [4,2,1,0]
    print(sha256(rom).hexdigest())
    print("wait cart gba transfers cycle differing_pixels cart_full gba_full")
    work = cart.ROOT/"build/batman-robin"/uuid4().hex
    work.mkdir()
    try:
        for delay in (0,1,2,3,4,7,10,20,30):
            measure(rom,lut,delay,work/str(delay))
    finally:
        rmtree(work)


if __name__ == "__main__":
    main()
