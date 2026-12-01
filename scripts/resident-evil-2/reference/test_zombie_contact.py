"""Differential contact sensing against Ghidra-identified bank 22:7BFF."""
import ctypes as c
import hashlib
import os
import subprocess
import zipfile
from pathlib import Path
from capture import ROOT,HERE,SHA256,staging_directory

def main():
    with zipfile.ZipFile(ROOT/'originals/resident-evil-2/Resident Evil 2 (USA).zip') as z:
        rom=z.read(next(n for n in z.namelist() if n.lower().endswith('.tgc')))
    assert hashlib.sha256(rom).hexdigest()==SHA256
    src=Path(os.environ['LOCALAPPDATA'])/'Programs/Tigerbyte/src';gba=ROOT/'gba/resident-evil-2'
    with staging_directory(ROOT/'build/resident-evil-2') as stage:
        source=(gba/'street.c').read_text()
        (stage/'wound.h').write_text(source[source.index('static void wound'):source.index('static void hit_enemy')])
        dll=stage/'contact.dll'
        subprocess.run(['zig','cc','-O2','-shared','-DRE2_TEST_WOUND','-Wl,--export-all-symbols','-I',src,'-I',gba,'-I',stage,
                        HERE/'zombie_contact_compare.c',gba/'combat.c',gba/'progress.c',src/'cpu/sm8521.c',src/'cpu/sm8521_disasm.c','-o',dll],
                       check=True,env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(ROOT/'build/zig-cache')))
        lib=c.CDLL(str(dll));lib.setup(rom);lib.original.restype=lib.native.restype=c.POINTER(c.c_uint8)
        count=0
        try:
            for px in (40,100,160):
                for ex in (5,20,40,65,66,73,80,85,90,95,100,105,110,115,120,127,134,135,160,195):
                    for pd in range(3):
                        for ed in range(3):
                            for face in (0,2,4,6):
                                for action in (0,5,14,15,21,36):
                                    for step in (0,1,3):
                                        for roll in (0,45):
                                            s=bytearray(0x29c)
                                            s[0x217:0x21e]=bytes((1,face*16+ed,ex,(155,123,97)[ed],action,0,25))
                                            s[0x233:0x239]=bytes((0x40+pd,px,(155,123,97)[pd],0x6d if step else 4,step,100))
                                            p=lib.original(bytes(s),roll);assert p
                                            a=bytes(p[:0x29c]);b=bytes(lib.native(bytes(s),roll)[:0x29c])
                                            assert bool(a[0xc5]&8)==bool(b[0xc5]&8),(px,ex,pd,ed,face,action,step,roll,a[0xc5:0xc7].hex(),b[0xc5:0xc7].hex())
                                            if a[0xc5]&8:assert a[0xc6]&192==b[0xc6]&192,('sector',px,ex,pd,ed,a[0xc6],b[0xc6])
                                            count+=1
            print(count,'zombie contact decisions matched the cartridge',flush=True)
            lib.set_entry(0x7d86);count=0
            for px in (40,100,160):
                for ex in (5,20,39,40,41,50,59,60,61,80,89,90,100,109,110,120,139,140,159,160,161,180,195):
                    for pd in range(3):
                        for ed in range(3):
                            for face in (2,6):
                                for action in (4,0x6a,0x73):
                                    for tongue in (0,11):
                                        for roll in (0,3):
                                            s=bytearray(0x29c)
                                            s[0x217:0x21e]=bytes((10,face*16+ed,ex,(155,123,97)[ed],0,0,110))
                                            s[0x233:0x239]=bytes((0x40+pd,px,(155,123,97)[pd],action,0,100))
                                            if tongue:s[0x220:0x228]=bytes((11,0x60+pd,88,(155,123,97)[pd],1,2,1,0))
                                            a=bytes(lib.original(bytes(s),roll)[:0x29c]);b=bytes(lib.native(bytes(s),roll)[:0x29c])
                                            for start,end in ((0xc4,0xc7),(0xd2,0xd3),(0x220,0x228)):
                                                assert a[start:end]==b[start:end],('licker',px,ex,pd,ed,face,action,tongue,roll,hex(start),a[start:end].hex(),b[start:end].hex())
                                            count+=1
            print(count,'licker contact and tongue creation decisions matched the cartridge',flush=True)
            for entry,name in ((0x76cf,'dog'),(0x4fde,'tongue')):
                lib.set_entry(entry);count=0
                for px in (40,100,160):
                    for ex in range(5,196,5):
                        for pd in range(3):
                            for ed in range(3):
                                for face in (2,6):
                                    for action in (4,0x6a):
                                        s=bytearray(0x29c)
                                        start=0x217 if name=='dog' else 0x220
                                        s[start:start+7]=bytes((9 if name=='dog' else 11,face*16+ed,ex,(155,123,97)[ed],0,0,80))
                                        s[0x233:0x239]=bytes((pd,px,(155,123,97)[pd],action,0,100))
                                        a=bytes(lib.original(bytes(s),0)[:0x29c]);b=bytes(lib.native(bytes(s),0)[:0x29c])
                                        assert a[0xc5:0xc7]==b[0xc5:0xc7],(name,px,ex,pd,ed,face,action,a[0xc5:0xc7],b[0xc5:0xc7])
                                        count+=1
                print(count,name,'attack decisions matched the cartridge',flush=True)
            lib.set_entry(0x6ee1);count=0
            for kind in (1,3,7,8,9,10,11,12,13):
                for slot in range(3):
                    for hp in range(1,101):
                        for frame in (1,2,3):
                            s=bytearray(0x29c);s[0xc5]=8<<slot
                            s[0x217+9*slot]=kind
                            s[0x233:0x239]=bytes((0x60,100,155,0x73,frame,hp))
                            a=lib.original(bytes(s),0);assert a
                            b=lib.native(bytes(s),0)
                            assert a[0x238]==b[0x238],('damage',kind,slot,hp,frame,a[0x238],b[0x238])
                            count+=1
            print(count,'damage/frame/health cases matched bank 23',flush=True)
            count=0
            for kind,entry in ((9,0x766c),(10,0x74f9)):
                lib.set_entry(entry)
                for hp in range(1,111):
                    for face in (2,6):
                        for weapon in range(3):
                            s=bytearray(0x29c);s[0x239]=weapon
                            s[0x217:0x21e]=bytes((kind,face*16+1,75,123,0,0,hp))
                            a=lib.original(bytes(s),0);assert a
                            b=lib.native(bytes(s),0)
                            assert a[0x21b:0x21e]==b[0x21b:0x21e],('weapon',kind,hp,face,weapon,bytes(a[0x21b:0x21e]).hex(),bytes(b[0x21b:0x21e]).hex())
                            count+=1
            print(count,'dog/licker weapon damage and recoil/death poses matched bank 22',flush=True)
            lib.set_entry(0x68bc);count=0
            for hp in range(1,31):
                for pd in range(3):
                    for ed in range(3):
                        for face in (0,2,4,6):
                            for weapon in range(3):
                                for roll in (0,2):
                                    s=bytearray(0x29c);s[0x239]=weapon
                                    s[0x217:0x21e]=bytes((1,face*16+ed,75,(155,123,97)[ed],0,0,hp))
                                    s[0x233:0x239]=bytes((pd,100,(155,123,97)[pd],4,0,100))
                                    a=lib.original(bytes(s),roll);assert a
                                    b=lib.native(bytes(s),roll)
                                    for start,end in ((0xc3,0xc4),(0x218,0x219),(0x21b,0x21e)):
                                        assert bytes(a[start:end])==bytes(b[start:end]),('zombie hit',hp,pd,ed,face,weapon,roll,hex(start),bytes(a[start:end]).hex(),bytes(b[start:end]).hex())
                                    count+=1
            print(count,'zombie weapon damage, low-HP knockdowns and recoil poses matched bank 22',flush=True)
        finally:
            import _ctypes
            _ctypes.FreeLibrary(lib._handle)

if __name__=='__main__':main()
