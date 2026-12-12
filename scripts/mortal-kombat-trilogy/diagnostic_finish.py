"""Emit diagnostic game.com pose transitions for test_finish.py --reference.

A temporary Tigerbyte build uses byte indirection at the finishing gate only.
The knockout comes from a keypad replay. Swap actor directory entries at the
start of the test to match the first opponents encountered by test_finish.
This is a controlled fixture and cannot certify a stock cartridge playthrough.
"""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

import test_port as t

OPPONENT = {3:7,4:2,8:2,0:4,2:6,1:0,12:0,11:7,5:11,7:12,6:12}
COMMANDS = {30:"RIGHT - RIGHT DOWN DOWN+A",31:"DOWN RIGHT - RIGHT - RIGHT C",
            33:"A - A C D B C D B C A C"}


def host_for_fixture(stage):
    home = Path(os.environ.get("TIGERBYTE_HOME") or Path(os.environ["LOCALAPPDATA"])/"Programs/Tigerbyte")
    shutil.copytree(home/"src",stage/"src")
    cpu = stage/"src/cpu/sm8521.c"
    code = cpu.read_text(encoding="utf-8")
    needle = "if (op == 0x5A) sub8(c, rb(c, addr)"
    assert code.count(needle)==1
    gate = "if(op==0x5A && m==4 && at==0x6005 && (rb(c,0xf7)>=16 || (rb(c,0x257)&8))) addr=rb(c,4); "
    cpu.write_text(code.replace(needle,gate+needle),encoding="utf-8")
    wrapper = (t.reference.HERE/"capture.c").read_text(encoding="utf-8")
    anchor = "current_frame = frame + 1;"
    assert wrapper.count(anchor)==1
    fixture = """
        if(frame==5902) {
            uint8_t *ram=machine.bus.ram;
            int p=atoi(getenv("MKT_P")), q=atoi(getenv("MKT_Q"));
            ram[0xca]=atoi(getenv("MKT_ID"));
            ram[0xc0]=p>>16; ram[0xd0]=p>>8; ram[0xd1]=p;
            ram[0xdc]=atoi(getenv("MKT_CPU"));
            ram[0xc1]=q>>16; ram[0xe2]=q>>8; ram[0xe3]=q;
            ram[0xde]|=8;
        }
    """
    (stage/"capture.c").write_text(wrapper.replace(anchor,fixture+anchor),encoding="utf-8")
    os.environ["TIGERBYTE_HOME"]=str(stage)
    t.reference.HERE=stage
    return t.cartridge_host(stage)


def main(output, lead_in=0):
    initial=(t.HERE/"original-finish.txt").read_text().splitlines()
    assert sum(int(line.split()[0]) for line in initial)==5802
    stage=t.ROOT/"build/mortal-kombat-trilogy"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        host=host_for_fixture(stage)
        cart=(stage/"cart.bin").read_bytes()

        def entry(fighter):
            p=0x41a39+3*fighter
            return str(int.from_bytes(cart[p:p+3],"big"))

        def capture(pair):
            fighter,move=pair
            opponent=OPPONENT[fighter]
            lines=initial+["100 ready"]
            if lead_in:
                lines+=["1 release"]*lead_in
            for key in COMMANDS[move].split():
                lines+=["1 key "+key.replace("-","").replace("+"," ")]*3
            tape,shots=t.reference.decode_tape(lines+["1 pose"]*530)
            env=dict(os.environ,MKT_ID=str(fighter),MKT_CPU=str(opponent),
                     MKT_P=entry(fighter),MKT_Q=entry(opponent))
            data=subprocess.check_output(host,input=tape,env=env)
            changes=[]
            for i,(frame,label) in enumerate(shots):
                if frame<=5902:
                    continue
                p=i*t.reference.SNAPSHOT+32000
                ram=data[p:p+4096]
                assert (ram[0xca],ram[0xdc])==(fighter,opponent)
                state=[ram[k] for k in (0xcb,0xce,0xdd,0xe0,0x21e,0x2b6,0xc4,0xd6,0x2bc,0x2bb,0xdc)]
                if not changes or changes[-1][1:]!=state:
                    changes.append([frame,*state])
                if frame>5950 and state[0]==27:
                    break
            assert changes[-1][1]==27 and any(x[1]==(22 if move==33 else move) for x in changes),pair
            return json.dumps([fighter,move,changes])

        with ThreadPoolExecutor(4) as pool:
            rows=list(pool.map(capture,[(i,m) for i in OPPONENT for m in COMMANDS]))
        output.write_text("\n".join(rows)+"\n",encoding="utf-8")
    finally:
        shutil.rmtree(stage)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--lead-in",type=int,default=0,help="Extra neutral refreshes after setting the actors")
    args=parser.parse_args()
    if args.lead_in<0:
        parser.error("--lead-in cannot be negative")
    main(args.output.resolve(),args.lead_in)
