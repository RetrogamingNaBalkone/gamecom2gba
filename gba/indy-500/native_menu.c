#include "native_race.h"

#define IO16(address) (*(volatile uint16_t *)(address))
#define IO32(address) (*(volatile uint32_t *)(address))

enum { MENU_MAP = 26, MENU_FIRST_TILE = 256, HUD_FONT = 192 };
enum { MENU_WIDTH = 25, MENU_HEIGHT = 20, MENU_TILES = MENU_WIDTH * MENU_HEIGHT };
enum {
    ART_TITLE, ART_CARS = 2, ART_TRANSMISSION = 7, ART_OPTIONS = 10,
    ART_TRIAL, ART_STANDINGS, ART_RETRY, ART_STARTUP,
    ART_INTRO = ART_STARTUP + INDY_STARTUP_PHASES,
    ART_INTRO_MANUAL = ART_INTRO + 34, ART_INTRO_RAIN = ART_INTRO_MANUAL + 4,
    ART_CAR_MOTION = ART_INTRO_RAIN + 4, ART_TRANSMISSION_MOTION = ART_CAR_MOTION + 5 * 4,
    ART_WINNER = ART_TRANSMISSION_MOTION + 2 * 20,
    ART_COUNT = ART_WINNER + INDY_WINNER_POSES
};
enum { MENU_VRAM = 0x06006000 };
extern const uint8_t assets[];
static const uint16_t *menu_maps, *shown_map;
static const uint32_t *menu_font;
static const uint32_t *clock_font;
static const uint32_t *start_banners;
static const uint16_t *menu_atlas;
static uint8_t dirty[MENU_TILES];
static uint32_t menu_tiles[MENU_TILES * 8] __attribute__((section(".ewram_scratch")));
static unsigned menu_pending;

static const char hud_letters[] = " /:ABCDEFGHILMNOPRSTVY";
static const uint32_t *pause_panel;
enum { HUD_LETTERS = HUD_FONT + 20, HUD_END = HUD_LETTERS + 2 * (sizeof(hud_letters) - 1),
       HUD_MAP = 30, HUD_EMPTY_TILE = 512, HUD_BG_TILE = 256, MPH_TILE = HUD_BG_TILE, LAP_TILE = MPH_TILE + 8,
       PAUSE_TILE = LAP_TILE + 8, PAUSE_ITEM_TILES = 22, PAUSE_PANEL_TILES = 3 * PAUSE_ITEM_TILES,
       CLOCK_TILE = PAUSE_TILE + PAUSE_PANEL_TILES, CLOCK_WIDTH = 11, CLOCK_HEIGHT = 3,
       GEAR_OBJ_TILE = INDY_PAUSE_OBJ_TILE + 10, TURN_OBJ_TILE = GEAR_OBJ_TILE + 8, HUD_OBJ_END = TURN_OBJ_TILE + 8,
       START_BANNER_TILES = 32, START_BANNER_TILE = INDY_PAUSE_OBJ_TILE + 64,
       GO_BANNER_TILE = START_BANNER_TILE + 2 * START_BANNER_TILES, DAMAGE_OBJ_TILE = HUD_OBJ_END,
       PIT_OBJ_TILE = DAMAGE_OBJ_TILE + 10, DAMAGE_PIT_TILE_COUNT = 18 };
_Static_assert(HUD_END == 256, "Race HUD must end before the opponent tiles");
_Static_assert(CLOCK_TILE + CLOCK_WIDTH * CLOCK_HEIGHT <= 513, "HUD graphics must end before the bezel tiles");
_Static_assert(START_BANNER_TILE + 5 * START_BANNER_TILES <= 1024, "Start banners must fit in OBJ VRAM");
_Static_assert(DAMAGE_OBJ_TILE + DAMAGE_PIT_TILE_COUNT <= START_BANNER_TILE, "Damage art must fit before the banner tiles");

static volatile uint16_t *const hud_map = (volatile uint16_t *)(0x06000000 + HUD_MAP * 2048);

