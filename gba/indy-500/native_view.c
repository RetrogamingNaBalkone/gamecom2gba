#include "native_race.h"

#define IO16(address) (*(volatile uint16_t *)(address))
#define IO32(address) (*(volatile uint32_t *)(address))

enum { BG_TILES = 0x06000000, OBJ_TILES = 0x06010000, OBJ_ATTR = 0x07000000 };
enum { RIGHT_RAIL_MAP = 22, LEFT_RAIL_MAP = 24, GROUND_MAP = 28, ROAD_MAP_FORWARD = 29,
       BEZEL_MAP = 30, ROAD_MAP_REVERSE = 31 };
enum { PIT_MAP = 23, PIT_MAP_WORDS = 20 * 16 };
static const uint8_t road_maps[] = {GROUND_MAP, ROAD_MAP_FORWARD, ROAD_MAP_REVERSE};
enum { ROAD_TILE = 641, ROAD_TEXTURE_TOP = 56 };
enum { RIVAL_OBJ = 20, RIVAL_TILE = 256, SPRAY_OBJ = 46, WALL_CRASH_OBJ = 50 };
enum { VISIBLE_LINES = 160 };
enum { RIVAL_ART_BYTES = 32 * 32, RIVAL_ART_INDEX_BYTES = 140 };
enum {
    COCKPIT_TILE = RIVAL_TILE + INDY_RIVAL_TILES,
    SPRAY_TILE = COCKPIT_TILE + 2 * INDY_COCKPIT_FRAME_TILES,
    WALL_CRASH_TILE = INDY_PAUSE_OBJ_TILE + 64,
    WALL_CRASH_TILE_COUNT = 1024 - WALL_CRASH_TILE,
    COCKPIT_UPLOAD_TILES = 160
};
enum { FINISH_ART_COUNT = 7, FINISH_ART_TILE_COUNT = 16,
       FINISH_ART_LOW_PARTS = INDY_CAR_TILES / FINISH_ART_TILE_COUNT,
       FINISH_ART_HIGH_TILE = COCKPIT_TILE + 128, FINISH_ART_CACHE_BYTES = 73728 };

/* The VBlank IRQ stops DMA before these tables are reused. The last visible
 * HBlank also consumes an entry. */
static uint32_t scan_scroll[VISIBLE_LINES + 1] __attribute__((section(".ewram_scratch")));
static unsigned road_phase;
static unsigned road_scroll_phase;
static unsigned road_line;
static unsigned road_draw_wait, road_draw_position;
enum { ROAD_MARK_FRAMES = 6, ROAD_MARK_TILES = 128, ROAD_DRAW_PERIODS = 6 };
static const uint8_t road_mark_slots[] = {7, 10, 19, 48, 49, 114, 115, 116, 117, 118, 119, 126};
static const uint32_t *road_marks_assets;
static uint32_t cockpit_tiles_backup[ROAD_MARK_TILES * 8] __attribute__((section(".ewram_scratch")));
static unsigned road_mark_frame = ROAD_MARK_FRAMES, road_mark_count, road_mark_tile;
static unsigned cockpit_restore_words;
static int cockpit_backup_valid;
static unsigned rail_variant, rail_map_words, loaded_rain;
static const uint8_t *course;
static const uint8_t *road;
static const uint32_t *road_tiles;
static const uint32_t *rail_assets;
static const uint32_t *pit_assets, *pit_picture;
static const uint32_t *chase_tiles;
static unsigned chase_in_vram;
static const uint8_t *wall_crash;
enum { WALL_CRASH_FRAMES = 18, WALL_CRASH_CACHE_BYTES = 86016 };
static uint32_t wall_cache[WALL_CRASH_CACHE_BYTES / 4] __attribute__((section(".ewram_scratch")));
static unsigned wall_frame, wall_blocks, cached_frames, cache_words;
static unsigned wall_cache_start[WALL_CRASH_FRAMES];
static const uint8_t *wall_chunk;
static const uint8_t *finish_art, *finish_art_chunk;
static uint32_t finish_art_cache[FINISH_ART_CACHE_BYTES / 4] __attribute__((section(".ewram_scratch")));
static unsigned finish_art_offsets[FINISH_ART_COUNT];
static unsigned finish_art_cached, finish_art_words, finish_art_parts;
static unsigned finish_art_on_screen = UINT32_MAX, finish_art_uploaded = UINT32_MAX;
static uint32_t tile_staging[WALL_CRASH_TILE_COUNT * 8] __attribute__((section(".iwram_scratch")));
static unsigned upload_frame, upload_words;
static const uint8_t *cockpit_neutral_chunk, *cockpit_turn_tiles;
static uint32_t neutral_cockpit[2][COCKPIT_UPLOAD_TILES * 8]
    __attribute__((section(".iwram_scratch")));
static const uint16_t *cockpit_spans;
static unsigned cockpit_span_count, cockpit_upload_bytes;
static uint8_t cockpit_in_vram[2];
static uint8_t rival_matrix_class[INDY_VISIBLE_RIVALS] __attribute__((section(".iwram_scratch")));
#ifdef INDY_STORED_CONTACTS
static uint16_t rival_matrix_size[INDY_VISIBLE_RIVALS];
static const uint8_t *rival_art;
static unsigned rival_in_vram[INDY_VISIBLE_RIVALS];
#endif

/* Fixed-point reciprocals for rail height and affine sprite extents. */
#define DISPLAY_RECIPROCALS(first) \
    65536 / (first), 65536 / ((first) + 1), 65536 / ((first) + 2), 65536 / ((first) + 3), \
    65536 / ((first) + 4), 65536 / ((first) + 5), 65536 / ((first) + 6), 65536 / ((first) + 7)
static const uint16_t display_reciprocal[] = {
    DISPLAY_RECIPROCALS(2), DISPLAY_RECIPROCALS(10), DISPLAY_RECIPROCALS(18), DISPLAY_RECIPROCALS(26),
    DISPLAY_RECIPROCALS(34), DISPLAY_RECIPROCALS(42), DISPLAY_RECIPROCALS(50), DISPLAY_RECIPROCALS(58),
    DISPLAY_RECIPROCALS(66), DISPLAY_RECIPROCALS(74), DISPLAY_RECIPROCALS(82), DISPLAY_RECIPROCALS(90),
    DISPLAY_RECIPROCALS(98), DISPLAY_RECIPROCALS(106), DISPLAY_RECIPROCALS(114), DISPLAY_RECIPROCALS(122)
};
#undef DISPLAY_RECIPROCALS

static void copy(const void *source, uintptr_t target, unsigned words) {
    IO32(0x040000d4) = (uintptr_t)source;
    IO32(0x040000d8) = target;
    IO32(0x040000dc) = 0x84000000u | words;
}

static const uint16_t *wall_entry(unsigned frame) {
    return (const uint16_t *)(wall_crash + ((const uint32_t *)wall_crash)[frame]);
}

