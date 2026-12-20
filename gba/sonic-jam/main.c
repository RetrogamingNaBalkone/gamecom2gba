#include "sonic.h"
#include "video.h"
#include "level.h"
#include "audio.h"
#include "text.h"

extern const uint32_t assets[];
const uint8_t *section(unsigned id) { return (const uint8_t *)assets + assets[id]; }
const uint8_t *cart_banks;

static unsigned held, pressed;
/* The BIOS matrix scanner and the cartridge's raw poll are independent.
 * TM1 runs at 200 Hz; the input divider is four interrupts (50 Hz).
 * Keep its edge queue separate from the per-display input used by menus. */
static unsigned scan_clock, scan_keys, raw_keys, scan_pending;
static unsigned events[16], event_read, event_write;

static unsigned input_event(void)
{
    /* Timer IRQ only marks a scan due; BIOS 2F performs it on demand.
     * Multiple ticks during a blocking death coalesce into one scan. */
    if (scan_pending) {
        scan_pending = 0;
        /* 05:44AB chooses the first pressed bit of the keyboard column;
         * 44F1 compares it with B7. Key releases enqueue nothing, and
         * cartridge service30(1) disables the BIOS repeat flag BD4. */
        unsigned key = held & KEY_UP ? KEY_UP : held & KEY_DOWN ? KEY_DOWN :
            held & KEY_LEFT ? KEY_LEFT : held & KEY_RIGHT ? KEY_RIGHT :
            held & (KEY_A | KEY_B | KEY_START) ? KEY_A : 0;
        unsigned edge = key != scan_keys ? key : 0;
        unsigned next = (event_write + 1) & 15;
        if (edge && next != event_read) {
            events[event_write] = edge;
            event_write = next;
        }
        scan_keys = key;
    }
    if (event_read == event_write) return 0;
    unsigned value = events[event_read];
    event_read = (event_read + 1) & 15;
    return value;
}

unsigned sonic_input_poll(void)
{
    unsigned edge = held & ~raw_keys;
    raw_keys = held;
    /* 20:4776 -> BIOS 2F removes one event after publishing 0213/0214. */
    input_event();
    return edge;
}

static void frame(void)
{
    video_present();
    unsigned keys = video_keys(~REG16(0x04000130) & 0x3ff);
    pressed = keys & ~held;
    held = keys;
    scan_clock += 280896;
    if (scan_clock >= 335544) {
        scan_clock -= 335544;
        scan_pending = 1;
    }
    sonic_audio_frame();
}

static void wait(unsigned frames)
{
    while (frames--) frame();
}

/* Converter screen IDs (SonicScreens.cs). */
enum { SCREEN_BOOT = 0, SCREEN_TITLE = 1, SCREEN_GAME = 4, SCREEN_CHARACTER = 7, SCREEN_OPENING = 11 };

/* The cartridge's menu timers (20:552A) count BIOS ticks. One tick lasts
 * three display periods in the Tigerbyte capture. */
enum { TICK = 3 };

static void opening(unsigned cold)
{
    sonic_music(5);
    /* 24:69B1--6ACE: twenty passes at four BIOS ticks per pass. A skips
     * to the menu title, and needs a new press to enter Game Select. */
    for (unsigned step = 0; step < 20; ++step) {
        video_screen(SCREEN_OPENING + (cold && step == 2 ? 20 : step));
        /* The first timer has already expired after the boot picture. */
        if (!step) continue;
        for (unsigned time = 0; time < 4 * TICK; ++time) {
            frame();
            if (pressed & (KEY_A | KEY_B | KEY_START)) return;
        }
    }
}

static void title(unsigned warm)
{
    sonic_music(8);
    /* 29:63EA: 00D1 advances every 0A ticks and selects the overlay. */
    static const uint8_t overlay[4] = {0, 1, 0, 2};
    unsigned step = 0, time = 0;
    video_screen(SCREEN_TITLE);
    for (;;) {
        frame();
        unsigned event = input_event();
        unsigned confirm = warm ? event : pressed;
        if (confirm & (KEY_A | KEY_B | KEY_START)) { sonic_sound(6); return; }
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
        input_event();
        unsigned previous = *choice;
        unsigned previous_keys = KEY_LEFT, next_keys = KEY_RIGHT;
        /* Game Select also handles Up/Down (29:6284). Character Select
         * only handles Left/Right (29:61C2). */
        if (first == SCREEN_GAME) previous_keys |= KEY_DOWN, next_keys |= KEY_UP;
        if (pressed & previous_keys) *choice = *choice ? *choice - 1 : 2;
        else if (pressed & next_keys) *choice = *choice == 2 ? 0 : *choice + 1;
        if (*choice != previous) { sonic_sound(0x8c); video_screen(first + *choice); }
        if (pressed & (KEY_A | KEY_B | KEY_START)) { sonic_sound(6); return *choice; }
    }
}

void play(void)
{
    cart_banks = section(SECTION_TABLES);
    video_init();
    text_init();
    sonic_audio_init();
    sonic_music(1);
    video_screen(SCREEN_BOOT);
    /* 24:699F shows the boot picture for 66 ticks. */
    wait(0x66 * TICK);
    opening(1);
    title(0);
    for (;;) {
        unsigned game = 0, character = 0;
        choose(SCREEN_GAME, &game);
        choose(SCREEN_CHARACTER, &character);
        raw_keys = held;
        level_play(game * 4, character, frame, &held, &pressed);
        /* Scene 8006 always initializes the title. A BIOS event that was
         * not consumed by the raw poll may subsequently cross it. */
        title(1);
    }
}
