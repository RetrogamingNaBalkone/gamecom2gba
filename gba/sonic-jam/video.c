#include "../palette.h"
#include "video.h"
#include "sonic.h"
#include "player.h"

/* BG0 holds the bezel (and later the HUD), BG1 the front terrain, BG2 the
 * back terrain and BG3 menu pictures or the far scenery. WIN0 limits BG1-3 and OBJ to the LCD.
 * Sprite priorities follow the drawing order of 25:6000: 3 under the far
 * scenery and terrain, 2 between the terrain layers, 1 over the foreground. */
enum { VRAM = 0x06000000, OBJ_VRAM = 0x06010000, OAM = 0x07000000 };
enum { SB_BEZEL = 24, SB_FRONT = 25, SB_BACK = 26, SB_SCREEN = 27 };
enum { OBJ_TILES = 960, SPRITES = 1003, CACHE_SLOTS = SPRITES + 8, FONT_BASE = 960 };

struct Level {
    uint16_t width, height, columns, rows, blocks, tiles;
    uint32_t parts[6];
};
struct FarAnimation {
    uint16_t left, top, columns, rows;
    const uint32_t *phases;
};

/* Terrain tiles stream through 1023 VRAM slots. A slot counts the map cells
 * that show it and returns to the free stack when none do. Uploads wait for
 * VBlank, together with the maps that use them. */
enum { LAYERS = 3, WINDOW_W = 26, WINDOW_H = 21, SLOTS = 1024, MAX_TILES = 16384 };
static const struct Level *level;
static struct Level level_header IWRAM;
static const struct FarAnimation *far_animation;
static struct FarAnimation animation_header IWRAM;
static const uint8_t *level_data;
static const uint16_t *far_phase_map;
static const uint16_t *level_map[LAYERS], *level_blocks;
static unsigned terrain_layers IWRAM;
static const uint8_t *level_tiles;
static uint16_t shadow[LAYERS][1024] EWRAM, shadow_id[LAYERS][1024] EWRAM;
static uint32_t dirty_map[LAYERS][32] IWRAM;
static uint16_t slot_of[MAX_TILES] EWRAM, tile_of[SLOTS] EWRAM;
static uint16_t refs[SLOTS] IWRAM;
static uint16_t free_stack[SLOTS] EWRAM, uploads[SLOTS] EWRAM;
static uint8_t in_free[SLOTS] EWRAM;
static unsigned free_count, upload_count, upload_all;
struct MapWindow { int x, y, valid; };
static struct MapWindow windows[LAYERS];
static unsigned far_scroll;
static uint16_t objects[128][4] IWRAM;
static uint16_t slot[CACHE_SLOTS] IWRAM;
static uint16_t sprite_tiles[CACHE_SLOTS] IWRAM, tile_owner[OBJ_TILES] IWRAM;
static unsigned sprite_used IWRAM;
static uint16_t sprite_frame[CACHE_SLOTS] EWRAM;
static struct { uint16_t source, x, y, pieces; } clipped[8] EWRAM;
static uint16_t sprite_uploads[CACHE_SLOTS] EWRAM;
static uint8_t sprite_dirty[CACHE_SLOTS] EWRAM;
static unsigned sprite_upload_count, sprite_upload_all;
static unsigned object_count, maps_dirty, display, sprite_epoch;
static unsigned map_upload_all;
volatile struct {
    char magic[16];
    uint32_t allocation_failures, oam_drops, max_frame_tiles, max_objects;
    uint32_t dropped_by_sprite[SPRITES];
    uint32_t max_work_cycles, max_vblank_cycles, compactions, last_work_cycles, terrain_failures;
    uint32_t max_camera_cycles, last_camera_cycles;
    uint32_t work_update, work_camera, work_active, work_commit;
    uint32_t stack_floor;
    int32_t work_view_dx, work_view_dy;
    uint32_t phase_release_cycles, map_refresh_cycles, phase_acquire_cycles;
    uint32_t work_phase_release, work_map_refresh, work_phase_acquire;
    uint32_t work_obj_upload, work_tile_upload, work_map_upload;
    uint32_t allocation_by_sprite[SPRITES];
    uint32_t work_parts[4];
    char commit_magic[16];
    int32_t committed_camera_x, committed_camera_y;
    uint32_t committed_far_phase, committed_update;
} sonic_video_debug EWRAM;
static uint16_t phase_pending[WINDOW_W * WINDOW_H] EWRAM;
static unsigned frame_tiles;
static unsigned last_commit;
static unsigned profile_gameplay;
static int profile_dx, profile_dy;
void video_profile_gameplay(unsigned enabled) { profile_gameplay = enabled; }

SONIC_HOT __attribute__((noinline)) static unsigned video_cycles(void)
{
    unsigned high = REG16(0x0400010c), low = REG16(0x04000108);
    if (REG16(0x0400010c) != high) { high = REG16(0x0400010c); low = REG16(0x04000108); }
    return high << 16 | low;
}
static int camera_x, camera_y;
static unsigned lcd_palette;
static unsigned far_phase;
static unsigned panel_requested, panel_shown;
static const uint8_t *sprite_directory;
static uint16_t tile_remap[OBJ_TILES] EWRAM;
static const uint8_t piece_size_source[12][2] __attribute__((aligned(4))) = {
    {8, 8}, {16, 16}, {32, 32}, {64, 64}, {16, 8}, {32, 8}, {32, 16}, {64, 32},
    {8, 16}, {8, 32}, {16, 32}, {32, 64}
};
static uint8_t piece_size[12][2] IWRAM;
static const uint32_t *font_source;
static uint32_t lives_tiles[6 * 8] EWRAM;
static unsigned lives_requested, lives_shown, lives_dirty, lives_pair;
static unsigned hud_requested, hud_shown, hud_loaded;

/* Evaluate each argument once and emit the DMA setup in the caller's
 * instruction mode; ARM hot loops must not call a tiny Thumb ROM helper. */
#define copy16(source, destination, halfwords) do { \
    const void *sonic_source_ = (source); uintptr_t sonic_dest_ = (destination); unsigned sonic_count_ = (halfwords); \
    REG32(0x040000d4) = (uintptr_t)sonic_source_; REG32(0x040000d8) = sonic_dest_; \
    REG32(0x040000dc) = 0x80000000u | sonic_count_; \
} while (0)

