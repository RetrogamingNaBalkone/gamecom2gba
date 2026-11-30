"""Matched three-spider presentation and turn cadence; no captures are retained."""
import argparse
import ctypes as c
import hashlib
import os
from pathlib import Path
import statistics
import struct
import zlib
from test_gameplay import ROOT,Progress,render,patch_record,A,RIGHT


def measure(core,path):
    rom=path.read_bytes();progress=Progress(bytes.fromhex('01 03 07 00 00 00 01'))
    directions=[];pictures=[]
    def probe(frame,memory):
        if frame<2244:return
        state=progress.read(memory)
        if frame==2244:
            patch_record(memory,(2,4,0,4,0,100,155,100),(2,4,2,4,0,180,97,100))
            foes=[]
            for x in (10,20,30):foes.extend((8,2,0,2,0,x,155,100,0,0))
            patch_record(memory,(1,0,0,16),foes)
        if 2400<=frame<=2700:
            direction=state[0x233]>>4
            if not directions or directions[-1][1]!=direction:directions.append((frame,direction))
    def pixels(frame,ptr,pitch,step):
        if 2400<=frame<=2700:
            crc=0
            for y in range(160):crc=zlib.crc32(c.string_at(ptr+y*pitch+20*step,200*step),crc)
            pictures.append(crc)
    render(core,rom,walk=[(2092,2100,A),(2197,2200,A),(2245,2720,RIGHT)],
           final_frame=2700,video_probe=probe,pixel_probe=pixels)
    changes=sum(a!=b for a,b in zip(pictures,pictures[1:]))
    # Omit the partial first turn interval.
    intervals=[b[0]-a[0] for a,b in zip(directions[1:],directions[2:])]
    result=dict(bytes=len(rom),sha256=hashlib.sha256(rom).hexdigest(),periods=len(pictures),
                changes=changes,visible_hz=round(changes*59.7275/(len(pictures)-1),2),
                median_turn_periods=statistics.median(intervals),turns=len(directions)-1)
    print(path,result,flush=True)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path)
    args=p.parse_args()
    core=next((Path(os.environ['LOCALAPPDATA'])/'Programs/mGBA').glob('libretro-*/mgba_libretro.dll'))
    before=measure(core,args.baseline);after=measure(core,args.candidate)
    assert before['turns']==after['turns'] and before['median_turn_periods']==after['median_turn_periods']

if __name__=='__main__':main()


