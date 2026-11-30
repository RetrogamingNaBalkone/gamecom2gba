/* Enemies reimplemented from bank 26 of the cartridge, with the contact and
 * damage code of bank 20 and the lost rings of bank 24.
 *
 * The routines keep the original RAM layout (player.h). Each function names
 * the cartridge routine it follows. Addresses are bank:CPU address.
 *
 * 2B:94AA lists a level's enemies: type, then Y and X words. Three bitmaps
 * hold one bit per list entry, least significant bit first: 00CC entries
 * still to run in this pass (clear = pending), 02A5 entries that are gone
 * for the rest of the life, 02AD entries that are alive. The entry in 0282
 * runs on channel 0282 mod 3 (00D1). Each channel has a script position,
 * a timer, X/Y offsets and a second sprite program ("sub-object", 2E:8000).
 *
 * 2B:94C2 maps the type to a script: one word per script frame, each
 * pointing to nine-byte steps (timer, 029C flags, 00D2, 00D3, sprite,
 * hot-spot X/Y, X/Y speed) closed by FF. 029C bit 0/1 choose the X/Y
 * direction, bit 2 flips the sprite, bit 3 removes the enemy, bit 5 lets it
 * start its sub-object when the player is near.
 */
#include "enemies.h"
#include "player.h"
#include "sonic.h"
#include "audio.h"
#include "video.h"

enum {
    LEVEL = 0xde, INDEX = 0x282, CHANNEL = 0xd1, PENDING = 0xcc, GONE = 0x2a5, ALIVE = 0x2ad,
    FLAGS = 0x29c, SUB_FLAGS = 0x29d, MOTION = 0x2ac, SUB_MOTION = 0x29b, DESC = 0x2aa, HOT_X = 0x2a0
};

/* Expressions stay in their caller's ARM/Thumb mode. A tiny Thumb helper
 * otherwise remains a ROM call from the ARM world-sprite hot path. */
#define U(address) ({ unsigned sonic_a_ = (address); (unsigned)(ram[sonic_a_] << 8 | ram[sonic_a_ + 1]); })
#define SU(address, value) do { unsigned sonic_a_ = (address), sonic_v_ = (value); \
    ram[sonic_a_] = (uint8_t)(sonic_v_ >> 8); ram[sonic_a_ + 1] = (uint8_t)sonic_v_; } while (0)
#define S16(value) ((int16_t)(value))
#define swap(value) ({ unsigned sonic_v_ = (value); (sonic_v_ << 4 | sonic_v_ >> 4) & 0xff; })

/* 20:488A: dispatch a cartridge effect to the native mixer. */
static void sound(unsigned id) { sonic_sound(id); }

/* Sprites of the current pass by layer. */
struct Sprite { uint16_t desc; int16_t x, y; uint8_t flips, palette; };
static struct Sprite sprites[LAYERS][128] IWRAM;
static unsigned sprite_count[LAYERS] IWRAM;

void world_clear(void)
{
    for (unsigned i = 0; i < LAYERS; ++i) sprite_count[i] = 0;
}

/* 20:4ADA: bit 0 flips horizontally, bit 1 vertically. shade is the DMA
 * palette (R0x003B); the bosses blink with 90h and 40h. */
SONIC_HOT
void world_sprite_shade(unsigned layer, unsigned desc, int x, int y, unsigned flips, unsigned shade)
{
    /* 20:4AED draws nothing off the LCD; keep a margin for the camera
     * interpolation until the next update. */
    int dx = x - S16(U(0xf8)), dy = y - S16(U(0xfa));
    if (dx < -0x80 || dx > 200 + 0x40 || dy < -0x80 || dy > 160 + 0x40) return;
    if (sprite_count[layer] == COUNT(sprites[0])) return;
    struct Sprite *s = &sprites[layer][sprite_count[layer]++];
    s->desc = desc; s->x = x; s->y = y; s->flips = flips;
    s->palette = shade == 0x90 ? 1 : shade == 0x40 ? 2 : 0;
}

SONIC_HOT
void world_sprite(unsigned layer, unsigned desc, int x, int y, unsigned flips)
{
    world_sprite_shade(layer, desc, x, y, flips, 0xe4);
}

