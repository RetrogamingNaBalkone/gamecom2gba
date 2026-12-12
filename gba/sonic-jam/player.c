/* Player engine reimplemented from banks 23 and 29 of the cartridge.
 *
 * The routines keep the original RAM layout (player.h) so their state can be
 * compared with Tigerbyte captures byte for byte. Each function names the
 * cartridge routine it follows. Addresses are bank:CPU address.
 *
 * 00DF action, 00E0 character, 00E1/00E2 sign-magnitude X/Y velocity with
 * bit 6 "first tick of a frame only", 00E3/00E4 signed X/Y adjustments,
 * 00E6/00E7 tick and frame, 00E8/00E9 LCD position, 00EA/00EB held and new
 * input, 00EC state (0 surface, 2 facing left, 3 airborne, 4 moving left),
 * 00EE ground segment class in bits 0-2, F8-FF camera and player words.
 */
#include "player.h"
#include "sonic.h"
#include "audio.h"
#include "video.h"
#include "enemies.h"
#include "objects.h"

enum {
    LEVEL = 0xde, ACTION = 0xdf, CHARACTER = 0xe0, VX = 0xe1, VY = 0xe2, DX = 0xe3, DY = 0xe4,
    SLOPE = 0xe5, TICK = 0xe6, FRAME = 0xe7, SX = 0xe8, SY = 0xe9, HELD = 0xea, PRESSED = 0xeb,
    STATE = 0xec, ACTION_FLAGS = 0xed, GROUND = 0xee, AIR = 0xef,
    F0 = 0xf0, F1 = 0xf1, F2 = 0xf2, F3 = 0xf3, F4 = 0xf4, F5 = 0xf5, F6 = 0xf6, F7 = 0xf7,
    CAM_X = 0xf8, CAM_Y = 0xfa, PX = 0xfc, PY = 0xfe
};

static int W(unsigned a) { return (int16_t)(ram[a] << 8 | ram[a + 1]); }
static void SW(unsigned a, int v) { ram[a] = (uint8_t)(v >> 8); ram[a + 1] = (uint8_t)v; }
static int S8(unsigned a) { return (int8_t)ram[a]; }
static int s8(int v) { return (int8_t)v; }
static int s16(int v) { return (int16_t)v; }
/* Sign-magnitude byte with five magnitude bits. */
static int velocity(unsigned v) { return v & 0x80 ? -(int)(v & 0x1f) : (int)(v & 0x1f); }
static unsigned descriptor(void) { return 0x8630 + 13 * ram[LEVEL]; }

/* 23:65AC sets the action; 23:65B0 keeps the frame. */
static void set_action(int reset)
{
    if (reset) ram[FRAME] = ram[TICK] = 0;
    unsigned c = ram[CHARACTER];
    unsigned table = c & 2 ? 0x86f0 : c & 1 ? 0x8a0c : 0x8000;
    unsigned p = rw(0x27, table + 2 * ram[ACTION]);
    SW(0x22d, p);
    unsigned flags = rb(0x27, p + 1);
    if ((flags & 0x10) && !(ram[ACTION_FLAGS] & 0x10)) flags &= ~0x10;
    ram[ACTION_FLAGS] = flags;
    SW(0x22b, rw(0x27, p + 2));
    SW(0x229, rw(0x27, p + 4));
    SW(0x227, rw(0x27, p + 6));
}

static void set(unsigned action) { ram[ACTION] = action; set_action(1); }
static void pose_offset(int *x, int *y);

/* 20:488A: dispatch a cartridge effect to the native mixer. */
static void sound(unsigned id) { sonic_sound(id); }

static const int8_t *loop_offset(unsigned pos);
static void platforms_start(void);
static void collision_start(void);
static uint32_t cached_banks[0x20000 / 4] EWRAM;

void player_start(void)
{
    if (cart_banks != (const uint8_t *)cached_banks) {
        const uint32_t *source = (const uint32_t *)cart_banks;
        for (unsigned i = 0; i < COUNT(cached_banks); ++i) cached_banks[i] = source[i];
        /* The audio IRQ may read cart_banks during this copy. Publish only
         * after every EWRAM store; ARM7 needs no additional CPU barrier. */
        __asm__ volatile("" ::: "memory");
        cart_banks = (const uint8_t *)cached_banks;
    }
    collision_start();
    loop_offset(0);
    /* 29:69FE */
    for (unsigned i = 0; i < 8; ++i) ram[0x2b8 + i] = 0xff;
    unsigned d = descriptor(), bank = rb(0x27, d), terrain = rw(0x27, d + 1);
    SW(0x235, rw(bank, terrain) - 0xc8);
    ram[0x2b6] = ram[0x2c5] = ram[0x2c6] = 0;
    SW(0x233, 0); SW(0x25a, 0); SW(0x241, 0); SW(0x239, 0);
    ram[0x20a] = 0;
    ram[SX] = 0x64; ram[SY] = 0x56;
    enemies_start();
    objects_start();
    platforms_start();
    ram[ACTION] = 0;
    set_action(1);
    ram[STATE] = 0;
    ram[ACTION_FLAGS] |= 0x10;
    ram[VX] = ram[VY] = ram[DX] = ram[DY] = ram[SLOPE] = ram[AIR] = 0;
    ram[HELD] = ram[PRESSED] = ram[0xdd] = 0;
    ram[0x2c1] = 0x28;
    for (unsigned a = 0x2c8; a < 0x380; ++a) ram[a] = 0;
    /* 29:6A85: one state byte per placed object, from 29:6BB6. */
    unsigned objects = rw(0x27, d + 5), groups = rb(0x27, objects), placed = 0;
    for (unsigned g = 0; g < groups; ++g) placed += rb(0x27, rw(0x27, objects + 1 + 6 * g) + 4);
    unsigned initial = rw(0x29, 0x6bb6 + 2 * ram[LEVEL]);
    for (unsigned i = 0; i < (placed & 0xff); ++i) ram[0x2c8 + i] = rb(0x29, initial + i);
    /* 29:6AC5: the first checkpoint whose 02C4 bit is set, else the start. */
    unsigned list = rw(0x29, 0x6b0e + 2 * ram[LEVEL]);
    unsigned count = rb(0x29, list), entry = list + 1, bit = 1, chosen = entry;
    for (unsigned i = 0, p = entry + 4; i < count; ++i, p += 4, bit <<= 1)
        if (ram[0x2c4] & bit) { chosen = p; break; }
    int x = rw(0x29, chosen), y = rw(0x29, chosen + 2);
    SW(CAM_X, x - 0x78); SW(PX, x - 0x78 + 0x64);
    SW(CAM_Y, y - 0x32); SW(PY, y - 0x32 + 0x64);
    /* 24:6399: clock, placed rings and the lost-ring timer. */
    ram[0x244] = ram[0x20e] = ram[0x20f] = 0;
    for (unsigned a = 0x25e; a < 0x272; ++a) ram[a] = 0xff;
    ram[0x27a] = 0;
}

/* 23:6000. Game.com bits: 0 up, 1 down, 2 left, 3 right, 7 A. */
static void decode_input(unsigned keys)
{
    unsigned bits = (keys & KEY_UP ? 1 : 0) | (keys & KEY_DOWN ? 2 : 0) | (keys & KEY_LEFT ? 4 : 0) |
                    (keys & KEY_RIGHT ? 8 : 0) | (keys & (KEY_A | KEY_B) ? 0x80 : 0);
    ram[PRESSED] = bits & ~ram[HELD];
    ram[HELD] = bits;
    if (ram[0x20a] & 2) ram[PRESSED] = ram[HELD] = 0;
}

/* 23:6028 */
static void animate(void)
{
    ram[TICK]++;
    unsigned frame = (uint16_t)W(0x22b) + 5 * ram[FRAME];
    if (rb(0x27, frame + 4) >= ram[TICK]) return;
    ram[FRAME]++;
    ram[TICK] = 0;
    if (ram[FRAME] > rb(0x27, (uint16_t)W(0x22d))) ram[PRESSED] |= 0x10;
}

/* 23:60D7: the action's input transitions, then the entry effects. */
static void transitions(void)
{
    unsigned p = (uint16_t)W(0x227), n = rb(0x27, p++);
    for (;; ++p) {
        unsigned need = rb(0x27, p++), have = ram[HELD];
        if (need & 0x40) { have = ram[PRESSED]; need &= ~0x40; }
        int match;
        if (!need) match = have == 0;
        else {
            if (need & 0x20) have = ~have & 0x8f;
            match = (have & need) != 0;
        }
        if (match) {
            unsigned next = rb(0x27, p);
            if (next == 0x21 && !(ram[CHARACTER] & 2) && !(ram[0x20a] & 1)) match = 0;
            if (match) {
                for (;;) {
                    if (ram[ACTION] == 6) ram[GROUND] |= 0x80;
                    ram[ACTION] = next;
                    set_action(1);
                    if (ram[ACTION] == 0x21 && ram[0x2b7] > 0x50) { next = 0x22; continue; }
                    /* 23:6136: a new flight stroke cancels jump velocity. */
                    if (ram[ACTION] == 0x21) { ram[VY] = 0; ram[DY] = 0xef; }
                    break;
                }
                break;
            }
        }
        if (--n == 0) { ram[GROUND] &= ~0x80; return; }
    }
    /* 23:613B compares the action eight times with @rr4 without advancing
     * rr4, so of the list at 23:6218 (13 0B 02 13 0A 15 24 1F) only action
     * 13 skips the rest. */
    if (ram[ACTION] == rb(0x23, 0x6218)) { ram[GROUND] &= ~0x80; return; }
    if (ram[ACTION] == 6) {
        if (!(ram[GROUND] & 0x80)) sound(0x83);
        ram[GROUND] &= ~0x80;
        return;
    }
    if (ram[ACTION] == 7) {
        sound(0x89);
        if (ram[STATE] & 8) { ram[ACTION] = 8; set_action(0); }
        ram[STATE] |= 8;
        while (ram[STATE] & 1) {
            ram[STATE] &= ~1;
            if (ram[0x23c] & 1) { ram[ACTION] = 8; set_action(0); ram[STATE] |= 8; }
        }
    }
    if (ram[ACTION] == 8) ram[STATE] |= 8;
    if (!(ram[STATE] & 1) || !(ram[0x23c] & 1)) {
        if (ram[HELD] & 8) ram[STATE] &= ~4;
        else if (ram[HELD] & 4) ram[STATE] |= 4;
    }
    ram[GROUND] &= ~0x80;
}

/* 29:6850, 29:6860, 29:6871, 29:68C2 */
static void decay(void)
{
    unsigned m = ram[VX] & 0x1f;
    if (m) ram[VX] = (ram[VX] & 0xc0) | (m - 1);
}
static void decay_air(void)
{
    int m = ram[VX] & 0x1f;
    if (m > 4) ram[VX] = (ram[VX] & 0xc0) | (m - 1);
}
static void accelerate(void)
{
    if (ram[GROUND] & 7) return;
    unsigned m = ram[VX] & 0x1f;
    if (ram[0x2b6] & 0x40) m++;
    m++;
    if ((ram[GROUND] & 0x20) && s8(m) >= 0x1e) m = 0x1d;
    ram[VX] = (ram[VX] & 0xc0) | (uint8_t)m;
}
static void settle(void)
{
    if (ram[STATE] & 8) return;
    if (!s8(velocity(ram[VX]) + ram[DX])) return;
    if (ram[STATE] & 0x10) ram[DX]++;
    else ram[DX]--;
}

static int normal_stride(void)
{
    if (ram[STATE] & 0x0b) return 0;
    return ram[ACTION] == 1 || ram[ACTION] == 0x1a || ram[ACTION] == 2;
}

/* A released pad coasts farther than a deliberate reversal. Keep the
 * cartridge skid pose and sound at full speed, but let the player leave
 * the skid after its first two moving frames. */
static void brake_stride(int reverse)
{
    if (!normal_stride()) { decay(); return; }
    int speed = (ram[VX] & 31) - (reverse ? 8 : 5);
    if (reverse && speed > 8) speed = 8;
    ram[VX] = (ram[VX] & 0xc0) | (speed > 0 ? speed : 0);
    if (reverse) ram[SLOPE] = 0;
}