static void fill16(uint16_t value, uintptr_t destination, unsigned halfwords)
{
    static volatile uint16_t source;
    source = value;
    REG32(0x040000d4) = (uintptr_t)&source;
    REG32(0x040000d8) = destination;
    REG32(0x040000dc) = 0x81000000u | halfwords;
}

SONIC_HOT __attribute__((noinline)) static const uint8_t *sprite_data(unsigned id)
{
    if (id >= SPRITES) id = clipped[id - SPRITES].source;
    const uint8_t *base = sprite_directory;
    return base + ((const uint32_t *)base)[1 + id];
}

unsigned video_sprite_width(unsigned id) { return id < SPRITES ? sprite_data(id)[0] : 0; }
unsigned video_sprite_height(unsigned id) { return id < SPRITES ? sprite_data(id)[1] : 0; }

static void reset_sprites(void)
{
    for (unsigned i = 0; i < CACHE_SLOTS; ++i) { slot[i] = 0xffff; sprite_frame[i] = 0; sprite_dirty[i] = 0; }
    sprite_upload_count = sprite_upload_all = 0;
    for (unsigned i = 0; i < OBJ_TILES; ++i) tile_owner[i] = 0;
    sprite_epoch = 1;
    frame_tiles = 0;
    sprite_used = 0;
}

unsigned video_keys(unsigned raw)
{
    return palette_keys(raw, PICK_NORMAL);
}

void video_init(void)
{
    extern const uint8_t __audio_iwram_end[];
    sonic_video_debug.stack_floor = (uintptr_t)__audio_iwram_end;
    sprite_directory = section(SECTION_SPRITES);
    copy16(piece_size_source, (uintptr_t)piece_size, sizeof piece_size / 2);
    static const char magic[16] = "SONIC-VIDEO-V1";
    for (unsigned i = 0; i < 16; ++i) sonic_video_debug.magic[i] = magic[i];
    static const char commit_magic[16] = "SONIC-COMMIT-V1";
    for (unsigned i = 0; i < 16; ++i) sonic_video_debug.commit_magic[i] = commit_magic[i];
    lcd_palette = 0xe4;
    REG16(0x04000000) = 0x80;
    const uint8_t *video = section(SECTION_VIDEO);
    const uint8_t *bezel = video + 32;
    copy16(video, 0x05000000, 16);
    copy16(video, 0x05000200, 16);
    palette_start();
    palette_copy();
    /* Shade p of a sprite pixel shows (DMPL >> 2p) & 3; index 1 + shade.
     * Transparency follows the source pixel (Tigerbyte gcbus_dma). */
    static const uint8_t remap[2][4] = {{1, 1, 2, 3}, {1, 1, 1, 2}};
    volatile uint16_t *obj = (volatile uint16_t *)0x05000200;
    for (unsigned b = 0; b < 2; ++b)
        for (unsigned i = 0; i < 4; ++i) obj[16 * (b + 1) + 1 + i] = picker.color[1 + remap[b][i]];
    /* Terrain pixel zero is transparent; the LCD shows its lightest shade there. */
    REG16(0x05000000) = picker.color[1];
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
    /* Menu animation replaces its small tile picture during VBlank.
     * Restore display before the next visible line instead of leaving
     * forced blank enabled until the following video_present(). */
    unsigned restore = REG16(0x04000006) >= 160 && !(REG16(0x04000000) & 0x80);
    lives_requested = 0;
    hud_requested = 0;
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
    if (restore && REG16(0x04000006) >= 160) REG16(0x04000000) = display;
}

void video_stage_clear(void)
{
    if (level) video_screen(33);
}

SONIC_HOT __attribute__((noinline)) static void release(unsigned s)
{
    if (s && --refs[s] == 0 && !in_free[s]) { in_free[s] = 1; free_stack[free_count++] = s; }
}

/* Callers have already rejected tile zero and checked slot_of[id]. */
SONIC_HOT __attribute__((noinline)) static unsigned acquire_missing(unsigned id)
{
    unsigned s = 0;
    while (free_count) {
        s = free_stack[--free_count];
        in_free[s] = 0;
        if (!refs[s]) break;
        s = 0;
    }
    if (!s) { sonic_video_debug.terrain_failures++; return 0; }
    if (tile_of[s]) slot_of[tile_of[s]] = 0;
    tile_of[s] = id; slot_of[id] = s; refs[s] = 1;
    if (upload_count < SLOTS) uploads[upload_count++] = s;
    else upload_all = 1;
    return s;
}

SONIC_HOT __attribute__((always_inline)) static inline void put_entry_fast(unsigned layer, unsigned index, unsigned entry)
{
    if (entry == shadow_id[layer][index]) return;
    unsigned old = shadow[layer][index] & 0x3ff;
    if (old) release(old);
    shadow_id[layer][index] = (uint16_t)entry;
    unsigned tile = entry & 0x3fff;
    unsigned slot_id = 0;
    if (tile) {
        slot_id = slot_of[tile];
        if (slot_id) refs[slot_id]++;
        else slot_id = acquire_missing(tile);
    }
    shadow[layer][index] = slot_id | (entry >> 14) << 10;
    dirty_map[layer][index >> 5] |= 1u << (index & 31);
    maps_dirty = 1;
}

/* Incoming columns occupy cleared cells of the 32-column ring map. The
 * 26-column window never aliases itself; retirement precedes every fill. */
SONIC_HOT __attribute__((always_inline)) static inline void put_empty_entry(unsigned layer, unsigned index, unsigned entry)
{
    if (!entry) return;
    shadow_id[layer][index] = (uint16_t)entry;
    unsigned tile = entry & 0x3fff, slot_id = 0;
    if (tile) {
        slot_id = slot_of[tile];
        if (slot_id) refs[slot_id]++;
        else slot_id = acquire_missing(tile);
    }
    shadow[layer][index] = (uint16_t)(slot_id | (entry >> 14) << 10);
    dirty_map[layer][index >> 5] |= 1u << (index & 31);
    maps_dirty = 1;
}