SONIC_HOT
unsigned world_cloud_parts(unsigned layer, unsigned desc, const unsigned char *points, unsigned count,
                           int base_x, int base_y, unsigned flips, unsigned shade)
{
    /* 26:7A02 repeats the same camera, palette and sprite-list lookup for
     * all 78 explosion pieces. Keep those invariants once per list. */
    int cx = (int16_t)(ram[0xf8] << 8 | ram[0xf9]);
    int cy = (int16_t)(ram[0xfa] << 8 | ram[0xfb]);
    unsigned n = sprite_count[layer], palette = shade == 0x90 ? 1 : shade == 0x40 ? 2 : 0;
    struct Sprite *list = sprites[layer];
    if (!count) count = 0x100;
    do {
        switch (desc) {
        case 0x8b2c: desc = 0x8a1e; break;
        case 0x8a1e: desc = 0x8db1; break;
        case 0x8db1: desc = 0x83c5; break;
        case 0x83c5: desc = 0x8b2c; break;
        }
        int x = (int16_t)(base_x + (points[0] << 8 | points[1]));
        int y = (int16_t)(base_y + (int8_t)points[2]);
        int dx = x - cx, dy = y - cy;
        if (dx >= -0x80 && dx <= 264 && dy >= -0x80 && dy <= 224 && n < COUNT(sprites[0])) {
            struct Sprite *s = &list[n++];
            s->desc = (uint16_t)desc; s->x = (int16_t)x; s->y = (int16_t)y;
            s->flips = (uint8_t)flips; s->palette = (uint8_t)palette;
        }
        points += 3;
    } while (--count);
    sprite_count[layer] = n;
    return desc;
}

SONIC_HOT
void world_draw(unsigned first, unsigned last, int camera_x, int camera_y)
{
    static const uint8_t priority[LAYERS] = {3, 2, 2, 2, 1};
    for (unsigned layer = last + 1; layer-- > first;)
        /* Later sprites of the original cover earlier ones; OAM shows the
         * first entry on top. */
        for (unsigned i = sprite_count[layer]; i--;) {
            const struct Sprite *s = &sprites[layer][i];
            video_sprite(video_descriptor(s->desc), s->x - camera_x, s->y - camera_y,
                         (s->flips & 1 ? SPRITE_HFLIP : 0) | (s->flips & 2 ? SPRITE_VFLIP : 0) |
                         (s->flips & 0x80 ? SPRITE_CLOUD_CLIP : 0) |
                         SPRITE_PALETTE(s->palette),
                         priority[layer]);
        }
}

/* 20:49AF: add r0 to the BCD score from its hundreds digit (020C). */
void enemy_score(unsigned add)
{
    for (unsigned a = 0x20c; a != 0x20f; ++a, add = 1) {
        unsigned lo = (ram[a] & 15) + add, hi = ram[a] >> 4;
        if (lo < 10) { ram[a] = (uint8_t)(hi << 4 | lo); return; }
        lo -= 10;
        if (++hi < 10) { ram[a] = (uint8_t)(hi << 4 | lo); return; }
        ram[a] = (uint8_t)((hi - 10) << 4 | lo);
    }
    ram[0x20b] = ram[0x20c] = ram[0x20d] = ram[0x20e] = 0x99;
}

/* 20:514E: does the box at 00D8/00DA with size w x h touch the player? */
static int hit_box(unsigned w, unsigned h)
{
    unsigned x = U(0xd8), y = U(0xda), px = U(0xfc), py = U(0xfe);
    if (S16(x) > S16(px + 0xc)) return 0;
    if (S16(x + w) < S16(px - 0xc)) return 0;
    if (S16(y) > S16(py + 0xc)) return 0;
    if (S16(y + h) < S16(py - 0xc)) return 0;
    return 1;
}

/* 20:5055: an enemy box marks contact for the next pass of 20:4FE6. */
void enemy_touch(unsigned w, unsigned h)
{
    if (ram[0xed] & 0x20) return;
    if (w && hit_box(w, h)) ram[0xdd] |= 2;
}

/* 20:5145: bits for the first n lost rings. */
static unsigned spread(unsigned n) { return rb(0x20, 0x5145 + n); }

/* 20:506C: lose the rings, or a life without them. */
static void damage(void)
{
    ram[0xdd] &= ~2;
    if (!(ram[0xed] & 0x10)) return;
    ram[0x272] = 1;
    unsigned rings = U(0x25a), n = ram[0x25b];
    if (S16(rings) >= 0x18) ram[0x277] = ram[0x278] = ram[0x279] = 0xff;
    else if (n > 0x10) { ram[0x279] = spread(n - 0x10); ram[0x278] = ram[0x277] = 0xff; }
    else if (n > 8) { ram[0x278] = spread(n - 8); ram[0x277] = 0xff; ram[0x279] = 0; }
    else { ram[0x277] = spread(n); ram[0x279] = ram[0x278] = 0; }
    sound(0x8b);
    SU(0x273, U(0xfc));
    SU(0x275, U(0xfe));
    unsigned state = ram[0x2b6] | 4;
    if (ram[0x20a] & 4) {
        /* The third pause code keeps one ring. */
        ram[0x2b6] = state & ~0x20;
        ram[0x25b] = 1;
        ram[0x25a] = 0;
        return;
    }
    if (!rings) {
        state |= 0x20;
        if (ram[0x210]) ram[0x210]--;
    } else state &= ~0x20;
    ram[0x2b6] = state;
    ram[0x25a] = ram[0x25b] = 0;
}

