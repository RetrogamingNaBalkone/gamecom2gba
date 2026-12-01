"""Regress tongue cadence and the cartridge's PCM-driven game clock.

Each case cold-loads a controlled typewriter fixture, enters with ordinary
buttons and leaves Leon idle. No actor, health or timer patches are used.
Frame durations allow one LCD period for independent presentation phases.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from capture import ROOT,HERE,SHA256,staging_directory


def flights(events):
    result=[];current=None
    for frame,state in events:
        tip=state[2][1]
        if tip[0]==11 and tip[6] and tip[4] in (0,1):
            if current is None:current={}
            current.setdefault(tip[5],frame)
        elif current is not None:
            if 1 in current and 2 in current:result.append(current)
            current=None
    return result


def trajectory(events):
    for (_,state),(_,previous) in zip(events[1:],events):
        old,new=previous[2][1],state[2][1]
        if old[0]!=11 or new[0]!=11 or old[4] not in (0,1):continue
        sign=1 if old[4]==1 else -1
        expected=None
        if new[6] and new[4]==old[4]:
            if old[5]==1 and new[5]==2:expected=13
            if old[5]==2 and new[5]==3:expected=10
        if old[5]==3 and not new[6] and new[4] in (4,5):expected=20
        if expected is not None:assert new[2]-old[2]==sign*expected,('Tongue motion',old,new)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom',type=Path,required=True)
    parser.add_argument('--checkpoint',type=Path)
    parser.add_argument('--evidence',type=Path)
    args=parser.parse_args()
    with staging_directory(ROOT/'build/resident-evil-2') as stage:
        checkpoint=args.checkpoint
        if checkpoint is None:
            source=stage/'source'
            subprocess.run([sys.executable,HERE/'capture.py',HERE/'police-save.txt',source,'--nvram-out'],check=True,stdout=subprocess.DEVNULL)
            checkpoint=source/'original.nv'
        output=args.evidence or stage/'cases'
        for delay in (0,20,60):
            evidence=output/str(delay)
            subprocess.run([sys.executable,HERE/'compare_enemy_fights.py','--rom',args.rom,
                            '--idle','--kind','10','--entry-delay',str(delay),
                            '--checkpoint',checkpoint,'--evidence',evidence],check=True)
            events=json.loads((evidence/'events.json').read_text())['10']
            trajectory(events['original']);trajectory(events['gba'])
            original=flights(events['original']);native=flights(events['gba'])
            assert original and native,('No measurable flight',delay)
            measured=[]
            for index in range(min(2,len(original),len(native))):
                old,new=original[index],native[index]
                for start,end in ((1,2),(2,3)):
                    if start not in old or end not in old or start not in new or end not in new:continue
                    a=old[end]-old[start];b=new[end]-new[start]
                    assert abs(a-b)<=1,('Tongue cadence',delay,index,start,end,a,b)
                    measured.append((index,start,end,a,b))
            ticks=json.loads((evidence/'10-original-ticks.json').read_text())
            pcm=[b[11]-a[11] for a,b in zip(ticks,ticks[1:])
                 if a[5] and b[5] and (b[3]-a[3])%256==11]
            assert len(pcm)>=20 and set(pcm)=={440},('Cartridge clock',delay,pcm)
            print('Entry delay',delay,'frame intervals (flight,from,to,original,GBA):',measured,
                  ';',len(pcm),'PCM game ticks each consumed exactly 440 DAC values',flush=True)
        if args.evidence:
            (output/'metadata.json').write_text(json.dumps({
                'rom_sha256':hashlib.sha256(args.rom.read_bytes()).hexdigest(),
                'cartridge_sha256':SHA256,'entry_delays':[0,20,60],
                'maximum_frame_interval_difference':1,'PCM_DAC_values_per_game_tick':440,
                'actor_health_or_timer_patches':False,'checks_passed':True,
            },indent=2))


if __name__=='__main__':main()
