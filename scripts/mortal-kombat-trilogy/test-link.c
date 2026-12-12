/* Exercise the converted ROM with two independent mGBA 0.10 cores and
   the library's GBA multiplayer driver. Inputs enter through the keypad. */
#include <mgba/core/core.h>
#include <mgba/internal/gba/gba.h>
#include <mgba/internal/gba/sio/lockstep.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void quiet(struct mLogger *log,int cat,enum mLogLevel level,const char *fmt,va_list args) { (void)log; (void)cat; (void)level; (void)fmt; (void)args; }
static struct mLogger logger={quiet,0};
static struct mCore *cores[2];
static struct GBASIOLockstep bus;
static struct GBASIOLockstepNode nodes[2];
static int running[2]={1,1}, credits, waits;
static unsigned transfers;
static uint64_t cycles[2];
static uint32_t last[2];

static bool signal_peer(struct mLockstep *lock,unsigned mask)
{
    (void)lock;
    waits &= ~mask;
    if(!waits && !running[0]) { running[0]=1; return true; }
    return false;
}
static bool wait_peer(struct mLockstep *lock,unsigned mask)
{
    if(lock->transferActive==TRANSFER_STARTED) transfers++;
    int active=running[0];
    waits|=mask; running[0]=0;
    return active;
}
static void add_cycles(struct mLockstep *lock,int id,int32_t count)
{
    (void)lock;
    if(!id && ((struct GBA *)cores[1]->board)->sio.mode>SIO_MULTI) return;
    credits+=count;
    if(!id) {
        if(!running[1]) nodes[1].nextEvent+=credits;
        running[1]=1;
    }
}
static int32_t use_cycles(struct mLockstep *lock,int id,int32_t count)
{
    (void)lock; (void)id;
    credits-=count;
    if(credits<=0) running[1]=0;
    return credits;
}
static int32_t unused(struct mLockstep *lock,int id) { (void)lock; (void)id; return credits; }
static void unload(struct mLockstep *lock,int id)
{
    if(id) { credits=0; signal_peer(lock,2); }
    else credits+=nodes[0].eventDiff;
    running[1]=1;
}
static void frames(int n,int p1,int p2)
{
    cores[0]->setKeys(cores[0],p1); cores[1]->setKeys(cores[1],p2);
    uint64_t end=cycles[0]+280896ull*n;
    while(cycles[0]<end) {
        assert(running[0] || running[1]);
        int i=!running[0] || (running[1] && cycles[1]<cycles[0]);
        cores[i]->runLoop(cores[i]);
        uint32_t now=mTimingCurrentTime(&((struct GBA *)cores[i]->board)->timing);
        cycles[i]+=(uint32_t)(now-last[i]); last[i]=now;
    }
}
static int read16(int i,unsigned address) { return cores[i]->busRead16(cores[i],address); }
static int health(int side,int i)
{
    int hp=0;
    for(int k=0;k<75;k++) {
        int x=(side?141:28)+k;
        unsigned address=0x06008c00+(60+x/8)*32+((x%8)/4)*2;
        if(((read16(i,address)>>((x&3)*4))&15)==3) hp++;
    }
    return hp;
}
/* Check the tile bytes on both machines. The two players face opposite
   directions and occupy separate twelve-block regions of OBJ VRAM. */
