#include "level.h"
#include "sonic.h"
#include "video.h"
#include "player.h"
#include "enemies.h"
#include "objects.h"

/* Internal RAM of the original (00-3FF). Addresses keep their cartridge
 * meaning so the engine can follow the routines it reimplements. */
struct Shared shared EWRAM;

enum { SCREEN_GAME_OVER = 10 };

/* Timers 0 and 1 count CPU cycles for shared.cycles. */
static unsigned cycles(void)
{
    unsigned high = REG16(0x04000104), low = REG16(0x04000100);
    if (REG16(0x04000104) != high) { high = REG16(0x04000104); low = REG16(0x04000100); }
    return high << 16 | low;
}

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
        if (!(ram[0x25e + (i >> 3)] & (1 << (i & 7)))) continue;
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

/* shared.feed as GBA keys (23:6000 bits: 0 up, 1 down, 2 left, 3 right, 7 A). */
static unsigned fed_keys(void)
{
    unsigned b = shared.feed;
    return (b & 1 ? KEY_UP : 0) | (b & 2 ? KEY_DOWN : 0) | (b & 4 ? KEY_LEFT : 0) |
           (b & 8 ? KEY_RIGHT : 0) | (b & 0x80 ? KEY_A : 0);
}

/* Camera X/Y and the player's world X/Y as shown on the LCD. */
static void snapshot(int v[4])
{
    v[0] = (int16_t)(ram[0xf8] << 8 | ram[0xf9]);
    v[1] = (int16_t)(ram[0xfa] << 8 | ram[0xfb]);
    v[2] = v[0] + ram[0xe8];
    v[3] = v[1] + ram[0xe9];
}

/* The end of a level update: count it, advance the ring animation and
 * start interpolating towards the new positions. */
static void finish(int from[4], int to[4])
{
    shared.updates++;
    unsigned ring = ram[0x25d] + 0x10;
    ram[0x25d] = ring > 0x30 ? ((ring + 1) & 3) : ring;
    for (unsigned i = 0; i < 4; ++i) from[i] = to[i];
    snapshot(to);
    for (unsigned i = 0; i < 4; ++i)
        if (to[i] - from[i] > 64 || from[i] - to[i] > 64) from[i] = to[i];
}

/* The logic of the drawing pass 20:4CCA (25:6000) in its order: objects
 * under the terrain, ring tests and lost rings (24:4C64), objects under the
 * player, the enemies (20:4D5A clears the contact flag first) and the
 * objects over the foreground. */
static void drawing_pass(void)
{
    world_clear();
    objects_draw_back();
    player_rings();
    lost_rings();
    objects_debris();
    objects_lift();
    objects_blocks();
    objects_draw_middle();
    player_blink();
    ram[0xdd] &= ~2;
    enemies_update();
    objects_platforms();
    objects_draw_front();
}

/* 29:7A1B (20:4D1D): the level ends when the boss is beaten (029E bits 5
 * and 7). 27:86CC could end it at an X instead; no level uses that. */
static void level_end(void)
{
    if (ram[0x2b6] & 0x20) return;
    unsigned p = 0x86cc + 3 * ram[0xde];
    if (rb(0x27, p) & 1) {
        if ((int16_t)(ram[0xfc] << 8 | ram[0xfd]) < (int16_t)rw(0x27, p + 1)) return;
    } else if ((ram[0x29e] & 0xa0) != 0xa0) return;
    if (ram[0xdf] == 0x0e || ram[0xdf] == 0x24) return;
    player_set_action(0x0e);
}

/* 23:7E1F: the tally while the player poses (action 24). Each update after
 * 02B7 reaches 0A moves one ring, then one of (9 - minutes) x 5 time steps,
 * to the score as 100 points; a new A press moves the rest at once (0214
 * bit 4). Returns 1 when the tally ends. The words of 25:6CE9 (TIME BONUS,
 * RING BONUS) use the BIOS font and are not drawn yet. */
static int tally(unsigned press)
{
    if (ram[0xdf] != 0x24) return 0;
    ram[0xc8] &= ~1;
    if (!(ram[0x239] & 0x80)) {
        ram[0x239] |= 0x80;
        ram[0x23a] = (uint8_t)((9 - ram[0x20f]) * 5);
    }
    if (ram[0x2b7] < 0x0a) return 0;
    unsigned rings = ram[0x25a] << 8 | ram[0x25b];
    if (rings) {
        do { enemy_score(1); --rings; } while ((press & KEY_A) && rings);
        ram[0x25a] = (uint8_t)(rings >> 8); ram[0x25b] = (uint8_t)rings;
        return 0;
    }
    if (ram[0x23a]) {
        do { enemy_score(1); --ram[0x23a]; } while ((press & KEY_A) && ram[0x23a]);
        return 0;
    }
    /* 23:7F72 flashes the screen, 20:42BF keeps the high score. */
    ram[0xde]++;
    ram[0x2c4] = ram[0x2c7] = 0;
    ram[0x2c6] |= 0x20;
    return 1;
}