__attribute__((target("arm"), section(".iwram.code")))
static const uint8_t *unpack_lz_block(const uint8_t *source, uint8_t *pixel, unsigned length) {
    uint8_t *end = pixel + length;
    source += 4;
    while (pixel < end) {
        unsigned flags = *source++;
        for (unsigned bit = 0x80; bit && pixel < end; bit >>= 1) {
            if (flags & bit) {
                unsigned high = *source++;
                unsigned distance = ((high & 15) << 8) | *source++;
                unsigned count = (high >> 4) + 3;
                const uint8_t *match = pixel - distance - 1;
                while (count--) *pixel++ = *match++;
            } else {
                *pixel++ = *source++;
            }
        }
    }
    return (const uint8_t *)(((uintptr_t)source + 3) & ~3u);
}

static unsigned stage_lz_block(const uint8_t **next, uintptr_t target) {
    const uint8_t *block = *next;
    unsigned length = *(const uint32_t *)block >> 8;
    *next = unpack_lz_block(block, (uint8_t *)tile_staging, length);
    unsigned words = length / 4;
    copy(tile_staging, target, words);
    return words;
}

static const uint16_t *finish_art_entry(unsigned art) {
    return (const uint16_t *)(finish_art + ((const uint32_t *)finish_art)[art]);
}

static void prepare_finish_art(void) {
    if (finish_art_cached == FINISH_ART_COUNT) return;
    const uint16_t *entry = finish_art_entry(finish_art_cached);
    if (!finish_art_chunk) {
        finish_art_offsets[finish_art_cached] = finish_art_words;
        finish_art_chunk = (const uint8_t *)(entry + 2 + ((entry[0] + 1) & ~1u));
    }
    finish_art_words += stage_lz_block(&finish_art_chunk, (uintptr_t)(finish_art_cache + finish_art_words));
    if (finish_art_words == finish_art_offsets[finish_art_cached] + entry[0] * FINISH_ART_TILE_COUNT * 8) {
        ++finish_art_cached;
        finish_art_chunk = 0;
    }
}

void indy_prepare_wall_crash(void) {
    if (cached_frames >= WALL_CRASH_FRAMES) {
        prepare_finish_art();
        return;
    }
    const uint16_t *entry = wall_entry(cached_frames);
    if (!wall_chunk) wall_chunk = (const uint8_t *)(entry + 2 + ((entry[0] + 1) & ~1u));
    /* One bounded chunk per menu period. The mandatory introduction
     * gives the cache time to finish before the first race. */
    cache_words += stage_lz_block(&wall_chunk, (uintptr_t)(wall_cache + cache_words));
    if (cache_words == wall_cache_start[cached_frames] + entry[1] * 8) {
        ++cached_frames;
        wall_chunk = 0;
        if (cached_frames < WALL_CRASH_FRAMES) wall_cache_start[cached_frames] = cache_words;
    }
}

static volatile uint16_t *map(unsigned block) {
    return (volatile uint16_t *)(BG_TILES + block * 2048);
}

static inline void fill_words(uintptr_t target, unsigned words, uint32_t value) {
    volatile const uint32_t source = value;
    IO32(0x040000d4) = (uintptr_t)&source;
    IO32(0x040000d8) = target;
    IO32(0x040000dc) = 0x85000000u | words;
}

static void clear_tiles(uintptr_t target, unsigned words) {
    fill_words(target, words, 0);
}

static void prepare_race_map_rows(unsigned start) {
    for (unsigned y = start; y < start + 4 && y < ROAD_TEXTURE_TOP / 8; ++y) {
        unsigned first = 1 + y * 25;
        for (unsigned variant = 0; variant < sizeof road_maps; ++variant) {
            volatile uint16_t *row = map(road_maps[variant]) + y * 32;
            for (unsigned x = 0; x < 32; ++x)
                row[x] = (uint16_t)(x < 25 ? first + x : 0);
        }
    }
}

void indy_display_init(const uint8_t *source) {
    IO16(0x04000000) = 0x80;
    copy(source, 0x05000000, 8);
    copy(source, 0x05000200, 8);
    copy(source, 0x05000220, 8);
    IO16(0x05000228) = 0; /* The crash art uses the LCD's darkest shade. */
    const uint8_t *bezel = source + INDY_BEZEL;
    for (unsigned i = 0; i < 32 * 32; ++i) map(BEZEL_MAP)[i] = 512;
    for (unsigned y = 0; y < 20; ++y) {
        for (unsigned side = 0; side < 2; ++side) {
            unsigned index = 1 + 6 * y + 3 * side, column = 27 * side;
            copy(bezel + (30 * y + column) * 32, BG_TILES + 0x4000 + 32 * index, 24);
            for (unsigned tile = 0; tile < 3; ++tile)
                map(BEZEL_MAP)[y * 32 + column + tile] = (uint16_t)(512 + index + tile);
        }
    }
    clear_tiles(BG_TILES + 0x4000, 8);
    for (unsigned i = 0; i < 128; ++i) IO16(OBJ_ATTR + i * 8) = 0x0200;
    /* The three rival affine matrices scale only. */
    for (unsigned slot = 0; slot < INDY_VISIBLE_RIVALS; ++slot) {
        IO16(OBJ_ATTR + slot * 32 + 14) = 0;
        IO16(OBJ_ATTR + slot * 32 + 22) = 0;
    }
    IO16(0x04000008) = (GROUND_MAP << 8) | 1;
    IO16(0x0400000a) = BEZEL_MAP << 8;
    IO16(0x04000018) = 512 - 20;
    IO16(0x0400001c) = 512 - 20;
    IO16(0x04000040) = (20 << 8) | 220;
    IO16(0x04000044) = 160;
    IO16(0x0400004a) = 0x02;
}

static int prepare_neutral_cockpit(unsigned tread) {
    static unsigned loaded_words;
    uintptr_t frame = OBJ_TILES + (COCKPIT_TILE + tread * INDY_COCKPIT_FRAME_TILES) * 32;
    loaded_words += stage_lz_block(&cockpit_neutral_chunk, frame + loaded_words * 4);
    if (loaded_words < INDY_COCKPIT_FRAME_TILES * 8) return 0;
    loaded_words = 0;
    /* Keep just the regions overwritten by non-neutral poses. */
    uint32_t *target = neutral_cockpit[tread];
    for (unsigned i = 0; i < cockpit_span_count; ++i) {
        unsigned span = cockpit_spans[i];
        unsigned words = (span >> 8) * 8;
        copy((const void *)(frame + (span & 255) * 32), (uintptr_t)target, words);
        target += words;
    }
    return 1;
}

