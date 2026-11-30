/* A small font drawn for the port, not extracted from the BIOS.
 * The 8-pixel character cells and 16-pixel text rows retain the original
 * layout; the glyph shapes deliberately differ from the system font. */
#include "sonic.h"
#include "video.h"
#include "text.h"

static uint32_t tiles[64 * 8] EWRAM;
static const char *const glyphs[63] = {
    "0e11111f111111", "1e11111e11111e", "0e11101010110e", "1e11111111111e",
    "1f10101e10101f", "1f10101e101010", "0e11101711110e", "1111111f111111",
    "0e04040404040e", "0702020212120c", "11121418141211", "1010101010101f",
    "111b1515111111", "11191915131311", "0e11111111110e", "1e11111e101010",
    "0e11111115120d", "1e11111e141211", "0f10100e01011e", "1f040404040404",
    "1111111111110e", "11111111110a04", "1111111515150a", "11110a040a1111",
    "11110a04040404", "1f01020408101f",
    "0e11131519110e", "040c040404040e", "0e11010204081f", "1e01010e01011e",
    "02060a121f0202", "1f10101e01011e", "0e10101e11110e", "1f010204080808",
    "0e11110e11110e", "0e11110f01010e",
    "00000e010f110f", "1010161911111e", "00000e1110100f", "01010d1311110f",
    "00000e111f100e", "0609081c080808", "00000f11110f0e", "10101619111111",
    "04000c0404040e", "0200060202120c", "10101214181412", "0c04040404040e",
    "00001a15151515", "00001619111111", "00000e1111110e", "00001e11111e10",
    "00000f11110f01", "00001619101010", "00000f100e011e", "08081c08080906",
    "0000111111130d", "00001111110a04", "0000111115150a", "0000110a040a11",
    "00001111110f0e", "00001f0204081f", "00000000000004"
};

static unsigned hex(unsigned c) { return c >= 'a' ? c - 'a' + 10 : c - '0'; }

void text_init(void)
{
    for (unsigned i = 0; i < 64 * 8; ++i) tiles[i] = 0;
    for (unsigned glyph = 0; glyph < COUNT(glyphs); ++glyph)
        for (unsigned y = 0; y < 7; ++y) {
            unsigned row = hex(glyphs[glyph][2 * y]) * 16 + hex(glyphs[glyph][2 * y + 1]);
            for (unsigned x = 0; x < 5; ++x)
                if (row & (16 >> x)) tiles[glyph * 8 + y] |= 4u << (4 * x);
        }
    video_font((const uint8_t *)tiles);
}

void text_draw(const char *text, int x, int y)
{
    for (; *text; ++text, x += 8) {
        unsigned c = (unsigned char)*text, glyph = 63;
        if (c >= 'A' && c <= 'Z') glyph = c - 'A';
        else if (c >= '0' && c <= '9') glyph = 26 + c - '0';
        else if (c >= 'a' && c <= 'z') glyph = 36 + c - 'a';
        else if (c == '.') glyph = 62;
        if (glyph != 63) video_glyph(glyph, x, y);
    }
}

void text_hud(unsigned lives)
{
    video_lives(23, 26 + lives % 10); /* 24:688E/6897, BIOS cells (3,9)/(4,9). */
}

static void number(unsigned value, int y)
{
    char digits[6];
    unsigned n = 5;
    digits[n] = 0;
    do { digits[--n] = (char)('0' + value % 10); value /= 10; } while (value && n);
    text_draw(digits + n, 144 + (int)n * 8, y);
}

void text_tally(unsigned time_steps, unsigned rings)
{
    /* 25:6CFA/6D03/6D0C/6D15, 8x16 BIOS text grid. */
    text_draw("TIME BONUS", 24, 82);
    text_draw("RING BONUS", 24, 98);
    number(time_steps * 100, 82);
    number(rings * 100, 98);
}

void text_pause(unsigned shown)
{
    video_pause_box(shown);
    if (shown) {
        text_draw("Press PAUSE to", 40, 66);
        text_draw("continue.", 64, 82);
    }
}
