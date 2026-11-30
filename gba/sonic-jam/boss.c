/* The enemy pass 26:602E with the boss of each level (029E bit 5).
 *
 * The boss code shares the channel machinery of the ordinary enemies
 * (enemies.c) but passes most values in registers between routines, so it
 * is transcribed register by register: r[] holds r0-r15 and `window` the
 * bank in the 8000-9FFF window (R0x0028). Each function names the
 * cartridge routine it follows (bank 26 unless stated otherwise).
 *
 * 2B:808C points to the arena records of a level, one per boss channel
 * (0282): fourteen bytes with the camera range that starts the fight
 * (26:6792), the left camera limit for it, the X distance from the arena
 * at which the fight runs, the script table, and the arena Y/X. In the
 * fight 0282 selects the channel (00D1 = 2B:804E + 0282 mod 3), and the
 * channel offsets are words (02C8, 02D0) instead of the bytes of the
 * ordinary enemies (028F, 0295).
 */
#include "enemies.h"
#include "player.h"
#include "sonic.h"
#include "audio.h"
#if defined(__arm__) || defined(__thumb__)
#define BOSS_FAST_READ __attribute__((section(".iwram.code")))
#else
#define BOSS_FAST_READ
#endif

static uint8_t r[16] IWRAM;
static unsigned window IWRAM;    /* R0x0028 */
/* R0x003B, the DMA palette of 20:4ADA; 0 stands for E4h. Statics stay
 * uninitialised: rom.ld has no .data section. */
static unsigned shade IWRAM;

/* Expressions rather than cross-mode leaf calls: ARM hot routines and
 * Thumb transcription both inline these byte/word operations. */
#define RR(n) ({ unsigned boss_read_n = (n); (unsigned)(r[boss_read_n] << 8 | r[boss_read_n + 1]); })
#define SET(n, value) do { unsigned boss_set_n = (n), boss_set_v = (value); \
    r[boss_set_n] = (uint8_t)(boss_set_v >> 8); r[boss_set_n + 1] = (uint8_t)boss_set_v; } while (0)
#define U(a) ({ unsigned boss_ram_a = (a); (unsigned)(ram[boss_ram_a] << 8 | ram[boss_ram_a + 1]); })
#define SU(a, value) do { unsigned boss_ram_a = (a), boss_ram_v = (value); \
    ram[boss_ram_a] = (uint8_t)(boss_ram_v >> 8); ram[boss_ram_a + 1] = (uint8_t)boss_ram_v; } while (0)
#define de() ((unsigned)ram[0xde])
#define d1() ((unsigned)ram[0xd1])

/* A data read: RAM, bank 26 in 6000-7FFF, the window bank above. */
BOSS_FAST_READ static unsigned ld(unsigned a)
{
    a &= 0xffff;
    /* SM8500 indirect addresses 00-0F alias the active register bank.
     * The zero HP-table pointers of levels04/08 read r0
     * after the state copy (02h), rather than an unrelated RAM byte. */
    if (a >= 0x8000) return rb(window, a);
    if (a >= 0x6000) return rb(0x26, a);
    if (a < 16) return r[a];
    if (a < 0x400) return ram[a];
    return 0;
}
BOSS_FAST_READ static unsigned ldw(unsigned a)
{
    a &= 0xffff;
    /* Two ROM bytes in one window share their bank/address calculation.
     * Window edges and RAM/register aliases retain the byte-wise path. */
    if (a >= 0x6000 && (a & 0x1fff) != 0x1fff) {
        const uint8_t *p = cart(a >= 0x8000 ? window : 0x26, a);
        return (unsigned)(p[0] << 8 | p[1]);
    }
    return ld(a) << 8 | ld(a + 1);
}
/* MOV rX,(rrN)+ and MOVW rrX,(rrN)+ */
BOSS_FAST_READ static unsigned next(unsigned n) { unsigned v = ld(RR(n)); SET(n, RR(n) + 1); return v; }
BOSS_FAST_READ static unsigned nextw(unsigned n) { unsigned v = ldw(RR(n)); SET(n, RR(n) + 2); return v; }
/* The list searches below read their tables directly (they run for every
 * part of a boss and dominate its cost); they leave the registers that the
 * code after them reads as the cartridge loop does. */
#define table_at(a) (cart_banks + ((window - 0x20) << 13) + ((a) & 0x1fff))
#define word_at(p) ({ const uint8_t *boss_word_p = (p); (unsigned)(boss_word_p[0] << 8 | boss_word_p[1]); })
static void mult(unsigned d, unsigned s) { SET(d, r[d + 1] * (s & 0xff)); }
static void exts(unsigned n) { r[n] = r[n + 1] & 0x80 ? 0xff : 0; }
static uint8_t swap(uint8_t v) { return (uint8_t)(v << 4 | v >> 4); }

/* 20:4ADA at rr12/rr14 with descriptor rr4; r0 bit 0 flips horizontally,
 * bit 1 vertically. */
static void draw(void)
{
    world_sprite_shade(LAYER_ENEMIES, RR(4), (int16_t)RR(12), (int16_t)RR(14), r[0] & 3, shade ? shade : 0xe4);
}

/* 20:5055 with the size in r2/r3 and the box at 00D8/00DA. */
static void b70b0(void) { r[2] = ram[0xf2]; r[3] = ram[0xf3]; enemy_touch(r[2], r[3]); }

/* ---- Bitmaps and channel fields ---- */

static void b73bd(void) { r[5] <<= 1; r[4] = 0; window = 0x2b; }
/* 26:73A8: rr4 = 2 * (0282 mod 3). */
static void b73a8(void)
{
    r[5] = ram[0x282];
    SET(6, 3);
    r[4] = 0;
    unsigned v = RR(4);
    SET(4, v / r[7]);
    r[6] = (uint8_t)(v % r[7]);
    r[5] = r[6];
    b73bd();
}
/* 26:73E8: r4 = the channel of 0282 (2B:8062). */
static void b73e8(void) { b73a8(); SET(10, ldw(0x8062 + RR(4))); r[4] = (uint8_t)next(10); }
/* Channel accessors: r4 = 2 * 00D1, r7 the value. */
static void b6c45(void)
{
    b73e8();
    r[6] = ram[0xf0];
    ram[0xd1] = r[4];
    r[4] <<= 1;
    r[7] = ram[0x289 + d1()];
    r[6] |= 0x10 >> d1();
    ram[0xf0] = r[6];
}
static void b6c73(void) { r[4] = (uint8_t)(d1() << 1); ram[0x289 + d1()] = r[7]; }
static void b6c90(void) { r[4] = (uint8_t)(d1() << 1); r[7] = ram[0x27c + d1()]; }
static void b6cad(void) { r[4] = (uint8_t)(d1() << 1); ram[0x27c + d1()] = r[7]; }
static void b7c7f(void) { b73e8(); ram[0xd1] = r[4]; r[4] <<= 1; r[7] = ram[0x28c + d1()]; }
static void b7c9f(void) { r[4] = (uint8_t)(d1() << 1); ram[0x28c + d1()] = r[7]; }
static void b7cbc(void) { r[4] = (uint8_t)(d1() << 1); r[7] = ram[0x27f + d1()]; }
static void b7cd9(void) { r[4] = (uint8_t)(d1() << 1); ram[0x27f + d1()] = r[7]; }
static void b6da2(void) { r[4] = (uint8_t)(d1() << 1); r[7] = ram[0x290 + 2 * d1()]; }
static void b6dbf(void) { r[4] = (uint8_t)(d1() << 1); ram[0x290 + 2 * d1()] = r[7]; }
static void b7dce(void) { r[4] = (uint8_t)(d1() << 1); r[7] = ram[0x296 + 2 * d1()]; }
static void b7deb(void) { r[4] = (uint8_t)(d1() << 1); ram[0x296 + 2 * d1()] = r[7]; }

/* Nibbles: the high one of a byte is written through SWAP as the cartridge
 * does, which leaves the same result. */
static unsigned get_nibble(unsigned a, int high) { return high ? swap(ram[a]) & 0xf : ram[a] & 0xf; }
static void put_nibble(unsigned a, int high)
{
    if (high) { r[4] = ram[a] & 0xf; r[4] = swap(r[4]); r[4] |= r[7]; r[4] = swap(r[4]); }
    else { r[4] = ram[a] & 0xf0; r[4] |= r[7]; }
    ram[a] = r[4];
}
/* 26:6CCA / 26:6CF0: the step of the script frame. */
static const uint16_t step_at[3] = {0x284, 0x285, 0x285};
static const uint8_t step_high[3] = {1, 0, 1};
static void b6cca(void) { r[4] = (uint8_t)(d1() << 1); r[7] = (uint8_t)get_nibble(step_at[d1()], step_high[d1()]); }
static void b6cf0(void) { put_nibble(step_at[d1()], step_high[d1()]); }
/* 26:7CF6 / 26:7D1C: the step of the sub-object frame. */
static const uint16_t sub_step_at[3] = {0x286, 0x286, 0x288};
static const uint8_t sub_step_high[3] = {0, 1, 1};
static void b7cf6(void) { r[4] = (uint8_t)(d1() << 1); r[7] = (uint8_t)get_nibble(sub_step_at[d1()], sub_step_high[d1()]); }
static void b7d1c(void) { put_nibble(sub_step_at[d1()], sub_step_high[d1()]); }
/* 26:76BC / 26:76FF: the attached part, by 00F0 bit 0. */
static const uint16_t part_at[2][3] = {{0x283, 0x283, 0x284}, {0x287, 0x287, 0x288}};
static const uint8_t part_high[3] = {0, 1, 0};
static void b76bc(void)
{
    r[4] = (uint8_t)(d1() << 1);
    r[5] = ram[0xf0];
    r[7] = (uint8_t)get_nibble(part_at[r[5] & 1][d1()], part_high[d1()]);
}
static void b76ff(void)
{
    unsigned c = d1();
    r[5] = ram[0xf0];
    put_nibble(part_at[r[5] & 1][c], part_high[c]);
}
/* 26:6D30 / 26:6D69 and 26:7D5C / 26:7D95: the X offsets, words in a fight. */
static void x_get(unsigned word, unsigned byte)
{
    r[4] = (uint8_t)(d1() << 1);
    r[5] = ram[0x29e];
    if (r[5] & 0x20) SET(6, U(word + 2 * d1()));
    else r[7] = ram[byte + 2 * d1()];
}
static void x_set(unsigned word, unsigned byte)
{
    r[5] = ram[0x29e];
    r[4] = (uint8_t)(d1() << 1);
    if (r[5] & 0x20) SU(word + 2 * d1(), RR(6));
    else ram[byte + 2 * d1()] = r[7];
}
static void b6d30(void) { x_get(0x2c8, 0x28f); }
static void b6d69(void) { x_set(0x2c8, 0x28f); }
static void b7d5c(void) { x_get(0x2d0, 0x295); }
static void b7d95(void) { x_set(0x2d0, 0x295); }

