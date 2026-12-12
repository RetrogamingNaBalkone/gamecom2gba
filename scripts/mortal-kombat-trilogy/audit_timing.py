"""Diagnostic attack comparison. Both emulators stage spacing before live keypad input."""
import argparse
import ctypes
import hashlib
import json
import os
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from test_combat import native, t
from test_specials import COMMANDS, opening

ROOT = t.ROOT/"build/mortal-kombat-trilogy"


def host_for_timing(stage, live):
    home = Path(os.environ.get("TIGERBYTE_HOME") or Path(os.environ["LOCALAPPDATA"])/"Programs/Tigerbyte")
    shutil.copytree(home/"src",stage/"src")
    cpu = stage/"src/cpu/sm8521.c"
    code = cpu.read_text(encoding="utf-8")
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor)==1
    # The controlled trial takes the no-AI return in bank 22.
    if not live:
        cpu.write_text(code.replace(anchor, """
    if(c->pc==0x6cb7 && rb(c,0x27)==0x22) c->pc=0x6cf1;
    """+anchor),encoding="utf-8")
    # Same B+D bus workaround as test_specials.py for Cyrax commands.
    bus=stage/"src/sys/gcbus.c"
    code=bus.read_text(encoding="utf-8")
    assert code.count("case 0xFFFF:")==1
    bus.write_text(code.replace("case 0xFFFF:", "case 0xFFFE: case 0xFFFF:"),encoding="utf-8")
    wrapper = (t.reference.HERE/"capture.c").read_text()
    wrapper = wrapper.replace("static gcsystem_t machine;", "static gcsystem_t machine, saved; int timing_probe;")
    wrapper = wrapper.replace("int observe = frames > 0;", """
        if(frames==0){
            if(!timing_probe) saved=machine;
            machine=saved;
            timing_probe=1;
            if(column>=0) {
                machine.bus.ram[0xc4]=column;
                machine.bus.ram[0xd6]=column+row;
            }
            continue;
        }
        int observe = frames > 0;
    """)
    i=wrapper.index("        uint8_t shades[GC_W * GC_H];",wrapper.index("if (!observe) continue;"))
    j=wrapper.index("    if (count != EOF)",i)
    wrapper=wrapper[:i]+"""
        unsigned char *r=machine.bus.ram;
        unsigned char sample[]={r[0xca],r[0xcb],r[0xce],r[0xc0],r[0xc2],r[0xc3],
            r[0x21e],r[0x273],r[0x272],r[0xdd],r[0xc4],r[0xd6]};
        fwrite(sample,1,sizeof sample,stdout);
    }
    """+wrapper[j:]
    (stage/"capture.c").write_text(wrapper)
    before=os.environ.get("TIGERBYTE_HOME")
    here=t.reference.HERE
    try:
        os.environ["TIGERBYTE_HOME"]=str(stage)
        t.reference.HERE=stage
        return t.cartridge_host(stage)
    finally:
        t.reference.HERE=here
        if before is None:
            del os.environ["TIGERBYTE_HOME"]
        else:
            os.environ["TIGERBYTE_HOME"]=before


def routes(f):
    for key,far,close in zip("ABD",(12,14,15),(22,23,24)):
        yield key,far,[(5,key)],(120,29)
        yield "close "+key,close,[(5,key)],(20,)
    if f not in (9,10):
        for key,move in zip("BD",(2,3)):
            yield "back "+key,move,[(8,"LEFT"),(5,"LEFT "+key)],(120,26)
        for key,move in zip("ABD",(18,19,20)):
            yield "down "+key,move,[(8,"DOWN"),(5,"DOWN "+key)],(120,20)
        for direction,delay in (("UP",18),("UP RIGHT",22),("UP LEFT",22)):
            for key in "ABD":
                move=(6 if key=="A" else 7) if direction=="UP" else (252 if key=="A" else 9)
                yield direction+" "+key,move,[(delay,direction),(5,key)],(120,30)
    for move in (28,29):
        motion=[]
        for token in COMMANDS[f][29-move].split():
            if token=="hold":
                motion.append((22,"A"))
            else:
                motion.append((5," ".join(dict(f="RIGHT",b="LEFT",d="DOWN").get(c,c)
                                          for c in token if c!="-")))
        yield "special "+str(move),move,motion,(120,28)


def gba_trace(rom,f,motion,x,gap):
    trace=[]
    def observe(actor,memory):
        m=(ctypes.c_int32*177).from_address(ctypes.addressof(actor))
        if not trace and x>=0:
            assert m[136]==150 and m[159]==m[160]==0
            m[173]=500
            m[17]=x*16
            m[44]=(x+gap)*16
        pose=m[10] if m[20] in (6,7,9) else m[0]
        active=bool(rom[pose-0x08000000+6]) and not (m[20] in (2,3,18,19,20) and m[10]<0)
        trace.append((m[20],m[21],active,bool(m[55]),m[50],m[23],m[47],m[17]//16,m[44]//16))
    native(rom,f,[(1,"")]+motion,observe,intro=149)
    return trace[1:]


def run(job):
    host,rom_path,f,guard,live=job
    rom=rom_path.read_bytes()
    cart=Path(host[3]).read_bytes()
    assert hashlib.sha256(cart).hexdigest()==t.DIGEST
    tape,shots=t.reference.decode_tape(opening(f))
    jobs=[]
    for name,move,motion,gaps in routes(f):
        for gap in gaps:
            if live and gap!=120:
                continue
            x=40 if gap>=100 else 75
            tail=190 if move in (28,29) else 112
            inputs=motion+[(tail,"C" if guard else "")]
            part,_=t.reference.decode_tape(["1 sample "+keys for n,keys in inputs for _ in range(n)])
            if live and gap==120: x=-1
            tape+=f"0 0 0 0 {x} {gap}\n".encode()+part
            jobs.append((name,move,inputs,x,gap))
    data=subprocess.check_output(host,input=tape)
    p=len(shots)*12
    results=[]
    for name,move,inputs,x,gap in jobs:
        ref=[]
        for _ in range(sum(n for n,k in inputs)):
            who,a,step,bank,hi,lo,fx,hp,self_hp,enemy,x1,x2=data[p:p+12]
            assert who==f,(who,f)
            ptr=hi*256+lo
            active=bool(ptr and cart[bank*8192+(ptr&8191)+5]&128)
            ref.append((a,step-2,active,bool(fx),hp,self_hp,enemy,x1,x2))
            p+=12
        gba=gba_trace(rom,f,inputs,x,gap)
        results.append(dict(fighter=f,name=name,move=move,gap=gap,cart=ref,gba=gba))
    assert p==len(data)
    print("fighter",f,len(results),flush=True)
    return results


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",help="Keep AI enabled and preserve opening positions at gap 120")
    parser.add_argument("--serial",action="store_true",help="Run without multiprocessing")
    parser.add_argument("--guard",action="store_true")
    parser.add_argument("rom",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("fighters",type=int,nargs="*")
    args=parser.parse_args()
    stage=ROOT/uuid4().hex
    stage.mkdir(parents=True)
    try:
        host=host_for_timing(stage.resolve(),args.live)
        # Each simultaneous mGBA instance needs a separate process.
        executor=ThreadPoolExecutor if args.serial else ProcessPoolExecutor
        with executor(1 if args.serial else 4) as pool:
            rows=pool.map(run,[(host,args.rom,f,args.guard,args.live) for f in args.fighters or range(13)])
            args.output.write_text(json.dumps([r for group in rows for r in group]))
    finally:
        shutil.rmtree(stage)
