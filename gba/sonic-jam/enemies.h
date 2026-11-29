#ifndef SONIC_ENEMIES_H
#define SONIC_ENEMIES_H

/* 26:6016: enemy state for a new level or life. */
void enemies_start(void);
/* 26:602E: one pass over the enemies near the camera. Bosses (029E bit 5)
 * are not implemented; their levels keep the ordinary enemies. */
void enemies_update(void);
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
/* Draw the layers from `first` to `last` (inclusive), front first. */
void world_draw(unsigned first, unsigned last, int camera_x, int camera_y);
#endif
