#include "video.h"
#include "sonic.h"

/* BG0 holds the bezel (and later the HUD), BG1 the front terrain, BG2 the
 * back terrain and BG3 menu pictures or the far scenery. WIN0 limits BG1-3 and OBJ to the LCD.
 * Sprite priorities follow the drawing order of 25:6000: 3 under the far
 * scenery and terrain, 2 between the terrain layers, 1 over the foreground. */
enum { VRAM = 0x06000000, OBJ_VRAM = 0x06010000, OAM = 0x07000000 };
enum { SB_BEZEL = 24, SB_FRONT = 25, SB_BACK = 26, SB_SCREEN = 27 };
enum { OBJ_TILES = 1024, SPRITES = 967 };

struct Level {
    uint16_t width, height, columns, rows, blocks, tiles;
    uint32_t parts[5];
};

/* Terrain tiles stream through 1023 VRAM slots. A slot counts the map cells
 * that show it and returns to the free stack when none do. Uploads wait for
 * VBlank, together with the maps that use them. */
enum { LAYERS = 3, WINDOW_W = 28, WINDOW_H = 23, SLOTS = 1024, MAX_TILES = 16384 };
static const struct Level *level;
static const uint16_t *level_map[LAYERS], *level_blocks;
static const uint8_t *level_tiles;
static uint16_t shadow[LAYERS][1024] EWRAM, shadow_id[LAYERS][1024] EWRAM;
static uint16_t slot_of[MAX_TILES] EWRAM, tile_of[SLOTS] EWRAM, refs[SLOTS] EWRAM;
static uint16_t free_stack[SLOTS] EWRAM, uploads[SLOTS] EWRAM;
static uint8_t in_free[SLOTS] EWRAM;
static unsigned free_count, upload_count, upload_all;
static int window_x, window_y, window_valid;
static uint16_t objects[128][4] IWRAM;
static uint16_t slot[SPRITES] IWRAM;
static unsigned next_tile, object_count, maps_dirty, display;
static int camera_x, camera_y;

static void copy16(const void *source, uintptr_t destination, unsigned halfwords)
{
    REG32(0x040000d4) = (uintptr_t)source;
    REG32(0x040000d8) = destination;
    REG32(0x040000dc) = 0x80000000u | halfwords;
}

static void fill16(uint16_t value, uintptr_t destination, unsigned halfwords)
{
    static volatile uint16_t source;
    source = value;
    REG32(0x040000d4) = (uintptr_t)&source;
    REG32(0x040000d8) = destination;
    REG32(0x040000dc) = 0x81000000u | halfwords;
}

static const uint8_t *sprite_data(unsigned id)
{
    const uint8_t *base = section(SECTION_SPRITES);
    return base + ((const uint32_t *)base)[1 + id];
}

unsigned video_sprite_width(unsigned id) { return id < SPRITES ? sprite_data(id)[0] : 0; }
unsigned video_sprite_height(unsigned id) { return id < SPRITES ? sprite_data(id)[1] : 0; }

static void reset_sprites(void)
{
    for (unsigned i = 0; i < SPRITES; ++i) slot[i] = 0xffff;
    next_tile = 0;
}

void video_init(void)
{
    REG16(0x04000000) = 0x80;
    const uint8_t *video = section(SECTION_VIDEO);
    const uint8_t *bezel = video + 32;
    copy16(video, 0x05000000, 16);
    copy16(video, 0x05000200, 16);
    /* Shade p of a sprite pixel shows (DMPL >> 2p) & 3; index 1 + shade.
     * Transparency follows the source pixel (Tigerbyte gcbus_dma). */
    static const uint8_t remap[2][4] = {{1, 1, 2, 3}, {1, 1, 1, 2}};
    volatile uint16_t *obj = (volatile uint16_t *)0x05000200;
    for (unsigned b = 0; b < 2; ++b)
        for (unsigned i = 0; i < 4; ++i) obj[16 * (b + 1) + 1 + i] = ((const uint16_t *)video)[1 + remap[b][i]];
    /* Terrain pixel zero is transparent; the LCD shows its lightest shade there. */
    REG16(0x05000000) = ((const uint16_t *)video)[1];
    fill16(0, VRAM + SB_BEZEL * 0x800, 4 * 1024);
    volatile uint16_t *map = (volatile uint16_t *)(VRAM + SB_BEZEL * 0x800);
    for (unsigned y = 0; y < 20; ++y)
        for (unsigned side = 0; side < 2; ++side) {
            unsigned column = side * 27, index = 1 + y * 6 + side * 3;
            copy16(bezel + (30 * y + column) * 32, VRAM + 0x8000 + index * 32, 48);
            for (unsigned i = 0; i < 3; ++i) map[32 * y + column + i] = index + i;
        }
    fill16(0, VRAM + 0x8000, 16);
    REG16(0x04000008) = (SB_BEZEL << 8) | (2 << 2) | 0;
    REG16(0x0400000a) = (SB_FRONT << 8) | 1;
    REG16(0x0400000c) = (SB_BACK << 8) | 2;
    /* The far scenery shares priority 2 with the back terrain and stays
     * under it; objects of 25:638A (OBJ priority 3) go under both. */
    REG16(0x0400000e) = (SB_SCREEN << 8) | 2;
    REG16(0x04000010) = REG16(0x04000012) = 0;
    REG16(0x04000040) = (20 << 8) | 220;
    REG16(0x04000044) = 160;
    REG16(0x04000048) = 0x1f;
    REG16(0x0400004a) = 0x01;
    for (unsigned i = 0; i < 128; ++i) objects[i][0] = 0x200, objects[i][1] = objects[i][2] = 0;
    copy16(objects, OAM, 512);
    reset_sprites();
    display = 0x2000 | 0x1000 | 0x0100 | 0x40;
}