void indy_text_init(void) {
    const uint8_t *presentation = assets + *(const uint32_t *)(assets + INDY_PRESENTATION_OFFSET);
    menu_maps = (const uint16_t *)(presentation + *(const uint32_t *)presentation);
    menu_font = (const uint32_t *)(menu_maps + ART_COUNT * MENU_TILES);
    const uint32_t *hud = menu_font + ('Z' - '0' + 1) * 16;
    const uint32_t *hud_bg = hud + (HUD_END - HUD_FONT) * 8;
    clock_font = hud_bg + (PAUSE_TILE - HUD_BG_TILE) * 8;
    const uint32_t *pause = clock_font + 11 * 6 * 8;
    pause_panel = pause + (HUD_OBJ_END - INDY_PAUSE_OBJ_TILE) * 8;
    start_banners = pause_panel + 2 * PAUSE_PANEL_TILES * 8;
    const uint32_t *damage_art = start_banners + 6 * START_BANNER_TILES * 8;
    menu_atlas = (const uint16_t *)(damage_art + DAMAGE_PIT_TILE_COUNT * 8);
    volatile uint16_t *map = (volatile uint16_t *)(0x06000000 + MENU_MAP * 2048);
    for (unsigned y = 0; y < MENU_HEIGHT; ++y)
        for (unsigned x = 0; x < MENU_WIDTH; ++x)
            map[y * 32 + x] = (uint16_t)(MENU_FIRST_TILE + MENU_WIDTH * y + x);

    IO32(0x040000d4) = (uintptr_t)hud;
    IO32(0x040000d8) = 0x06010000 + HUD_FONT * 32;
    IO32(0x040000dc) = 0x84000000u | ((HUD_END - HUD_FONT) * 8);
    IO32(0x040000d4) = (uintptr_t)hud_bg;
    IO32(0x040000d8) = 0x06000000 + HUD_BG_TILE * 32;
    IO32(0x040000dc) = 0x84000000u | ((PAUSE_TILE - HUD_BG_TILE) * 8);
    IO32(0x040000d4) = (uintptr_t)pause;
    IO32(0x040000d8) = 0x06010000 + INDY_PAUSE_OBJ_TILE * 32;
    IO32(0x040000dc) = 0x84000000u | ((HUD_OBJ_END - INDY_PAUSE_OBJ_TILE) * 8);
    IO32(0x040000d4) = (uintptr_t)damage_art;
    IO32(0x040000d8) = 0x06010000 + DAMAGE_OBJ_TILE * 32;
    IO32(0x040000dc) = 0x84000000u | (DAMAGE_PIT_TILE_COUNT * 8);
    for (unsigned y = 0; y < 2; ++y)
        for (unsigned x = 0; x < 4; ++x)
            hud_map[y * 32 + 23 + x] = (uint16_t)(MPH_TILE + 4 * y + x);
    for (unsigned y = 0; y < 2; ++y)
        for (unsigned x = 0; x < 4; ++x)
            hud_map[(y + 1) * 32 + 3 + x] = (uint16_t)(LAP_TILE + 4 * y + x);
    for (unsigned row = 0; row < CLOCK_HEIGHT; ++row)
        for (unsigned y = 0; y < 8; ++y) {
            IO32(0x06000000 + (CLOCK_TILE + row * CLOCK_WIDTH) * 32 + y * 4) = 0;
            IO32(0x06000000 + (CLOCK_TILE + row * CLOCK_WIDTH + CLOCK_WIDTH - 1) * 32 + y * 4) = 0;
        }
}

__attribute__((target("arm"), section(".iwram.code"), noinline))
static void expand_menu_tile(const uint16_t *source, uint32_t *destination) {
#pragma clang loop unroll(disable)
    for (unsigned row = 0; row < 8; ++row) {
        uint32_t pixels = source[row];
        pixels = (pixels | pixels << 8) & 0x00ff00ff;
        pixels = (pixels | pixels << 4) & 0x0f0f0f0f;
        pixels = (pixels | pixels << 2) & 0x33333333;
        destination[row] = pixels + 0x11111111;
    }
}

