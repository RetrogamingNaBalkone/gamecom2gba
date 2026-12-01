"""Compare native final-boss movement decisions with the cartridge, including
the different-plane close-range retreat missing from the recorded campaign.
"""
import ctypes as c
import hashlib
import os
from pathlib import Path
import subprocess
import zipfile
from capture import ROOT,HERE,SHA256,staging_directory


def main():
    with zipfile.ZipFile(ROOT/'originals/resident-evil-2/Resident Evil 2 (USA).zip') as z:
        rom=z.read(next(n for n in z.namelist() if n.lower().endswith('.tgc')))
    assert hashlib.sha256(rom).hexdigest()==SHA256
    src=Path(os.environ['LOCALAPPDATA'])/'Programs/Tigerbyte/src'
    gba=ROOT/'gba/resident-evil-2'
    with staging_directory(ROOT/'build/resident-evil-2') as stage:
        dll=stage/'final-boss.dll'
        subprocess.run(['zig','cc','-O2','-shared','-Wl,--export-all-symbols','-I',src,'-I',gba,
                        HERE/'final_boss_compare.c',gba/'special.c',src/'cpu/sm8521.c',
                        src/'cpu/sm8521_disasm.c','-o',dll],check=True,
                       env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(ROOT/'build/zig-cache')))
        lib=c.CDLL(str(dll));lib.setup(rom)
        lib.original.restype=lib.native.restype=c.POINTER(c.c_uint8)
        count=0
        try:
            for px,bx in [(61,75),(61,99),(61,103),(139,125),(139,101),(139,97),
                          (50,195),(190,5),(100,220),(20,160),(100,100),(95,135),
                          (95,136),(105,65),(105,64)]:
                for pd in range(3):
                    for bd in range(3):
                        for face in (2,6):
                            for action in (0,1,2,3,8,9,12,13,18,19):
                                for active in (0,64):
                                    for roll in (25,30,87,149):
                                        s=bytearray(0x29c);s[0xc7]=active
                                        s[0x208:0x20a]=bytes((4,107))
                                        s[0x217:0x21e]=bytes((12,(face<<4)|bd,bx,(155,123,97)[bd],action,0,125))
                                        s[0x232:0x239]=bytes((2,pd,px,(155,123,97)[pd],0,0,80))
                                        p=lib.original(bytes(s),roll)
                                        assert p,('Original trapped',px,bx,pd,bd,face,action,active,roll)
                                        old=bytes(p[:0x29c]);new=bytes(lib.native(bytes(s),roll)[:0x29c])
                                        expected=old[0x218:0x21d];actual=new[0x218:0x21d]
                                        assert expected==actual,(px,bx,pd,bd,face,action,active,roll,
                                                                 expected.hex(),actual.hex(),hex(old[0xc7]))
                                        assert lib.random_calls_match(),('RNG calls',px,bx,pd,bd,active,roll)
                                        count+=1
            print(count,'final-boss decisions matched the cartridge',flush=True)
            lib.native_hit.restype=c.POINTER(c.c_uint8);count=0
            for hp in range(1,126):
                for face in (2,6):
                    for weapon in range(3):
                        s=bytearray(0x29c);s[0xc5]=1;s[0x239]=weapon
                        s[0x217:0x21e]=bytes((12,face*16+1,100,123,0,0,hp))
                        s[0x233:0x239]=bytes((0,60,155,0,0,100))
                        original=lib.original(bytes(s),25);assert original
                        native=lib.native_hit(bytes(s))
                        assert bytes(original[0x21b:0x21e])==bytes(native[0x21b:0x21e]),('boss hit',hp,face,weapon,bytes(original[0x21b:0x21e]).hex(),bytes(native[0x21b:0x21e]).hex())
                        count+=1
            print(count,'final-boss weapon damage and recoil/death poses matched the cartridge',flush=True)
        finally:
            import _ctypes
            _ctypes.FreeLibrary(lib._handle)


if __name__=='__main__':main()
