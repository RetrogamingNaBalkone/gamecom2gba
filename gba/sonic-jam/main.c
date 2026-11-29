#include "sonic.h"
#include "video.h"
#include "level.h"

extern const uint32_t assets[];
const uint8_t *section(unsigned id) { return (const uint8_t *)assets + assets[id]; }
const uint8_t *cart_banks;

static unsigned held, pressed;

static void frame(void)
{
    video_present();
    unsigned keys = ~REG16(0x04000130) & 0x3ff;
    pressed = keys & ~held;
    held = keys;
}

static void wait(unsigned frames)
{
    while (frames--) frame();
}

/* Converter screen IDs (SonicScreens.cs). */
enum { SCREEN_BOOT = 0, SCREEN_TITLE = 1, SCREEN_GAME = 4, SCREEN_CHARACTER = 7 };

/* The cartridge's menu timers (20:552A) count BIOS ticks. One tick lasts
 * three display periods in the Tigerbyte capture. */
enum { TICK = 3 };

static void title(void)
{
    /* 29:63EA: 00D1 advances every 0A ticks and selects the overlay. */
    static const uint8_t overlay[4] = {0, 1, 0, 2};
    unsigned step = 0, time = 0;
    video_screen(SCREEN_TITLE);
    for (;;) {
        frame();
        if (pressed & (KEY_A | KEY_START)) return;
        if (++time == 10 * TICK) {
            time = 0;
            step = (step + 1) & 3;
            video_screen(SCREEN_TITLE + overlay[step]);
        }
    }
}

static unsigned choose(unsigned first, unsigned *choice)
{
    video_screen(first + *choice);
    for (;;) {
        frame();
        unsigned previous = *choice;
        if (pressed & KEY_LEFT) *choice = *choice ? *choice - 1 : 2;
        if (pressed & KEY_RIGHT) *choice = *choice == 2 ? 0 : *choice + 1;
        if (*choice != previous) video_screen(first + *choice);
        if (pressed & (KEY_A | KEY_START)) return *choice;
    }
}

void play(void)
{
    cart_banks = section(SECTION_TABLES);
    video_init();
    video_screen(SCREEN_BOOT);
    /* 24:699F shows the boot picture for 66 ticks. */
    wait(0x66 * TICK);
    for (;;) {
        unsigned game = 0, character = 0;
        title();
        choose(SCREEN_GAME, &game);
        choose(SCREEN_CHARACTER, &character);
        level_play(game * 4, character, frame, &held, &pressed);
    }
}