__attribute__((target("arm")))
static void menu_background(unsigned art) {
    const uint16_t *map = menu_maps + art * MENU_TILES;
    for (unsigned i = 0; i < MENU_TILES; ++i) {
        if (shown_map && shown_map[i] == map[i] && !dirty[i]) continue;
        dirty[i] = 0;
        expand_menu_tile(menu_atlas + map[i] * 8, menu_tiles + i * 8);
    }
    shown_map = map;
    menu_pending = 1;
}

void indy_menu_publish(void) {
    if (!menu_pending) return;
    menu_pending = 0;
    IO16(0x040000ba) = 0;
    IO32(0x040000d4) = (uintptr_t)menu_tiles;
    IO32(0x040000d8) = MENU_VRAM;
    IO32(0x040000dc) = 0x84000000u | (MENU_TILES * 8);
    IO32(0x04000018) = 512 - 20;
    IO16(0x0400000c) = (MENU_MAP << 8) | (1 << 2);
    IO16(0x04000048) = 0x04;
    IO16(0x04000000) = 0x2640;
}

void indy_startup_animate(unsigned phase) {
    menu_background(ART_STARTUP + phase);
}

static void menu_box(unsigned x, unsigned y, unsigned width, unsigned height) {
    for (unsigned row = y; row < y + height; ++row)
        for (unsigned col = x; col < x + width; ++col) {
            if (row != y && row != y + height - 1 && col != x && col != x + width - 1) continue;
            unsigned tile = (row / 8) * MENU_WIDTH + col / 8;
            unsigned shift = (col & 7) * 4;
            uint32_t *pixel = &menu_tiles[tile * 8 + (row & 7)];
            *pixel = (*pixel & ~(15u << shift)) | (4u << shift);
            dirty[tile] = 1;
        }
}

static void menu_word(unsigned x, unsigned y, const char *label) {
    unsigned tile = (y / 8) * MENU_WIDTH + x / 8;
    for (; *label; ++label, ++tile) {
        if (*label < '0' || *label > 'Z') continue;
        const uint32_t *glyph_rows = menu_font + (*label - '0') * 16;
        for (unsigned half = 0; half < 2; ++half) {
            unsigned at = tile + half * MENU_WIDTH;
            dirty[at] = 1;
            for (unsigned row = 0; row < 8; ++row) {
                uint32_t ink = *glyph_rows++;
                uint32_t mask = ink | (ink >> 1) | (ink >> 2) | (ink >> 3);
                mask = (mask & 0x11111111u) * 15;
                uint32_t *pixel = &menu_tiles[at * 8 + row];
                *pixel = (*pixel & ~mask) | ink;
            }
        }
    }
}

static void menu_time(unsigned x, unsigned y, unsigned ticks) {
    unsigned seconds = ticks / 20;
    unsigned minutes = seconds / 60;
    char time[] = "00:00";
    time[0] += minutes / 10 % 10;
    time[1] += minutes % 10;
    time[3] += seconds % 60 / 10;
    time[4] += seconds % 10;
    menu_word(x, y, time);
}

static void menu_rank(unsigned rank) {
    char text[] = "00";
    text[0] += rank / 10;
    text[1] += rank % 10;
    menu_word(72, 128, text);
}

