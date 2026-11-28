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
#include "video.h"

enum {
    LEVEL = 0xde, ACTION = 0xdf, CHARACTER = 0xe0, VX = 0xe1, VY = 0xe2, DX = 0xe3, DY = 0xe4,
    SLOPE = 0xe5, TICK = 0xe6, FRAME = 0xe7, SX = 0xe8, SY = 0xe9, HELD = 0xea, PRESSED = 0xeb,
    STATE = 0xec, ACTION_FLAGS = 0xed, GROUND = 0xee, AIR = 0xef,
    F0 = 0xf0, F2 = 0xf2, F3 = 0xf3, F4 = 0xf4, F5 = 0xf5, F6 = 0xf6, F7 = 0xf7,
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

/* 20:488A. Sound is not played yet. */
static void sound(unsigned id) { (void)id; }

void player_start(void)
{
    /* 29:69FE */
    for (unsigned i = 0; i < 8; ++i) ram[0x2b8 + i] = 0xff;
    unsigned d = descriptor(), bank = rb(0x27, d), terrain = rw(0x27, d + 1);
    SW(0x235, rw(bank, terrain) - 0xc8);
    ram[0x2b6] = ram[0x2c5] = ram[0x2c6] = 0;
    SW(0x233, 0); SW(0x25a, 0); SW(0x241, 0); SW(0x239, 0);
    ram[0x20a] = 0;
    ram[SX] = 0x64; ram[SY] = 0x56;
    ram[ACTION] = 0;
    set_action(1);
    ram[STATE] = 0;
    ram[ACTION_FLAGS] |= 0x10;
    ram[VX] = ram[VY] = ram[DX] = ram[DY] = ram[SLOPE] = ram[AIR] = 0;
    ram[HELD] = ram[PRESSED] = ram[0xdd] = 0;
    ram[0x2c1] = 0x28;
    for (unsigned a = 0x2c8; a < 0x380; ++a) ram[a] = 0;
    /* 29:6AC5: the first checkpoint whose 02C4 bit is set, else the start. */
    unsigned list = rw(0x29, 0x6b0e + 2 * ram[LEVEL]);
    unsigned count = rb(0x29, list), entry = list + 1, bit = 1, chosen = entry;
    for (unsigned i = 0, p = entry + 4; i < count; ++i, p += 4, bit <<= 1)
        if (ram[0x2c4] & bit) { chosen = p; break; }
    int x = rw(0x29, chosen), y = rw(0x29, chosen + 2);
    SW(CAM_X, x - 0x78); SW(PX, x - 0x78 + 0x64);
    SW(CAM_Y, y - 0x32); SW(PY, y - 0x32 + 0x64);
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
                    break;
                }
                break;
            }
        }
        if (--n == 0) { ram[GROUND] &= ~0x80; return; }
    }
    static const uint8_t quiet[8] = {0x13, 0x0b, 0x02, 0x13, 0x0a, 0x15, 0x24, 0x1f};
    for (unsigned i = 0; i < 8; ++i)
        if (ram[ACTION] == quiet[i]) { ram[GROUND] &= ~0x80; return; }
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

