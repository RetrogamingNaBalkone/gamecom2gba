#include <stdint.h>
#include <string.h>
#include "cpu/sm8521.h"
#include "combat.h"
#include "progress.h"
#ifdef RE2_TEST_WOUND
#include "inventory.h"
static struct Re2Actor player,foes[3];
static unsigned enemy_delay[3],fresh_enemy_pose;
struct Re2InventoryState re2_inventory_state;
void re2_final_hit(struct Re2Actor *a,struct Re2Actor *p){(void)a;(void)p;}
void re2_actor_action(struct Re2Actor *a,unsigned action){if(a->action!=action){a->action=action;a->frame=0;}}
#include "wound.h"
#endif
static uint8_t mem[65536],out[0x29c];
static unsigned roll,entry=0x7bff;
static const uint8_t *cartridge;
void set_entry(unsigned value){entry=value;}
static uint8_t rd(void *ctx,uint16_t a){return mem[a];}
static void wr(void *ctx,uint16_t a,uint8_t v){mem[a]=v;}
unsigned re2_actor_random(unsigned n){return roll%n;}
void setup(const uint8_t *rom){cartridge=rom;memcpy(mem+0x4000,rom+0x40000,8192);memcpy(mem+0x6000,rom+0x44000,8192);}
const uint8_t *original(const uint8_t *s,unsigned value){
    memcpy(mem,s,0x29c);sm8521_t cpu;sm8521_init(&cpu,rd,wr,0);
    memcpy(mem+0x6000,cartridge+(entry==0x6ee1?0x46000:0x44000),8192);
    mem[0x19]=0x40;mem[0xbf]=0x8b;mem[0x1c]=7;mem[0x1d]=0xee;cpu.sp=0x7ee;
    if(entry==0x766c || entry==0x74f9)cpu.reg[2]=s[0x218]>>4;
    mem[0x7ee]=0x3f;mem[0x7ef]=0xff;cpu.pc=entry;
    if(entry==0x68bc){
        cpu.reg[1]=s[0x21d];cpu.reg[7]=(uint8_t[]){6,20,3}[s[0x239]];
        cpu.reg[4]=2;cpu.reg[5]=0x1d;
        cpu.sp=0x7ec;mem[0x1d]=0xec;mem[0x7ec]=2;mem[0x7ed]=0x18;
    }
    for(unsigned n=0;cpu.pc!=0x3fff;++n){
        if(n>2000||cpu.trapped)return 0;
        if(cpu.pc==0x42e4 || cpu.pc==0x42ec || cpu.pc==0x5255){
            if(cpu.pc==0x42e4)cpu.reg[3]=value%cpu.reg[3];
            if(cpu.pc==0x5255)cpu.ps1&=~0x80;
            cpu.pc=(mem[cpu.sp]<<8)|mem[cpu.sp+1];cpu.sp+=2;mem[0x1c]=cpu.sp>>8;mem[0x1d]=cpu.sp;
        }
        else sm8521_step(&cpu);
    }
    memcpy(out,mem,sizeof(out));
    if(entry==0x68bc){out[0x21b]=cpu.reg[7];out[0x21c]=0;}
    return out;
}
const uint8_t *native(const uint8_t *s,unsigned value){
    memcpy(re2_progress,s,0x29c);roll=value;
    struct Re2Actor p={2,s[0x233]>>4,s[0x233]&15,s[0x236],s[0x237],s[0x234],s[0x235],s[0x238],0,0};
    struct Re2Actor e={s[0x217],s[0x218]>>4,s[0x218]&15,s[0x21b],s[0x21c],s[0x219],s[0x21a],s[0x21d],0,0};
    struct Re2Actor t={s[0x220],s[0x221]>>4,s[0x221]&15,s[0x224],s[0x225],s[0x222],s[0x223],s[0x226],0,0};
#ifdef RE2_TEST_WOUND
    if(entry==0x68bc){
        player=p;foes[0]=e;
        re2_inventory_state.weapon=s[0x239]==1?2:s[0x239]==2?1:0;
        wound(&foes[0]);
        re2_progress[0x218]=foes[0].facing*16+foes[0].depth;
        re2_progress[0x21b]=foes[0].action;re2_progress[0x21c]=foes[0].frame;re2_progress[0x21d]=foes[0].health;
        return re2_progress;
    }
#endif
    if(entry==0x766c || entry==0x74f9){
        re2_large_hit(&e,s[0x239]==1?2:s[0x239]==2?1:0);
        re2_progress[0x21b]=e.action;re2_progress[0x21c]=e.frame;re2_progress[0x21d]=e.health;
        return re2_progress;
    }
    if(entry==0x76cf){if(re2_dog_contact(&p,&e))re2_progress[0xc5]|=8;return re2_progress;}
    if(entry==0x4fde){if(!(s[0xc5]&16)&&re2_tongue_contact(&p,&t)){re2_progress[0xc5]|=16;re2_progress[0xc6]|=128;}return re2_progress;}
    if(entry==0x6ee1){
        if(p.action>=0x72&&p.action<=0x75&&p.frame==2){
            unsigned kind=s[0xc5]&8?s[0x217]:s[0xc5]&16?s[0x220]:s[0x229];
            unsigned damage=re2_attack_damage(kind);
            re2_progress[0x238]=p.health>damage?p.health-damage:0;
        }
        return re2_progress;
    }
    if(entry==0x7d86){
        re2_licker_contact(&p,&e,&t);
        re2_progress[0x220]=t.kind;
        if(t.kind==11){
            re2_progress[0x221]=t.facing*16+t.depth;
            re2_progress[0x222]=t.x;re2_progress[0x223]=t.y;
            re2_progress[0x224]=t.action;re2_progress[0x225]=t.frame;re2_progress[0x226]=t.health;
            re2_progress[0x227]=0;
        }
        return re2_progress;
    }
    if(!(s[0xc3]&32)&&re2_zombie_contact(&p,&e))re2_progress[0xc5]|=8;
    return re2_progress;
}
