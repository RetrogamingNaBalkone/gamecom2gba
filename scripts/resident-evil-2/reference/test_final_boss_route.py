"""Regress the stationary front-plane exploit on mGBA and Tigerbyte.

A cartridge typewriter save is created through ordinary input, then its room
is changed to the arena approach. Both engines cold-load it and enter normally.
Only the bounded combat fixture sets actor positions and clears pending attacks.
Subsequent aiming and firing use buttons; game code and health are not patched.
"""
import argparse
import csv
import ctypes as c
import os
from pathlib import Path
import struct
import subprocess
import sys
from capture import ROOT,HERE,staging_directory
from test_gameplay import Progress,render,patch_record,A,B,R,DOWN,UP
from test_gameplay import first_checkpoint,SELECT,LEFT,RIGHT


def recorded_fight(core,rom):
    save,previous=first_checkpoint(core,rom)
    progress=Progress(previous[0x262:0x269])
    buttons={'A':A,'B':B,'R':R,'UP':UP,'DOWN':DOWN,'LEFT':LEFT,'RIGHT':RIGHT,'SELECT':SELECT}
    spans=[];stop=0
    for line in (HERE/'boss-stationary-gba.txt').read_text().splitlines():
        fields=line.partition('#')[0].split()
        if fields:
            stop+=int(fields[0]);spans.append((stop,tuple(buttons[k] for k in fields[1:])))
    index=0;rows=[]
    def control(frame,memory):
        nonlocal index
        if frame>2250:
            s=progress.read(memory)
            if s and s[0x208:0x20a]==bytes((4,107)):
                rows.append((frame,s[0x238],s[0x21d]))
                if not s[0x238] or not s[0x21d]:return None
        while index<len(spans) and frame>=spans[index][0]:index+=1
        return spans[index][1] if index<len(spans) else ()
    render(core,rom,save=save,controller=control,final_frame=stop+100)
    assert rows and rows[0][2]==125,'Recorded route did not enter the full-health final encounter'
    return rows


def native(core,rom,checkpoint):
    nv=checkpoint.read_bytes()
    save=bytearray(131072);save[:5]=bytes((165,82,50,1,0))
    save[5:57]=nv[0x1c80:0x1c9f]+nv[0x1ca3:0x1cb8]
    value=2166136261
    for byte in save[1:57]:value=((value^byte)*16777619)&0xffffffff
    struct.pack_into('<I',save,57,value)
    progress=Progress(bytes.fromhex('01 03 07 0b 00 00 01'))
    rows=[];placed=False
    def observe(frame,memory):
        nonlocal placed
        if frame<2250:return
        s=progress.read(memory)
        if not s:return
        if frame==2350:
            assert s[0x208:0x20a]==bytes((4,107)) and s[0x217]==12,s[0x208:0x239].hex()
            pd=s[0x233]&15;bd=s[0x218]&15
            patch_record(memory,(2,s[0x233]>>4,pd,s[0x236],s[0x237],s[0x234],s[0x235],s[0x238]),
                         (2,0,0,0,0,61,155,80,0,0))
            patch_record(memory,(12,s[0x218]>>4,bd,s[0x21b],s[0x21c],s[0x219],s[0x21a],s[0x21d]),
                         (12,6,1,3,0,75,123,125,0,0))
            for address in (0xc4,0xc5,0xc6,0xc7,0xd2):c.c_uint8.from_address(progress.address+address).value=0
            placed=True
        if placed and frame>=2351:
            rows.append((frame-2350,s[0x238],s[0x21d],s[0x234],s[0x219]))
    def control(frame,memory):
        if 2092<=frame<2100 or 2220<=frame<2228:return (A,)
        if 2170<=frame<2178:return (DOWN,)
        if 2295<=frame<2304:return (UP,B)
        if 2351<=frame<2355:return (R,)
        if frame>=2381:return (A,) if (frame-2381)%70<25 else ()
        return ()
    render(core,rom,save=save,controller=control,video_probe=observe,final_frame=5850)
    assert placed
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    p.add_argument('--baseline',type=Path)
    args=p.parse_args()
    core=next((Path(os.environ['LOCALAPPDATA'])/'Programs/mGBA').glob('libretro-*/mgba_libretro.dll'))
    with staging_directory(ROOT/'build/resident-evil-2') as stage:
        source=stage/'source'
        subprocess.run([sys.executable,HERE/'capture.py',HERE/'police-save.txt',source,'--nvram-out'],check=True)
        nv=bytearray((source/'original.nv').read_bytes())
        assert nv[0x1c60:0x1c63]==bytes.fromhex('1b 3a 00')
        nv[0x1c80]=4;nv[0x1c81]=101;nv[0x1c8d]=100
        checkpoint=stage/'arena.nv';checkpoint.write_bytes(nv)
        tape=stage/'fight.txt'
        tape.write_text((HERE/'load.txt').read_text()+'140 input UP B\n89 before-setup\n1 setup\n30 aim C\n'+
                        ''.join('25 shot C A\n45 aim C\n' for _ in range(50)))
        output=stage/'original'
        setup='5300:c4=00:c5=00:c6=00:c7=00:d2=00:233=00:234=3d:235=9b:236=00:237=00:238=50:218=61:219=4b:21a=7b:21b=03:21c=00:21d=7d'
        subprocess.run([sys.executable,HERE/'capture.py',tape,output,'--nvram-in',checkpoint,
                        '--state','--setup',setup],check=True)
        with (output/'trace.csv').open() as stream:states=list(csv.DictReader(stream))
        original=[]
        for row in states:
            if int(row['frame'])<5300:continue
            s=bytes.fromhex(row['ram_208_240'])
            if s[:2]!=bytes((4,107)):break
            original.append((int(row['frame'])-5300,s[0x30],s[0x15]))
        assert original and min(s[1] for s in original)<80,original
        rows=native(core,args.rom.read_bytes(),checkpoint)
        assert min(s[1] for s in rows)<80,'The stationary position is still harmless'
        print('Tigerbyte first received hit:',next(r for r in original if r[1]<80),flush=True)
        print('Tigerbyte stationary fixture:',original[-1],flush=True)
        print('mGBA first received hit:',next(r for r in rows if r[1]<80),flush=True)
        if args.baseline:
            old=recorded_fight(core,args.baseline.read_bytes())
            new=recorded_fight(core,args.rom.read_bytes())
            assert min(r[1] for r in old)==80 and old[-1][2]==0,'Baseline did not reproduce the video'
            assert min(r[1] for r in new)<80,'The recorded no-damage exploit still works'
            print('Recorded fight: baseline finished at',old[-1],'; candidate ended at',new[-1],flush=True)


if __name__=='__main__':main()
