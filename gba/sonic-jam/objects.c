/* Placed objects reimplemented from banks 29 (behaviour) and 25 (drawing).
 *
 * Record +5 of the level directory (27:8630) lists groups: a bank 27
 * pointer and the X/Y origin of a box. The box starts with its width and
 * height, then a count and five-byte objects (type, X, Y). Objects are
 * numbered across the groups; 02C8 holds one state byte per object
 * (initial values at 29:6BB6). 029F bit 7 marks a boss fight.
 *
 * The player touches an object when a 15h-pixel box at its LCD position,
 * moved three times by half the last step, overlaps the type's size
 * (27:9538). The handler (29:71F5) changes the action and takes over the
 * position while 00EC bit 1 is set. 023D is the object, 023F its type,
 * 022F/0231 its position, 023E counts updates in contact before a grab.
 */
#include "objects.h"
#include "enemies.h"
#include "player.h"
#include "sonic.h"
#include "audio.h"
#include "video.h"

enum {
    LEVEL = 0xde, ACTION = 0xdf, VX = 0xe1, VY = 0xe2, DX = 0xe3, DY = 0xe4, TICK = 0xe6,
    FRAME = 0xe7, HELD = 0xea, STATE = 0xec, GROUND = 0xee, AIR = 0xef, PX = 0xfc, PY = 0xfe,
    OBJECT = 0x23d, CONTACT = 0x23e, TYPE = 0x23f, STATES = 0x2c8
};

static unsigned U(unsigned a) { return ram[a] << 8 | ram[a + 1]; }
static void SU(unsigned a, unsigned v) { ram[a] = (uint8_t)(v >> 8); ram[a + 1] = (uint8_t)v; }
static int S16(unsigned v) { return (int16_t)v; }
static void sound(unsigned id) { sonic_sound(id); }

static unsigned groups(void) { return rw(0x27, 0x8630 + 13 * ram[LEVEL] + 5); }

/* 29:791B: is the group box near the player (F0-F7 are kept)? */
static int near(unsigned entry)
{
    unsigned box = rw(0x27, entry);
    int w = S16(rw(0x27, box)), h = S16(rw(0x27, box + 2));
    int x = S16(rw(0x27, entry + 2)), y = S16(rw(0x27, entry + 4));
    int px = S16(U(PX)), py = S16(U(PY));
    if (x > px ? x > S16(px + 0xc8) : S16(x + w) < S16(px - 0xc8)) return 0;
    if (y > py ? y > S16(py + 0xa0) : S16(y + h) < S16(py - 0xa0)) return 0;
    return 1;
}

void objects_count(void)
{
    /* 29:7267 with the type/limit pairs of 29:72EC. */
    if (ram[0x29f] & 0x80) return;
    unsigned list = groups(), n = rb(0x27, list), state = STATES;
    for (unsigned g = 0; g < n; ++g) {
        unsigned entry = list + 1 + 6 * g, box = rw(0x27, entry), count = rb(0x27, box + 4);
        if (!near(entry)) { state += count; continue; }
        for (unsigned i = 0, p = box + 5; i < count; ++i, p += 5, ++state) {
            unsigned type = rb(0x27, p), pairs = rb(0x29, 0x72ec);
            for (unsigned k = 0; k < pairs; ++k) {
                if (rb(0x29, 0x72ed + 2 * k) != type) continue;
                unsigned limit = rb(0x29, 0x72ee + 2 * k), v = ram[state & 0x3ff];
                if (v <= limit) ram[state & 0x3ff] = ++v > limit ? 0 : v;
                break;
            }
        }
    }
}

void objects_switch(void)
{
    /* 29:6D69: crossing a marker of record +7 (bank 2E) toggles a bit of
     * 0241-0244 by the direction of the step. */
    int step = sbyte(ram[0x237]);
    unsigned reach = ram[0x237] & 0x80 ? 0xff9d : 0x63;
    unsigned from = U(PX), to = from + step;
    unsigned p = rw(0x27, 0x8630 + 13 * ram[LEVEL] + 7), n = rb(0x2e, p++);
    for (; n; --n) {
        unsigned kind = rb(0x2e, p), at = rw(0x2e, p + 1);
        p += 9;
        if (!(kind & 0x80)) continue;
        if (kind & 0x40) p += 0x10;
        p += 4;
        at += reach;
        unsigned crossed = (S16(at) > S16(from)) ^ (S16(at) > S16(to));
        if (!crossed) continue;
        unsigned index = n - 1, mask = 1 << (index & 7), byte = 0x241 + (index >> 3);
        if (reach & 0x80) ram[byte] &= ~mask;
        else ram[byte] |= mask;
    }
}