/* 26:7481: the part number of 00D2, or of 00D3 with 00F0 bit 0. */
static void b7481(void) { r[3] = ram[0xf0] & 1 ? ram[0xd3] : ram[0xd2]; }

/* 26:7049 */
static void b7049(void) { r[4] = 0; ram[0xf2] = 0; }

/* ---- Motion bits in 02AC / 029B (2B:8056 Y, 805C X, 8068/806E clear) ---- */

static void motion_or(unsigned table, unsigned a)
{
    b73a8();
    SET(8, ldw(table + RR(4)));
    r[7] = (uint8_t)next(8);
    r[6] = ram[a] | r[7];
    ram[a] = r[6];
}
static void motion_and(unsigned table, unsigned a)
{
    b73a8();
    SET(8, ldw(table + RR(4)));
    r[7] = (uint8_t)next(8);
    r[6] = ram[a] & r[7];
    ram[a] = r[6];
}
static void b6fef(void) { motion_and(0x806e, 0x2ac); }
static void b6ff8(void) { motion_or(0x805c, 0x2ac); }
static void b7001(void) { motion_or(0x8056, 0x2ac); }
static void b7015(void) { motion_and(0x8068, 0x2ac); }
static void b7f7b(void) { motion_and(0x806e, 0x29b); }
static void b7f84(void) { motion_or(0x805c, 0x29b); }
static void b7f8d(void) { motion_or(0x8056, 0x29b); }
static void b7fa1(void) { motion_and(0x8068, 0x29b); }
/* r7 = the motion bit of the channel at table in the byte a. */
static void motion_bit(unsigned table, unsigned a)
{
    r[5] = ram[0xd1];
    r[4] = 0;
    r[5] <<= 1;
    SET(8, ldw(table + RR(4)));
    r[6] = (uint8_t)next(8);
    r[7] = ram[a] & r[6];
}

/* 26:7029: r11 = the X speed (2 in Hydrocity after frame 9). */
static void b7029(void)
{
    if (de() == 2) {
        r[0] = ram[0x27c];
        if (r[0] >= 9) { r[11] = 2; return; }
    }
    r[11] = r[2];
}

/* 26:6E99: X motion with speed r2 (029C bit 0 points right). */
static void b6e99(void)
{
    r[6] = ram[0x29c];
    if (r[6] & 1) {
        motion_bit(0x805c, 0x2ac);
        if (!r[7]) {
            b6d30();
            r[5] = ram[0x29e];
            if (r[5] & 0x20) {
                r[10] = 0;
                b7029();
                if (RR(6) < RR(10)) goto turn;
                SET(6, RR(6) - RR(10));
                b6d69();
            } else {
                if (r[7] < r[2]) goto turn;
                r[7] -= r[2];
                b6d69();
                r[6] = 0;
            }
            goto plus;
        }
turn:
        b6ff8();
        b6d30();
        r[5] = ram[0x29e];
        if (r[5] & 0x20) { r[10] = 0; b7029(); SET(6, RR(6) + RR(10)); b6d69(); }
        else { r[7] += r[2]; b6d69(); r[6] = 0; }
        goto minus;
    }
    motion_bit(0x805c, 0x2ac);
    if (r[7]) {
        b6d30();
        r[5] = ram[0x29e];
        if (r[5] & 0x20) {
            r[10] = 0;
            b7029();
            if (RR(6) < RR(10)) goto back;
            SET(6, RR(6) - RR(10));
            b6d69();
        } else {
            if (r[7] < r[2]) goto back;
            r[7] -= r[2];
            b6d69();
            r[6] = 0;
        }
        goto minus;
    }
back:
    b6fef();
    b6d30();
    r[5] = ram[0x29e];
    if (r[5] & 0x20) { r[10] = 0; b7029(); SET(6, RR(6) + RR(10)); b6d69(); }
    else { r[7] += r[2]; b6d69(); r[6] = 0; }
plus:
    SET(10, U(0xf4) + RR(6));
    SU(0xf4, RR(10));
    return;
minus:
    SET(10, U(0xf4) - RR(6));
    SU(0xf4, RR(10));
}

/* 26:6F76: Y motion with speed r3 (029C bit 1 points down). */
static void b6f76(void)
{
    r[6] = ram[0x29c];
    if (r[6] & 2) {
        motion_bit(0x8056, 0x2ac);
        if (!r[7]) {
            b6da2();
            if (r[7] >= r[3]) { r[7] -= r[3]; goto plus; }
        }
        b7001();
        b6da2();
        r[7] += r[3];
        goto minus;
    }
    motion_bit(0x8056, 0x2ac);
    if (r[7]) {
        b6da2();
        if (r[7] >= r[3]) { r[7] -= r[3]; goto minus; }
    }
    b7015();
    b6da2();
    r[7] += r[3];
plus:
    b6dbf();
    r[6] = 0;
    SET(10, U(0xf6) + RR(6));
    SU(0xf6, RR(10));
    return;
minus:
    b6dbf();
    r[6] = 0;
    SET(10, U(0xf6) - RR(6));
    SU(0xf6, RR(10));
}

/* 26:7EFE: sub-object Y motion; rr14 = 00F6 +- offset + rr14. */
static void b7efe(void)
{
    r[6] = ram[0x29d];
    if (r[6] & 2) {
        motion_bit(0x8056, 0x29b);
        if (!r[7]) {
            b7dce();
            if (r[7] >= r[3]) { r[7] -= r[3]; goto plus; }
        }
        b7f8d();
        b7dce();
        r[7] += r[3];
        goto minus;
    }
    motion_bit(0x8056, 0x29b);
    if (r[7]) {
        b7dce();
        if (r[7] >= r[3]) { r[7] -= r[3]; goto minus; }
    }
    b7fa1();
    b7dce();
    r[7] += r[3];
plus:
    b7deb();
    r[6] = 0;
    SET(4, U(0xf6) + RR(6));
    SET(4, RR(4) + RR(14));
    SET(14, RR(4));
    return;
minus:
    b7deb();
    r[6] = 0;
    SET(4, U(0xf6) - RR(6));
    SET(4, RR(4) + RR(14));
    SET(14, RR(4));
}

/* 26:7FB5: rr12 = -rr12 - width with 029C bit 2 (flipped). */
static void b7fb5(void)
{
    r[0] = ram[0x29c];
    if (!(r[0] & 4)) return;
    r[0] = 0;
    r[1] = ram[0xf2];
    SET(12, (0x10000 - RR(12)) - RR(0));
}

/* 26:7E51: sub-object X motion; rr12 = 00F4 + 02A0 +- (rr12 +- offset). */
static void b7e51(void)
{
    r[6] = ram[0x29d];
    if (r[6] & 1) {
        motion_bit(0x805c, 0x29b);
        if (!r[7]) {
            b7d5c();
            r[5] = ram[0x29e];
            if (r[5] & 0x20) {
                r[10] = 0; r[11] = r[2];
                if (RR(6) < RR(10)) goto turn;
                SET(6, RR(6) - RR(10));
                b7d95();
            } else {
                if (r[7] < r[2]) goto turn;
                r[7] -= r[2];
                b7d95();
                r[6] = 0;
            }
            goto plus;
        }
turn:
        b7f84();
        b7d5c();
        r[5] = ram[0x29e];
        if (r[5] & 0x20) { r[10] = 0; r[11] = r[2]; SET(6, RR(6) + RR(10)); b7d95(); }
        else { r[7] += r[2]; b7d95(); r[6] = 0; }
        goto minus;
    }
    motion_bit(0x805c, 0x29b);
    if (r[7]) {
        b7d5c();
        r[5] = ram[0x29e];
        if (r[5] & 0x20) {
            r[10] = 0; r[11] = r[2];
            if (RR(6) < RR(10)) goto back;
            SET(6, RR(6) - RR(10));
            b7d95();
        } else {
            if (r[7] < r[2]) goto back;
            r[7] -= r[2];
            b7d95();
            r[6] = 0;
        }
        goto minus;
    }
back:
    b7f7b();
    b7d5c();
    r[5] = ram[0x29e];
    if (r[5] & 0x20) { r[10] = 0; r[11] = r[2]; SET(6, RR(6) + RR(10)); b7d95(); }
    else { r[7] += r[2]; b7d95(); r[6] = 0; }
plus:
    SET(4, U(0xf4)); r[1] = ram[0x2a0]; r[0] = 0;
    SET(4, RR(4) + RR(0));
    SET(12, RR(12) + RR(6));
    b7fb5();
    SET(4, RR(4) + RR(12));
    SET(12, RR(4));
    return;
minus:
    SET(4, U(0xf4)); r[1] = ram[0x2a0]; r[0] = 0;
    SET(4, RR(4) + RR(0));
    SET(12, RR(12) - RR(6));
    b7fb5();
    SET(4, RR(4) + RR(12));
    SET(12, RR(4));
}

