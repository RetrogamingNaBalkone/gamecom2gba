"""Compare cartridge enemy drawings with the production GBA OBJ renderer.

No images or extracted data are retained. The host compiles the current drawing
functions from street.c; original graphics are read only after whitelist checks.
"""
import argparse
import ctypes as c
import os
from pathlib import Path
import struct
import subprocess
from capture import ROOT,HERE,SHA256,unpack,staging_directory


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom',type=Path,required=True)
    args=parser.parse_args()
    gba=args.rom.read_bytes()
    header=gba.index(struct.pack('<II',44,44+32+19200))
    dw=lambda data,pos:struct.unpack_from('<I',data,pos)[0]
    word=lambda data,pos:int.from_bytes(data[pos:pos+2],'big')
    at=lambda bank,address:bank*8192+(address&8191)
    assets=gba[header+dw(gba,header+24):header+dw(gba,header+28)]
    source=(ROOT/'gba/resident-evil-2/street.c').read_text()
    chunks=(source[:source.index('static void snap_walk')],
            source[source.index('static uint32_t word'):source.index('static const uint8_t *room_entry')],
            source[source.index('static int cached_chunk'):source.index('static void paint')])
    tiger=Path(os.environ['LOCALAPPDATA'])/'Programs/Tigerbyte/src'
    with staging_directory(ROOT/'build/resident-evil-2') as stage:
        (stage/'draw.h').write_text(''.join(chunks))
        host=stage/'enemy_frames.c';host.write_bytes((HERE/'enemy_frames.c').read_bytes())
        files=[]
        for path,algorithm,digest,name in (
            ('resident-evil-2/Resident Evil 2 (USA).zip','sha256',SHA256,'cart'),
            ('[BIOS] Tiger Game.com (USA) (Internal).zip','sha1','03368237e8fed4a8724f3b4a1596cf4b17c96d33','internal'),
            ('[BIOS] Tiger Game.com (USA) (External).zip','sha1','97f782e72d738f4d7b861363266bf46b438d9b50','external')):
            raw=stage/name;unpack(ROOT/'originals'/path,algorithm,digest,raw);files.append(raw.read_bytes())
        rom,internal,external=files
        dll=stage/'frames.dll'
        subprocess.run(['zig','cc','-O2','-shared','-I',tiger,'-I',ROOT/'gba/resident-evil-2',host,
                        tiger/'cpu/sm8521.c',tiger/'sys/gcbus.c',tiger/'sys/ppu.c','-o',dll],check=True,
                       env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(ROOT/'build/zig-cache')))
        lib=c.CDLL(str(dll));lib.boot(rom,internal,external)
        ref=c.create_string_buffer(32000);native=c.create_string_buffer(32000)
        count=0
        try:
            for kind,actions in ((1,87),(3,87),(7,10),(8,18),(9,16),(10,38),(11,8),(12,20),(13,10)):
                for action in range(actions):
                    for lane in range(3):
                        seq=dw(assets,dw(assets,0)+4*(((kind-1)*168+action)*3+lane))
                        if not seq:continue
                        directory=word(rom,at(0x21,0x6821+2*kind))
                        rec=at(0x21,word(rom,at(0x21,directory+2*action))+3*lane)
                        original=at(rom[rec],word(rom,rec+1))
                        for frame in range(dw(assets,seq)):
                            if rom[original+4*frame] in (129,130):continue
                            for x in (100,5,195,220):
                                y=(155,123,97)[lane]
                                assert not lib.original(kind,lane,action,frame,x,y,4,ref)
                                lib.native(assets,kind,lane,action,frame,x,y,4,native)
                                assert ref.raw==native.raw,(kind,lane,action,frame,x)
                            count+=1
            print(count,'enemy poses matched at center and three edge positions',flush=True)
        finally:
            import _ctypes
            _ctypes.FreeLibrary(lib._handle)


if __name__=='__main__':main()
