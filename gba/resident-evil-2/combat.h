#ifndef RE2_COMBAT_H
#define RE2_COMBAT_H
#include "actor.h"
void re2_zombie_grab_pose(struct Re2Actor *victim,const struct Re2Actor *attacker);
int re2_zombie_contact(const struct Re2Actor *victim,const struct Re2Actor *attacker);
/* Returns 1 for a body grab, 2 when a tongue actor is created. */
unsigned re2_licker_contact(const struct Re2Actor *victim,const struct Re2Actor *attacker,
                            struct Re2Actor *tongue);
int re2_tongue_contact(const struct Re2Actor *victim,const struct Re2Actor *tongue);
void re2_licker_grab_pose(struct Re2Actor *victim,const struct Re2Actor *attacker);
int re2_dog_contact(const struct Re2Actor *victim,const struct Re2Actor *attacker);
unsigned re2_attack_damage(unsigned kind);
void re2_large_hit(struct Re2Actor *target,unsigned weapon);
#endif