/* ---- Descriptors and positions ---- */

/* 26:70D8: rr12 = the size of descriptor rr6 (bank 22), also in 00F2/00F3. */
static void b70d8(void)
{
    window = 0x22;
    SET(12, nextw(6));
    r[6] = r[12]; ram[0xf2] = r[6];
    r[7] = r[13]; ram[0xf3] = r[7];
}
static void b70e6(void) { b70d8(); ram[0xd5] = r[7]; ram[0xd4] = r[6]; }
/* 26:7080: the hot spot from the right with 029C bit 2. */
static void b7080(void)
{
    r[6] = ram[0x29c];
    if (!(r[6] & 4)) return;
    r[12] -= r[0];
    r[0] = r[12];
    ram[0x2a0] = r[0];
}
static void b7092(void) { r[6] = 0; r[7] = ram[0x2a0]; SET(10, U(0xf4) - RR(6)); SU(0xf4, RR(10)); }
static void b70a2(void) { r[6] = 0; r[7] = r[1]; SET(10, U(0xf6) - RR(6)); SU(0xf6, RR(10)); }
static void b70cb(void) { b70e6(); b7080(); b7092(); b70a2(); }
static void b70c0(void) { r[2] = (uint8_t)next(8); r[3] = (uint8_t)next(8); b6f76(); b6e99(); }

/* 26:76A3 / 26:768D / 26:7681: r0 = the flip of the sprite. */
static void b76a3(void) { r[0] = ram[0x29c] & 4 ? 1 : 0; }
static void b768d(void)
{
    SET(0, U(0x2aa));
    if (RR(0) == 0x8a69 || RR(0) == 0x8b31 || RR(0) == 0x8d5c) { r[0] = ram[0x29c] & 4 ? 0 : 1; return; }
    b76a3();
}
static void b7681(void)
{
    r[0] = ram[0x29d];
    if (r[0] & 4) { r[0] = 1; return; }
    if (r[0] & 0x10) { r[0] = 3; return; }
    b76a3();
}
/* 26:7101: the contact box at rr12/rr14. */
static void b7101(void) { SU(0xd8, RR(12)); SU(0xda, RR(14)); }
static void b70f8(void) { b76a3(); SET(12, U(0xf4)); SET(14, U(0xf6)); b7101(); }
static void b70ee(void) { SET(4, U(0x2dd)); b70f8(); }
static void b7108(void) { b7681(); SET(4, U(0xd6)); b7101(); }
static void b7113(void) { SET(4, U(0xd6)); b7101(); }
static void b7110(void) { b768d(); b7113(); }

/* 26:760E..7674: part positions from 00F4 + 02A0 and 00F6. */
static void b760e(void) { SET(4, U(0xf4)); r[6] = 0; r[7] = ram[0x2a0]; SET(4, RR(4) + RR(6)); r[7] = r[2]; }
static void b7630(void)
{
    if (!(r[0] & 1)) return;
    r[8] = 0;
    r[9] = ram[0xf2];
    r[7] = (uint8_t)-r[7];
    exts(6);
    SET(6, RR(6) - RR(8));
}
static void b7623(void) { exts(6); SET(4, RR(4) + RR(6)); SET(12, RR(4)); }
static void b761d(void) { b760e(); b7630(); b7623(); }
static void b762b(void) { b760e(); b7623(); }
static void b7643(void) { SET(4, U(0xf4)); r[6] = 0; r[7] = ram[0x2a0]; SET(4, RR(4) + RR(6)); }
static void b7661(void)
{
    if (!(r[0] & 1)) return;
    r[8] = 0;
    r[9] = ram[0xf2];
    SET(10, (0x10000 - RR(10)) - RR(8));
}
static void b7656(void) { SET(4, RR(4) + RR(10)); SET(12, RR(4)); }
static void b7650(void) { b7643(); b7661(); b7656(); }
static void b765c(void) { b7643(); b7656(); }
static void b7674(void) { r[7] = r[3]; exts(6); SET(4, U(0xf6) + RR(6)); SET(14, RR(4)); }

/* 26:644E / 26:6176 / 26:6789 / 26:79DE / 26:7AB3: word tables by r7. */
static void table(unsigned dst, unsigned base) { r[6] = 0; r[7] <<= 1; SET(dst, ldw(base + RR(6))); }
static void b644e(void) { table(4, 0x8fca); }
static void b6176(void) { table(14, 0x8f4c); }
static void b6789(void) { table(4, 0x81b4); }
static void b79de(void) { table(4, 0x883c); }
static void b7ab3(void) { table(4, 0x8880); }

/* 26:69DC */
static void b69dc(void) { r[3] = (uint8_t)(de() << 1); r[2] = 0; window = 0x2b; }

/* 26:72EE: draw, lighter while the boss blinks after a hit (02D6 bits 5/6). */
static void b72ee(void)
{
    r[7] = ram[0x29e];
    if (r[7] & 0x20) {
        r[7] = ram[0xd3];
        if (!(r[7] & 0x40)) {
            r[6] = ram[0x2d6];
            if (r[6] & 0x40) { shade = 0x90; draw(); shade = 0; return; }
            if (r[6] & 0x20) { shade = 0x40; draw(); shade = 0; return; }
        }
    }
    draw();
}

/* ---- Channel reset ---- */

static void b6e78(void)
{
    r[4] = (uint8_t)(d1() << 1);
    r[6] = ram[0x2a4];
    r[6] &= ~(0x80 >> d1());
    ram[0x2a4] = r[6];
}
static void b79bd(void)
{
    r[6] = ram[0x2a4];
    r[4] = (uint8_t)(d1() << 1);
    r[6] &= ~(0x10 >> d1());
    ram[0x2a4] = r[6];
}
/* 26:793C */
static void b793c(void)
{
    r[7] = 0;
    b7c9f();
    b7d1c();
    b7deb();
    SET(6, 0);
    b7d95();
    r[0] = ram[0x29b];
    r[4] = (uint8_t)(d1() << 1);
    r[0] &= ~(3 << 2 * d1());
    ram[0x29b] = r[0];
}
static void b7934(void) { b79bd(); r[7] = 0; b7cd9(); b793c(); }
/* 26:7974: the sub-object of the channel has ended. */
static const uint8_t done_bit[3] = {0x40, 0x08, 0x04};
static void b7974(void)
{
    r[1] = ram[0x29e];
    r[4] = (uint8_t)(d1() << 1);
    r[1] |= done_bit[d1()];
    ram[0x29e] = r[1];
}
static void b7931(void) { b7974(); b7934(); }
/* 26:7453 */
static void b7453(void)
{
    r[7] = 0;
    b7934();
    b6e78();
    b7cd9();
    b6cf0();
    b6c73();
    b6cad();
    r[6] = ram[0xf0] | 1; ram[0xf0] = r[6];
    b76ff();
    r[6] = ram[0xf0] & ~1; ram[0xf0] = r[6];
    b76ff();
}
/* 26:7414 */
static void b7414(void)
{
    r[0] = ram[0x2ac];
    r[1] = ram[0x29f];
    r[4] = (uint8_t)(d1() << 1);
    r[0] &= ~(3 << 2 * d1());
    r[1] &= ~(8 << d1());
    ram[0x2ac] = r[0];
    ram[0x29f] = r[1];
    r[7] = 0;
    b6dbf();
    SET(6, 0);
    b6d69();
    b7453();
}

/* ---- Arena ---- */

/* 26:6000, 26:600F, 26:6016: copy from 2B:8000/8031. */
static void copy(unsigned to, unsigned count, unsigned from)
{
    SET(0, to); r[2] = (uint8_t)count; window = 0x2b; SET(6, from);
    do {
        r[3] = (uint8_t)next(6);
        ram[RR(0)] = r[3];
        SET(0, RR(0) + 1);
    } while (--r[2]);
}
static void b67ed(void) { if (de() == 0xb) return; r[6] = ram[0x2d6] | 4; ram[0x2d6] = r[6]; }
static void b67fe(void) { b69dc(); SET(6, ldw(0x8168 + RR(2))); r[2] = (uint8_t)next(6); }
static void b6808(void) { b69dc(); SET(6, ldw(0x8182 + RR(2))); r[2] = (uint8_t)next(6); }

/* 26:67AA: start the fight. */
static void b67aa(void)
{
    r[2] = ram[0x29e];
    if (r[2] & 0x20) return;
    copy(0x27c, 0x36, 0x8000);
    copy(0x2c8, 0x1b, 0x8000);
    b67ed();
    r[6] = ram[0x29e] | 0x20; ram[0x29e] = r[6];
    r[2] = ram[0x29f] | 0x80; ram[0x29f] = r[2];
    SET(2, U(0xf4) + RR(8));
    SU(0x233, RR(2));
    b67fe();
    ram[0x2ad] = r[2];
    r[6] = 2; ram[0x2d9] = r[6];
    r[6] = 1; ram[0x2db] = r[6];
}

/* 26:6792: within the camera range of the arena. */
static void b6792(void)
{
    SET(2, U(0xf4) + RR(14));
    if (U(0xf8) < RR(2)) return;
    SET(2, U(0xf4) + RR(10));
    if (U(0xf8) > RR(2)) return;
    b67aa();
}

/* 26:6902: an arena record at rr6. */
static void b6902(void)
{
    SET(14, nextw(6));
    SET(10, nextw(6));
    SET(8, nextw(6));
    SET(2, nextw(6)); SU(0xd6, RR(2));
    SET(12, nextw(6));
    SET(2, nextw(6)); SU(0xf6, RR(2));
    SET(2, nextw(6)); SU(0xf4, RR(2));
}