void video_screen(unsigned id)
{
    const uint8_t *base = section(SECTION_SCREENS);
    const uint8_t *screen = base + ((const uint32_t *)base)[1 + id];
    unsigned count = *(const uint32_t *)screen;
    const uint16_t *map = (const uint16_t *)(screen + 4);
    REG16(0x04000000) = 0x80;
    copy16(map + 500, VRAM, count * 16);
    for (unsigned y = 0; y < 20; ++y) copy16(map + 25 * y, VRAM + SB_SCREEN * 0x800 + 64 * y, 25);
    REG16(0x0400001c) = (uint16_t)-20;
    REG16(0x0400001e) = 0;
    level = 0;
    display = (display & ~0x0e00) | 0x0800;
}

static unsigned terrain(unsigned layer, int tx, int ty)
{
    if (tx < 0 || ty < 0 || tx >= 2 * level->columns || ty >= 2 * level->rows) return 0;
    unsigned block = level_map[layer][(ty >> 1) * level->columns + (tx >> 1)];
    return level_blocks[4 * block + ((ty & 1) << 1) + (tx & 1)];
}

static void release(unsigned s)
{
    if (s && --refs[s] == 0 && !in_free[s]) { in_free[s] = 1; free_stack[free_count++] = s; }
}

static unsigned acquire(unsigned id)
{
    if (!id) return 0;
    unsigned s = slot_of[id];
    if (s) { refs[s]++; return s; }
    while (free_count) {
        s = free_stack[--free_count];
        in_free[s] = 0;
        if (!refs[s]) break;
        s = 0;
    }
    if (!s) return 0;
    if (tile_of[s]) slot_of[tile_of[s]] = 0;
    tile_of[s] = id; slot_of[id] = s; refs[s] = 1;
    if (upload_count < SLOTS) uploads[upload_count++] = s;
    else upload_all = 1;
    return s;
}

static void cell(int tx, int ty, int fill)
{
    unsigned index = (ty & 31) * 32 + (tx & 31);
    for (unsigned layer = 0; layer < LAYERS; ++layer) {
        unsigned entry = fill ? terrain(layer, tx, ty) : 0;
        if (entry == shadow_id[layer][index]) continue;
        release(shadow[layer][index] & 0x3ff);
        shadow_id[layer][index] = entry;
        shadow[layer][index] = acquire(entry & 0x3fff) | (entry >> 14) << 10;
    }
    maps_dirty = 1;
}

static void column(int tx, int fill)
{
    for (int ty = window_y; ty < window_y + WINDOW_H; ++ty) cell(tx, ty, fill);
}

static void row(int ty, int fill)
{
    for (int tx = window_x; tx < window_x + WINDOW_W; ++tx) cell(tx, ty, fill);
}

static void reset_cache(void)
{
    for (unsigned i = 0; i < MAX_TILES; ++i) slot_of[i] = 0;
    free_count = 0;
    for (unsigned s = SLOTS - 1; s; --s) {
        tile_of[s] = refs[s] = 0; in_free[s] = 1; free_stack[free_count++] = s;
    }
    for (unsigned l = 0; l < LAYERS; ++l)
        for (unsigned i = 0; i < 1024; ++i) shadow[l][i] = shadow_id[l][i] = 0;
    upload_count = upload_all = 0;
    window_valid = 0;
    maps_dirty = 1;
}