void hazards(void)
{
    ram[0xcc] = 0;
    if (ram[LEVEL] == 0) {
        /* 24:6C34 */
        SU(0xd8, 0xe80); SU(0xda, 0x430);
        if (hit_box(0x60, 0x10)) { damage(); return; }
    } else {
        /* The level's spike list (27:8630 record +9 via 20:4E72). */
        unsigned p = rw(0x20, 0x4e72 + 2 * ram[LEVEL]), n = rb(0x27, p++);
        for (; n; --n, p += 5) {
            if (!(rb(0x27, p) & 0x80)) continue;
            SU(0xd8, rw(0x27, p + 1) - 0x18);
            SU(0xda, rw(0x27, p + 3) - 0x1f);
            if (hit_box(0x30, 0x27)) { damage(); return; }
        }
    }
    if (ram[0xed] & 0x20) return;
    if (ram[0xdd] & 2) damage();
}

/* 24:6586: bit i of a ring bitmap. */
static int ring_bit(unsigned base, unsigned i) { return ram[base + (i >> 3)] & (1 << (i & 7)); }

/* 24:62D9: within 16h pixels of the point F2/F4 (left by 24:6245). */
static int near_point(unsigned x, unsigned y)
{
    int dx = S16(U(0xf2) - x), dy = S16(U(0xf4) - y);
    return dx >= -0x16 && dx <= 0x16 && dy >= -0x16 && dy <= 0x16;
}

void lost_rings(void)
{
    unsigned t = ram[0x272];
    if (!t) return;
    /* 24:6525 draws before 24:6307 advances. The table at 24:63DA ends
     * at time 18. For time 20 both read the word after it, CPU F6CE in the
     * external RAM, which holds 0 in the Tigerbyte captures (only FC00-FCF4
     * is used): no ring is drawn or collected then. */
    unsigned list = t < 20 ? rw(0x24, 0x63da + (t & 0xfe)) : 0;
    for (unsigned i = 0; list && i < 0x18; ++i) {
        unsigned d = rw(0x24, list + 2 * i);
        if (!d) break;
        if (ring_bit(0x277, i))
            world_sprite(LAYER_RINGS, 0x8e51, U(0x273) + sbyte(d >> 8), U(0x275) + sbyte(d), 0);
    }
    /* 24:6307 */
    if (++t > 0x14) { ram[0x272] = 0; return; }
    ram[0x272] = t;
    if ((ram[0xdf] == 0x0c || ram[0xdf] == 0x1d) && !(ram[0xed] & 0x10)) return;
    if (t >= 20) return;
    list = rw(0x24, 0x63da + (t & 0xfe));
    for (unsigned i = 0; i < 0x18; ++i) {
        unsigned d = rw(0x24, list + 2 * i);
        if (!d) return;
        if (!ring_bit(0x277, i)) continue;
        if (!near_point(U(0x273) + sbyte(d >> 8), U(0x275) + sbyte(d))) continue;
        ram[0x277 + (i >> 3)] &= ~(1 << (i & 7));
        SU(0x25a, U(0x25a) + 1);
    }
}

/* Enemy bitmaps (26:7372, 26:738B, 26:732D, 26:6C16). */
static unsigned enemy(void) { return ram[INDEX]; }
static int is(unsigned base) { return ram[base + (enemy() >> 3)] & (1 << (enemy() & 7)); }
static void mark(unsigned base) { ram[base + (enemy() >> 3)] |= 1 << (enemy() & 7); }
static void unmark(unsigned base) { ram[base + (enemy() >> 3)] &= ~(1 << (enemy() & 7)); }

/* 26:73A8 masks by 0282 mod 3 (2B:8056 and 2B:805C). */
static unsigned y_dir(void) { return 0x01 << 2 * (enemy() % 3); }
static unsigned x_dir(void) { return 0x02 << 2 * (enemy() % 3); }