void objects_reset(void)
{
    /* 29:6DEA: objects more than 210h left or 190h right of the player,
     * and all objects of distant groups, return to their initial state. */
    if (ram[0x29f] & 0x80) return;
    unsigned initial = rw(0x29, 0x6bb6 + 2 * ram[LEVEL]);
    unsigned list = groups(), n = rb(0x27, list), state = STATES;
    for (unsigned g = 0; g < n; ++g) {
        unsigned entry = list + 1 + 6 * g, box = rw(0x27, entry), count = rb(0x27, box + 4);
        int close = near(entry);
        for (unsigned i = 0, p = box + 5; i < count; ++i, p += 5, ++state, ++initial) {
            if (close) {
                if ((ram[STATE] & 2) && state - STATES == ram[OBJECT]) continue;
                int x = S16(rw(0x27, p + 1)), left = S16(U(PX) - 0x210);
                if (left <= x && S16(left + 0x3a0) >= x) continue;
            }
            ram[state & 0x3ff] = rb(0x29, initial);
        }
    }
}

/* 29:7225: does the 15h box at F2/F4 overlap w x h at (x, y)? It leaves
 * the larger of the two Y values in rr6 (overlap_rr6). */
static unsigned overlap_rr6;
static int overlap(int x, int y, unsigned w, unsigned h)
{
    int bx = S16(U(0xf2)), by = S16(U(0xf4));
    if (x >= bx ? S16(bx + 0x15) < x : S16(x + w) < bx) return 0;
    overlap_rr6 = (uint16_t)(y >= by ? y : by);
    if (y >= by ? S16(by + 0x15) < y : S16(y + h) < by) return 0;
    return 1;
}

static void set(unsigned action) { player_set_action(action); }

/* The common start of a grab: count the updates in contact first. */
static int ready(void)
{
    if (ram[CONTACT] & 4) { ram[CONTACT] = 0; return 1; }
    ram[CONTACT]++;
    return 0;
}

static void release(void) { ram[STATE] &= ~2; ram[TYPE] = 0xff; }
static unsigned object_x(void) { return U(0x22f); }
static unsigned object_y(void) { return U(0x231); }
#define OBJECT_STATE ram[(STATES + ram[OBJECT]) & 0x3ff]

/* 29:72FF (type 0) and 29:7646 (type 6): swing around a pole. */
static void swing(unsigned first, unsigned table, unsigned dx, unsigned dy, unsigned up, unsigned side)
{
    unsigned x = object_x(), y = object_y();
    if (!(ram[STATE] & 2)) {
        if (!ready()) return;
        set(0x13);
        ram[TICK]++;
        ram[STATE] |= 2;
        SU(PX, x + dx); SU(PY, y + dy);
        ram[DX] = ram[DY] = 0;
        OBJECT_STATE = first;
        return;
    }
    if (ram[ACTION] == 0x13) {
        unsigned f = ram[FRAME];
        if ((ram[STATE] & 4) && (f & 1)) f ^= 2;
        OBJECT_STATE = (uint8_t)(f + first);
        unsigned d = rw(0x29, table + 2 * f);
        SU(PX, x + sbyte(d >> 8)); SU(PY, y + sbyte(d));
        return;
    }
    if (first == 1) {
        ram[AIR] = 0; ram[DY] = up; ram[VY] |= 0x1e; ram[VX] |= side;
    } else {
        ram[VY] |= 0x13; ram[VX] |= side;
    }
    release();
    OBJECT_STATE = 0;
}

/* 29:73A0 (type 1): hang from a bar. */
static void bar(void)
{
    unsigned y = object_y();
    if (!(ram[STATE] & 2)) {
        if (!ready()) return;
        ram[ACTION] = 0x16;
        if (ram[0x238] & 0x80) { ram[ACTION]++; y -= 0x14; }
        set(ram[ACTION]);
        ram[TICK]++;
        ram[STATE] |= 2;
        SU(PY, y + 0x1d);
        ram[DX] = ram[DY] = ram[VX] = ram[VY] = ram[AIR] = 0;
    }
    if (ram[ACTION] == 0x16 || ram[ACTION] == 0x17) return;
    ram[VY] = 0x1d;
    if (ram[ACTION] == 0x12) { ram[VY] |= 0x80; ram[DY] = 0xe8; }
    release();
}