static void refresh_maps(void)
{
    int x = (camera_x >> 3) - 1, y = (camera_y >> 3) - 1;
    int dx = x - window_x, dy = y - window_y;
    if (!window_valid || dx > 8 || dx < -8 || dy > 8 || dy < -8) {
        if (window_valid) reset_cache();
        window_x = x; window_y = y; window_valid = 1;
        for (int ty = y; ty < y + WINDOW_H; ++ty)
            for (int tx = x; tx < x + WINDOW_W; ++tx) cell(tx, ty, 1);
        return;
    }
    while (window_x < x) { column(window_x, 0); column(window_x + WINDOW_W, 1); window_x++; }
    while (window_x > x) { column(window_x + WINDOW_W - 1, 0); column(window_x - 1, 1); window_x--; }
    while (window_y < y) { row(window_y, 0); row(window_y + WINDOW_H, 1); window_y++; }
    while (window_y > y) { row(window_y + WINDOW_H - 1, 0); row(window_y - 1, 1); window_y--; }
}

void video_level(unsigned id)
{
    const uint8_t *base = section(SECTION_LEVELS);
    const uint8_t *data = base + ((const uint32_t *)base)[1 + id];
    level = (const struct Level *)data;
    for (unsigned l = 0; l < LAYERS; ++l) level_map[l] = (const uint16_t *)(data + level->parts[l]);
    level_blocks = (const uint16_t *)(data + level->parts[3]);
    level_tiles = data + level->parts[4];
    REG16(0x04000000) = 0x80;
    fill16(0, VRAM, 16);
    reset_cache();
    reset_sprites();
    display = (display & ~0x0e00) | 0x0e00;
}

void video_camera(int x, int y)
{
    camera_x = x; camera_y = y;
    if (level) refresh_maps();
}

static const uint8_t piece_size[12][2] = {
    {8, 8}, {16, 16}, {32, 32}, {64, 64}, {16, 8}, {32, 8}, {32, 16}, {64, 32},
    {8, 16}, {8, 32}, {16, 32}, {32, 64}
};

void video_sprite(unsigned id, int x, int y, unsigned flags, unsigned priority)
{
    if (id >= SPRITES) return;
    const uint8_t *sprite = sprite_data(id);
    unsigned w = sprite[0], h = sprite[1], pieces = sprite[2];
    const uint8_t *piece = sprite + 4, *tiles = piece + 4 * pieces;
    if (slot[id] == 0xffff) {
        unsigned total = 0;
        for (unsigned i = 0; i < pieces; ++i) total += piece[4 * i + 3];
        if (next_tile + total > OBJ_TILES) reset_sprites();
        slot[id] = next_tile;
        copy16(tiles, OBJ_VRAM + next_tile * 32, total * 16);
        next_tile += total;
    }
    unsigned tile = slot[id];
    for (unsigned i = 0; i < pieces; ++i, piece += 4) {
        unsigned code = piece[2];
        int pw = piece_size[code][0], ph = piece_size[code][1];
        int px = x + ((flags & SPRITE_HFLIP) ? (int)w - piece[0] - pw : piece[0]);
        int py = y + ((flags & SPRITE_VFLIP) ? (int)h - piece[1] - ph : piece[1]);
        if (object_count < 128 && px + pw > 0 && px < 200 && py + ph > 0 && py < 160) {
            uint16_t *o = objects[object_count++];
            o[0] = (py & 0xff) | (code >> 2) << 14;
            o[1] = ((px + 20) & 0x1ff) | (flags & 3) << 12 | (code & 3) << 14;
            o[2] = tile | priority << 10 | (flags >> 4 & 15) << 12;
        }
        tile += piece[3];
    }
}

void video_present(void)
{
    while (REG16(0x04000006) >= 160) {}
    while (REG16(0x04000006) < 160) {}
    for (unsigned i = object_count; i < 128; ++i) objects[i][0] = 0x200;
    copy16(objects, OAM, 512);
    object_count = 0;
    if (level) {
        if (upload_all) {
            for (unsigned s = 1; s < SLOTS; ++s)
                if (tile_of[s]) copy16(level_tiles + 32 * tile_of[s], VRAM + 32 * s, 16);
        } else
            for (unsigned i = 0; i < upload_count; ++i)
                copy16(level_tiles + 32 * tile_of[uploads[i]], VRAM + 32 * uploads[i], 16);
        upload_count = upload_all = 0;
        if (maps_dirty) {
            copy16(shadow[1], VRAM + SB_FRONT * 0x800, 1024);
            copy16(shadow[0], VRAM + SB_BACK * 0x800, 1024);
            copy16(shadow[2], VRAM + SB_SCREEN * 0x800, 1024);
            maps_dirty = 0;
        }
        REG16(0x04000014) = REG16(0x04000018) = REG16(0x0400001c) = (uint16_t)(camera_x - 20);
        REG16(0x04000016) = REG16(0x0400001a) = REG16(0x0400001e) = (uint16_t)camera_y;
    }
    REG16(0x04000000) = display;
}