/* 29:676A: the frame's velocity pair from the action record. */
static void frame_velocity(void)
{
    /* With no momentum left, face the requested direction before the
     * direction test, including the first input away from a boundary. */
    int skid_done = ram[ACTION] == 0xb && !(ram[STATE] & 0x0b) && (ram[VX] & 31) <= 2;
    if (skid_done || (normal_stride() && !(ram[GROUND] & 7) &&
                      !(ram[VX] & 31) && !(ram[SLOPE] & 0xfc) &&
                      (ram[HELD] & 0x0c) && !!(ram[HELD] & 4) != !!(ram[STATE] & 0x10))) {
        ram[SLOPE] = 0;
        ram[VX] = ram[HELD] & 4 ? 0x80 : 0;
        ram[STATE] &= ~0x14;
        if (ram[HELD] & 4) ram[STATE] |= 0x14;
        set(1);
    }
    for (;;) {
        unsigned q = (uint16_t)W(0x229) + 2 * ram[FRAME];
        unsigned vx = rb(0x27, q), vy = rb(0x27, q + 1);
        int apply = 1;
        if (!(ram[STATE] & 2) && (ram[STATE] & 1) && ram[0x23c] == 1) {
            /* 29:6737: on the corkscrew, holding left or right slows down. */
            if (ram[HELD] & 0x0c) { decay(); decay(); settle(); }
            apply = 0;
            goto vertical;
        }
        /* On other tracks (00EC bit 0) the ground rules apply from 29:67A6. */
        if (!(ram[STATE] & 2) && ((ram[STATE] & 1) || ram[ACTION] < 0x28)) {
            if ((ram[STATE] & 8) && !(ram[STATE] & 1)) {
                if (!(ram[0x2b6] & 0x40)) decay();
                if (ram[ACTION] != 7 && ram[ACTION] != 8) {
                    ram[VX] &= ~0x40;
                    decay_air();
                    ram[DX] = 0;
                    return;
                }
            } else if (ram[ACTION] == 0xb || ram[ACTION] == 9 || ram[ACTION] == 0x26) {
                goto take;
            }
            /* 29:67B5 */
            if (!(ram[HELD] & 0x0c)) { brake_stride(0); apply = 0; goto vertical; }
            unsigned dir = ram[STATE] & 0x14;
            int against = dir == 0 || dir == 0x14 ? (ram[STATE] & 4) != 0 : (ram[STATE] & 0x10) != 0;
            if (against && !(ram[HELD] & 8)) goto forward;
            if (!against && (ram[HELD] & 8)) goto forward;
            if ((ram[PRESSED] & 0x0c) && !(ram[GROUND] & 7) &&
                (ram[ACTION] == 2 || (normal_stride() && (ram[VX] & 31) >= 16))) {
                ram[ACTION] = 0xb;
                set_action(1);
                ram[STATE] = (ram[STATE] & ~4) | (ram[STATE] & 0x10 ? 4 : 0);
                sound(0x81);
                continue;
            }
            brake_stride(1);
            settle();
            apply = 0;
            goto vertical;
forward:
            if (ram[ACTION] == 1 || ram[ACTION] == 0x1a) accelerate();
        }
take:
        if (apply) {
            if (vx == 0xfe) goto launch;
            if (vx == 0xff) ram[VX] &= ~0x40;
            else if ((vx & 0x20) || (vx & 0x1f) >= (ram[VX] & 0x1f)) {
                ram[VX] = vx;
                if (ram[STATE] & 0x10) ram[VX] ^= 0x80;
            }
        }
vertical:
        if (vy == 0xfe) goto launch;
        if (vy == 0xff) ram[VY] &= ~0x40;
        else ram[VY] = vy;
        ram[DX] = 0;
        return;
launch:
        /* 29:6897: jump velocity from the ground segment class. */
        {
            unsigned t = 0x68b2 + 2 * (ram[GROUND] & 7);
            vx = rb(0x29, t); vy = rb(0x29, t + 1);
            ram[DY] = 0xfe;
            if (vx == 0xff) ram[VX] &= ~0x40;
            else ram[VX] = vx;
            apply = 0;
            goto vertical;
        }
    }
}

/* Only assist active walking/running in the direction of travel. */
static int running_with_pad(int left)
{
    if (!normal_stride()) return 0;
    if ((ram[HELD] & 0x0c) != (left ? 4 : 8)) return 0;
    return !(ram[VX] & 0x1f) || !!(ram[VX] & 0x80) == left;
}

/* Port adjustment after the cartridge's slope update. The two low bits
 * count ticks within a grade's period. Keep the limited force in SLOPE
 * itself so releasing the pad cannot expose a hidden backlog of drag. */
static void slope_walk(int previous_force)
{
    unsigned ground = ram[GROUND] & 7;
    if (!ground) {
        /* GROUND lags the terrain scan by one step. Lose opposing drag
         * on the flat crest before this step can enter a descent. */
        if (previous_force && running_with_pad(previous_force > 0)) ram[SLOPE] = 0;
        return;
    }
    if (ground == 4) return;
    int left = ground > 4; /* direction uphill */
    if (running_with_pad(!left)) {
        /* From the first downhill tick, gain one pixel per tick up to
         * three. Store only this boost, so the normal coast on flat
         * ground cannot exceed 31 + 3 or revive the previous hill's drag. */
        int boost = left ? previous_force : -previous_force;
        if (boost < 0) boost = 0;
        if (boost < 3) ++boost;
        else boost = 3;
        ram[SLOPE] = (left ? boost : -boost) * 4;
        return;
    }
    unsigned grade = left ? 8 - ground : ground;
    unsigned phase = ram[SLOPE] & 3;
    unsigned speed = ram[VX] & 0x1f;
    int force = s8(ram[SLOPE]) >> 2;
    if (!running_with_pad(left)) return;
    if (speed < 12 && (grade == 1 || !phase)) {
        ++speed;
        ram[VX] = (ram[VX] & 0x40) | (left ? 0x80 : 0) | speed;
    }
    int limit = speed / 2;
    if (limit > (int)grade * 2) limit = grade * 2;
    if (left ? force > limit : force < -limit)
        ram[SLOPE] = (left ? limit : -limit) * 4 + (int)phase;
}

/* 29:68DF: slope acceleration on the ground. */
static void slope_accel(void)
{
    if (ram[STATE] & 8) { ram[SLOPE] = 0; return; }
    int previous_force = s8(ram[SLOPE]) >> 2;
    unsigned period = rb(0x29, 0x6978 + (ram[GROUND] & 7));
    if (period == 0xff) {
        if (!(ram[SLOPE] & 0xfc)) { ram[SLOPE] = 0; return; }
        ram[SLOPE] += ram[SLOPE] & 0x80 ? 2 : -2;
    }
    unsigned phase = ((ram[SLOPE] & 3) + 1) & 3;
    ram[SLOPE] = (ram[SLOPE] & 0xfc) | phase;
    if (phase >= period) {
        ram[SLOPE] &= 0xfc;
        int up;
        if (ram[GROUND] == 4) up = W(0x239) > 0x96;
        else up = (ram[GROUND] & 4) != 0;
        if (up) {
            if (ram[GROUND] != 4 && (ram[SLOPE] & 0x80)) ram[SLOPE] = 0;
            if ((ram[SLOPE] & 0xfc) != 0x7c) ram[SLOPE] += 4;
        } else {
            if (ram[GROUND] != 4 && !(ram[SLOPE] & 0x80)) ram[SLOPE] = 0;
            if ((ram[SLOPE] & 0xfc) != 0x80 && (ram[GROUND] & 7)) ram[SLOPE] -= 4;
        }
    }
    slope_walk(previous_force);
    ram[DX] += s8(ram[SLOPE]) >> 2;
}

/* 29:6980: steering and gravity in the air. */
static void air_control(void)
{
    if (!(ram[STATE] & 8)) { ram[AIR] = ram[DY] = 0; return; }
    if (ram[HELD] & 0x0c) {
        if (ram[PRESSED] & 0x0c) ram[AIR] &= 0xf0;
        ram[AIR]++;
        if ((ram[AIR] & 15) == 1) {
            unsigned speed = ram[AIR] & 0xf0;
            if (ram[HELD] & 8) { if (speed != 0x70) speed += 0x10; }
            else if (speed != 0x80) speed -= 0x10;
            ram[AIR] = (uint8_t)speed;
        }
    }
    int push = s8(ram[AIR]) >> 4;
    if (ram[ACTION] != 0x24 && ram[ACTION] >= 0x21) {
        /* 29:69E4: flight/glide actions have gentler gravity. The higher
         * action group falls at a fixed step instead of taking air input. */
        if (ram[ACTION] >= 0x28) { ram[DY] = 2; return; }
        if (S8(DY) <= 0x0c) ram[DY] += 2;
        ram[DX] += push;
        return;
    }
    ram[DX] += push;
    if (S8(DY) < 0x5c) {
        if (ram[GROUND] & 0x20) ram[DY]--;
        ram[DY] += 8;
    } else ram[DY] = 0x64; /* 29:69E0: clamp, not retain the previous step. */
}

/* 29:6724 */
static void velocities(void)
{
    frame_velocity();
    if (ram[STATE] & 2) return;
    slope_accel();
    air_control();
    if (ram[GROUND] & 0x20) settle();
}

/* 29:791B: a terrain section near the player's feet. */
static int section_near(unsigned bank, unsigned p)
{
    unsigned section = rw(bank, p);
    int w = s16(rw(bank, section)), h = s16(rw(bank, section + 2));
    int x = s16(rw(bank, p + 2)), y = s16(rw(bank, p + 4));
    int px = W(PX), py = W(PY);
    if (x > px ? x > px + 0xc8 : x + w < px - 0xc8) return 0;
    if (y > py ? y > py + 0xa0 : y + h < py - 0xa0) return 0;
    return 1;
}

typedef int (*Shapes)(unsigned list, int *step);

/* Immutable collision placements, decoded once with the original order.
 * Bounds cover all twelve whitelisted level records (46 / 339 maximum). */
struct CollisionSection { int16_t x, y, w, h; uint16_t first, count; };
struct CollisionTile { int16_t x, y; uint16_t list; };
static struct CollisionSection collision_sections[46] EWRAM;
static struct CollisionTile collision_tiles[339] EWRAM;
static unsigned collision_count;
static void collision_start(void)
{
    collision_count = 0;
    unsigned d = descriptor(), bank = rb(0x27, d), p = rw(0x27, d + 1) + 4;
    unsigned shapes = rw(0x27, d + 0xb), count = rb(bank, p++), used = 0;
    if (count > COUNT(collision_sections)) return;
    for (unsigned i = 0; i < count; ++i, p += 6) {
        unsigned section = rw(bank, p), n = rb(bank, section + 4);
        if (used + n > COUNT(collision_tiles)) return;
        struct CollisionSection *s = collision_sections + i;
        s->x = (int16_t)rw(bank, p + 2); s->y = (int16_t)rw(bank, p + 4);
        s->w = (int16_t)rw(bank, section); s->h = (int16_t)rw(bank, section + 2);
        s->first = (uint16_t)used; s->count = (uint16_t)n;
        for (unsigned j = 0, q = section + 5; j < n; ++j, q += 5) {
            struct CollisionTile *t = collision_tiles + used++;
            t->x = (int16_t)(s->x + (int16_t)rw(bank, q + 1));
            t->y = (int16_t)(s->y + (int16_t)rw(bank, q + 3));
            t->list = (uint16_t)rw(0x2e, shapes + 2 * rb(bank, q));
        }
    }
    collision_count = count;
}

/* Walk the metatiles of nearby sections (23:6BA3, 23:714E, 23:7422). The
 * visitor sees F0/F2 at the placement origin. It returns nonzero to stop. */
static int each_metatile(Shapes visit, int *step, int feet)
{
    if (collision_count) {
        for (unsigned i = 0; i < collision_count; ++i) {
            if (feet) { SW(PX, W(CAM_X) + ram[SX]); SW(PY, W(CAM_Y) + ram[SY] + 0xe); }
            const struct CollisionSection *s = collision_sections + i;
            int px = W(PX), py = W(PY), x = s->x, y = s->y;
            if (x > px ? x > px + 0xc8 : x + s->w < px - 0xc8) continue;
            if (y > py ? y > py + 0xa0 : y + s->h < py - 0xa0) continue;
            for (unsigned j = 0; j < s->count; ++j) {
                const struct CollisionTile *t = collision_tiles + s->first + j;
                SW(F0, t->x); SW(F2, t->y);
                if (visit(t->list, step)) return 1;
            }
        }
        return 0;
    }
    unsigned d = descriptor(), bank = rb(0x27, d), p = rw(0x27, d + 1) + 4;
    unsigned shapes = rw(0x27, d + 0xb);
    for (unsigned sections = rb(bank, p++); sections; --sections, p += 6) {
        if (feet) { SW(PX, W(CAM_X) + ram[SX]); SW(PY, W(CAM_Y) + ram[SY] + 0xe); }
        if (!section_near(bank, p)) continue;
        unsigned section = rw(bank, p), q = section + 5;
        int ox = s16(rw(bank, p + 2)), oy = s16(rw(bank, p + 4));
        for (unsigned n = rb(bank, section + 4); n; --n, q += 5) {
            SW(F0, ox + s16(rw(bank, q + 1)));
            SW(F2, oy + s16(rw(bank, q + 3)));
            unsigned list = rw(0x2e, shapes + 2 * rb(bank, q));
            if (visit(list, step)) return 1;
        }
    }
    return 0;
}

/* One seven-byte shape: class F6, origin F0/F2, width F4 and signed rise F5. */
static void shape(unsigned p, int x, int y)
{
    ram[F6] = rb(0x2e, p);
    SW(F0, x + s16(rw(0x2e, p + 1)));
    SW(F2, y + s16(rw(0x2e, p + 3)));
    ram[F4] = rb(0x2e, p + 5);
    ram[F5] = rb(0x2e, p + 6);
}