SONIC_HOT __attribute__((noinline)) static void column(unsigned layer, int tx, int top)
{
    unsigned index_x = tx & 31;
        for (int ty = top; ty < top + WINDOW_H;) {
            int valid = tx >= 0 && ty >= 0 && tx < 2 * level->columns && ty < 2 * level->rows;
            const uint16_t *entries = 0;
            if (valid) {
                unsigned bx = tx >> 1, by = ty >> 1;
                unsigned block = level_map[layer][by * level->columns + bx];
                if (layer == 2 && far_animation && !far_scroll && bx - far_animation->left < far_animation->columns &&
                    by - far_animation->top < far_animation->rows)
                    block = far_phase_map[(by - far_animation->top) * far_animation->columns + bx - far_animation->left];
                entries = level_blocks + 4 * block + (tx & 1);
            }
            int end = (ty | 1) + 1;
            if (end > top + WINDOW_H) end = top + WINDOW_H;
            for (; ty < end; ++ty)
                put_empty_entry(layer, (ty & 31) * 32 + index_x, entries ? entries[2 * (ty & 1)] : 0);
        }
}

SONIC_HOT __attribute__((noinline)) static void row(unsigned layer, int ty, int left)
{
    unsigned index_y = (ty & 31) * 32;
        for (int tx = left; tx < left + WINDOW_W;) {
            int valid = tx >= 0 && ty >= 0 && tx < 2 * level->columns && ty < 2 * level->rows;
            const uint16_t *entries = 0;
            if (valid) {
                unsigned bx = tx >> 1, by = ty >> 1;
                unsigned block = level_map[layer][by * level->columns + bx];
                if (layer == 2 && far_animation && !far_scroll && bx - far_animation->left < far_animation->columns &&
                    by - far_animation->top < far_animation->rows)
                    block = far_phase_map[(by - far_animation->top) * far_animation->columns + bx - far_animation->left];
                entries = level_blocks + 4 * block + 2 * (ty & 1);
            }
            int end = (tx | 1) + 1;
            if (end > left + WINDOW_W) end = left + WINDOW_W;
            for (; tx < end; ++tx)
                put_entry_fast(layer, index_y + (tx & 31), entries ? entries[tx & 1] : 0);
        }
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
    for (unsigned l = 0; l < LAYERS; ++l)
        for (unsigned y = 0; y < 32; ++y) dirty_map[l][y] = 0xffffffffu;
    upload_count = upload_all = 0;
    for (unsigned l = 0; l < LAYERS; ++l) windows[l].valid = 0;
    maps_dirty = 1;
    map_upload_all = 1;
}

/* Retire a camera strip in row order. No terrain lookup is needed, and a
 * row's dirty bits can be merged once instead of once per cleared cell. */
SONIC_HOT __attribute__((noinline)) static void clear_rectangle(unsigned layer, int x0, int y0, int x1, int y1)
{
    if (x0 >= x1 || y0 >= y1) return;
        for (int y = y0; y < y1; ++y) {
            unsigned row_index = (y & 31) * 32, mask = 0;
            for (int x = x0; x < x1; ++x) {
                unsigned index = row_index + (x & 31);
                if (!shadow_id[layer][index]) continue;
                unsigned s = shadow[layer][index] & 0x3ff;
                if (s) {
                    unsigned remaining = refs[s] - 1u;
                    refs[s] = (uint16_t)remaining;
                    if (!remaining && !in_free[s]) {
                        in_free[s] = 1;
                        free_stack[free_count++] = (uint16_t)s;
                    }
                }
                shadow[layer][index] = shadow_id[layer][index] = 0;
                mask |= 1u << (x & 31);
            }
            dirty_map[layer][y & 31] |= mask;
        }
    maps_dirty = 1;
}

static void refresh_maps(void)
{
    int x = camera_x >> 3, y = camera_y >> 3;
    unsigned stationary = 1;
    for (unsigned layer = 0; layer < terrain_layers; ++layer) {
        int layer_y = layer == 2 && far_scroll ? (camera_y - 4 * (int)far_phase) >> 3 : y;
        if (!windows[layer].valid || windows[layer].x != x || windows[layer].y != layer_y) {
            stationary = 0;
            break;
        }
    }
    /* Phase-map replacement/reacquisition is performed by video_camera,
     * independently of this map-window movement. GPU scroll still changes
     * every phase, even when its shifted tile window remains stationary. */
    if (stationary) return;
    struct Plan { int x, y, x0, y0, x1, y1, full; } plans[LAYERS];
    /* Each layer has its own world coordinates. A completely animated far
     * layer uses the phase-zero map at cameraY-phase; mixed scenery keeps
     * the precomposed phase maps. Retire all layers before acquiring tiles
     * so the old and new views never need separate cache capacity. */
    for (unsigned layer = 0; layer < terrain_layers; ++layer) {
        struct MapWindow *old = windows + layer;
        struct Plan *p = plans + layer;
        p->x = camera_x >> 3;
        p->y = (camera_y - (layer == 2 && far_scroll ? 4 * (int)far_phase : 0)) >> 3;
        p->x0 = p->x > old->x ? p->x : old->x;
        p->y0 = p->y > old->y ? p->y : old->y;
        p->x1 = p->x + WINDOW_W < old->x + WINDOW_W ? p->x + WINDOW_W : old->x + WINDOW_W;
        p->y1 = p->y + WINDOW_H < old->y + WINDOW_H ? p->y + WINDOW_H : old->y + WINDOW_H;
        p->full = !old->valid || p->x0 >= p->x1 || p->y0 >= p->y1;
        if (!old->valid) continue;
        if (p->full) {
            clear_rectangle(layer, old->x, old->y, old->x + WINDOW_W, old->y + WINDOW_H);
            continue;
        }
        if (old->y < p->y0) clear_rectangle(layer, old->x, old->y, old->x + WINDOW_W, p->y0);
        if (p->y1 < old->y + WINDOW_H) clear_rectangle(layer, old->x, p->y1, old->x + WINDOW_W, old->y + WINDOW_H);
        if (old->x < p->x0) clear_rectangle(layer, old->x, p->y0, p->x0, p->y1);
        if (p->x1 < old->x + WINDOW_W) clear_rectangle(layer, p->x1, p->y0, old->x + WINDOW_W, p->y1);
    }
    for (unsigned layer = 0; layer < terrain_layers; ++layer) {
        struct Plan *p = plans + layer;
        windows[layer].x = p->x; windows[layer].y = p->y; windows[layer].valid = 1;
        if (p->full) {
            for (int tx = p->x; tx < p->x + WINDOW_W; ++tx) column(layer, tx, p->y);
            continue;
        }
        for (int tx = p->x; tx < p->x0; ++tx) column(layer, tx, p->y);
        for (int tx = p->x1; tx < p->x + WINDOW_W; ++tx) column(layer, tx, p->y);
        for (int ty = p->y; ty < p->y0; ++ty) row(layer, ty, p->x);
        for (int ty = p->y1; ty < p->y + WINDOW_H; ++ty) row(layer, ty, p->x);
    }
}

