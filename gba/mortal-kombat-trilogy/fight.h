#include <stdint.h>

enum { MOVE_IDLE, MOVE_BACK, MOVE_JUMP=5, MOVE_FORWARD=11, MOVE_BLOCK=13,
       MOVE_HIGH_KICK, MOVE_LOW_KICK, MOVE_RUN, MOVE_CROUCH=17, MOVE_LOW_BLOCK=21,
       MOVE_PUNCH=22, MOVE_DEFEAT=26, MOVE_RECOIL=34, MOVE_HIT=35, MOVE_LAND=37, MOVE_TUMBLE=38, MOVE_SPECIAL_HIT=41 };
enum { ACT_COUNT=55, ACTOR_SLOTS=22, VICTIM_BASE=46 };
struct Fighter {
    const uint8_t *frame, *sequence, *uploaded;
    int command_step[2], deadline[2];
    uint16_t prior_keys, held_punch;
    uint8_t attack_left, attack_span, pose_units, jump_age;
    int cart_id;
    union { int emitted; const uint8_t *air_frame; int strike_ticks; };
    int motion_remainder[2];
    uint8_t intro, run_window, run_ticks, run_recovery;
    uint8_t laugh_step, guard_pose, jump_motion:4, windup:4, queued_strike;
    int laugh_time;
    int id, x, y, facing, action, step, left, hp, landed, meter, knockdown;
};
enum { CROUCH_HOLD=12, RUN_WINDOW=52, RUN_CAPACITY=80, RUN_RECOVERY=116 };
struct Match {
    struct Fighter player, cpu, effects[2], spray;
    int blood;
    int frames, paused, wins, losses, round, over, timer, aggressor;
    int opponents[12], floor, floors, difficulty, low_damage, instant;
    unsigned random;
    int linked, one_button, finishing, finish_move, finish_step[4], finish_previous, finish_wait, finish_idle;
    int think, last_hp[2], last_seconds, flawless_played, finish_age, chain, pose_fraction;
    int left_wall, right_wall;
    int full_ticks[2], finish_hits, impact;
    uint8_t jump_wait[2], jump_direction[2];
};
static const uint8_t *directories(void)
{
    return assets+32+SCENES*SCREEN_BYTES+13*FIGHTER_BYTES+1024+10*128+13*1024+26*64;
}
static unsigned word(const uint8_t *p)
{
    return *(const uint32_t *)p;
}
static const uint8_t *combat_data(void)
{
    const uint8_t *base=directories();
    return base+word(base);
}
static unsigned sample_end __attribute__((section(".ewram")));
static void silence(void)
{
    MMIO16(0x040000c6)=0;
    MMIO16(0x04000102)=0;
    MMIO16(0x04000106)=0;
    MMIO16(0x04000082)=0x0b04;
    sample_end=0;
}
static void sound(int id)
{
    const uint8_t *base=directories();
    const uint8_t *audio=base+word(base+4);
    const uint8_t *clip=audio+word(audio+4*id);
    silence();
    sample_end=word(clip);
    volatile uint32_t *dma=(volatile uint32_t *)0x040000bc;
    dma[0]=(uintptr_t)(clip+4);
    dma[1]=0x040000a0;
    dma[2]=0xb6400004;
    MMIO16(0x04000100)=(uint16_t)-2840;
    MMIO16(0x04000104)=0;
    MMIO16(0x04000106)=0x84;
    MMIO16(0x04000102)=0x80;
}
static int clamp(int x,int lo,int hi)
{
    return x<lo?lo:x>hi?hi:x;
}
// LCD refreshes per pose. The countdown runs slower during the round announcement.
// Calibrated against CE (pose), CB (action) and C5 (feet) on the first Novice bout.
static int motion_id(const struct Fighter *f)
{
    return f->jump_motion?f->jump_motion:f->action;
}
static int frame_duration(const struct Fighter *f,int step,int ticks)
{
    if(step==1 && f->windup) return f->windup;
    int a=motion_id(f);
    // Shorten the two static poses before the body reaches the floor.
    if(a==MOVE_DEFEAT) return (ticks*3+1)/2;
    if(a==MOVE_CROUCH && step==1) return (ticks*7+1)/2;
    if(a==MOVE_JUMP || a==MOVE_RECOIL) return (ticks*18+2)/5;
    if(a==4 || a==10 || a==9) {
        // Takeoff overlaps the FIGHT announcement on the reference route.
        return (ticks*13+2)/4+(step==0?4:0);
    }
    if((a==MOVE_IDLE && !f->intro) || a==12 || a==MOVE_HIGH_KICK || a==MOVE_LOW_KICK ||
       a==MOVE_RUN || a==25 || a==30 || a==31 || a>=44)
        return (ticks*16+2)/5;
    return (ticks*25+3)/6;
}
#include "attack_clock.h"
static int pose_duration(const struct Fighter *f)
{
    return frame_duration(f,f->step,f->frame[0]);
}
static void enter_frame(struct Fighter *f)
{
    f->left=f->attack_left && !f->jump_motion && f->action!=9 ? attack_pose_time(f) : pose_duration(f);
    f->motion_remainder[0]=f->motion_remainder[1]=0;
    f->x=clamp(f->x+f->facing*(int8_t)f->frame[3]*16,8*16,192*16);
    f->y=clamp(f->y+(int8_t)f->frame[4]*16,20*16,155*16);
}
static void action(struct Fighter *f,int id)
{
    const uint8_t *data=combat_data();
    const uint8_t *table=data+4+4*f->id*ACT_COUNT;
    unsigned offset=word(table+4*id);
    // Motaro and Shao Khan have empty records for several human actions.
    if(!offset || !data[offset]) { id=MOVE_IDLE; offset=word(table); }
    const uint8_t *seq=data+offset;
    f->sequence=seq;
    f->frame=seq+1;
    f->step=0;
    f->action=id;
    f->attack_left=f->attack_span=id<30?attack_duration(f->cart_id,id):0;
    f->pose_units=f->jump_age=0;
    f->guard_pose=0;
    f->jump_motion=f->windup=f->queued_strike=0;
    f->emitted=0; // Also resets the shared strike counter.
    f->landed=0;
    f->knockdown=0;
    enter_frame(f);
}
static void init_fighter(struct Fighter *f,int id,int x,int facing)
{
    static const uint8_t cartridge_id[]={3,4,8,0,2,5,11,12,1,7,10,9,6};
    f->command_step[0]=f->command_step[1]=f->deadline[0]=f->deadline[1]=0;
    f->held_punch=f->prior_keys=0;
    f->laugh_step=f->laugh_time=0;
    f->cart_id=cartridge_id[id];
    f->intro=0;
    f->run_window=f->run_recovery=0;
    f->run_ticks=RUN_CAPACITY;
    f->id=id;
    f->x=x*16;
    f->y=155*16;
    f->hp=75; f->meter=0;
    f->uploaded=0;
    f->facing=facing;
    action(f,MOVE_IDLE);
}
static void tournament(struct Match *m,int player,int ladder,unsigned seed)
{
    // The cartridge generates ten distinct challengers followed by the two bosses.
    // The three shorter ladders move the bosses into the final two slots.
    int n=0;
    for(int id=0;id<13;id++) if(id!=player && id!=10 && id!=11) m->opponents[n++]=id;
    for(int i=n-1;i>0;i--) {
        seed=1664525u*seed+1013904223u;
        int j=(seed>>16)%(unsigned)(i+1);
        int temp=m->opponents[i]; m->opponents[i]=m->opponents[j]; m->opponents[j]=temp;
    }
    m->random=seed;
    m->floor=0;
    m->floors=6+2*ladder;
    m->opponents[m->floors-2]=11;
    m->opponents[m->floors-1]=10;
}
static void tower(const struct Match *m,int fighter)
{
    const uint8_t *portraits=directories()-26*64-13*1024;
    int first=clamp(m->floor-3,0,m->floors-4);
    for(int i=0;i<4;i++) {
        upload(portraits+m->opponents[first+i]*1024,0x06010000+1024*i,1024);
        object(i,123,124-40*i,2,3,32*i);
    }
    upload(portraits+fighter*1024,0x06011000,1024);
}
static void tower_player(const struct Match *m,int age)
{
    // One rung per win, including the last two fights on a scrolling ladder.
    int row=clamp(m->floor,0,3);
    int remaining=row?10-clamp(age/6,0,10):0;
    object(4,89,124-40*row+4*remaining,2,3,128);
}
static void init_round(struct Match *m,int player,int opponent)
{
    init_fighter(&m->player,player,40,1);
    init_fighter(&m->cpu,opponent,160,-1);
    m->player.intro=m->cpu.intro=1;
    m->player.left=pose_duration(&m->player);
    m->cpu.left=pose_duration(&m->cpu);
    m->effects[0].sequence=m->effects[1].sequence=m->spray.sequence=0;
    m->last_hp[0]=m->last_hp[1]=m->last_seconds=-1;
    m->finishing=m->finish_move=m->finish_previous=m->finish_wait=0;
    m->finish_idle=m->finish_hits=m->impact=0;
    m->jump_wait[0]=m->jump_wait[1]=0;
    for(int i=0;i<4;i++) m->finish_step[i]=0;
    m->think=0;
    m->full_ticks[0]=m->full_ticks[1]=0;
    m->frames=0;
    m->over=0;
    m->flawless_played=0;
    m->paused=0;
    m->round++;
}
// 22:6487/64D7 select alternate body pieces at 22:6C35. Keep the
// jump's pose clock, direction and displacement (20:52CC).
static const uint8_t *body_frame(const struct Fighter *f)
{
    return f->jump_motion?f->air_frame:f->frame;
}
static void jump_input(struct Fighter *f,int keys,int pressed)
{
    int boss=f->cart_id==9 || f->cart_id==10;
    // Allow rolling from Up to a diagonal during the first five ticks.
    // The opening vertical pose lasts four ticks on regular fighters.
    if(f->action==MOVE_JUMP) {
        int elapsed=pose_duration(f)-f->left;
        if(!boss && f->step==1) elapsed+=4;
        if((!f->step || (!boss && f->step==1)) && elapsed<=5 && (keys&UP) && (keys&(LEFT|RIGHT))) {
            int y=f->y, strike=f->queued_strike;
            action(f,keys&(f->facing>0?RIGHT:LEFT)?10:4);
            f->left-=elapsed;
            f->y=y;
            f->queued_strike=strike;
        }
    }
    if(boss) return; // 22:665A excludes both bosses.
    if(!f->queued_strike) {
        if(pressed&(B|256)) f->queued_strike=7;
        else if(pressed&A) f->queued_strike=6;
    }
    // Buffer a short tap until the diagonal jump reaches C5 <= 0x6E.
    if(!f->queued_strike || (f->action!=MOVE_JUMP && f->y>110*16 && !f->step)) return;
    if(f->action==MOVE_JUMP && (!f->step || (f->step==1 && f->left>=3))) return;
    int move=f->queued_strike==7 && f->action!=MOVE_JUMP?9:f->queued_strike;
    const uint8_t *data=combat_data();
    const uint8_t *seq=data+word(data+4+4*(f->id*ACT_COUNT+move));
    const uint8_t *pose=seq+1;
    for(int i=0;i<seq[0];i++,pose+=16+4*pose[5]) {
        if(!pose[6]) continue;
        // Air attacks inherit elapsed flight time, including a late button press.
        int limit=1+attack_limits[f->cart_id][f->action==4?13:f->action==5?14:15];
        f->attack_left=clamp(limit-f->jump_age,1,limit);
        f->jump_motion=f->action;
        f->air_frame=pose;
        f->action=move;
        f->queued_strike=0;
        return;
    }
}
static void draw_parts(struct Fighter *f,int first,int slots,int tilebase)
{
    const uint8_t *data=combat_data();
    const uint8_t *pose=body_frame(f);
    // 22:6AF2 and 20:56E5 keep the guard art over action 34's motion.
    // The two pointers at 22:6C35 + 10*ID + 6/+8 select poses 13/21.
    if(f->guard_pose) pose=data+word(data+4+4*(f->id*ACT_COUNT+f->guard_pose))+1;
    const uint8_t *p=pose+16;
    const uint8_t *tiles=data+word(data);
    int count=pose[5];
    // Accessory blocks follow the torso. Lower OAM indices draw in front.
    for(int i=0;i<slots;i++) {
        int slot=first+slots-i-1;
        if(i>=count) { hide(slot); continue; }
        int dx=(p[3]&128)?p[0]:(int8_t)p[0], dy=-(uint8_t)(-p[1]);
        int tile=(p[2]|((p[3]&127)<<8));
        int index=tilebase+i*16;
        // Each actor owns twelve fixed 32x32 tile blocks. A torso change
        // frequently reuses the legs from the preceding pose.
        if(f->uploaded!=pose) {
            const uint8_t *old=f->uploaded;
            if(!old || i>=old[5] || old[18+4*i]!=p[2] || old[19+4*i]!=p[3])
                copies[copy_count++]=(struct TileCopy){tiles+512*tile,0x06010000+32*index};
        }
        int x=(f->x>>4)+(f->facing>0?dx:-dx-32);
        // BG1 labels have priority 0. Both arena layers are behind these objects.
        object(slot,20+x,(f->y>>4)+dy,0,2,index|(1<<10));
        if(f->facing<0) shadow_oam[slot][1]|=0x1000;
        p+=4;
    }
    f->uploaded=pose;
}
static void draw_fighter(struct Fighter *f,int first)
{
    draw_parts(f,first,ACTOR_SLOTS,first?192:0);
}
#include "commands.h"