/* 29:7407 / 29:7425 (types 2, 16h): sideways springs. */
static void side_spring(int left)
{
    set(2);
    ram[VX] = left ? 0xde : 0x5e;
    SU(PX, U(PX) + (left ? -0xa : 0xa));
    ram[DX] = 0;
    if (left) ram[STATE] |= 0x14;
    else ram[STATE] &= ~0x14;
    ram[TYPE] = 0xff;
    sound(0x82);
}

/* 29:7440 (types 3, 7, 8, 9) and 29:746C (types 0Bh, 17h): springs. */
static void spring(unsigned type)
{
    set(0x12);
    ram[STATE] |= 8;
    ram[AIR] = 0;
    if (type == 0x0b || type == 0x17) {
        ram[VX] = type == 0x17 ? 0x9f : 0x1f;
        ram[VY] = 0x9f;
        ram[DY] = 0xe2;
    } else {
        ram[VY] = 0x9f;
        ram[DY] = type == 3 ? 0xe2 : type == 7 ? 0x9c : 0xc6;
    }
    ram[TYPE] = 0xff;
    sound(0x82);
}

/* 29:7492 (type 4): ride a lift on a rope; the state keeps the side in
 * bit 7 and the height in 20h-pixel steps. */
static void lift(void)
{
    unsigned x = object_x(), y = object_y();
    if (!(ram[STATE] & 2)) {
        if (!ready()) return;
        if (!(ram[0x238] & 0x80)) { ram[CONTACT] = 4; return; }
        x += 0x2d;
        unsigned v = OBJECT_STATE & 0x7f;
        OBJECT_STATE = v;
        if (S16(x) < S16(U(PX))) {
            x += 0x2a;
            if (S16(x) > S16(U(PX))) { ram[CONTACT] = 4; return; }
            OBJECT_STATE = v | 0x80;
        }
        ram[CONTACT] = 0;
        set(0x15);
        ram[STATE] |= 2;
        x = object_x();
        if (OBJECT_STATE & 0x80) x += 0x64;
        SU(PX, x + 0xa);
        SU(PY, y + 0x16 + (OBJECT_STATE & 0x7f) * 0x20);
        ram[DY] = ram[VX] = ram[VY] = ram[AIR] = 0;
        return;
    }
    if (ram[ACTION] == 7 || ram[ACTION] == 8) {
        /* 29:7550: jump off. */
        if (ram[HELD] & 0x0e) {
            if (ram[HELD] & 2) { release(); return; }
            ram[VX] = ram[HELD] & 8 ? 0x50 : 0xd0;
        }
        ram[VY] = 0xcc;
        ram[DY] = 0xe8;
        release();
        return;
    }
    if (ram[ACTION] != 0x14 || !(OBJECT_STATE & 0x7f)) return;
    if (ram[FRAME] == 4) OBJECT_STATE--;
    SU(PY, (OBJECT_STATE & 0x7f) * 0x20 + y + rb(0x29, 0x756f + ram[FRAME]));
}

/* 29:7574 (type 5): a rotating handle carries the player along a curve. */
static int handle(void)
{
    unsigned x = object_x(), y = object_y();
    unsigned v = OBJECT_STATE;
    if (!(ram[STATE] & 2)) {
        if (v > 3) return 0;
        if (!ready()) return 0;
        set(0x15);
        ram[STATE] = (ram[STATE] | 2) & ~4;
        SU(PX, x + 7); SU(PY, y + 8);
        ram[DX] = ram[DY] = ram[VX] = ram[VY] = ram[AIR] = 0;
        OBJECT_STATE = 3;
        return 0;
    }
    if (ram[ACTION] != 7 && ram[ACTION] != 8) {
        if (!v) v = 3;
        OBJECT_STATE = ++v;
        if (v <= 0x63) {
            unsigned k = (v - 4) & 0xff, dx, dy;
            if (ram[LEVEL] & 1) { dx = k * 0xa; dy = (k << 1) & 0xff; }
            else { dx = k * 0xc; dy = (k * 0x3c) / 0x38; }
            SU(PX, x + dx + 7); SU(PY, y + dy + 8);
            return 0;
        }
        set(7);
    }
    OBJECT_STATE = 0x64;
    release();
    ram[(STATES + ram[OBJECT] + 1) & 0x3ff] = 0;
    return 1;
}

