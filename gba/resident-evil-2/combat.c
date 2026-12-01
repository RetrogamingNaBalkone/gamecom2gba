#include "combat.h"
#include "progress.h"
#include <stdint.h>

unsigned re2_attack_damage(unsigned kind)
{
    /* 23:6F40-6F72. Auxiliary type 11 is the tongue, not the body. */
    return kind<=3?10:kind==7 || kind==11?5:kind==10 || kind==12?20:15;
}

void re2_large_hit(struct Re2Actor *target,unsigned weapon)
{
    unsigned left=target->facing==6,damage=weapon==1?3:weapon==2?20:6;
    if (target->kind==10) damage>>=1;
    if (target->kind==7) {
        if (target->action>=2 || !target->frame) return;
        damage=target->health;
    }
    if (target->kind==11) damage=target->health;
    target->health=target->health>damage?target->health-damage:0;
    switch (target->kind) {
        case 7: target->action=(target->health?0:4)+left;break;
        case 8: target->action=(target->health?14:10)+left;break;
        case 9: target->action=(target->health?15:7)-left;break;
        case 11: target->action=6+left;break;
        default: target->action=(target->health?30:2)+left;break;
    }
    target->frame=0;
}

int re2_dog_contact(const struct Re2Actor *victim,const struct Re2Actor *attacker)
{
    /* 22:76CF-7736: independent of the dog's animation timer. */
    if (!attacker->health || victim->depth!=attacker->depth ||
        (victim->action>=0x6a && victim->action<=0x6d)) return 0;
    int distance=(int8_t)(victim->x-attacker->x);
    if (distance<0) {
        if (!(attacker->facing&4)) return 0;
        distance=-distance;
    } else if (attacker->facing&4) return 0;
    static const uint8_t reach[]={50,45,40};
    return distance>=20 && distance<=reach[victim->depth];
}

unsigned re2_licker_contact(const struct Re2Actor *victim,const struct Re2Actor *attacker,
                            struct Re2Actor *tongue)
{
    /* 22:7D86-7E92, including the retained X low bit in R01. */
    if ((re2_progress[0xc4]&4) || re2_progress[0xd2]) {
        if (re2_progress[0xd2]) --re2_progress[0xd2];
        return 0;
    }
    if (!attacker->health || (victim->action>=0x6a && victim->action<=0x6d)) return 0;
    int distance=(int8_t)(victim->x-attacker->x);
    if (distance<0) {
        if (!(attacker->facing&4)) return 0;
        distance=-distance;
    } else if (attacker->facing&4) return 0;
    unsigned roll=re2_actor_random(5);
    unsigned alternate=((attacker->x&1) || roll==3);
    if (tongue->kind==11) alternate=0;
    static const uint8_t reach[]={90,100,90};
    if (distance<(alternate?40:10) || distance>(alternate?reach[victim->depth]:55)) return 0;
    if (!alternate) {
        int planes=(int)attacker->depth-(int)victim->depth;
        if (planes && (planes!=1 || distance<15)) return 0;
        if (planes) re2_progress[0xc5]|=64;
        re2_progress[0xc5]|=136;
        tongue->kind=0;
        return 1;
    }
    if (attacker->depth!=1 || tongue->kind==11) return 0;
    *tongue=(struct Re2Actor){11,attacker->facing,victim->depth,
        attacker->facing&4?0:1,0,attacker->x,victim->y,1,0,0};
    re2_progress[0xc6]|=64;
    re2_progress[0xc5]|=128;
    return 2;
}

int re2_tongue_contact(const struct Re2Actor *victim,const struct Re2Actor *tongue)
{
    /* 20:4FDE-5029: the moving tip, not the body, owns the first bite. */
    if (!tongue->health || tongue->action>1 || victim->depth!=tongue->depth ||
        (victim->action>=0x6a && victim->action<=0x6d)) return 0;
    int distance=(int8_t)(victim->x-tongue->x);
    return distance>=-15 && distance<=15;
}

