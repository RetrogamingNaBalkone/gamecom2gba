"""Exercise the room controls and wall locks with all five active items."""
from shutil import rmtree
from uuid import uuid4

from check_decisions import cart, reference, run_probe


def controls(stage):
    rows = []
    # D4 low nibble = current buttons, D3 = previous buttons. B and D
    # on the cartridge map to R and B respectively on the handheld.
    configs = [(0,0,0,0,0),(1,0,0,0,0),(1,1,0,0,0),(0,0,1,1,0),
               (0,0,3,0,0),(0,0,5,1,0),(0,0,10,0,32),(0,0,0,0,64)]
    for a,b,hand,fire,flags in configs:
        for section in (9,10,11):
            for item in range(5):
                rows.append((0x2a,0x6faf,0x700d,0,f"""
                    wb(c,0xc8,{section});wb(c,0x216,{item});
                    wb(c,0x208,138);wb(c,0x20a,138);wb(c,0x209,7);
                    wb(c,0xd4,value&15);wb(c,0xd3,value>>4);
                    wb(c,0xe0,{a});wb(c,0xe1,{b});wb(c,0xdf,{hand});
                    wb(c,0xd6,{fire});wb(c,0xfc,{flags});
                    wb(c,0xe6,0);wb(c,0xe7,0);wb(c,0xda,50);
                """,f"""rb(c,0x216)!={item} || rb(c,0x208)!=138 || rb(c,0x20a)!=138 ||
                    rb(c,0x209)!=7 ? 255 : (rb(c,0xe6)!=0) | ((rb(c,0xe7)!=0)<<1) |
                    (rb(c,0xd6)<<2) | (rb(c,0xdf)<<3)"""))
    expected = reference(stage,rows,100)
    vectors = []
    for i in range(len(configs)):
        group = expected[3840*i:3840*(i+1)]
        assert 255 not in group and group==group[:256]*15,configs[i]
        vectors.append(group[:256])
    aim = (cart.ROOT/"gba/batman-robin/aim.h").read_text()
    body = aim[aim.index("    unsigned tap ="):aim.index("    // 2A:6895")]
    run_probe(stage,"""
enum { R=1, B=8 };
typedef struct { int age,camera,x,y; } Shot;
typedef struct {
    unsigned bonuses,aim_keys,fire,hand,hand_tick,next_throw;
    int camera,x,y;
    Shot throws[2];
} State;
static const unsigned char cases[][5] = {%s};
static const unsigned char expected[][256] = {%s};
static unsigned check(void) {
    for (unsigned i=0;i<sizeof(cases)/5;i++) for(unsigned t=0;t<256;t++) {
        const unsigned char *p=cases[i];
        State state={.bonuses=p[4]>>6,.aim_keys=t>>4,.fire=p[3],.hand=p[2],.camera=50};
        State *st=&state;
        st->throws[0].age=p[0]; st->throws[1].age=p[1];
        unsigned keys=t&15;
        %s
        unsigned result=(st->throws[0].camera!=0) | ((st->throws[1].camera!=0)<<1) |
                        (st->fire<<2) | (st->hand<<3);
        if(result!=expected[i][t]) return 0x10000+i*256+t;
    }
    return 0x600d;
}
void play(void) {
    *(volatile unsigned *)0x03000000 = check();
    for (;;) {}
}
""" % (format_rows(configs),format_rows(vectors),body))
    print("Room controls, item and stock",len(expected))


def format_rows(rows):
    return ",".join("{"+",".join(map(str,row))+"}" for row in rows)


def wall(stage):
    rows = []
    for slot in range(5):
        for start,end,wrong in ((0x6116,0x612b,0x6d86),(0x6130,0x61af,0x614c)):
            rows.append((0x21,start,end,wrong,f"""
                wb(c,0xc8,12);wb(c,0xc1,32);wb(c,0xcf,0);
                wb(c,0x216,{slot});wb(c,0xcc,62+value%23);
            """,f"at=={end} && rb(c,0x216)=={slot}"))
    flags = reference(stage,rows,50)
    assert all(flags),flags.index(0)
    print("Wall L/R locked for poses 62..84, all five slots")


