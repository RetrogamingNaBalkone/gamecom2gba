#include "level.h"
#include "sonic.h"
#include "video.h"
#include "player.h"
#include "enemies.h"
#include "objects.h"
#include "pause.h"
#include "audio.h"
#include "text.h"

/* Internal RAM of the original (00-3FF). Addresses keep their cartridge
 * meaning so the engine can follow the routines it reimplements. */
struct Shared shared EWRAM;

enum { SCREEN_GAME_OVER = 10 };

/* Timers 2 and 3 count CPU cycles; audio reserves timers 0 and 1. */
static unsigned cycles(void)
{
    unsigned high = REG16(0x0400010c), low = REG16(0x04000108);
    if (REG16(0x0400010c) != high) { high = REG16(0x0400010c); low = REG16(0x04000108); }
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

/* 24:67D6 HUD and 20:4941 score. Lives use the port's own font on BG0. */
static void draw_hud(void)
{
    video_hud();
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
    text_hud(ram[0x210]);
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
 * bit 4). Returns 1 when the tally ends. text_tally draws the original
 * words and positions with the port's own font. */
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
    video_stage_clear();
    unsigned time = ram[0x2c7], c = ram[0xe0], n = 0;
    uint16_t desc[4], pos[4];
    if (time > 0x1e) {
        if (ram[0xde] & 3) {
            desc[n] = (uint16_t)rw(0x25, 0x6e4d + 4 * c); pos[n++] = (uint16_t)rw(0x25, 0x6e4f + 4 * c);
            if (time > 0x32) {
                desc[n] = 0x90c7; pos[n++] = 0x1d3c;
                desc[n] = (uint16_t)rw(0x25, 0x6e59 + 2 * ((ram[0xde] & 3) - 1)); pos[n++] = 0x9955;
            }
        } else {
            /* After the fourth level, 20:48E9 draws the final score. */
            desc[n] = (uint16_t)rw(0x25, 0x6e41 + 4 * c); pos[n++] = (uint16_t)rw(0x25, 0x6e43 + 4 * c);
            if (time > 0x3c) { desc[n] = 0x91e9; pos[n++] = 0x120c; }
        }
    }
    if (!(ram[0xde] & 3) && time > 0x5a) {
        draw(0x922a, 0x18, 0x30, 0);
        for (unsigned i = 0; i < 6; ++i) {
            unsigned byte = ram[0x20d - i / 2];
            unsigned digit = i & 1 ? byte & 15 : byte >> 4;
            draw(rw(0x20, 0x4996 + 2 * digit), 0x72 + 10 * i, 0x30, 0);
        }
    }
    while (n--) draw(desc[n], pos[n] >> 8, pos[n] & 0xff, 0);
}

/* 23:7EBD: the player rises and falls off the LCD, one step per update.
 * CLEAR runs the passes of 23:6062 while 02C6 bit 5 is set. */
enum { PLAYING, RISING, FALLING, GAME_OVER, CLEAR, RESTART_OUT, RESTART_IN };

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
    return RESTART_OUT; /* 7F72, then 4D33 and 7F39 in the display loop. */
}