/* 23:731D: a step at the side of a vertical segment. */
static int side_step(void)
{
    /* BTST 00EE,#7: no margin on a sloped ground class. */
    int margin = (ram[STATE] & 8) || !(ram[GROUND] & 7) ? 0xa : 0;
    SW(PY, W(PY) - 1);
    int top = W(F2), rise = S8(F5);
    if (rise < 0) { top += rise; rise = -rise; }
    int hit = 0;
    if (W(PY) >= top && W(PY) <= top + rise) {
        int x = W(PX), step = S8(F7), edge = W(F0) - margin;
        if (step < 0) { edge += 2 * margin; x += step; step = -step; }
        if (x <= edge && x + step >= edge) { SW(F0, edge); hit = 1; }
    }
    SW(PY, W(PY) + 1);
    return hit;
}

/* 23:7092: does this step cross the vertical segment at F0? */
static int wall_crossed(void)
{
    int margin = (ram[GROUND] & 7) && !(ram[STATE] & 8) ? 0 : 0xa;
    int step = S8(F7), x = W(PX), wall = W(F0), y = W(PY), top = W(F2), rise = S8(F5);
    if (!step) return 0;
    if (step < 0) { if (x < wall || x + step >= wall + margin) return 0; }
    else if (x > wall || x + step <= wall - margin) return 0;
    if (rise < 0) { if (y <= top + rise || y > top) return 0; }
    else if (y <= top || y > top + rise) return 0;
    if (!side_step()) SW(F0, W(PX));
    return 1;
}

/* 23:710F: stop at a wall, pushing when the player holds toward it. */
static int wall_stop(void)
{
    if (!(ram[STATE] & 8) && !(ram[GROUND] & 7) && ram[ACTION] != 0xf) {
        ram[VX] = 0;
        if (S8(F7) < 0 ? (ram[HELD] & 4) : (ram[HELD] & 8)) set(0xf);
    }
    ram[DX] = 0;
    int left = W(F0) - W(PX);
    int step = (uint8_t)left;
    /* 23:7139: one pixel short of the wall going left, one past it going right. */
    if (left) { step = (uint8_t)(step - 1); if (S8(F7) >= 0) step = (uint8_t)(step + 2); }
    ram[F7] = (uint8_t)step;
    return s8(step);
}

/* SM8500 register pairs for routines transcribed instruction by instruction:
 * rrN is rN:rN+1, MULT uses the low byte, DIV divides by the low byte of the
 * source pair and leaves the remainder in its high byte. */
static unsigned rr(const uint8_t *r, unsigned n) { return (unsigned)(r[n] << 8 | r[n + 1]); }
static void set_rr(uint8_t *r, unsigned n, unsigned v) { r[n] = (uint8_t)(v >> 8); r[n + 1] = (uint8_t)v; }
static void mult(uint8_t *r, unsigned d, unsigned s) { set_rr(r, d, r[d + 1] * (s & 0xff)); }
static void divide(uint8_t *r, unsigned d, unsigned s)
{
    unsigned divisor = r[s + 1], v = rr(r, d);
    if (!divisor) return;
    set_rr(r, d, v / divisor);
    r[s] = (uint8_t)(v % divisor);
}
static uint8_t magnitude(uint8_t v) { return v & 0x80 ? (uint8_t)-v : v; }
static uint8_t sign_byte(uint8_t v) { return v & 0x80 ? 0xff : 0; }

/* 23:6D4A: horizontal movement along the ground shapes of one metatile.
 * r1 (*step) is the step returned to 23:64EA, F7 the part still to move.
 * Within a sloped shape the routine finds how the step meets it (F3:
 * 1 enters from the left, 2 crosses it to the right, 3 enters from the right,
 * 4 crosses it to the left, 5/6 leaves it, 7 stays inside), moves Y along
 * the slope and either ends the step or sets 00EE bit 7 so that 23:6BA3
 * scans the terrain again with the remaining F7. X travel along a shape is
 * scaled by F4 / (F4 + |F5|), so slopes slow the player down. The byte
 * truncations of the cartridge are kept. */
static int ground_shapes(unsigned list, int *step)
{
    uint8_t r[16] = {0};
    unsigned count = rb(0x2e, list);
    if (!ram[F7] || !count) return 0;
    r[1] = (uint8_t)*step;
    int bx = W(F0), by = W(F2), restart = 0;
    for (unsigned p = list + 1; count; --count, p += 7) {
        shape(p, bx, by);
        if ((ram[F6] & 0x10) || !ram[F5]) continue;
        if (ram[F6] & 8) {
            if (!wall_crossed()) continue;
            r[1] = (uint8_t)wall_stop();
            goto done;
        }
        /* 23:6D88: the feet within the shape's height. */
        int16_t top = (int16_t)W(F2), feet = (int16_t)W(PY);
        if (ram[F5] & 0x80) {
            if (top < feet || (int16_t)(top + S8(F5) - 1) > feet) continue;
        } else if ((int16_t)(top - 1) > feet || (int16_t)(top + ram[F5]) < feet) continue;
        /* 23:6DBC: the first X of the step that lies on the shape. */
        int16_t f0 = (int16_t)W(F0), px = (int16_t)W(PX), end = (int16_t)(f0 + ram[F4]);
        unsigned from;
        if (f0 >= px) {
            if ((int16_t)(px + S8(F7)) <= f0) continue;
            from = (uint16_t)f0;
        } else if (end > px) from = (uint16_t)px;
        else {
            if ((int16_t)(px + S8(F7)) >= end) continue;
            from = (uint16_t)end;
        }
        /* 23:6E03: the shape's Y at that X must be the feet. */
        set_rr(r, 12, from - (uint16_t)f0);
        r[5] = magnitude(ram[F5]);
        mult(r, 12, r[5]);
        r[5] = ram[F4];
        if (r[5]) {
            divide(r, 12, 4);
            if (ram[F5] & 0x80) { r[13] = (uint8_t)-r[13]; r[12] = sign_byte(r[13]); }
            if ((uint16_t)(W(F2) + rr(r, 12)) != (uint16_t)feet) continue;
        }
        /* A downhill run spends only horizontal distance. Use the actual
         * segment here, since GROUND still describes the previous step.
         * Keep the cartridge's Y interpolation and rescan at each edge. */
        int downhill = ram[F4] && ((ram[F5] ^ ram[F7]) & 0x80) == 0 &&
                       running_with_pad(S8(F7) < 0);
        if (downhill) {
            int target = px + S8(F7);
            int stop = target < f0 ? f0 : target > end ? end : target;
            set_rr(r, 12, from - f0);
            set_rr(r, 6, stop - f0);
            ram[F7] = (uint8_t)(target - stop);
            if (ram[F7]) {
                SW(PX, stop);
                restart = 1;
            }
            goto slide;
        }
        /* 23:6E30: rr6 is the target X; F2 now holds |F5|. */
        set_rr(r, 6, (uint16_t)(px + S8(F7)));
        r[13] = magnitude(ram[F5]);
        ram[F2] = r[13];
        r[13] = (uint8_t)(r[13] + ram[F4]);
        if ((uint16_t)px >= (uint16_t)f0) {
            set_rr(r, 4, (uint16_t)(px - f0));
            mult(r, 4, r[13]);
            r[13] = ram[F4];
            divide(r, 4, 12);
            if (!r[13]) set_rr(r, 4, 0);
            set_rr(r, 12, (uint16_t)(px - rr(r, 4)));
            if ((int16_t)rr(r, 6) < (int16_t)rr(r, 12)) {
                /* 23:6F3A: the step leaves the shape at its left end. */
                if (end > px) { ram[F3] = 5; r[7] = 0; set_rr(r, 12, (uint16_t)(px - f0)); }
                else { ram[F3] = 4; r[13] = ram[F4]; r[7] = 0; }
                goto slide;
            }
        }
        if ((uint16_t)end >= (uint16_t)px) {
            set_rr(r, 4, (uint16_t)(end - px));
            r[13] = (uint8_t)(ram[F2] + ram[F4]);
            mult(r, 4, r[13]);
            r[13] = ram[F4];
            divide(r, 4, 12);
            if (!r[13]) set_rr(r, 4, 0);
            set_rr(r, 12, (uint16_t)(px + rr(r, 4)));
            if ((int16_t)rr(r, 12) < (int16_t)rr(r, 6)) {
                /* 23:6F29: the step leaves the shape at its right end. */
                r[7] = ram[F4];
                if (f0 < px) { ram[F3] = 6; set_rr(r, 12, (uint16_t)(px - f0)); }
                else { ram[F3] = 2; r[13] = 0; }
                goto slide;
            }
        }
        /* 23:6EA1: the step ends on the shape. */
        r[13] = (uint8_t)(ram[F2] + ram[F4]);
        r[12] = 0;
        set_rr(r, 12, rr(r, 12) + (uint16_t)f0);
        set_rr(r, 6, rr(r, 6) - (uint16_t)f0);
        if (px < f0) {
            set_rr(r, 12, rr(r, 12) - (uint16_t)f0);
            mult(r, 6, ram[F4]);
            divide(r, 6, 12);
            ram[F3] = 1;
            r[13] = 0;
            goto slide;
        }
        {
            unsigned length = rr(r, 12);
            set_rr(r, 12, (uint16_t)end);
            if (end < px) {
                set_rr(r, 6, rr(r, 6) + (uint16_t)f0);
                set_rr(r, 12, rr(r, 12) - rr(r, 6));
                set_rr(r, 6, length - (uint16_t)f0);
                mult(r, 12, ram[F4]);
                divide(r, 12, 6);
                r[7] = (uint8_t)(ram[F4] - r[13]);
                ram[F3] = 3;
                r[13] = ram[F4];
                goto slide;
            }
            set_rr(r, 12, length - (uint16_t)f0);
        }
        ram[F3] = 7;
        r[7] = magnitude(ram[F7]);
        r[6] = 0;
        mult(r, 6, ram[F4]);
        divide(r, 6, 12);
        if (r[12]) r[7]++;
        set_rr(r, 12, (uint16_t)(px - f0));
        if (ram[F7] & 0x80) r[7] = (uint8_t)(r[13] - r[7]);
        else r[7] = (uint8_t)(r[7] + r[13]);
slide:
        /* 23:6F5D: r13 and r7 are the X of the start and the end within the
         * shape; the difference of their Y moves the feet. */
        {
            uint8_t start = r[13], stop = r[7];
            r[5] = magnitude(ram[F5]);
            ram[F2] = r[5];
            if (ram[F4]) {
                mult(r, 12, r[5]);
                mult(r, 6, r[5]);
                r[5] = ram[F4];
                divide(r, 12, 4);
                r[5] = ram[F4];
                divide(r, 6, 4);
            }
            r[5] = (uint8_t)(r[7] - r[13]);
            if (ram[F5] & 0x80) r[5] = (uint8_t)-r[5];
            r[4] = sign_byte(r[5]);
            SW(PY, W(PY) + (int16_t)rr(r, 4));
            ram[SY] = (uint8_t)(W(PY) - W(CAM_Y) - 0xe);
            r[7] = stop; r[13] = start;
        }
        if (downhill) goto done;
        {
            unsigned f3 = ram[F3];
            if (f3 != 1 && f3 != 3) {
                r[7] = (uint8_t)(r[7] - r[13]);
                if (!r[7]) goto inside;
                r[6] = sign_byte(r[7]);
            }
            if (f3 <= 2) {
                /* 23:7036 */
                if (r[7] < ram[F4]) {
                    /* 23:7064: r13 is now the low byte of the target's offset. */
                    set_rr(r, 12, (uint16_t)(px + S8(F7) - f0));
                    r[1] = (uint8_t)(r[1] + r[7] - r[13]);
                    ram[F7] = 0;
                    goto done;
                }
                set_rr(r, 6, (uint16_t)(f0 + (uint8_t)(ram[F2] + ram[F4]) - px));
                SW(PX, end);
                ram[F7] = (uint8_t)(S8(F7) - rr(r, 6));
                r[1] = (uint8_t)(r[1] - ram[F2]);
                restart = 1;
                goto done;
            }
            if (f3 == 3) {
                /* 23:701D */
                r[7] = (uint8_t)(r[7] - r[13]);
                r[1] = (uint8_t)(end - px + r[7]);
                ram[F7] = 0;
                goto done;
            }
            if (f3 == 4) {
                /* 23:6FEF */
                set_rr(r, 6, (uint16_t)(px - f0 + ram[F2]));
                SW(PX, f0);
                ram[F7] = (uint8_t)(S8(F7) - rr(r, 6));
                r[1] = (uint8_t)(r[1] - ram[F2]);
                restart = 1;
                goto done;
            }
            if (f3 >= 7) goto inside;
        }
        /* 23:6FC4: leave the shape at the end the step points to. */
        set_rr(r, 12, (uint16_t)(px + S8(F7) - f0));
        if (!(ram[F7] & 0x80)) { set_rr(r, 12, rr(r, 12) - ram[F4]); SW(PX, end); }
        else SW(PX, f0);
        ram[F7] = r[13];
        r[1] = (uint8_t)(r[13] + r[7]);
        restart = 1;
        goto done;
inside:
        /* 23:7013 */
        r[1] = (uint8_t)(r[1] - ram[F7] + r[7]);
        ram[F7] = 0;
        goto done;
    }
done:
    SW(F0, bx); SW(F2, by);
    *step = s8(r[1]);
    if (restart) ram[GROUND] |= 0x80;
    return 0;
}

