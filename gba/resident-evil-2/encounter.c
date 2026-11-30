#include "encounter.h"
#include "progress.h"
#include "actor.h"

static const uint8_t *catalog;
static unsigned active_area;
static const uint8_t lane_y[]={155,123,97};
static uint32_t word(const void *p) { return *(const uint32_t *)p; }
static const uint8_t *room(unsigned area,unsigned cam)
{
    if (area>=7) return 0;
    const uint8_t *dir=catalog+word(catalog+4+4*area);
    return cam<word(dir)?dir+4+12*cam:0;
}
static const uint8_t *list(unsigned area,unsigned cam)
{
    const uint8_t *r=room(area,cam);
    return r && word(r+8)?catalog+word(r+8):0;
}
static void clear_room(unsigned cam)
{
    /* 22:60C4 counts nonempty encounters, including area's 1 continuation. */
    unsigned area=re2_progress[0x208],ordinal=0;
    if (re2_progress[0xc2]&128) { area=3; cam=0x0b; }
    else if (area==3 && cam==0x0b) return;
    const uint8_t *p=list(area,cam);
    if (!p || *p==255) return;
    for (unsigned pass=0;pass<(area==5?2u:1u);++pass) {
        unsigned first=area==5 && !pass;
        unsigned a=first?1:area;
        const uint8_t *dir=catalog+word(catalog+4+4*a);
        unsigned limit=first?word(dir):cam;
        for (unsigned c=0;c<limit;++c) {
            p=list(a,c);
            if (p && *p!=255) ++ordinal;
        }
    }
    if (ordinal<48) re2_progress[0x253+ordinal/8]&=(uint8_t)~(1u<<(ordinal&7));
}
static void swap_history(void)
{
    for (unsigned i=0;i<12;++i) {
        uint8_t v=re2_progress[0x23b+i];
        re2_progress[0x23b+i]=re2_progress[0x247+i];
        re2_progress[0x247+i]=v;
    }
}
void re2_encounter_init(const uint8_t *assets)
{
    catalog=assets;
    active_area=re2_progress[0x208];
    for (unsigned i=0x23b;i<=0x252;++i) re2_progress[i]=0;
    re2_progress[0x25b]=re2_progress[0x25c]=re2_progress[0x25f]=255;
    re2_progress[0x25d]=re2_progress[0x25e]=0;
}
void re2_encounter_exchange(unsigned previous)
{
    /* 22:6103 exchanges three four-byte cache records with live actors.
     * Only kind/position/HP survive; poses and counters restart on return. */
    static const uint8_t keep[]={0,1,0,1,1,0,0,1,1,1,1,0,0,1};
    static const uint8_t idle[]={0x12,0x11,0x1a,0x10};
    for (unsigned i=0;i<3;++i) {
        uint8_t *a=re2_progress+0x217+9*i;
        uint8_t *c=re2_progress+0x23b+12*previous+4*i;
        if (!a[6] || a[0]>=sizeof(keep) || !keep[a[0]])
            for (unsigned j=0;j<6;++j) a[j]=0;
        unsigned kind=c[0],pos=c[1],x=c[2],hp=c[3];
        c[0]=a[0]; c[1]=a[1]; c[2]=a[2]; c[3]=a[6];
        a[0]=kind; a[1]=pos; a[2]=x; a[3]=lane_y[pos&15];
        unsigned roll=re2_actor_random(4);
        a[4]=kind==10?8+roll/2:kind==12?roll/2:idle[roll];
        a[5]=0; a[6]=hp;
        if (kind==13) {
            a[1]=0x61; a[2]=(re2_progress[0xc2]&32)?160:180;
            a[3]=123; a[4]=(re2_progress[0xc2]&32)?6:1;
        } else if (kind==8) {
            unsigned left=re2_progress[0x234]>=re2_progress[0x64];
            a[1]=left?0x21:0x61; a[2]=left?35:165;
            a[3]=123; a[4]=left?0:1;
        } else if (kind==7 || kind==9) {
            unsigned left=re2_progress[0x234]>=(kind==9?100:re2_progress[0x64]);
            unsigned depth=re2_progress[0x233]&15;
            a[1]=(left?0x20:0x60)|depth;
            a[2]=kind==7?(left?10:190):(left?20:180);
            a[3]=lane_y[depth];
            a[4]=kind==7?(left?6:7):(left?1:0)+re2_actor_random(2)*10;
        }
    }
}
unsigned re2_encounter_enter(void)
{
    unsigned area=re2_progress[0x208],cam=re2_progress[0x209];
    if (area!=active_area) re2_encounter_init(catalog);
    /* 22:6053 clears an encounter only when its remaining live count is 0. */
    unsigned present=0,living=0;
    for (unsigned i=0;i<3;++i) {
        const uint8_t *a=re2_progress+0x217+9*i;
        present+=a[0]!=0;
        living+=a[6]!=0;
    }
    unsigned dead=(uint8_t)(present-living),count=re2_progress[0x25d];
    if (dead) {
        unsigned remaining=(uint8_t)(count-dead);
        re2_progress[0x25d]=(remaining&128)?0:remaining;
        if (!remaining || (remaining&128)) clear_room(re2_progress[0x25f]);
    }
    unsigned near=re2_progress[0x25b],far=re2_progress[0x25c];
    unsigned old=re2_progress[0x25f],counts=re2_progress[0x25e];
    unsigned restored=cam==near || cam==far;
    if (cam==near) {
        re2_encounter_exchange(0);
        re2_progress[0x25b]=old;
        re2_progress[0x25e]=(counts&0xf0)|re2_progress[0x25d];
        re2_progress[0x25d]=counts&15;
    } else {
        if (cam==far) re2_encounter_exchange(1);
        swap_history();
        if (cam!=far) re2_encounter_exchange(0);
        re2_progress[0x25c]=near;
        re2_progress[0x25b]=old;
        re2_progress[0x25e]=(uint8_t)((counts<<4)|re2_progress[0x25d]);
        if (cam==far) re2_progress[0x25d]=counts>>4;
    }
    re2_progress[0x25f]=cam;
    return restored;
}
unsigned re2_encounter_follow(void)
{
    /* 20:4E51: only the most recent room can supply a pursuer. */
    const uint8_t *p=list(re2_progress[0x208],re2_progress[0x25f]);
    if (!p || (re2_progress[0xc4]&64)) return 0;
    while (*p!=255) p+=4;
    for (++p;*p!=255;p+=3) if (*p==re2_progress[0x25b]) break;
    if (*p==255) return 0;
    unsigned depth=p[1]&15,x=p[2];
    unsigned player_depth=re2_progress[0x233]&15;
    unsigned occupied=1;
    for (unsigned i=0;i<3;++i) {
        const uint8_t *a=re2_progress+0x217+9*i;
        if (a[0] && !(re2_progress[0xc3]&(32u<<i)) && (a[1]&15)==0) ++occupied;
    }
    if (player_depth!=0) --occupied;
    if (occupied>=3 || (occupied==2 && player_depth!=0)) return 0;
    /* 20:4EEC swaps the saved register pairs. The obstruction lane/X
     * consequently come from (previous camera + 1), not the spawn row.
     * 4DE0/4DE7 advance the cursor before 4E0C adds eight more bytes. */
    for (unsigned offset=0x217;offset<=0x233;) {
        const uint8_t *a=re2_progress+offset;
        if (a[0] && (a[1]&15)==0) {
            int distance=(int)a[2]-((int)re2_progress[0x25b]+1);
            if (distance<0) distance=-distance;
            if (distance<18 && a[6]) return 0;
        }
        offset+=a[0]?10:9;
    }
    unsigned slots=0;
    for (unsigned i=0;i<3;++i) slots+=re2_progress[0x217+9*i]!=0;
    if (slots==3 || re2_actor_random(120)!=100) return 0;
    static const uint8_t allowed[]={0,1,0,1,1,0,0,0,0,0,1,0,1,1};
    for (unsigned i=0;i<3;++i) {
        uint8_t *c=re2_progress+0x23b+4*i;
        unsigned kind=c[0];
        if (kind>=sizeof(allowed) || !allowed[kind]) continue;
        if (kind==13 && re2_progress[0x234]>100) return 0;
        unsigned slot=0;
        while (re2_progress[0x217+9*slot]) ++slot;
        uint8_t *a=re2_progress+0x217+9*slot;
        static const uint8_t idle[]={0x28,1,0x11,0};
        a[0]=kind; a[1]=p[1]; a[2]=x; a[3]=lane_y[depth];
        unsigned direction=(p[1]>>4)/2;
        a[4]=kind<=9?idle[direction]:kind==10?(direction==3):kind==12?2+direction/2:2;
        a[5]=0; a[6]=c[3]; a[7]=0; a[8]=8;
        c[0]=0;
        if (!(re2_progress[0x23b]|re2_progress[0x23f]|re2_progress[0x243])) {
            re2_progress[0x25e]&=0xf0;
            clear_room(re2_progress[0x25b]);
        }
        return slot+1;
    }
    return 0;
}