/* 25:6DB5: SONIC GOT THROUGH ACT n over the checkered picture. Each
 * picture is a bank 22 descriptor at LCD (pos >> 8, pos & FF), 25:6E5F.
 * Later pictures cover earlier ones; OAM shows its first entries on top,
 * so they are drawn in reverse. */
static void stage_clear(void)
{
    unsigned time = ram[0x2c7], c = ram[0xe0], n = 0;
    uint16_t desc[4], pos[4];
    desc[n] = 0x8ed3; pos[n++] = 0;
    if (time > 0x1e) {
        if (ram[0xde] & 3) {
            desc[n] = (uint16_t)rw(0x25, 0x6e4d + 4 * c); pos[n++] = (uint16_t)rw(0x25, 0x6e4f + 4 * c);
            if (time > 0x32) {
                desc[n] = 0x90c7; pos[n++] = 0x1d3c;
                desc[n] = (uint16_t)rw(0x25, 0x6e59 + 2 * ((ram[0xde] & 3) - 1)); pos[n++] = 0x9955;
            }
        } else {
            /* After the fourth level of a game; 20:48E9 at 5A plays music,
             * not implemented yet. */
            desc[n] = (uint16_t)rw(0x25, 0x6e41 + 4 * c); pos[n++] = (uint16_t)rw(0x25, 0x6e43 + 4 * c);
            if (time > 0x3c) { desc[n] = 0x91e9; pos[n++] = 0x120c; }
        }
    }
    while (n--) draw(desc[n], pos[n] >> 8, pos[n] & 0xff, 0);
}

/* 23:7EBD: the player rises and falls off the LCD, one step per update.
 * CLEAR runs the passes of 23:6062 while 02C6 bit 5 is set. */
enum { PLAYING, RISING, FALLING, GAME_OVER, CLEAR };

/* Display periods of the Tigerbyte capture (reference-stage-clear): the
 * update that ends the tally lasts 94 (23:7F72), so does the pass that
 * starts the next level (20:4D33, 23:7F39), and the 240 passes of the
 * stage clear picture take 22, eleven per period. */
enum { FLASH_PERIODS = 94, CLEAR_PASSES = 11 };