/* 23:6C38: air movement meets only walls here. */
static int side_shapes(unsigned list, int *step)
{
    if (!(ram[STATE] & 8)) return ground_shapes(list, step);
    unsigned count = rb(0x2e, list);
    if (!ram[F7] || !count) return 0;
    int bx = W(F0), by = W(F2);
    for (unsigned p = list + 1; count; --count, p += 7) {
        shape(p, bx, by);
        if ((ram[F6] & 0x10) || !ram[F5]) continue;
        if (ram[F4]) {
            /* 23:6C7E: the X of the slope at the player's height. */
            int rise = S8(F5), top = W(F2), py = W(PY);
            if (rise >= 0 ? top > py || s16(top + (uint8_t)rise) < py
                          : top < py || s16(top + rise) > py) continue;
            unsigned d = (uint8_t)(py - top);
            if (d & 0x80) d = (uint8_t)-d;
            unsigned product = d * ram[F4], divisor = (uint8_t)(rise < 0 ? -rise : rise);
            unsigned q = product / divisor;
            if (product % divisor) q = (q & 0xff00) | ((q + 1) & 0xff);
            int x = s16(q + W(F0)), px = W(PX), f7 = S8(F7);
            if (x == px) { *step = 0; ram[F7] = 0; SW(F0, bx); SW(F2, by); return 0; }
            if (x > px ? f7 < 0 || x > s16(px + f7) : f7 >= 0 || x < s16(px + f7)) continue;
            if ((ram[F6] & 3) == 2 && !(ram[F6] & 8)) {
                ram[ACTION] = 1;
                ram[GROUND] = ram[F6] & 7;
                set_action(1);
            }
            int r7 = (uint8_t)(x - px);
            r7 = r7 & 0x80 ? r7 + 1 : r7 - 1;
            ram[F7] = (uint8_t)r7;
            *step = S8(F7);
            SW(F0, bx); SW(F2, by);
            return 0;
        }
        if (!wall_crossed()) continue;
        *step = wall_stop();
        SW(F0, bx); SW(F2, by);
        return 0;
    }
    SW(F0, bx); SW(F2, by);
    return 0;
}

/* 23:6BA3 sets F7 once. When a shape sets 00EE bit 7, 23:6C2F scans the
 * terrain again from 23:6BA5 and keeps the remaining F7. */
static int sideways(unsigned list, int *step)
{
    side_shapes(list, step);
    if (ram[GROUND] & 0x80) { ram[GROUND] &= ~0x80; return 1; }
    return 0;
}

/* 23:71EE: land on the first segment between the feet and feet + step. */
static int landing(unsigned list, int *step)
{
    ram[F7] = (uint8_t)*step;
    unsigned count = rb(0x2e, list);
    int bx = W(F0), by = W(F2);
    for (unsigned p = list + 1; count; --count, p += 7) {
        shape(p, bx, by);
        unsigned type = ram[F6];
        int f0 = W(F0), w = ram[F4], px = W(PX);
        if (type & 0x10) continue;
        if (!w) {
            if (ram[ACTION] >= 0x25 && ram[ACTION] < 0x29) { /* 23:731B pole */ }
            continue;
        }
        if ((unsigned)f0 > (unsigned)px || f0 + w < px) continue;
        int top = W(F2);
        if (ram[F5]) {
            int at = (uint8_t)(px - f0) * (S8(F5) < 0 ? -S8(F5) : S8(F5));
            at = (uint16_t)at / w;
            top += S8(F5) < 0 ? -at : at;
        }
        int py = W(PY);
        if (py > top || py + ram[F7] < top) continue;
        if (ram[F7]) {
            ram[F7] = (uint8_t)(top - py);
            if (ram[ACTION] != 0x24) {
                /* The attack bit of the jump survives the landing frame. */
                unsigned attack = ram[ACTION_FLAGS] & 0x20;
                ram[ACTION] = 0x20;
                set_action(1);
                ram[ACTION_FLAGS] |= attack;
            }
        }
        ram[GROUND] = (ram[GROUND] & 0xf8) | (type & 7) | 0x80;
        ram[STATE] &= ~0x28;
        ram[VY] &= 0xe0;
        *step = S8(F7);
        return 1;
    }
    ram[GROUND] &= ~0x80;
    return 0;
}

/* 23:7390: stop under a ceiling. */
static int ceiling(unsigned list, int *step)
{
    ram[F7] = (uint8_t)*step;
    unsigned count = rb(0x2e, list);
    int bx = W(F0), by = W(F2);
    for (unsigned p = list + 1; count; --count, p += 7) {
        shape(p, bx, by);
        if (!(ram[F6] & 0x10)) continue;
        int f0 = W(F0), px = W(PX), py = W(PY), top = W(F2);
        if (px < f0 || px > f0 + ram[F4] || py < top) continue;
        int limit = top + 0x1e;
        if (py <= limit || py + S8(F7) <= limit) {
            int y = py <= limit ? py : limit;
            *step = s8(y - py + 1);
            ram[GROUND] |= 0x80;
            ram[DY] = ram[VY] & 0x1f;
            return 1;
        }
    }
    ram[GROUND] &= ~0x80;
    return 0;
}

/* 23:72C2: leaving the ground keeps or turns the velocity by segment class. */
static void leave_ground(void)
{
    if (ram[STATE] & 8) return;
    ram[STATE] |= 8;
    if (ram[STATE] & 0x20) return;
    ram[STATE] |= 0x20;
    unsigned t = 0x730b + 2 * (ram[GROUND] & 7);
    unsigned keep_x = rb(0x23, t), keep_y = rb(0x23, t + 1);
    unsigned speed = ram[VX] & ~0x40;
    ram[VX] &= ~0x40;
    if (!(keep_x & 1)) {
        if (keep_x & 2) ram[VX] ^= 0x80;
        else ram[VX] &= 0xe0;
    }
    if (keep_y & 1) ram[VY] = speed;
    else if (keep_y & 2) { ram[VY] = speed ^ 0x80; ram[DY] = 0xf6; }
    else ram[VY] &= 0xe0;
}

/* 23:7C2B: horizontal camera and the player's LCD column. */
static void camera_x(void)
{
    int min = W(0x233), max = W(0x235), cam = W(CAM_X), px = W(PX);
    if (px < cam) {
        int x = px < min ? min : px;
        if (x >= min + 0x53) { SW(CAM_X, x - 0x53); ram[SX] = 0x53; return; }
        SW(CAM_X, min); ram[SX] = (uint8_t)(x - min);
    } else if (px > cam + 0xc8) {
        int x = px - 0x75;
        if (x <= max) { SW(CAM_X, x); ram[SX] = 0x75; return; }
        SW(CAM_X, max);
        int at = px - max;
        ram[SX] = at > 0xc8 ? 0xb4 : (uint8_t)at;
    } else ram[SX] = (uint8_t)(px - cam);
    cam = W(CAM_X);
    if (ram[SX] < 0x53) {
        int x = cam + ram[SX] - 0x53;
        if (x > min) { SW(CAM_X, x); ram[SX] = 0x53; return; }
        x = x + 0x53 - min;
        SW(CAM_X, min);
        ram[SX] = (uint8_t)x;
        if (ram[SX] <= 0x14) ram[SX] = 0x14;
    } else if (ram[SX] > 0x75) {
        int x = cam + ram[SX] - 0x75;
        if (x <= max) { SW(CAM_X, x); ram[SX] = 0x75; return; }
        x = x + 0x75 - max;
        SW(CAM_X, max);
        ram[SX] = (uint8_t)x;
        if (ram[SX] >= 0xb4) ram[SX] = 0xb4;
    }
}

/* 23:7D0C: vertical camera; falling below the level costs a life. */
static void camera_y(void)
{
    unsigned d = descriptor(), bank = rb(0x27, d), terrain = rw(0x27, d + 1);
    int max = s16(rw(bank, terrain + 2)) - 0xa0;
    int cam = W(CAM_Y), py = W(PY);
    if (py < cam) {
        int y = py < 0 ? 0 : py;
        if (y < 0x19) { SW(CAM_Y, 0); ram[SY] = (uint8_t)y; }
        else { SW(CAM_Y, y - 0x19); ram[SY] = 0x19; return; }
    } else if (py > cam + 0x8c) {
        int y = py - 0x8c;
        if (y > max) {
            if (!(ram[0x2c6] & 8)) { ram[0x2c6] |= 8; ram[ACTION_FLAGS] |= 0x10; ram[0x210]--; }
            return;
        }
        SW(CAM_Y, y); ram[SY] = 0x8c;
        return;
    } else ram[SY] = (uint8_t)(py - cam);
    if (ram[SY] < 0x19) {
        int lift = 0x19 - ram[SY];
        ram[SY] = 0x19;
        int y = W(CAM_Y) - lift;
        SW(CAM_Y, y < 0 ? 0 : y);
    } else if (ram[SY] > 0x8c) {
        int drop = ram[SY] - 0x8c;
        ram[SY] = 0x8c;
        int y = W(CAM_Y) + drop;
        SW(CAM_Y, (unsigned)y < (unsigned)max ? y : max);
    }
}

/* 23:74E5: the sides of springs 3, 7 and 8 are walls 16h pixels high. */
static void spring_sides(int *step)
{
    ram[F7] = (uint8_t)*step;
    unsigned list = rw(0x27, descriptor() + 5), n = rb(0x27, list);
    for (unsigned g = 0; g < n; ++g) {
        unsigned entry = list + 1 + 6 * g;
        if (!section_near(0x27, entry)) continue;
        unsigned box = rw(0x27, entry), count = rb(0x27, box + 4);
        for (unsigned p = box + 5; count; --count, p += 5) {
            unsigned type = rb(0x27, p);
            if (type != 3 && type != 7 && type != 8) continue;
            int x = s16(rw(0x27, p + 1) - 3), y = s16(rw(0x27, p + 3) + 9);
            if (ram[F7] & 0x80) x = s16(x + 0x1d);
            SW(F0, x); SW(F2, y); ram[F5] = 0x16;
            if (!wall_crossed()) continue;
            *step = wall_stop();
            return;
        }
    }
}

/* Record +9 lists blocks: spikes, rocks and monitors (flags, X, Y). The
 * flags select an eight-byte shape at 27:9243 (27:92BB for bit 4 of
 * flags-1): descriptor, drawing offset, collision offset, width and
 * height; bit 7 of the width or height makes the block breakable. Bits of
 * 02B8-02BF, counted from the end of the list, mark the blocks present. */
static unsigned blocks(void) { return rw(0x27, descriptor() + 9); }
static unsigned block_mask(unsigned n, unsigned *byte)
{
    unsigned i = n - 1;
    *byte = 0x2b8 + (i >> 3);
    return 1u << (i & 7);
}

/* 23:757D: the collision box of a block in F0/F2/F4/F5, its flags in F6. */
static void block_box(unsigned p)
{
    unsigned flags = rb(0x27, p), k = (flags - 1) & 0xff, table = 0x9243;
    if (k & 0x10) { table = 0x92bb; k &= ~0x10; }
    unsigned r = table + ((k * 8) & 0xff) + 4;
    ram[F6] = flags;
    SW(F0, rw(0x27, p + 1) - rb(0x27, r));
    SW(F2, rw(0x27, p + 3) - rb(0x27, r + 1));
    ram[F4] = rb(0x27, r + 2);
    ram[F5] = rb(0x27, r + 3);
}

/* Shapes reach at most FFh pixels left/up and 7Fh right/down of a block,
 * so a block farther than 200h from the player cannot be touched. */
static int far_block(unsigned p)
{
    int dx = s16(rw(0x27, p + 1) - W(PX)), dy = s16(rw(0x27, p + 3) - W(PY));
    return dx < -0x200 || dx > 0x200 || dy < -0x200 || dy > 0x200;
}

/* 29:7997: the monitor's reward by the low flag bits. */
static void reward(unsigned flags)
{
    switch (((flags & 0x0f) - 9) & 0xff) {
    case 0: if (ram[0x210] < 9) ram[0x210]++; break;
    case 1: SW(0x25a, W(0x25a) + 10); break;
    case 2:
        ram[0x2c3] |= 0xc0;
        ram[ACTION_FLAGS] &= ~0x10;
        ram[0x2c0] = 1;
        ram[0x2c1] = 0xc8;
        break;
    case 3: ram[0x2b6] |= 0x40; ram[0x2c2] = 0xc8; break;
    case 4: ram[0x2c3] |= 0x90; break;
    case 5: ram[0x2c3] |= 0xa0; break;
    default: break;
    }
}