/* 26:6830: arenas that follow the camera (Hydrocity, level 09). */
static void b6830(void)
{
    if (de() == 2) {
        r[2] = ram[0x29e];
        if (!(r[2] & 0x20)) {
            r[2] = ram[0x20a];
            if (!(r[2] & 2)) return;
            r[2] = ram[0xe1] & 0x1f;
            if (r[2]) return;
        }
        SU(0xf4, U(0xf8) + 0x50);
        b67aa();
        return;
    }
    if (de() != 9) return;
    r[2] = ram[0x29e];
    if (!(r[2] & 0x20)) return;
    r[2] = ram[0x29e];
    if (!(r[2] & 1)) return;
    r[2] = ram[0x2ac];
    if (r[2] & 0x80) {
        r[2] = ram[0x27c];
        if (r[2] < 1) return;
    }
    if (U(0xfc) > 0x2c9c) SU(0xf8, U(0xf8) - 0x4b0);
    SU(0xf4, U(0xf8) + 0xaa);
}

/* 26:691A: the camera follows the player out of the arena. */
static void b691a(void)
{
    r[2] = ram[0x27c];
    if (de() == 2) {
        if (r[2] < 9) return;
    } else if (de() == 9) {
        r[3] = ram[0x29e];
        if (!(r[3] & 1)) return;
        if (r[2] < 2) return;
    } else return;
    r[2] = ram[0x2d6];
    r[2] &= ~2;
    r[2] |= 1;
    ram[0x2d6] = r[2];
    r[2] = ram[0xe1] & 0x1f;
    if (!r[2]) {
        r[2] = ram[0x2d6] | 2; ram[0x2d6] = r[2];
        r[2] = 0xfc; ram[0x2cf] = r[2];
    }
    r[4] = 0; r[5] = 4;
    ram[0x2ce] = r[5];
    SET(6, U(0xf8) + RR(4));
}

/* 26:6757: the camera limits of the script frame (2B:819C and others). */
static void b6757(void)
{
    b69dc();
    r[6] = ram[0x29f];
    if (r[6] & 0x40) {
        r[6] = ram[0x2ac];
        SET(10, ldw((r[6] & 0x80 ? 0x81f6 : 0x820e) + RR(2)));
    } else {
        r[6] = ram[0x2ac];
        SET(10, ldw((r[6] & 0x80 ? 0x819c : 0x81de) + RR(2)));
    }
    b6c90();
    r[6] = 0;
    SET(10, RR(10) + RR(6));
    r[7] = (uint8_t)next(10);
    b6789();
    SET(6, nextw(4)); SU(0x235, RR(6));
    SET(6, nextw(4));
    b691a();
    SU(0x233, RR(6));
}

/* ---- Script ---- */

/* 26:66BF: the descriptor of the step (rr8) and its hot spot. */
static void b66bf(void)
{
    r[7] = (uint8_t)next(8);
    b6176();
    r[0] = (uint8_t)next(8);
    r[1] = (uint8_t)next(8);
    r[6] = ram[0x282];
    if (!r[6]) { SU(0x2aa, RR(14)); ram[0x2a0] = r[0]; }
    SU(0x2dd, RR(14));
}

/* 26:748C */
static void b748c(void)
{
    r[1] = ram[0x29c] & 0x1f;
    if (r[2] & 1) r[3] &= r[1];
    else r[3] &= (uint8_t)~r[1];
}

/* 26:6629: rr8 = the step list of the script frame (rr12 the script). */
static void b6629(void)
{
    window = 0x2b;
    r[6] = ram[0x29f];
    if (r[6] & 0x40) {
        r[6] = ram[0x2ac];
        SET(8, r[6] & 0x80 ? 0x8c64 : 0x8ebf);
        goto search;
    }
    r[6] = ram[0x2ac];
    if (r[6] & 0x80) {
        b6c90();
        r[6] = 0;
        mult(6, 2);
        SET(4, RR(12));
        SET(4, RR(4) + RR(6));
        SET(8, nextw(4));
        b66bf();
        return;
    }
    SET(8, 0x89d8);
    do {
        r[2] = (uint8_t)next(8);
        r[3] = (uint8_t)next(8);
        b748c();
        r[4] = (uint8_t)next(8);
    } while (!r[3]);
    SET(8, r[4] == 1 ? 0x8a4c : 0x89eb);
search:
    r[0] = (uint8_t)next(8);
    do {
        SET(6, nextw(8));
        SET(4, nextw(8));
        SET(2, nextw(8));
        if (RR(12) == RR(4)) {
            SET(10, U(0x2aa));
            if (RR(10) == RR(6)) {
                b6c90();
                r[6] = 0;
                mult(6, 2);
                SET(2, RR(2) + RR(6));
                SET(8, nextw(2));
                b66bf();
                return;
            }
        }
    } while (--r[0]);
}

/* 26:60CD: rr8 = the current step (seven bytes each). */
static void b60cd(void) { b6629(); r[6] = 0; b6cca(); mult(6, 7); SET(8, RR(8) + RR(6)); }

/* 26:68BC: step flag bit 3 ends the fight (26:656E). */
static void b6578(void)
{
    r[6] = ram[0x29e] | 0x80; ram[0x29e] = r[6];
    r[2] = ram[0x2d6] & ~3; ram[0x2d6] = r[2];
}
static void b656e(void) { r[6] = ram[0x29e] | 0x10; ram[0x29e] = r[6]; b6578(); }
static void b68bc(void)
{
    if (!(r[6] & 8)) return;
    if (de() == 0xb) { r[6] = ram[0x2b8] & 0xfc; ram[0x2b8] = r[6]; }
    b656e();
}

/* 26:71CA: the player hits the boss. */
static void b71ca(void)
{
    r[6] = ram[0x2ad];
    if (!r[6]) return;
    r[6] = ram[0x2d7];
    if (r[6]) return;
    r[6] = 0xa; ram[0x2d7] = r[6];
    r[0] = 1;
    enemy_score(1);
    r[6] = ram[0x2ad] - 1;
    ram[0x2ad] = r[6];
    if (!r[6]) {
        r[6] = ram[0x2ac] & ~0x80; ram[0x2ac] = r[6];
        b7453();
        return;
    }
    r[5] = 0x85;
    sonic_sound(r[5]); /* 26:71F5 -> 20:488A. */
    /* The player bounces off (00E1 bit 7 from 0237 bit 7). */
    r[1] = ram[0x237];
    ram[0xe1] = (uint8_t)((ram[0xe1] & 0x7f) | (r[1] & 0x80));
    r[1] = ram[0xef] & 0x80 ? 0x70 : 0x90;
    ram[0xef] = (uint8_t)((ram[0xef] & 0xf) | r[1]);
    r[1] = ram[0x238];
    ram[0xe4] = r[1] & 0x80 ? 0xf8 : 0x2e;
}

/* 26:68D8: step flags in 00F1. */
static void b68d8(void)
{
    if (r[6] & 1) { r[6] = ram[0x29f] | 0x40; ram[0x29f] = r[6]; return; }
    if (r[6] & 4) { b71ca(); return; }
    if (r[6] & 8) {
        if (de() != 0xa) return;
        r[6] = ram[0x2dc] + 1; ram[0x2dc] = r[6];
    }
}

/* 26:6895: 00D3 bit 5 lets the channel's sub-object start again. */
static void b6895(void)
{
    ram[0xd3] = r[6];
    if (!(r[6] & 0x20)) return;
    r[4] = ram[0xd1];
    r[6] = ram[0x29e];
    r[4] <<= 1;
    r[6] &= ~done_bit[d1()];
    ram[0x29e] = r[6];
}

/* 26:62CB / 26:6270: fixed parts of the boss (2B:9012). */
static void b6270(void)
{
    window = 0x2b;
    SET(6, 0x9012);
    r[0] = (uint8_t)next(6);
    for (;;) {
        r[4] = (uint8_t)next(6);
        r[1] = (uint8_t)next(6);
        SET(8, nextw(6));
        if (r[4] == de()) {
            r[2] = ram[0xd3] & 0x1f;
            if (r[1] == r[2]) break;
        }
        if (!--r[0]) return;
    }
    r[1] = (uint8_t)next(8);
    if (de() == 0xa) { r[6] = ram[0x2dc]; r[1] -= r[6]; }
    do {
        unsigned count = r[1];
        window = 0x2b;
        r[0] = (uint8_t)next(8);
        r[7] = (uint8_t)next(8);
        b644e();
        SET(2, nextw(8));
        SET(10, nextw(8));
        unsigned at = RR(8);
        SET(6, RR(4));
        b70d8();
        SET(12, RR(2)); SU(0xd8, RR(12));
        SET(14, RR(10)); SU(0xda, RR(14));
        draw();
        if (de() == 9) b70b0();
        SET(8, at);
        r[1] = (uint8_t)count;
    } while (--r[1]);
}

/* 26:620C / 26:624B: the contact box of level 09. */
static void b620c(void)
{
    if (de() != 9) return;
    r[6] = ram[0x29f];
    if (r[6] & 0x40) return;
    SET(8, 0x8226);
    r[6] = 0;
    r[7] = ram[0x2a0];
    SU(0xd8, U(0xd8) + RR(6));
    r[7] = (uint8_t)next(8);
    SU(0xd8, U(0xd8) - RR(6));
    SET(2, U(0xd8)); SU(0x2df, RR(2));
    r[7] = (uint8_t)next(8);
    SU(0xda, U(0xda) - RR(6));
    SET(2, U(0xda)); SU(0x2e1, RR(2));
    r[6] = (uint8_t)next(8); ram[0xf2] = r[6]; ram[0xd4] = r[6];
    r[7] = (uint8_t)next(8); ram[0xd5] = r[7]; ram[0xf3] = r[7];
}
static void b624b(void)
{
    if (de() != 9) return;
    r[6] = ram[0x29e];
    if (!(r[6] & 0x20)) return;
    r[6] = ram[0x29f];
    if (r[6] & 0x40) return;
    SET(6, U(0x2df)); SU(0xf4, RR(6));
    SET(6, U(0x2e1)); SU(0xf6, RR(6));
}