void indy_menu_show(unsigned screen, unsigned car, unsigned manual, unsigned choice,
                    const indy_options_t *options, const indy_trial_result_t *result,
                    const indy_standings_t *standings) {
    switch (screen) {
    case INDY_STARTUP:
        indy_startup_animate(0);
        break;
    case INDY_TITLE:
        menu_background(ART_TITLE + choice);
        break;
    case INDY_CARS:
        menu_background(choice ? ART_CAR_MOTION + car * 4 + choice - 1 : ART_CARS + car);
        break;
    case INDY_TRANSMISSION:
        menu_background(choice ? ART_TRANSMISSION_MOTION + manual * 20 + choice - 1 :
                                 ART_TRANSMISSION + manual);
        break;
    case INDY_INTRO:
        if (choice == 0) menu_background(ART_TRANSMISSION + manual);
        else if (manual && choice <= 4) menu_background(ART_INTRO_MANUAL + choice - 1);
        else if (options->rain && choice >= 31) menu_background(ART_INTRO_RAIN + choice - 31);
        else menu_background(ART_INTRO + choice - 1);
        break;
    case INDY_OPTIONS: {
        static const char *const difficulty[] = {"MEDIUM", "EASY", "HARD"};
        static const uint8_t box[][4] = {
            {104, 30, 70, 20}, {104, 62, 64, 20}, {104, 94, 70, 20}, {152, 126, 48, 20}
        };
        char effect[] = "1";
        effect[0] += options->sound;
        menu_background(ART_OPTIONS);
        menu_word(112, 32, difficulty[options->difficulty]);
        menu_word(152, 64, effect);
        menu_word(112, 96, options->rain ? "RAIN" : "SUNNY");
        const uint8_t *selected = box[options->row];
        menu_box(selected[0], selected[1], selected[2], selected[3]);
        break;
    }
    case INDY_RESULTS:
        menu_background(ART_TRIAL);
        for (unsigned i = 0; i < 3; ++i) menu_time(128, 32 + i * 16, result->fastest[i]);
        menu_time(128, 80, result->cutoff_ticks);
        menu_time(128, 96, result->player_ticks);
        if (result->rank > 33) menu_word(8, 112, "PLAYER IS DISQUALIFIED??");
        menu_rank(result->rank);
        break;
    case INDY_STANDINGS:
        menu_background(ART_STANDINGS);
        for (unsigned i = 0; i < 3; ++i) menu_time(128, 32 + i * 16, standings->podium[i]);
        if (standings->retired) {
            menu_word(128, 96, "RETIRED??");
        } else {
            menu_time(128, 96, standings->ticks);
            menu_word(8, 128, "RANKING");
            menu_rank(standings->place);
        }
        break;
    case INDY_RETRY:
        menu_background(ART_RETRY);
        menu_box(65, choice ? 94 : 62, 70, 20);
        break;
    case INDY_WINNER:
        menu_background(ART_WINNER + choice);
        break;
    }
}

static void hud_obj(unsigned slot, unsigned x, unsigned y, unsigned tile, unsigned shape) {
    unsigned obj = 0x07000000 + slot * 8;
    IO16(obj) = (uint16_t)(y | shape);
    IO16(obj + 2) = (uint16_t)x;
    IO16(obj + 4) = (uint16_t)(0x1000 | tile);
}

static unsigned hud_letter(char letter) {
    for (unsigned i = 0; i < sizeof(hud_letters) - 1; ++i)
        if (hud_letters[i] == letter) return HUD_LETTERS + 2 * i;
    return HUD_LETTERS;
}

static void hud_line(unsigned first, unsigned x, unsigned y, const char *text) {
    for (unsigned i = 0; text[i]; ++i)
        hud_obj(first + i, x + i * 8, y, hud_letter(text[i]), 0x8000);
}

void indy_damage_hud(unsigned damage, unsigned page) {
    /* 80:5753 flashes descriptor 56 using the low RTC bit. */
    static unsigned shown;
    unsigned warning = damage >= 32 && (native_traffic_clock & 1);
    /* 80:515D draws descriptor 75 in the two pit sections. */
    unsigned pit = damage >= 31 && (page - 5 <= 0x1e || page - 0x80 <= 0x1e);
    unsigned display = warning | pit << 1;
    if (display == shown) return;
    shown = display;
    if (warning) {
        hud_obj(41, 0x8019, 64, DAMAGE_OBJ_TILE, 0x4000);
        hud_obj(42, 57, 64, DAMAGE_OBJ_TILE + 8, 0x8000);
        IO16(0x07000004 + 41 * 8) |= 0x0400;
        IO16(0x07000004 + 42 * 8) |= 0x0400;
    } else {
        IO16(0x07000000 + 41 * 8) = 0x200;
        IO16(0x07000000 + 42 * 8) = 0x200;
    }
    if (pit) {
        /* Descriptor 75 is drawn over the right rail. Match its BG priority. */
        hud_obj(43, 0x80b4, 32, PIT_OBJ_TILE, 0x4000);
    } else {
        IO16(0x07000000 + 43 * 8) = 0x200;
    }
}