/* 23:761C: remove the block; rocks (flag bit 5) leave debris (24:66C6),
 * monitors (bit 6) give their reward. */
static void break_block(unsigned n, unsigned p)
{
    unsigned byte, mask = block_mask(n, &byte);
    ram[byte] &= ~mask;
    if (ram[F6] & 0x20) {
        SW(0x252, rw(0x27, p + 1));
        SW(0x254, rw(0x27, p + 3));
        ram[0x2b6] |= 8;
        return;
    }
    if (ram[F6] & 0x40) reward(ram[F6]);
}

/* 23:7562 and 23:757D: blocks are walls; a fast roll breaks the
 * breakable ones. */
static void block_walls(int *step)
{
    ram[F7] = (uint8_t)*step;
    unsigned p = blocks(), n = rb(0x27, p++);
    for (; n; --n, p += 5) {
        unsigned byte, mask = block_mask(n, &byte);
        if (!(ram[byte] & mask) || far_block(p)) continue;
        block_box(p);
        unsigned w = ram[F4], h = ram[F5];
        ram[F4] &= 0x7f; ram[F5] &= 0x7f;
        if (ram[F7] & 0x80) SW(F0, W(F0) + ram[F4]);
        int hit = wall_crossed();
        ram[F4] = w; ram[F5] = h;
        if (!hit) continue;
        if (((h | w) & 0x80) && (ram[ACTION_FLAGS] & 4) && (ram[VX] & 0x1f) >= 0x13) {
            break_block(n, p);
            return;
        }
        *step = wall_stop();
        return;
    }
}

/* 23:7A92: stand on blocks or stop under them; an attack from above
 * breaks the breakable ones and bounces. */
static void block_floors(int *step)
{
    ram[F7] = (uint8_t)*step;
    SW(PX, W(CAM_X) + ram[SX]);
    SW(PY, W(CAM_Y) + ram[SY] + 0xe);
    unsigned p = blocks(), n = rb(0x27, p++);
    for (; n; --n, p += 5) {
        unsigned byte, mask = block_mask(n, &byte);
        if (!(ram[byte] & mask) || far_block(p)) continue;
        block_box(p);
        unsigned w = ram[F4], h = ram[F5];
        ram[F4] &= 0x7f; ram[F5] &= 0x7f;
        if ((uint16_t)W(F0) > (uint16_t)W(PX) || s16(W(F0) + ram[F4]) < W(PX)) continue;
        if (ram[F7] & 0x80) {
            int bottom = s16(W(F2) + ram[F5] + 0x14);
            if (W(PY) < bottom || s16(W(PY) + S8(F7)) > bottom) continue;
            *step = s8((uint8_t)(bottom - W(PY)) + 1);
            ram[DY] = ram[VY] & 0x1f;
            return;
        }
        if (W(PY) > W(F2) || s16(W(PY) + ram[F7]) < W(F2)) continue;
        ram[F4] = w; ram[F5] = h;
        unsigned r1;
        if (S8(F7) > 0 && (h & 0x80) && (ram[ACTION_FLAGS] & 0x20)) {
            break_block(n, p);
            r1 = (uint8_t)(W(F2) - W(PY));
            if (ram[ACTION] == 0x23) ram[DY] = 0xf7;
            else { ram[VY] = 0xaf; ram[DY] = 0xf0; }
        } else {
            unsigned d = (uint8_t)(W(F2) - W(PY));
            if (ram[F7]) { ram[ACTION] = 1; set_action(1); ram[DX] = 0; ram[F7] = d; }
            r1 = ram[F7];
            ram[GROUND] &= 0xf8;
            ram[STATE] &= ~0x28;
        }
        ram[AIR] = 0;
        SW(PY, W(PY) + s8(r1) - 0xe);
        camera_x();
        camera_y();
        *step = 0;
        return;
    }
}

/* 23:785A: are the feet over F4 pixels from F0 at F2, within the step F7? */
static int on_top(void)
{
    int px = W(PX), py = W(PY), x = W(F0), y = W(F2);
    if (px < x || px > s16(x + ram[F4])) return 0;
    if (py > y || s16(py + (ram[F7] & 0x7f)) < y) return 0;
    return 1;
}

/* 23:776C and 23:772F: stand on the platform at F2. */
static void land_on(int *step, int force, int extra)
{
    if (force || ram[F7]) {
        ram[ACTION] = 0x20;
        *step = s8(W(F2) - W(PY) + extra);
        set_action(1);
    }
    ram[STATE] &= ~8;
    ram[GROUND] &= 0xf8;
    ram[VY] &= 0xe0;
}

static unsigned nibble_swap(unsigned v) { return (v << 4 | v >> 4) & 0xff; }

/* 23:7655: platform objects (types 0Dh, 10h-14h) carry the player. A
 * platform at rest starts its sequence (02C8 state) when stepped on. */
static void platforms(int *step)
{
    if (ram[0x29f] & 0x80) return;
    ram[F5] = 0;
    ram[F7] = (uint8_t)*step;
    unsigned list = rw(0x27, descriptor() + 5), n = rb(0x27, list);
    for (unsigned g = 0; g < n; ++g) {
        unsigned entry = list + 1 + 6 * g, box = rw(0x27, entry), count = rb(0x27, box + 4);
        if (!section_near(0x27, entry)) { ram[F5] += count; continue; }
        for (unsigned p = box + 5; count; --count, p += 5, ram[F5]++) {
            unsigned type = rb(0x27, p);
            ram[F6] = type;
            SW(F0, rw(0x27, p + 1)); SW(F2, rw(0x27, p + 3));
            uint8_t *state = &ram[(0x2c8 + ram[F5]) & 0x3ff];
            int v = s8(*state);
            switch (type) {
            case 0x14:
                ram[F4] = 0x80;
                if (v > 5) {
                    if (v < 0x0d) ram[F4] -= nibble_swap((v - 5) & 0xff);
                    else if (v != 0x47) continue;
                }
                SW(F2, W(F2) + 0x10);
                if (!on_top()) continue;
                if (*state == 0x47) *state = 0;
                land_on(step, 0, 0);
                return;
            case 0x10: case 0x11:
                if (v == 0x1f) continue;
                if (v <= 0x1f && v > 0x14) {
                    unsigned k = (v - 0x14) & 0xff;
                    SW(F2, W(F2) + (((k + 1) << 2) & 0xff) * k);
                }
                ram[F4] = 0x40;
                if (!on_top()) continue;
                if (*state == 0x20) *state = 0;
                land_on(step, 0, 0);
                return;
            case 0x12: case 0x13:
                ram[F4] = 0x80;
                if (v >= 0x0b) { if (v <= 0x18) continue; }
                else if (v > 3) {
                    unsigned k = nibble_swap((v - 3) & 0xff);
                    ram[F4] -= k;
                    if (type != 0x13) SW(F0, W(F0) + k);
                }
                SW(F2, W(F2) + 0x18);
                if (!on_top()) continue;
                if (*state == 0x19) *state = 0;
                land_on(step, 0, 0);
                return;
            case 0x0d:
                /* A seesaw: state 0/1 is its side, state+1 a timer. */
                ram[F4] = 0x30;
                if (!v) {
                    SW(F0, W(F0) + 8); SW(F2, W(F2) + 0x1c);
                    if (on_top()) { land_on(step, 0, 0); return; }
                    SW(F0, W(F0) + 0x38); SW(F2, W(F2) - 0x18);
                    if (!on_top()) continue;
                    state[0] = 1; state[1] = 0;
                    land_on(step, 1, 0x18);
                    return;
                }
                SW(F0, W(F0) + 8); SW(F2, W(F2) + 4);
                if (on_top()) { state[0] = 0; land_on(step, 1, 0x18); return; }
                SW(F0, W(F0) + 0x38); SW(F2, W(F2) + 0x18);
                if (!on_top()) continue;
                if (state[1] != 7) { land_on(step, 0, 0); return; }
                ram[STATE] |= 8;
                ram[VY] = 0x9f;
                ram[DY] = 0xe2;
                state[1] = 9; state[0] = 0;
                ram[ACTION] = 0x12;
                set_action(1);
                *step = s8(*step - 0x18);
                return;
            default: break;
            }
        }
    }
}

/* Surface tracks of record +7 (23:6387-23:6B9E): loops, a corkscrew, ramps
 * and vertical paths that the player follows with 00EC bit 0 set. 0239 is
 * the position along the track, 023B its entry number (counted from the end
 * of the list, as r0) and 023C its type. A bit per entry at 0241 selects
 * one of the two ranges of an entry with type bit 7 (the halves of a loop);
 * bit 6 adds two eight-byte lists after the entry (23:6AEB).
 *
 * The routines pass values in registers, so they are transcribed with the
 * register file `track_r`: r0 the entry number, r1 the step, rr4 the
 * position, rr6/rr8 the offset of a point from the track origin and r2 its
 * ground class. `track_p` is rr2, the pointer into bank 2E. */
static uint8_t track_r[16];
static unsigned track_p;
#define R track_r

static unsigned track_byte(void) { return rb(0x2e, track_p++); }
static unsigned track_word(void) { unsigned v = rw(0x2e, track_p); track_p += 2; return v; }

/* 23:6660: the 0241 bit of entry r0. */
static unsigned track_bit(unsigned *address)
{
    unsigned i = (uint16_t)(R[0] - 1);
    *address = 0x241 + (uint8_t)(i >> 3);
    return 1u << (i & 7);
}
static unsigned track_alternate(void) { unsigned a, m = track_bit(&a); return ram[a] & m; }

/* 23:64D9: the ground class rises along a quarter of a loop. */
static void loop_class(void) { if (R[5] >= 0x13) R[2] = (uint8_t)(R[2] + (R[5] < 0x39 ? 1 : 2)); }

/* 23:64A1: X/Y bytes of a quarter loop at 2E:93A5 (2E:93F3 from level 08),
 * mirrored after its middle. */
static void loop_table(void)
{
    unsigned pos = rr(R, 4), index = pos, swap = 0;
    if ((int16_t)pos > 0x26) { index = (uint16_t)(0x4b - pos); swap = 1; }
    unsigned a = (uint16_t)(index << 1);
    if (ram[LEVEL] & 8) a += 0x4e;
    unsigned v = rw(0x2e, (uint16_t)(a + 0x93a5));
    set_rr(R, 6, swap ? (v << 8 | v >> 8) & 0xffff : v);
}

/* 23:642E: a loop of four quarters of 4Bh positions. */
static void loop_point(void)
{
    unsigned v = rr(R, 4);
    if (v >= 0x96 + 0x4b && v - 0xe1 != 0x4b) {
        set_rr(R, 4, v - 0xe1);
        R[2] = 6;
        loop_class();
        R[2] &= 7;
        loop_table();
        R[9] = R[6];
        R[7] = (uint8_t)-R[7];
    } else {
        unsigned q = v < 0x4b ? 0 : v < 0x96 ? 1 : v < 0xe1 ? 2 : 0;
        set_rr(R, 4, v >= 0xe1 ? 0 : v - 0x4b * q);
        R[2] = (uint8_t)(2 * q);
        loop_class();
        loop_table();
        if (q == 0) { R[9] = R[7]; R[7] = R[6]; }
        else if (q == 1) R[9] = (uint8_t)-R[6];
        else { R[9] = (uint8_t)-R[7]; R[7] = (uint8_t)-R[6]; }
    }
    R[6] = sign_byte(R[7]);
    R[8] = sign_byte(R[9]);
}

/* 23:6387: the point at position rr4 of a track of type F7 & 3F. */
static void track_point(void)
{
    unsigned type = ram[F7] & 0x3f, pos = rr(R, 4);
    R[2] = (uint8_t)type;
    switch (type) {
    case 0: loop_point(); return;
    case 1: {
        /* 23:63E1: X swings over A0h pixels while Y climbs 17/40 a step. */
        if (pos <= 0x4f) { set_rr(R, 6, pos + 0x50); R[2] = 1; }
        else {
            set_rr(R, 8, pos - 0x50);
            set_rr(R, 6, 0xa0);
            divide(R, 8, 6);
            R[2] = R[9];
            R[7] = R[6];
            R[6] = 0;
            if (!(R[9] & 1)) R[7] = (uint8_t)(0xa0 - R[7]);
        }
        uint8_t x6 = R[6], x7 = R[7];
        R[7] = R[4];
        mult(R, 6, 0x11);
        R[9] = R[5];
        mult(R, 8, 0x11);
        R[6] = R[7];
        R[7] = 0;
        set_rr(R, 8, rr(R, 8) + rr(R, 6));
        set_rr(R, 8, rr(R, 8) / 0x28);
        set_rr(R, 8, -rr(R, 8));
        R[6] = x6; R[7] = x7;
        return;
    }
    case 2: set_rr(R, 6, 0); set_rr(R, 8, -pos); R[2] = 2; return;
    case 4: set_rr(R, 6, 0); set_rr(R, 8, pos); R[2] = 6; return;
    default:
        /* 23:63A1: up at half a pixel a step, a flat top, then down. */
        set_rr(R, 6, pos);
        if ((int16_t)pos <= 0xa0) set_rr(R, 8, -(pos >> 1));
        else if ((int16_t)pos >= 0xb6) set_rr(R, 8, (unsigned)((int16_t)(pos - 0x156) >> 1));
        else set_rr(R, 8, 0xffb0);
        return;
    }
}