/* 26:61D6: keep the boss position (00CC/00CE) and draw it. */
static void b61d6(void)
{
    if (de() == 0) {
        r[6] = ram[0x282];
        if (r[6] >= 1) goto draw_it;
    }
    SU(0xcc, RR(12));
    SU(0xce, RR(14));
draw_it:
    b620c();
    b72ee();
}

/* 26:61F3: no contact without 02AC bit 7 or with 00D2 bit 6. */
static void b61f3(void)
{
    r[6] = ram[0x2ac];
    if (r[6] & 0x80) {
        r[6] = ram[0xd2];
        if (!(r[6] & 0x40)) {
            r[6] = ram[0x282];
            if (r[6] < 1) return;
        }
    }
    b7049();
}

/* 26:642B: a counter in 02D8 that advances every second call. */
static void b642b(void)
{
    r[6] = ram[0x2d9];
    r[5] = ram[0x2d8];
    if (!r[6]) {
        r[5]++; ram[0x2d8] = r[5];
        r[6] = 2; ram[0x2d9] = r[6];
    }
    r[6]--; ram[0x2d9] = r[6];
    window = 0x2b;
}

/* 26:63D5: animated parts from a list of frames at rr2. */
static void b63d5(void)
{
    r[0] = (uint8_t)next(2);
    if (r[0] == r[5]) return;
    r[4] = 0;
    mult(4, 2);
    SET(2, RR(2) + RR(4));
    SET(8, nextw(2));
    r[1] = (uint8_t)next(8);
    do {
        window = 0x2b;
        unsigned count = r[1];
        r[0] = (uint8_t)next(8);
        r[7] = (uint8_t)next(8);
        r[2] = (uint8_t)next(8);
        r[3] = (uint8_t)next(8);
        unsigned at = RR(8);
        b644e();
        SU(0xd6, RR(4));
        SET(6, RR(4));
        b70d8();
        if (r[0] == 0xf) { b76a3(); b761d(); }
        else if (r[0] & 0x80) { r[0] &= ~0x80; b762b(); }
        else b761d();
        b7674();
        b7113();
        draw();
        SET(8, at);
        r[1] = (uint8_t)count;
    } while (--r[1]);
}
static void b638d(void)
{
    r[7] = ram[0xf1];
    if (!(r[7] & 2)) return;
    if (de() == 5) { b642b(); SET(2, 0x91dc); b63d5(); }
    else if (de() == 7) { b642b(); SET(2, 0x922a); b63d5(); }
}
static void b63ae(void)
{
    r[6] = ram[0xf1];
    if (!(r[6] & 0x40)) return;
    r[6] = ram[0x29e];
    if (!(r[6] & 1)) return;
    if (de() == 3) { b642b(); SET(2, 0x92d6); b63d5(); }
    else if (de() == 0xb) { b642b(); SET(2, 0x944a); b63d5(); }
}

/* 26:62D8: the boss's extra parts (2B:90C0 and others). */
static void b634c_slow(void)
{
    r[1] = (uint8_t)next(8);
    do {
        unsigned count = r[1];
        window = 0x2b;
        r[2] = (uint8_t)next(8);
        SET(10, nextw(8));
        r[3] = (uint8_t)next(8);
        r[7] = (uint8_t)next(8);
        unsigned at = RR(8);
        b644e();
        SU(0xd6, RR(4));
        SET(6, RR(4));
        b70d8();
        if (r[2] == 0xf) { b768d(); b7650(); }
        else { r[0] = r[2]; b765c(); }
        b7674();
        b7113();
        b72ee();
        SET(8, at);
        r[1] = (uint8_t)count;
    } while (--r[1]);
}
/* 26:634C: five-byte fixed-part records. Decode bounded bank-2B records
 * directly; retain all positioning, collision and palette handlers. */
static void b634c(void)
{
    unsigned initial = RR(8), first = ld(initial), remaining = first ? first : 256;
    if (window != 0x2b || initial < 0x8000 || initial + 1 + 5 * remaining > 0xa000) {
        b634c_slow();
        return;
    }
    unsigned pc = initial + 1;
    const uint8_t *q = cart_banks + (11 << 13) + (pc & 0x1fff);
    r[1] = (uint8_t)first;
    SET(8, pc);
    do {
        window = 0x2b;
        r[2] = q[0]; SET(10, word_at(q + 1)); r[3] = q[3];
        unsigned index = (q[4] << 1) & 255;
        q += 5; pc += 5; SET(8, pc);
        r[6] = 0; r[7] = (uint8_t)index;
        unsigned desc = word_at(cart_banks + (11 << 13) + ((0x8fca + index) & 0x1fff));
        SET(4, desc); SU(0xd6, desc); SET(6, desc);
        if (desc >= 0x8000 && desc < 0x9fff) {
            const uint8_t *size = cart_banks + (2 << 13) + (desc & 0x1fff);
            unsigned dimensions = word_at(size);
            SET(12, dimensions); SET(6, dimensions);
            ram[0xf2] = r[6]; ram[0xf3] = r[7]; window = 0x22;
        } else b70d8();
        if (r[2] == 0xf) { b768d(); b7650(); }
        else { r[0] = r[2]; b765c(); }
        b7674(); b7113(); b72ee();
        SET(8, pc);
        remaining--;
        r[1] = (uint8_t)remaining;
    } while (remaining);
}

static void b632d(void)
{
    r[7] = ram[0x29f];
    if (r[7] & 0x40) {
        r[7] = ram[0x2ac];
        SET(6, r[7] & 0x80 ? 0x90d7 : 0x90de);
    } else {
        r[7] = ram[0x2ac];
        SET(6, r[7] & 0x80 ? 0x90c0 : 0x90cd);
    }
    r[0] = (uint8_t)next(6);
    do {
        r[4] = (uint8_t)next(6);
        SET(8, nextw(6));
        if (r[4] == de()) { b634c(); return; }
    } while (--r[0]);
}
static void b62d8(void)
{
    window = 0x2b;
    if (de() == 0xb && U(0xfc) >= 0x1ca8 && U(0xfc) <= 0x1ccc && U(0xfe) >= 0x5bf && U(0xfe) <= 0x5d3) {
        r[7] = ram[0x29f];
        if (!(r[7] & 0x40)) {
            r[7] = ram[0x2ac];
            if (r[7] & 0x80) { b71ca(); SET(8, 0x90ba); b634c(); return; }
        }
        SET(8, 0x90af);
        b634c();
        return;
    }
    b632d();
}

/* 26:6974: the second phase (029F bit 6) starts once. */
static void b6974(void)
{
    r[6] = ram[0x29f];
    if (!(r[6] & 0x40)) return;
    r[6] = ram[0x29e];
    if (r[6] & 1) return;
    if (de() == 3) {
        b6d30();
        SU(0xd6, RR(6));
        b7414();
        SET(6, U(0xd6));
        b6d69();
    } else b7453();
    r[6] = 2; ram[0x2d9] = r[6];
    r[6] = ram[0x29e] | 1; ram[0x29e] = r[6];
    r[6] = ram[0x2ac] | 0x80; ram[0x2ac] = r[6];
    b6808();
    ram[0x2ad] = r[2];
}

/* 26:61A2 / 26:6199: pieces around the boss (2B:8F2C, 8F3C). */
static void pieces(unsigned bit)
{
    r[5] = ram[0x2d6];
    SET(8, r[5] & bit ? 0x8f3c : 0x8f2c);
    window = 0x2b;
    r[1] = (uint8_t)next(8);
    do {
        unsigned count = r[1];
        window = 0x2b;
        b70ee();
        SET(6, nextw(8));
        SET(12, RR(12) + RR(6));
        r[7] = (uint8_t)next(8);
        unsigned at = RR(8);
        exts(6);
        SET(14, RR(14) + RR(6));
        draw();
        SET(8, at);
        r[1] = (uint8_t)count;
    } while (--r[1]);
}

/* 26:66F3: the next step of the script frame. */
static void b66f3(void)
{
    b6c90();
    if (de() == 0xa) {
        if (r[7] == 1) { if (U(0xf8) < 0x24cd) goto restart; }
        else if (r[7] == 0x19) { if (U(0xf8) < 0x2595) goto restart; }
    } else if (de() == 9) {
        r[6] = ram[0x29f];
        if ((r[6] & 0x40) && !r[7] && U(0xf8) < 0x27d8) goto restart;
    }
    b6cca();
    r[7] += 1;
    b6cf0();
    return;
restart:
    r[7] = 0;
    b6cf0();
}

/* 26:651D: what the end of a script frame does on each level (r7 the
 * next frame). */
