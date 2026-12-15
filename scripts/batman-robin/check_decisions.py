"""Run each isolated 0112 branch for all byte values on Tigerbyte and ARM."""
import os
from shutil import rmtree
import subprocess
from uuid import uuid4

import replay_cart as cart
from arm_probe import run_probe

# Input register values are fixed across a row. Stop before the first
# instruction outside the branch. Only the disposable CPU instance is used.
def cases():
    for rear in (0,1):
        for section,other in ((0,0),(0,2),(7,0)):
            yield (0x26,0x622b if rear else 0x60f4,0x6256 if rear else 0x611f,0,
                   f"wb(c,0xc8,{section}); wb(c,0xf800,{other}); wb(c,0xf808,{other});",
                   "rb(c,2)",f"guard_kind(t,{section},{other},{rear})")
    for start,end,upper in ((0x63cf,0x63de,0xf810),(0x6421,0x6430,0xf817),
                            (0x6524,0x6533,0xf810),(0x657f,0x658e,0xf817)):
        yield 0x26,start,end,0,"",f"rw(c,4)=={upper}?8:0","patrol_index(t)"
    yield 0x26,0x6b54,0x6b5f,0,"wb(c,6,11);","rb(c,6)","walk_pose(t)"
    for difficulty,threshold in enumerate((70,50,30,10)):
        yield (0x26,0x7484,0x7497,0x744f,f"wb(c,0xbf,{difficulty}); wb(c,0x28,0x25);",
               "at==0x7497",f"guard_evades(t,{threshold})")
    for x,hero in ((99,109),(100,110),(180,170),(181,171)):
        yield (0x26,0x7a1c,0x7a48,0,f"ww(c,0xf9e9,{x}); ww(c,0x2b0,{hero});",
               "rb(c,0xf1)",f"first_boss_pose(t,{x},{hero})")
    yield 0x26,0x7a83,0x7aa1,0x7a8c,"","at==0x7aa1","freeze_low_hit(t)"
    for gap in (44,45,50,51,78,79,80,81):
        yield (0x26,0x7d3d,0x7dba,0x7dbf,f"ww(c,12,{gap});",
               "at==0x7dbf?0:rb(c,0xf1)",f"second_boss_pose(t,{gap})")
    for x in (120,121,309,310):
        yield (0x24,0x7168,0x718f,0,f"ww(c,0xf2,{x});","rb(c,0xf1)",f"freeze_pose(t,{x})")
    # 7E4D calls 24:7106 through bank 20, then checks the carry flag.
    for x in (119,120,121,309,310):
        yield (0x26,0x7e4d,0x7e3c,0x7e3f,
               f"wb(c,0xf1,1);wb(c,0xf7,0);ww(c,0xf2,{x});ww(c,0x2b0,{x-50});"
               "ww(c,0xf4,343);ww(c,0x2b8,304);ww(c,0x2ba,373);",
               "at==0x7e3c",f"freeze_carry(t,{x})")
    yield 0x28,0x6123,0x612f,0x6130,"","at==0x6130","blink_visible(t)"


def reference(stage,rows,max_steps=40):
    def instrument(code):
        anchor = "uint16_t at = c->pc;"
        assert code.count(anchor)==1
        hook = """
        static unsigned row, value, running, steps;
        if (running || (at==0x60f4 && rb(c,0x27)==0x26)) {
            if (++steps>%d) { fprintf(stderr,"stuck %u %04x",row,at); exit(2); }
            static const unsigned ends[][2] = {%s};
            if (running && (at==ends[row][0] || at==ends[row][1])) {
                int answer=-1;
                switch(row) { %s }
                fprintf(stderr,"%%d ",answer);
                if (++value==256) { value=0; ++row; }
                if (row==%d) exit(0);
                running=0;
            }
            if (!running) {
                running=1;
                steps=0;
                wb(c,0x1f,0);
                wb(c,0x112,value);
                switch(row) { %s }
                at=c->pc;
            }
        }
        """.replace("stuck %u %04x","stuck %%u %%04x") % (
            max_steps, ",".join(f"{{{a},{b}}}" for _,_,a,b,*_ in rows),
            "".join(f"case {i}: answer={r[5]}; break;" for i,r in enumerate(rows)),
            len(rows),
            "".join(f"case {i}: wb(c,0x27,{r[0]}); c->pc={r[1]}; {r[4]} break;"
                    for i,r in enumerate(rows)))
        return "#include <stdio.h>\n#include <stdlib.h>\n"+code.replace(anchor,anchor+hook)

    exe,bios,game = cart.prepare_capture(stage,False,instrument)
    steps = (cart.HERE/"life.txt").read_text().splitlines()[:17]
    tape,_ = cart.decode_tape(cart.BOOT+steps+["120 input"])
    result = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,capture_output=True,
                            env={k:v for k,v in os.environ.items() if not k.startswith("INDY_")})
    assert result.returncode==0,result.stderr[-120:]
    values = list(map(int,result.stderr.split()))
    assert len(values)==len(rows)*256,len(values)
    return values


def compare(stage):
    rows = list(cases())
    values = reference(stage,rows,160)
    checks = []
    for i,row in enumerate(rows):
        checks.append(f"if (({row[6]})!=expected[{i}][t]) return 0x10000+{i}*256+t;")
    source = """
#include "decisions.h"
static const unsigned char expected[][256] = {%s};
static unsigned check(void) {
    for (unsigned t=0;t<256;++t) {
        %s
    }
    return 0x600d;
}
void play(void) {
    *(volatile unsigned *)0x03000000 = check();
    for (;;) {}
}
""" % (",".join("{"+",".join(map(str,values[i:i+256]))+"}" for i in range(0,len(values),256)),
       "\n".join(checks))
    run_probe(stage,source)
    print(len(rows),"conditions,",len(values),"decisions")


if __name__=="__main__":
    stage = cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        compare(stage)
    finally:
        rmtree(stage)
