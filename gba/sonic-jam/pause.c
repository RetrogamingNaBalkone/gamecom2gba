/* 20:5321: newest-first pause-code history and the table at 20:5471.
 * Outside pause, B remains a jump alias. In pause A/B/L/R are A/B/C/D. */
#include "sonic.h"
#include "player.h"
#include "audio.h"
#include "pause.h"

static uint8_t history[16];

void pause_codes_reset(void)
{
    for (unsigned i = 0; i < COUNT(history); ++i) history[i] = 0;
}

void pause_codes_input(unsigned pressed)
{
    unsigned symbol = pressed & KEY_A ? 0xb : pressed & KEY_B ? 0xc :
                      pressed & KEY_L ? 0xd : pressed & KEY_R ? 0xe : 0;
    if (!symbol) return;
    for (unsigned i = COUNT(history) - 1; i; --i) history[i] = history[i - 1];
    history[0] = (uint8_t)symbol;
    unsigned p = 0x5471, count = rb(0x20, p++);
    for (unsigned id = count; id; --id) {
        unsigned length = rb(0x20, p++), match = 1;
        for (unsigned i = 0; i < length; ++i)
            if (i >= COUNT(history) || history[i] != rb(0x20, p + i)) match = 0;
        p += length;
        if (!match) continue;
        if (id == 3) {
            /* 20:53BB reads lives, increments and caps at nine. */
            if (ram[0x210] < 9) ++ram[0x210];
        } else if (id == 2) ram[0x20a] |= 4; /* 20:53AF, one-ring damage */
        else {
            /* 20:5395: allow action 21 and hold the hurt timer at one. */
            ram[0x20a] |= 1;
            ram[0xed] &= ~0x10;
            ram[0x2c0] = 1;
            ram[0x2c1] = 0xc8;
        }
        sonic_sound(0x8a);
        pause_codes_reset();
        return;
    }
}
