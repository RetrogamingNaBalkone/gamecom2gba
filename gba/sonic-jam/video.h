#ifndef SONIC_VIDEO_H
#define SONIC_VIDEO_H
#include <stdint.h>

unsigned video_keys(unsigned raw);
void video_init(void);
/* Show a converter menu screen on BG3 and hide the level layers. */
void video_screen(unsigned id);
/* Use the native stage-clear background once, retaining OBJ for its text. */
void video_stage_clear(void);
/* Load a level's tile dictionary and show its back and front layers. */
void video_level(unsigned level);
/* Top-left world pixel of the 200x160 view for both terrain layers. */
void video_camera(int x, int y);
/* DMA palette shades; used by the native transition effects. */
void video_lcd_palette(unsigned palette);
/* Exclude intentional level loading and transition waits from frame costs. */
void video_profile_gameplay(unsigned enabled);
/* Own port font, 64 8x8 tiles, in reserved OBJ memory. */
void video_font(const uint8_t *tiles);
void video_glyph(unsigned glyph, int x, int y);
/* Queue the two HUD lives glyphs on BG0, preserving their LCD position. */
void video_lives(unsigned first, unsigned second);
/* Queue the static HUD labels on BG0 for this frame. */
void video_hud(void);
void video_pause_box(unsigned shown);

enum { SPRITE_HFLIP = 1, SPRITE_VFLIP = 2, SPRITE_CLOUD_CLIP = 0x100 };
/* OBJ palette 0 shows the shades as they are, 1 and 2 the DMA palettes
 * 90h and 40h (lighter, for the boss blink). */
#define SPRITE_PALETTE(n) ((unsigned)(n) << 4)
/* Draw descriptor 22:801E+5*id with its top-left at LCD (x, y). */
void video_sprite(unsigned id, int x, int y, unsigned flags, unsigned priority);
unsigned video_sprite_width(unsigned id);
unsigned video_sprite_height(unsigned id);
/* (desc - 801E) / 5 without a division (exact below 10000h). */
#define video_descriptor(desc) ({ unsigned sonic_desc_ = (desc); ((sonic_desc_ - 0x801e) & 0xffff) * 0xcccdu >> 18; })

/* Wait for VBlank and publish the frame's sprites, maps and scroll. */
void video_present(void);
#endif
