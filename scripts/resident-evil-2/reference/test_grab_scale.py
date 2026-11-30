"""Regress interrupted depth steps and stationary zombie grabs in mGBA."""
import argparse
import ctypes as c
import os
from pathlib import Path
from test_gameplay import Progress,render,patch_record,A,ROOT


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom',type=Path,required=True)
    args=parser.parse_args()
    core=next((Path(os.environ['LOCALAPPDATA'])/'Programs/mGBA').glob('libretro-*/mgba_libretro.dll'))
    rom=args.rom.read_bytes()
    cases=[(depth,depth,0,0) for depth in range(3)]
    cases+=[(source,target,action,frame) for source,target,action in
            ((2,1,0x6b),(1,0,0x6b),(0,1,0x6a),(1,2,0x6a)) for frame in (1,2)]
    for source,target,action,phase in cases:
        progress=Progress(bytes.fromhex('01 03 07 00 00 00 01'))
        observed=[]
        def probe(frame,memory):
            if frame<2244:return
            state=progress.read(memory)
            if frame==2244:
                facing=4 if action==0x6b else 0 if action else 6
                patch_record(memory,(2,4,0,4,0,100,155,100),
                             (2,facing,target,action or facing,phase,100,(155,123,97)[source],100))
                patch_record(memory,(1,0,0,16),(1,2,target,0x15,0,75,(155,123,97)[target],25,0,0))
            elif 0x6e<=state[0x236]<=0x75:
                observed.append(tuple(state[i] for i in (0x233,0x234,0x235,0x236,0x237)))
        render(core,rom,walk=[(2092,2100,A),(2197,2200,A)],final_frame=2400,video_probe=probe)
        assert observed,(source,target,action,phase,'no grab')
        first=observed[0]
        occupied=next(depth for depth,y in enumerate((155,123,97)) if first[2]==y)
        assert first[0]&15==occupied,(source,target,action,phase,first)
        if phase==1:assert occupied==source,(source,target,action,phase,first)
        expected=0x6f if occupied==target else 0x70 if target<occupied else 0x71
        assert first[3]==expected,(source,target,action,phase,first)
        assert all(row[0]&15==occupied and row[2]==first[2] for row in observed),(source,target,observed)
    print('Stationary grabs and eight interrupted depth-step grabs retained Leon\'s occupied plane and scale')

if __name__=='__main__':main()