int indy_prepare_race_view(const uint8_t *source) {
    static unsigned phase;
    switch (phase) {
    case 0: {
        course = source + INDY_COURSE;
        const uint8_t *presentation = source + *(const uint32_t *)(source + INDY_PRESENTATION_OFFSET);
        road = presentation + 4;
        road_tiles = (const uint32_t *)(road + 3 * (VISIBLE_LINES - ROAD_TEXTURE_TOP) / 8 * 64);
        chase_tiles = road_tiles + 1 + *road_tiles * 8;
        const uint32_t *rival_offset = chase_tiles + 4 * INDY_CAR_TILES * 8;
        rail_assets = rival_offset + 3;
        road_marks_assets = (const uint32_t *)((const uint8_t *)rival_offset + rival_offset[1]);
        pit_assets = rival_offset + rival_offset[2] / 4;
#ifdef INDY_STORED_CONTACTS
        rival_art = (const uint8_t *)rival_offset + *rival_offset;
        for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) rival_in_vram[i] = UINT32_MAX;
#endif
        wall_crash = source + *(const uint32_t *)(source + INDY_WALL_CRASH_OFFSET);
        finish_art = source + *(const uint32_t *)(source + INDY_FINISH_ART_OFFSET);
        const uint16_t *cockpit = (const uint16_t *)(source + *(const uint32_t *)(source + INDY_COCKPIT_OFFSET));
        cockpit_upload_bytes = cockpit[0] * 32;
        cockpit_span_count = cockpit[1];
        cockpit_spans = cockpit + 2;
        const uint32_t *turns_offset = (const uint32_t *)(cockpit_spans + ((cockpit_span_count + 1) & ~1u));
        cockpit_turn_tiles = (const uint8_t *)turns_offset + *turns_offset;
        cockpit_neutral_chunk = (const uint8_t *)(turns_offset + 1);
        road_phase = UINT32_MAX;
        clear_tiles((uintptr_t)map(RIGHT_RAIL_MAP), 4 * 512);
        break;
    }
    case 1:
    case 2:
    case 3:
    case 4:
    case 5:
        prepare_race_map_rows((phase - 1) * 4);
        break;
    case 6:
        clear_tiles(BG_TILES, 8);
        copy(source + INDY_SKY, BG_TILES + 32, INDY_SKY_TILES * 8);
        break;
    case 7:
        break;
    case 8:
        copy(source + INDY_CAR, OBJ_TILES, INDY_CAR_TILES * 8);
        copy(source + INDY_RIVAL, OBJ_TILES + RIVAL_TILE * 32, INDY_RIVAL_TILES * 8);
        copy(source + INDY_SPLASH, OBJ_TILES + SPRAY_TILE * 32, INDY_SPLASH_TILES * 8);
        break;
    case 9:
    case 10:
        if (!prepare_neutral_cockpit(phase - 9)) return 0;
        break;
    case 11: {
        enum { MAP_WORDS = (VISIBLE_LINES - ROAD_TEXTURE_TOP) / 8 * 16 };
        fill_words((uintptr_t)scan_scroll, ROAD_TEXTURE_TOP, 512 - 20);
        copy((const void *)(OBJ_TILES + COCKPIT_TILE * 32),
             (uintptr_t)cockpit_tiles_backup, ROAD_MARK_TILES * 8);
        cockpit_backup_valid = 1;
        for (unsigned word = 0; word < 8; ++word)
            IO32(BG_TILES + word * 4) = 0x44444444;
        for (unsigned i = 0; i < 3; ++i) {
            copy(road + i * MAP_WORDS * 4, (uintptr_t)(map(road_maps[i]) + ROAD_TEXTURE_TOP / 8 * 32), MAP_WORDS);
            for (unsigned x = 0; x < 32; ++x)
                map(road_maps[i])[20 * 32 + x] = 0;
        }
        break;
    }
    default:
        return 1;
    }
    ++phase;
    return 0;
}

static void hide_spray(void) {
    IO16(OBJ_ATTR + SPRAY_OBJ * 8) = 0x200;
    IO16(OBJ_ATTR + (SPRAY_OBJ + 1) * 8) = 0x200;
}

static void leave_wall_crash(void) {
    if (!wall_blocks) return;
    for (unsigned part = 0; part < wall_blocks; ++part) IO16(OBJ_ATTR + (WALL_CRASH_OBJ + part) * 8) = 0x200;
    wall_blocks = 0;
}

static void leave_finish_art(void) {
    if (finish_art_on_screen == UINT32_MAX) return;
    for (unsigned part = 0; part < finish_art_parts; ++part) IO16(OBJ_ATTR + (WALL_CRASH_OBJ + part) * 8) = 0x200;
    finish_art_parts = 0;
    finish_art_on_screen = finish_art_uploaded = UINT32_MAX;
}

static void present_finish_art(unsigned frame) {
    if (finish_art_on_screen == frame) return;
    const uint8_t *pose = finish_art + 4 * (FINISH_ART_COUNT + frame);
    unsigned art = pose[2], flip = pose[3];
    if (art >= finish_art_cached) return;
    const uint16_t *entry = finish_art_entry(art);
    unsigned parts = entry[0], width = entry[1];
    if (finish_art_uploaded != art) {
        unsigned low = parts < FINISH_ART_LOW_PARTS ? parts : FINISH_ART_LOW_PARTS;
        const uint32_t *pixels = finish_art_cache + finish_art_offsets[art];
        copy(pixels, OBJ_TILES, low * FINISH_ART_TILE_COUNT * 8);
        if (parts > low) {
            copy(pixels + low * FINISH_ART_TILE_COUNT * 8, OBJ_TILES + FINISH_ART_HIGH_TILE * 32,
                 (parts - low) * FINISH_ART_TILE_COUNT * 8);
            cockpit_in_vram[0] = cockpit_in_vram[1] = UINT8_MAX;
        }
        chase_in_vram = UINT32_MAX;
        finish_art_uploaded = art;
    }
    for (unsigned part = 0; part < parts; ++part) {
        unsigned position = entry[2 + part], x = (uint8_t)position;
        int origin = 20 + pose[0] + (flip ? (int)width - (int)x - 32 : (int)x);
        unsigned tile = FINISH_ART_TILE_COUNT * part;
        if (part >= FINISH_ART_LOW_PARTS) tile += FINISH_ART_HIGH_TILE - INDY_CAR_TILES;
        uintptr_t obj = OBJ_ATTR + (WALL_CRASH_OBJ + part) * 8;
        IO16(obj) = (uint16_t)(((position >> 8) + pose[1]) & 255);
        IO16(obj + 2) = (uint16_t)(0x8000 | (flip ? 0x1000 : 0) | (origin & 511));
        IO16(obj + 4) = (uint16_t)(0x1000 | tile);
    }
    for (unsigned part = parts; part < finish_art_parts; ++part) IO16(OBJ_ATTR + (WALL_CRASH_OBJ + part) * 8) = 0x200;
    finish_art_parts = parts;
    finish_art_on_screen = frame;
}

