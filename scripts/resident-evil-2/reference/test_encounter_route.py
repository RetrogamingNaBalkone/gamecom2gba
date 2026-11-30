"""Cold boots, ordinary menus/controls, then waits for the first street pursuer."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
from capture import ROOT,HERE,SHA256,staging_directory,unpack,decode_tape
from test_gameplay import Progress,render,A,B,RIGHT,UP,DOWN


def steer(state,frame=0):
    if not state[0x235]:return (A,) if frame%60<8 else ()
    if state[0x209]==1:return ()
    if (state[0x233]&15)<2:return (DOWN,)
    if 0x6a<=state[0x236]<=0x6d and state[0x237]:return ()
    facing=state[0x233]>>4
    return (UP,B) if facing==6 else (RIGHT,)


def check(state,events,frame):
    if state[0x209]!=1:return False
    if 'entry' not in events:
        events['entry']=frame
        events['cache']=tuple(state[0x23b:0x23f])
        assert events['cache'][0]==1 and events['cache'][3]==25,events
    enemies=[tuple(state[0x217+9*i:0x220+9*i]) for i in range(3)]
    for actor in enemies:
        if actor[0]==1 and actor[6]==25:
            assert state[0x23b]==0,(frame,'duplicated pursuer')
            events['follow']=frame
            events['actor']=actor[:7]
            return True
    return False


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    args=p.parse_args()
    src=Path(os.environ.get('TIGERBYTE_HOME',Path(os.environ['LOCALAPPDATA'])/'Programs/Tigerbyte'))/'src'
    with staging_directory(ROOT/'build/resident-evil-2') as stage:
        executable=stage/'route.exe'
        subprocess.run(['zig','cc','-O2','-I',src,HERE/'encounter_route.c',
                        *sorted((src/'cpu').glob('*.c')),*sorted((src/'sys').glob('*.c')),
                        '-o',executable],check=True,
                       env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(ROOT/'build/zig-cache')))
        paths=[]
        for role,digest in (('Internal','03368237e8fed4a8724f3b4a1596cf4b17c96d33'),
                            ('External','97f782e72d738f4d7b861363266bf46b438d9b50')):
            path=stage/(role+'.bin')
            unpack(ROOT/'originals'/f'[BIOS] Tiger Game.com (USA) ({role}).zip','sha1',digest,path)
            paths.append(path)
        path=stage/'cart.tgc'
        unpack(ROOT/'originals/resident-evil-2/Resident Evil 2 (USA).zip','sha256',SHA256,path)
        paths.append(path)
        from capture import KEYS
        process=subprocess.Popen([executable,*paths],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        def advance(row):
            process.stdin.write((row+'\n').encode());process.stdin.flush()
            state=process.stdout.read(0x29c)
            assert len(state)==0x29c,process.poll()
            return state
        try:
            tape,_=decode_tape(HERE/'start.txt')
            frame=0
            for row in tape.decode().splitlines()[:12]:
                state=advance(row);frame+=int(row.split()[0])
            original={}
            for frame in range(frame+1,12000):
                ports=[255]*3
                for key in steer(state,frame):
                    port,mask={A:(0,128),RIGHT:(0,8),UP:(0,1),DOWN:(0,2),B:(1,1)}[key]
                    ports[port]&=~mask
                state=advance(f"1 {ports[0]:x} {ports[1]:x} {ports[2]:x} -1 0")
                if check(state,original,frame):break
            assert 'follow' in original,(original,state[0x208:0x260].hex())
            print('Tigerbyte ordinary-input route:',original,flush=True)
        finally:
            process.stdin.close();process.stdout.close()
            if process.poll() is None:process.terminate()
            process.wait()
    core=next((Path(os.environ['LOCALAPPDATA'])/'Programs/mGBA').glob('libretro-*/mgba_libretro.dll'))
    progress=Progress(bytes.fromhex('01 03 07 00 00 00 01'));native={}
    def controls(frame,memory):
        if frame<2244:
            return (A,) if 2092<=frame<2100 or 2197<=frame<2200 else ()
        state=progress.read(memory)
        if check(state,native,frame):return None
        return steer(state)
    rom=args.rom.read_bytes()
    render(core,rom,controller=controls,final_frame=9000)
    assert 'follow' in native,native
    assert (original['cache'][0],original['cache'][3])==(native['cache'][0],native['cache'][3])
    # The first observed original picture can include one enemy pose update.
    assert original['actor'][0:2]==native['actor'][0:2]
    print('mGBA ordinary-input route:',native)
    print('GBA SHA-256',hashlib.sha256(rom).hexdigest())

if __name__=='__main__':main()