/* 29:76EC (type 0Ah): a turning platform; its state comes from 29:7267. */
static void turntable(void)
{
    unsigned v = OBJECT_STATE;
    if (!(ram[STATE] & 2)) {
        if (!v) return;
        v--;
        if (v == 8) return;
        if (v > 8) v = 0xf - v;
        unsigned p = 0x77cc + 4 * v;
        int x = S16(object_x() + sbyte(rb(0x29, p))), y = S16(object_y() + sbyte(rb(0x29, p + 1)));
        if (!overlap(x, y, rb(0x29, p + 2), rb(0x29, p + 3))) return;
        if (!ready()) return;
        set(0x15);
        ram[TICK]++;
        ram[STATE] |= 2;
        ram[DX] = ram[DY] = 0;
        /* On the grab, 29:7763 reads its state through rr6 as 29:7225 left
         * it: the internal RAM at that Y value. */
        v = overlap_rr6 < 0x400 ? ram[overlap_rr6] : 0;
    } else v = OBJECT_STATE;
    if (ram[ACTION] == 0x15) {
        unsigned r = v;
        if (r > 7) r = 0xf - r;
        unsigned d = rw(0x29, 0x77bc + 2 * r);
        SU(PX, object_x() + (d >> 8)); SU(PY, object_y() + (d & 0xff));
        return;
    }
    ram[CONTACT] = 2;
    ram[DY] = 0xf0;
    ram[VY] |= 0x93;
    ram[VX] |= 0x93;
    if (OBJECT_STATE && OBJECT_STATE <= 7) ram[VX] &= ~0x80;
    release();
}

/* 29:77EC (types 0Ch, 0Fh): bounce on top while falling. */
static void bumper(void)
{
    if (!(ram[0x238] & 0x80)) return;
    OBJECT_STATE = 1;
    set(0x12);
    ram[STATE] |= 8;
    ram[VY] = 0x9f;
    ram[AIR] = 0;
    ram[DY] = 0xe2;
    ram[TYPE] = 0xff;
    sound(0x86);
}

/* 29:781F (type 15h): run through a corkscrew. */
static void corkscrew(void)
{
    unsigned x = object_x(), y = object_y(), r0 = 0, f;
    if (!(ram[STATE] & 2)) {
        if (!ready()) return;
        if (ram[ACTION] != 1 && ram[ACTION] != 0x1a && ram[ACTION] != 2) { ram[CONTACT] = 4; return; }
        int dx = S16(U(PX) - x);
        if (dx > 0x20) {
            if (sbyte(U(PY) - y) > 0x10 || (ram[0x237] & 0x80)) { ram[CONTACT] = 4; return; }
            OBJECT_STATE = 1;
            ram[STATE] |= 4;
        } else {
            if (S16(U(PY) - y) < 0x10 || !(ram[0x237] & 0x80)) { ram[CONTACT] = 4; return; }
            OBJECT_STATE = 0;
            ram[STATE] &= ~4;
        }
        ram[CONTACT] = 0;
        set(0x1f);
        ram[STATE] |= 2;
    }
    if (ram[ACTION] == 0x1f) {
        f = ram[FRAME];
        if (OBJECT_STATE & 1) { f = (uint8_t)-(f - 5); r0 = 0xe; }
    } else {
        if (!(OBJECT_STATE & 1)) { ram[GROUND] &= 0xf8; f = 6; }
        else { ram[GROUND] = (ram[GROUND] & 0xf8) | 4; f = 7; }
        ram[VX] = (ram[VX] & ~0x80) | 0x1c;
        ram[STATE] &= ~0x1c;
        release();
        ram[HELD] |= 0x0c;
    }
    unsigned d = rw(0x29, 0x790a + 2 * f);
    SU(PX, x + sbyte(d >> 8));
    SU(PY, y + sbyte((d + r0) & 0xff));
}

/* 29:71B4 */
static int handle_type(unsigned type)
{
    ram[TYPE] = type;
    switch (type) {
    case 0x00: swing(1, 0x7398, 9, 0x32, 0xe0, 0x14); break;
    case 0x01: bar(); break;
    case 0x02: side_spring(1); break;
    case 0x16: side_spring(0); break;
    case 0x03: case 0x07: case 0x08: case 0x09: case 0x0b: case 0x17: spring(type); break;
    case 0x04: lift(); break;
    case 0x05: return handle();
    case 0x06:
        if (OBJECT_STATE == 8) break;
        swing(4, 0x76e4, 0x14, 0x3d, 0, 0x13);
        break;
    case 0x0a: turntable(); break;
    case 0x0c: case 0x0f: bumper(); break;
    case 0x15: corkscrew(); break;
    default: break;
    }
    return 0;
}

