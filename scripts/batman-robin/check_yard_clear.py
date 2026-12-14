"""Trace 2A:6DD4 with both interpretations of the postincrement at the three yards."""
import os
import subprocess
import shutil
from uuid import uuid4

import replay_cart as cart


def byte_clear(code):
    anchor="case 0x40: addr = rw(c, pair); ww(c, pair, (uint16_t)(addr + 1)); imm = fb(c); break;"
    assert code.count(anchor)==1
    return code.replace(anchor,"""case 0x40:
        if(at==0x6dd4 && rb(c,0x27)==0x2a && op==0x5b && m==0x42) {
            addr=rb(c,2); wb(c,2,addr+1); imm=fb(c); break;
        }
        """+anchor.split(": ",1)[1])


def run(mode):
    def hook(code):
        code=cart.slot_diagnostic(code)
        if mode=="byte":code=byte_clear(code)
        anchor="uint16_t at = c->pc;"
        return "#include <stdio.h>\n"+code.replace(anchor,anchor+"""
        if (at==0x624c && rb(c,0x27)==0x2a)
            fprintf(stderr,"mask %d %d %02x%04x\\n",rb(c,0xc8),rb(c,0x21b),rb(c,11),rw(c,12));
        if (at==0x62b1 && rb(c,0x27)==0x2a)
            fprintf(stderr,"mask %d 7 switch\\n",rb(c,0xc8));
        // Move on after the gate reaches index two and after 50 tractor polls.
        static int turns;
        if (at==0x66f5 && rb(c,0x27)==0x2a && rb(c,0xc8)>=9 && rb(c,0xc8)<11 && (rb(c,0xc8)==9 ? rb(c,0xea)==2 : ++turns==50)) {
            wb(c,0x30e,0); wb(c,0x312,0); wb(c,0xfa,0); wb(c,0xfb,0);
        }
        if ((at==0x6dd2 || at==0x6ddc) && rb(c,0x27)==0x2a) {
            fprintf(stderr,"%04x %d %02x %04x %04x %04x\\n",at,rb(c,0xc8),rb(c,0xd5),rw(c,2),rw(c,0xe8),rw(c,0xea));
        }""")
    stage=cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        exe,bios,game=cart.prepare_capture(stage,False,hook)
        entry=(cart.HERE/"jump.txt").read_text().splitlines()[:17]
        steps=entry+["9 input RIGHT"]*5+["9 input"]*40+["4 input D","11 input"]*22
        steps+=["905 input","6 input A"]+["710 input"]+["6 input UP","24 input","6 input A"]+["410 view"]
        tape,frames=cart.decode_tape(cart.BOOT+steps)
        env={k:v for k,v in os.environ.items() if not k.startswith("INDY_")}
        r=subprocess.run([exe,*bios,game,"-","-","-"],input=tape,env=env,capture_output=True,check=True)
        assert len(r.stdout)==len(frames)*cart.SNAPSHOT
        rows=[line.split() for line in r.stderr.decode().splitlines()]
        # 2A:62A5 skips the eighth mask. Check the actual service
        # arguments against the two independent ROM pointer tables.
        rom=game.read_bytes()
        table=rom[0x544c7:0x544df]
        assert table==rom[0x57dc1:0x57dd9]
        assert rom[0x544df:0x544ee]==bytes([*range(8),*range(6,-1,-1)])
        addresses=[table[i:i+3].hex() for i in range(0,len(table),3)]
        assert len(set(addresses))==8
        order=addresses[:7]+["switch"]+addresses[6::-1]
        expected=[(area+int(i>7),i,target)
                  for area in range(5,11) for i,target in enumerate(order)]
        masks=[(int(row[1]),int(row[2]),row[3]) for row in rows if row[0]=="mask"]
        assert masks==expected, masks
        print(mode,"six wipes, 84 mask loads, skipped",addresses[7])
        rows=[row for row in rows if row[0]!="mask"]
        assert len(rows)==8, rows
        results=[]
        for start,end,section in zip(rows[::2],rows[1::2],("9","9","10","11")):
            assert start[:2]==["6dd2",section] and end[:2]==["6ddc",section]
            assert end[3]==("ff"+start[3][-2:] if mode=="byte" else "ff00")
            assert end[4:]==(["0000","0000"] if mode=="byte" else start[4:])
            print(mode, section, "E8-EB", *start[4:], "->", *end[4:])
            results.append(start[4:])
        assert results[0][0]=="0ecb" and results[2][1]=="0201"
        assert results[3][0]!="0000"
    finally:
        shutil.rmtree(stage)


if __name__=="__main__":
    run("word")
    run("byte")