void level_play(unsigned level, unsigned character, void (*frame)(void),
                const unsigned *held, const unsigned *pressed)
{
    static const char magic[16] = "SONIC-JAM-RAM-1";
    for (unsigned i = 0; i < 16; ++i) shared.magic[i] = magic[i];
    shared.updates = 0;
    shared.spawn_magic = 0;
    for (unsigned i = 0; i < sizeof ram; ++i) ram[i] = 0;
    ram[0xde] = level;
    ram[0xe0] = character;
    ram[0x210] = 3;
    player_start();
    video_level(level);
    sonic_music(rb(0x24, 0x63ce + level));
    world_clear();
    /* The original update takes five or six display periods (Tigerbyte,
     * all three games). Alternate them for an average of 5.5. A BIOS tick
     * lasts three periods; the clock timer runs 16 ticks. */
    REG16(0x0400010a) = REG16(0x0400010e) = 0;
    REG16(0x04000108) = REG16(0x0400010c) = 0;
    REG16(0x0400010e) = 0x84;
    REG16(0x0400010a) = 0x80;
    unsigned period = 0, wait = 5, timer = 0, paused = 0, phase = PLAYING;
    /* The picture moves every display period. Between two updates the camera
     * and the player's LCD position are interpolated; the logic is unchanged. */
    int from[4], to[4];
    snapshot(to);
    for (unsigned i = 0; i < 4; ++i) from[i] = to[i];
    shared.spawn_update = shared.updates;
    shared.spawn_level = level;
    shared.spawn_magic = 0x53504e31;
    /* The drawing pass of an update runs one display period after the
     * player part, so that the two never share a period. The position the
     * drawing pass sees (23:6220) is kept in `posed` meanwhile. */
    unsigned pending = 0, hold = 0, last_keys = 0, press = 0, flash = 0;
    unsigned profile_ready = 0;
    uint8_t keep[6], posed[6];
    for (;;) {
        video_profile_gameplay(profile_ready && phase == PLAYING && !hold && !paused);
        profile_ready = 1;
        if (pending) {
            unsigned death = pending == 2;
            pending = 0;
            for (unsigned i = 0; i < 4; ++i) ram[0xfc + i] = posed[i];
            ram[0xe8] = posed[4]; ram[0xe9] = posed[5];
            unsigned t2 = cycles();
            drawing_pass();
            shared.cycles[2] = cycles() - t2;
            if (death) {
                /* 23:7EC8 follows the first death picture. The blocking
                 * death handler retains the posed position until it ends;
                 * keep[] remains the dispatcher's saved pre-pose position. */
                ram[0x237] = ram[0x238] = 0;
                ram[0xe7]++;
                ram[0xe4] = 0x24;
                phase = RISING;
                snapshot(to);
                for (unsigned i = 0; i < 4; ++i) from[i] = to[i];
            } else {
                for (unsigned i = 0; i < 4; ++i) ram[0xfc + i] = keep[i];
                ram[0xe8] = keep[4]; ram[0xe9] = keep[5];
                /* 23:61D1 onwards */
                level_end();
                if (tally(press)) { phase = CLEAR; hold = FLASH_PERIODS - wait; flash = 1; }
                /* 61D7 -> 24:68B0 runs after 7E24 has suppressed the
                 * clock on the first tally pass as well as later passes. */
                if (ram[0xc8] & 1) clock();
                player_arena();
                finish(from, to);
            }
        }
        if (phase == PLAYING && (*pressed & KEY_START) && !(shared.feed & 0x100)) {
            paused ^= 1;
            pause_codes_reset();
            sonic_music_pause(paused);
        } else if (paused) pause_codes_input(*pressed);
        if (!paused && hold) --hold;
        else if (!paused && phase == RESTART_OUT) {
            player_start();
            drawing_pass();
            phase = RESTART_IN;
            hold = FLASH_PERIODS;
            flash = 2;
            snapshot(to);
            for (unsigned i = 0; i < 4; ++i) from[i] = to[i];
        }
        else if (!paused && phase == RESTART_IN) {
            /* 61C6/620B discard the saved position after a restart and
             * call 20:4D33 again before returning to the dispatcher. */
            player_start();
            phase = PLAYING;
            flash = 0;
            period = timer = 0;
            finish(from, to);
        }
        else if (!paused && phase == GAME_OVER) {
            /* 0213 bit 4 means any new key; 0214 bit 4 is new A.
             * No raw polls occur inside the blocking death animation. */
            if (sonic_input_poll() & (KEY_A | KEY_B | KEY_START)) return;
            for (unsigned k = 0; k < 5; ++k) {
                if (ram[0x2c7] != 0xff) ram[0x2c7]++;
                shared.updates++;
            }
        }
        else if (!paused && phase == CLEAR) {
            /* 23:6062 */
            unsigned confirm = sonic_input_poll();
            for (unsigned k = 0; k < CLEAR_PASSES && phase == CLEAR; ++k) {
                if (ram[0x2c7] != 0xff) ram[0x2c7]++;
                if (ram[0x2c7] > 0xf0) {
                    if (!(ram[0xde] & 3)) {
                        /* Original A (0213/0214 bit 4) returns through
                         * 8003 + 3 to the menus. Use the port's normal
                         * confirmation aliases here as on GAME OVER. */
                        if (confirm & (KEY_A | KEY_B | KEY_START)) return;
                        continue;
                    }
                    /* 20:4D33 starts the next level; 23:7F39 flashes. */
                    player_start();
                    video_level(ram[0xde]);
                    sonic_music(rb(0x24, 0x63ce + ram[0xde]));
                    drawing_pass();
                    phase = PLAYING;
                    hold = FLASH_PERIODS - wait;
                    flash = 2;
                    period = 0;
                    timer = 0;
                    snapshot(to);
                    for (unsigned i = 0; i < 4; ++i) from[i] = to[i];
                }
                player_arena();
                shared.updates++;
                if (phase == PLAYING) {
                    shared.spawn_update = shared.updates;
                    shared.spawn_level = ram[0xde];
                }
                /* The pass that loads the next level gets a period of its
                 * own, so that a finished pass is always counted. */
                if (ram[0x2c7] == 0xf0) break;
            }
        } else if (!paused) {
            ++timer;
            if (++period >= wait) {
                period = 0;
                wait ^= 5 ^ 6;
                if (phase == PLAYING) {
                    /* 20:4C4B latches timer expiry before player logic.
                     * Tally (7E24) and death (7EBD) may clear it before
                     * the HUD commits the clock at the end of the pass. */
                    ram[0xc8] &= ~1;
                    if (shared.feed & 0x200) {
                        ram[0x20e] = (uint8_t)(shared.feed >> 16);
                        ram[0x20f] = (uint8_t)(shared.feed >> 24);
                    } else if (timer >= 16 * 3) { timer = 0; ram[0xc8] |= 1; }
                }
                if (phase == PLAYING) {
                    /* 23:6053 */
                    unsigned t0 = cycles();
                    unsigned keys = shared.feed & 0x100 ? fed_keys() : *held;
                    sonic_input_poll();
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
                        for (unsigned i = 0; i < 4; ++i) posed[i] = ram[0xfc + i];
                        posed[4] = ram[0xe8]; posed[5] = ram[0xe9];
                        for (unsigned i = 0; i < 4; ++i) ram[0xfc + i] = keep[i];
                        ram[0xe8] = keep[4]; ram[0xe9] = keep[5];
                        /* As for a normal pass, draw one display period
                         * later, before the next 5/6-period death step. */
                        pending = 2;
                    } else {
                        for (unsigned i = 0; i < 4; ++i) posed[i] = ram[0xfc + i];
                        posed[4] = ram[0xe8]; posed[5] = ram[0xe9];
                        for (unsigned i = 0; i < 4; ++i) ram[0xfc + i] = keep[i];
                        ram[0xe8] = keep[4]; ram[0xe9] = keep[5];
                        pending = 1;
                    }
                } else {
                    phase = die_step(phase);
                    if (phase == GAME_OVER) {
                        /* 61C3 draws once more after the death handler;
                         * 61C9 then pops the saved pre-pose coordinates. */
                        drawing_pass();
                        for (unsigned i = 0; i < 4; ++i) ram[0xfc + i] = keep[i];
                        ram[0xe8] = keep[4]; ram[0xe9] = keep[5];
                        video_screen(SCREEN_GAME_OVER);
                    }
                    if (phase == RESTART_OUT) { hold = FLASH_PERIODS; flash = 1; }
                }
                /* 23:7EBD is one blocking call within a level update.
                 * Its animation passes are not entries into 23:6053. */
                if (!pending) {
                    if (phase == PLAYING || phase == GAME_OVER) {
                        player_arena();
                        finish(from, to);
                    }
                    else {
                        snapshot(to);
                        for (unsigned i = 0; i < 4; ++i) from[i] = to[i];
                    }
                }
            }
        }
        unsigned elapsed = FLASH_PERIODS - hold;
        unsigned palette = 0xe4;
        if (hold && flash == 1)
            palette = elapsed < 4 ? 0xe4 : elapsed < 34 ? 0xf9 : elapsed < 64 ? 0xfe : 0xff;
        else if (hold && flash == 2)
            palette = elapsed < 4 ? 0xff : elapsed < 34 ? 0xfe : elapsed < 64 ? 0xf9 : 0xe4;
        video_lcd_palette(palette);
        if (phase == GAME_OVER) { frame(); continue; }
        if (phase == CLEAR && !hold) { stage_clear(); frame(); continue; }
        int view[4];
        for (unsigned i = 0; i < 4; ++i)
            view[i] = to[i] + (from[i] - to[i]) * (int)(wait - period) / (int)wait;
        if (paused || pending) for (unsigned i = 0; i < 4; ++i) view[i] = to[i];
        video_camera(view[0], view[1]);
        text_pause(paused);
        if (ram[0xdf] == 0x24)
            text_tally(ram[0x23a], ram[0x25a] << 8 | ram[0x25b]);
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
        objects_show_clouds(view[0], view[1]);
        shared.cycles[3] = cycles() - t3;
        frame();
    }
}
