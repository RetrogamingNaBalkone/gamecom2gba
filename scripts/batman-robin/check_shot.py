"""Exercise the cartridge's ordinary projectile collision paths and the port on ARM."""
from shutil import rmtree
from uuid import uuid4

from check_decisions import reference,cart,run_probe
from hashlib import sha256
from zipfile import ZipFile


def rows(data):
    for frame in range(1,5):
        for axis in ("x","y"):
            # Camera (1000,239), snake Y=384. Shot sweeps X=90..130.
            x = "1000+value" if axis=="x" else "1110"
            y = "384" if axis=="x" else "239+value"
            height = data[0x4afd4+7*(frame-1)+6]
            setup = f"""
                wb(c,0x28,0x25); wb(c,0xc8,7); wb(c,0xd2,0);
                wb(c,0xf1,{frame}); ww(c,0xf2,{x}); ww(c,0xf4,384);
                wb(c,0xfe,{height}); wb(c,0xf7,1+value%3);
                ww(c,0xf90c,0); wb(c,0x289,0); wb(c,0x292,5);
                ww(c,0x293,1090); ww(c,0x295,1130);
                ww(c,0x297,{y}-10); ww(c,0x299,{y});
            """
            yield (0x26,0x6d5e,0x68dd,0x6d84,setup,
                   "at==0x68dd ? rb(c,0xf1)*16+rb(c,0xf6)*2+(rb(c,0xf7)&3) : 0",
                   (frame,axis))
    # 26:77AE preserves the last FE. Same FA31 pose, three previous actors.
    for offset in (0x4a86c,0x4a158+13*7,0x4a158):
        height = data[offset+6]
        yield (0x26,0x77ab,0x77e5,0x77f4,f"""
            wb(c,0xc8,3); wb(c,0xd2,0); wb(c,0xf1,22);
            ww(c,0xf2,1096); ww(c,0xf4,140); wb(c,0xfe,{height}); wb(c,0xf7,3);
            ww(c,0xf90c,0); wb(c,0x289,0); wb(c,0x292,5);
            ww(c,0x293,1090); ww(c,0x295,1130);
            ww(c,0x297,value-10); ww(c,0x299,value);
        ""","at==0x77e5 && !(rb(c,0xf7)&3)",("gun",height))
    # 21:782A fetches each delta after launch, including the terminator.
    for left in (0,1):
        for step in range(1,6):
            yield (0x21,0x782a,0x784e,0,f"""
                wb(c,3,128+32*{left}+{step-1}); wb(c,0x20d,value);
                wb(c,0x20e,109); ww(c,0xc4,1000); ww(c,0xc6,239);
            ""","rb(c,0x20c) ? rw(c,0x293)+rw(c,0x295)-2000-value+51 : 0",
                   ("sweep",left,step))
    # 6E47 runs when pose 5 expires. Inspect the score in hundreds and EA.
    yield (0x26,0x6e47,0x6d83,0x6df4,
           """wb(c,0xf7,0); wb(c,0xea,3); wb(c,0xf1,5);
              ww(c,0x2c4,0); ww(c,0x2c6,0);""",
           "rb(c,0xf1)*100+rb(c,0xea)*10+rb(c,0x2c5)",None)