/* X and Y bytes of the loop points of 23:642E for both tables. The search
 * below tries up to 4Bh positions per loop on every update in the air;
 * reading these copies instead of repeating 23:642E keeps the update within
 * a display period. The point found is computed again in full. */
static int8_t loop_offsets[2][0x12c][2];
static uint8_t loop_ready[2], loop_sorted[2];

static const int8_t *loop_offset(unsigned pos)
{
    unsigned t = ram[LEVEL] & 8 ? 1 : 0;
    if (!loop_ready[t]) {
        uint8_t keep[16];
        for (unsigned i = 0; i < 16; ++i) keep[i] = R[i];
        for (unsigned q = 0; q < 0x12c; ++q) {
            set_rr(R, 4, q);
            loop_point();
            loop_offsets[t][q][0] = (int8_t)R[7];
            loop_offsets[t][q][1] = (int8_t)R[9];
        }
        for (unsigned i = 0; i < 16; ++i) R[i] = keep[i];
        loop_ready[t] = 1;
        /* Each quarter range of 23:62FF must be monotonic for the binary
         * search of loop_search; it is for the supported cartridge. */
        loop_sorted[t] = 1;
        for (unsigned q = 0; q < 4; ++q)
            for (unsigned axis = 0; axis < 2; ++axis) {
                unsigned lo = rw(0x23, 0x62ff + 4 * q), hi = rw(0x23, 0x6301 + 4 * q);
                int up = 1, down = 1;
                for (unsigned i = lo; i < hi && hi < 0x12c; ++i) {
                    int d = loop_offsets[t][i + 1][axis] - loop_offsets[t][i][axis];
                    if (d < 0) up = 0;
                    if (d > 0) down = 0;
                }
                if (hi >= 0x12c || (!up && !down)) loop_sorted[t] = 0;
            }
    }
    return loop_offsets[t][pos];
}

/* 23:6283 (Y, the feet against the loop origin F2) and 23:630F (X, against
 * F0): search the quarter in which the player meets a loop for a position
 * whose offset is within a pixel of the player's. 23:62FF lists the quarter
 * ranges by direction and side. On success r6/r7 are the X/Y bytes. */
static int loop_search(unsigned start, int vertical)
{
    unsigned self, centre;
    R[5] = 0;
    if (vertical) {
        self = (uint16_t)W(PX); centre = (uint16_t)W(F0);
        if (R[1] & 0x80) R[5] |= 1;
        if (self < centre) R[5] |= 2;
    } else {
        self = (uint16_t)W(PY); centre = (uint16_t)W(F2);
        if (R[1] & 0x80) R[5] |= 2;
        if (self < centre) R[5] |= 1;
    }
    unsigned offset = (uint16_t)(self - centre);
    if ((int16_t)offset > 0x60 || (int16_t)offset < -0x60) return 0;
    unsigned q = 0x62ff + 4 * R[5];
    unsigned lo = rw(0x23, q), hi = rw(0x23, q + 2);
    if ((int16_t)start > (int16_t)hi || (int16_t)rr(R, 6) < (int16_t)lo) return 0;
    unsigned last = (int16_t)rr(R, 6) < (int16_t)hi ? rr(R, 6) : hi;
    if ((int16_t)start <= (int16_t)lo) start = lo;
    const int8_t *copy = loop_offset(0) + (vertical ? 0 : 1);
    int want = (int16_t)offset;
    if (loop_sorted[ram[LEVEL] & 8 ? 1 : 0] && start <= last && last < 0x12c) {
        /* The range lies within one quarter, so the positions within a pixel
         * of the offset are consecutive: find the first by bisection. */
        int up = copy[2 * start] <= copy[2 * last];
        unsigned a = start, b = last + 1;
        while (a < b) {
            unsigned m = (a + b) / 2;
            int v = copy[2 * m];
            if (up ? v >= want - 1 : v <= want + 1) b = m; else a = m + 1;
        }
        if (a > last || (unsigned)(copy[2 * a] - want + 1) > 2) return 0;
        start = a;
    }
    for (unsigned pos = start;; pos = (uint16_t)(pos + 1)) {
        if (pos < 0x12c) {
            /* Skip to the first position within a pixel of the offset. */
            unsigned stop = last < 0x12b ? last : 0x12b;
            while (pos <= stop && (unsigned)(copy[2 * pos] - want + 1) > 2) ++pos;
            if (pos > stop) {
                if (pos > last) return 0;
                pos = (uint16_t)(pos - 1);
                continue;
            }
        }
        uint8_t type = ram[F7];
        ram[F7] = 0;
        set_rr(R, 4, pos);
        track_point();
        ram[F7] = type;
        set_rr(R, 4, pos);
        unsigned d = (uint16_t)(rr(R, vertical ? 6 : 8) - offset);
        if (d == 0 || d == 1 || d == 0xffff) {
            uint8_t x = R[7];
            R[7] = R[9];
            R[6] = x;
            return 1;
        }
        if ((uint16_t)(pos + 1) > last) return 0;
    }
}

/* 23:6AA4: get on the track at position rr4. */
static void track_enter(void)
{
    R[1] = 0;
    ram[STATE] |= 1;
    ram[STATE] &= ~8;
    set(1);
    SW(0x239, rr(R, 4));
    ram[0x23b] = R[0];
    ram[GROUND] = (ram[GROUND] & 0xf8) | R[2];
    R[2] = ram[F7];
    ram[0x23c] = R[2];
    SW(F0, W(F0) + s8(R[6]));
    if (R[2] != 4) R[6] = sign_byte(R[7]);
    SW(F2, W(F2) + (int16_t)rr(R, 6) - 0xe);
    SW(PX, W(F0)); SW(PY, W(F2));
    camera_x(); camera_y();
    ram[VY] &= 0xe0;
}

/* 23:6A24: get on a loop (or a downward path, type 4) from the side; rr6
 * is the end of the range. Returns 1 when the player got on. */
static int track_board(void)
{
    unsigned keep = track_p;
    int found = 0;
    R[2] = ram[F7] & 0x3f;
    if (R[2] == 4) {
        /* 23:6B50 */
        set_rr(R, 4, (uint16_t)(W(PY) - W(F2)));
        if ((int16_t)W(F2) <= (int16_t)W(PY) && (int16_t)rr(R, 4) <= (int16_t)rr(R, 6)) {
            R[2] = 6; R[6] = 0; R[7] = R[5];
            found = 1;
        }
    } else if (!R[2]) found = loop_search((uint16_t)W(F4), 0);
    if (found) {
        int16_t x = (int16_t)(W(F0) + s8(R[6])), px = (int16_t)W(PX), to = (int16_t)(px + s8(R[1]));
        if (R[1] & 0x80 ? px >= x && to <= x : px <= x && to >= x) {
            track_enter();
            track_p = keep;
            return 1;
        }
    }
    track_p = keep;
    return 0;
}

/* 23:6AEB: the two lists after an entry with type bit 6. A list of one
 * shape is a wall or slope for the step (23:6C38); otherwise the eight
 * bytes are X, Y, start and end of a path of type 2 or 4 (by the 0241 bit)
 * to get on. track_p advances past both lists. */
static void track_lists(void)
{
    unsigned keep = track_p;
    if (ram[STATE] & 1) { track_p = keep + 0x10; return; }
    R[6] = (uint8_t)track_alternate();
    if (R[6]) track_p += 8;
    uint8_t entry = R[0];
    SW(F0, 0); SW(F2, 0);
    ram[F7] = R[1];
    if (R[1]) {
        if (rb(0x2e, track_p) == 1) {
            int step = s8(R[1]);
            side_shapes(track_p, &step);
            R[1] = (uint8_t)step;
            if (!ram[F7]) camera_x();
        } else if ((ram[GROUND] & 7) != 1) {
            ram[F7] = R[6] ? 4 : 2;
            SW(F0, track_word()); SW(F2, track_word()); SW(F4, track_word());
            set_rr(R, 6, track_word());
            R[0] = 1;
            track_board();
            R[0] = entry;
            if (ram[STATE] & 1) ram[0x23b] = R[0];
        }
    }
    R[0] = entry;
    track_p = keep + 0x10;
}

/* One entry: type F7, origin F0/F2, then start (F4) and end, the range by
 * the 0241 bit when type bit 7 is set. */
static unsigned track_entry(unsigned *alternate)
{
    ram[F7] = (uint8_t)track_byte();
    SW(F0, track_word()); SW(F2, track_word());
    unsigned end;
    *alternate = 0;
    if (ram[F7] & 0x80) {
        *alternate = track_alternate();
        if (*alternate) track_p += 4;
        SW(F4, track_word()); end = track_word();
        if (!*alternate) track_p += 4;
    } else { SW(F4, track_word()); end = track_word(); }
    return end;
}

static unsigned track_list(void)
{
    track_p = rw(0x27, descriptor() + 7);
    return R[0] = (uint8_t)track_byte();
}

/* 23:69EC: from the air, get on a loop or a downward path. */
static void tracks_air(void)
{
    if (!track_list()) return;
    do {
        unsigned alternate;
        set_rr(R, 6, track_entry(&alternate));
        if (track_board()) return;
        if (ram[F7] & 0x40) track_lists();
    } while (--R[0]);
}

/* 23:67E3: move along the current track by the step r1, or get on a track
 * whose end lies within the step. */
static void tracks(void)
{
    if (ram[STATE] & 8) { tracks_air(); return; }
scan:
    if (!track_list()) return;
    for (;;) {
        unsigned alternate, end;
        set_rr(R, 12, track_entry(&alternate));
        R[6] = (uint8_t)alternate;
reread:
        end = rr(R, 12);
        if (ram[STATE] & 1) {
            if (ram[0x23b] != R[0]) goto next;
            if (ram[0x23c] != ram[F7]) {
                /* Got on through the lists of 23:6AEB. */
                ram[F7] = ram[0x23c];
                if (R[6]) track_p += 8;
                SW(F0, track_word()); SW(F2, track_word());
                SW(F4, track_word()); set_rr(R, 12, track_word());
                goto reread;
            }
            /* 23:6845 */
            set_rr(R, 4, W(0x239) + s8(R[1]));
            int16_t pos = (int16_t)rr(R, 4);
            if (R[1] & 0x80 ? (int16_t)W(F4) <= pos : (int16_t)end >= pos) {
                SW(0x239, rr(R, 4));
                goto follow;
            }
            /* 23:688E: off the end; r1 keeps the rest of the step. */
            ram[STATE] &= ~1;
            unsigned limit = R[1] & 0x80 ? (uint16_t)W(F4) : end;
            R[1] = (uint8_t)(rr(R, 4) - limit);
            set_rr(R, 4, limit);
            track_point();
            SW(F0, W(F0) + rr(R, 6));
            SW(F2, W(F2) + rr(R, 8) - 0xe);
            SW(PX, W(F0)); SW(PY, W(F2));
            camera_y(); camera_x();
            ram[VY] &= 0xe0;
            if (R[2] == 4) {
                /* Half a loop: switch to the other half and go on. */
                SW(PY, W(PY) + 0xe);
                unsigned a, m = track_bit(&a);
                ram[a] ^= m;
                goto scan;
            }
            if (rr(R, 4) == 0x4b) goto scan;
            if (ram[F7] == 4 && !(R[1] & 0x80)) SW(CAM_X, W(CAM_X) + 1);
            if (ram[F7] == 2) { SW(PX, W(PX) - 1); tracks_air(); }
            return;
        }
        /* 23:68FE: does the step reach the track's start (its end going left)? */
        set_rr(R, 4, (uint16_t)W(F4));
        if (R[1] & 0x80) { set_rr(R, 4, end); SW(F4, end); }
        track_point();
        {
            int16_t x = (int16_t)(W(F0) + rr(R, 6)), y = (int16_t)(W(F2) + rr(R, 8));
            int16_t px = (int16_t)W(PX), to = (int16_t)(px + s8(R[1]));
            if (y != (int16_t)W(PY)) goto next;
            if (R[1] & 0x80 ? px < x || x < to : px > x || x > to) goto next;
            ram[0x23c] = ram[F7];
            set_rr(R, 4, W(F4) + to - x);
            SW(0x239, rr(R, 4));
        }
follow:
        /* 23:695C */
        track_point();
        switch (ram[F7] & 0x3f) {
        case 1:
            ram[STATE] &= ~4;
            if (!(R[2] & 1)) ram[STATE] |= 4;
            ram[STATE] |= 1;
            ram[VY] &= ~0x40; ram[VX] &= ~0x40;
            ram[GROUND] &= 0xf8;
            if ((ram[VX] & 0x1f) <= 0x13) ram[STATE] &= ~1;
            break;
        case 3:
            if (!(ram[STATE] & 1)) {
                ram[GROUND] &= 0xf8;
                set(R[1] & 0x80 ? 4 : 3);
                ram[STATE] |= 1;
            }
            if ((ram[VX] & 0x1f) <= 3) ram[STATE] &= ~1;
            break;
        default:
            ram[STATE] |= 1;
            ram[GROUND] = (ram[GROUND] & 0xf8) | R[2];
            break;
        }
        SW(F0, W(F0) + rr(R, 6));
        SW(F2, W(F2) + rr(R, 8) - 0xe);
        SW(PX, W(F0)); SW(PY, W(F2));
        camera_y(); camera_x();
        ram[VY] &= 0xe0;
        ram[0x23b] = R[0];
        R[1] = 0;
        return;
next:
        if (ram[F7] & 0x40) track_lists();
        if (!--R[0]) return;
    }
}

