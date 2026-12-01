"""Compare dog/Licker idle attacks and controlled lethal shots in both engines.

A typewriter save is created normally. Controlled save copies change only the
approach room, bag/ammunition and encounter flags. Both engines cold-load the
same fields and enter normally. Combat then uses buttons, without HP/RAM edits.
--lethal sets only the enemy's HP to one shotgun hit after verifying its full
spawn HP. It isolates the last hit/death animation from the separate full-HP
damage matrix. --fight is a diagnostic bot, not an outcome-equivalence gate.
Only --evidence retains bounded images and state-change events.
"""
import argparse
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from capture import ROOT,HERE,SHA256,unpack,decode_tape,png,KEYS,staging_directory
from test_gameplay import render,Progress,patch_record,A,B,R,DOWN,UP,LEFT,RIGHT,unpack_colors
from test_port import PALETTE

NAMES={A:'A',B:'B',R:'C',UP:'UP',DOWN:'DOWN',LEFT:'LEFT',RIGHT:'RIGHT'}


class Fight:
    def __init__(self,kind,idle=False,entry_delay=0,native=False):
        self.kind=kind;self.idle=idle;self.found=None;self.frame=0
        self.standing=None;self.death_at=None
        self.entry_delay=entry_delay
        self.native=native
        self.events=[];self.last=None;self.pushed=False;self.escape=None
        self.killed=False
        self.encounter_room=None

    def controls(self,s):
        self.frame+=1
        state=[list(s[0x208:0x20a]),list(s[0x233:0x239]),
               [list(s[0x217+9*i:0x220+9*i]) for i in range(3)],
               [*s[0xd7:0xdb],s[0xa8]&1,s[0x112],s[0x215]]]
        if self.last!=state:self.events.append([self.frame,state]);self.last=state
        if self.found is None:
            if state[2][0][0]==self.kind:
                self.found=self.frame;self.encounter_room=state[0]
            else:return (UP,B) if self.frame>self.entry_delay else ()
        if state[0]!=self.encounter_room:return None
        if not s[0x238] or self.frame-self.found>7000:return None
        if not s[0x21d]:
            self.killed=True
            if self.death_at is None:self.death_at=self.frame
            return () if self.frame-self.death_at<300 else None
        if self.idle:return () if self.frame-self.found<1800 else None
        action=s[0x236];face,plane=divmod(s[0x233],16)
        if 0x6e<=action<=0x75:
            if self.kind==9:return () if self.native else (R,)
            if action>=0x72:
                if self.escape is None:self.escape=self.frame
                return (R,) if (self.frame-self.escape)%30<20 else ()
            return ()
        if 0x76<=action<=0x79:self.escape=None;return ()
        enemy=s[0x218]&15
        desired=enemy
        if plane!=desired:
            target=0 if plane<desired else 4
            if face!=target:return (RIGHT if (target-face)%8<=4 else LEFT,)
            return (UP,)
        target=2 if s[0x219]>s[0x234] else 6
        if face!=target:
            self.standing=None
            turn=RIGHT if (target-face)%8<=4 else LEFT
            return (R,turn) if not self.native and action>=0x18 else (turn,)
        if not self.native:return (R,A) if 0x28<=action<0x30 else (R,)
        if action>=0x18:self.standing=None
        if 0x28<=action<0x30:return (A,)
        if action<0x18:
            if self.standing is None:self.standing=self.frame
            return (R,) if (self.frame-self.standing)%80 in range(25,45) else ()
        return ()