int objects_contact(void)
{
    if (ram[STATE] & 2) return handle_type(ram[TYPE]);
    /* 29:70CD */
    ram[0xf6] = 0;
    SU(0xf2, U(0xf8) + ram[0xe8] - 0xa);
    SU(0xf4, U(0xfa) + ram[0xe9] - 0xa);
    int dx = sbyte(ram[0x237]) >> 1, dy = sbyte(ram[0x238]) >> 1;
    unsigned list = groups(), n = rb(0x27, list);
    if (!n) return 0;
    for (unsigned g = 0; g < n; ++g) {
        unsigned entry = list + 1 + 6 * g, box = rw(0x27, entry), count = rb(0x27, box + 4);
        if (!near(entry)) { ram[0xf6] += count; continue; }
        for (unsigned i = 0, p = box + 5; i < count; ++i, p += 5, ram[0xf6]++) {
            unsigned type = rb(0x27, p);
            int x = S16(rw(0x27, p + 1)), y = S16(rw(0x27, p + 3)), y0 = y;
            unsigned w = rb(0x27, 0x9538 + 2 * type), h = rb(0x27, 0x9539 + 2 * type);
            /* 29:71D5 */
            if (S16(x - 0x80) > S16(U(PX)) || S16(x + 0x80 + w) < S16(U(PX))) continue;
            if (type == 4) y = S16(y + (ram[(STATES + ram[0xf6]) & 0x3ff] & 0x7f) * 0x20);
            unsigned keep_x = U(0xf2), keep_y = U(0xf4);
            int hit = 0;
            for (unsigned k = 0; k < 3 && !hit; ++k) {
                hit = overlap(x, y, w, h);
                if (!hit) { SU(0xf2, U(0xf2) + dx); SU(0xf4, U(0xf4) + dy); }
            }
            SU(0xf2, keep_x); SU(0xf4, keep_y);
            if (!hit) continue;
            SU(0x22f, x);
            SU(0x231, type == 4 ? y0 : y);
            ram[OBJECT] = ram[0xf6];
            return handle_type(type);
        }
    }
    ram[CONTACT] = 4;
    return 0;
}

/* 25:6A62: f7 bit 6 flips horizontally, bit 7 vertically. */
static void sprite(unsigned layer, unsigned desc, int x, int y, unsigned f7)
{
    if (f7 == 0xff) return;
    world_sprite(layer, desc, x, y, (f7 & 0x40 ? 1 : 0) | (f7 & 0x80 ? 2 : 0));
}

/* 25:649F: records of flags, X and Y words and a bank 22 descriptor. */
static void records(unsigned layer, unsigned p, unsigned n, int x, int y)
{
    for (; n; --n, p += 7)
        sprite(layer, rw(0x25, p + 5), x + S16(rw(0x25, p + 1)), y + S16(rw(0x25, p + 3)), rb(0x25, p));
}

/* 25:64DA: the lift and, while the player rides it, its rope. */
static void draw_lift(unsigned layer, unsigned p, unsigned n, unsigned index, int x, int y, unsigned state)
{
    unsigned h = state & 0x7f;
    if (!h) { records(layer, p, n, x, y); return; }
    y += h * 0x20;
    if (!(ram[STATE] & 2) || ram[OBJECT] != index || ram[ACTION] != 0x14 || ram[FRAME] == 4) {
        records(layer, p, n, x, y);
        return;
    }
    unsigned f = ram[FRAME], side = state & 0x80;
    sprite(layer, 0x8e9c, x + 8 + (side ? 0x64 : 0), y - 0x14 - (f == 3 ? 0x10 : 0), side ? 0x01 : 0x41);
    sprite(layer, 0x8cc6, x - 2 + (side ? 0x64 : 0), y - 0x14 + rb(0x25, 0x65ea + f), 1);
    sprite(layer, 0x8cc6, x + 0x62 - (side ? 0x64 : 0), y - 0x14 - (f == 3 ? 0x10 : 0), 1);
    unsigned lift = 0x65d2 + 6 * f;
    for (unsigned i = 0; i < 6; ++i, p += 7)
        sprite(layer, rw(0x25, p + 5), x + S16(rw(0x25, p + 1)),
               y + S16(rw(0x25, p + 3)) + sbyte(rb(0x25, lift + i)), rb(0x25, p));
}