/* Channel fields by 00D1. */
static unsigned ch(void) { return ram[CHANNEL]; }
static const uint8_t busy_bit[3] = {0x40, 0x08, 0x04};   /* 029E, set when a sub-object ends */
static unsigned nibble(unsigned a, int high) { return high ? ram[a] >> 4 : ram[a] & 15; }
static void set_nibble(unsigned a, int high, unsigned v)
{
    if (high) ram[a] = (uint8_t)swap(((ram[a] & 0x0f) << 4 | v) & 0xff);
    else ram[a] = (uint8_t)((ram[a] & 0xf0) | v);
}
/* 26:6CCA / 26:6CF0 */
static const uint16_t step_at[3] = {0x284, 0x285, 0x285};
static const uint8_t step_high[3] = {1, 0, 1};
static unsigned step(void) { return nibble(step_at[ch()], step_high[ch()]); }
static void set_step(unsigned v) { set_nibble(step_at[ch()], step_high[ch()], v); }
/* 26:7CF6 / 26:7D1C */
static const uint16_t sub_step_at[3] = {0x286, 0x286, 0x288};
static const uint8_t sub_step_high[3] = {0, 1, 1};
static unsigned sub_step(void) { return nibble(sub_step_at[ch()], sub_step_high[ch()]); }
static void set_sub_step(unsigned v) { set_nibble(sub_step_at[ch()], sub_step_high[ch()], v); }
/* 26:76BC / 26:76FF; 00F0 bit 0 selects the second set. */
static const uint16_t part_at[2][3] = {{0x283, 0x283, 0x284}, {0x287, 0x287, 0x288}};
static const uint8_t part_high[3] = {0, 1, 0};
static unsigned part(void) { return nibble(part_at[ram[0xf0] & 1][ch()], part_high[ch()]); }
static void set_part(unsigned v) { set_nibble(part_at[ram[0xf0] & 1][ch()], part_high[ch()], v); }
#define FRAME (0x27c + ch())
#define SUB_FRAME (0x27f + ch())
#define TIMER (0x289 + ch())
#define SUB_TIMER (0x28c + ch())
#define X_OFF (0x28f + 2 * ch())
#define Y_OFF (0x290 + 2 * ch())
#define SUB_X (0x295 + 2 * ch())
#define SUB_Y (0x296 + 2 * ch())

/* 26:7934 */
static void sub_reset(void)
{
    unsigned c = ch();
    ram[0x2a4] &= ~(0x10 >> c);
    ram[SUB_FRAME] = ram[SUB_TIMER] = 0;
    set_sub_step(0);
    ram[SUB_Y] = ram[SUB_X] = 0;
    ram[SUB_MOTION] &= ~(3 << 2 * c);
}

/* 26:7453 */
static void channel_clear(void)
{
    sub_reset();
    ram[0x2a4] &= ~(0x80 >> ch());
    ram[SUB_FRAME] = 0;
    set_step(0);
    ram[TIMER] = ram[FRAME] = 0;
    ram[0xf0] |= 1; set_part(0);
    ram[0xf0] &= ~1; set_part(0);
}

/* 26:7414 */
static void channel_reset(void)
{
    unsigned c = ch();
    ram[MOTION] &= ~(3 << 2 * c);
    ram[0x29f] &= ~(8 << c);
    ram[Y_OFF] = ram[X_OFF] = 0;
    channel_clear();
}

/* 26:6E99 and 26:6F76 (with bank 26 7E51/7EFE for sub-objects): move along
 * one axis. The offset counts down to the base position and back. */
static int sweep(unsigned flags, unsigned bit, unsigned motion, unsigned dir, unsigned off,
                 unsigned speed)
{
    int plus;
    if (ram[flags] & bit) {
        if (!(ram[motion] & dir) && ram[off] >= speed) { ram[off] -= speed; plus = 1; }
        else { ram[motion] |= dir; ram[off] += speed; plus = 0; }
    } else {
        if (!(ram[motion] & dir) || ram[off] < speed) {
            ram[motion] &= ~dir; ram[off] += speed; plus = 1;
        } else { ram[off] -= speed; plus = 0; }
    }
    return plus ? ram[off] : -(int)ram[off];
}

/* 26:76A3 and 26:768D: the sprite flip for 20:4ADA. */
static unsigned flip(void) { return ram[FLAGS] & 4 ? 1 : 0; }
static unsigned part_flip(void)
{
    unsigned d = U(DESC);
    if (d == 0x8a69 || d == 0x8b31 || d == 0x8d5c) return flip() ^ 1;
    return flip();
}
/* 26:7681 */
static unsigned sub_flip(void)
{
    if (ram[SUB_FLAGS] & 4) return 1;
    if (ram[SUB_FLAGS] & 0x10) return 3;
    return flip();
}

static void measure(unsigned desc) { ram[0xf2] = rb(0x22, desc); ram[0xf3] = rb(0x22, desc + 1); }
static void place(unsigned x, unsigned y) { SU(0xd8, x); SU(0xda, y); }

/* 26:7FCB: four descriptors that take turns. */
static void cycle(void)
{
    static const uint16_t ring[4] = {0x8b2c, 0x8a1e, 0x8db1, 0x83c5};
    for (unsigned i = 0; i < 4; ++i)
        if (U(0xd6) == ring[i]) { SU(0xd6, ring[(i + 1) & 3]); return; }
}