static unsigned die_step(unsigned phase)
{
    if (phase == RISING) {
        ram[0xe4] -= 6;
        unsigned under = ram[0xe9] < ram[0xe4];
        ram[0xe9] -= ram[0xe4];
        if (!under) {
            drawing_pass();
            if (ram[0xe9] > 0x14) return RISING;
        }
        ram[0xe9] = ram[0xe4] = 0;
        return FALLING;
    }
    ram[0xe4] += 10;
    unsigned over = ram[0xe9] + ram[0xe4] > 0xff;
    ram[0xe9] += ram[0xe4];
    if (!over) {
        drawing_pass();
        if (ram[0xe9] < 0xba) return FALLING;
    }
    if (!ram[0x210]) {
        ram[0x2c6] |= 0x80;
        ram[0x2c7] = 0;
        return GAME_OVER;
    }
    /* 20:4D33 restarts the level at the last checkpoint. The screen
     * flashes of 23:7F72 and 23:7F39 are left out. */
    player_start();
    drawing_pass();
    return PLAYING;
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
    world_clear();
    /* The original update takes five or six display periods (Tigerbyte,
     * all three games). Alternate them for an average of 5.5. A BIOS tick
     * lasts three periods; the clock timer runs 16 ticks. */
    REG16(0x04000102) = REG16(0x04000106) = 0;
    REG16(0x04000100) = REG16(0x04000104) = 0;
    REG16(0x04000106) = 0x84;
    REG16(0x04000102) = 0x80;
    unsigned period = 0, wait = 5, timer = 0, paused = 0, phase = PLAYING;
    /* The picture moves every display period. Between two updates the camera
     * and the player's LCD position are interpolated; the logic is unchanged. */
    int from[4], to[4];
    snapshot(to);
    for (unsigned i = 0; i < 4; ++i) from[i] = to[i];
    /* The drawing pass of an update runs one display period after the
     * player part, so that the two never share a period. The position the
     * drawing pass sees (23:6220) is kept in `posed` meanwhile. */
    unsigned pending = 0, hold = 0, last_keys = 0, press = 0;
    uint8_t keep[6], posed[6];
    for (;;) {
        if (pending) {
            pending = 0;
            for (unsigned i = 0; i < 4; ++i) ram[0xfc + i] = posed[i];
            ram[0xe8] = posed[4]; ram[0xe9] = posed[5];
            unsigned t2 = cycles();
            drawing_pass();
            shared.cycles[2] = cycles() - t2;
            for (unsigned i = 0; i < 4; ++i) ram[0xfc + i] = keep[i];
            ram[0xe8] = keep[4]; ram[0xe9] = keep[5];
            /* 23:61D1 onwards */
            level_end();
            if (tally(press)) { phase = CLEAR; hold = FLASH_PERIODS - wait; }
            player_arena();
            finish(from, to);
        }
        if (phase == PLAYING && (*pressed & KEY_START) && !(shared.feed & 0x100)) paused ^= 1;
        if (!paused && hold) --hold;
        else if (!paused && phase == CLEAR) {
            /* 23:6062 */
            for (unsigned k = 0; k < CLEAR_PASSES && phase == CLEAR; ++k) {
                if (ram[0x2c7] != 0xff) ram[0x2c7]++;
                if (ram[0x2c7] > 0xf0) {
                    if (!(ram[0xde] & 3)) {
                        /* After the fourth level: A returns to the menus
                         * (0213/0214 bit 4, scene 8003). */
                        if (*pressed & KEY_A) return;
                        continue;
                    }
                    /* 20:4D33 starts the next level; 23:7F39 flashes. */
                    player_start();
                    video_level(ram[0xde]);
                    drawing_pass();
                    phase = PLAYING;
                    hold = FLASH_PERIODS - wait;
                    period = 0;
                    timer = 0;
                    snapshot(to);
                    for (unsigned i = 0; i < 4; ++i) from[i] = to[i];
                }
                player_arena();
                shared.updates++;
                /* The pass that loads the next level gets a period of its
                 * own, so that a finished pass is always counted. */
                if (ram[0x2c7] == 0xf0) break;
            }
        } else if (!paused) {
            ++timer;
            if (++period >= wait) {
                period = 0;
                wait ^= 5 ^ 6;
                if (phase == PLAYING && (shared.feed & 0x200)) {
                    ram[0x20e] = (uint8_t)(shared.feed >> 16);
                    ram[0x20f] = (uint8_t)(shared.feed >> 24);
                } else if (phase == PLAYING && timer >= 16 * 3) { timer = 0; clock(); }
                if (phase == PLAYING) {
                    /* 23:6053 */
                    unsigned t0 = cycles();
                    unsigned keys = shared.feed & 0x100 ? fed_keys() : *held;
                    press = keys & ~last_keys;
                    last_keys = keys;
                    player_update(keys);
                    unsigned t1 = cycles();
                    for (unsigned i = 0; i < 4; ++i) keep[i] = ram[0xfc + i];
                    keep[4] = ram[0xe8]; keep[5] = ram[0xe9];
                    player_pose();
                    hazards();
                    unsigned t2 = cycles();
                    shared.cycles[0] = t1 - t0;
                    shared.cycles[1] = t2 - t1;
                    if (player_hurt()) {
                        /* 23:7EBD */
                        ram[0xc8] &= ~1;
                        player_set_action(0x0d);
                        drawing_pass();
                        ram[0x237] = ram[0x238] = 0;
                        ram[0xe7]++;
                        ram[0xe4] = 0x24;
                        phase = RISING;
                    } else {
                        for (unsigned i = 0; i < 4; ++i) posed[i] = ram[0xfc + i];
                        posed[4] = ram[0xe8]; posed[5] = ram[0xe9];
                        for (unsigned i = 0; i < 4; ++i) ram[0xfc + i] = keep[i];
                        ram[0xe8] = keep[4]; ram[0xe9] = keep[5];
                        pending = 1;
                    }
                } else if (phase == GAME_OVER) {
                    /* 23:6062: GAME OVER until 02C7 passes F0. */
                    if (ram[0x2c7] != 0xff) ram[0x2c7]++;
                    if (ram[0x2c7] > 0xf0) return;
                } else {
                    phase = die_step(phase);
                    if (phase == GAME_OVER) video_screen(SCREEN_GAME_OVER);
                }
                if (!pending) finish(from, to);
            }
        }
        if (phase == GAME_OVER) { frame(); continue; }
        if (phase == CLEAR && !hold) { stage_clear(); frame(); continue; }
        int view[4];
        for (unsigned i = 0; i < 4; ++i)
            view[i] = to[i] + (from[i] - to[i]) * (int)(wait - period) / (int)wait;
        if (paused || pending) for (unsigned i = 0; i < 4; ++i) view[i] = to[i];
        video_camera(view[0], view[1]);
        draw_hud();
        /* OAM shows its first entries on top, so the sprites go in the
         * reverse order of 25:6000. The dying player (00DF = 0D) is drawn
         * last there, over the foreground (25:6028). */
        unsigned t3 = cycles();
        int px = view[2] - view[0] - ram[0xe8], py = view[3] - view[1] - ram[0xe9];
        int dying = ram[0xdf] == 0x0d;
        if (dying) player_draw(px, py);
        world_draw(LAYER_ENEMIES, LAYER_FRONT, view[0], view[1]);
        if (!dying) player_draw(px, py);
        world_draw(LAYER_RINGS, LAYER_MIDDLE, view[0], view[1]);
        draw_rings(view[0], view[1]);
        world_draw(LAYER_BACK, LAYER_BACK, view[0], view[1]);
        shared.cycles[3] = cycles() - t3;
        frame();
    }
}
