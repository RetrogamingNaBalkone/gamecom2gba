"""Regress a zombie walking into the barrels before the first street stairs."""
import argparse
import ctypes as c
import os
from pathlib import Path
import struct
from test_gameplay import ROOT,render,first_checkpoint,Progress,A,DOWN,unpack_colors


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    p.add_argument('--evidence',type=Path,help='explicitly retain the before/blocked pictures')
    args=p.parse_args()
    rom=args.rom.read_bytes()
    core=next((Path(os.environ['LOCALAPPDATA'])/'Programs/mGBA').glob('libretro-*/mgba_libretro.dll'))
    locations={}
    def locate(frame,memory):
        if frame!=2244:return
        image=c.string_at(memory[0x02000000],262144)
        for name,values in (('player',(2,4,0,4,0,100,155,100)),('enemy',(1,0,0,16))):
            signature=struct.pack('<'+'I'*len(values),*values)
            assert image.count(signature)==1
            locations[name]=image.index(signature)
    render(core,rom,walk=[(2092,2100,A),(2197,2200,A)],final_frame=2244,video_probe=locate)
    save,previous=first_checkpoint(core,rom)
    for start in (0,64):
        if save[start:start+4]!=bytes((165,82,50,1)):continue
        save[start+5:start+7]=bytes((0,13))
        checksum=2166136261
        for value in save[start+1:start+57]:checksum=((checksum^value)*16777619)&0xffffffff
        struct.pack_into('<I',save,start+57,checksum)
    progress=Progress(previous[0x262:0x269]);positions=[]
    def probe(frame,memory):
        if frame<2290:return
        state=progress.read(memory)
        assert state[0x208:0x20a]==bytes((0,13))
        base=memory[0x02000000]
        if frame==2290:
            player=(2,4,2,4,0,10,97,100,0,0)
            enemy=(1,6,1,0,0,80,123,25,0,0)
            c.memmove(base+locations['player'],struct.pack('<10I',*player),40)
            c.memmove(base+locations['enemy'],struct.pack('<30I',*enemy,*([0]*20)),120)
        else:positions.append(state[0x219])
    def picture(frame,ptr,pitch,step):
        if args.evidence is None or frame not in (2292,2600):return
        from PIL import Image
        args.evidence.mkdir(parents=True,exist_ok=True)
        raw=b''.join(c.string_at(ptr+y*pitch,240*step) for y in range(160))
        colors=unpack_colors(raw,1 if step==4 else 2)
        Image.frombytes('RGB',(240,160),bytes(v for color in colors for v in color)).save(args.evidence/f'barrels-{frame}.png')
    render(core,rom,walk=[(2092,2100,A),(2170,2178,DOWN),(2220,2228,A)],save=save,
           final_frame=2600,video_probe=probe,pixel_probe=picture)
    assert min(positions)>=60 and min(positions)<=64,positions
    assert len(set(positions[-30:]))==1,positions[-30:]
    print('00:0D zombie stopped at X='+str(positions[-1])+' before the middle-plane barrel interval [0,60)')

if __name__=='__main__':main()