def dispatch(stage):
    # The same handler runs while the platform moves, at each stop,
    # against both bosses and again in the panel phase. Vary CF.3,
    # projectile lock, inventory, hero and the two partial stocks.
    rows = []
    for section in (6,8,13):
        for slot,end in enumerate((0x6196,0x61dd,0x6240,0x61f8,0x6218)):
            rows.append((0x21,0x6130,end,0x61af,f"""
                wb(c,0xc0,value&1); wb(c,0xc1,0); wb(c,0xcf,value&8);
                wb(c,0xcc,1); wb(c,0xc8,{section}); wb(c,0x28,0x22);
                wb(c,0x216,{slot}); wb(c,0x20c,value&128);
                wb(c,0x208,128|(value&7)); wb(c,0x20a,128|((value>>4)&7));
                wb(c,0x209,7);
            ""","""((at==0x61af?0:rb(c,1))<<8) |
                    ((rb(c,0x208)&31)<<4) | (rb(c,0x20a)&31)"""))
    for i,result in enumerate(reference(stage,rows,160)):
        v = i%256
        slot = i//256%5
        a,b = v&7,(v>>4)&7
        accepted = not v&136 and (slot>1 or (a,b)[slot]>0)
        if accepted:
            a -= slot==0
            b -= slot==1
        pose = (50,59,28,99,1)[slot] if accepted else 0
        assert result==(pose<<8)|(a<<4)|b,(i,result,pose,a,b)
    print("Lift, duo and final item dispatch",len(rows)*256)


def boss_health(stage,folder):
    from check_vault import reference_rom
    data = reference_rom()
    bank = (folder/"batman-robin.gba").read_bytes()
    signature = data[0x4ad41:0x4ad41+58]+data[0x4ad81:0x4ad81+64]
    assert bank.count(signature)==1
    base = bank.index(signature)
    tests = []
    for difficulty in range(4):
        for start,end,slot in ((0x66bd,0x66d0,0xfa40),(0x66ed,0x66fc,0xf9ef),
                               (0x673e,0x674d,0xf9ff)):
            tests.append((0x24,start,end,0,
                          f"wb(c,0xbf,{difficulty});wb(c,0x28,0x25);",f"rb(c,{slot})"))
        tests.append((0x28,0x6ff9,0x7018,0x703a,
                      f"wb(c,0xd4,{data[0x4b130+difficulty]}|(value&15));",
                      "at==0x703a?0:rb(c,0)"))
    values = reference(stage,tests,100)
    for d in range(4):
        hp = bank[base+122+d]
        assert hp==(7,9,12,14)[d]
        start = d*1024
        assert set(values[start:start+768])=={hp}
        widths = values[start+768:start+769+hp]
        assert list(bank[base+160+16*d:base+161+16*d+hp])==widths,(d,widths)
        print("Difficulty",d,"health",hp,"widths",widths)


def grabs(stage):
    from check_vault import reference_rom
    data = reference_rom()
    offsets = data[0x49c78:0x49c87]+data[0x40c97:0x40ca6]
    rows = []
    for bank,start,end,skip,addr,pose in ((0x24,0x7bb0,0x7bd0,0x7c54,0xf9e8,11),
                                         (0x26,0x4be4,0x4c03,0x4c73,0xf9f0,24)):
        for phase in range(3):
            rows.append((bank,start,end,skip,f"""
                wb(c,0xc0,value&3);wb(c,0xcc,(value&4)?99:1);
                wb(c,0xcf,value&8);wb(c,{addr},{pose+phase});
            """,f"at=={skip}?0:rb(c,1)"))
    expected = reference(stage,rows)
    street = (cart.ROOT/"gba/batman-robin/street.h").read_text()
    start = street.index("static void boss_throw(")
    body = street[start:street.index("\n}",start)+2]
    run_probe(stage,"""
#include <stdint.h>
typedef struct {int frame,x,y,dir;} Patrol;
typedef struct {int target,protection,action,facing_left,camera,x,y,falling,duration,freeze,shot_age,travel;} StreetState;
static const unsigned char expected[][256]={%s};
static const unsigned char table[63*4+130+30]={[63*4+130]=%s};
static const uint32_t *boss_objects(void){return (const uint32_t*)table;}
static void effect(int id){(void)id;}
%s
static unsigned check(void){
    for (int i=0;i<6;i++) for (int t=0;t<256;t++) {
        StreetState s={.target=i>=3,.protection=t&2,.action=(t&4)?99:1};
        Patrol p={(i<3?12:25)+(i<3?i:i-3),100,119,-1};
        int old=s.action;
        boss_throw(&s,&p);
        int pose=expected[i][t];
        if(s.action!=(pose?((i==2||i==5)?40:pose):old))return 0x10000+i*256+t;
    }
    return 0x600d;
}
void play(void){*(volatile unsigned *)0x03000000=check();for (;;){}}
""" % (format_rows([expected[i:i+256] for i in range(0,len(expected),256)]),
       ",".join(map(str,offsets)),body))
    print("Both grabs, cape and recovery protection",len(expected))


if __name__=="__main__":
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument('candidate',type=Path)
    args = parser.parse_args()
    for test in (lambda stage: boss_health(stage,args.candidate),dispatch,grabs,wall,controls):
        stage = cart.ROOT/"build/batman-robin"/uuid4().hex
        stage.mkdir()
        try:
            test(stage)
        finally:
            rmtree(stage)