static int controllable(int a)
{
    return a==MOVE_IDLE || a==MOVE_FORWARD || a==MOVE_RUN || a==MOVE_BACK ||
           a==MOVE_BLOCK || a==MOVE_CROUCH || a==MOVE_LOW_BLOCK;
}
// 22:61EB arms the second tap on release of a forward walk. The original
// counts CPU passes, so use the measured Novice window in simulation ticks.
static void run_input(struct Fighter *f,int keys)
{
    if(f->action==MOVE_RUN) {
        // 22:6454 spends two of twenty units about every eight refreshes.
        // Exhaustion prevents another start, but does not stop a held run.
        if(f->run_ticks) f->run_ticks--;
        f->run_recovery=RUN_RECOVERY;
    } else if(f->run_recovery && !--f->run_recovery) f->run_ticks=RUN_CAPACITY;
    int input=keys&(UP|DOWN|LEFT|RIGHT|A|B|256|512);
    if(input) {
        if(input!=(f->facing>0?RIGHT:LEFT)) f->run_window=0;
        return;
    }
    if(f->action==MOVE_FORWARD || f->action==MOVE_RUN) f->run_window=RUN_WINDOW;
    else if(f->run_window) f->run_window--;
}
static int committed_strike(const struct Fighter *f)
{
    return f->action==2 || f->action==3 || (f->action>=18 && f->action<=20);
}
static int effect_active(const struct Match *m,const struct Fighter *f)
{
    return m->effects[f==&m->cpu].sequence!=0;
}
static int casts_projectile(const struct Fighter *f)
{
    if(f->action!=28 && f->action!=29) return 0;
    const uint8_t *table=combat_data()+4+4*f->id*ACT_COUNT;
    return word(table+4*(42+f->action-28))!=0;
}
// Directional input is level-sensitive on the cartridge (22:653C).
// Also retain a fresh tap for eight ticks across recovery or landing.
static void request_jump(struct Match *m,int side,int keys,int pressed)
{
    if(keys&(DOWN|512)) m->jump_wait[side]=0;
    else if(pressed&UP) {
        m->jump_wait[side]=9;
        m->jump_direction[side]=(keys|pressed)&(LEFT|RIGHT);
    } else if(m->jump_wait[side]) m->jump_wait[side]--;
}
static void control(struct Match *m,struct Fighter *f,int keys,int pressed,int separation)
{
    int side=f==&m->cpu;
    request_jump(m,side,keys,pressed);
    run_input(f,keys);
    // PlayStation D,D,LP. The cartridge has only one punch button.
    if(f->cart_id==10) {
        int direction=keys&(LEFT|RIGHT|UP|DOWN);
        if(f->laugh_time && !--f->laugh_time) f->laugh_step=0;
        if(direction==DOWN && !(f->prior_keys&DOWN)) {
            f->laugh_step=f->laugh_step==1?2:1;
            f->laugh_time=15;
        }
        if(f->laugh_step==2 && (pressed&A) && controllable(f->action) && (!direction || direction==DOWN)) {
            f->laugh_step=f->command_step[0]=f->command_step[1]=0;
            f->prior_keys=keys;
            action(f,MOVE_IDLE);
            sound(20);
            return;
        }
        if((direction && direction!=DOWN) || (pressed&(A|B|256|512))) f->laugh_step=0;
    }
    int special=special_input(f,keys);
    int locked=committed_strike(f) && f->strike_ticks && !f->landed;
    // 22:62A3 checks bit 4 even after the casting animation has ended.
    if(special && !locked && !effect_active(m,f) && f->y==155*16 && f->action!=28 && f->action!=29) {
        m->jump_wait[side]=0;
        action(f,special);
        sound(9);
        return;
    }
    if(f->action==MOVE_JUMP || f->action==10 || f->action==4) {
        jump_input(f,keys,pressed);
        return;
    }
    if(controllable(f->action) && ((keys&UP) || m->jump_wait[side]) && !(keys&(DOWN|512))) {
        f->run_window=0;
        int direction=keys|pressed;
        if(m->jump_wait[side] && !(direction&(LEFT|RIGHT))) direction|=m->jump_direction[side];
        m->jump_wait[side]=0;
        action(f,direction&(f->facing>0?RIGHT:LEFT)?10:direction&(LEFT|RIGHT)?4:MOVE_JUMP);
        jump_input(f,keys,pressed);
        return;
    }
    if(!controllable(f->action)) return;
    int forward=f->facing>0?RIGHT:LEFT;
    int back=f->facing>0?LEFT:RIGHT;
    int move=MOVE_IDLE;
    int crouched=f->action==MOVE_CROUCH || f->action==MOVE_LOW_BLOCK;
    int regular=f->cart_id!=9 && f->cart_id!=10;
    if(regular && (keys&DOWN) && (pressed&(A|B|256))) crouched=1;
    int retreat=f->action==MOVE_BACK || (regular && (keys&back));
    // 22:6431 requires Down on the attack sample. On release the
    // current crouch finishes before standing input resumes.
    if(crouched && !(keys&DOWN)) {
        if(!(keys&(LEFT|RIGHT|UP))) {
            if(f->left==1 && f->step+1==f->sequence[0]) action(f,MOVE_IDLE);
            return;
        }
        pressed&=~(A|B|256);
        keys&=~512;
    }
    if(pressed&A) move=crouched?18:separation<=23?MOVE_PUNCH:12;
    else if(pressed&B) move=crouched?19:retreat?2:separation<=23?23:MOVE_HIGH_KICK;
    else if(pressed&256) move=crouched?20:retreat?3:separation<=23?24:MOVE_LOW_KICK;
    else if(keys&512) move=crouched?MOVE_LOW_BLOCK:MOVE_BLOCK;
    else if(keys&DOWN) move=MOVE_CROUCH;
    else if(keys&forward) {
        // 22:6393 skips Motaro and Shao Khan. Keep walking on a held
        // first press, even if it lasts longer than the double-tap window.
        int start=f->run_window && f->run_ticks && f->cart_id!=9 && f->cart_id!=10;
        move=f->action==MOVE_RUN || start?MOVE_RUN:MOVE_FORWARD;
    }
    else if(keys&back) move=MOVE_BACK;
    if(move!=MOVE_IDLE) f->run_window=0;
    // 22:653C reselects action 17 while Down is held. Pose 1 is the
    // rise on release. Re-pressing Down during it returns to pose 0.
    if(move==MOVE_CROUCH && regular) {
        if(f->action!=MOVE_CROUCH || f->step) action(f,MOVE_CROUCH);
        // Tigerbyte: 10-11 refreshes from release to the rising pose.
        // advance() spends the first tick on this same input sample.
        f->left=CROUCH_HOLD;
    } else if(move!=f->action) {
        action(f,move);
        // Only keypad attacks get the short startup and limited hit window.
        // Leave CPU choices and scripted finishers on cartridge pose timing.
        if(regular && committed_strike(f)) {
            int delay=move==18?uppercut_startup[f->cart_id]:12;
            const uint8_t *next=f->frame+16+4*f->frame[5];
            if(f->sequence[0]>2 && !next[6]) {
                const uint8_t *third=next+16+4*next[5];
                if(!third[6]) return;
                f->windup=(delay+1)/2;
            }
            f->left=delay-f->windup;
            f->strike_ticks=delay+12;
        }
    }
}
// A movement byte is the timer interval between one-pixel steps (RAM C8/C9).
// When it is six, Ermac moves 21 pixels in the first 44 LCD refreshes.
static int displacement(struct Fighter *f,int axis)
{
    int period=(int8_t)f->frame[1+axis];
    if(!period) return 0;
    int magnitude=period<0?-period:period;
    int speed=48;
    // Reptile's first blocked punch moves him from x=40 to 29 in 18 refreshes.
    if(f->action==MOVE_RECOIL) {
        // Accumulate whole pixels so facing left and right give equal travel.
        int elapsed=f->motion_remainder[axis]+40;
        int pixels=elapsed/(16*magnitude);
        f->motion_remainder[axis]=elapsed-pixels*16*magnitude;
        return period<0?-16*pixels:16*pixels;
    }
    int motion=motion_id(f);
    if(axis && motion==MOVE_JUMP) speed=45;
    if(axis && (motion==4 || motion==10 || motion==9) && !f->step && f->cart_id!=9 && f->cart_id!=10)
        speed=(f->cart_id==6 || f->cart_id==7) && motion==4?44:53;
    int elapsed=f->motion_remainder[axis]+speed;
    int distance=elapsed/magnitude;
    f->motion_remainder[axis]=elapsed-distance*magnitude;
    return period<0?-distance:distance;
}
static void advance(struct Fighter *f)
{
    // A missed keypad strike must recover. A negative count closes
    // contact even when the last extended pose has a long hold.
    if(committed_strike(f) && f->strike_ticks>0 && !--f->strike_ticks) f->strike_ticks=-1;
    // Keep the contact position for the first visible recoil pose.
    if(f->action==MOVE_RECOIL && f->left>pose_duration(f)) { f->left--; return; }
    f->x=clamp(f->x+f->facing*displacement(f,0),8*16,192*16);
    int dy=displacement(f,1);
    // The cart snaps C5 to the floor at timeout. Spread that correction
    // over the end of the descent without extending the jump.
    int motion=motion_id(f);
    if((motion==4 || motion==5 || motion==9 || motion==10) && dy>0 && f->cart_id!=9 && f->cart_id!=10) {
        int left=f->left;
        if(f->step+2==f->sequence[0]) {
            const uint8_t *next=f->frame+16+4*f->frame[5];
            left+=frame_duration(f,f->step+1,next[0]);
        } else if(f->step+1!=f->sequence[0]) left=13;
        if(f->attack_left && f->attack_left<left) left=f->attack_left;
        if(left<=(motion==9?8:12)) dy=(155*16-f->y)/left;
    }
    if(motion==MOVE_TUMBLE && f->step+1==f->sequence[0] && f->knockdown) {
        int fall=(155*16-f->y)/f->left;
        if(fall>dy) dy=fall;
    }
    f->y=clamp(f->y+dy,20*16,155*16);
    if(!f->jump_motion && (motion==4 || motion==5 || motion==10)) f->jump_age++;
    int expired=f->attack_left && !--f->attack_left;
    if(!expired && --f->left>0) return;
    if(!expired && f->attack_left && !f->jump_motion && f->step+1>=f->sequence[0]) {
        f->left=f->attack_left;
        return;
    }
    if(expired || ++f->step>=f->sequence[0]) {
        if(f->action==25) { action(f,25); return; }
        if(f->action>=VICTIM_BASE) { f->step--; f->left=32767; return; }
        if(f->action>=42) { f->sequence=0; return; }
        if(f->action!=MOVE_IDLE && f->action!=MOVE_FORWARD && f->action!=MOVE_BACK)
            f->y=155*16;
        // Bank 20:5227 consumes the knockdown flag set by 22:6BF6.
        if(f->knockdown) action(f,MOVE_LAND);
        // Skip the cartridge's idle flash after a keypad crouching attack.
        // special_input has already stored this tick's keys for either player.
        else if(f->action>=18 && f->action<=20 && f->strike_ticks && (f->prior_keys&DOWN)) {
            action(f,MOVE_CROUCH);
            f->left=CROUCH_HOLD-1; // Same remaining hold as control() followed by advance().
        }
        else action(f,controllable(f->action)?f->action:MOVE_IDLE);
    } else {
        f->frame+=16+4*f->frame[5];
        enter_frame(f);
    }
}
static void advance_opposed(struct Fighter *f,const struct Fighter *other,int second)
{
    int step=f->step;
    advance(f);
    if(f->step==step) return;
    if((f->cart_id==4 && f->action==28 && f->step==2) ||
       (f->cart_id==12 && f->action==29 && f->step==1)) {
        f->y=70*16;
        f->x=clamp(other->x+(other->facing>0?19:-23)*16,8*16,192*16);
    } else if(f->cart_id==7 && f->action==29 && f->step==(second?2:3)) {
        f->x=clamp(other->x+other->facing*10*16,8*16,192*16);
    }
}
struct Bounds { int x,y,w,h; };
static struct Bounds bounds(const struct Fighter *f,int part)
{
    const uint8_t *box=body_frame(f)+7+4*part;
    int x=(int8_t)box[0];
    struct Bounds b={(f->x>>4)+(f->facing>0?x:-x-box[2]),
                     (f->y>>4)-(uint8_t)(-box[1]),box[2],box[3]};
    return b;
}
// The four calls at 24:9C69 return the first intersecting pair in this order.
static int overlap_pair(const struct Fighter *a,const struct Fighter *b)
{
    static const uint8_t parts[4][2]={{0,0},{0,1},{1,1},{1,0}};
    for(int i=0;i<4;i++) {
        struct Bounds x=bounds(a,parts[i][0]),y=bounds(b,parts[i][1]);
        if(x.w && x.h && y.w && y.h && x.x<=y.x+y.w && y.x<=x.x+x.w &&
           (x.y<=y.y?x.y+x.h>=y.y:x.y<y.y+y.h)) return i;
    }
    return -1;
}
static int reaches(const struct Fighter *a,const struct Fighter *b)
{
    int pair=overlap_pair(a,b);
    if(pair<0) return 0;
    int move=a->action;
    if(move>=42 || move==3 || (move>=19 && move<=20) || (move>=22 && move<=24)) return 1;
    int distance=(a->x-b->x)/16;
    if(move==18 && distance>=-26 && distance<=26) return 1;
    struct Bounds top=bounds(a,0),bottom=bounds(a,1),target=bounds(b,0);
    int upper=a->facing>0?top.x+top.w:top.x;
    int lower=a->facing>0?bottom.x+bottom.w:bottom.x;
    int lead=upper;
    if((upper-lower)*a->facing>=0) {
        if(pair>1) return 0;
    } else {
        if(pair<2 || b->action==MOVE_LOW_BLOCK) return 0;
        if(move==9 && b->y==155*16 && a->y<92*16) return 0;
        lead=lower;
    }
    int anchor=(uint8_t)(b->facing>0?target.x+body_frame(b)[15]:target.x+target.w-body_frame(b)[15]);
    return (lead-anchor)*a->facing-2 >= -(b->cart_id==9?17:5);
}
static int recovering(int move)
{
    return move==MOVE_RECOIL || move==35 || move==36 || move==38 || move==39 || move==41;
}
static void blood_hit(struct Match *m,const struct Fighter *a,const struct Fighter *b)
{
    if(!m->blood || b->action==MOVE_BLOCK || b->action==MOVE_LOW_BLOCK) return;
    int type;
    switch(a->action) {
        case 18: case 33: type=0; break;
        case 2: case 8: case 9: case 22: case 23: case 24: type=1; break;
        case 12: case 14: type=2; break;
        default: return;
    }
    const uint8_t *base=combat_data();
    struct Fighter *f=&m->spray;
    f->sequence=base+word(base+4+4*(13*ACT_COUNT+type));
    f->frame=f->sequence+1;
    f->facing=a->facing;
    struct Bounds box=bounds(b,0);
    f->x=b->x; f->y=(box.y+10)*16;
    f->step=0; f->left=f->frame[0]; f->uploaded=0;
}
static void advance_blood(struct Fighter *f)
{
    if(!f->sequence) return;
    f->x+=f->facing*8;
    if(--f->left>0) return;
    if(++f->step==6) { f->sequence=0; return; }
    f->frame+=16+4*f->frame[5];
    f->left=f->frame[0];
}
static int contact_damage(const struct Match *m,struct Fighter *owner,int damage,int special,int blocked)
{
    // Test charge before this contact. A full bar lasts until expire_aggressor.
    int enhanced=m->aggressor && (m->instant || owner->meter>=70);
    if(m->aggressor)
        owner->meter=enhanced?70:clamp(owner->meter+(blocked?2:7),0,70);
    if(blocked) {
        if(!enhanced || m->low_damage) return 1;
        return special?3:2;
    }
    if(enhanced) damage+=6;
    if(m->low_damage) { damage-=2; if(damage>3) damage-=3; }
    return damage;
}
static int special_damage(const struct Fighter *owner,const struct Fighter *source)
{
    // Cartridge order, actions 28/29. The effect retains its own 42/43
    // action even after the caster has returned to idle or started a strike.
    static const uint8_t base[13][2]={
        {13, 9}, // Kitana
        { 8, 8}, // Rain
        {11, 9}, // Rayden
        {10,15}, // Reptile
        {10, 9}, // Mileena
        { 8,12}, // Jade
        {15, 0}, // Cyrax 29 only relocates, no attack marker
        { 8,11}, // Sektor
        { 8,10}, // Night Wolf
        {18,16}, // Motaro
        {13,16}, // Shao Khan
        {16, 8}, // Ermac
        { 8,13}  // Noob Saibot
    };
    return base[owner->cart_id][source->action&1];
}
static void contact(struct Fighter *a,struct Fighter *b,struct Match *m,struct Fighter *owner)
{
    int attacking=a->action==2 || a->action==3 || (a->action>=6 && a->action<=9) || a->action==12 ||
                  (a->action>=MOVE_HIGH_KICK && a->action<=MOVE_LOW_KICK) ||
                  (a->action>=18 && a->action<=20) || (a->action>=22 && a->action<=24) || a->action==28 || a->action==29 || a->action>=42;
    if(committed_strike(a) && a->strike_ticks<0) return;
    if(!attacking || !body_frame(a)[6] || a->landed || recovering(b->action) || !reaches(a,b)) return;
    a->landed=1;
    // 20:503F sets 02BC bit 2. Bank 26:804B consumes it on the
    // first unscripted hit. The next contact goes to 810A (WINS).
    if(m->finishing==1 && !m->finish_move) m->finish_hits++;
    blood_hit(m,a,b);
    int reaction=MOVE_HIT, damage=5;
    int special=a->action==28 || a->action==29 || a->action>=42;
    int airborne=b->y<155*16;
    int launch=(a->action>=6 && a->action<=9) || a->action==18;
    if(special) { damage=special_damage(owner,a); reaction=airborne?MOVE_TUMBLE:MOVE_SPECIAL_HIT; }
    else if(airborne) reaction=MOVE_TUMBLE;
    else if(launch) { damage=8; reaction=MOVE_TUMBLE; }
    else if(a->action==MOVE_HIGH_KICK || a->action==2) { damage=7; reaction=36; }
    else if(a->action==3) { damage=3; reaction=40; }
    // 22:6AA5-6B22. Grounded crouch kicks and blocked hits share
    // the short recoil. Near the arena wall a kick uses the regular hit.
    else if(a->action==19 || a->action==20) {
        damage=3;
        int x=b->x>>4;
        reaction=((m->left_wall && x<=21) || (m->right_wall && x>=178))?MOVE_HIT:MOVE_RECOIL;
    }
    int blocked=(b->action==MOVE_BLOCK || b->action==MOVE_LOW_BLOCK)?b->action:0;
    if(blocked) reaction=MOVE_RECOIL;
    // 22:6746 and 6B22 credit projectile hits to the attacker's meter.
    damage=contact_damage(m,owner,damage,special,blocked);
    b->hp=clamp(b->hp-damage,0,75);
    // Cosmetic roll must not consume the CPU's random stream.
    int toasty=a->action==18 && !m->finishing &&
               ((unsigned)m->frames*2654435761u >> 30)==0;
    sound(blocked?3:toasty?10:6);
    action(b,reaction);
    b->guard_pose=blocked;
    if(reaction==MOVE_RECOIL) b->left++;
    b->knockdown=!blocked && (special || airborne || launch || a->action==2);
}
static void update_effect(struct Fighter *owner,struct Fighter *target,struct Fighter *effect,struct Match *m)
{
    int move=owner->action;
    if((move>=28 && move<=31) && !owner->emitted && owner->frame[6]) {
        owner->emitted=1;
        int effect_id=42+(move-28);
        const uint8_t *table=combat_data()+4+owner->id*ACT_COUNT*4;
        if(word(table+effect_id*4)) {
            effect->id=owner->id;
            effect->facing=owner->facing;
            effect->x=((owner->cart_id==11 && move==28) || (owner->cart_id==1 && move==29))?target->x:owner->x;
            effect->y=owner->y;
            effect->uploaded=0;
            effect->meter=0;
            action(effect,effect_id);
        }
    }
    if(effect->sequence) {
        // 20:4E80/4EEC mark the shot for removal when the victim's
        // reaction completes (516A/5583). 22:66C4 checks both actors.
        if(effect->landed && !recovering(target->action)) {
            effect->sequence=0;
            return;
        }
        if(effect->action<44 && !recovering(owner->action)) contact(effect,target,m,owner);
        if(effect->landed) {
            // Hold the contact point for three ticks. The remaining effect
            // time still limits recasts, but the shot cannot travel through a guard.
            if((!m->finishing && !target->hp) || m->finish_hits>=2) return;
            int x=effect->x,y=effect->y;
            effect->landed++;
            advance(effect);
            effect->x=x;
            effect->y=y;
        } else advance(effect);
    }
}
static void draw_effects(struct Match *m)
{
    if(m->spray.sequence) draw_parts(&m->spray,74,12,800);
    else for(int i=74;i<86;i++) hide(i);
    for(int side=0;side<2;side++) {
        struct Fighter *effect=&m->effects[side];
        int slot=50+side*12;
        if(effect->sequence && effect->landed<=4) draw_parts(effect,slot,12,384+192*side);
        else for(int i=0;i<12;i++) hide(slot+i);
    }
}
static void hud(struct Match *m,int repaint)
{
    const uint8_t *sprites=assets+32+SCENES*SCREEN_BYTES;
    const uint8_t *digits=sprites+13*FIGHTER_BYTES+1024;
    int seconds=clamp(99-(m->timer && m->frames>150?(m->frames-150)/60:0),0,99);
    for(int side=0;side<2;side++) {
        const struct Fighter *f=side?&m->cpu:&m->player;
        int tile=768+side*8, slot=44+side*2;
        if(m->last_hp[side]<0) {
        upload(sprites+f->id*FIGHTER_BYTES,0x06010000+32*tile,256);
        static const uint8_t widths[]={35,35,50,30,30,20,25,55,20,30,45,30,25};
        int x=side?211-widths[f->id]:29;
        object(slot,x,17,1,1,tile);
        object(slot+1,x+32,17,1,1,tile+4);
        for(int i=slot;i<=slot+1;i++) shadow_oam[i][2]|=0x1000;
        }
        if(m->last_seconds!=seconds) {
        int num=side?seconds%10:seconds/10;
        tile=784+side*4;
        upload(digits+128*num,0x06010000+32*tile,128);
        object(48+side,110+side*12,6,0,1,tile);
        }
        if(!repaint && m->last_hp[side]==f->hp) continue;
        m->last_hp[side]=f->hp;
        // All eight scanlines of a health bar are identical. Compose each
        // four-pixel word once, preserving the border in the two end words.
        int start=side?141:28;
        for(int col=start&~3;col<start+75;col+=4) {
            uint16_t *v=fight_overlay+(2*30+(col>>3))*16+((col>>2)&1);
            unsigned pixels=*v;
            for(int i=0;i<4;i++) {
                int x=col+i-start;
                if((unsigned)x>=75) continue;
                unsigned shade=(side?74-x:x)<f->hp?3:4;
                pixels=(pixels&~(15u<<(4*i)))|(shade<<(4*i));
            }
            for(int y=0;y<8;y++,v+=2) *v=(uint16_t)pixels;
        }
    }
    m->last_seconds=seconds;
}
// 20:49EA checks both positions when motion ends. At equal X keep
// opposite facings instead of assigning Right to both fighters.
static void face_pair(struct Fighter *a,struct Fighter *b,int landing)
{
    int direction=a->x==b->x?a->facing:a->x<b->x?1:-1;
    struct Fighter *f=a;
    for(int i=0;i<2;i++,f=b,direction=-direction) {
        int move=f->action;
        if(controllable(move) || (landing && f->y==155*16 &&
           (move==2 || move==3 || (move>=12 && move<=25))))
            f->facing=direction;
    }
}
static void defeat(struct Fighter *loser)
{
    loser->y=155*16;
    action(loser,MOVE_DEFEAT);
}
// The cartridge replaces the connecting pose on the damage tick. Keep it
// visible, then allow follow-through without running input or collision again.
enum { IMPACT_TICKS=16, FOLLOW_THROUGH=8 };
static void round_result(struct Match *m)
{
    struct Fighter *winner=m->player.hp>=m->cpu.hp?&m->player:&m->cpu;
    struct Fighter *loser=winner==&m->player?&m->cpu:&m->player;
    m->effects[0].sequence=m->effects[1].sequence=0;
    winner->y=155*16;
    if((m->wins==2 || m->losses==2) && winner->cart_id!=9 && winner->cart_id!=10 &&
       loser->cart_id!=9 && loser->cart_id!=10 && !loser->hp && !m->finish_hits) {
        loser->y=155*16;
        action(loser,25);
        action(winner,MOVE_IDLE);
        m->finishing=1;
        return;
    }
    if(!loser->hp) defeat(loser);
    action(winner,27);
    m->over=1;
}
#include "opponent.h"
#include "finish.h"

