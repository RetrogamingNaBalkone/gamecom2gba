#ifndef RE2_ENCOUNTER_H
#define RE2_ENCOUNTER_H
#include <stdint.h>
void re2_encounter_init(const uint8_t *assets);
/* Active actors use the cartridge records at 0217; callers synchronise them. */
unsigned re2_encounter_enter(void);
unsigned re2_encounter_follow(void);
void re2_encounter_exchange(unsigned previous);
#endif
