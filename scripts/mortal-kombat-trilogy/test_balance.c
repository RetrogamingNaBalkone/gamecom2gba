/* Run the native round on the host. The driver stubs only audio and MMIO. */
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
static int guarded;
#include "main.c"

static int slots[]={3,8,4,0,1,5,12,9,2,11,10,6,7};
static int tape[13][2][64],len[13][2];

static void matrix(int seeds)
{
    puts("fighter,opponent,level,seed,policy,win,dealt,taken,ticks,hits,blocks,hp,perfect,unanswered,locked,casts,timeout,chain");
    for(int f=0;f<13;f++) for(int o=0;o<13;o++)
    for(int level=2;level<=3;level++) for(int seed=1;seed<=seeds;seed++)
    for(int policy=0;policy<7;policy++) {
        struct Match m={.timer=1,.aggressor=1,.difficulty=level,.random=seed*2654435761u,
                        .floor=o==9?10:o==10?11:0};
        struct Arena a;
        arena_init(&a,(1+m.floor)%10);
        init_round(&m,slots[f],slots[o]);
        struct Fighter *p=&m.player,*q=&m.cpu;
        int previous=0,hits=0,blocks=0,run=0,best=0,locked=0,ready=1,casts=0,chain=0,longest=0;
        for(int i=-150;!m.over;i++) {
            int k=0,dx=(q->x-p->x)/16,forward=dx>=0?RIGHT:LEFT;
            if(i>=0) {
                if(policy<2) {
                    k=tape[f][policy][i%len[f][policy]];
                    if(forward==LEFT) k=(k&~48)|((k&16)<<1)|((k&32)>>1);
                } else if(policy==4)
                    k=(i%68<5?UP|forward:0)|(i%68==26?B:0);
                else if(abs(dx)>32) k=forward;
                else if(i%8<4) k=policy==2?A:policy==3?B:policy==5?(forward^48)|256:DOWN|A;
            }
            int hp=p->hp,v=q->hp,old=p->action;
            if(controllable(q->action)) ready=1;
            match_tick(&m,k,k&~previous,0,0);
            previous=k;
            if(!m.over) arena_follow(&a,&m);
            if(policy<2 && p->action==29-policy && p->action!=old) casts++;
            if(p->hp<hp) run=0;
            if(q->hp<v) {
                if(guarded) blocks++;
                else {
                    hits++;
                    if(!ready) locked++;
                    chain=ready?1:chain+1;
                    if(chain>longest) longest=chain;
                    ready=0;
                    if(++run>best) best=run;
                }
            }
        }
        printf("%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n",
               f,o,level,seed,policy,m.wins,75-q->hp,75-p->hp,m.frames-150,
               hits,blocks,p->hp,m.wins && p->hp==75,best,locked,casts,m.frames==6090,longest);
    }
}

/* Validate the modifier path independently of AI timing and range. */
static void modifiers(void)
{
    for(int low=0;low<2;low++) for(int full=0;full<3;full++)
    for(int special=0;special<2;special++) for(int block=0;block<2;block++) {
        struct Match m={.aggressor=1,.instant=full==2,.low_damage=low};
        m.player.meter=full==1?70:0;
        int damage=contact_damage(&m,&m.player,8,special,block);
        int expected=block?(full && !low?2+special:1):8+(full?6:0)-5*low;
        assert(damage==expected && m.player.meter==(full?70:block?2:7));
    }
}

/* Modes in output order after range: idle, guard, duck, jump, wall,
   punch, wall guard, crouch guard and a jump timed to the idle contact.
   Gap 161 is a separate miss trace for marker and recovery timing. */
static void audit(int f,int move)
{
    int first=-1,last=-1,active=0,end=0,travel=0,limit=0;
    int lo=0,hi=0,reach[9]={0},impact[161]={0},again=0,hit=-1,fx=0,damage=0,delay=0;
    for(int mode=0;mode<9;mode++) for(int gap=16;gap<=(mode?160:161);gap++) {
        int wall=mode==4 || mode==6;
        if(mode==8 && !impact[gap]) continue;
        struct Match m={.linked=1,.frames=150,.right_wall=wall};
        struct Fighter *p=&m.player,*q=&m.cpu,*e=m.effects;
        int x=wall?192-gap:16;
        init_fighter(p,slots[f],x,1);
        init_fighter(q,0,x+gap,-1);
        action(p,move);
        fx=casts_projectile(p);
        int key=(mode==1 || mode==6)?512:mode==2?DOWN:mode==3?UP:mode==5?A:0;
        for(int t=0;t<600;t++) {
            if(mode==0 && gap==161) {
                if(!end && p->action!=move) end=t;
                int dx=p->x/16-x;
                if(abs(dx)>abs(travel)) travel=dx;
            }
            if(p->action!=move && !e->sequence) {
                if(!mode && gap==161) limit=t;
                break;
            }
            if(!mode && gap==161) {
                // Suppress hits to trace the entire attack and effect.
                q->action=MOVE_HIT;
                q->left=1000;
            }
            if(!mode && gap==161 && (fx?(e->sequence?e->frame[6]:p->frame[6] &&
                !p->emitted && combat_data()[word(combat_data()+4+4*(p->id*ACT_COUNT+move+14))+7]):
                p->action==move && p->frame[6])) {
                if(first<0) first=t;
                last=t;
                active++;
            }
            int prior=key;
            if(mode==7) key=t<6?DOWN:DOWN|512;
            if(mode==8) key=t==clamp(impact[gap]-26,0,600)?UP:0;
            int edge=mode==5?(t%8==0?A:0):t?(key&~prior):key;
            match_tick(&m,0,0,key,edge);
            if(q->hp<75) {
                if(!mode) {
                    if(!lo) lo=gap;
                    hi=gap;
                    damage=75-q->hp;
                    assert(q->action==MOVE_SPECIAL_HIT || q->action==MOVE_LAND);
                    impact[gap]=t+1;
                    if(gap==48 || hit<0) {
                        hit=t;
                        delay=gap;
                        again=t+1;
                        while((p->action==move || e->sequence) && again<600) {
                            match_tick(&m,0,0,0,0);
                            again++;
                        }
                    }

                }
                if(gap<=160 && mode!=5 && ((mode!=1 && mode!=6) || q->hp==74)) reach[mode]++;
                break;
            }
            if(p->hp<75) { if(gap<=160 && mode==5) reach[5]++; break; }
        }
    }
    printf("%d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d\n",
        f,move,fx,first,last,active,end,limit,travel,delay,hit,damage,
        lo,hi,reach[0],reach[1],reach[2],reach[3],reach[4],reach[5],reach[6],reach[7],reach[8],again);
}
int main(int argc,char **argv)
{
    FILE *in=fopen(argv[1],"rb");
    if(!in || fread(storage,1,sizeof storage,in)<=1000000) return 1;
    fclose(in);
    for(int f=0;f<13;f++) for(int j=0;j<2;j++) {
        if(scanf("%d",&len[f][j])!=1 || len[f][j]<1 || len[f][j]>64) return 1;
        for(int i=0;i<len[f][j];i++) if(scanf("%d",&tape[f][j][i])!=1) return 1;
    }
    modifiers();
    if(argc>2) matrix(atoi(argv[2]));
    else {
        puts("cart action effect first last active end repeat travel gap hit damage min max idle guard duck jump wall punish wall_guard low_contact timed_jump repeat_hit");
        for(int f=0;f<13;f++) for(int move=28;move<=29;move++) audit(f,move);
    }
}