void indy_race_show(unsigned rain) {
    /* Menus hide the crash sprites without changing their tiles.
     * indy_race_present keeps or clears the pose according to the race state. */
    const uint8_t *source = course - INDY_COURSE;
    if (rain != loaded_rain) {
        copy(source + (rain ? INDY_RAIN_SKY : INDY_SKY), BG_TILES + 32, INDY_SKY_TILES * 8);
        loaded_rain = rain;
    }
    IO16(0x0400000c) = (1 << 14) | (LEFT_RAIL_MAP << 8) | (2 << 2);
    IO16(0x0400000e) = (1 << 14) | (RIGHT_RAIL_MAP << 8) | (2 << 2);
    copy(road_tiles + 1, BG_TILES + ROAD_TILE * 32, *road_tiles * 8);
    road_draw_wait = 0;
    rail_variant = UINT32_MAX;
    if (pit_picture) {
        clear_tiles((uintptr_t)map(PIT_MAP), PIT_MAP_WORDS);
        pit_picture = 0;
    }
    IO16(0x04000048) = 0x1f;
    hide_spray();
    for (unsigned slot = 0; slot < INDY_VISIBLE_RIVALS; ++slot) {
        rival_matrix_class[slot] = 0;
#ifdef INDY_STORED_CONTACTS
        rival_matrix_size[slot] = UINT16_MAX;
#endif
    }
    IO16(0x04000000) = 0x3f40;
}

static inline void write_rival_matrix(unsigned slot, unsigned width_scale, unsigned height_scale) {
    uintptr_t matrix = OBJ_ATTR + slot * 32;
    IO16(matrix + 6) = (uint16_t)width_scale;
    IO16(matrix + 30) = (uint16_t)height_scale;
}

#ifdef INDY_STORED_CONTACTS
static inline unsigned rival_scale(unsigned source, unsigned target) {
    if (target == 1) return source << 8;
    unsigned scale = source * display_reciprocal[target - 2] >> 8;
    return scale + ((scale + 1) * target <= source << 8);
}

static unsigned rival_appearance(unsigned sprite, uint32_t bounds) {
    unsigned shape = (uint8_t)sprite, lane = (uint8_t)(sprite >> 8);
    unsigned lateral = (uint8_t)(sprite >> 16), bend = sprite >> 24;
    const uint8_t *sizes = course + INDY_COLLISION_DATA - INDY_COURSE + 24 + (0x9ae1 - 0x999f) + shape;
    unsigned width = (uint8_t)(bounds >> 16), height = bounds >> 24;
    unsigned style = lane > 0x30 && lane <= 0xcf;
    if ((lane < 0x80 && bend > 2) ||
        (lane >= 0x80 && (lateral <= 0x30 || lateral > 0xd0) && bend > 4))
        style = 2;
    /* Edge paths choose their shape from the full, untrimmed height. */
    if ((uint8_t)bounds == 0 || (uint8_t)bounds + width >= 200) {
        if (height == sizes[0x9bc7 - 0x9ae1] && bend > (lane < 0x80 ? 2 : 4))
            style = 2;
        else if (height == sizes[0x9b6b - 0x9ae1])
            style = 1;
    }
    return shape * INDY_RIVAL_STYLE_COUNT + style +
           (style && lane < 0x80 ? INDY_RIVAL_SPRITE_FLIP : 0);
}

static void present_stored_rival(unsigned slot, uint32_t bounds, unsigned appearance) {
    uintptr_t obj = OBJ_ATTR + (slot ? 33 + slot : RIVAL_OBJ) * 8;
    unsigned x = (uint8_t)bounds, y = (uint8_t)(bounds >> 8);
    unsigned width = (uint8_t)(bounds >> 16);
    /* The cartridge clears the origin for an undrawn slot and may leave
     * the previous extent in the upper halfword. */
    if (!indy_rival_can_draw(bounds)) {
        IO16(obj) = 0x200;
        return;
    }
    unsigned art = rival_art[appearance & 255];
    const uint8_t *entry = rival_art + RIVAL_ART_INDEX_BYTES + art * (4 + RIVAL_ART_BYTES);
    unsigned tile = slot ? WALL_CRASH_TILE + (slot - 1) * 32 : RIVAL_TILE + 4;
    if (rival_in_vram[slot] != art) {
        copy(entry + 4, OBJ_TILES + tile * 32, RIVAL_ART_BYTES / 4);
        rival_in_vram[slot] = art;
    }
    unsigned art_width = entry[0], art_height = entry[1];
    int origin = (int)x;
    if (!x && width < art_width) origin -= art_width - width;
    unsigned flip = !!(appearance & INDY_RIVAL_SPRITE_FLIP);
    unsigned size = art | (flip << 8);
    if (rival_matrix_size[slot] != size) {
        unsigned x_scale = rival_scale(entry[2], art_width);
        write_rival_matrix(slot, flip ? (uint16_t)-x_scale : x_scale,
                           rival_scale(entry[3], art_height));
        rival_matrix_size[slot] = (uint16_t)size;
    }
    IO16(obj) = (uint16_t)(0x4300 | ((y + art_height / 2 - 32) & 255));
    IO16(obj + 2) = (uint16_t)(0xc000 | (slot << 9) | ((20 + origin + art_width / 2 - 64) & 511));
    IO16(obj + 4) = (uint16_t)tile;
}