static void b65c4(void) { b6cad(); }
static void frame_end(void)
{
    b6c90();
    r[2] = (uint8_t)(de() << 1);
    switch (de()) {
    case 0:   /* 26:6535 */
        if (r[7] == 0xa) { r[2] = ram[0x20a] | 2; ram[0x20a] = r[2]; }
        else if (r[7] == 0xb) { r[6] = ram[0x2ac] | 0x40; ram[0x2ac] = r[6]; }
        else if (r[7] == 0x10) {
            r[6] = ram[0x2ac] & ~0x40; ram[0x2ac] = r[6];
            r[6] = ram[0x29b] | 0x80; ram[0x29b] = r[6];
        } else if (r[7] == 0x11) b656e();
        return;
    case 1:   /* 26:658F */
        if (r[7] > 0x21) { r[7] = 6; b65c4(); }
        return;
    case 2:   /* 26:6599 */
        if (r[7] < 9) return;
        r[2] = ram[0x20a] & ~2; ram[0x20a] = r[2];
        if (U(0xf8) < 0x2c24) { r[7] = 9; b65c4(); return; }
        if (r[7] == 0xb) b656e();
        return;
    case 3:   /* 26:65BC */
        if (r[7] == 0x15) { r[7] = 5; b65c4(); }
        return;
    case 4: case 8:   /* 26:65C8 */
        if (r[7] > 0x13) { b6578(); r[7] = 0x13; b65c4(); }
        return;
    case 5:   /* 26:65D5 */
        if (r[7] > 7) { r[7] = 0; b65c4(); }
        return;
    case 6:   /* 26:65DF */
        if (r[7] > 5) { r[7] = 2; b65c4(); }
        return;
    case 7:   /* 26:65E9 */
        if (r[7] > 3) { r[7] = 2; b65c4(); }
        return;
    case 9:   /* 26:6619 */
        if (r[7] > 1) { r[7] = 0; b65c4(); }
        return;
    case 10:  /* 26:65F3 */
        if (r[7] <= 0x1a) { b793c(); r[7] = 0; b7cd9(); return; }
        b6d30();
        SET(6, RR(6) - 0xc8);
        b6d69();
        SU(0xf8, U(0xf8) - 0xc8);
        r[7] = 0; ram[0x2dc] = r[7];
        r[7] = 3;
        b65c4();
        return;
    default:  /* 26:6623 */
        if (r[7] > 0) { r[7] = 0; b65c4(); }
        return;
    }
}

/* 26:6472 */
static void b6472(void)
{
    r[7] = ram[0x2ac];
    if (!(r[7] & 0x80)) return;
    r[7] = ram[0x29f];
    if (r[7] & 0x40) {
        b6c90();
        if (de() == 3) {
            if (r[7] == 4) { r[7] = 3; b6cad(); }
        } else if (de() == 9) {
            if (r[7] == 1) { SET(6, 0); b6d69(); }
            else if (r[7] == 3) { r[7] = 2; b6cad(); }
        } else if (de() == 0xb) {
            SET(4, 0x8e76);
            window = 0x2b;
            r[0] = (uint8_t)next(4);
            for (;;) {
                SET(2, nextw(4));
                SET(8, nextw(4));
                SET(10, nextw(4));
                SET(14, nextw(4));
                r[7] = (uint8_t)next(4);
                if (U(0xfc) >= RR(2) && U(0xfc) < RR(8) && U(0xfe) >= RR(10) && U(0xfe) < RR(14)) break;
                if (!--r[0]) { r[7] = 0; break; }
            }
            b6cad();
        }
        return;
    }
    r[6] = ram[0x282];
    if (!r[6]) { frame_end(); return; }
    r[7] = ram[0x2d6];
    if (r[6] == 1) r[7] ^= 8;
    else r[7] ^= 0x10;
    ram[0x2d6] = r[7];
    b7414();
}

/* ---- Attached parts (bank 2E) ---- */

/* 26:7FCB: four descriptors that take turns. */
static void b7fcb(void)
{
    SET(4, U(0xd6));
    if (RR(4) == 0x8b2c) SET(4, 0x8a1e);
    else if (RR(4) == 0x8a1e) SET(4, 0x8db1);
    else if (RR(4) == 0x8db1) SET(4, 0x83c5);
    else if (RR(4) == 0x83c5) SET(4, 0x8b2c);
    else return;
    SU(0xd6, RR(4));
}

/* 26:7530: extra sprites of the part (2E:84C3). */
static void b755d(void)
{
    SU(0xd6, RR(4));
    r[1] = (uint8_t)next(8);
    do {
        unsigned count = r[1];
        window = 0x2e;
        SET(10, nextw(8));
        r[3] = (uint8_t)next(8);
        unsigned at = RR(8);
        SET(6, U(0xd6));
        b70d8();
        b768d();
        b7674();
        b7650();
        b7fcb();
        b7113();
        draw();
        r[6] = ram[0x29e];
        if (r[6] & 0x20) { r[6] = ram[0xf1]; if (!(r[6] & 0x80)) b7049(); }
        b70b0();
        SET(8, at);
        r[1] = (uint8_t)count;
    } while (--r[1]);
}
static void b7530(void)
{
    r[6] = ram[0x29c];
    if (r[6] & 0x40) return;
    window = 0x2e;
    const uint8_t *p = table_at(0x84c3);
    unsigned n = *p ? *p : 0x100, desc = U(0xd6);
    ++p;
    b7481();
    r[3] &= 0x1f;
    for (; n; --n, p += 7)
        if (p[0] == r[3] && word_at(p + 3) == desc) {
            r[0] = (uint8_t)n; r[1] = p[0];
            SET(4, word_at(p + 1)); SET(10, word_at(p + 3)); SET(8, word_at(p + 5));
            SET(2, desc);
            b755d();
            return;
        }
}
/* 26:7592: the same for the parts of 2B:801D by level. */
static void b7592(void)
{
    r[6] = ram[0x2ac];
    if (r[6] & 0x80) return;
    SET(6, 0x801d);
    r[0] = (uint8_t)next(6);
    do {
        r[1] = (uint8_t)next(6);
        r[2] = (uint8_t)next(6);
        SET(8, nextw(6));
        SET(4, U(0xd6));
        if (r[2] == de()) {
            b7481();
            r[3] &= 0x1f;
            if (r[1] == r[3]) { b755d(); return; }
        }
    } while (--r[0]);
}

/* 26:74A7: the parts attached by 00D2 (2E:8151) and 00D3 (2E:8238). */
static struct { uint32_t key; uint16_t row, remaining; } attached_row[6] EWRAM;
static void b74b4(void)
{
    window = 0x2e;
    unsigned list = RR(6), desc = U(0x2aa), n;
    const uint8_t *p;
    b7481();
    r[3] &= 0x1f;
    /* Only the immutable table search is cached. Frame selection and all
     * register/RAM effects below still run for each attached part. */
    unsigned index = ram[0x282] * 2 + (list == 0x8238);
    unsigned key = desc | r[3] << 16 | (list == 0x8238) << 21 | de() << 24;
    if (index < COUNT(attached_row) && attached_row[index].row && attached_row[index].key == key) {
        p = cart(0x2e, attached_row[index].row);
        n = attached_row[index].remaining;
    } else {
        p = table_at(list);
        n = *p ? *p : 0x100;
        ++p;
        for (; n; --n, p += 5) {
            unsigned d = word_at(p + 1);
            if ((d == 0xf || d == desc) && p[0] == r[3]) break;
        }
        if (index < COUNT(attached_row)) {
            attached_row[index].key = key;
            attached_row[index].row = 0x8000 + (unsigned)(p - cart(0x2e, 0x8000));
            attached_row[index].remaining = n;
        }
    }
    if (n) {
        r[0] = (uint8_t)n; r[1] = p[0];
        SET(12, word_at(p + 1)); SET(8, word_at(p + 3));
        r[6] = 0;
        b76bc();
        mult(6, 5);
        SET(8, RR(8) + RR(6));
        r[7] = (uint8_t)next(8);
        b76ff();
        SET(6, nextw(8)); SU(0xd6, RR(6));
        r[2] = (uint8_t)next(8);
        r[3] = (uint8_t)next(8);
        SET(6, U(0xd6));
        b70d8();
        b76a3();
        b7674();
        b761d();
        b7110();
        b72ee();
        /* 26:75EC */
        r[7] = ram[0xf0];
        r[6] = r[7] & 1 ? ram[0xd3] : ram[0xd2];
        if (!(r[6] & 0x80)) b7049();
        b70b0();
        b7530();
        b7592();
        r[7] = ram[0xf0];
        if (!(r[7] & 1)) {
            r[7] |= 1; ram[0xf0] = r[7];
            if (de() == 0xb && (ram[0x29e] & 0x20)) { r[6] = ram[0x29c] | 4; ram[0x29c] = r[6]; }
            SET(6, 0x8238);
            b74b4();
            return;
        }
        if (de() == 0xb && (ram[0x29e] & 0x20)) { r[6] = ram[0x29c] & ~4; ram[0x29c] = r[6]; }
    }
    r[7] = ram[0xf0] & ~1;
    ram[0xf0] = r[7];
}

/* ---- Sub-objects (bank 2E) ---- */

/* The same main descriptor is searched for each of its attached parts.
 * Cache the ROM row, not the routine result: frame selection below still
 * reads the current channel state on every call. No frame result is cached. */
static struct { uint32_t key; uint16_t row, after, remaining; } part_row[3] IWRAM;

/* 26:7C13: rr8 = the steps of the sub-object frame, rr12/rr14 its offset. */
static void b7c13(void)
{
    window = 0x2e;
    r[2] = ram[0x29e];
    if (r[2] & 0x20) {
        if (de() == 3) {
            SET(8, 0x8be4);
            r[0] = (uint8_t)next(8);
            do {
                r[1] = (uint8_t)next(8);
                r[2] = (uint8_t)next(8);
                SET(10, nextw(8));
                r[6] = ram[0xd2] & 0x1f;
                if (r[1] == r[6]) {
                    r[6] = ram[0xd3] & 0x1f;
                    if (r[2] == r[6]) goto found;
                }
            } while (--r[0]);
            return;
        }
        SET(8, d1() == 0 ? 0x87db : 0x882c);
    } else SET(8, 0x87db);
    {
        unsigned list = RR(8), desc = U(0x2aa), channel = d1();
        unsigned key = desc | de() << 16 | (list == 0x882c ? 1u << 24 : 0);
        const uint8_t *p;
        unsigned n;
        if (channel < 3 && part_row[channel].row && part_row[channel].key == key) {
            p = cart(0x2e, part_row[channel].row);
            n = part_row[channel].remaining;
            SET(8, part_row[channel].after);
        } else {
            p = table_at(list);
            n = *p ? *p : 0x100;
            ++p;
            SET(8, list + 1);
            for (; n; --n, p += 5) {
                SET(8, RR(8) + 5);
                if (word_at(p + 1) == desc && (p[0] == 0xf || p[0] == de())) break;
            }
            if (!n) p -= 5;
            if (channel < 3) {
                part_row[channel].key = key;
                part_row[channel].row = (uint16_t)(0x8000 | (unsigned)(p - cart(0x2e, 0x8000)));
                part_row[channel].after = (uint16_t)RR(8);
                part_row[channel].remaining = (uint16_t)n;
            }
        }
        /* Without a match rr8 and the reads are still those past the
         * searched list, as on the cartridge. */
        SET(4, desc);
        r[0] = (uint8_t)n; r[2] = p[0]; SET(6, word_at(p + 1)); SET(10, word_at(p + 3));
        if (!n) return;
    }
found:
    b7cbc();
    r[6] = 0;
    mult(6, 6);
    SET(10, RR(10) + RR(6));
    SET(12, nextw(10));
    SET(14, nextw(10));
    SET(8, nextw(10));
}
static void b7814(void) { b7c13(); r[6] = 0; b7cf6(); mult(6, 5); SET(8, RR(8) + RR(6)); }