static unsigned script;

/* 26:6E11: the step list of the current script frame. */
static unsigned sequence(void)
{
    unsigned f = ram[FRAME];
    if (is(ALIVE)) {
        if (script == 0x9bd1 && (ram[0x29f] & (1 << ch()))) return rw(0x2b, 0x9bd3 + 2 * f);
        return rw(0x2b, script + 2 * f);
    }
    for (unsigned p = 0x9e0c; p < 0x9e0c + 4 * 32; p += 4)
        if (rw(0x2b, p) == script) return rw(0x2b, rw(0x2b, p + 2) + 2 * f);
    return 0;
}

/* 26:6E38: after the last step of a frame. */
static void sequence_end(void)
{
    if (!is(ALIVE)) return;
    if (script == 0x9bcf) ram[0x2a4] &= ~(0x80 >> ch());
    unsigned f = ram[FRAME];
    if (script == 0x9bc3) { if (f == 6) ram[FRAME] = 0; return; }
    if (script == 0x9db0) { if (f == 7) ram[FRAME] = 0; return; }
    if (script == 0x9d59) { if (f == 0x0a) ram[FRAME] = 0; return; }
    ram[FRAME] = 0;
}

/* 26:755D: extra sprites from a bank 2E list. */
static void extra_parts(unsigned list)
{
    for (unsigned n = rb(0x2e, list++); n; --n, list += 3) {
        unsigned desc = U(0xd6);
        measure(desc);
        unsigned f = part_flip();
        unsigned y = U(0xf6) + sbyte(rb(0x2e, list + 2));
        unsigned dx = rw(0x2e, list);
        if (f & 1) dx = -dx - ram[0xf2];
        unsigned x = U(0xf4) + ram[HOT_X] + dx;
        cycle();
        place(x, y);
        world_sprite(LAYER_ENEMIES, U(0xd6), x, y, f);
        enemy_touch(ram[0xf2], ram[0xf3]);
    }
}

static unsigned part_key(void) { return (ram[0xf0] & 1 ? ram[0xd3] : ram[0xd2]) & 0x1f; }

/* 26:74B4: one attached sprite from 2E:861D (00D2) or 2E:8238 (00D3). */
static int attachment(unsigned table)
{
    unsigned n = rb(0x2e, table), p = table + 1;
    for (; n; --n, p += 5) {
        unsigned filter = rw(0x2e, p + 1);
        if (filter != 0x000f && filter != U(DESC)) continue;
        if (part_key() != rb(0x2e, p)) continue;
        unsigned q = rw(0x2e, p + 3) + 5 * part();
        set_part(rb(0x2e, q));
        unsigned desc = rw(0x2e, q + 1);
        SU(0xd6, desc);
        unsigned dx = rb(0x2e, q + 3), dy = rb(0x2e, q + 4);
        measure(desc);
        unsigned y = U(0xf6) + sbyte(dy);
        if (flip()) dx = (uint8_t)(-dx - ram[0xf2]);
        unsigned x = U(0xf4) + ram[HOT_X] + sbyte(dx);
        unsigned f = part_flip();
        place(x, y);
        world_sprite(LAYER_ENEMIES, desc, x, y, f);
        unsigned key = ram[0xf0] & 1 ? ram[0xd3] : ram[0xd2];
        if (!(key & 0x80)) ram[0xf2] = 0;
        enemy_touch(ram[0xf2], ram[0xf3]);
        /* 26:7530 */
        if (!(ram[FLAGS] & 0x40)) {
            unsigned m = rb(0x2e, 0x84c3), r = 0x84c4;
            for (; m; --m, r += 7)
                if (part_key() == rb(0x2e, r) && rw(0x2e, r + 3) == U(0xd6)) {
                    SU(0xd6, rw(0x2e, r + 1));
                    extra_parts(rw(0x2e, r + 5));
                    break;
                }
        }
        /* 26:7592 */
        if (!(ram[MOTION] & 0x80)) {
            unsigned m = rb(0x2e, 0x801d), r = 0x801e;
            for (; m; --m, r += 4)
                if (rb(0x2e, r + 1) == ram[LEVEL] && part_key() == rb(0x2e, r)) {
                    extra_parts(rw(0x2e, r + 2));
                    break;
                }
        }
        return 1;
    }
    return 0;
}

/* 26:749E */
static void attachments(void)
{
    if (!is(ALIVE)) return;
    if (attachment(0x861d)) {
        ram[0xf0] |= 1;
        attachment(0x8238);
    }
    ram[0xf0] &= ~1;
}

/* 26:7931 */
static void sub_end(void) { ram[0x29e] |= busy_bit[ch()]; sub_reset(); }