static void present_trial_rival(const indy_race_t *race, unsigned bend, unsigned phase) {
    const uint8_t *data = course + INDY_COLLISION_DATA - INDY_COURSE;
    int lateral = race->lateral_q4 / 16;
    int lane = lateral > 0x5f ? 0x5f : lateral < -0x70 ? -0x70 : lateral;
    unsigned speed = race->speed_q8 >> 8;
    /* 81:6B44 takes the lane from CF and selects depth from the player's mph. */
    unsigned band = (speed > 180) + (speed > 200) + (speed > 220);
    indy_collision_view_t view = {
        .lateral = (uint8_t)lateral,
        .curvature = bend,
        .phase = phase,
        .full_size = 0
    };
    indy_collision_road(data, &view);
    uint32_t bounds = indy_rival_bounds(data, &view, 2 * band, (uint8_t)lane, 0xa0, 0);
    unsigned sprite = (15 + band) | (unsigned)(uint8_t)lane << 8 |
                      (unsigned)view.lateral << 16 | bend << 24;
    present_stored_rival(0, bounds, rival_appearance(sprite, bounds));
}
#else
static void present_rival(unsigned slot, int gap, int lane, int camera, int bend, unsigned cockpit, int depth_band) {
    unsigned number = slot ? 33 + slot : RIVAL_OBJ;
    uintptr_t obj = OBJ_ATTR + number * 8;
    if (lane == INDY_EMPTY_RIVAL || (depth_band < 0 && gap <= 0) || gap > 6000) {
        IO16(obj) = 0x200;
        return;
    }
    int depth = 6000 - gap;
    int spread = depth > 2000 ? depth - 2000 : 0;
    int x = 120 + camera + ((lane - camera) * spread >> 10) - (bend * spread >> 11);
    int y = 44 + ((depth > 1500 ? depth - 1500 : 0) >> 7);
    if (cockpit) x -= bend * 5 + camera;
    if (depth_band < 0 && gap > 3000) {
        if (cockpit) y -= depth >> 10;
        IO16(obj) = (uint16_t)(y - 8);
        IO16(obj + 2) = (uint16_t)(0x4000 | ((x - 8) & 511));
        IO16(obj + 4) = RIVAL_TILE;
        return;
    }
    if (depth_band >= 0) {
        /* 81:6296 indexes the cartridge's table by the high gap byte.
         * Render the corresponding bounds with the shared affine sprite. */
        static const uint8_t depth_class[] = {
            5, 5, 4, 4, 3, 3, 3, 2, 2, 2, 1, 1, 1, 1, 0, 0, 0, 0,
            [INDY_RIVAL_LEVEL_BAND] = 6, [INDY_RIVAL_BEHIND_BAND] = 7
        };
        static const uint16_t scales[][2] = {
            {33 * 256 / 11, 30 * 256 / 5},  {33 * 256 / 23, 30 * 256 / 11},
            {33 * 256 / 30, 30 * 256 / 16}, {33 * 256 / 45, 30 * 256 / 25},
            {33 * 256 / 46, 30 * 256 / 36}, {33 * 256 / 54, 30 * 256 / 47},
            {33 * 256 / 39, 30 * 256 / 56}, {33 * 256 / 35, 30 * 256 / 68}
        };
        static const uint8_t center_y[] = {49, 57, 65, 76, 86, 96, 111, 124};
        unsigned size = depth_class[depth_band];
        if (rival_matrix_class[slot] != size + 1) {
            write_rival_matrix(slot, scales[size][0], scales[size][1]);
            rival_matrix_class[slot] = (uint8_t)(size + 1);
        }
        y = center_y[size];
    } else {
        unsigned scale = 160 + (unsigned)(gap >> 3);
        write_rival_matrix(slot, scale, scale);
    }
    if (cockpit) y -= depth >> 10;
    IO16(obj) = (uint16_t)(0x4300 | (y - 32));
    IO16(obj + 2) = (uint16_t)(0xc000 | (slot << 9) | ((x - 64) & 511));
    IO16(obj + 4) = RIVAL_TILE + 4;
}
#endif

static void present_rails(int lateral, unsigned bend) {
    const uint8_t *edges = course + INDY_COLLISION_DATA - INDY_COURSE;
    int right = edges[bend] + lateral;
    if (right > 200) right = 200;
    if (right < 0) right = 0;
    int left = right ? 116 - right : (uint8_t)(edges[12 + bend] - lateral);
    if (left < 0) left = 0;
    if (left > 200) left = 200;

    unsigned variant = (uint8_t)lateral - 0x32u <= 0xcd - 0x32 ? 5 : bend / 2;
    if (variant != rail_variant) {
        const uint32_t *data = rail_assets + rail_assets[variant] / 4;
        unsigned words = data[1];
        uintptr_t right_map = (uintptr_t)map(RIGHT_RAIL_MAP);
        uintptr_t left_map = (uintptr_t)map(LEFT_RAIL_MAP);
        copy(data + 2, right_map, words);
        copy(data + 2 + words, left_map, words);
        copy(data + 2 + words * 2, BG_TILES + 0x8000, data[0] * 8);
        if (words < rail_map_words) {
            clear_tiles(right_map + words * 4, rail_map_words - words);
            clear_tiles(left_map + words * 4, rail_map_words - words);
        }
        rail_map_words = words;
        rail_variant = variant;
    }
    static const uint8_t top[] = {14, 14, 16, 20, 22, 8};
    IO16(0x04000018) = (uint16_t)(236 - left);
    IO16(0x0400001a) = (uint16_t)(256 - top[variant]);
    IO16(0x0400001c) = (uint16_t)(512 - 220 + right);
    IO16(0x0400001e) = (uint16_t)(256 - top[variant]);
    IO16(0x04000048) = 0x13 | (left ? 4 : 0) | (right ? 8 : 0);
}

static void stage_wall_frame(unsigned frame) {
    if (frame >= cached_frames) return;
    if (upload_frame != frame) {
        upload_frame = frame;
        upload_words = 0;
    }
    unsigned total = wall_entry(frame)[1] * 8;
    unsigned words = total - upload_words;
    if (words > 36 * 8) words = 36 * 8;
    if (words) {
        copy(wall_cache + wall_cache_start[frame] + upload_words,
             (uintptr_t)(tile_staging + upload_words), words);
        upload_words += words;
    }
}

static unsigned crash_frame_at_age(unsigned age, int rival) {
    /* 80:547B–5482 uses the same countdown for both crashes. Match the
     * displayed frames in the qualification rail and ranked contact traces. */
    static const uint8_t rail[] = {1, 7, 13, 21, 30, 38, 46, 54, 62, 70, 78, 87, 95, 103, 111, 119, 127, 135};
    static const uint8_t contact[] = {8, 8, 17, 27, 35, 43, 51, 59, 67, 76, 84, 92, 100, 108, 116, 125, 133, 140};
    const uint8_t *starts = rival ? contact : rail;
    if (age < starts[0]) return WALL_CRASH_FRAMES;
    unsigned frame = 0;
    while (frame + 1 < WALL_CRASH_FRAMES && age >= starts[frame + 1]) ++frame;
    return frame;
}

static void present_wall_crash(unsigned frame) {
    if (wall_blocks && frame == wall_frame) {
        if (frame + 1 < WALL_CRASH_FRAMES) stage_wall_frame(frame + 1);
        return;
    }

    const uint16_t *entry = wall_entry(frame);
#ifdef INDY_STORED_CONTACTS
    rival_in_vram[1] = rival_in_vram[2] = UINT32_MAX;
#endif
    unsigned blocks = entry[0], words = entry[1] * 8;
    const uint16_t *positions = entry + 2;
    if (!wall_blocks)
        for (unsigned part = 0; part < 4; ++part) IO16(OBJ_ATTR + part * 8) = 0x200;
    const uintptr_t target = OBJ_TILES + WALL_CRASH_TILE * 32;
    /* Catch-up may reach a pose before its staged copy is complete. */
    unsigned staged = upload_frame == frame ? upload_words : 0;
    if (staged) copy(tile_staging, target, staged);
    if (staged < words)
        copy(wall_cache + wall_cache_start[frame] + staged, target + staged * 4, words - staged);
    unsigned tile = WALL_CRASH_TILE;
    for (unsigned part = 0; part < blocks; ++part) {
        uintptr_t obj = OBJ_ATTR + (WALL_CRASH_OBJ + part) * 8;
        unsigned small = positions[part] & 0x100;
        IO16(obj) = (uint16_t)((positions[part] >> 8) & ~7u);
        IO16(obj + 2) = (uint16_t)((small ? 0 : 0x4000) | (positions[part] & 255));
        IO16(obj + 4) = (uint16_t)(0x1000 | tile);
        tile += small ? 1 : 4;
    }
    for (unsigned part = blocks; part < wall_blocks; ++part) IO16(OBJ_ATTR + (WALL_CRASH_OBJ + part) * 8) = 0x200;
    wall_frame = frame;
    wall_blocks = blocks;
}

