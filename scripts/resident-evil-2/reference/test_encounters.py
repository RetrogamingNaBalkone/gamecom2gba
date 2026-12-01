"""Compare enemy cache and pursuit with the original Ghidra-identified handlers."""
import argparse
import ctypes as c
import hashlib
import os
from pathlib import Path
import random
import struct
import subprocess
import zipfile
from capture import ROOT,SHA256,staging_directory


def catalog(rom):
    def byte(a): return rom[0x6c000+a-0x8000]
    def word(a): return byte(a)*256+byte(a+1)
    out=bytearray(36)
    for area,count in enumerate((33,76,41,43,112,78,37)):
        while len(out)%4:out.append(0)
        directory=len(out)
        struct.pack_into('<I',out,4+4*area,directory)
        out+=struct.pack('<I',count)+bytes(12*count)
        for cam in range(count):
            struct.pack_into('<I',out,directory+12+12*cam,len(out))
            p=word(word(0x8000+2*area)+2*cam)
            while byte(p)!=255:
                out+=bytes(byte(p+i) for i in range(4));p+=4
            out.append(255)
            p=word(word(0x86f8+2*area)+2*cam)
            while byte(p)!=255:
                out+=bytes(byte(p+i) for i in range(3));p+=3
            out.append(255)
    return bytes(out)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom',type=Path,required=True)
    args=parser.parse_args()
    with zipfile.ZipFile(next((ROOT/'originals/resident-evil-2').glob('*.zip'))) as z:
        rom=z.read(next(n for n in z.namelist() if n.lower().endswith('.tgc')))
    assert hashlib.sha256(rom).hexdigest()==SHA256
    assets=catalog(rom)
    src=Path(os.environ.get('TIGERBYTE_HOME',Path(os.environ['LOCALAPPDATA'])/'Programs/Tigerbyte'))/'src'
    gba=ROOT/'gba/resident-evil-2'
    with staging_directory(ROOT/'build/resident-evil-2') as stage:
        dll=stage/'encounter.dll'
        subprocess.run(['zig','cc','-O2','-shared','-Wl,--export-all-symbols','-I',src,'-I',gba,
                        Path(__file__).with_name('encounter_compare.c'),gba/'encounter.c',gba/'progress.c',gba/'campaign.c',gba/'puzzle.c',gba/'combat.c',
                        src/'cpu/sm8521.c',src/'cpu/sm8521_disasm.c','-o',dll],check=True,
                       env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(ROOT/'build/zig-cache')))
        lib=c.CDLL(str(dll))
        for name in ('original','native'):
            getattr(lib,name).restype=c.POINTER(c.c_uint8)
        lib.setup(rom,assets)
        image=args.rom.read_bytes()
        header=image.index(struct.pack('<II',44,44+32+19200))
        offset=header+struct.unpack_from('<I',image,header+24)[0]
        native_assets=image[offset:]
        checked=0
        def entry(blob,area,cam):
            directory=struct.unpack_from('<I',blob,4+4*area)[0]
            ptr=struct.unpack_from('<I',blob,directory+12+12*cam)[0]
            if not ptr:return None
            end=ptr
            while blob[end]!=255:end+=4
            end+=1
            while blob[end]!=255:end+=3
            return blob[ptr:end+1]
        for area,count in enumerate((33,76,41,43,112,78,37)):
            for cam in range(count):
                if area==6 and 19<=cam<=22:continue
                assert entry(native_assets,area,cam)==entry(assets,area,cam),(area,cam)
                checked+=1
        print(checked,'production encounter and pursuit lists matched the cartridge',flush=True)
        camdata=image[image.index(b'CAM1'):]
        lib.setup_campaign(camdata)
        rng=random.Random(0x4e51)
        cases=0
        try:
            for op in (0,1,2):
                for trial in range(3000):
                    s=bytearray(0x29c)
                    area=rng.randrange(7);cam=rng.randrange((33,76,41,43,112,78,37)[area])
                    s[0x208:0x20a]=bytes((area,cam))
                    s[0x210]=rng.choice((0,2))
                    s[0xc2]=rng.choice((0,32,64,128))
                    s[0x233:0x239]=bytes((rng.choice((0,2,4,6))*16+rng.randrange(3),rng.randrange(200),155,4,0,100))
                    for i in range(3):
                        kind=rng.choice((0,1,3,7,8,9,10,12,13));depth=rng.randrange(3)
                        s[0x217+9*i:0x220+9*i]=bytes((kind,rng.choice((0,2,4,6))*16+depth,rng.randrange(200),(155,123,97)[depth],0,0,rng.choice((0,7,100)),0,4))
                    for i in range(6):
                        s[0x23b+4*i:0x23f+4*i]=bytes((rng.choice((0,1,3,7,8,9,10,13)),rng.choice((0,2,4,6))*16+rng.randrange(3),rng.randrange(200),rng.choice((0,7,100))))
                    s[0x253:0x259]=bytes([255]*6)
                    s[0x25b:0x260]=bytes((rng.randrange((33,76,41,43,112,78,37)[area]),cam if trial%3==0 else 255,3,0x23,cam))
                    if trial%3==1:s[0x25b]=cam
                    roll=100 if op==2 else rng.randrange(4)
                    p=lib.original(bytes(s),op,roll)
                    assert p,('original did not return',op,trial)
                    original=bytes(p[:0x29c]);native=bytes(lib.native(bytes(s),op,roll)[:0x29c])
                    # Scratch CPU registers/flags are outside the game records.
                    differences=[(hex(i),original[i],native[i]) for i in range(0x217,0x260) if original[i]!=native[i]]
                    assert not differences,(op,trial,area,cam,differences, s[0x217:0x260].hex(),bytes((c.c_ubyte*64).in_dll(lib,"debug")).hex())
                    debug=(c.c_ubyte*64).in_dll(lib,'debug')
                    assert debug[36]==debug[37],('RNG call count',op,trial,debug[36],debug[37])
                    cases+=1
                print(op,':',cases,'cartridge states matched',flush=True)
            pursuits=0
            for area,count in enumerate((33,76,41,43,112,78,37)):
                for cam in range(count):
                    row=entry(assets,area,cam);pos=0
                    while row[pos]!=255:pos+=4
                    pos+=1
                    while row[pos]!=255:
                        previous=row[pos];pos+=3
                        for kind in (1,3,7,13):
                            for slots in (0,2,3):
                                for roll in (99,100):
                                    state=bytearray(0x29c)
                                    state[0x208:0x20a]=bytes((area,cam))
                                    state[0x233:0x239]=bytes((0x62,100,97,6,0,100))
                                    state[0x23b:0x23f]=bytes((kind,0,75,7))
                                    state[0x253:0x259]=bytes([255]*6)
                                    state[0x25b:0x260]=bytes((previous,255,slots,0x11,cam))
                                    for slot in range(slots):
                                        state[0x217+9*slot:0x220+9*slot]=bytes((1,0x21,60+slot*30,123,0,0,25,0,4))
                                    original=bytes(lib.original(bytes(state),2,roll)[:0x29c])
                                    native=bytes(lib.native(bytes(state),2,roll)[:0x29c])
                                    assert original[0x217:0x260]==native[0x217:0x260],(area,cam,previous,kind,slots,roll)
                                    debug=(c.c_ubyte*64).in_dll(lib,'debug')
                                    assert debug[36]==debug[37],('pursuit RNG',area,cam,previous,kind,slots,roll)
                                    pursuits+=1
            print(pursuits,'linked pursuit cases matched, including full rooms and failed random rolls',flush=True)
            walls=0
            for cam in range(33):
                for lane in range(3):
                    for x in range(1,200):
                        for facing,dx in ((2,4),(6,-4),(2,-4),(6,4)):
                            state=bytearray(0x29c)
                            state[0x209]=cam;state[0x210]=facing;state[0x211]=dx&255
                            state[0x217:0x21b]=bytes((1,lane,x,(155,123,97)[lane]))
                            assert lib.original(bytes(state),4,0)
                            expected=(c.c_ubyte*64).in_dll(lib,'debug')[33]
                            assert expected==lib.native_blocked(bytes(state)),(cam,lane,x,facing,dx)
                            walls+=1
            print(walls,'street movement states matched bank 24, including recoil and barrels',flush=True)
            depth_steps=0
            for cam in range(33):
                for source,target in ((0,1),(1,0),(1,2),(2,1)):
                    for x in range(1,200):
                        state=bytearray(0x29c);state[0x209]=cam
                        state[0x210]=0 if target>source else 4
                        state[0x212]=((155,123,97)[target]-(155,123,97)[source])&255
                        state[0x217:0x21b]=bytes((1,target,x,(155,123,97)[source]))
                        assert lib.original(bytes(state),4,0)
                        expected=(c.c_ubyte*64).in_dll(lib,'debug')[33]
                        assert expected==lib.native_blocked(bytes(state)),(cam,source,target,x)
                        depth_steps+=1
            print(depth_steps,'street depth-step collision checks matched bank 24',flush=True)
            grabs=0
            for pd in range(3):
                for ed in range(3):
                    for left in (False,True):
                        state=bytearray(0x29c);state[0xc5]=8;state[0xc6]=64 if left else 0
                        state[0x217:0x220]=bytes((1,(2 if left else 6)*16+ed,75,(155,123,97)[ed],0x24,0,100,0,4))
                        state[0x233:0x239]=bytes((0x60+pd,100 if left else 50,(155,123,97)[pd],6,0,100))
                        original=bytes(lib.original(bytes(state),3,0)[:0x29c])
                        native=bytes(lib.native(bytes(state),3,0)[:0x29c])
                        assert original[0x233:0x238]==native[0x233:0x238],(pd,ed,left,original[0x233:0x238],native[0x233:0x238])
                        grabs+=1
            print(grabs,'grab placements and own-plane poses matched bank 23',flush=True)
            for pd in range(3):
                for ed in range(3):
                    for sector in range(4):
                        state=bytearray(0x29c);state[0xc5]=8;state[0xc6]=sector<<6
                        state[0x217:0x220]=bytes((1,0x20+ed,75,(155,123,97)[ed],0x24,0,100,0,4))
                        state[0x233:0x239]=bytes((0x60+pd,100,(155,123,97)[pd],6,0,100))
                        original=bytes(lib.original(bytes(state),3,0)[:0x29c])
                        native=bytes(lib.native(bytes(state),3,0)[:0x29c])
                        assert original[0x233:0x238]==native[0x233:0x238],('sector pose',pd,ed,sector,original[0x233:0x238].hex(),native[0x233:0x238].hex())
            print('All four cross-plane grab sectors matched bank 23',flush=True)
            count=0
            for kind in (10,11):
                for pd in range(3):
                    for ed in range(3):
                        for face in (2,6):
                            for ex in (5,75,195):
                                state=bytearray(0x29c);state[0xc5]=8
                                state[0x217:0x220]=bytes((kind,face*16+ed,ex,(155,123,97)[ed],0,0,110,0,4))
                                state[0x233:0x239]=bytes((0x60+pd,100,(155,123,97)[pd],6,0,100))
                                original=bytes(lib.original(bytes(state),3,0)[:0x29c])
                                native=bytes(lib.native(bytes(state),3,0)[:0x29c])
                                assert original[0x233:0x238]==native[0x233:0x238],('licker pose',kind,pd,ed,face,ex,original[0x233:0x238].hex(),native[0x233:0x238].hex())
                                count+=1
            print(count,'licker body/tongue grab placements matched bank 23',flush=True)
        finally:
            import _ctypes
            _ctypes.FreeLibrary(lib._handle)

if __name__=='__main__':main()
