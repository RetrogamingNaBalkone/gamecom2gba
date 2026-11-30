#ifndef SONIC_PLAYER_H
#define SONIC_PLAYER_H
#include <stdint.h>

/* The original's internal RAM (00-3FF), after a marker that test scripts
 * find in EWRAM. updates counts passes of the level update. */
struct Shared {
    char magic[16];
    uint32_t updates;
    uint8_t ram[0x400];
    /* CPU cycles of the last update's parts (profiling, see level.c). */
    uint32_t cycles[4];
    /* Test input: with bit 8 set, the next update reads the game.com input
     * bits in bits 0-7 (00EA) instead of the keys, and Start does not pause.
     * With bit 9 the clock 020E/020F comes from bits 16-31 instead of the
     * port's timer. */
    uint32_t feed;
    /* Published only after a complete level load and its counted pass.
     * RAM can already show the spawn while video_level is still running. */
    volatile uint32_t spawn_update, spawn_level, spawn_magic;
};
extern struct Shared shared;
#define ram shared.ram

/* 29:69FE level state for 00DE/00E0. */
void player_start(void);
/* The player part of the level update at 23:6053 with GBA keys, up to
 * the camera (23:7DBB). */
void player_update(unsigned keys);
/* 23:7D7D and 23:7DDA: the arena camera after the drawing pass. */
void player_arena(void);
/* 23:6220: the LCD and world position moved by the ground class. The
 * level update keeps it for the contact tests and then restores it. */
void player_pose(void);
/* 23:7FA4: start the hurt action after a hit and count the time without
 * damage. Returns 1 when the player loses the life (23:7EBD). */
int player_hurt(void);
/* 24:6245 */
void player_rings(void);
void player_set_action(unsigned action);
/* 25:603D: the blinking while 00ED bit 4 is clear, once per drawing pass. */
void player_blink(void);
/* 25:603A at the LCD position from 23:6220. */
void player_draw(int dx, int dy);
#endif