static void load_chase_pose(unsigned pose) {
    if (pose == chase_in_vram) return;
    const uint8_t *tiles = pose ? (const uint8_t *)chase_tiles + (pose - 1) * INDY_CAR_TILES * 32 :
                                 course - INDY_COURSE + INDY_CAR;
    copy(tiles, OBJ_TILES, INDY_CAR_TILES * 8);
    chase_in_vram = pose;
}

static void present_road_marks(unsigned position, unsigned cockpit) {
    unsigned page = (position >> 8) & 255;
    unsigned frame = page & 15;
    unsigned tile = cockpit ? 0 : COCKPIT_TILE;
    uintptr_t cockpit_tiles = OBJ_TILES + COCKPIT_TILE * 32;
    if (frame >= ROAD_MARK_FRAMES || course[page]) frame = ROAD_MARK_FRAMES;
    if (cockpit_restore_words && (cockpit || frame == ROAD_MARK_FRAMES)) {
        /* Restore the inactive cockpit in small chunks once the marks clear.
         * A camera switch needs any remaining tiles in the current VBlank. */
        unsigned words = cockpit_restore_words;
        if (!cockpit && words > 32 * 8) words = 32 * 8;
        cockpit_restore_words -= words;
        copy(cockpit_tiles_backup + cockpit_restore_words, cockpit_tiles + cockpit_restore_words * 4, words);
    }
    if (frame == road_mark_frame && (!road_mark_count || tile == road_mark_tile)) return;
    unsigned parts = 0;
    if (frame < ROAD_MARK_FRAMES) {
        /* Use the other camera's tiles. Preserve the saved cockpit tread
         * verbatim so its partial pose uploads can resume after a switch. */
        if (cockpit) chase_in_vram = UINT32_MAX;
        else {
            if (!cockpit_backup_valid) {
                copy((const void *)cockpit_tiles, (uintptr_t)cockpit_tiles_backup, ROAD_MARK_TILES * 8);
                cockpit_backup_valid = 1;
            }
            cockpit_restore_words = ROAD_MARK_TILES * 8;
        }
        const uint32_t *frame_data = road_marks_assets + road_marks_assets[frame] / 4;
        parts = (uint16_t)frame_data[0];
        copy(frame_data + 1 + parts * 2, OBJ_TILES + tile * 32, (frame_data[0] >> 16) * 8);
        for (unsigned i = 0; i < parts; ++i) {
            uintptr_t obj = OBJ_ATTR + road_mark_slots[i] * 8;
            IO32(obj) = frame_data[1 + i * 2];
            IO16(obj + 4) = (uint16_t)(0x1400 | (tile + frame_data[2 + i * 2]));
        }
    }
    for (unsigned i = parts; i < road_mark_count; ++i) IO16(OBJ_ATTR + road_mark_slots[i] * 8) = 0x200;
    road_mark_frame = frame;
    road_mark_count = parts;
    road_mark_tile = tile;
}

static void present_spray(const indy_race_t *race, unsigned cockpit) {
    // 80:53EE tests the low bit of the BIOS seconds and the straight car pose.
    int blocked = cockpit || !race->speed_q8 || race->steering_pose || race->wall_hold ||
                  race->rival_hold || race->brake_hold || (native_traffic_clock & 1);
#ifdef INDY_ORDERED_MIXER
    blocked |= race->rail_recovery != 0;
#endif
    if (blocked) {
        hide_spray();
        return;
    }
    unsigned lateral = (uint8_t)(race->lateral_q4 / 16);
    int offset = lateral >= 0x80 && lateral <= 0xaf ? -(int)(~lateral & 0x2f) :
                 lateral >= 0x50 && lateral <= 0x7f ? (int)(lateral & 0x2f) : 0;
    uintptr_t left = OBJ_ATTR + SPRAY_OBJ * 8;
    uintptr_t right = left + 8;
    IO16(left) = IO16(right) = 0x4000 | 124;
    /* The mirrored 51-pixel source starts after 13 transparent OBJ pixels. */
    IO16(left + 2) = (uint16_t)(0xd000 | ((47 + offset) & 511));
    IO16(right + 2) = (uint16_t)(0xc000 | ((148 + offset) & 511));
    IO16(left + 4) = IO16(right + 4) = SPRAY_TILE;
}

void indy_finish_present(const indy_race_t *race, unsigned cockpit, unsigned phase, unsigned age,
                         unsigned ranked) {
    leave_wall_crash();
    unsigned cockpit_hold = ranked && cockpit ? INDY_FINISH_COCKPIT_ENTRY : 0;
    if (age >= cockpit_hold)
        for (unsigned part = 0; part < 4; ++part) IO16(OBJ_ATTR + part * 8) = 0x200;
    IO16(OBJ_ATTR + RIVAL_OBJ * 8) = 0x200;
    IO16(OBJ_ATTR + 34 * 8) = 0x200;
    IO16(OBJ_ATTR + 35 * 8) = 0x200;
    hide_spray();
    if (age < cockpit_hold || age >= cockpit_hold + 60) return;
    unsigned step = (age - cockpit_hold) / 6;
    unsigned depth = step < 5 ? 5 - step : 0;
    unsigned bend = indy_bend_at(course, race->distance);
    int lane = race->lateral_q4 / 16;
#ifdef INDY_STORED_CONTACTS
    /* 81:7302 preserves 0276. The qualifying pace car leaves it at A0,
     * selecting the ordinary car family in the full-size projection. */
    unsigned type = ranked ? 0 : 0xa0;
    const uint8_t *data = course + INDY_COLLISION_DATA - INDY_COURSE;
    indy_collision_view_t view = { .lateral = (uint8_t)lane, .curvature = bend, .phase = phase, .full_size = 1 };
    indy_collision_road(data, &view);
    uint32_t bounds = indy_rival_bounds(data, &view, depth, (uint8_t)lane, type, 0);
    unsigned shape = ranked ? 0x17 + depth : depth;
    unsigned sprite = shape | (unsigned)(uint8_t)lane << 8 |
                      (unsigned)view.lateral << 16 | bend << 24;
    present_stored_rival(0, bounds, rival_appearance(sprite, bounds));
#else
    (void)phase;
    present_rival(0, 400, lane, 0, bend, 0, depth);
#endif
}

static inline void arm_road_scroll(void) {
    IO32(0x04000010) = scan_scroll[0];
    IO32(0x040000b0) = (uintptr_t)&scan_scroll[1];
    IO32(0x040000b4) = 0x04000010;
    IO32(0x040000b8) = 0xa6400001u;
}