/* 23:6687: get on a loop by the vertical step r1. The lists of an entry
 * with type bit 6 are floors to land on when falling (00EE bit 6 then
 * skips 23:714E). */
static void tracks_vertical(void)
{
    if (!track_list()) return;
    SW(PX, W(CAM_X) + ram[SX]);
    SW(PY, W(CAM_Y) + ram[SY] + 0xe);
    do {
        unsigned alternate;
        set_rr(R, 6, track_entry(&alternate));
        unsigned keep = track_p;
        if (!(ram[F7] & 0x3f) && loop_search((uint16_t)W(F4), 1)) {
            int16_t y = (int16_t)(W(F2) + s8(R[7])), py = (int16_t)W(PY), to = (int16_t)(py + s8(R[1]));
            if (R[1] & 0x80 ? py >= y && to <= y : py <= y && to >= y) {
                track_enter();
                track_p = keep;
                return;
            }
        }
        track_p = keep;
        if (ram[F7] & 0x40) {
            SW(F0, 0); SW(F2, 0);
            ram[F7] = R[1];
            unsigned list = track_p + (alternate ? 8 : 0);
            /* 23:67A5 reads a path of type 2 or 4 for 23:66DB, which only
             * gets on loops: nothing happens. */
            if (rb(0x2e, list) == 1 && !(R[1] & 0x80)) {
                int step = s8(R[1]);
                if (landing(list, &step)) { ram[GROUND] &= ~0x80; ram[GROUND] |= 0x40; }
                R[1] = (uint8_t)step;
            }
            track_p += 0x10;
        }
    } while (--R[0]);
}
#undef R

static void timer_lift(void);
static void timer_platforms(void);

/* 23:79B0: the offset of a moving platform at phase rr6: rr4 = X by r14,
 * rr6 = Y by r15 (bits 0-6 the divisor, bit 7 the sign). */
static void platform_offset(uint8_t *r)
{
    unsigned phase = rr(r, 6);
    r[5] = r[14] & 0x7f;
    if (!r[5]) set_rr(r, 6, 0);
    else { divide(r, 6, 4); if (r[14] & 0x80) set_rr(r, 6, -rr(r, 6)); }
    unsigned x = rr(r, 6);
    set_rr(r, 6, phase);
    r[5] = r[15];
    if (!r[5]) set_rr(r, 6, 0);
    else { r[5] &= 0x7f; divide(r, 6, 4); if (r[15] & 0x80) set_rr(r, 6, -rr(r, 6)); }
    set_rr(r, 4, x);
}

/* 23:78BA: land on a platform of record +3 when falling. Each entry has a
 * width index into 27:92CB, flags, X/Y and a motion word: with flag bit 4
 * the platform follows 02B2 (the lifts), with bit 5 02B4, with bit 3 it
 * does not move. A platform moving down catches the feet up to one step of
 * its motion below its top. Standing on it, the player moves with it by
 * the difference to the next phase. */
struct Ledge { int16_t x, y; uint8_t width, flags, r14, r15; };
static struct Ledge ledges[24];
static unsigned ledge_count;

/* Record +3 read once per level for 23:78BA. */
static void platforms_start(void)
{
    unsigned p = rw(0x27, descriptor() + 3), n = rb(0x27, p++);
    ledge_count = 0;
    for (; n && ledge_count < COUNT(ledges); --n, p += 8) {
        struct Ledge *e = &ledges[ledge_count++];
        e->width = (uint8_t)rb(0x27, 0x92cb + rb(0x27, p));
        e->flags = (uint8_t)rb(0x27, p + 1);
        e->x = (int16_t)rw(0x27, p + 2); e->y = (int16_t)rw(0x27, p + 4);
        e->r14 = (uint8_t)rb(0x27, p + 6); e->r15 = (uint8_t)rb(0x27, p + 7);
    }
}

static void moving_platforms(int *step)
{
    uint8_t r[16] = {0};
    r[1] = (uint8_t)*step;
    ram[F7] = r[1];
    SW(PX, W(CAM_X) + ram[SX]);
    SW(PY, W(CAM_Y) + (uint8_t)(ram[SY] + 0xe));
    if (!ledge_count) return;
    int px = W(PX);
    for (unsigned i = 0; i < ledge_count; ++i) {
        const struct Ledge *e = &ledges[i];
        /* A platform that only moves along Y and lies beside the player
         * cannot match; the last entry is always worked out so that F0-F6
         * end as on the cartridge. */
        if (i + 1 < ledge_count && ((e->flags & 8) || !(e->r14 & 0x7f)) &&
            ((uint16_t)e->x > (uint16_t)px || (int16_t)(e->x + e->width) < px))
            continue;
        ram[F4] = e->width;
        ram[F6] = e->flags;
        SW(F0, e->x); SW(F2, e->y);
        if (!(ram[F6] & 8)) {
            set_rr(r, 6, (uint16_t)W(ram[F6] & 0x10 ? 0x2b2 : 0x2b4));
            r[14] = e->r14; r[15] = e->r15;
            platform_offset(r);
            SW(F0, W(F0) + rr(r, 4)); SW(F2, W(F2) + rr(r, 6));
        }
        /* 23:7916 */
        if ((uint16_t)W(F0) > (uint16_t)W(PX) || (int16_t)(W(F0) + ram[F4]) < (int16_t)W(PX)) continue;
        int sinking = 0;
        if (ram[F6] & 0x20) {
            set_rr(r, 6, 0x3c);
            r[4] = ram[0x2b6];
            if (r[15] & 0x80) r[4] ^= 2;
            sinking = r[4] & 2;
        } else if (ram[F6] & 0x10) {
            set_rr(r, 6, 0x60);
            sinking = r[15] & 0x80;
        }
        int16_t top = (int16_t)W(F2), feet = (int16_t)W(PY);
        if (sinking && feet > top) {
            /* 23:7962 */
            r[5] = r[15] & 0x7f;
            divide(r, 6, 4);
            if (r[4]) r[7]++;
            if (feet > (int16_t)(top + r[7])) continue;
        } else {
            if (feet > top) continue;
            if ((int16_t)(feet + ram[F7]) < top) continue;
        }
        /* 23:79EF */
        set_rr(r, 6, (uint16_t)(top - feet));
        if (ram[F7]) { set(1); ram[DX] = 0; ram[F7] = r[7]; }
        r[1] = ram[F7];
        ram[GROUND] &= 0xf8;
        ram[STATE] &= ~0x28;
        if (ram[F6] & 0x30) {
            unsigned counter = ram[F6] & 0x20 ? 0x2b4 : 0x2b2, keep = (uint16_t)W(counter);
            uint8_t direction = ram[0x2b6];
            set_rr(r, 6, keep);
            platform_offset(r);
            SW(F0, rr(r, 4)); SW(F2, rr(r, 6));
            if (counter == 0x2b4) timer_platforms(); else timer_lift();
            set_rr(r, 6, (uint16_t)W(counter));
            if (counter == 0x2b4 || rr(r, 6)) {
                platform_offset(r);
                SW(PX, W(PX) + rr(r, 4) - W(F0));
                SW(PY, W(PY) + rr(r, 6) - W(F2));
            }
            SW(counter, keep);
            if (counter == 0x2b4) ram[0x2b6] = direction;
        }
        SW(PY, W(PY) + s8(r[1]) - 0xe);
        camera_x(); camera_y();
        *step = 0;
        return;
    }
}

/* 23:64EA: move by the velocities and resolve terrain. */
static void move(void)
{
    int old_x = W(CAM_X) + ram[SX], old_y = W(CAM_Y) + ram[SY];
    int step;
    if ((ram[VX] & 0x40) && ram[TICK]) step = 0;
    else {
        step = s8(velocity(ram[VX]) + S8(DX));
        /* 23:67C9 */
        SW(PX, W(CAM_X) + ram[SX]);
        SW(PY, W(CAM_Y) + ram[SY] + 0xe);
        track_r[1] = (uint8_t)step;
        tracks();
        step = s8(track_r[1]);
        SW(PX, W(CAM_X) + ram[SX]);
        SW(PY, W(CAM_Y) + ram[SY] + 0xe);
        block_walls(&step);
        SW(PX, W(CAM_X) + ram[SX]);
        SW(PY, W(CAM_Y) + ram[SY] + 0xe);
        ram[F7] = (uint8_t)step;
        while (each_metatile(sideways, &step, 0)) {}
        spring_sides(&step);
        block_walls(&step);
        track_r[1] = (uint8_t)step;
        tracks();
        step = s8(track_r[1]);
    }
    SW(PX, W(CAM_X) + ram[SX] + step);
    camera_x();
    /* A camera boundary clips position, unlike a wall it does not stop
     * VX. Discard only momentum directed out of the playable area. */
    if (normal_stride() &&
        ((step < 0 && W(CAM_X) == W(0x233) && ram[SX] == 0x14) ||
         (step > 0 && W(CAM_X) == W(0x235) && ram[SX] == 0xb4))) {
        /* Signed zero keeps the next acceleration pointed into the edge
         * even on walk frames which supply no replacement velocity. */
        ram[VX] = step < 0 ? 0x80 : 0;
        ram[DX] = ram[SLOPE] = 0;
        SW(PX, W(CAM_X) + ram[SX]);
    }
    if ((ram[VY] & 0x40) && ram[TICK]) step = 0;
    else if (ram[STATE] & 1) step = 0;
    else {
        step = s8(velocity(ram[VY]) + S8(DY));
        track_r[1] = (uint8_t)step;
        tracks_vertical();
        step = s8(track_r[1]);
        SW(PX, W(CAM_X) + ram[SX]);
        SW(PY, W(CAM_Y) + ram[SY] + 0xe);
        if (ram[STATE] & 1) {
            /* 23:6565: got on a track. */
        } else if (step < 0) {
            block_floors(&step);
            SW(PX, W(CAM_X) + ram[SX]);
            SW(PY, W(CAM_Y) + ram[SY] + 0xe);
            ram[GROUND] &= ~0x80;
            if (each_metatile(ceiling, &step, 1)) ram[GROUND] &= ~0xc0;
        } else {
            if (!(ram[GROUND] & 0x40)) {
                ram[GROUND] &= ~0x80;
                if (each_metatile(landing, &step, 0)) ram[GROUND] &= ~0xc0;
                else if (!(ram[GROUND] & 0x40)) leave_ground();
            }
            ram[GROUND] &= ~0x40;
            block_floors(&step);
            platforms(&step);
            moving_platforms(&step);
        }
    }
    SW(PY, W(CAM_Y) + ram[SY] + step);
    camera_y();
    ram[0x237] = (uint8_t)(old_x - W(PX));
    ram[0x238] = (uint8_t)(old_y - W(PY));

}

/* 29:6EF4: walk, fast walk and run by speed; stop when the speed is zero. */
static void pace(void)
{
    if (!(ram[ACTION_FLAGS] & 8)) return;
    if (ram[STATE] & 8) {
        if (!(ram[VY] & 0x80) || (ram[VY] & 0x1f) < 0x1f) return;
        if (s8(S8(DY) - (ram[VY] & 0x1f)) < -8) return;
        set(0x1b);
        return;
    }
    int speed = s8(velocity(ram[VX]) + S8(DX));
    if (!speed) {
        ram[STATE] = (ram[STATE] & ~0x10) | (ram[STATE] & 4 ? 0x10 : 0);
        if (ram[ACTION] == 0) return;
        if (ram[HELD] & 0x0c) { if (ram[ACTION] != 1) set(1); return; }
        ram[ACTION] = 0;
        unsigned g = ram[GROUND] & 7;
        if (g) {
            ram[ACTION] = 1;
            if (g >= 3 && g <= 5) {
                ram[STATE] = (ram[STATE] | 8) & ~1;
                SW(PY, W(PY) + 1);
                ram[SY]++;
            }
        }
        set_action(1);
        return;
    }
    ram[STATE] &= ~0x10;
    if (speed < 0) { ram[STATE] |= 0x10; speed = -speed; }
    unsigned a = ram[ACTION];
    if (a == 0xa) return;
    if (a == 1) { if (speed >= 8 && a != 0x1a) set(0x1a); return; }
    if (a == 0x1a) {
        if (speed >= 0x1d) { if (a != 2) set(2); }
        else if (speed < 8) set(1);
        return;
    }
    if (speed < 8 && a != 0x1a) set(0x1a);
}

