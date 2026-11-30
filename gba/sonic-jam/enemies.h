#ifndef SONIC_ENEMIES_H
#define SONIC_ENEMIES_H

/* 26:6016: enemy state for a new level or life. */
void enemies_start(void);
/* 26:602E (boss.c): one pass over the enemies near the camera, or over the
 * boss of the level once its arena is reached (029E bit 5). */
void enemies_update(void);
/* 26:6083: the ordinary enemies. */
void enemies_normal(void);
/* 20:5055: contact with the box at 00D8/00DA of size w x h. */
void enemy_touch(unsigned w, unsigned h);
/* 20:49AF: add to the score from its hundreds digit. */
void enemy_score(unsigned add);
/* 20:4FE6: fixed hazards and the enemy contact from the previous pass. */
void hazards(void);
/* 24:6525 and 24:6307: draw, move and collect the rings lost by a hit. */
void lost_rings(void);

/* Sprites recorded during the drawing pass, in world pixels, by the
 * position of their routine in 25:6000. They are drawn with the
 * interpolated camera every display period until the next update. */
enum {
    LAYER_BACK,     /* 25:638A objects, under the terrain (GBA priority 3) */
    LAYER_RINGS,    /* 24:6525 lost rings, under the objects */
    LAYER_MIDDLE,   /* 25:6375 objects, under the player */
    LAYER_ENEMIES,  /* 26:602E, over the player */
    LAYER_FRONT,    /* 25:636F objects, over the foreground (priority 1) */
    LAYERS
};
void world_clear(void);
void world_sprite(unsigned layer, unsigned desc, int x, int y, unsigned flips);
void world_sprite_shade(unsigned layer, unsigned desc, int x, int y, unsigned flips, unsigned shade);
/* 26:7A02: queue an ordered cloud list with one shared origin and palette,
 * returning the descriptor after the cartridge's four-frame cycle. */
unsigned world_cloud_parts(unsigned layer, unsigned desc, const unsigned char *points, unsigned count,
                           int x, int y, unsigned flips, unsigned shade);
/* Draw the layers from `first` to `last` (inclusive), front first. */
void world_draw(unsigned first, unsigned last, int camera_x, int camera_y);
#endif