// Bank 23 waits for the final launch before announcing Brutality.
static int result_age(const struct Match *m)
{
    return m->over-(m->finish_move==33?118:0);
}

// 24:9EFB-9FC5 counts three accumulator carries and 40 final passes.
// One cartridge pass is shorter than a refresh. Tigerbyte measured
// 200-210 refreshes total. Further hits do not restart either clock.
static void expire_aggressor(struct Fighter *f,int *ticks)
{
    if(f->meter>=70 && ++*ticks>=206) {
        f->meter=0;
        *ticks=0;
    }
}
static void match_tick(struct Match *m,int keys,int pressed,int second,int edges)
{
    if((pressed|edges)&START) m->paused=!m->paused;
    if(!m->paused) {
        advance_blood(&m->spray);
        if(m->impact) {
            if(!--m->impact) round_result(m);
            else if(m->impact<=FOLLOW_THROUGH) {
                struct Fighter *winner=m->player.hp>=m->cpu.hp?&m->player:&m->cpu;
                advance(winner);
            }
            return;
        }
        if(m->finishing) { finish_phase(m,m->linked && m->losses>=2?second:keys,m->linked && m->losses>=2?edges:pressed); return; }
        m->frames++;
        if(m->frames==28) sound(14);
        if(m->frames==128) sound(1);
        if(m->frames<=150) {
            request_jump(m,0,keys,pressed);
            if(m->linked) request_jump(m,1,second,edges);
        }
        if(m->frames>150 && !m->over) {
            struct Fighter *p=&m->player,*cpu=&m->cpu;
            p->intro=cpu->intro=0;
            face_pair(p,cpu,0);
            int distance=cpu->x-p->x;
            if(distance<0) distance=-distance;
            expire_aggressor(p,&m->full_ticks[0]);
            expire_aggressor(cpu,&m->full_ticks[1]);
            control(m,p,keys,pressed,distance/16);
            if(m->linked) control(m,cpu,second,edges,distance/16);
            else opponent_input(m,distance/16);
            // 22:6777/6897 skip both body tests while a special is
            // emitting a shot. The launch pose is not a second hitbox.
            if(!(casts_projectile(p) && (p->frame[6] || effect_active(m,p))) &&
               !(casts_projectile(cpu) && (cpu->frame[6] || effect_active(m,cpu)))) {
                contact(p,cpu,m,p); contact(cpu,p,m,cpu);
            }
            // 22:66CC checks P2's shot first when both are in flight.
            update_effect(cpu,p,&m->effects[1],m);
            update_effect(p,cpu,&m->effects[0],m);
            if(!p->hp || !cpu->hp || (m->timer && m->frames>=150+99*60)) {
                if(p->hp>=cpu->hp) m->wins++; else m->losses++;
                if(!p->hp || !cpu->hp) { m->impact=IMPACT_TICKS; return; }
                round_result(m);
            }
        }
        if(!m->over) {
            struct Fighter *p=&m->player,*cpu=&m->cpu;
            int py=p->y,cy=cpu->y;
            advance_opposed(p,cpu,0);
            advance_opposed(cpu,p,1);
            if((py<155*16 && p->y==155*16) || (cy<155*16 && cpu->y==155*16))
                face_pair(p,cpu,1);
        }
        else {
            struct Fighter *winner=m->player.hp>=m->cpu.hp?&m->player:&m->cpu;
            int age=result_age(m);
            if(age==1 && (m->finish_move==30 || m->finish_move==33))
                sound(m->finish_move==30?16:17);
            if(m->over>=12 && winner->hp==75 && m->player.hp!=m->cpu.hp &&
               !sample_end && !m->flawless_played) {
                sound(22);
                m->flawless_played=1;
            }
            // 20:5234 and 564D stop on the final result pose.
            if(winner->action==27 && (
               winner->step+1<winner->sequence[0] || winner->left>1)) advance(winner);
            struct Fighter *loser=winner==&m->player?&m->cpu:&m->player;
            // Friendship can enter victory before the last FX pose.
            struct Fighter *effect=&m->effects[winner==&m->cpu];
            if(effect->sequence) advance(effect);
            if(((!m->finish_move && loser->action==MOVE_DEFEAT) ||
                (m->finish_move==33 && loser->action==MOVE_TUMBLE)) &&
               (loser->step+1<loser->sequence[0] || loser->left>1)) advance(loser);
            if(++m->over==132 && m->wins<2 && m->losses<2)
                init_round(m,m->player.id,m->cpu.id);
        }
    }

}
