"""Reproduce the skipped D5 rows and measure room 11 against task 65.12."""
import argparse
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

import numpy as np
from PIL import Image

import check_vault as vault
import replay_cart as cart


def rows(work):
    entry = (cart.HERE/"jump.txt").read_text().splitlines()[:17]
    steps = entry+["9 input RIGHT"]*5+["9 input"]*40+["4 input D","11 input"]*22
    steps += ["905 input","6 input A","138 input","401 input","6 input UP","24 input","6 input A",
              "152 view","36 view LEFT","10 view"]+["5 view B","25 view"]*8+["110 view RIGHT","10 view"]
    for row in (4,0,1):
        for skip in (False,True):
            if row == 0 and skip:
                continue
            folder = work/(("skipnull" if skip else "set")+str(row))
            cart.replay(steps,folder,yard=(row,skip))
            for n in (4867,5212):
                stem = f"{n:06}-view"
                data = (folder/(stem+".ram")).read_bytes()
                assert data[0xc8]==11 and data[0xd5]==row
                if skip:
                    old = work/f"set{row}"/(stem+".png")
                    assert ((folder/old.name).read_bytes()==old.read_bytes()) == (row==4)
                print(folder.name,n,data[0x300:0x306].hex())


def measure(work,folder,item):
    palette = vault.presets(folder/"gamecom2gba.exe")["original"]
    frames = vault.compare(work,folder/"batman-robin.gba",palette,True,True,True,True,item,record_yard=True)
    ticks = sorted(frames)
    visible = hand = clock = 0
    events = []
    for a,b in zip(ticks,ticks[1:]):
        assert b == a+1
        old,new = frames[a],frames[b]
        visible += int(not np.array_equal(old[0],new[0]))
        clock += old[1][0]!=new[1][0]
        hand += old[1][1]!=new[1][1]
        if old[2:4]!=new[2:4]:
            events.append((b,*new[2:]))
    print(folder.name,item,ticks[0],ticks[-1],"visible/tick/hand",visible,clock,hand,events)
    return frames


def compare(work,baseline,candidate,item):
    old = measure(work,baseline,item)
    new = measure(work,candidate,item)
    hit = next(k for k in sorted(new) if new[k][2]==5)
    assert old.keys()==new.keys()
    for k in sorted(new):
        if k >= hit:
            break
        assert np.array_equal(old[k][0],new[k][0]),(item,k)
    colors = vault.presets(candidate/"gamecom2gba.exe")["original"].split(",")
    shades = np.zeros((5,3),dtype=np.uint8)
    for index,value in zip((4,2,1,0),colors):
        shades[index] = list(bytes.fromhex(value))
    for k in sorted(new):
        if k==hit-1 or k==hit+2 or k==hit+24 or new[k][2:4]!=new.get(k-1,new[k])[2:4]:
            for label,seq in (("old",old),("new",new)):
                Image.fromarray(shades[seq[k][0]]).save(work/f"{item}-{label}-{k}.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline",type=Path)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--keep",type=Path)
    args = parser.parse_args()
    work = args.keep or cart.ROOT/"build/batman-robin"/uuid4().hex
    work.mkdir(parents=True)
    try:
        rows(work)
        for item in ("11-auto","11-crate"):
            compare(work,args.baseline,args.candidate,item)
    finally:
        if not args.keep:
            rmtree(work)
