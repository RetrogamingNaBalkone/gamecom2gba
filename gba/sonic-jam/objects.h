#ifndef SONIC_OBJECTS_H
#define SONIC_OBJECTS_H

/* Placed objects: springs, poles, bars, lifts and moving scenery. */

/* 29:7267, 29:6D69 and 29:6DEA: animation counters, path switches and
 * the reset of objects far from the player. */
void objects_count(void);
void objects_switch(void);
void objects_reset(void);
/* 29:70C3: the object under the player and its handler (29:71F5). Returns
 * 1 when the handler restarts 29:70AB (29:7623). */
int objects_contact(void);
/* 25:638E: record the sprites of one object layer (25:638A, 25:6375,
 * 25:636F). */
void objects_draw_back(void);
void objects_show_clouds(int camera_x, int camera_y);
void objects_draw_middle(void);
void objects_draw_front(void);
/* 24:66C6 / 24:6717: debris of a broken rock. 20:4E8A: the blocks of
 * record +9 (spikes, rocks, monitors). */
void objects_debris(void);
void objects_blocks(void);
/* 20:4E35: the lifts of 20:4DF5, moved by 02B2. 24:6657: the moving
 * platforms of record +3, moved by 02B4. */
void objects_start(void);
void objects_lift(void);
void objects_platforms(void);
#endif