/* 29:7225: does the 15h-pixel box at F2/F4 overlap w x h at (x, y)? */
static int box_overlap(int x, int y, unsigned w, unsigned h)
{
    int bx = W(F2), by = W(F4);
    if (x >= bx ? s16(bx + 0x15) < x : s16(x + w) < bx) return 0;
    if (y >= by ? s16(by + 0x15) < y : s16(y + h) < by) return 0;
    return 1;
}

/* 29:6F94: pass a checkpoint of 29:6B0E; 02C4 keeps one bit per checkpoint. */
static void checkpoints(void)
{
    unsigned list = rw(0x29, 0x6b0e + 2 * ram[LEVEL]), n = rb(0x29, list), bit = 1;
    int px = s16(W(PX) - 20), py = W(PY);
    int dx = S8(0x237) >> 1, dy = S8(0x238) >> 1;
    for (unsigned p = list + 5; n; --n, p += 4, bit = (bit << 1) & 0xff) {
        int x = s16(rw(0x29, p)), y = s16(rw(0x29, p + 2)), hit = 0;
        SW(F2, px); SW(F4, py);
        for (unsigned k = 0; k < 3 && !hit; ++k) {
            hit = box_overlap(x, y, 0x10, 0x30);
            if (!hit) { SW(F2, W(F2) + dx); SW(F4, W(F4) + dy); }
        }
        if (!hit || (ram[0x2c4] & bit)) continue;
        ram[0x2c4] |= bit;
        sound(0x84);
        return;
    }
}

/* 29:6E93: the timers of the pause codes. */
static void special_timers(void)
{
    if ((ram[0x2b6] & 0x40) && !--ram[0x2c2]) ram[0x2b6] &= ~0x40;
    if ((ram[0x2c3] & 0x40) && !ram[0x2c0]) { ram[0x2c3] &= ~0x40; ram[0x2c1] = 0x28; }
    if (ram[0x20a] & 1) ram[0x2c0] = 1;
}

/* 29:7018: water zones from 29:703C. */
static void water(void)
{
    unsigned t = 0x703c + 6 * ram[LEVEL];
    int x = W(PX), y = W(PY);
    if (x >= s16(rw(0x29, t)) && y >= s16(rw(0x29, t + 2)) && x < s16(rw(0x29, t + 4)))
        ram[GROUND] |= 0x20;
    else ram[GROUND] &= ~0x20;
}

/* 29:6D3F */
static void idle_count(void)
{
    unsigned n = ram[ACTION] >= 0x21 ? ram[0x2b7] : 0;
    if (n != 0xff) n++;
    ram[0x2b7] = n;
    if (W(PX) > 0x1820) ram[0x2b6] |= 1;
}

/* 24:6245: collect rings within 16h pixels of three points along the last
 * step (24:62B8). Bits of 025E mark the rings still in place. F2/F4 keep
 * the last point tested; 24:6307 uses it for the lost rings. */
void player_rings(void)
{
    int dx = S8(0x237) >> 2, dy = S8(0x238) >> 2;
    ram[F0] = (uint8_t)dx; ram[F1] = (uint8_t)dy;
    unsigned list = rw(0x24, 0x647c + 2 * ram[LEVEL]);
    unsigned count = rb(0x2c, list);
    for (unsigned i = 0; i < count; ++i) {
        unsigned byte = 0x25e + (i >> 3), bit = 1 << (i & 7);
        if (!(ram[byte] & bit)) continue;
        int rx = s16(rw(0x2c, list + 1 + 4 * i)), ry = s16(rw(0x2c, list + 3 + 4 * i)), hit = 0;
        SW(F2, W(PX)); SW(F4, W(PY));
        for (unsigned k = 0; k < 3 && !hit; ++k) {
            int ex = s16(W(F2) - rx), ey = s16(W(F4) - ry);
            hit = ex >= -0x16 && ex <= 0x16 && ey >= -0x16 && ey <= 0x16;
            if (!hit) { SW(F2, W(F2) + dx); SW(F4, W(F4) + dy); }
        }
        if (!hit) continue;
        ram[byte] &= ~bit;
        int total = W(0x25a) + 1;
        SW(0x25a, total);
        if (total == 100 && ram[0x210] < 9) ram[0x210]++;
        sound(0x80);
    }
}

/* 23:6602: the lift phase 02B2 runs from 0 to 960h by 60h. */
static void timer_lift(void)
{
    int a = W(0x2b2) + 0x60;
    SW(0x2b2, a > 0x960 ? 0 : a);
}

/* 23:661C: the platform phase 02B4 swings between 0 and 960h by 3Ch;
 * 02B6 bit 1 is the direction. */
static void timer_platforms(void)
{
    int b = W(0x2b4);
    if (!(ram[0x2b6] & 2)) {
        b += 0x3c;
        if (b >= 0x960) { ram[0x2b6] |= 2; b = 0x960; }
    } else {
        b -= 0x3c;
        if (b <= 0) { ram[0x2b6] &= ~2; b = 0; }
    }
    SW(0x2b4, b);
}

static void timers(void)
{
    timer_lift();
    timer_platforms();
}

/* 23:7DF4: move the LCD row a quarter of the way to `row`. */
static void recenter(unsigned row)
{
    int d = s8(row - ram[SY]);
    if (!d) return;
    ram[0x2c6] |= 0x10;
    d >>= 2;
    ram[SY] += d;
    SW(CAM_Y, W(CAM_Y) - d);
    if (ram[SY] == 0x56) ram[0x2c6] &= ~0x10;
}

/* 23:7DBB: looking up or down moves the view, then it returns. */
static void look(void)
{
    if (ram[ACTION] == 0x19) recenter(0x8c);
    else if (ram[ACTION] == 0x11) recenter(0x19);
    else if (ram[0x2c6] & 0x10) recenter(0x56);
}

/* 23:7D7D and 23:7DDA after the drawing pass: the arena camera of a boss
 * (02D6 bit 0 moves it by 02CE, bit 1 the player's column by 02CF, bit 2
 * keeps the view low while the player stands). */
void player_arena(void)
{
    unsigned flags = ram[0x2d6];
    if (flags & 1) {
        SW(CAM_X, W(CAM_X) + S8(0x2ce));
        if (flags & 2) {
            int x = ram[SX] + S8(0x2cf);
            if (x < 0x14) { ram[SX] = 0x14; SW(0x233, W(CAM_X)); }
            else if (x > 0xb4) ram[SX] = 0xb4;
            else ram[SX] = (uint8_t)x;
        }
    }
    if (ram[STATE] & 8) return;
    if (!(ram[0x2d6] & 4)) return;
    recenter(0x8c);
    ram[0x2c6] &= ~0x10;
}

void player_update(unsigned keys)
{
    decode_input(keys);
    animate();
    transitions();
    velocities();
    move();
    timers();
    /* 29:70AB; 29:7623 restarts it when a handle lets go. */
    do {
        pace();
        checkpoints();
        water();
        objects_count();
        objects_switch();
        idle_count();
        objects_reset();
        special_timers();
    } while (objects_contact());
    camera_x();
    camera_y();
    look();

}

void player_pose(void)
{
    int x = ram[SX], y = ram[SY];
    pose_offset(&x, &y);
    ram[SX] = (uint8_t)x; ram[SY] = (uint8_t)y;
    SW(PX, W(CAM_X) + ram[SX]);
    SW(PY, W(CAM_Y) + ram[SY]);
}

int player_hurt(void)
{
    if (ram[0x2c6] & 8) return 1;
    if (ram[ACTION_FLAGS] & 0x10) {
        if (!(ram[0x2b6] & 4)) return 0;
        ram[0x2b6] &= ~4;
        if (ram[0x2b6] & 0x20) return 1;
        ram[0x2c0] = 0;
    }
    unsigned n = ram[0x2c0];
    if (!n) {
        set(0x0c);
        ram[STATE] = (ram[STATE] | 8) & ~2;
        ram[VX] = ram[STATE] & 4 ? 0x2a : 0xaa;
        ram[VY] = 0xbc;
        ram[AIR] = ram[DY] = 0;
    }
    ram[ACTION_FLAGS] &= ~0x10;
    ram[0x2c0] = (uint8_t)++n;
    if (n > ram[0x2c1]) { ram[0x2c0] = 0; ram[ACTION_FLAGS] |= 0x10; }
    return 0;
}

void player_set_action(unsigned action) { set(action); }

/* 23:6220 moves the drawing position by the ground class. */
static void pose_offset(int *x, int *y)
{
    unsigned g = ram[GROUND] & 7;
    if (!g) return;
    if (!(g & 4)) { *x -= 14; if (g & 1) *x += 4; }
    else if (g & 3) { *x += 14; if (g & 1) *x -= 4; }
    *y += 4;
    if (g == 1 || g == 7) return;
    *y += 10;
    if (g == 2 || g == 6) return;
    *y += 10;
    if (g == 4) *y += 6;
}

static int hidden;

/* The frame record chosen by the last drawing pass: bank 25 below 8000h
 * (the tables of 25:61FA and 25:6251), bank 27 above. */
static unsigned frame_record;

static unsigned frame_byte(unsigned a) { return rb(a < 0x8000 ? 0x25 : 0x27, a); }

/* 25:62A6: is |r1| below a quarter of |r0|? */
static int steeper(uint8_t r0, uint8_t r1)
{
    r0 = (uint8_t)(magnitude(r0) >> 2);
    return (int8_t)magnitude(r1) < (int8_t)r0;
}

void player_blink(void)
{
    /* 25:603D: without damage protection the sprite shows every other pass. */
    hidden = 0;
    if (!(ram[ACTION_FLAGS] & 0x10) && ram[ACTION] != 0x0d) {
        ram[0x2b6] ^= 0x10;
        hidden = !(ram[0x2b6] & 0x10);
        if (hidden) return;
    }
    /* 25:6054: the frame, and 00EC bits 6-7 as the base flips. */
    ram[STATE] &= 0x3f;
    if (!(ram[ACTION_FLAGS] & 0x40)) {
        frame_record = (uint16_t)(W(0x22b) + 5 * ram[FRAME]);
        return;
    }
    if (ram[ACTION] >= 7 && ram[ACTION] <= 0x0a) {
        /* 25:61FA: rolling in the air, by the direction of the last step. */
        unsigned r = 0x7450 + 0x14 * ram[FRAME];
        uint8_t dx = ram[0x237], dy = ram[0x238];
        if (!steeper(dx, dy)) {
            r += steeper(dy, dx) ? 8 : 4;
            if (dy & 0x80) r += 8;
        }
        if (!(dx & 0x80)) ram[STATE] ^= 0x40;
        if (ram[STATE] & 4) ram[STATE] ^= 0x40;
        frame_record = r;
        return;
    }
    /* 25:6251: on the ground, by the slope class (00EE bits 0-1) and its
     * direction (bit 2). */
    unsigned table = 2 * ram[CHARACTER] + (ram[ACTION] == 2 ? 6 : 0);
    unsigned r = rw(0x25, 0x629a + table);
    r += (uint8_t)(ram[FRAME] << 4 | ram[FRAME] >> 4);
    unsigned slope = ram[GROUND] & 3;
    if (ram[STATE] & 4) {
        if (slope & 1) slope ^= 2;
        if (slope & 3) ram[STATE] |= 0xc0;
    }
    r += slope << 2;
    if (ram[GROUND] & 4) ram[STATE] ^= 0xc0;
    frame_record = (uint16_t)r;
}

void player_draw(int dx, int dy)
{
    if (hidden) return;
    /* 25:6069 */
    unsigned frame = frame_record;
    unsigned desc = frame_byte(frame) << 8 | frame_byte(frame + 1);
    unsigned hx = frame_byte(frame + 2), hy = frame_byte(frame + 3);
    unsigned flips = ram[STATE] & 0xc0;
    if (ram[STATE] & 4) flips ^= ram[ACTION] == 0x1f ? 0xc0 : 0x40;
    if (hx & 0x80) flips ^= 0x40;
    if (hy & 0x80) flips ^= 0x80;
    int sx = ram[SX], sy = ram[SY];
    pose_offset(&sx, &sy);
    unsigned id = video_descriptor(desc);
    int w = video_sprite_width(id), h = video_sprite_height(id);
    int x = flips & 0x40 ? sx - (w - (int)(hx & 0x7f)) : sx - (int)(hx & 0x7f);
    int y = flips & 0x80 ? sy - (h - (int)(hy & 0x7f)) : sy - (int)(hy & 0x7f);
    video_sprite(id, x + dx, y + dy, (flips & 0x40 ? SPRITE_HFLIP : 0) | (flips & 0x80 ? SPRITE_VFLIP : 0),
                 ram[ACTION] == 0x0d ? 1 : 2);
}