/* 26:78F1: no contact for channel 1 with 029D bit 3, the others bit 5. */
static void b78f1(void)
{
    r[6] = ram[0x29e];
    if (!(r[6] & 0x20)) return;
    r[6] = ram[0x29d];
    if (d1() == 1) { if (r[6] & 8) b7049(); }
    else if (r[6] & 0x20) b7049();
}

/* 26:79EC / 26:79E7: level parts at the sub-object position. */
SONIC_HOT static void level_parts(unsigned list)
{
    SET(6, list);
    window = 0x2e;
    r[0] = (uint8_t)next(6);
    for (;;) {
        r[5] = (uint8_t)next(6);
        SET(8, nextw(6));
        if (r[5] == de()) break;
        if (!--r[0]) return;
    }
    /* 26:7A02, one sprite per entry (X word, Y byte). The position 00D8/
     * 00DA and the flip stay the same through the loop, 26:7FCB advances
     * 00D6 for each entry, and nothing reads the loop's registers after it,
     * so the loop runs on locals (a boss explosion draws 78 of these). */
    const uint8_t *q = table_at(RR(8));
    unsigned count = *q++, desc = U(0xd6), x = U(0xd8), y = U(0xda);
    window = 0x2e;
    b7681();
    unsigned flips = r[0] & 3, palette = shade ? shade : 0xe4;
    desc = world_cloud_parts(LAYER_ENEMIES, desc, q, count, (int)x, (int)y, flips, palette);
    SU(0xd6, desc);
}

/* 26:7A2E / 26:7A46: parts drawn for the sub-object descriptor (2E:8E0F). */
static void b7a46_slow(void)
{
    r[1] = (uint8_t)next(8);
    do {
        unsigned count = r[1];
        window = 0x2e;
        SET(10, nextw(8));
        r[3] = (uint8_t)next(8);
        r[7] = (uint8_t)next(8);
        b7ab3();
        unsigned at = RR(8);
        SU(0xd6, RR(4));
        SET(6, RR(4));
        b70d8();
        b7681();
        b7650();
        SET(14, U(0xda));
        r[2] = r[3] & 0x80 ? 0xff : 0;
        SET(14, RR(14) + RR(2));
        b7108();
        draw();
        b78f1();
        b70b0();
        SET(8, at);
        r[1] = (uint8_t)count;
    } while (--r[1]);
}

/* Same register/RAM result as 26:7A46. Valid bank-2E part lists can read
 * their four-byte records and bank-22 dimensions directly; the old path
 * remains for addresses outside those ROM windows. This removes the ten
 * register-helper calls per part without changing sprite/contact order. */
SONIC_HOT static void b7a46(void)
{
    unsigned initial = RR(8), count = ld(initial), total = count ? count : 0x100;
    if (window != 0x2e || initial < 0x8000 || initial + 1 + 4 * total > 0xa000) {
        b7a46_slow();
        return;
    }
    const uint8_t *q = cart(0x2e, initial + 1);
    unsigned pc = initial + 1;
    do {
        unsigned xoff = word_at(q), dy = q[2], index = (q[3] << 1) & 0xff;
        unsigned desc = rw(0x2e, 0x8880 + index);
        q += 4; pc += 4;
        if (desc < 0x8000 || desc >= 0x9fff) {
            /* Restore precisely the registers just after 26:7AB3. */
            r[1] = (uint8_t)count; SET(8, pc); SET(10, xoff);
            r[3] = (uint8_t)dy; SET(4, desc); r[6] = 0; r[7] = (uint8_t)index;
            SU(0xd6, desc); SET(6, desc);
            b70d8(); b7681(); b7650(); SET(14, U(0xda));
            r[2] = r[3] & 0x80 ? 0xff : 0; SET(14, RR(14) + RR(2));
            b7108(); draw(); b78f1(); b70b0(); SET(8, pc);
        } else {
            const uint8_t *size = cart(0x22, desc);
            unsigned w = size[0], h = size[1], hotspot = ram[0x2a0];
            unsigned flags = ram[0x29d];
            unsigned flip = flags & 4 ? 1 : flags & 0x10 ? 3 : ram[0x29c] & 4 ? 1 : 0;
            if (flip & 1) xoff = (uint16_t)(-xoff - w);
            unsigned x = (uint16_t)(U(0xf4) + hotspot + xoff);
            unsigned y = (uint16_t)(U(0xda) + (int8_t)dy);
            SU(0xd6, desc); SU(0xd8, x); SU(0xda, y);
            ram[0xf2] = (uint8_t)w; ram[0xf3] = (uint8_t)h;
            world_sprite_shade(LAYER_ENEMIES, desc, (int16_t)x, (int16_t)y, flip,
                               shade ? shade : 0xe4);
            unsigned contact_flags = ram[0x29e], hidden = 0;
            if (contact_flags & 0x20) {
                contact_flags = ram[0x29d];
                hidden = contact_flags & (d1() == 1 ? 8 : 0x20);
                if (hidden) ram[0xf2] = 0;
            }
            enemy_touch(ram[0xf2], h);
            r[0] = (uint8_t)flip; r[2] = ram[0xf2]; r[3] = (uint8_t)h;
            SET(4, desc); if (hidden) r[4] = 0;
            r[6] = (uint8_t)contact_flags; r[7] = (uint8_t)hotspot;
            SET(8, pc); SET(10, xoff); SET(12, x); SET(14, y);
            window = 0x22;
        }
        count = (count - 1) & 0xff;
        r[1] = (uint8_t)count;
    } while (count);
}

static void b7a2e(void)
{
    const uint8_t *p = table_at(0x8e0f);
    unsigned n = *p ? *p : 0x100, desc = U(0xd6);
    ++p;
    for (; n; --n, p += 5)
        if (word_at(p + 1) == desc && p[0] == de()) {
            r[0] = (uint8_t)n; r[4] = p[0];
            SET(2, desc); SET(8, word_at(p + 3));
            b7a46();
            return;
        }
}
static void b7a81(void)
{
    if (de() != 5) return;
    r[6] = ram[0x2db];
    r[5] = ram[0x2da];
    if (!r[6]) {
        r[5]++; ram[0x2da] = r[5];
        r[6] = 1; ram[0x2db] = r[6];
    }
    r[6]--; ram[0x2db] = r[6];
    r[4] = 0;
    r[5] <<= 1;
    window = 0x2e;
    SET(8, ldw(0x8d9a + RR(4)));
    b7a46();
}
static void b78d7(void)
{
    r[6] = ram[0x29d];
    if (!(r[6] & 0x40)) return;
    r[6] = ram[0x29b];
    if (r[6] & 0x80) return;
    level_parts(0x8d2f);
    b7a2e();
    b7a81();
}

/* 26:790D: draw the sub-object, or end it below the boss. */
static void b790d(void)
{
    r[6] = ram[0x29e];
    if (!(r[6] & 0x20)) {
        SET(10, U(0xf6) + 0x64);
        if (RR(14) > RR(10)) { b7931(); return; }
    }
    r[6] = ram[0x29b];
    if ((r[6] & 0x80) && d1() != 1) return;
    draw();
}

/* 26:7B3A */
static void b7b3a(void) { r[7] = 0; b7cd9(); b793c(); b7974(); }
static void b7b29(void) { b7cd9(); b793c(); }

/* 26:7AF1: the end of a sub-object frame (r7 the next frame). */
static void b7af1(void)
{
    r[6] = ram[0x29e];
    if (!(r[6] & 0x20)) {
        /* 26:7BD1 */
        SET(6, U(0x2aa));
        if (RR(6) == 0x81b3) { b7cbc(); if (r[7] == 6) b7931(); }
        else if (RR(6) == 0x868b) { b7cbc(); if (r[7] == 1) b7931(); }
        else { b7cbc(); if (r[7] > 1) { r[7] = 1; b7cd9(); } }
        return;
    }
    r[2] = (uint8_t)(de() << 1);
    switch (de()) {
    case 0:   /* 26:7B1C */
        if (d1() == 1) { r[7] = 0; b7b29(); }
        else if (r[7] >= 2) { r[7] = 1; b7b29(); }
        return;
    case 1:   /* 26:7B34 */
        if (r[7] >= 5) b7b3a();
        return;
    case 2:   /* 26:7B46 */
        if (r[7] != 0x10) {
            r[6] = 0; r[0] = 0; r[1] = 2;
            unsigned v = RR(6);
            SET(6, v / 2);
            r[0] = (uint8_t)(v % 2);
            if (r[0]) return;
            if (U(0xf8) <= 0x2bc0) { b793c(); return; }
        }
        r[7] = 0xa; b7cd9(); b793c();
        return;
    case 3:   /* 26:7B6D */
        if (r[7] == 6) b7b3a();
        return;
    case 5:   /* 26:7B81 */
        if (r[7] > 5) { b7b3a(); r[7] = 0; ram[0x2da] = r[7]; r[6] = 1; ram[0x2db] = r[6]; }
        return;
    case 6:   /* 26:7B97 */
        if (r[7] == 0xc) { b7b3a(); return; }
        r[6] = 0; r[0] = 0; r[1] = 2;
        {
            unsigned v = RR(6);
            SET(6, v / 2);
            r[0] = (uint8_t)(v % 2);
        }
        if (r[0]) return;
        b793c();
        b7974();
        return;
    case 7:   /* 26:7B77 */
        if (r[7] > 0) b7b3a();
        return;
    case 10:  /* 26:7BB6 */
        if (r[7] > 7) { r[7] = 4; b7cd9(); }
        return;
    default:  /* the table at 26:7B04 holds 0 for levels 4, 8, 9 and 0B */
        return;
    }
}