static void set_pause_priority(unsigned slot, unsigned priority) {
    uintptr_t tile = OBJ_ATTR + slot * 8 + 4;
    IO16(tile) = (uint16_t)((IO16(tile) & ~0x0400u) | priority);
}

void indy_race_pause_overlay(int visible) {
    /* Leave the frozen race below the pause text even where the car or rail
     * crosses it. Restore the priorities before publishing the resume frame. */
    unsigned priority = visible ? 0x0400 : 0;
    for (unsigned slot = 0; slot < 4; ++slot) set_pause_priority(slot, priority);
    set_pause_priority(RIVAL_OBJ, priority);
    set_pause_priority(34, priority);
    set_pause_priority(35, priority);
    set_pause_priority(SPRAY_OBJ, priority);
    set_pause_priority(SPRAY_OBJ + 1, priority);
    for (unsigned part = 0; part < wall_blocks; ++part) set_pause_priority(WALL_CRASH_OBJ + part, priority);
    for (unsigned part = 0; part < road_mark_count; ++part) {
        uintptr_t tile = OBJ_ATTR + road_mark_slots[part] * 8 + 4;
        IO16(tile) = (uint16_t)((IO16(tile) & ~0x0c00u) | (visible ? 0x0800 : 0x0400));
    }
    IO16(0x04000008) = (uint16_t)((IO16(0x04000008) & ~3u) | (visible ? 2 : 1));
    IO16(0x0400000c) = (uint16_t)((IO16(0x0400000c) & ~1u) | !!visible);
    IO16(0x0400000e) = (uint16_t)((IO16(0x0400000e) & ~1u) | !!visible);
}

void indy_race_pause(void) {
    arm_road_scroll();
}

static inline void fill_road_band(unsigned start, unsigned split, unsigned end, unsigned offset) {
    /* The first two rows stay within the band even at the maximum offset. */
    scan_scroll[start] = 4;
    scan_scroll[start + 1] = offset ? (511u << 16) | 4 : 4;
    uint32_t base = (((512 - offset) & 511) << 16) | 4;
    fill_words((uintptr_t)&scan_scroll[start + 2], split - start - 2, base);
    if (split < end)
        fill_words((uintptr_t)&scan_scroll[split], end - split, ((511 - offset) << 16) | 4);
}

__attribute__((target("arm"), section(".iwram.code")))
static void present_road(unsigned position, unsigned phase, unsigned animation) {
    /* 83:77E4 projects a transverse strip from the horizon as the road advances.
     * The last six pages approach the start line with their own Y and thickness. */
    static const uint8_t approach_y[] = {50, 60, 70, 90, 120, 140};
    static const uint8_t approach_height[] = {4, 6, 8, 10, 15, 20};
    unsigned page = (position >> 8) & 255;
    unsigned line = 50 + (page & 15) * 8 + ((position & 128) ? 3 : 0);
    unsigned height = 2;
    if (page >= 0xf0) {
        if (page < 0xfa) line = VISIBLE_LINES;
        else {
            line = approach_y[page - 0xfa];
            height = approach_height[page - 0xfa];
        }
    }
    if (line > 155) line = VISIBLE_LINES;
    unsigned line_key = (line << 8) | height;
    if (phase != road_phase) {
        IO16(0x04000008) = (road_maps[phase] << 8) | 1;
        road_phase = phase;
    }
    if (animation != road_scroll_phase || line_key != road_line) {
        unsigned old_line = road_line >> 8;
        unsigned old_height = road_line & 255;
        for (unsigned y = old_line; y < old_line + old_height && y < ROAD_TEXTURE_TOP; ++y)
            scan_scroll[y] = 512 - 20;
        road_line = line_key;
        road_scroll_phase = animation;
        unsigned motion = (animation >> 2) & 15;
        unsigned offset = (animation >> 6) % 3;
        enum { NEAR_ROAD = 112 };
        unsigned far_split = NEAR_ROAD - motion * 3;
        unsigned near_split = VISIBLE_LINES - motion * 3;
        fill_road_band(ROAD_TEXTURE_TOP, far_split, NEAR_ROAD, offset);
        fill_road_band(NEAR_ROAD, near_split, VISIBLE_LINES, offset);
        for (unsigned y = line; y < line + height && y < VISIBLE_LINES; ++y)
            scan_scroll[y] = ((VISIBLE_LINES - y) << 16) | (scan_scroll[y] & 511);
        scan_scroll[VISIBLE_LINES] = scan_scroll[VISIBLE_LINES - 1];
    }
    arm_road_scroll();
}

static void upload_cockpit(unsigned pose, unsigned tread, unsigned tile) {
    uintptr_t target = OBJ_TILES + tile * 32;
    const uint8_t *frame = pose ? cockpit_turn_tiles +
                                  (2 * (pose - 1) + tread) * cockpit_upload_bytes :
                                  (const uint8_t *)neutral_cockpit[tread];
    for (unsigned i = 0; i < cockpit_span_count; ++i) {
        unsigned span = cockpit_spans[i];
        unsigned count = span >> 8;
        copy(frame, target + (span & 255) * 32, count * 8);
        frame += count * 32;
    }
    cockpit_in_vram[tread] = (uint8_t)pose;
    if (!tread) cockpit_backup_valid = 0;
}

#ifdef INDY_ORDERED_MIXER
static void present_pit(unsigned remaining) {
    // Each of the original 23 countdown stages lasts about 48 display periods.
    unsigned elapsed = INDY_PIT_PERIODS - remaining;
    unsigned count = 23 - elapsed / 48;
    if (!count) count = 1;
    const uint32_t *picture = pit_assets + pit_assets[count - 1] / 4;
    if (pit_picture == picture) return;
    if (!pit_picture) {
        leave_wall_crash();
        leave_finish_art();
        hide_spray();
        indy_turn_hud(0);
        for (unsigned i = 0; i < 4; ++i) IO16(OBJ_ATTR + i * 8) = 0x200;
        IO16(OBJ_ATTR + RIVAL_OBJ * 8) = 0x200;
        IO16(OBJ_ATTR + 34 * 8) = IO16(OBJ_ATTR + 35 * 8) = 0x200;
        for (unsigned i = 0; i < road_mark_count; ++i)
            IO16(OBJ_ATTR + road_mark_slots[i] * 8) = 0x200;
        road_mark_frame = ROAD_MARK_FRAMES;
        road_mark_count = 0;
        IO16(0x0400000c) = (PIT_MAP << 8) | (2 << 2) | 3;
        IO16(0x04000018) = 512 - 20;
        IO16(0x0400001a) = 0;
        IO16(0x04000048) = 0x16;
    }
    copy(picture, (uintptr_t)map(PIT_MAP), PIT_MAP_WORDS);
    copy(picture + PIT_MAP_WORDS + 1, BG_TILES + 0x8000, picture[PIT_MAP_WORDS] * 8);
    pit_picture = picture;
}
#endif

