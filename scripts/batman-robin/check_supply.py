"""Finite and unlimited stocks, and the gallery's hidden pickup."""
from batman_boot import skip_intro
import argparse
import ctypes
from hashlib import sha256
from zipfile import ZipFile
from replay_cart import ROOT,SHA256
from pathlib import Path
from struct import pack,pack_into,unpack_from

from check_blink import guard_capture
from check_codes import route,gba_route
from check_equipment import pair_menu
from check_exit import short_street
from check_guards import batman_tape,mgba


def unlimited_reference(capture,robin):
    steps = list(route(True,False,robin))
    load = next(i for i,row in enumerate(steps) if row.endswith(" load"))
    start = 300+sum(int(row.split()[0]) for row in steps[:load+1])
    end = 300+sum(int(row.split()[0]) for row in steps)
    _,history = capture(steps,history=True)
    ref = []
    for n,r in sorted(history.items()):
        if start<=n<=end:
            assert r[0x208:0x20b]==bytes.fromhex("c007c0") and r[0xd0]&2
            ref.append((r[0x216],r[0xcc]))
    return start,history,ref


def unlimited(reference,rom,robin):
    start,history,ref = reference
    port = []
    def probe(n,mem):
        if n<start:
            return
        if n==start:
            probe.addr = locate(mem,robin)
        s = (ctypes.c_int*192).from_address(probe.addr)
        assert s[181]==0x3e and (s[190],s[191])==(10,10)
        if n in history:
            port.append((s[180],s[4]))
    mgba.run(rom,list(gba_route(robin)),probe=probe)
    assert len(port)==len(ref)
    for trace in (ref,port):
        counts = [trace.count((0,50)),trace.count((1,59))]
        print("Robin" if robin else "Batman","unlimited",counts)
        assert all(v>=11 for v in counts),counts
        assert [x for i,(x,_) in enumerate(trace) if not i or trace[i-1][0]!=x]==[0,1,2,3,4,0,1]
    for event in ((0,50),(1,59)):
        assert ref.count(event)==port.count(event)


def locate(mem,robin):
    base = mem[0x03000000]
    raw = ctypes.string_at(base,0x7e00)
    marker = pack("<4i",70,116 if robin else 109,0,0)
    assert raw.count(marker)==1
    return base+raw.index(marker)


# Install just the gallery's two object slots during 24:77FA. Preserve
# the first-street controls, banks outside the handler and collision math.
# The same X translation is applied to target and pickup in both systems.
def slot_tables():
    with ZipFile(ROOT/"originals/batman-robin/Batman & Robin (USA).zip") as archive:
        data = next(raw for name in archive.namelist()
                    if sha256(raw:=archive.read(name)).hexdigest()==SHA256)
    def word(offset):
        return unpack_from(">H",data,offset)[0]
    assert word(0x49986+2)==0x79a6
    hits = []
    for section in range(14):
        bank = (data[0x45eaa+section]<<13)-0x8000
        start = 0x3e000+word(0x46d72+2*section)
        if section==3:
            slots = bytearray(24)
            for offset in (12,21):
                slots[offset:offset+3] = data[start+offset:start+offset+3]
        for offset in range(start,len(data),3):
            if data[offset]==255:
                break
            item = data[offset+2]
            response = bank+word(0x46c9a+2*section)+3*item
            if data[response+2]==1:
                hits.append((section,item,data[offset],word(response)))
    assert hits==[(0,7,0x20,0x8cf8),(3,3,0x10,0x977f),
                  (4,6,0,0x1104),(7,12,0x20,0x9e6b)],hits
    return ",".join(map(str,slots))


