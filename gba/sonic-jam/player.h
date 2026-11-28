#ifndef SONIC_PLAYER_H
#define SONIC_PLAYER_H
#include <stdint.h>

/* The original's internal RAM (00-3FF), after a marker that test scripts
 * find in EWRAM. updates counts passes of the level update. */
struct Shared {
    char magic[16];
    uint32_t updates;
    uint8_t ram[0x400];
};
extern struct Shared shared;
#define ram shared.ram

/* 29:69FE level state for 00DE/00E0. */
void player_start(void);
/* One pass of the level update at 23:6053 with GBA keys. */
void player_update(unsigned keys);
/* 25:603A at the LCD position from 23:6220. */
void player_draw(int dx, int dy);
#endif