static inline void hud_digit(unsigned slot, unsigned x, unsigned y, unsigned digit) {
    hud_obj(slot, x, y, HUD_FONT + 2 * digit, 0x8000);
}

static inline void hud_two_digits(unsigned first, unsigned x, unsigned y, unsigned value) {
    unsigned tens = value / 10;
    hud_digit(first, x, y, tens);
    hud_digit(first + 1, x + 8, y, value - tens * 10);
}

void indy_pause_hud(int visible, unsigned choice) {
    if (visible) {
        for (unsigned item = 0; item < 3; ++item) {
            unsigned offset = item * PAUSE_ITEM_TILES;
            unsigned source = offset + (item == choice ? PAUSE_PANEL_TILES : 0);
            IO32(0x040000d4) = (uintptr_t)(pause_panel + source * 8);
            IO32(0x040000d8) = 0x06000000 + (PAUSE_TILE + offset) * 32;
            IO32(0x040000dc) = 0x84000000u | (PAUSE_ITEM_TILES * 8);
        }
    }
    uintptr_t heading = 0x07000000 + 16 * 8;
    IO16(heading) = visible ? 0x4010 : 0x200;
    IO16(heading + 2) = 0x8000 | 100;
    IO16(heading + 4) = 0x1000 | INDY_PAUSE_OBJ_TILE;
    hud_obj(17, 132, 16, INDY_PAUSE_OBJ_TILE + 8, visible ? 0x8000 : 0x200);
    for (unsigned y = 0; y < 6; ++y)
        for (unsigned x = 0; x < 11; ++x)
            hud_map[(y + 6) * 32 + 10 + x] = visible ? (uint16_t)(PAUSE_TILE + y * 11 + x) : HUD_EMPTY_TILE;
}

void indy_turn_hud(unsigned bend) {
    static unsigned shown_bend = UINT32_MAX;
    if (bend == shown_bend) return;
    shown_bend = bend;
    unsigned arrows = bend ? (bend >= 6 ? bend / 2 - 1 : 1) : 0;
    for (unsigned i = 0; i < 3; ++i) {
        uintptr_t obj = 0x07000000 + (4 + i) * 8;
        IO16(obj) = i < arrows ? 0x8016 : 0x200;
        IO16(obj + 2) = (uint16_t)(0x8000 | (180 - 16 * i));
        IO16(obj + 4) = 0x1000 | TURN_OBJ_TILE;
    }
}

static void hud_clock_map(int visible) {
    for (unsigned row = 0; row < CLOCK_HEIGHT; ++row)
        for (unsigned x = 0; x < CLOCK_WIDTH; ++x)
            hud_map[row * 32 + 10 + x] = visible ? (uint16_t)(CLOCK_TILE + row * CLOCK_WIDTH + x) : HUD_EMPTY_TILE;
}

__attribute__((target("arm")))
static void hud_clock_glyph(unsigned column, unsigned digit) {
    /* LCD X=64 maps to GBA X=84, four pixels into the first tile. */
    uintptr_t tile = 0x06000000 + (CLOCK_TILE + column * 2) * 32;
    const uint32_t *glyph = clock_font + digit * 6 * 8;
    for (unsigned row = 0; row < CLOCK_HEIGHT; ++row) {
        for (unsigned y = 0; y < 8; ++y) {
            uintptr_t line = tile + y * 4;
            uint32_t left = glyph[y], right = glyph[8 + y];
            IO16(line + 2) = (uint16_t)left;
            IO32(line + 32) = left >> 16 | right << 16;
            IO16(line + 64) = (uint16_t)(right >> 16);
        }
        glyph += 16;
        tile += CLOCK_WIDTH * 32;
    }
}

static void hud_clock(unsigned seconds) {
    static uint8_t shown[] = {255, 255, 255, 255, 255};
    unsigned minutes = seconds / 60 % 100;
    unsigned digits[] = {minutes / 10, minutes % 10, 10, seconds % 60 / 10, seconds % 10};
    for (unsigned i = 0; i < 5; ++i) {
        if (shown[i] == digits[i]) continue;
        hud_clock_glyph(i, digits[i]);
        shown[i] = (uint8_t)digits[i];
    }
}