/* 29:676A: the frame's velocity pair from the action record. */
static void frame_velocity(void)
{
    for (;;) {
        unsigned q = (uint16_t)W(0x229) + 2 * ram[FRAME];
        unsigned vx = rb(0x27, q), vy = rb(0x27, q + 1);
        int apply = 1;
        if (!(ram[STATE] & 2) && !(ram[STATE] & 1) && ram[ACTION] < 0x28) {
            if (ram[STATE] & 8) {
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
            if (!(ram[HELD] & 0x0c)) { decay(); apply = 0; goto vertical; }
            unsigned dir = ram[STATE] & 0x14;
            int against = dir == 0 || dir == 0x14 ? (ram[STATE] & 4) != 0 : (ram[STATE] & 0x10) != 0;
            if (against && !(ram[HELD] & 8)) goto forward;
            if (!against && (ram[HELD] & 8)) goto forward;
            if ((ram[PRESSED] & 0x0c) && ram[ACTION] == 2 && !(ram[GROUND] & 7)) {
                ram[ACTION] = 0xb;
                set_action(1);
                ram[STATE] = (ram[STATE] & ~4) | (ram[STATE] & 0x10 ? 4 : 0);
                sound(0x81);
                continue;
            }
            decay();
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

/* 29:68DF: slope acceleration on the ground. */
static void slope_accel(void)
{
    if (ram[STATE] & 8) { ram[SLOPE] = 0; return; }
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
    if (ram[ACTION] != 0x24 && ram[ACTION] >= 0x21) return;
    ram[DX] += push;
    if (S8(DY) < 0x5c) {
        if (ram[GROUND] & 0x20) ram[DY]--;
        ram[DY] += 8;
    }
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

/* Walk the metatiles of nearby sections (23:6BA3, 23:714E, 23:7422). The
 * visitor sees F0/F2 at the placement origin. It returns nonzero to stop. */
static int each_metatile(Shapes visit, int *step, int feet)
{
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
    int margin = (ram[STATE] & 8) || !(ram[GROUND] & 0x80) ? 0xa : 0;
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
    int margin = (ram[GROUND] & 0x80) && !(ram[STATE] & 8) ? 0 : 0xa;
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
    if (left) { step = (uint8_t)(step - 1); if (S8(F7) < 0) step = (uint8_t)(step + 2); }
    ram[F7] = (uint8_t)step;
    return s8(step);
}

/* 23:6D4A: horizontal movement along ground segments. */
static int ground_shapes(unsigned list, int *step)
{
    unsigned count = rb(0x2e, list);
    if (!ram[F7] || !count) return 0;
    int bx = W(F0), by = W(F2);
    for (unsigned p = list + 1; count; --count, p += 7) {
        shape(p, bx, by);
        unsigned type = ram[F6];
        int f0 = W(F0), f2 = W(F2), w = ram[F4], rise = S8(F5), f7 = S8(F7);
        int px = W(PX), py = W(PY);
        if ((type & 0x10) || !rise) continue;
        if (type & 8) {
            if (!wall_crossed()) continue;
            *step = wall_stop();
            SW(F0, bx); SW(F2, by);
            return 0;
        }
        if (rise < 0) { if (f2 < py || f2 + rise - 1 > py) continue; }
        else if (f2 - 1 > py || f2 + rise < py) continue;
        int from;
        if (f0 >= px) { if (px + f7 <= f0) continue; from = f0; }
        else if (f0 + w > px) from = px;
        else { if (px + f7 >= f0 + w) continue; from = f0 + w; }
        int run = (uint8_t)(from - f0), mag = rise < 0 ? -rise : rise;
        int at = (uint8_t)run * mag;
        if (w) at /= w;
        if (rise < 0) at = -(int)(int8_t)at;
        if (f2 + at != py) continue;
        int target = px + f7, length = (uint8_t)(mag + w);
        int f3, r13, r7;
        if ((unsigned)px >= (unsigned)f0) {
            int back = w ? (uint8_t)(px - f0) * length / w : 0;
            if (target < px - back) {
                /* 23:6F3A */
                if (f0 + w > px) { f3 = 5; r7 = 0; r13 = (uint8_t)(px - f0); }
                else { f3 = 4; r13 = w; r7 = 0; }
                goto slide;
            }
        }
        if ((unsigned)(f0 + w) >= (unsigned)px) {
            int ahead = w ? (uint8_t)(f0 + w - px) * length / w : 0;
            if (px + ahead < target) {
                /* 23:6F29 */
                r7 = w;
                if (f0 < px) { f3 = 6; r13 = (uint8_t)(px - f0); }
                else { f3 = 2; r13 = 0; }
                goto slide;
            }
        }
        {
            int rel = target - f0;
            if (px < f0) {
                f3 = 1; r13 = 0;
                r7 = length ? (uint8_t)rel * w / length : (uint8_t)rel;
            } else if (f0 + w < px) {
                int over = f0 + w - (rel + f0);
                f3 = 3;
                r7 = w - (length ? (uint8_t)over * w / length : 0);
                r13 = w;
            } else {
                f3 = 7;
                int travel = f7 < 0 ? -f7 : f7;
                int along = length ? (uint8_t)travel * w / length : 0;
                if (length && (travel * w) % length) along++;
                r13 = (uint8_t)(px - f0);
                r7 = f7 < 0 ? r13 - along : r13 + along;
            }
        }
slide:
        ram[F3] = f3;
        {
            int y13 = r13, y7 = r7;
            if (w) { y13 = (uint8_t)y13 * mag / w; y7 = (uint8_t)y7 * mag / w; }
            int lift = s8(y7 - y13);
            if (rise < 0) lift = -lift;
            SW(PY, py + lift);
            ram[SY] = (uint8_t)(W(PY) - W(CAM_Y) - 0xe);
        }
        int r1 = *step;
        if (f3 == 1 || f3 == 2) {
            if ((unsigned)r7 < (unsigned)w) {
                r1 = r1 + r7 - r13;
                ram[F7] = 0;
                *step = s8(r1);
                SW(F0, bx); SW(F2, by);
                return 0;
            }
            int beyond = f0 + (uint8_t)(mag + w) - px;
            SW(PX, f0 + w);
            ram[F7] = (uint8_t)(f7 - beyond);
            r1 -= mag;
        } else if (f3 == 3 || f3 == 4) {
            if (f3 == 3) {
                r1 = r13 + (r7 - r13) + (f0 + w - px) * 0;
                ram[F7] = 0;
                *step = s8(r7);
                SW(F0, bx); SW(F2, by);
                return 0;
            }
            int behind = px - f0 + mag;
            SW(PX, f0);
            ram[F7] = (uint8_t)(f7 + behind);
            r1 += rise;
        } else if (f3 >= 7 || r7 == r13) {
            r1 = r1 - f7 + (r7 - r13);
            ram[F7] = 0;
            *step = s8(r1);
            SW(F0, bx); SW(F2, by);
            return 0;
        } else {
            int base = f0;
            if (f7 >= 0) base += w;
            SW(PX, base);
            ram[F7] = (uint8_t)r13;
            r1 = r13 + (r7 - r13);
        }
        *step = s8(r1);
        SW(F0, bx); SW(F2, by);
        ram[GROUND] |= 0x80;
        return 0;
    }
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
        if (ram[F4]) continue; /* 23:6C7E slope sides: not yet reimplemented */
        if (!wall_crossed()) continue;
        *step = wall_stop();
        SW(F0, bx); SW(F2, by);
        return 0;
    }
    SW(F0, bx); SW(F2, by);
    return 0;
}

static int sideways(unsigned list, int *step)
{
    ram[F7] = (uint8_t)*step;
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
                ram[ACTION] = 0x20;
                set_action(1);
                if (ram[ACTION_FLAGS] & 0x20) ram[ACTION_FLAGS] |= 0x20;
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

/* 23:64EA: move by the velocities and resolve terrain. */
static void move(void)
{
    int old_x = W(CAM_X) + ram[SX], old_y = W(CAM_Y) + ram[SY];
    int step;
    if ((ram[VX] & 0x40) && ram[TICK]) step = 0;
    else {
        step = s8(velocity(ram[VX]) + S8(DX));
        SW(PX, W(CAM_X) + ram[SX]);
        SW(PY, W(CAM_Y) + ram[SY] + 0xe);
        while (each_metatile(sideways, &step, 0)) {}
    }
    SW(PX, W(CAM_X) + ram[SX] + step);
    camera_x();
    if ((ram[VY] & 0x40) && ram[TICK]) step = 0;
    else if (ram[STATE] & 1) step = 0;
    else {
        step = s8(velocity(ram[VY]) + S8(DY));
        SW(PX, W(CAM_X) + ram[SX]);
        SW(PY, W(CAM_Y) + ram[SY] + 0xe);
        if (step < 0) {
            ram[GROUND] &= ~0x80;
            if (each_metatile(ceiling, &step, 1)) ram[GROUND] &= ~0xc0;
        } else {
            if (!(ram[GROUND] & 0x40)) {
                ram[GROUND] &= ~0x80;
                if (each_metatile(landing, &step, 0)) ram[GROUND] &= ~0xc0;
                else if (!(ram[GROUND] & 0x40)) leave_ground();
            }
            ram[GROUND] &= ~0x40;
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

/* 24:6245: collect rings within 16h pixels of three points along the last step (24:62B8). */
static void rings(void)
{
    int dx = S8(0x237) >> 2, dy = S8(0x238) >> 2;
    unsigned list = rw(0x24, 0x647c + 2 * ram[LEVEL]);
    unsigned count = rb(0x2c, list);
    for (unsigned i = 0; i < count; ++i) {
        unsigned byte = 0x25e + (i >> 3), bit = 0x80 >> (i & 7);
        if (ram[byte] & bit) continue;
        int rx = s16(rw(0x2c, list + 1 + 4 * i)), ry = s16(rw(0x2c, list + 3 + 4 * i));
        int x = W(PX), y = W(PY), hit = 0;
        for (unsigned k = 0; k < 3 && !hit; ++k, x += dx, y += dy) {
            int ex = x - rx, ey = y - ry;
            hit = ex >= -0x16 && ex <= 0x16 && ey >= -0x16 && ey <= 0x16;
        }
        if (!hit) continue;
        ram[byte] |= bit;
        int total = W(0x25a) + 1;
        SW(0x25a, total);
        if (total == 100 && ram[0x210] < 9) ram[0x210]++;
        sound(0x80);
    }
}

/* 23:6602 and 23:661C: scenery timers. */
static void timers(void)
{
    int a = W(0x2b2) + 0x60;
    SW(0x2b2, a > 0x960 ? 0 : a);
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

void player_update(unsigned keys)
{
    decode_input(keys);
    animate();
    transitions();
    velocities();
    move();
    timers();
    pace();
    water();
    idle_count();
    camera_x();
    camera_y();
    rings();
}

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

/* 25:603A: the action frame relative to the LCD position. */
void player_draw(int dx, int dy)
{
    unsigned frame = (uint16_t)W(0x22b) + 5 * ram[FRAME];
    unsigned desc = rw(0x27, frame), hx = rb(0x27, frame + 2), hy = rb(0x27, frame + 3);
    unsigned flips = ram[STATE] & 0x3f & 0;
    if (ram[STATE] & 4) flips ^= ram[ACTION] == 0x1f ? 0xc0 : 0x40;
    if (hx & 0x80) flips ^= 0x40;
    if (hy & 0x80) flips ^= 0x80;
    int sx = ram[SX], sy = ram[SY];
    pose_offset(&sx, &sy);
    unsigned id = video_descriptor(desc);
    int w = video_sprite_width(id), h = video_sprite_height(id);
    int x = flips & 0x40 ? sx - (w - (int)(hx & 0x7f)) : sx - (int)(hx & 0x7f);
    int y = flips & 0x80 ? sy - (h - (int)(hy & 0x7f)) : sy - (int)(hy & 0x7f);
    video_sprite(id, x + dx, y + dy, (flips & 0x40 ? SPRITE_HFLIP : 0) | (flips & 0x80 ? SPRITE_VFLIP : 0), 2);
}
