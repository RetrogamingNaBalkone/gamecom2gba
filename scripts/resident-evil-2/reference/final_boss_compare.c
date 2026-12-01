/* Execute the cartridge's Ghidra-identified final-boss decision on the same
 * records as the native handler. Animation is at its decision boundary.
 * The host supplies RNG rolls and blocks optional lane changes (unused by
 * this species); all movement/turn tables and sensing execute from ROM. */
#include <stdint.h>
#include <string.h>
#include "cpu/sm8521.h"
#include "special.h"
#include "inventory.h"
#include "progress.h"

static uint8_t memory[65536], result[0x29c];
static unsigned roll;
static unsigned random_count,original_random_count,native_random_count;
struct Re2InventoryState re2_inventory_state;
uint8_t re2_progress[0x29c];
static uint8_t read8(void *ctx,uint16_t a) { (void)ctx; return memory[a]; }
static void write8(void *ctx,uint16_t a,uint8_t v) { (void)ctx; memory[a]=v; }
unsigned re2_actor_random(unsigned n) { ++random_count;return roll%n; }
unsigned random_calls_match(void) { return original_random_count==native_random_count; }
void re2_actor_action(struct Re2Actor *a,unsigned action) { a->action=action; a->frame=0; }
int re2_actor_advance(struct Re2Actor *a) { a->frame=0; return 0; }
int re2_actor_delta(const struct Re2Actor *a) { (void)a; return 0; }
int re2_audio_active(void) { return 0; }
void re2_sound(unsigned n) { (void)n; }
void re2_sound_restart(unsigned n) { (void)n; }
void setup(const uint8_t *rom) {
    memcpy(memory+0x4000,rom+0x40000,8192);
    memcpy(memory+0x6000,rom+0x44000,8192);
}
static void return_call(sm8521_t *cpu) {
    cpu->pc=(memory[cpu->sp]<<8)|memory[cpu->sp+1];
    cpu->sp+=2;memory[0x1c]=cpu->sp>>8;memory[0x1d]=cpu->sp;
}
const uint8_t *original(const uint8_t *state,unsigned value) {
    memcpy(memory,state,0x29c);roll=value;random_count=0;
    sm8521_t cpu;sm8521_init(&cpu,read8,write8,0);
    cpu.pc=0x708c;cpu.reg[5]=0;
    memory[0x216]=0;memory[0x19]=0x40;memory[0xbf]=0x8b;
    cpu.sp=0x7ee;memory[0x1c]=7;memory[0x1d]=0xee;
    memory[0x7ee]=0x3f;memory[0x7ef]=0xff;
    for (unsigned step=0;cpu.pc!=0x3fff;++step) {
        if (step>10000 || cpu.trapped) return 0;
        if (cpu.pc==0x42e4) {
            ++random_count;
            cpu.reg[3]=value%cpu.reg[3];return_call(&cpu);
        } else if (cpu.pc==0x5129) {
            cpu.ps1|=0x80;return_call(&cpu);
        } else sm8521_step(&cpu);
    }
    original_random_count=random_count;
    memcpy(result,memory,sizeof(result));return result;
}
const uint8_t *native(const uint8_t *state,unsigned value) {
    memcpy(re2_progress,state,0x29c);roll=value;random_count=0;
    struct Re2Actor boss={12,state[0x218]>>4,state[0x218]&15,state[0x21b],0,
                         state[0x219],state[0x21a],state[0x21d],0,0};
    struct Re2Actor player={2,state[0x233]>>4,state[0x233]&15,state[0x236],0,
                           state[0x234],state[0x235],state[0x238],0,0};
    re2_final_ai(&boss,&player);
    re2_progress[0x218]=(boss.facing<<4)|boss.depth;
    re2_progress[0x219]=boss.x;
    re2_progress[0x21b]=boss.action;re2_progress[0x21c]=boss.frame;
    native_random_count=random_count;
    return re2_progress;
}
const uint8_t *native_hit(const uint8_t *state) {
    memcpy(re2_progress,state,0x29c);
    struct Re2Actor boss={12,state[0x218]>>4,state[0x218]&15,state[0x21b],0,
                         state[0x219],state[0x21a],state[0x21d],0,0};
    struct Re2Actor player={0};
    re2_inventory_state.weapon=state[0x239]==1?2:state[0x239]==2?1:0;
    re2_final_hit(&boss,&player);
    re2_progress[0x21b]=boss.action;re2_progress[0x21c]=boss.frame;re2_progress[0x21d]=boss.health;
    return re2_progress;
}