void video_level(unsigned id)
{
    const uint8_t *base = section(SECTION_LEVELS);
    const uint8_t *data = base + ((const uint32_t *)base)[1 + id];
    level_data = data;
    for (unsigned i = 0; i < sizeof level_header / 4; ++i)
        ((uint32_t *)&level_header)[i] = ((const uint32_t *)data)[i];
    level = &level_header;
    for (unsigned l = 0; l < LAYERS; ++l) level_map[l] = (const uint16_t *)(data + level->parts[l]);
    level_blocks = (const uint16_t *)(data + level->parts[3]);
    level_tiles = data + level->parts[4];
    far_animation = 0;
    far_scroll = 0;
    if (level->parts[5]) {
        const uint32_t *source = (const uint32_t *)(data + level->parts[5]);
        for (unsigned i = 0; i < 2; ++i)
            ((uint32_t *)&animation_header)[i] = source[i];
        far_scroll = animation_header.rows >> 15;
        animation_header.rows &= 0x7fff;
        animation_header.phases = source + 2;
        far_animation = &animation_header;
    }
    far_phase_map = far_animation && !far_scroll ? (const uint16_t *)(data + far_animation->phases[0]) : 0;
    far_phase = 0;
    /* Blank trailing layers remain zero after reset_cache(). Detect their
     * actual tile entries, rather than relying on a level ID or block 0.
     * Animated far maps remain enabled even if their initial map is blank. */
    terrain_layers = LAYERS;
    if (!far_animation) {
        while (terrain_layers) {
            unsigned l = terrain_layers - 1, used = 0;
            for (unsigned i = 0; i < (unsigned)level->columns * level->rows; ++i) {
                const uint16_t *entries = level_blocks + 4 * level_map[l][i];
                if (entries[0] | entries[1] | entries[2] | entries[3]) { used = 1; break; }
            }
            if (used) break;
            terrain_layers--;
        }
    }
    REG16(0x04000000) = 0x80;
    fill16(0, VRAM, 16);
    reset_cache();
    reset_sprites();
    display = (display & ~0x0e00) | 0x0e00;
}

SONIC_HOT void video_camera(int x, int y)
{
    unsigned started = video_cycles();
    profile_dx = (x >> 3) - windows[0].x;
    profile_dy = (y >> 3) - windows[0].y;
    camera_x = x; camera_y = y;
    if (level) {
        unsigned phase = far_animation ? (ram[0x258] >> 2) & 15 : 0;
        unsigned old = far_phase, changed = 0;
        far_phase = phase;
        far_phase_map = far_animation && !far_scroll ? (const uint16_t *)(level_data + far_animation->phases[phase]) : 0;
        if (old != phase && far_animation && !far_scroll && windows[2].valid) {
            /* Only the overlap survives the camera move. Incoming cells
             * will load the new phase directly; outgoing cells need no
             * replacement. Release every changed overlap cell before any
             * new texture is acquired, so both phases need not coexist. */
            int x0 = windows[2].x, x1 = windows[2].x + WINDOW_W;
            int y0 = windows[2].y, y1 = windows[2].y + WINDOW_H;
            int nx = x >> 3, ny = y >> 3;
            if (x0 < nx) x0 = nx;
            if (y0 < ny) y0 = ny;
            if (x1 > nx + WINDOW_W) x1 = nx + WINDOW_W;
            if (y1 > ny + WINDOW_H) y1 = ny + WINDOW_H;
            if (x0 < 2 * far_animation->left) x0 = 2 * far_animation->left;
            if (y0 < 2 * far_animation->top) y0 = 2 * far_animation->top;
            if (x1 > 2 * (far_animation->left + far_animation->columns)) x1 = 2 * (far_animation->left + far_animation->columns);
            if (y1 > 2 * (far_animation->top + far_animation->rows)) y1 = 2 * (far_animation->top + far_animation->rows);
            for (int ty = y0; ty < y1; ++ty) {
                unsigned row_index = (ty & 31) * 32;
                unsigned phase_row = ((ty >> 1) - far_animation->top) * far_animation->columns;
                for (int tx = x0; tx < x1;) {
                    unsigned block = far_phase_map[phase_row + (tx >> 1) - far_animation->left];
                    const uint16_t *entries = level_blocks + 4 * block + 2 * (ty & 1);
                    int end = (tx | 1) + 1;
                    if (end > x1) end = x1;
                    for (; tx < end; ++tx) {
                        unsigned index = row_index + (tx & 31), entry = entries[tx & 1];
                        if (entry == shadow_id[2][index]) continue;
                        unsigned slot_id = shadow[2][index] & 0x3ff;
                        if (slot_id && --refs[slot_id] == 0 && !in_free[slot_id]) {
                            in_free[slot_id] = 1;
                            free_stack[free_count++] = (uint16_t)slot_id;
                        }
                        shadow[2][index] = 0;
                        shadow_id[2][index] = (uint16_t)entry;
                        phase_pending[changed++] = (uint16_t)index;
                    }
                }
            }
            if (changed) {
                unsigned width = (unsigned)(x1 - x0), shift = x0 & 31;
                unsigned bits = (1u << width) - 1;
                unsigned mask = bits << shift;
                if (shift) mask |= bits >> (32 - shift);
                for (int ty = y0; ty < y1; ++ty) dirty_map[2][ty & 31] |= mask;
                maps_dirty = 1;
            }
        }
        unsigned released = video_cycles();
        refresh_maps();
        unsigned refreshed = video_cycles();
        for (unsigned i = 0; i < changed; ++i) {
            unsigned index = phase_pending[i], entry = shadow_id[2][index];
            unsigned tile = entry & 0x3fff, slot_id = 0;
            if (tile) {
                slot_id = slot_of[tile];
                if (slot_id) refs[slot_id]++;
                else slot_id = acquire_missing(tile);
            }
            shadow[2][index] = (uint16_t)(slot_id | (entry >> 14) << 10);
        }
        sonic_video_debug.phase_release_cycles = released - started;
        sonic_video_debug.map_refresh_cycles = refreshed - released;
        sonic_video_debug.phase_acquire_cycles = video_cycles() - refreshed;
    }
    unsigned elapsed = video_cycles() - started;
    sonic_video_debug.last_camera_cycles = elapsed;
    if (elapsed > sonic_video_debug.max_camera_cycles) sonic_video_debug.max_camera_cycles = elapsed;
}