/* 25:65EE: a bridge whose pieces fall one after another. */
static void draw_bridge(unsigned layer, unsigned p, unsigned n, int x, int y, uint8_t *state)
{
    unsigned v = *state;
    if (sbyte(v) <= 3 || v > 0x18) { records(layer, p, n, x, y); return; }
    if (v == 0x18) return;
    if (v >= 0x17) *state = 0x18;
    unsigned k = (v - 3) & 0xff;
    y += (((k + 1) << 1) & 0xff) * k;
    unsigned m = k > 8 ? 8 : k;
    for (; m; --m, --n, --k, p += 7) {
        sprite(layer, rw(0x25, p + 5), x + S16(rw(0x25, p + 1)), y + S16(rw(0x25, p + 3)), rb(0x25, p));
        y -= (k << 2) & 0xff;
    }
    if (n) records(layer, p, n, x, y);
}

/* 25:638E */
static void draw_layer(unsigned layer, unsigned table)
{
    unsigned list = groups(), groups_n = rb(0x27, list), index = 0;
    for (unsigned g = 0; g < groups_n; ++g) {
        unsigned entry = list + 1 + 6 * g, box = rw(0x27, entry), count = rb(0x27, box + 4);
        if (!near(entry)) { index += count; continue; }
        for (unsigned i = 0, q = box + 5; i < count; ++i, q += 5, ++index) {
            unsigned type = rb(0x27, q);
            int x = S16(rw(0x27, q + 1)), y = S16(rw(0x27, q + 3));
            unsigned p = rw(0x25, table + 2 * type), n = rb(0x25, p++);
            if (!n) continue;
            if (table != 0x6feb) { records(layer, p, n, x, y); continue; }
            uint8_t *state = &ram[(STATES + index) & 0x3ff];
            unsigned v = *state;
            switch (type) {
            case 0x04: draw_lift(layer, p, n, index, x, y, v); continue;
            case 0x10: case 0x11:
                /* 25:641A: a platform that drops after 14h. */
                if (v < 0x14) { records(layer, p, n, x, y); continue; }
                if (v == 0x1f) continue;
                if (v > 0x1f) { records(layer, p + 0xf, n, x, y); continue; }
                if (v >= 0x1e) *state = 0x1f;
                {
                    unsigned k = (v - 0x13) & 0xff;
                    y += (((k - 1) << 2) & 0xff) * k;
                }
                records(layer, p, n, x, y);
                continue;
            case 0x12: case 0x13: draw_bridge(layer, p, n, x, y, state); continue;
            case 0x14:
                /* 25:665F walks the column-major 8x7 matrix at 25:7239.
                 * Each nonzero cell is a page-48/49 image/mask terrain tile.
                 * 00F2 decreases four after each descending tile. */
                if (v == 0x46) continue;
                if (v >= 0x45 && v <= 0x46) *state = 0x46;
                {
                    unsigned drop = v > 3 && v <= 0x45 ? 2 * (v - 2) * (v - 3) : 0;
                    for (int xx = 0x70; xx >= 0; xx -= 16)
                        for (int yy = 0x60; yy >= 0; yy -= 16) {
                            unsigned tile = rb(0x25, p++);
                            if (tile) world_sprite(layer, 0x801e + 5 * (967 + tile), x + xx, y + yy + drop, 0);
                            if (drop) drop -= 4;
                        }
                }
                continue;
            case 0x0c: case 0x0f:
                if (v == 1) *state = 0;
                break;
            case 0x0d:
                if (state[1] == 8) { state[1] = 9; *state = 0; v = 0; }
                break;
            case 0x05:
                if (v > 3) v = 4;
                break;
            default: break;
            }
            /* 25:6496 */
            records(layer, p + ((v * 7) & 0xff) * n, n, x, y);
        }
    }
}

/* 25:6754: horizontally repeated parallax lists. Header: count/flags,
 * X speed (units of 1/32 pixel), repeat width/drift, height, Y speed
 * (units of 1/16 pixel), base Y, then count * (byte X,Y,word descriptor).
 * 02C5 advances on both calls, even when the row is outside the LCD. */
struct CloudRow {
    unsigned count, drift, speed, width, height, vertical_speed, base_y, phase;
    struct { uint8_t x, y; uint16_t id; } pieces[8];
};
static struct CloudRow cloud_rows[2];
static unsigned clouds_visible;

