#pragma once
#include <stdint.h>

// Include once in the input or video module of each runtime.
extern const struct {
    uint16_t count, initial, shade[11][4];
} palette_bank;

static struct {
    unsigned index, previous, blocked, chord;
    uint16_t color[5]; // Native renderers use slots 1..4.
} picker __attribute__((section(".ewram")));

// Byte access only. Duke slots occupy 0000..00ff, RE2 also uses low SRAM.
#define PALETTE_SAVE ((volatile uint8_t *)0x0e007ff8)

static void palette_load(unsigned index)
{
    picker.index = index;
    for (unsigned i = 0; i < 4; ++i)
        picker.color[1+i] = palette_bank.shade[index][i];
}

static void palette_start(void)
{
    volatile uint8_t *s = PALETTE_SAVE;
    unsigned index = s[2];
    picker.previous = picker.blocked = picker.chord = 0;
    palette_load(s[0] == 'P' && s[1] == 1 && index < palette_bank.count &&
                 s[3] == (index ^ 255) ? index : palette_bank.initial);
}

static inline void palette_copy(void)
{
    volatile uint16_t *bg = (volatile uint16_t *)0x05000000;
    for (unsigned i = 1; i <= 4; ++i)
        bg[i] = bg[256+i] = picker.color[i];
}

enum PaletteInput { PICK_NORMAL, PICK_TAP, PICK_RE2_CODE };

static unsigned palette_keys(unsigned keys, enum PaletteInput mode)
{
    enum { select = 4, right = 16, left = 32, up = 64, arrows = 240 };
    unsigned previous = picker.previous;
    picker.previous = keys;
    // Keep consumed arrows hidden even when Select is released first.
    picker.blocked &= keys;
    if (keys & select) {
        if (!(previous & select)) picker.chord = 0;
        if (keys & arrows) picker.chord = 1;
        picker.blocked |= keys & arrows;
        unsigned next = picker.index;
        unsigned direction = keys & arrows;
        if (direction & ~previous) {
            if (direction == right) next = next+1 == palette_bank.count ? 0 : next+1;
            if (direction == left) next = next ? next-1 : palette_bank.count-1;
            if (direction == up) next = 0;
        }
        if (next != picker.index) {
            palette_load(next);
            volatile uint8_t *s = PALETTE_SAVE;
            s[0] = 0;
            s[1] = 1;
            s[2] = next;
            s[3] = next ^ 255;
            s[0] = 'P';
        }
        if (mode != PICK_RE2_CODE || picker.chord) keys &= ~select;
    } else if (mode == PICK_TAP && (previous & select) && !picker.chord) {
        keys |= select;
    }
    return keys & ~picker.blocked;
}