void video_lcd_palette(unsigned palette) { lcd_palette = palette; }

void video_font(const uint8_t *tiles)
{
    font_source = (const uint32_t *)tiles;
    copy16(tiles, OBJ_VRAM + FONT_BASE * 32, 64 * 16);
}

void video_lives(unsigned first, unsigned second)
{
    if (!font_source || first >= 64 || second >= 64) return;
    lives_requested = 1;
    unsigned pair = 1 + first + (second << 6);
    if (pair == lives_pair) return;
    lives_pair = pair;
    for (unsigned i = 0; i < COUNT(lives_tiles); ++i) lives_tiles[i] = 0;
    for (unsigned g = 0; g < 2; ++g)
        for (unsigned y = 0; y < 8; ++y) {
            unsigned row = font_source[(g ? second : first) * 8 + y];
            for (unsigned x = 0; x < 8; ++x) {
                unsigned tx = 4 + g * 8 + x, ty = 2 + y;
                unsigned tile = (ty >> 3) * 3 + (tx >> 3);
                lives_tiles[tile * 8 + (ty & 7)] |= (row >> (4 * x) & 15) << (4 * (tx & 7));
            }
        }
    lives_dirty = 1;
}

static void lives_present(void)
{
    /* BG0 character bank 2: bezel1--120, pause121--396, lives448--453.
     * All VRAM/map writes occur in VBlank. LCD(24,146) is GBA(44,146). */
    if (lives_requested && lives_dirty) {
        copy16(lives_tiles, VRAM + 0x8000 + 448 * 32, 6 * 16);
        lives_dirty = 0;
    }
    if (lives_requested != lives_shown) {
        volatile uint16_t *map = (volatile uint16_t *)(VRAM + SB_BEZEL * 0x800);
        for (unsigned y = 0; y < 2; ++y)
            for (unsigned x = 0; x < 3; ++x)
                map[(18 + y) * 32 + 5 + x] = lives_requested ? 448 + y * 3 + x : 0;
        lives_shown = lives_requested;
    }
    lives_requested = 0;
}

void video_hud(void) { hud_requested = 1; }

static void hud_present(void)
{
    if (hud_requested != hud_shown) {
        /* Screen32 has a physical 240x160 map (600 cells), unlike the
         * 200x160 menu pictures. Its 15 tiles fit above the lives tiles. */
        const uint8_t *base = section(SECTION_SCREENS);
        const uint8_t *screen = base + ((const uint32_t *)base)[33];
        unsigned count = *(const uint32_t *)screen;
        const uint16_t *source = (const uint16_t *)(screen + 4);
        if (hud_requested && !hud_loaded) {
            copy16(source + 600, VRAM + 0x8000 + 454 * 32, count * 16);
            hud_loaded = 1;
        }
        volatile uint16_t *map = (volatile uint16_t *)(VRAM + SB_BEZEL * 0x800);
        for (unsigned y = 0; y < 4; ++y)
            for (unsigned x = 3; x < 10; ++x) {
                unsigned tile = source[y * 30 + x];
                if (tile) map[y * 32 + x] = hud_requested ? 454 + tile : 0;
            }
        hud_shown = hud_requested;
    }
    hud_requested = 0;
}

void video_glyph(unsigned glyph, int x, int y)
{
    if (glyph >= 64 || object_count >= 128) return;
    uint16_t *o = objects[object_count++];
    o[0] = y & 0xff; o[1] = (x + 20) & 0x1ff; o[2] = FONT_BASE + glyph;
}

/* The original pause rectangle (20:516C), drawn on BG0 above the level.
 * Generate its edges directly as native tiles; the bezel uses tiles1-120. */
void video_pause_box(unsigned shown) { panel_requested = shown; }

static void pause_box(void)
{
    if (panel_requested == panel_shown) return;
    panel_shown = panel_requested;
    volatile uint16_t *map = (volatile uint16_t *)(VRAM + SB_BEZEL * 0x800);
    uint16_t tile[16];
    unsigned id = 121;
    for (unsigned ty = 4; ty < 16; ++ty)
        for (unsigned tx = 3; tx < 26; ++tx, ++id) {
            if (!panel_shown) { map[ty * 32 + tx] = 0; continue; }
            for (unsigned y = 0; y < 8; ++y) {
                unsigned pixels = 0;
                for (unsigned x = 0; x < 8; ++x) {
                    int px = (int)(tx * 8 + x) - 28, py = (int)(ty * 8 + y) - 39;
                    unsigned color = px < 0 || px >= 177 || py < 0 || py >= 85 ? 0 :
                        px < 4 || px >= 173 || py < 4 || py >= 81 ? 4 : 1;
                    pixels |= color << (4 * x);
                }
                tile[y * 2] = pixels; tile[y * 2 + 1] = pixels >> 16;
            }
            copy16(tile, VRAM + 0x8000 + id * 32, 16);
            map[ty * 32 + tx] = id;
        }
}



SONIC_HOT static void sprite_queue(unsigned id)
{
    if (sprite_dirty[id]) return;
    sprite_dirty[id] = 1;
    if (sprite_upload_count < CACHE_SLOTS) sprite_uploads[sprite_upload_count++] = (uint16_t)id;
    else sprite_upload_all = 1;
}

/* Make a cloud-only texture key. A clipped picture must coexist with an
 * unclipped copy of the same cloud elsewhere on the LCD. Never reuse a
 * variant already referenced by this frame's pending OAM. */
