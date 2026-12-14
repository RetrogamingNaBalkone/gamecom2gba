"""Distinguish screen and world checkerboards on the original cartridge."""
import shutil
from struct import unpack_from
from uuid import uuid4

import numpy as np
from PIL import Image

import replay_cart as cart


def sample(offset):
    out = cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        steps = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
        steps += ["18 input RIGHT","6 step RIGHT C","3 step RIGHT","3 step RIGHT","7 step RIGHT"]
        cart.replay(steps,out,stair_jump=True,stair_offset=offset)
        path = out/"002480-step.png"
        ram = path.with_suffix(".ram").read_bytes()
        assert unpack_from(">HH",ram,0xc4) == (232+offset,239)
        assert ram[0x82:0x86] == bytes((0,0,200,160))
        with Image.open(path) as image:
            return np.array(image)[26:]
    finally:
        if out.exists():
            shutil.rmtree(out)


def checkerboard(pixels):
    # Exclude isolated dots and edges by requiring a whole 4x4 tile.
    windows = np.lib.stride_tricks.sliding_window_view(pixels,(4,4))
    pattern = 2+2*(np.indices((4,4)).sum(axis=0)%2)
    return (np.all(windows == pattern,axis=(-2,-1)) |
            np.all(windows == 6-pattern,axis=(-2,-1)))


if __name__ == "__main__":
    reference = sample(0)
    for delta in (1,2):
        # Compare the same world coordinates in each diagnostic boot.
        a,b = reference[:,delta:],sample(delta)[:,:-delta]
        mask = checkerboard(a) & checkerboard(b)
        changed = np.count_nonzero(mask & (a[:-3,:-3] != b[:-3,:-3]))
        print("Camera shift",delta,"checker windows",mask.sum(),"phase changes",changed)
        assert mask.sum() > 1000
        assert changed > 1000 if delta == 1 else changed == 0