static void load_clouds(void)
{
    static const uint16_t tables[] = {0x68a1, 0x6915};
    static const uint16_t single_pass[] = {0x9252, 0x8fa5, 0x9239, 0x8ff5, 0x91e4, 0x9167, 0x90d6};
    for (unsigned i = 0; i < COUNT(tables); ++i) {
        struct CloudRow *row = &cloud_rows[i];
        unsigned p = rw(0x25, tables[i] + 2 * ram[LEVEL]);
        row->count = rb(0x25, p); /* At most eight in the supported cartridge. */
        row->drift = rb(0x25, p + 1) & 0x80;
        row->speed = rb(0x25, p + 2);
        row->width = rb(0x25, p + 3);
        row->height = rb(0x25, p + 4);
        row->vertical_speed = rb(0x25, p + 5);
        row->base_y = rw(0x25, p + 6);
        for (unsigned j = 0, q = p + 8; j < row->count; ++j, q += 4) {
            unsigned desc = rw(0x25, q + 2);
            unsigned id = video_descriptor(desc);
            if (ram[LEVEL] & 4)
                for (unsigned k = 0; k < COUNT(single_pass); ++k)
                    if (desc == single_pass[k]) id = 996 + k;
            row->pieces[j].id = id;
            row->pieces[j].x = rb(0x25, q);
            row->pieces[j].y = rb(0x25, q + 1);
        }
    }
    clouds_visible = 0;
}

/* Place the repeating rows from the displayed camera, including at the
 * screen edges. Submit in reverse cartridge order for GBA OBJ priority. */
void objects_show_clouds(int camera_x, int camera_y)
{
    if (!clouds_visible) return;
    for (unsigned i = COUNT(cloud_rows); i--;) {
        const struct CloudRow *row = &cloud_rows[i];
        int y = S16((uint16_t)camera_y * row->vertical_speed / 16 + row->base_y) - camera_y;
        if (y >= 160 || y < -(int)row->height || !row->width || !row->count) continue;
        unsigned offset = (uint16_t)camera_x * row->speed / 32;
        if (row->drift) offset += row->phase * row->width / 256;
        int first = -(int)((uint16_t)offset % row->width);
        int width = (int)row->width;
        int last = first;
        while (last + width < 200) last += width;
        for (int x = last; x >= first; x -= width)
            for (unsigned j = row->count; j--;)
                video_sprite(row->pieces[j].id, x + row->pieces[j].x, y + row->pieces[j].y,
                             SPRITE_CLOUD_CLIP, 3);
    }
}

void objects_draw_back(void)
{
    /* The far layer animation advances in 20:4D9D, before 25:6000. */
    if (ram[LEVEL] < 4 && ram[LEVEL] != 1) ram[0x258] = (ram[0x258] + 4) & 0x3f;
    for (unsigned i = 0; i < COUNT(cloud_rows); ++i)
        if (cloud_rows[i].count) cloud_rows[i].phase = ++ram[0x2c5];
    clouds_visible = 1;
    draw_layer(LAYER_BACK, 0x6f5b);
}

void objects_debris(void)
{
    /* 24:66C6: debris of a rock broken by 23:761C, six frames of three
     * updates each. */
    if (ram[0x2b6] & 8) {
        ram[0x2b6] &= ~8;
        ram[0x257] = 0;
        ram[0x256] = 1;
        sound(0x87);
    } else if (ram[0x256]) {
        unsigned t = ram[0x257] + 1;
        if (t <= 2) ram[0x257] = t;
        else {
            ram[0x257] = 0;
            unsigned f = ram[0x256] + 1;
            ram[0x256] = f >= 7 ? 0 : f;
        }
    }
    /* 24:6746 reloads rr0 with the debris base Y before 675A calls 4ADA.
     * That leaves its high byte in r0, whose low two bits select flips. */
    unsigned f = ram[0x256];
    if (!f) return;
    unsigned list = rw(0x24, 0x6764 + 2 * (f - 1));
    for (unsigned n = rb(0x24, list++); n; --n, list += 4) {
        unsigned d = rw(0x24, list + 2);
        world_sprite(LAYER_RINGS, rw(0x24, list), U(0x252) + sbyte(d >> 8), U(0x254) + sbyte(d), ram[0x254] & 3);
    }
}

void objects_blocks(void)
{
    /* 20:4E8A: the blocks of record +9 still present, and broken monitors. */
    unsigned p = rw(0x27, 0x8630 + 13 * ram[LEVEL] + 9), n = rb(0x27, p++);
    for (; n; --n, p += 5) {
        unsigned flags = rb(0x27, p), i = n - 1;
        int x = S16(rw(0x27, p + 1)), y = S16(rw(0x27, p + 3));
        if (ram[0x2b8 + (i >> 3)] & (1 << (i & 7))) {
            if (flags & 0x10) continue;
            unsigned r = 0x9243 + (((flags - 1) << 3) & 0xff);
            world_sprite(LAYER_RINGS, rw(0x27, r), x - rb(0x27, r + 2), y - rb(0x27, r + 3),
                         flags == 0x85 ? 2 : 0);
        } else if (flags & 0x40)
            world_sprite(LAYER_RINGS, 0x825d, x - 0xe, y - 0x10, 0);
    }
}

