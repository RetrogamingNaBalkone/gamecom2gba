#include "combat.h"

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
        victim->facing=attacker->depth<victim->depth?4:0;
        victim->action=victim->facing==4?0x70:0x71;
        victim->x=attacker->x+(left?(int)separation:-(int)separation);
        if (left && victim->x>=180) victim->x=179;
        if (!left && (victim->x<16 || victim->x>=200)) victim->x=16;
    }
    victim->frame=0;
}
