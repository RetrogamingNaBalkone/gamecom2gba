/* Host-side regression for the actual GBA decision function. */
#include <stdio.h>
#include "../../gba/mortal-kombat-trilogy/main.c"

const uint8_t assets[1]={0};

int main(void)
{
    const int base[]={0,48,144,240};
    const int normal[]={0,2,4,6,8,10,12,14,16,18,20,22};
    const int ahead[]={0,2,4,6,24,30,36,42,48,54,60,66};
    struct Match m={0};
    m.cpu.hp=50;
    for(m.difficulty=0;m.difficulty<4;m.difficulty++)
        for(m.player.hp=49;m.player.hp<=51;m.player.hp++)
            for(m.floor=0;m.floor<12;m.floor++) {
                int bonus=(m.player.hp<50?normal:ahead)[m.floor];
                int expected=base[m.difficulty]+bonus;
                if(expected>255) expected=255;
                int actual=decision_threshold(&m);
                if(actual!=expected) {
                    printf("difficulty %d, HP %d/50, bout %d: got %d, expected %d\n",
                           m.difficulty,m.player.hp,m.floor+1,actual,expected);
                    return 1;
                }
            }
    puts("144 threshold cases passed");
    return 0;
}