def compare(stage):
    with ZipFile(cart.ROOT/"originals/batman-robin/Batman & Robin (USA).zip") as archive:
        data = next(raw for name in archive.namelist()
                    if sha256(raw:=archive.read(name)).hexdigest()==cart.SHA256)
    tests = list(rows(data))
    values = reference(stage,tests,200)
    for i,test in enumerate(tests):
        row = values[i*256:i*256+256]
        valid = [j for j,v in enumerate(row) if v]
        print(test[-1],len(valid),valid[:1],valid[-1:])
    assert set(values[-256:])=={625}
    street = (cart.ROOT/"gba/batman-robin/street.h").read_text()
    def function(name):
        start = street.index(name)
        return street[start:street.index("\n}",start)+2]
    # Only inject the header offsets used by the head poses. No game art.
    head = [data[0x4afd4+7*i+6]<<24 for i in range(4)]
    source = """
#include <stdint.h>
%s
typedef struct { int left,right,top,bottom; } StrikeBounds;
#define strike_bounds(a,b) 0
#define hero_hit(...) 0
#define damage_hero(a) ((void)0)
#define enemy_bar(...) ((void)0)
#define hud_number(...) ((void)0)
#define second_gates(a) ((const uint16_t*)0)
#define factory_data() ((const uint16_t*)0)
#define street_limits() ((const uint16_t*)0)
static const uint32_t objects[37] = { [25]=116,120,124,128,%s };
static const uint32_t *upper_objects(void) { return objects; }
static const int8_t delta[] = {%s};
#define trajectories() delta
#define show_hit(st,h,l) ((st)->bar_timer=15)
%s
%s
%s
static const unsigned short expected[][256] = {%s};
static int check(void) {
    StreetState *s=(StreetState*)0x02000000;
    s->section=7;
    s->camera=1000;
    s->view_y=239;
    s->shot_age=3;
    for(int i=0;i<11;i++) for(int t=0;t<256;t++) {
        Patrol *p=&s->snake;
        p->frame=1+i/2; p->timer=2; p->x=1000+(i%%2 ? 110 : t);
        p->y=384; p->lives=1+(t&1)+(t>>1&1);
        s->shot_dir=t&1 ? -1 : 1;
        s->shot_x=t&1 ? 90 : 130;
        s->shot_y=i%%2 ? t : 145;
        s->shot_kind=(t>>1)&1;
        s->remaining=3; s->score=0; s->bar_timer=0;
        if(i>=8) {
            s->rear.frame=i==8 ? 0 : i==9 ? 14 : 1;
            s->rear.x=1010; s->rear_type=2;
            s->shot_y=t;
            int h=gallery_anchor(s);
            if((actor_hit(s,96,140,h,0)==2)!=expected[i][t]) return 0x40000+i*256+t;
            continue;
        }
        snake_step(s);
        int hit=p->frame==5 ? p->frame*16+p->timer*2+p->lives : 0;
        if(hit!=expected[i][t]) return 0x10000+i*256+t;
        if(!hit) continue;
        for(int k=0;k<5;k++) {
            if(p->frame!=5 || s->score || s->remaining!=3 || !s->bar_timer) return 0x20000;
            snake_step(s);
        }
        if(p->frame!=6 || s->remaining!=2 || s->score!=500 || p->timer!=5) return 0x30000;
    }
    for(int i=0;i<10;i++) for(int t=0;t<256;t++) {
        s->shot_x=t; s->shot_y=109; s->shot_dir=i<5 ? 1 : -1;
        s->shot_age=2*(1+(i<5 ? i : i-5));
        projectile_step(s);
        int x=s->shot_age ? s->shot_x+51 : 0;
        if(x!=expected[11+i][t] || s->shot_y!=109) return 0x50000+i*256+t;
    }
    return 0x600d;
}
void play(void) {
    *(volatile unsigned *)0x03000000 = check();
    for (;;) {}
}
""" % (street.split("} StreetState;")[0]+"} StreetState;",
       ",".join(map(str,head)),",".join(map(str,data[0x47ebc:0x47ec8])),
       "static const uint32_t scene_data[202] = { [146]=800,[159]=804,[200]="+
       str(data[0x4a158+6]<<24)+"u,"+str(data[0x4a158+13*7+6]<<24)+"u };\n"+
       "#define scene() scene_data\n"+function("static int guard_anchor(")+"\n"+
       function("static int gallery_anchor(")+"\n"+
       function("static void projectile_step(")+"\n"+function("static int shot_hits(")+"\n"+
       function("static inline __attribute__((always_inline)) int actor_hit"),
       function("static void defeat("),function("static void snake_step("),
       ",".join("{"+",".join(map(str,values[i:i+256]))+"}" for i in range(0,len(values)-256,256)))
    run_probe(stage,source,180)


if __name__=="__main__":
    stage = cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        compare(stage)
    finally:
        rmtree(stage)