static int has_pose(int machine,int side,unsigned pool,unsigned pose)
{
    struct mCore *core=cores[machine];
    int count=core->busRead8(core,pose+5);
    if(!count || count>12) return 0;
    for(int part=0;part<12;part++) {
        unsigned slot=21+22*side-part;
        if((read16(machine,0x07000000+8*slot)&512)!=(part<count?0:512)) return 0;
    }
    for(int part=0;part<count;part++) {
        unsigned record=pose+18+4*part;
        unsigned tile=core->busRead8(core,record)+256*(core->busRead8(core,record+1)&127);
        unsigned dest=0x06010000+512*(12*side+part);
        for(int off=0;off<512;off+=2)
            if(read16(machine,dest+off)!=read16(machine,pool+512*tile+off)) return 0;
    }
    return 1;
}
static void special_test(char **argv)
{
    unsigned base=0x08000000+atoi(argv[3]);
    unsigned pool=base+cores[0]->busRead32(cores[0],base);
    int slot=atoi(argv[4]),move=atoi(argv[5]);
    unsigned pose=base+cores[0]->busRead32(cores[0],base+4+4*(55*slot+move));
    int count=cores[0]->busRead8(cores[0],pose++);
    int ticks,p1,p2,seen=0;
    while(scanf("%d%d%d",&ticks,&p1,&p2)==3) {
        for(int i=0;i<ticks;i++) {
            frames(1,p1,p2);
            unsigned p=pose;
            for(int j=0;j<count;j++) {
                /* Ignore startup poses shared with another command. */
                int unique=slot==0 && move==29?j>=5:slot==7 && move==29?j<2:1;
                if(unique) for(int machine=0;machine<2;machine++) for(int side=0;side<2;side++)
                    if(has_pose(machine,side,pool,p)) seen|=1<<(machine*2+side);
                p+=16+4*cores[0]->busRead8(cores[0],p+5);
            }
        }
    }
    fprintf(stderr,"slot %d action %d P1/P2 pose mask %x\n",slot,move,seen);
    assert(seen==15);
}
int main(int argc,char **argv)
{
    assert(argc==2 || argc==3 || argc==6);
    mLogSetDefaultLogger(&logger);
    for(int i=0;i<2;i++) {
        cores[i]=mCoreFind(argv[1]); assert(cores[i] && cores[i]->init(cores[i]));
        mCoreInitConfig(cores[i],NULL);
        mCoreConfigSetDefaultIntValue(&cores[i]->config,"useBios",0);
        mCoreConfigSetDefaultValue(&cores[i]->config,"idleOptimization","ignore");
        mCoreLoadConfig(cores[i]);
        cores[i]->setVideoBuffer(cores[i],calloc(240*160,sizeof(color_t)),240);
        assert(mCoreLoadFile(cores[i],argv[1])); cores[i]->reset(cores[i]);
    }
    mLockstepInit(&bus.d); GBASIOLockstepInit(&bus);
    bus.d.signal=signal_peer; bus.d.wait=wait_peer; bus.d.addCycles=add_cycles;
    bus.d.useCycles=use_cycles; bus.d.unusedCycles=unused; bus.d.unload=unload;
    for(int i=0;i<2;i++) {
        GBASIOLockstepNodeCreate(&nodes[i]); assert(GBASIOLockstepAttachNode(&bus,&nodes[i]));
        GBASIOSetDriver(&((struct GBA *)cores[i]->board)->sio,&nodes[i].d,SIO_MULTI);
    }
    frames(31,0,0); frames(4,8,8); frames(4,0,0);
    frames(4,16,16); frames(4,0,0);
    frames(4,1,0); frames(21,0,0); frames(4,0,1); frames(24,0,0);
    assert(!(read16(0,0x07000000+8*46)&512) && !(read16(1,0x07000000+8*46)&512));
    if(argc==6) {
        for(char *p=argv[2];*p;p++) {
            int key=*p=='R'?16:*p=='L'?32:128;
            frames(3,key,key); frames(3,0,0);
        }
    } else {
        frames(3,16,16); frames(3,0,0); frames(3,16,16); frames(3,0,0);
        frames(3,128,128); frames(3,0,0); frames(3,0,16); frames(3,0,0);
    }
    frames(3,1,0); frames(12,0,0); frames(3,0,1); frames(220,0,0);
    for(int i=0;i<2;i++) {
        assert(!(read16(i,0x07000000+8*49)&512));
        assert(health(0,i)==75 && health(1,i)==75);
    }
    if(argc==6) { special_test(argv); return 0; }
    if(argc==3 && argv[2][0]=='p') {
        /* Ermac (P1, 29) and Noob (P2, 28) each fire left on the pad.
           Let each shot land separately after the caster recovers. */
        int side=argv[2][1]=='2';
        int command[]={128,128|32,32,512};
        for(int i=0;i<4;i++) frames(5,side?0:command[i],side?command[i]:0);
        frames(165,0,0);
        for(int i=0;i<2;i++) {
            fprintf(stderr,"P%d shot on console %d: %d/%d\n",side+1,i+1,health(0,i),health(1,i));
            assert(health(side,i)==75 && health(!side,i)==67);
        }
        return 0;
    }
    if(argc==3) {
        frames(5,128,128); frames(5,128|32,128|32);
        frames(5,32,32); frames(5,512,512);
        int together=0,steps=0;
        int previous=read16(0,0x04000120)&0x3c00;
        for(int tick=0;tick<120;tick++) {
            frames(1,0,0);
            int next=read16(0,0x04000120)&0x3c00;
            if(((next-previous)&0x3c00)==0x400) steps++;
            previous=next;
            /* draw_parts assigns the first visible block the last OAM slot. */
            if(!(read16(0,0x07000000+8*61)&512) && !(read16(0,0x07000000+8*73)&512)) together++;
        }
        fprintf(stderr,"%d/120 consecutive cable ticks, both projectile sprites active for %d refreshes\n",steps,together);
        assert(together>20 && steps>=118);
        return 0;
    }
    frames(4,1,1); frames(50,0,0);
    assert(health(0,0)==75 && health(1,0)==75);
    /* Finish the whiff before walking. Both ninjas advance half a pixel per tick. */
    frames(90,16,32);
    for(int hit=0;hit<35;hit++) {
        if(hit==16) frames(35,0,32);
        frames(4,hit<16?1:0,hit<16?0:1); frames(4,0,0);
    }
    frames(10,0,0);
    fprintf(stderr,"%u transfers; health %d/%d and %d/%d\n",transfers,health(0,0),health(1,0),health(0,1),health(1,1));
    assert(health(0,0)<75 && health(1,0)<75);
    assert(health(0,0)==health(0,1) && health(1,0)==health(1,1));
    return 0;
}