/* The lift sprites of 20:4DF5 and the platforms of 24:663F, read once per
 * level (objects_start). */
struct Lift { uint16_t desc; int16_t x, y; uint8_t flips; };
static struct Lift lift_sprite[16];
struct Platform { int16_t x, y; uint8_t high, low; };
static struct Platform platform[16];
static unsigned lift_count, platforms, platform_desc;

/* 20:4E35 draws the scenery list of 20:4DF5 (the descending lifts of
 * levels 00 and 02) 02B2/1Eh pixels lower. The lists hold descriptor
 * records only (20:4466: bit 14 of the record pointer flips X, bit 15 Y).
 * 24:6657 draws the record +3 platforms with width index 0. */
void objects_start(void)
{
    load_clouds();
    lift_count = platforms = 0;
    unsigned list = rw(0x20, 0x4df5 + 2 * ram[LEVEL]);
    if (list) {
        unsigned p = list + 5;
        for (unsigned n = rb(0x24, list + 4); n; --n, p += 6) {
            unsigned pointer = rw(0x24, p);
            int gx = S16(rw(0x24, p + 2)), gy = S16(rw(0x24, p + 4));
            if (pointer & 0x8000) { p += 2; continue; }
            unsigned group = 0x6000 | (pointer & 0x1fff), head = rb(0x24, group), words = head & 0x80;
            unsigned q = group + (words ? 5 : 3);
            for (unsigned e = head & 0x3f; e; --e) {
                int x, y;
                if (words) { x = S16(rw(0x24, q)); y = S16(rw(0x24, q + 2)); q += 4; }
                else { x = rb(0x24, q); y = rb(0x24, q + 1); q += 2; }
                unsigned record = rw(0x24, q), word = rw(0x21, 0x8000 | (record & 0x1fff));
                q += 2;
                if (!(word & 0x8000) || lift_count == COUNT(lift_sprite)) continue;
                struct Lift *l = &lift_sprite[lift_count++];
                l->desc = (uint16_t)(0x8000 | (word & 0x1fff));
                l->x = (int16_t)(gx + x); l->y = (int16_t)(gy + y);
                l->flips = (record & 0x4000 ? 1 : 0) | (record & 0x8000 ? 2 : 0);
            }
        }
    }
    platform_desc = rw(0x24, 0x66c0 + ((ram[LEVEL] >> 1) & 0xfe));
    unsigned p = rw(0x24, 0x663f + 2 * ram[LEVEL]);
    for (unsigned n = rb(0x27, p++); n; --n, p += 8) {
        if (rb(0x27, p) || platforms == COUNT(platform)) continue;
        struct Platform *f = &platform[platforms++];
        f->x = (int16_t)rw(0x27, p + 2); f->y = (int16_t)(rw(0x27, p + 4) - 8);
        f->high = (uint8_t)rb(0x27, p + 6); f->low = (uint8_t)rb(0x27, p + 7);
    }
}

void objects_lift(void)
{
    int drop = U(0x2b2) / 0x1e;
    /* 20:4E35--4E48 publishes the scroll words even with an empty list.
     * After a terminal boss step, 26:74A7 can still read D2 as its part
     * selector before the next script step overwrites that scratch byte. */
    SU(0xd0, U(0xf8));
    SU(0xd2, U(0xfa) - drop);
    for (unsigned i = 0; i < lift_count; ++i) {
        const struct Lift *l = &lift_sprite[i];
        world_sprite(LAYER_RINGS, l->desc, l->x, l->y + drop, l->flips);
    }
}

/* 02B4 divided by the high byte of the motion word moves a platform along
 * X, otherwise divided by the low byte along Y. */
void objects_platforms(void)
{
    unsigned phase = U(0x2b4);
    for (unsigned i = 0; i < platforms; ++i) {
        const struct Platform *f = &platform[i];
        int x = f->x, y = f->y;
        if (f->high) x += (int)(phase / f->high);
        else y += (int)(f->low ? phase / f->low : phase);
        world_sprite(LAYER_FRONT, platform_desc, x, y, 0);
    }
}

void objects_draw_middle(void)
{
    draw_layer(LAYER_MIDDLE, 0x6fbb);
    if (!(ram[0x29f] & 0x80)) draw_layer(LAYER_MIDDLE, 0x6feb);
}

void objects_draw_front(void) { draw_layer(LAYER_FRONT, 0x6f8b); }
