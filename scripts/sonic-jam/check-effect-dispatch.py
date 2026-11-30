"""Compare ordinary jump/ring/code effect dispatch against an original capture.

Uses a fixed cold-menu controller tape and reads diagnostics only. The 60-period
native approach aligns pause with cartridge completed update 77; independent
CPU/display timing requires 100 periods on the original. No game RAM is written.
Original effects originate at 20:488A; capture snapshots at23:6053 describe the
previous completed update. Native requests become visible at the next audio IRQ,
which can precede the deferred drawing pass and shared counter increment.
"""
import argparse
import sys,csv,ctypes,struct,json,hashlib,bisect
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'scripts/sonic-jam'))
import trace
def run(rom,lines):
 s={'audio':None,'ram':None,'last':0};out=[]
 def probe(frame,m):
  if 0x2000000 not in m:return
  if s['audio'] is None or s['ram'] is None:
   d=ctypes.string_at(m[0x2000000],0x40000)
   for key,magic in [('audio',b'SONIC-AUDIO-V1'),('ram',b'SONIC-JAM-RAM-1\0')]:
    p=d.find(magic)
    if p>=0:s[key]=m[0x2000000]+p
  if s['audio'] is None:return
  a=struct.unpack('<13I',ctypes.string_at(s['audio']+16,52))
  if a[4]==s['last']:return
  s['last']=a[4]
  if s['ram'] is None:return
  d=ctypes.string_at(s['ram'],1044);r=d[20:]
  out.append({'frame':frame,'update':int.from_bytes(d[16:20],'little'),'effect':f'{a[5]:02x}','counter':a[4],'action':f'{r[0xdf]:02x}','input':f'{r[0xea]:02x}','samples':a[0], 'code_flag':r[0x20a], 'hurt_timer':list(r[0x2c0:0x2c2])})
 trace.mgba.run(rom,lines,probe=probe)
 return out
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('rom',type=Path)
parser.add_argument('--reference',type=Path,default=Path('build/sonic-jam/check-special-mode'))
parser.add_argument('--report',type=Path)
args=parser.parse_args()
rom=args.rom.read_bytes()
ref=args.reference
orig=[]
rows=list(trace.snapshots(ref));frames=[r[0] for r in rows]
for e in csv.DictReader((ref/'events.csv').open()):
 if e['event']!='effect' or e['id'] not in ('80','89','8a'):continue
 f=int(e['frame']);i=max(0,bisect.bisect_right(frames,f)-1)
 orig.append({'frame':f,'effect':e['id'],'last_snapshot':rows[i][1],'next_snapshot':rows[min(i+1,len(rows)-1)][1],'last_snapshot_frame':rows[i][0],'next_snapshot_frame':rows[min(i+1,len(rows)-1)][0]})
lines=Path('scripts/sonic-jam/reference/special-mode.txt').read_text().splitlines()
idx=next(i for i,l in enumerate(lines) if 'title' in l)
native=['580 title']+[('60 rings RIGHT' if l=='100 rings RIGHT' else l) for l in lines[idx+1:]]
native=[' '.join({'PAUSE':'START','C':'L','D':'R'}.get(w,w) for w in l.split()) for l in native]
r={'rom_sha256':hashlib.sha256(rom).hexdigest(),'reference':str(ref),'native_tape':native,'original':orig,'native':run(rom,native)}
native=r['native']
jump=next(e for e in native if e['effect']=='89')
rings=[e for e in native if e['effect']=='80']
code=next(e for e in native if e['effect']=='8a')
assert jump['update']==63 and [e['update'] for e in rings[:2]]==[72,77]
assert code['update']==77 and code['code_flag']&1 and code['hurt_timer']==[1,200]
assert [(e['effect'],e['last_snapshot']) for e in orig[:4]]==[('89',63),('80',71),('80',76),('8a',77)]
r['normalized_dispatch']=[
 {'effect':'89','phase':'player update64, before deferred drawing/finish','original_update':64,'native_update':64},
 {'effect':'80','phase':'completed drawing pass72','original_update':72,'native_update':72},
 {'effect':'80','phase':'completed drawing pass77','original_update':77,'native_update':77},
 {'effect':'8a','phase':'paused at completed boundary77','original_update':77,'native_update':77}]
r['result']='PASS; three required selectors dispatched by ordinary gameplay/code input'
r['scope']='Initial jump, two rings and third pause-code confirmation; later flight input is not an update-parity assertion.'
output=json.dumps(r,indent=2)+'\n'
if args.report:args.report.write_text(output,encoding='utf-8')
print(output,end='')