def gallery_objects(code):
    a="uint16_t at = c->pc;"
    assert code.count(a)==1
    return "#include <stdio.h>\n"+code.replace(a,a+r"""
 extern int capture_frame_number(void);
 static int active,stage;
 static uint8_t prev[24],slot[24]={ GALLERY_SLOTS };
 static unsigned rewardptr,pos,art,count;
 if(at==0x7805 && rb(c,0x27)==0x24 && rb(c,0x208)==138){
  rewardptr=rw(c,0x2c2);pos=rw(c,0x29c);art=rw(c,0x27c);count=rb(c,0x279);
  for(int i=0;i<24;i++){prev[i]=rb(c,0x21e + i);wb(c,0x21e + i,slot[i]);}
  ww(c,0x2c2,0x9649);ww(c,0x29c,0x96a6);ww(c,0x27c,0x9513);wb(c,0x279,8);
  active=1;
 }
 if(active && at==0x7890 && rw(c,12)==988) ww(c,12,74);
 if(active && at==0x79a6) fprintf(stderr,"pickup %d\n",capture_frame_number()-1668);
 if(active && at==0x7930) fprintf(stderr,"dispatch %04x %d %d\n",rw(c,14),rb(c,0xcc),rb(c,0x208));
 if(active && (at==0x7980||at==0x77e3)){
  for(int i=0;i<24;i++){slot[i]=rb(c,0x21e + i);wb(c,0x21e + i,prev[i]);}
  ww(c,0x2c2,rewardptr);ww(c,0x29c,pos);ww(c,0x27c,art);wb(c,0x279,count);active=0;
  if(stage!=slot[21]){stage=slot[21];fprintf(stderr,"slots %02x %02x %d\n",slot[12],stage,rb(c,0x208));}
 }
 """).replace("GALLERY_SLOTS",slot_tables())


def gallery(rom,robin):
    image=short_street(rom)
    image=bytearray(image.replace(pack('<4H',700,738,13,750),pack('<4H',60,130,13,750)).replace(pack('<4H',141,259,690,1621),pack('<4H',300,389,80,1621)))
    pos=image.index(pack("<4H",300,389,80,1621))-8
    size=unpack_from("<I",image,pos+32)[0]*4
    slots=pos+40036+size+172
    for i in [4,7]:
        p=slots+20*i
        assert unpack_from('<HH',image,p)==(988,337 if i==4 else 357)
        pack_into("<H",image,p,74)
    steps=skip_intro()+batman_tape("jump")[:17]+["28 input RIGHT","6 input B","172 input","6 input A","12 input","6 input A","232 input","24 input RIGHT","313 input","5 input UP","25 input","5 input A","139 input"]
    if robin: steps[5:5]=['5 input RIGHT','190 input']
    end=sum(int(s.split()[0]) for s in steps)
    steps+=["6 input B","75 input","51 input DOWN"]
    seen = []
    def probe(n,mem):
        if n==1182+195*robin:
            probe.addr = locate(mem,robin)
        if n>=end:
            s = (ctypes.c_int*240).from_address(probe.addr)
            assert s[237]==3 and s[231]==0
            state = (bool(s[229]&16),bool(s[208]&8),s[190])
            if not seen or seen[-1]!=state:
                seen.append(state)
                if state[1]:
                    assert n-end==82,(n,end)
    mgba.run(bytes(image),steps,probe=probe)
    assert seen==[(False,False,10),(True,False,10),(True,True,20)],seen
    print("Gallery",int(robin),seen)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--matrix",type=Path)
    args = parser.parse_args()
    builds = [args.candidate]
    if args.matrix:
        builds += [args.matrix/p for p in ("grayscale","diagnostic")]
    with guard_capture(gallery_objects) as capture:
        for robin in (False,True):
            prefix = pair_menu(robin,(1,))
            end = 300+sum(int(row.split()[0]) for row in prefix)
            log,_ = capture(prefix+["6 hit D","75 wait","51 crouch DOWN"])
            assert log==["slots 51 10 138","dispatch 7996 6 138","slots 80 21 138",
                         "dispatch 79a6 23 138",f"pickup {end+82}","slots 80 00 148"],log
            for folder in builds:
                gallery((folder/"batman-robin.gba").read_bytes(),robin)
    with guard_capture() as capture:
        for robin in (False,True):
            reference = unlimited_reference(capture,robin)
            for folder in builds:
                unlimited(reference,(folder/"batman-robin.gba").read_bytes(),robin)