void indy_race_banner(unsigned banner) {
    for (unsigned i = 21; i < 34; ++i) IO16(0x07000000 + i * 8) = 0x200;
    if (banner == INDY_BANNER_ROLLING || banner == INDY_BANNER_READY || banner == INDY_BANNER_GO) {
        /* 83:76E6–770E places these three masked pictures over the track.
         * The roll can use crash tiles. GO stays above the traffic slots. */
        unsigned go = banner == INDY_BANNER_GO;
        unsigned count = go ? 1 : banner == INDY_BANNER_READY ? 5 : 3;
        unsigned tile = go ? GO_BANNER_TILE : START_BANNER_TILE;
        IO32(0x040000d4) = (uintptr_t)(start_banners + (go ? 5 * START_BANNER_TILES * 8 : 0));
        IO32(0x040000d8) = 0x06010000 + tile * 32;
        IO32(0x040000dc) = 0x84000000u | (count * START_BANNER_TILES * 8);
        for (unsigned i = 0; i < count; ++i) {
            unsigned x = go ? 72 : i < 3 ? 4 + 64 * i : 58 + 64 * (i - 3);
            unsigned y = go ? 48 : i < 3 ? 64 : 32;
            hud_obj(21 + i, 0xc000 | (20 + x), y, tile + i * START_BANNER_TILES, 0x4000);
        }
    } else if (banner == INDY_BANNER_FINISH) {
        hud_line(21, 68, 64, "FINISH");
    } else if (banner == INDY_BANNER_TIMEOUT) {
        hud_line(21, 84, 64, "GAME OVER");
        for (unsigned i = 21; i < 30; ++i) {
            unsigned attr = 0x07000004 + i * 8;
            IO16(attr) |= 0x0400;
        }
    }
}

void indy_grid_hud(unsigned place, unsigned seconds) {
    static unsigned shown_place, shown_seconds;
    if (!place) {
        if (shown_place) {
            for (unsigned i = 36; i < 41; ++i) IO16(0x07000000 + i * 8) = 0x200;
            hud_clock_map(0);
        }
    } else {
        if (!shown_place) {
            hud_line(38, 44, 0, "/");
            hud_two_digits(39, 52, 0, 33);
            hud_clock_map(1);
        }
        if (place != shown_place) hud_two_digits(36, 28, 0, place);
        if (!shown_place || seconds != shown_seconds) {
            hud_clock(seconds);
            shown_seconds = seconds;
        }
    }
    shown_place = place;
}

void indy_race_hud(unsigned speed, unsigned lap, unsigned gear, unsigned car, unsigned manual) {
    /* Menus hide the HUD with DISPCNT and preserve these OAM slots. */
    static unsigned shown_speed = UINT32_MAX, shown_status = UINT32_MAX;
    unsigned status_value = (lap << 8) | (car << 5) | (manual << 4) | gear;
    if (status_value != shown_status) {
        char car_name[] = "CAR A";
        car_name[4] += car;
        hud_line(120, 28, 32, car_name);
        hud_two_digits(8, 52, 12, lap % 100);
        uintptr_t gear_label = 0x07000000 + 18 * 8;
        IO16(gear_label) = manual ? 0x400e : 0x200;
        IO16(gear_label + 2) = 0x8000 | 164;
        IO16(gear_label + 4) = 0x1000 | GEAR_OBJ_TILE;
        if (manual) {
            IO16(0x07000000 + 11 * 8) = IO16(0x07000000 + 12 * 8) = 0x200;
            hud_digit(125, 196, 16, gear);
        } else {
            hud_line(11, 196, 16, "AT");
            IO16(0x07000000 + 125 * 8) = 0x200;
        }
        shown_status = status_value;
    }
    if (speed != shown_speed) {
        unsigned hundreds = speed / 100;
        hud_digit(13, 164, 0, hundreds);
        hud_two_digits(14, 172, 0, speed - hundreds * 100);
        shown_speed = speed;
    }
}