/* 26:79EC / 26:79E7: level parts at the sub-object position. */
static void sub_level_parts(unsigned table)
{
    unsigned n = rb(0x2e, table), p = table + 1;
    for (; n; --n, p += 3) {
        if (rb(0x2e, p) != ram[LEVEL]) continue;
        unsigned list = rw(0x2e, p + 1);
        for (unsigned m = rb(0x2e, list++); m; --m, list += 3) {
            cycle();
            unsigned f = sub_flip();
            world_sprite(LAYER_ENEMIES, U(0xd6), U(0xd8) + rw(0x2e, list), U(0xda) + sbyte(rb(0x2e, list + 2)), f);
        }
        return;
    }
}

/* 26:7A2E */
static void sub_descriptor_parts(void)
{
    unsigned n = rb(0x2e, 0x8e0f), p = 0x8e10;
    for (; n; --n, p += 5) {
        if (rw(0x2e, p + 1) != U(0xd6) || rb(0x2e, p) != ram[LEVEL]) continue;
        unsigned list = rw(0x2e, p + 3);
        for (unsigned m = rb(0x2e, list++); m; --m, list += 4) {
            unsigned dx = rw(0x2e, list), dy = rb(0x2e, list + 2);
            unsigned desc = rw(0x2e, 0x8880 + 2 * rb(0x2e, list + 3));
            SU(0xd6, desc);
            measure(desc);
            unsigned f = sub_flip();
            if (f & 1) dx = -dx - ram[0xf2];
            unsigned x = U(0xf4) + ram[HOT_X] + dx, y = U(0xda) + sbyte(dy);
            f = sub_flip();
            place(x, y);
            world_sprite(LAYER_ENEMIES, desc, x, y, f);
            enemy_touch(ram[0xf2], ram[0xf3]);
        }
        return;
    }
}

/* 26:7C13: the sub-object program for this sprite and frame. */
static int sub_program(unsigned *x, unsigned *y, unsigned *steps)
{
    unsigned n = rb(0x2e, 0x87db), p = 0x87dc;
    for (; n; --n, p += 5) {
        unsigned level = rb(0x2e, p);
        if (rw(0x2e, p + 1) != U(DESC) || (level != 0x0f && level != ram[LEVEL])) continue;
        unsigned r = rw(0x2e, p + 3) + 6 * ram[SUB_FRAME];
        *x = rw(0x2e, r); *y = rw(0x2e, r + 2); *steps = rw(0x2e, r + 4);
        return 1;
    }
    return 0;
}

/* 26:7823 */
static void sub_run(void)
{
    for (;;) {
        unsigned c;
        ram[0x2a4] |= 0x10 >> ch();
        ram[CHANNEL] = c = enemy() % 3;
        unsigned x, y, steps, t = ram[SUB_TIMER];
        int run = 1;
        if (t) {
            ram[SUB_TIMER] = --t;
            if (t) run = 0;
            else set_sub_step(sub_step() + 1);
        }
        if (!sub_program(&x, &y, &steps)) return;
        while (run) {
            t = rb(0x2e, steps + 5 * sub_step());
            if (t != 0xff) { ram[SUB_TIMER] = t; break; }
            /* 26:7ABC */
            set_sub_step(0);
            ram[SUB_FRAME]++;
            unsigned d = U(DESC), f = ram[SUB_FRAME];
            if (d == 0x81b3) { if (f == 6) sub_end(); }
            else if (d == 0x868b) { if (f == 1) sub_end(); }
            else if (f > 1) ram[SUB_FRAME] = 1;
            if (ram[0x29e] & busy_bit[c]) return;
            if (!sub_program(&x, &y, &steps)) return;
        }
        /* 26:783D */
        unsigned q = steps + 5 * sub_step() + 1;
        ram[SUB_FLAGS] = rb(0x2e, q);
        unsigned desc = rw(0x2e, 0x883c + 2 * rb(0x2e, q + 1));
        SU(0xd6, desc);
        unsigned sx = rb(0x2e, q + 2), sy = rb(0x2e, q + 3);
        measure(desc);
        y = U(0xf6) + sweep(SUB_FLAGS, 2, SUB_MOTION, y_dir(), SUB_Y, sy) + y;
        x += sweep(SUB_FLAGS, 1, SUB_MOTION, x_dir(), SUB_X, sx);
        if (flip()) x = -x - ram[0xf2];
        x += U(0xf4) + ram[HOT_X];
        unsigned f = sub_flip();
        place(x, y);
        if ((uint16_t)y > (uint16_t)(U(0xf6) + 0x64)) sub_end();
        else if (!(ram[SUB_MOTION] & 0x80) || c == 1) world_sprite(LAYER_ENEMIES, desc, x, y, f);
        enemy_touch(ram[0xf2], ram[0xf3]);
        if ((ram[SUB_FLAGS] & 0x40) && !(ram[SUB_MOTION] & 0x80)) {
            sub_level_parts(0x8d2f);
            sub_descriptor_parts();
        }
        if (ram[SUB_FLAGS] & 0x80) {
            if (U(DESC) == 0x83ac) {
                /* 26:78A4 */
                unsigned px = U(0xf4) - ram[SUB_X] - 4, py = U(0xda);
                place(px, py);
                world_sprite(LAYER_ENEMIES, U(0xd6), px, py, 1);
                enemy_touch(ram[0xf2], ram[0xf3]);
            }
            return;
        }
        if (c == 1) {
            if (ram[SUB_FLAGS] & 0x40) sub_level_parts(0x8d4f);
            ram[INDEX] = 0;
            return;
        }
        /* The cartridge continues with entry 1 on channel 1. */
        ram[INDEX] = 1;
    }
}

