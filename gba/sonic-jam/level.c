#include "level.h"
#include "sonic.h"
#include "video.h"
#include "player.h"

/* Internal RAM of the original (00-3FF). Addresses keep their cartridge
 * meaning so the engine can follow the routines it reimplements. */
struct Shared shared EWRAM;

static void draw(unsigned desc, int x, int y, unsigned priority)
{
    video_sprite(video_descriptor(desc), x, y, 0, priority);
}

/* 24:6494 draws the placed rings from the bank 2C list at 24:647C. */
static void draw_rings(int camera_x, int camera_y)
{
    static const uint16_t frames[4] = {0x8e06, 0x8e56, 0x827b, 0x8e51};
    static const uint8_t lift[4] = {8, 6, 3, 6};
    unsigned list = rw(0x24, 0x647c + 2 * ram[0xde]);
    unsigned count = rb(0x2c, list), phase = ram[0x25d] & 15;
    for (unsigned i = 0; i < count; ++i) {
        if (ram[0x25e + (i >> 3)] & (0x80 >> (i & 7))) continue;
        int x = (int16_t)rw(0x2c, list + 1 + 4 * i) - lift[phase] - camera_x;
        int y = (int16_t)rw(0x2c, list + 3 + 4 * i) - 8 - camera_y;
        if (x > -16 && x < 200 && y > -16 && y < 160) draw(frames[phase], x, y, 2);
    }
}

static void digit(unsigned value, int x, int y)
{
    draw(rw(0x20, 0x4982 + 2 * (value % 10)), x, y, 0);
}

/* 24:67D6 HUD and 20:4941 score. The cartridge prints the lives with the
 * BIOS font (20:51CB), which the converter does not read. */
static void draw_hud(void)
{
    draw(0x9054, 0x08, 0x06, 0);
    draw(0x905e, 0x08, 0x10, 0);
    draw(0x8f7d, 0x31, 0x11, 0);
    draw(0x9059, 0x08, 0x1a, 0);
    for (unsigned i = 0; i < 6; ++i) {
        unsigned byte = ram[0x20d - i / 2];
        digit(i & 1 ? byte & 15 : byte >> 4, 0x28 + 7 * i, 0x06);
    }
    unsigned seconds = ram[0x20e];
    digit(ram[0x20f], 0x28, 0x10);
    digit(seconds / 10, 0x36, 0x10);
    digit(seconds, 0x3d, 0x10);
    unsigned rings = (uint16_t)(ram[0x25a] << 8 | ram[0x25b]);
    digit(rings / 100, 0x28, 0x1a);
    digit(rings / 10, 0x2f, 0x1a);
    digit(rings, 0x36, 0x1a);
    draw(rw(0x24, 0x68aa + 2 * ram[0xe0]), 0x04, 0x90, 0);
}

/* 24:68B0: seconds advance once per 16-tick timer (20:4C4B). */
static void clock(void)
{
    unsigned s = ram[0x20e] + 1;
    if (s >= 60) {
        if (ram[0x20f] + 1 >= 10) return;
        ram[0x20f]++;
        s = 0;
    }
    ram[0x20e] = s;
}

/* Camera X/Y and the player's world X/Y as shown on the LCD. */
static void snapshot(int v[4])
{
    v[0] = (int16_t)(ram[0xf8] << 8 | ram[0xf9]);
    v[1] = (int16_t)(ram[0xfa] << 8 | ram[0xfb]);
    v[2] = v[0] + ram[0xe8];
    v[3] = v[1] + ram[0xe9];
}

void level_play(unsigned level, unsigned character, void (*frame)(void),
                const unsigned *held, const unsigned *pressed)
{
    static const char magic[16] = "SONIC-JAM-RAM-1";
    for (unsigned i = 0; i < 16; ++i) shared.magic[i] = magic[i];
    shared.updates = 0;
    for (unsigned i = 0; i < sizeof ram; ++i) ram[i] = 0;
    ram[0xde] = level;
    ram[0xe0] = character;
    ram[0x210] = 3;
    player_start();
    video_level(level);
    /* The original update takes five or six display periods (Tigerbyte,
     * all three games). Alternate them for an average of 5.5. A BIOS tick
     * lasts three periods; the clock timer runs 16 ticks. */
    unsigned period = 0, wait = 5, timer = 0, paused = 0;
    /* The picture moves every display period. Between two updates the camera
     * and the player's LCD position are interpolated; the logic is unchanged. */
    int from[4], to[4];
    snapshot(to);
    for (unsigned i = 0; i < 4; ++i) from[i] = to[i];
    for (;;) {
        if (*pressed & KEY_START) paused ^= 1;
        if (!paused) {
            ++timer;
            if (++period >= wait) {
                period = 0;
                wait ^= 5 ^ 6;
                if (timer >= 16 * 3) { timer = 0; clock(); }
                player_update(*held);
                shared.updates++;
                unsigned phase = ram[0x25d] + 0x10;
                ram[0x25d] = phase > 0x30 ? ((phase + 1) & 3) : phase;
                for (unsigned i = 0; i < 4; ++i) from[i] = to[i];
                snapshot(to);
                for (unsigned i = 0; i < 4; ++i)
                    if (to[i] - from[i] > 64 || from[i] - to[i] > 64) from[i] = to[i];
            }
        }
        int view[4];
        for (unsigned i = 0; i < 4; ++i)
            view[i] = to[i] + (from[i] - to[i]) * (int)(wait - period) / (int)wait;
        if (paused) for (unsigned i = 0; i < 4; ++i) view[i] = to[i];
        video_camera(view[0], view[1]);
        draw_hud();
        player_draw(view[2] - view[0] - ram[0xe8], view[3] - view[1] - ram[0xe9]);
        draw_rings(view[0], view[1]);
        frame();
    }
}
