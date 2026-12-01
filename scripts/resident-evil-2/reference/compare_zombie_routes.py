"""Compare ordinary-input zombie avoidance routes in Tigerbyte and mGBA.

No actor placement, HP changes or weapon cheats. Explicit --evidence retains
bounded screenshots and state-change events; default runs remove working files.
"""
import argparse
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import subprocess
from capture import ROOT,HERE,SHA256,staging_directory,unpack,decode_tape,png,KEYS
from test_gameplay import Progress,render,unpack_colors,WAYPOINTS,A,B,R,DOWN,UP,LEFT,RIGHT
from test_port import PALETTE

NAMES={A:'A',B:'B',R:'C',UP:'UP',DOWN:'DOWN',LEFT:'LEFT',RIGHT:'RIGHT'}
CASES=('wait-near','wait-middle','wait-far','pass-near-walk','pass-near-run',
       'pass-far-run','push-and-pass','walk-to-camera-0A','walk-to-barrels')


class Route:
    def __init__(self,name):
        self.name=name;self.frame=0;self.events=[];self.last=None;self.pushed=False;self.shifted=False
        self.initial=None;self.final=None;self.min_hp=100;self.grab=False
        self.rooms=[];self.max_plane=0
        self.push_start=None

    def observe(self,s):
        state=(tuple(s[0x208:0x20a]),tuple(s[0x233:0x239]),
               tuple(s[0x217:0x220]),tuple(s[0x220:0x229]),tuple(s[0x229:0x232]),
               tuple(s[0x289:0x28f]))
        if self.initial is None:self.initial=state
        self.final=state;self.min_hp=min(self.min_hp,s[0x238])
        if state[0] not in self.rooms:self.rooms.append(state[0])
        self.grab|=0x6e<=s[0x236]<=0x75
        self.pushed|=s[0x236] in (0x76,0x77)
        if state!=self.last:self.events.append((self.frame,state));self.last=state

    def controls(self,s):
        self.observe(s)
        frame=self.frame;self.frame+=1
        room=tuple(s[0x208:0x20a]);face,plane=divmod(s[0x233],16)
        x,y,action=s[0x234],s[0x235],s[0x236]
        goal=(0,13) if self.name=='walk-to-barrels' else (0,10) if self.name=='walk-to-camera-0A' else (0,1)
        if not s[0x238] or frame>= (11000 if self.name.startswith('walk-to') else 1800):return None
        if not self.name.startswith('wait') and room==goal:return None
        def turn(target):return (RIGHT if (target-face)%8<=4 else LEFT,)
        def walk(target,run=False):return turn(target) if face!=target else (UP,B) if run else (UP,)
        if self.name=='wait-near':return ()
        if self.name in ('wait-middle','wait-far','pass-far-run') and not self.shifted:
            target=1 if self.name=='wait-middle' else 2
            if plane!=target or y!=(155,123,97)[target]:
                # Down backs away while Leon remains facing the camera.
                return (DOWN,)
            self.shifted=True
        if self.name.startswith('wait'):return ()
        if self.name=='push-and-pass' and not self.pushed:
            if 0x72<=action<=0x75:
                if self.push_start is None:self.push_start=frame
                return (R,) if (frame-self.push_start)%30<20 else ()
            if 0x6e<=action<=0x71:return ()
            if action in (0x76,0x77):self.pushed=True;return ()
            return ()
        if 0x6e<=action<=0x75:
            if not self.name.startswith('walk-to') or action<0x72:return ()
            if self.push_start is None:self.push_start=frame
            return (R,) if (frame-self.push_start)%30<20 else ()
        self.push_start=None
        if action in (0x76,0x77):return ()
        if self.name.startswith('walk-to'):
            assert room in WAYPOINTS,room
            target,depth,*window=WAYPOINTS[room]
            if depth!=plane:return walk(0 if depth>plane else 4)
            if window:
                lo,hi=window
                if x<lo:return walk(2,lo-x>20)
                if x>hi:return walk(6,x-hi>20)
                return turn(target) if face!=target else (A,) if frame%24<8 else ()
            return walk(target,True)
        return walk(6,self.name!='pass-near-walk')

    def report(self):
        return dict(frames=self.frame,initial=self.initial,final=self.final,min_hp=self.min_hp,
                    grabbed=self.grab,pushed=self.pushed,rooms=self.rooms,events=self.events)


