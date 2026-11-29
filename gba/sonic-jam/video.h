#ifndef SONIC_VIDEO_H
#define SONIC_VIDEO_H
#include <stdint.h>

void video_init(void);
/* Show a converter menu screen on BG3 and hide the level layers. */
void video_screen(unsigned id);
/* Load a level's tile dictionary and show its back and front layers. */
void video_level(unsigned level);
/* Top-left world pixel of the 200x160 view for both terrain layers. */
void video_camera(int x, int y);

enum { SPRITE_HFLIP = 1, SPRITE_VFLIP = 2 };
/* OBJ palette 0 shows the shades as they are, 1 and 2 the DMA palettes
 * 90h and 40h (lighter, for the boss blink). */
#define SPRITE_PALETTE(n) ((unsigned)(n) << 4)
/* Draw descriptor 22:801E+5*id with its top-left at LCD (x, y). */
void video_sprite(unsigned id, int x, int y, unsigned flags, unsigned priority);
unsigned video_sprite_width(unsigned id);
unsigned video_sprite_height(unsigned id);
/* (desc - 801E) / 5 without a division (exact below 10000h). */
static inline unsigned video_descriptor(unsigned desc) { return ((desc - 0x801e) & 0xffff) * 0xcccdu >> 18; }

/* Wait for VBlank and publish the frame's sprites, maps and scroll. */
void video_present(void);
#endif