void indy_race_present(const indy_race_t *race, unsigned cockpit, const indy_grid_t *grid,
                       unsigned phase, unsigned steps, unsigned rolling, unsigned finish_overlay
#ifdef INDY_SCHEDULED_MOTION
                       , unsigned road_distance
#endif
                       ) {
#ifdef INDY_ORDERED_MIXER
    if (race->rail_recovery && !finish_overlay) {
        present_pit(race->rail_recovery);
        return;
    }
#endif
    if (pit_picture) {
        clear_tiles((uintptr_t)map(PIT_MAP), PIT_MAP_WORDS);
        IO16(0x0400000c) = (1 << 14) | (LEFT_RAIL_MAP << 8) | (2 << 2);
        pit_picture = 0;
        rail_variant = UINT32_MAX;
    }
    int show_wall;
    unsigned crash_frame;
    int rival_stop = race->rival_impact == INDY_IMPACT_STOP;
#ifdef INDY_SCHEDULED_THROTTLE
    if (grid && race->wall_hold) {
        show_wall = race->wall_pose_ready;
        crash_frame = INDY_WALL_DRAW_COUNT - race->wall_hold;
        if (crash_frame >= WALL_CRASH_FRAMES) crash_frame = WALL_CRASH_FRAMES - 1;
    } else
#endif
    {
        unsigned age = race->wall_hold ? INDY_WALL_HOLD - race->wall_hold :
                       rival_stop ? INDY_RIVAL_STOP_HOLD - race->rival_hold : 0;
        crash_frame = crash_frame_at_age(age, rival_stop);
        show_wall = crash_frame < WALL_CRASH_FRAMES;
    }
    if ((race->wall_hold || rival_stop) && !show_wall) stage_wall_frame(rival_stop ? 1 : 0);
    if (show_wall || finish_overlay) cockpit = 0;
#ifndef INDY_STORED_CONTACTS
    int camera = indy_camera_q4(race) / 16;
#endif
    int bend = (int)indy_bend_at(course, race->distance);
    indy_turn_hud((unsigned)bend);
    present_rails(race->lateral_q4 / 16, (unsigned)bend);
#ifdef INDY_SCHEDULED_MOTION
    unsigned travel = road_distance;
#else
    unsigned travel = race->distance;
#endif
    /* Interpolate the downward motion between the cartridge map changes. */
    /* Latch discrete cartridge art at the measured six-period draw cadence.
     * Keep the ground texture's sub-frame travel independent of that latch. */
    int road_draw = steps >= road_draw_wait;
    if (road_draw) {
        road_draw_wait = road_draw_wait ? ROAD_DRAW_PERIODS - (steps - road_draw_wait) % ROAD_DRAW_PERIODS :
                         ROAD_DRAW_PERIODS;
        road_draw_position = race->distance;
        if (race->rain) present_spray(race, cockpit);
    } else {
        road_draw_wait -= steps;
        if (race->rain && (cockpit || show_wall)) hide_spray();
    }
    present_road(road_draw_position, phase, race->speed_q8 ? travel % 1280 : 0);
    present_road_marks(road_draw_position, cockpit);
    if (finish_overlay) {
        leave_wall_crash();
        hide_spray();
        for (unsigned part = 0; part < 4; ++part) IO16(OBJ_ATTR + part * 8) = 0x200;
        IO16(OBJ_ATTR + RIVAL_OBJ * 8) = 0x200;
        IO16(OBJ_ATTR + 34 * 8) = IO16(OBJ_ATTR + 35 * 8) = 0x200;
        present_finish_art(finish_overlay - 1);
        return;
    }
    leave_finish_art();
    if (grid) {
        for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
#ifdef INDY_STORED_CONTACTS
            int impact = grid->impact_bounds && grid->impact_slot == i;
            uint32_t bounds = impact ? grid->impact_bounds : grid->rival_bounds[i];
            unsigned sprite = impact ? grid->impact_sprite : grid->rival_sprite[i];
            present_stored_rival(i, show_wall ? 0 : bounds, rival_appearance(sprite, bounds));
#else
            const indy_visible_rival_t *rival = &grid->visible[i];
            present_rival(i, rival->gap, rival->lane, camera, bend, cockpit, rival->depth_band);
#endif
        }
    } else {
        if (rolling || race->wall_hold) {
            IO16(OBJ_ATTR + RIVAL_OBJ * 8) = 0x200;
        } else if (road_draw) {
#ifdef INDY_STORED_CONTACTS
            present_trial_rival(race, (unsigned)bend, phase);
#else
            int gap = race->contact_cooldown == INDY_TRIAL_CONTACT_COOLDOWN ? 1 : indy_rival_gap(race);
            present_rival(0, gap, INDY_RIVAL_LANE, camera, bend, cockpit, -1);
#endif
        }
        IO16(OBJ_ATTR + 34 * 8) = 0x200;
        IO16(OBJ_ATTR + 35 * 8) = 0x200;
    }

    if (show_wall) {
        hide_spray();
        present_wall_crash(crash_frame);
        return;
    }
    leave_wall_crash();
    if (cockpit) {
#ifdef INDY_SCHEDULED_MOTION
        unsigned tread = (road_distance >> 7) & 1;
#else
        unsigned tread = (race->distance >> 7) & 1;
#endif
        int steering = race->steering_pose;
        unsigned pose = (unsigned)(steering < 0 ? 4 - steering : steering);
        unsigned tile = COCKPIT_TILE + tread * INDY_COCKPIT_FRAME_TILES;
        if (cockpit_in_vram[tread] != pose) upload_cockpit(pose, tread, tile);
        for (unsigned part = 0; part < 4; ++part) {
            uintptr_t obj = OBJ_ATTR + part * 8;
            IO16(obj) = part == 3 ? 0x8000 | 108 : 108;
            IO16(obj + 2) = (uint16_t)(0xc000 | (20 + part * 64));
            IO16(obj + 4) = (uint16_t)(tile + part * 64);
        }
        return;
    }
    int steering = race->steering_pose;
    unsigned pose = (unsigned)(steering < 0 ? -steering : steering);
    static const uint8_t origin[] = {48, 48, 48, 48, 42};
    static const uint8_t width[] = {104, 102, 102, 102, 115};
    load_chase_pose(pose);
    int flip = steering < 0;
    int left = 20 + origin[pose] + indy_chase_shift((uint8_t)(race->lateral_q4 / 16));
    if (flip) left -= 128 - width[pose];
    unsigned y = 85 - phase;
    for (unsigned part = 0; part < 4; ++part) {
        unsigned bottom = part >> 1, right = (part & 1) ^ flip;
        uintptr_t obj = OBJ_ATTR + part * 8;
        IO16(obj) = (uint16_t)((bottom ? 0x4000 : 0) | (y + bottom * 64));
        IO16(obj + 2) = (uint16_t)(0xc000 | (flip ? 0x1000 : 0) | ((left + right * 64) & 511));
        IO16(obj + 4) = (uint16_t)(bottom ? 128 + 32 * (part & 1) : 64 * (part & 1));
    }
}