/* 26:7823: run the sub-objects of channels 0 and 1. */
static void b7823(void)
{
    for (;;) {
        /* 26:7995 */
        r[7] = ram[0x29e];
        if (!(r[7] & 0x20)) {
            r[6] = ram[0x2a4];
            r[4] = (uint8_t)(d1() << 1);
            r[6] |= 0x10 >> d1();
            ram[0x2a4] = r[6];
        }
        b7c7f();
        if (r[7]) {
            /* 26:7BFB */
            r[7] -= 1;
            b7c9f();
            if (r[7]) goto step;
            b7cf6();
            r[7] += 1;
            b7d1c();
        }
        for (;;) {
            /* 26:782F */
            b7814();
            r[7] = (uint8_t)next(8);
            if (r[7] != 0xff) { b7c9f(); break; }
            /* 26:7ABC */
            r[7] = 0;
            b7d1c();
            b7cbc();
            r[7] += 1;
            b7cd9();
            b7cbc();
            b7af1();
            r[6] = ram[0x29e];
            r[4] = (uint8_t)(d1() << 1);
            if (r[6] & done_bit[d1()]) return;
        }
step:
        /* 26:783D */
        b7814();
        SET(8, RR(8) + 1);
        r[6] = (uint8_t)next(8); ram[0x29d] = r[6];
        r[7] = (uint8_t)next(8);
        b79de();
        SU(0xd6, RR(4));
        r[2] = (uint8_t)next(8);
        r[3] = (uint8_t)next(8);
        unsigned keep = RR(12);
        SET(6, U(0xd6));
        b70d8();
        SET(12, keep);
        unsigned saved = window;
        window = 0x2b;
        b7efe();
        b7e51();
        window = saved;
        b7108();
        b790d();
        b78f1();
        b70b0();
        b78d7();
        r[6] = ram[0x29d];
        if (r[6] & 0x80) {
            r[6] = ram[0x29e];
            if (r[6] & 0x20) return;
            /* 26:7899 (outside a fight) */
            SET(6, U(0x2aa));
            if (RR(6) != 0x83ac) return;
            b7d5c();
            r[6] = 0;
            SET(4, U(0xf4) - RR(6));
            SET(4, RR(4) - 4);
            SET(12, RR(4));
            SET(14, U(0xda));
            r[0] = 1;
            SET(4, U(0xd6));
            b7101();
            draw();
            b70b0();
            return;
        }
        if (d1() == 1) {
            /* 26:78C4 */
            r[6] = ram[0x29d];
            if (r[6] & 0x40) level_parts(0x8d4f);
            r[6] = 0;
            ram[0x282] = 0;
            return;
        }
        r[6] = 1;
        ram[0x282] = r[6];
    }
}

/* 26:77EE */
static void b77ee(void)
{
    r[6] = ram[0x29c];
    if (!(r[6] & 0x20)) return;
    r[4] = (uint8_t)(d1() << 1);
    r[6] = ram[0x29e];
    if (r[6] & done_bit[d1()]) return;
    b7823();
}

/* 26:7118: the player touches the boss while attacking. */
static void b7118(void)
{
    r[6] = ram[0xd2];
    if (r[6] & 0x20) return;
    r[6] = ram[0x2ac];
    if (!(r[6] & 0x80)) return;
    b624b();
    unsigned px = U(0xfc), py = U(0xfe), x = U(0xf4), y = U(0xf6);
    unsigned w = ram[0xd4], h = ram[0xd5];
    int hit;
    if (((px - 0xc) & 0xffff) < x) hit = ((px + 0xc) & 0xffff) > x;
    else hit = ((px + 0xc) & 0xffff) < ((x + w) & 0xffff) || ((px - 0xc) & 0xffff) < ((x + w) & 0xffff);
    if (!hit) return;
    if (((py - 0xa) & 0xffff) < y) hit = ((py + 0x14) & 0xffff) > y;
    else hit = ((py + 0xa) & 0xffff) < ((y + h) & 0xffff) || ((py - 0xa) & 0xffff) < ((y + h) & 0xffff);
    if (!hit) return;
    /* 26:721D */
    if (!(ram[0xed] & 0x20)) return;
    r[7] = ram[0x29e];
    if (r[7] & 0x20) b71ca();
    /* 26:7236, the hit of an ordinary enemy, needs 029E bit 5 clear and
     * does not run in a fight. */
}

/* 26:733E: the hit blink (02D7 counts down, 02D6 bits 5-7). */
static void b733e(void)
{
    r[6] = ram[0x2d7];
    if (r[6] > 0) {
        r[6]--;
        ram[0x2d7] = r[6];
        r[6] = ram[0x2d6];
        if (!(r[6] & 0x80)) r[6] |= 0xc0;
        else if (r[6] & 0x40) { r[6] &= ~0x40; r[6] |= 0x20; }
        else if (r[6] & 0x20) { r[6] &= ~0x20; r[6] &= ~0x80; }
        ram[0x2d6] = r[6];
        return;
    }
    r[6] = ram[0x2d6] & 0x1f;
    ram[0x2d6] = r[6];
}

/* ---- The pass ---- */

static void b6037(void);

/* 26:60DC: one step of the boss channel. */
static void b60dc(void)
{
    b6c45();
    if (r[7]) {
        /* 26:66DE */
        b6c45();
        r[7] -= 1;
        b6c73();
        if (r[7]) goto steps;
        b66f3();
    }
    for (;;) {
        /* 26:60E5 */
        b60cd();
        r[7] = (uint8_t)next(8);
        if (r[7] != 0xff) { b6c73(); break; }
        /* 26:6457 */
        r[7] = 0;
        b6cf0();
        b6c90();
        r[7] += 1;
        b6cad();
        b6472();
        r[6] = ram[0x29e];
        if (r[6] & 0x10) return;
    }
steps:
    /* 26:60F3 */
    b60cd();
    SET(8, RR(8) + 1);
    b6757();
    r[6] = (uint8_t)next(8); ram[0x29c] = r[6];
    b68bc();
    r[6] = (uint8_t)next(8); ram[0xd2] = r[6];
    r[6] = (uint8_t)next(8); ram[0xf1] = r[6];
    b68d8();
    r[6] = (uint8_t)next(8);
    b6895();
    b70c0();
    SET(6, U(0x2dd));
    b70cb();
    b6270();
    b70ee();
    b61d6();
    b61f3();
    b70b0();
    if (de() == 0) {
        /* 26:6162 */
        r[6] = ram[0x2ac];
        if (r[6] & 0x40) {
            r[7] = ram[0xf0];
            if (!(r[7] & 0x20)) { r[7] |= 0x20; r[6] = 1; }
            else if (!(r[7] & 0x40)) { pieces(8); r[7] = ram[0xf0] | 0x40; r[6] = 2; }
            else { pieces(0x10); goto done; }
            /* 26:6190: the next channel runs from 26:6037. */
            ram[0x282] = r[6];
            ram[0xf0] = r[7];
            b6037();
            return;
        }
    } else {
        b63ae();
        b638d();
        r[6] = ram[0x29c];
        if (!(r[6] & 0x80)) b62d8();
    }
done:
    /* 26:6144 */
    b6974();
    r[6] = 0; ram[0x282] = 0;
    ram[0xd1] = 0;
    r[6] = ram[0xf0];
    r[6] &= ~0x60;
    ram[0xf0] = r[6];
    SET(12, U(0xcc)); SU(0xf4, RR(12));
    SET(14, U(0xce)); SU(0xf6, RR(14));
}

/* 26:6037: the arena of channel 0282 and the pass over it. */
static void b6037(void)
{
    b69dc();
    SET(6, ldw(0x808c + RR(2)));
    r[2] = 0;
    r[3] = ram[0x282];
    mult(2, 0xe);
    SET(6, RR(6) + RR(2));
    b6902();
    b6830();
    if (U(0xf4)) {
        b6792();
        r[6] = ram[0x29e];
        SET(2, U(0xf4) + U(0xd6));
        if (U(0xf8) < RR(2)) {
            if (r[6] & 0x20) return;
            enemies_normal();
            return;
        }
    }
    if (!(r[6] & 0x20)) { enemies_normal(); return; }
    if (r[6] & 0x10) return;
    b60dc();
    /* 26:74A7 */
    SET(6, 0x8151);
    b74b4();
    b77ee();
    b7118();
    b733e();
}

void enemies_update(void)
{

    r[6] = 0; ram[0xf0] = 0;
    r[6] = 0; ram[0x282] = 0;
    /* 26:6811: Hydrocity's slide locks the controls. */
    if (de() == 2 && U(0xf8) > 0x2000 && U(0xf8) < 0x2028) { r[2] = ram[0x20a] | 2; ram[0x20a] = r[2]; }
    b6037();
}