void re2_licker_grab_pose(struct Re2Actor *victim,const struct Re2Actor *attacker)
{
    /* 23:7284/729A: tip preserves Leon's X; body uses 45/20 pixels. */
    unsigned separation=attacker->kind==11?0:attacker->depth==victim->depth?45:20;
    int x=attacker->kind==11?victim->x:attacker->x;
    if (attacker->depth==victim->depth) {
        victim->facing=attacker->facing==2?6:2;
        victim->action=attacker->facing==2?0x6f:0x6e;
    } else {
        victim->facing=attacker->depth<victim->depth?4:0;
        victim->action=victim->facing==4?0x70:0x71;
    }
    if (attacker->facing==2) {
        x+=separation;
        if (x>=180) x=179;
    } else {
        x-=separation;
        if (x<16 || x>=200) x=16;
    }
    victim->x=x;
    victim->frame=0;
}

int re2_zombie_contact(const struct Re2Actor *victim,const struct Re2Actor *attacker)
{
    /* 22:7BFF-7D38 senses contact independently of the enemy's pose timer.
     * Horizontal turns can be interrupted. Perspective steps cannot. */
    if (!attacker->health || !victim->health || attacker->action==0x0e || attacker->action==0x0f)
        return 0;
    if (victim->action>=0x6a && victim->action<=0x6d && victim->frame!=3) return 0;
    if (victim->depth==attacker->depth) {
        int delta=(int8_t)(attacker->x-victim->x);
        if (delta<0) {
            if (attacker->facing!=2) return 0;
            delta=-delta;
        } else if (attacker->facing!=6) return 0;
        static const uint8_t reach[]={35,27,20};
        return (unsigned)delta<=reach[victim->depth];
    }
    int planes=(int)attacker->depth-(int)victim->depth;
    if (planes<=-2 || planes>=2 || re2_actor_random(70)!=45) return 0;
    /* 7CAA uses the lane as a byte offset into the word table at 7D3C. */
    static const uint8_t reach[]={17,7,15},middle[]={7,15,5};
    unsigned radius=reach[attacker->depth],margin=middle[attacker->depth];
    unsigned centre=(uint8_t)victim->x;
    for (unsigned trial=0;trial<2;++trial,centre=(uint8_t)(centre+radius)) {
        int delta=(int8_t)(centre-attacker->x);
        if (delta<0) delta=-delta;
        if ((unsigned)delta>radius) continue;
        unsigned sector=attacker->x<(uint8_t)(centre-margin)?64:
                        attacker->x<=(uint8_t)(centre+margin)?192:128;
        re2_progress[0xc6]=(re2_progress[0xc6]&63)|sector;
        return 1;
    }
    return 0;
}

void re2_zombie_grab_pose(struct Re2Actor *victim,const struct Re2Actor *attacker)
{
    /* 23:731A-73A4: vertical grabs use 70/71 on Leon's own plane.
     * A side grab uses 6E/6F; its separation is always fourteen pixels. */
    unsigned left=attacker->x<=victim->x;
    if (attacker->depth==victim->depth) {
        victim->facing=left?6:2;
        victim->action=left?0x6f:0x6e;
        victim->x=attacker->x+(left?14:-14);
    } else {
        unsigned separation=!victim->depth?30:!attacker->depth?25:39;
        unsigned sector=re2_progress[0xc6]>>6;
        if (sector==2 && victim->depth && attacker->depth) separation=15;
        victim->facing=attacker->depth<victim->depth?4:0;
        victim->action=victim->facing==4?0x70:0x71;
        if (sector==3) { victim->x=attacker->x;victim->frame=0;return; }
        left=sector==1;
        victim->x=attacker->x+(left?(int)separation:-(int)separation);
        if (left && victim->x>=180) victim->x=179;
        if (!left && (victim->x<16 || victim->x>=200)) victim->x=16;
    }
    victim->frame=0;
}