SONIC_HOT __attribute__((noinline)) static unsigned sprite_clip(unsigned source, unsigned x, unsigned y, unsigned pieces)
{
#pragma clang loop unroll(disable)
    for (unsigned i = 0; i < COUNT(clipped); ++i) {
        unsigned id = SPRITES + i;
        if (slot[id] != 0xffff && clipped[i].source == source && clipped[i].x == x && clipped[i].y == y && clipped[i].pieces == pieces)
            return id;
    }
    /* A moving edge usually changes only the mask of yesterday's cloud.
     * Keep its existing allocation rather than freeing/reallocating a
     * 96-tile span every display period. It is safe once no pending OAM
     * entry of this frame pins that variant; the rewrite waits for VBlank. */
#pragma clang loop unroll(disable)
    for (unsigned pass = 0; pass < 2; ++pass)
#pragma clang loop unroll(disable)
    for (unsigned i = 0; i < COUNT(clipped); ++i) {
        unsigned id = SPRITES + i;
        if (slot[id] != 0xffff && sprite_frame[id] == sprite_epoch) continue;
        if (!pass && clipped[i].source != source) continue;
        unsigned reuse = slot[id] != 0xffff && clipped[i].source == source && clipped[i].pieces == pieces;
        if (slot[id] != 0xffff && !reuse) {
            sprite_used -= sprite_tiles[id];
            for (unsigned k = slot[id]; k < slot[id] + sprite_tiles[id]; ++k) tile_owner[k] = 0;
        }
        if (!reuse) slot[id] = 0xffff;
        sprite_frame[id] = 0;
        sprite_dirty[id] = 0;
        clipped[i].source = (uint16_t)source;
        clipped[i].x = (uint16_t)x; clipped[i].y = (uint16_t)y;
        clipped[i].pieces = (uint16_t)pieces;
        if (reuse) sprite_queue(id);
        return id;
    }
    sonic_video_debug.allocation_failures++;
    return 0xffff;
}

/* This routine runs only in VBlank, after copying the original ROM tiles.
 * Removing column199/row159 here preserves the cartridge cloud boundary
 * without hiding that column or row of unrelated sprites or backgrounds. */
SONIC_HOT __attribute__((noinline)) static void sprite_patch(unsigned id)
{
    if (id < SPRITES) return;
    unsigned cx = clipped[id - SPRITES].x, cy = clipped[id - SPRITES].y;
    const uint8_t *sprite = sprite_data(id), *piece = sprite + 4;
    unsigned tile = slot[id];
    for (unsigned i = 0; i < sprite[2]; ++i, piece += 4) {
        if (!(clipped[id - SPRITES].pieces & (1u << i))) continue;
        unsigned pw = piece_size[piece[2]][0], ph = piece_size[piece[2]][1];
        if (cx >= piece[0] && cx < piece[0] + pw) {
            unsigned x = cx - piece[0];
            uint16_t mask = (uint16_t)~(15u << (4 * (x & 3)));
            for (unsigned y = 0; y < ph; ++y) {
                unsigned cell = tile + (y >> 3) * (pw >> 3) + (x >> 3);
                uintptr_t at = OBJ_VRAM + cell * 32 + (y & 7) * 4 + ((x & 7) >> 2) * 2;
                REG16(at) &= mask;
            }
        }
        if (cy >= piece[1] && cy < piece[1] + ph) {
            unsigned y = cy - piece[1];
            unsigned row = tile + (y >> 3) * (pw >> 3);
            for (unsigned x = 0; x < pw / 8; ++x)
                fill16(0, OBJ_VRAM + (row + x) * 32 + (y & 7) * 4, 2);
        }
        tile += piece[3];
    }
}

static void sprite_upload(unsigned id)
{
    if (!sprite_dirty[id]) return;
    sprite_dirty[id] = 0;
    if (slot[id] == 0xffff) return;
    const uint8_t *sprite = sprite_data(id);
    const uint8_t *tiles = sprite + 4 + 4 * sprite[2];
    if (id < SPRITES)
        copy16(tiles, OBJ_VRAM + slot[id] * 32, sprite_tiles[id] * 16);
    else {
        const uint8_t *piece = sprite + 4;
        unsigned tile = slot[id], mask = clipped[id - SPRITES].pieces;
        for (unsigned i = 0; i < sprite[2]; ++i, piece += 4) {
            unsigned count = piece[3];
            if (mask & (1u << i)) {
                copy16(tiles, OBJ_VRAM + tile * 32, count * 16);
                tile += count;
            }
            tiles += count * 32;
        }
    }
    sprite_patch(id);
}

static void sprites_present(void)
{
    if (sprite_upload_all) {
        for (unsigned id = 0; id < CACHE_SLOTS; ++id) sprite_upload(id);
    } else
        for (unsigned i = 0; i < sprite_upload_count; ++i) sprite_upload(sprite_uploads[i]);
    sprite_upload_count = sprite_upload_all = 0;
}

SONIC_HOT __attribute__((noinline)) static unsigned sprite_compact(unsigned id, unsigned total)
{
    if (frame_tiles + total > OBJ_TILES) return 0xffff;
    sonic_video_debug.compactions++;
    /* Walk occupied spans in address order. Moving a survivor down
     * cannot overwrite the next span. Tiles already in place retain
     * their VRAM contents and their pending upload, if any. */
    unsigned cursor = 0;
    for (unsigned old = 0; old < OBJ_TILES;) {
        unsigned owner = tile_owner[old];
        if (!owner) { ++old; continue; }
        unsigned s = owner - 1, count = sprite_tiles[s];
        if (sprite_frame[s] != sprite_epoch) {
            slot[s] = 0xffff;
        } else {
            for (unsigned k = 0; k < count; ++k) {
                tile_remap[old + k] = (uint16_t)(cursor + k);
                tile_owner[cursor + k] = (uint16_t)owner;
            }
            if (cursor != old) {
                slot[s] = (uint16_t)cursor;
                sprite_queue(s);
            }
            cursor += count;
        }
        old += count;
    }
    for (unsigned k = cursor + total; k < OBJ_TILES; ++k) tile_owner[k] = 0;
    for (unsigned i = 0; i < object_count; ++i) {
        unsigned tile = objects[i][2] & 0x3ff;
        if (tile < FONT_BASE) objects[i][2] = (objects[i][2] & ~0x3ff) | tile_remap[tile];
    }
    for (unsigned k = 0; k < total; ++k) tile_owner[cursor + k] = (uint16_t)(id + 1);
    sprite_tiles[id] = (uint16_t)total;
    sprite_used = cursor + total;
    return cursor;
}