/* 26:7774: start or continue the sub-object near the player. */
static void sub_objects(void)
{
    if (!is(ALIVE)) return;
    unsigned n = rb(0x2e, 0x8000), p = 0x8001;
    /* 26:7785 reads a descriptor word and two range bytes. */
    for (; n; --n, p += 4)
        if (rw(0x2e, p) == U(DESC)) break;
    if (!n) return;
    /* 26:778B loads the descriptor into rr2, overwriting the table's
     * upper-range byte in r3. 26:779E therefore subtracts the descriptor's
     * low byte; only the lower-range byte survives in r7. */
    unsigned up = U(DESC) & 0xff, down = rb(0x2e, p + 3);
    unsigned x = U(0xf4), y = U(0xf6), px = U(0xfc), py = U(0xfe);
    int near = py >= (uint16_t)(y - up) && py <= (uint16_t)(y + down) &&
               px >= (uint16_t)(x - 0x96) && px <= (uint16_t)(x + 0x96);
    if (!(near && (ram[FLAGS] & 0x20)) && !(ram[0x2a4] & (0x10 >> ch()))) return;
    if (ram[0x29e] & busy_bit[ch()]) return;
    sub_run();
}

/* 26:7126: the player's attack hits the enemy. */
static void stomp(void)
{
    if (!is(ALIVE)) return;
    unsigned x = U(0xf4), y = U(0xf6), px = U(0xfc), py = U(0xfe);
    unsigned right = (uint16_t)(x + ram[0xd4]), bottom = (uint16_t)(y + ram[0xd5]);
    int hx = (uint16_t)(px - 0xc) < x ? (uint16_t)(px + 0xc) > x
                                      : (uint16_t)(px + 0xc) < right || (uint16_t)(px - 0xc) < right;
    if (!hx) return;
    int hy = (uint16_t)(py - 0xa) < y ? (uint16_t)(py + 0x14) > y
                                      : (uint16_t)(py + 0xa) < bottom || (uint16_t)(py - 0xa) < bottom;
    if (!hy || !(ram[0xed] & 0x20)) return;
    unsigned d = U(DESC), c = ch();
    if (d == 0x81b8 || d == 0x8d7f || d == 0x8b81 || d == 0x8dd9) {
        /* 26:7256: armoured enemies take two hits. */
        if (!(ram[0x29f] & (1 << c))) {
            ram[0x29f] |= 1 << c;
            channel_clear();
            ram[Y_OFF] = 0;
            return;
        }
        if (!(ram[0x29f] & (8 << c))) return;
        ram[0x29f] &= ~(1 << c);
    }
    /* 26:7319 */
    unmark(ALIVE);
    channel_clear();
    sound(0x88);
    enemy_score(1);
}

