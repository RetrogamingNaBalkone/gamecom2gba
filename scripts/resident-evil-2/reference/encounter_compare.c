/* Differential host: execute cartridge handlers selected in Ghidra, then
 * compare the native translation on the same actor/cache bytes and RNG. */
#include <stdint.h>
#include <string.h>
#include "cpu/sm8521.h"
#include "encounter.h"
#include "progress.h"
#include "campaign.h"
#include "combat.h"

static uint8_t memory[65536], result[0x29c];
static unsigned roll,random_index;
static const uint8_t *assets;
static const uint8_t *cartridge;
uint8_t debug[64];
static uint8_t read8(void *ctx,uint16_t a) {
    (void)ctx;
    if (a>=0x8000 && a<0xa000) return cartridge[memory[0x28]*8192+a-0x8000];
    return memory[a];
}
static void write8(void *ctx,uint16_t a,uint8_t v) { (void)ctx; memory[a]=v; }
unsigned re2_actor_random(unsigned limit) { ++random_index; return roll%limit; }
void setup(const uint8_t *rom,const uint8_t *catalog)
{
    memcpy(memory+0x4000,rom+0x40000,8192);
    memcpy(memory+0x6000,rom+0x44000,8192);
    memcpy(memory+0x8000,rom+0x6c000,8192);
    assets=catalog;
    cartridge=rom;
}
const uint8_t *original(const uint8_t *state,unsigned operation,unsigned value)
{
    unsigned random_count=0;
    memcpy(memory,state,0x29c);
    sm8521_t cpu;
    sm8521_init(&cpu,read8,write8,0);
    memcpy(memory+0x6000,cartridge+(operation==3?0x46000:operation==4?0x48000:0x44000),8192);
    memory[0x28]=0x36;
    cpu.pc=operation==0?0x6103:operation==1?0x62b3:operation==2?0x4e51:operation==3?0x71f5:0x6000;
    if (operation==3) {
        cpu.reg[1]=state[0x233]>>4;
        cpu.reg[2]=state[0x233]&15;
        cpu.reg[5]=state[0x236];
    }
    cpu.reg[3]=operation==0?state[0x210]:state[0x208]+1;
    cpu.reg[4]=state[0x209]+1;
    if (operation==4) {
        cpu.reg[0]=state[0x218]&15; cpu.reg[1]=state[0x210];
        cpu.reg[6]=state[0x212]; cpu.reg[7]=state[0x211];
        cpu.reg[8]=state[0x219]; cpu.reg[9]=state[0x21a];
        memory[0xce]=0;
    }
    memory[0x19]=0x40;
    memory[0x1c]=7; memory[0x1d]=0xee;
    cpu.sp=0x7ee;
    memory[0x7ee]=0x3f; memory[0x7ef]=0xff;
    memory[0xbf]=0x8b;
    for (unsigned step=0;cpu.pc!=0x3fff;++step) {
        if (cpu.pc==0x4dca) memcpy(debug,cpu.reg,16);
        if (cpu.pc==0x4e6b) { memcpy(debug+16,cpu.reg,16); debug[32]=cpu.ps1; }
        if (step>10000 || cpu.trapped) return 0;
        if (cpu.pc==0x42e4 || cpu.pc==0x7b61 ||
            (operation==3 && (cpu.pc==0x435a || cpu.pc==0x43cc))) {
            if (cpu.pc==0x42e4) { cpu.reg[3]=value%cpu.reg[3]; ++random_count; }
            /* Isolate placement from the subsequent room-movement probe.
             * Collision and projection are compared separately above. */
            if (cpu.pc==0x43cc) cpu.reg[1]=memory[0x209];
            cpu.pc=(memory[cpu.sp]<<8)|memory[cpu.sp+1];
            cpu.sp+=2; memory[0x1c]=cpu.sp>>8; memory[0x1d]=cpu.sp;
        } else sm8521_step(&cpu);
    }
    memcpy(result,memory,sizeof(result));
    if (operation==3) {
        result[0x233]=(cpu.reg[2]<<4)|(state[0x233]&15);
        result[0x236]=cpu.reg[3]; result[0x237]=0;
    }
    debug[33]=!!(cpu.ps1&0x80);
    debug[34]=cpu.reg[2]; debug[35]=cpu.reg[3];
    debug[36]=random_count;
    return result;
}
void setup_campaign(const uint8_t *cam) { re2_campaign_init(cam); }
unsigned native_blocked(const uint8_t *state)
{
    memcpy(re2_progress,state,0x29c);
    return re2_campaign_enemy_blocked(state[0x210],state[0x219],state[0x21a],state[0x218]&15,
                                      (int8_t)state[0x211],(int8_t)state[0x212]);
}
const uint8_t *native(const uint8_t *state,unsigned operation,unsigned value)
{
    memcpy(re2_progress,state,0x29c);
    re2_encounter_init(assets);
    memcpy(re2_progress,state,0x29c);
    roll=value; random_index=0;
    if (operation==0) re2_encounter_exchange(state[0x210]/2);
    else if (operation==1) re2_encounter_enter();
    else if (operation==2) re2_encounter_follow();
    else {
        struct Re2Actor victim={2,state[0x233]>>4,state[0x233]&15,state[0x236],state[0x237],
                               state[0x234],state[0x235],state[0x238],0,0};
        struct Re2Actor attacker={state[0x217],state[0x218]>>4,state[0x218]&15,state[0x21b],0,
                                 state[0x219],state[0x21a],state[0x21d],0,0};
        if (attacker.kind==10 || attacker.kind==11) re2_licker_grab_pose(&victim,&attacker);
        else re2_zombie_grab_pose(&victim,&attacker);
        re2_progress[0x233]=(victim.facing<<4)|victim.depth;
        re2_progress[0x234]=victim.x; re2_progress[0x236]=victim.action; re2_progress[0x237]=victim.frame;
    }
    debug[37]=random_index;
    return re2_progress;
}