static __attribute__((noinline)) void sprite_allocation_failed(unsigned id)
{
    sonic_video_debug.allocation_failures++;
    if (id >= SPRITES) id = clipped[id - SPRITES].source;
    sonic_video_debug.allocation_by_sprite[id]++;
}

/* Evict only descriptors that no OAM entry of this frame references.
 * Clearing the entire cache on a miss used to overwrite tiles underneath
 * earlier OAM entries, including the player during boss explosions. */
SONIC_HOT __attribute__((noinline)) static unsigned sprite_allocate(unsigned id, unsigned total)
{
    /* Keep useful previous-frame descriptors when a free span exists. */
    for (unsigned pass = sprite_used + total > OBJ_TILES ? 1 : 0; pass < 2; ++pass)
    for (unsigned skipped = 0; skipped + total <= OBJ_TILES;) {
        /* Reserve opposite ends for long texture spans and small actors
         * to limit fragmentation as scroll-edge variants change size. */
        int reverse = total >= 32;
        unsigned start = reverse ? OBJ_TILES - skipped - total : skipped;
        unsigned end = start + total, blocked = 0;
        for (unsigned i = start; i < end; ++i) {
            unsigned owner = tile_owner[i];
            if (owner && (!pass || sprite_frame[owner - 1] == sprite_epoch)) {
                skipped = reverse ? OBJ_TILES - slot[owner - 1] : slot[owner - 1] + sprite_tiles[owner - 1];
                blocked = 1;
                break;
            }
            if (owner) i = slot[owner - 1] + sprite_tiles[owner - 1] - 1;
        }
        if (blocked) continue;
        for (unsigned i = start; i < end; ++i) {
            unsigned owner = tile_owner[i];
            if (!owner) continue;
            unsigned previous = owner - 1;
            unsigned old = slot[previous], count = sprite_tiles[previous];
            sprite_used -= count;
            for (unsigned k = old; k < old + count; ++k) tile_owner[k] = 0;
            slot[previous] = 0xffff;
            i = old + count - 1;
        }
        for (unsigned i = start; i < end; ++i) tile_owner[i] = (uint16_t)(id + 1);
        sprite_tiles[id] = (uint16_t)total;
        sprite_used += total;
        return start;
    }
    unsigned compacted = sprite_compact(id, total);
    if (compacted == 0xffff) sprite_allocation_failed(id);
    return compacted;
}

__attribute__((target("arm"), section(".iwram.code")))
void video_sprite(unsigned id, int x, int y, unsigned flags, unsigned priority)
{
    if (id >= SPRITES) return;
    /* This entry accepts only immutable original IDs. Virtual cloud IDs
     * arise below, so this lookup needs no virtual-ID dispatch or call. */
    const uint8_t *sprite = sprite_directory + ((const uint32_t *)sprite_directory)[1 + id];
    unsigned w = sprite[0], h = sprite[1], pieces = sprite[2];
    if (x >= 200 || x + (int)w <= 0 || y >= 160 || y + (int)h <= 0) return;
    unsigned source = id;
    unsigned visible = ~0u;
    if (flags & SPRITE_CLOUD_CLIP) {
        if (x >= 199 || y >= 159) return;
        unsigned cx = x + (int)w > 199 ? (unsigned)(199 - x) : 0xffff;
        unsigned cy = y + (int)h > 159 ? (unsigned)(159 - y) : 0xffff;
        if (cx != 0xffff || cy != 0xffff) {
            visible = 0;
            const uint8_t *p = sprite + 4;
            for (unsigned i = 0; i < pieces; ++i, p += 4) {
                int pw = piece_size[p[2]][0], ph = piece_size[p[2]][1];
                int px = x + p[0], py = y + p[1];
                if (px < 199 && px + pw > 0 && py < 159 && py + ph > 0) visible |= 1u << i;
            }
            if (!visible) return;
            id = sprite_clip(id, cx, cy, visible);
            if (id == 0xffff) return;
        }
    }
    const uint8_t *piece = sprite + 4;
    if (slot[id] == 0xffff) {
        unsigned total = 0;
        for (unsigned i = 0; i < pieces; ++i)
            if (visible & (1u << i)) total += piece[4 * i + 3];
        unsigned tile = sprite_allocate(id, total);
        if (tile == 0xffff) return;
        slot[id] = (uint16_t)tile;
        sprite_queue(id);
    }
    if (sprite_frame[id] != sprite_epoch) {
        sprite_frame[id] = (uint16_t)sprite_epoch;
        frame_tiles += sprite_tiles[id];
        if (frame_tiles > sonic_video_debug.max_frame_tiles) sonic_video_debug.max_frame_tiles = frame_tiles;
    }
    unsigned tile = slot[id];
    for (unsigned i = 0; i < pieces; ++i, piece += 4) {
        if (!(visible & (1u << i))) continue;
        /* Converter records are four-byte aligned. A single ROM word
         * fetch supplies the four fields used by this OAM piece. */
        unsigned part = *(const uint32_t *)piece;
        unsigned code = part >> 16 & 255, count = part >> 24;
        unsigned ox = part & 255, oy = part >> 8 & 255;
        int pw = piece_size[code][0], ph = piece_size[code][1];
        int px = x + ((flags & SPRITE_HFLIP) ? (int)w - (int)ox - pw : (int)ox);
        int py = y + ((flags & SPRITE_VFLIP) ? (int)h - (int)oy - ph : (int)oy);
        if (px + pw > 0 && px < 200 && py + ph > 0 && py < 160) {
            if (object_count >= 128) {
                sonic_video_debug.oam_drops++;
                sonic_video_debug.dropped_by_sprite[source]++;
                tile += count;
                continue;
            }
            uint16_t *o = objects[object_count++];
            o[0] = (py & 0xff) | (code >> 2) << 14;
            o[1] = ((px + 20) & 0x1ff) | (flags & 3) << 12 | (code & 3) << 14;
            o[2] = tile | priority << 10 | (flags >> 4 & 15) << 12;
        }
        tile += count;
    }
}

