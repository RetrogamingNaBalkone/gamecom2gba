#ifndef SONIC_LEVEL_H
#define SONIC_LEVEL_H
/* Play from the start of a level until the game ends. character: 0 Sonic,
 * 1 Knuckles, 2 Tails (00E0). frame() presents one display period and
 * samples the keys. */
void level_play(unsigned level, unsigned character, void (*frame)(void),
                const unsigned *held, const unsigned *pressed);
#endif