def sram(nv):
    save=bytearray(131072);save[:5]=bytes((165,82,50,1,0))
    save[5:57]=nv[0x1c80:0x1c9f]+nv[0x1ca3:0x1cb8]
    checksum=2166136261
    for byte in save[1:57]:checksum=((checksum^byte)*16777619)&0xffffffff
    struct.pack_into('<I',save,57,checksum)
    return save


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom',type=Path,required=True)
    parser.add_argument('--evidence',type=Path)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--idle',action='store_true')
    modes.add_argument('--fight',action='store_true')
    modes.add_argument('--lethal',action='store_true')
    parser.add_argument('--entry-delay',type=int,default=0,help='neutral LCD periods before entering the encounter')
    parser.add_argument('--kind',type=int,choices=(9,10),action='append')
    parser.add_argument('--checkpoint',type=Path,help='reuse an explicitly retained original typewriter fixture')
    args=parser.parse_args()
    args.idle=not (args.fight or args.lethal)
    if args.evidence:args.evidence.mkdir(parents=True,exist_ok=True)
    src=Path(os.environ['LOCALAPPDATA'])/'Programs/Tigerbyte/src'
    core=next((Path(os.environ['LOCALAPPDATA'])/'Programs/mGBA').glob('libretro-*/mgba_libretro.dll'))
    rom=args.rom.read_bytes();results={}
    with staging_directory(ROOT/'build/resident-evil-2') as stage:
        if args.checkpoint:base=args.checkpoint.read_bytes()
        else:
            output=stage/'source'
            subprocess.run([sys.executable,HERE/'capture.py',HERE/'police-save.txt',output,'--nvram-out'],check=True,stdout=subprocess.DEVNULL)
            base=(output/'original.nv').read_bytes()
        assert len(base)==8192 and base[0x1c60:0x1c63]==bytes.fromhex('1b 3a 00') and base[0x1ca0:0x1ca3]==bytes.fromhex('1b 3b 01')
        dll=stage/'routes.dll'
        subprocess.run(['zig','cc','-O2','-shared','-Wl,--export-all-symbols','-I',src,HERE/'zombie_route.c',
                        *sorted((src/'cpu').glob('*.c')),*sorted((src/'sys').glob('*.c')),'-o',dll],check=True,
                       env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(ROOT/'build/zig-cache')))
        paths=[]
        for role,digest in (('Internal','03368237e8fed4a8724f3b4a1596cf4b17c96d33'),('External','97f782e72d738f4d7b861363266bf46b438d9b50')):
            path=stage/(role+'.bin');unpack(ROOT/'originals'/f'[BIOS] Tiger Game.com (USA) ({role}).zip','sha1',digest,path);paths.append(str(path).encode())
        path=stage/'cart.tgc';unpack(ROOT/'originals/resident-evil-2/Resident Evil 2 (USA).zip','sha256',SHA256,path);paths.append(str(path).encode())
        lib=c.CDLL(str(dll));lib.zombie_input.restype=lib.zombie_picture.restype=c.POINTER(c.c_uint8)
        lib.zombie_timing.restype=c.POINTER(c.c_uint32)
        lib.zombie_sound_timing.restype=c.POINTER(c.c_uint32)
        assert lib.zombie_boot(*paths)
        try:
            for kind,area,cam in ((9,5,0x38),(10,3,9)):
                if args.kind and kind not in args.kind:continue
                # gcsystem_reset resets only the CPU. Reinitialize the bus and
                # timers as well, matching each fresh mGBA cold boot.
                assert lib.zombie_boot(*paths)
                nv=bytearray(base);nv[0x1c80:0x1c82]=bytes((area,cam));nv[0x1c8d]=100
                nv[0x1c8e:0x1c95]=bytes((1,2,7,16,0,0,2))
                nv[0x1ca8:0x1cab]=bytes((45,100,5))
                nv[0x1cad:0x1cb3]=bytes([255])*6
                if args.evidence:(args.evidence/f'{kind}-fixture.nv').write_bytes(nv)
                lib.zombie_nvram(bytes(nv));tape,_=decode_tape(HERE/'load.txt')
                for line in tape.decode().splitlines():
                    n,a,b,d,col,row=line.split();state=lib.zombie_input(int(n),int(a,16),int(b,16),int(d,16),int(col),int(row));assert state
                fight=Fight(kind,args.idle,args.entry_delay)
                lib.zombie_timing_start()
                full_hp=80 if kind==9 else 110
                lethal_hp=20 if kind==9 else 10
                for _ in range(10000):
                    s=bytes(state[:0x29c])
                    if args.lethal and fight.found is None and s[0x217]==kind:
                        assert s[0x21d]==full_hp
                        state[0x21d]=lethal_hp
                    keys=fight.controls(s)
                    if keys is None:break
                    ports=[255]*3
                    for key in keys:port,mask=KEYS[NAMES[key]];ports[port]&=~mask
                    state=lib.zombie_input(1,*ports,-1,0);assert state
                    if args.evidence and fight.found is not None and fight.frame-fight.found in (120,240,480,960):
                        (args.evidence/f'{kind}-original-{fight.frame-fight.found}.png').write_bytes(png(bytes(lib.zombie_picture()[:32000])))
                original=fight
                if args.evidence:
                    rows=[list(lib.zombie_timing()[12*i:12*i+12]) for i in range(lib.zombie_timing_count())]
                    (args.evidence/f'{kind}-original-ticks.json').write_text(json.dumps(rows))
                    sounds=[list(lib.zombie_sound_timing()[7*i:7*i+7]) for i in range(lib.zombie_sound_count())]
                    (args.evidence/f'{kind}-original-sounds.json').write_text(json.dumps(sounds))
                if args.evidence:(args.evidence/f'{kind}-original-end.png').write_bytes(png(bytes(lib.zombie_picture()[:32000])))
                fight=Fight(kind,args.idle,args.entry_delay,native=True);progress=Progress(bytes((1,2,7,16,0,0,2)));last=None
                def controls(frame,memory):
                    if 2092<=frame<2100 or 2220<=frame<2228:return (A,)
                    if 2170<=frame<2178:return (DOWN,)
                    if frame<2290:return ()
                    state=progress.read(memory);assert state
                    if args.lethal and fight.found is None and state[0x217]==kind:
                        assert state[0x21d]==full_hp
                        actor=(kind,state[0x218]>>4,state[0x218]&15,state[0x21b],state[0x21c],state[0x219],state[0x21a],state[0x21d])
                        patch_record(memory,actor,actor[:7]+(lethal_hp,))
                    return fight.controls(state)
                def pixels(frame,ptr,pitch,step):
                    nonlocal last
                    if not args.evidence or fight.found is None:return
                    age=fight.frame-fight.found
                    ending=fight.death_at is not None and fight.frame==fight.death_at+280
                    if (age not in (120,240,480,960) and not ending) or age==last:return
                    last=age;raw=b''.join(c.string_at(ptr+y*pitch+20*step,200*step) for y in range(160))
                    for fmt in ((1,) if step==4 else (0,2)):
                        colors=unpack_colors(raw,fmt)
                        if set(colors)<=PALETTE.keys():
                            label='end' if ending else str(age)
                            (args.evidence/f'{kind}-gba-{label}.png').write_bytes(png(bytes(PALETTE[v] for v in colors)));break
                render(core,rom,save=sram(nv),controller=controls,pixel_probe=pixels,final_frame=13000)
                results[kind]={'original':original.events,'gba':fight.events}
                if args.evidence:(args.evidence/'events.json').write_text(json.dumps(results))
                for name,run in (('original',original),('gba',fight)):
                    assert run.found is not None,(kind,name,'no encounter')
                    assert run.events[next(i for i,(_,s) in enumerate(run.events) if s[2][0][0]==kind)][1][2][0][6]==(80 if kind==9 else 110)
                    for (_,state),(_,previous) in zip(run.events[1:],run.events):
                        old=previous[1][-1];new=state[1][-1]
                        if new<old:
                            allowed=(15,) if kind==9 else (5,20)
                            assert old-new in tuple(min(old,n) for n in allowed),(kind,name,'incoming damage',old,new)
                    if args.lethal:
                        assert run.killed,(kind,name,'not killed',run.last)
                        end=(12,13) if kind==9 else (4,5)
                        deaths=[s for _,s in run.events if s[0]==run.encounter_room and s[2][0][0]==kind and s[2][0][6]==0]
                        assert deaths and deaths[0][2][0][4] in ((6,7) if kind==9 else (2,3)),(kind,name,'lethal pose')
                        assert any(s[0]==run.encounter_room and s[2][0][0]==kind and s[2][0][6]==0 and s[2][0][4] in end for _,s in run.events),(kind,name,'death animation',run.last)
                    print(kind,name,'killed',run.killed,'Leon HP',run.last[1][-1],flush=True)
        finally:
            import _ctypes
            _ctypes.FreeLibrary(lib._handle)
    if args.evidence:
        (args.evidence/'events.json').write_text(json.dumps(results))
        (args.evidence/'metadata.json').write_text(json.dumps({
            'rom_sha256':hashlib.sha256(rom).hexdigest(),'cartridge_sha256':SHA256,
            'mode':'lethal' if args.lethal else 'idle' if args.idle else 'diagnostic fight',
            'entry_delay':args.entry_delay,'lethal_hp':{'9':20,'10':10} if args.lethal else None,
            'environment':{'original':'Tigerbyte','native':str(core)},
            'checks':'spawn HP, incoming damage; initial and final death poses when --lethal',
        },indent=2))


if __name__=='__main__':main()