def native(core,rom,case,evidence):
    p=Progress(bytes.fromhex('01 03 07 00 00 00 01'));route=Route(case);last=None
    def controls(frame,memory):
        s=p.read(memory) if frame>=2200 else None
        if route.initial is None and (not s or not s[0x217] or s[0x235]!=155):
            return (A,) if 2092<=frame<2100 or 2197<=frame<2200 else ()
        return route.controls(s)
    def picture(frame,ptr,pitch,step):
        nonlocal last
        f=route.frame
        if not evidence or f not in (1,121,241,481,961,1441) or f==last:return
        last=f
        raw=b''.join(c.string_at(ptr+y*pitch+20*step,200*step) for y in range(160))
        for fmt in ((1,) if step==4 else (0,2)):
            colors=unpack_colors(raw,fmt)
            if set(colors)<=PALETTE.keys():
                (evidence/f'{case}-gba-{f-1:05}.png').write_bytes(png(bytes(PALETTE[v] for v in colors)));break
    render(core,rom,controller=controls,pixel_probe=picture,final_frame=15000)
    return route.report()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    p.add_argument('--evidence',type=Path)
    p.add_argument('--case',choices=CASES,action='append')
    args=p.parse_args();cases=args.case or CASES
    if args.evidence:args.evidence.mkdir(parents=True,exist_ok=True)
    core=next((Path(os.environ['LOCALAPPDATA'])/'Programs/mGBA').glob('libretro-*/mgba_libretro.dll'))
    src=Path(os.environ['LOCALAPPDATA'])/'Programs/Tigerbyte/src'
    results={};rom=args.rom.read_bytes()
    with staging_directory(ROOT/'build/resident-evil-2') as stage:
        dll=stage/'routes.dll'
        subprocess.run(['zig','cc','-O2','-shared','-Wl,--export-all-symbols','-I',src,HERE/'zombie_route.c',
                        *sorted((src/'cpu').glob('*.c')),*sorted((src/'sys').glob('*.c')),'-o',dll],check=True,
                       env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(ROOT/'build/zig-cache')))
        paths=[]
        for role,digest in [('Internal','03368237e8fed4a8724f3b4a1596cf4b17c96d33'),('External','97f782e72d738f4d7b861363266bf46b438d9b50')]:
            out=stage/(role+'.bin');unpack(ROOT/'originals'/f'[BIOS] Tiger Game.com (USA) ({role}).zip','sha1',digest,out);paths.append(str(out).encode())
        cart=stage/'cart.tgc';unpack(ROOT/'originals/resident-evil-2/Resident Evil 2 (USA).zip','sha256',SHA256,cart);paths.append(str(cart).encode())
        lib=c.CDLL(str(dll));lib.zombie_input.restype=lib.zombie_restore.restype=lib.zombie_picture.restype=c.POINTER(c.c_uint8)
        lib.zombie_watch.restype=c.POINTER(c.c_uint16)
        try:
            assert lib.zombie_boot(*paths)
            tape,_=decode_tape(HERE/'start.txt')
            for line in tape.decode().splitlines()[:10]:
                n,a,b,d,col,row=line.split();state=lib.zombie_input(int(n),int(a,16),int(b,16),int(d,16),int(col),int(row));assert state
            for _ in range(2000):
                if state[0x217] and state[0x235]==155:break
                state=lib.zombie_input(1,255,255,255,-1,0);assert state
            assert state[0x217]==1 and state[0x235]==155,'New Game did not start'
            lib.zombie_checkpoint()
            for case in cases:
                state=lib.zombie_restore();route=Route(case)
                while True:
                    s=bytes(state[:0x29c]);keys=route.controls(s)
                    if keys is None:break
                    ports=[255]*3
                    for key in keys:
                        port,mask=KEYS[NAMES[key]];ports[port]&=~mask
                    state=lib.zombie_input(1,*ports,-1,0);assert state
                    if args.evidence and route.frame in (1,121,241,481,961,1441):
                        (args.evidence/f'{case}-original-{route.frame-1:05}.png').write_bytes(png(bytes(lib.zombie_picture()[:32000])))
                old=route.report()
                old['grab_triggers']=[list(lib.zombie_watch()[10*i:10*i+10]) for i in range(lib.zombie_watch_count())]
                new=native(core,rom,case,args.evidence)
                results[case]={'original':old,'gba':new}
                for name,result in (('original',old),('gba',new)):
                    if case.startswith('wait') or case in ('pass-near-walk','pass-near-run'):
                        assert result['grabbed'] and result['min_hp']==0,(case,name,result['min_hp'])
                    if case=='pass-far-run':
                        assert result['min_hp']==100 and not result['grabbed'] and [0,1] in [list(r) for r in result['rooms']]
                    if case=='push-and-pass':
                        assert result['pushed'] and result['min_hp']==90 and [0,1] in [list(r) for r in result['rooms']]
                print(case,json.dumps({name:{k:r[k] for k in ('frames','initial','min_hp','grabbed','pushed','rooms')} for name,r in [('original',old),('gba',new)]}),flush=True)
        finally:
            import _ctypes
            _ctypes.FreeLibrary(lib._handle)
    if args.evidence:
        (args.evidence/'results.json').write_text(json.dumps({'rom_sha256':hashlib.sha256(rom).hexdigest(),'cases':results},indent=2))


if __name__=='__main__':main()