/* 26:6B03: advance the enemy's script and draw it. */
static void enemy_step(void)
{
    unsigned c = ch();
    ram[0xf0] |= 0x10 >> c;
    unsigned t = ram[TIMER], p;
    int load = 1;
    if (t) {
        ram[TIMER] = --t;
        if (t) load = 0;
        else {
            if (ram[0x29f] & (1 << c)) ram[0x29f] |= 8 << c;
            set_step(step() + 1);
        }
    }
    while (load) {
        p = sequence();
        if (!p) return;
        t = rb(0x2b, p + 9 * step());
        if (t != 0xff) { ram[TIMER] = t; break; }
        set_step(0);
        ram[FRAME]++;
        sequence_end();
    }
    p = sequence() + 9 * step() + 1;
    unsigned flags = rb(0x2b, p);
    ram[FLAGS] = flags;
    if (flags & 8) mark(GONE);
    ram[0xd2] = rb(0x2b, p + 1);
    ram[0xd3] = rb(0x2b, p + 2);
    if (ram[0xd3] & 0x20) ram[0x29e] &= ~busy_bit[c];
    unsigned desc = rw(0x2b, 0x8f4c + 2 * rb(0x2b, p + 3));
    SU(DESC, desc);
    ram[HOT_X] = rb(0x2b, p + 4);
    unsigned hot_y = rb(0x2b, p + 5), sx = rb(0x2b, p + 6), sy = rb(0x2b, p + 7);
    SU(0xf6, U(0xf6) + sweep(FLAGS, 2, MOTION, y_dir(), Y_OFF, sy));
    SU(0xf4, U(0xf4) + sweep(FLAGS, 1, MOTION, x_dir(), X_OFF, sx));
    unsigned w = rb(0x22, desc), h = rb(0x22, desc + 1);
    ram[0xf2] = ram[0xd4] = w;
    ram[0xf3] = ram[0xd5] = h;
    if (ram[FLAGS] & 4) ram[HOT_X] = (uint8_t)(w - ram[HOT_X]);
    SU(0xf4, U(0xf4) - ram[HOT_X]);
    SU(0xf6, U(0xf6) - hot_y);
    place(U(0xf4), U(0xf6));
    world_sprite(LAYER_ENEMIES, desc, U(0xf4), U(0xf6), flip());
    if ((ram[0x29f] & (1 << c)) && !(ram[0x29f] & (8 << c))) ram[0xf2] = 0;
    if (!is(ALIVE)) ram[0xf2] = 0;
    enemy_touch(ram[0xf2], ram[0xf3]);
    if (is(GONE)) channel_reset();
}

/* 26:6AE9 */
static void run_enemy(unsigned index)
{
    ram[INDEX] = index;
    unsigned c = index % 3;
    ram[CHANNEL] = c;
    if (ram[0x2a1 + c] != index) channel_reset();
    ram[0x2a1 + c] = index;
    /* 26:6A4E */
    unsigned p = rw(0x2b, 0x94aa + 2 * ram[LEVEL]) + 1 + 5 * index;
    unsigned type = rb(0x2b, p);
    SU(0xf6, rw(0x2b, p + 1));
    SU(0xf4, rw(0x2b, p + 3));
    script = rw(0x2b, 0x94c2 + 2 * type);
    if (script == 0x9bcf && !(ram[0x2a4] & (0x80 >> c))) {
        /* 26:6A8D: waits until the player comes within reach. */
        unsigned x = U(0xf4), px = U(0xfc);
        if (px < (uint16_t)(x - 0x78) || px > (uint16_t)(x + 0x28)) return;
        ram[0x2a4] |= 0x80 >> c;
    }
    enemy_step();
}

/* 26:609C */
static void process(void)
{
    unsigned i;
    for (i = 0; i < 5 * 8; ++i)
        if (!(ram[PENDING + (i >> 3)] & (1 << (i & 7)))) break;
    if (i == 5 * 8) return;
    run_enemy(i);
    attachments();
    sub_objects();
    stomp();
    mark(PENDING);
}

void enemies_start(void)
{
    /* 26:6016 copies 2B:8000-8035 to 027C-02B1. */
    for (unsigned i = 0; i < 0x36; ++i) ram[0x27c + i] = rb(0x2b, 0x8000 + i);
}

/* 26:6083, after 26:602E has cleared 00F0 and 0282 (boss.c). */
void enemies_normal(void)
{
    for (unsigned i = 0; i < 5; ++i) ram[PENDING + i] = rb(0x2b, 0x8031 + i);
    /* 26:69E6: mark the entries near the camera. */
    unsigned p = rw(0x2b, 0x94aa + 2 * ram[LEVEL]), n = rb(0x2b, p++);
    for (unsigned k = 0; k < n; ++k, p += 5) {
        ram[INDEX] = k;
        unsigned y = rw(0x2b, p + 1), x = rw(0x2b, p + 3);
        SU(0xf6, y); SU(0xf4, x);
        unsigned left = U(0xf8), top = U(0xfa);
        left = left <= 0xc8 ? 0 : left - 0x64;
        top = top <= 0xa0 ? 0 : top - 0x64;
        int in = x >= left && x <= (uint16_t)(U(0xf8) + 0x12c) && y <= (uint16_t)(U(0xfa) + 0x12c) &&
                 y >= top;
        if (in) { if (!is(GONE)) unmark(PENDING); }
        else if (!is(ALIVE)) mark(GONE);
    }
    for (unsigned i = 0; i < 3; ++i) process();
    for (unsigned c = 0; c < 3; ++c)
        if (!(ram[0xf0] & (0x10 >> c))) { ram[CHANNEL] = c; channel_reset(); }
}