SONIC_HOT __attribute__((always_inline)) static inline unsigned first_bit(unsigned bits)
{
    static const uint8_t index[32] = {
        0,1,28,2,29,14,24,3,30,22,20,15,25,17,4,8,
        31,27,13,23,21,19,16,7,26,12,18,6,11,5,10,9
    };
    return index[((bits & (0u - bits)) * 0x077cb531u) >> 27];
}

SONIC_HOT __attribute__((noinline)) static void bg_maps_present(void)
{
        if (maps_dirty) {
            static const uint8_t blocks[3] = {SB_BACK, SB_FRONT, SB_SCREEN};
            for (unsigned l = 0; l < LAYERS; ++l) {
                if (map_upload_all) {
                    copy16(shadow[l], VRAM + blocks[l] * 0x800, 1024);
                    for (unsigned y = 0; y < 32; ++y) dirty_map[l][y] = 0;
                    continue;
                }
                for (unsigned y = 0; y < 32; ++y) {
                    unsigned bits = dirty_map[l][y];
                    dirty_map[l][y] = 0;
                    while (bits) {
                        unsigned first = first_bit(bits), tail = bits >> first;
                        unsigned length = ~tail ? first_bit(~tail) : 32;
                        unsigned mask = length == 32 ? 0xffffffffu : ((1u << length) - 1) << first;
                        copy16(shadow[l] + 32 * y + first, VRAM + blocks[l] * 0x800 + 64 * y + 2 * first, length);
                        bits &= ~mask;
                    }
                }
            }
            map_upload_all = 0;
            maps_dirty = 0;
        }
}

void video_present(void)
{
    unsigned before_wait = video_cycles(), active = before_wait - last_commit;
    while (REG16(0x04000006) >= 160) {}
    while (REG16(0x04000006) < 160) {}
    unsigned commit_start = video_cycles();
    pause_box();
    lives_present();
    hud_present();
    /* Texture writes and variant masks precede the OAM switch, so the
     * previous visible frame never sees an evicted slot being replaced. */
    sprites_present();
    unsigned obj_uploaded = video_cycles();
    const uint16_t *colors = picker.color;
    for (unsigned p = 0; p < 4; ++p) {
        unsigned shade = lcd_palette >> (p * 2) & 3;
        REG16(0x05000002 + 2 * p) = colors[1 + shade];
        REG16(0x05000202 + 2 * p) = colors[1 + shade];
    }
    static const uint8_t remap[2][4] = {{1, 1, 2, 3}, {1, 1, 1, 2}};
    for (unsigned b = 0; b < 2; ++b)
        for (unsigned p = 0; p < 4; ++p)
            REG16(0x05000222 + b * 32 + 2 * p) = colors[1 + (lcd_palette >> (2 * remap[b][p]) & 3)];
    REG16(0x05000000) = colors[1 + (lcd_palette & 3)];
    for (unsigned i = object_count; i < 128; ++i) objects[i][0] = 0x200;
    copy16(objects, OAM, 512);
    if (object_count > sonic_video_debug.max_objects) sonic_video_debug.max_objects = object_count;
    object_count = 0;
    frame_tiles = 0;
    if (++sprite_epoch > 0xffff) {
        sprite_epoch = 1;
        for (unsigned i = 0; i < CACHE_SLOTS; ++i) sprite_frame[i] = 0;
    }
    unsigned terrain_started = video_cycles(), tiles_uploaded = terrain_started, maps_uploaded = terrain_started;
    if (level) {
        if (upload_all) {
            for (unsigned s = 1; s < SLOTS; ++s)
                if (tile_of[s]) copy16(level_tiles + 32 * tile_of[s], VRAM + 32 * s, 16);
        } else
            for (unsigned i = 0; i < upload_count; ++i)
                copy16(level_tiles + 32 * tile_of[uploads[i]], VRAM + 32 * uploads[i], 16);
        upload_count = upload_all = 0;
        tiles_uploaded = video_cycles();
        bg_maps_present();
        maps_uploaded = video_cycles();
        REG16(0x04000014) = REG16(0x04000018) = REG16(0x0400001c) = (uint16_t)(camera_x - 20);
        REG16(0x04000016) = REG16(0x0400001a) = (uint16_t)camera_y;
        REG16(0x0400001e) = (uint16_t)(camera_y - (far_scroll ? 4 * (int)far_phase : 0));
    }
    REG16(0x04000000) = display;
    sonic_video_debug.committed_camera_x = camera_x;
    sonic_video_debug.committed_camera_y = camera_y;
    sonic_video_debug.committed_far_phase = far_phase;
    sonic_video_debug.committed_update = shared.updates;
    unsigned committed = video_cycles();
    unsigned commit_cycles = committed - commit_start;
    /* Include the actual active work of this frame and its VBlank copies,
     * rather than adding retained maxima from different update phases. */
    if (last_commit && profile_gameplay && (REG16(0x0400010a) & 0x80)) {
        unsigned work = active + commit_cycles;
        sonic_video_debug.last_work_cycles = work;
        if (work > sonic_video_debug.max_work_cycles) {
            sonic_video_debug.max_work_cycles = work;
            sonic_video_debug.work_update = shared.updates;
            sonic_video_debug.work_camera = sonic_video_debug.last_camera_cycles;
            sonic_video_debug.work_active = active;
            sonic_video_debug.work_commit = commit_cycles;
            sonic_video_debug.work_view_dx = profile_dx;
            sonic_video_debug.work_view_dy = profile_dy;
            sonic_video_debug.work_phase_release = sonic_video_debug.phase_release_cycles;
            sonic_video_debug.work_map_refresh = sonic_video_debug.map_refresh_cycles;
            sonic_video_debug.work_phase_acquire = sonic_video_debug.phase_acquire_cycles;
            sonic_video_debug.work_obj_upload = obj_uploaded - commit_start;
            sonic_video_debug.work_tile_upload = tiles_uploaded - terrain_started;
            sonic_video_debug.work_map_upload = maps_uploaded - tiles_uploaded;
            for (unsigned i = 0; i < 4; ++i) sonic_video_debug.work_parts[i] = shared.cycles[i];
        }
        if (commit_cycles > sonic_video_debug.max_vblank_cycles) sonic_video_debug.max_vblank_cycles = commit_cycles;
    }
    else sonic_video_debug.last_work_cycles = 0;
    last_commit = committed;
}
