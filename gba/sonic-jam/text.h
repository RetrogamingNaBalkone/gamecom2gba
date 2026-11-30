#ifndef SONIC_TEXT_H
#define SONIC_TEXT_H
void text_init(void);
void text_draw(const char *text, int x, int y);
void text_hud(unsigned lives);
void text_tally(unsigned time_steps, unsigned rings);
void text_pause(unsigned shown);
#endif
