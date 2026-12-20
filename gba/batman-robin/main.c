#include "../palette.h"
#include <stdint.h>

extern const uint32_t assets[];
#define REG(offset) (*(volatile uint16_t *)(0x04000000u + (offset)))
#define DMA ((volatile uint32_t *)0x040000d4)
#define A 1
#define B 2
#define START 8
#define RIGHT 16
#define LEFT 32
#define UP 64
#define DOWN 128
#define R 256
#define L 512
#define EARLY_JUMP 1024
#define JUMP_ON_TICK 2048
#define LANDING_STRIKE 4096
#define STRIKE_ON_TICK 8192
#define APEX_STRIKE 16384
#define CROUCH_TURN 32768
#define CROUCH_STRIDE 65536
#define RUN_KICK_ON_TICK 131072

static const uint8_t maps[] = {26,27,30,28};
static const uint8_t chars[] = {0,1,2,1};

static void copy(const uint32_t *src, unsigned dst, unsigned words) {
    DMA[0] = (uintptr_t)src;
    DMA[1] = dst;
    DMA[2] = 0x84000000 | words;
}

static void clear_map(unsigned bg) {
    // Game Pak DMA forces incrementing reads, so keep the fill word in RAM.
    volatile uint32_t zero = 0;
    DMA[0] = (uintptr_t)&zero;
    DMA[1] = 0x06000000 + 2048*maps[bg];
    DMA[2] = 0x85000000 | (bg == 2 ? 1024 : 512);
}

// Sparse tile maps allow several labels and objects to share one character block.
static unsigned patch_map(unsigned bg, unsigned id, unsigned base, unsigned screen) {
    const uint32_t *table = assets + 8;
    const uint32_t *data = table + (table[id] >> 2);
    volatile uint16_t *map = (volatile uint16_t *)(0x06000000u + 2048u*screen);
    unsigned count = data[0], tiles = data[1];
    unsigned block = (id >= 127 && id <= 136) || id >= 139 ? chars[bg] : id == 106 ? 1 : id == 103 || id == 104 ? 0 :
                     (bg == 0 && id >= 64) || id >= 79 ? 2 : chars[bg];
    copy(data + 2 + count, 0x06000000 + block*16384 + base*32, tiles*8);
    for (unsigned i = 0; i < count; ++i) {
        uint32_t e = data[2+i];
        map[e & 1023] = base + (e >> 16);
    }
    return base + tiles;
}

static unsigned patch(unsigned bg, unsigned id, unsigned base) {
    return patch_map(bg,id,base,maps[bg]);
}

static void layer(unsigned bg, unsigned id) {
    clear_map(bg);
    patch(bg, id, bg == 3 ? 192 : 0);
}

static void vblank(void) {
    while (REG(6) >= 160) {}
    while (REG(6) < 160) {}
}

static void draw_equipment(unsigned row, unsigned slots) {
    layer(0, 48 + row);
    // Adjacent rows can share a tile boundary. Put alternating rows on separate maps.
    clear_map(1);
    clear_map(3);
    unsigned base[2] = {0, 256};
    for (unsigned i = 1; i <= 5; i++) {
        unsigned selected = (slots & 15) == i || (slots >> 4) == i;
        base[i&1] = patch((i&1) ? 3 : 1, 53+i+5*selected, base[i&1]);
    }
    REG(0x0e) = (28 << 8) | (1 << 2) | 1;
    REG(0) = 0xf00;
}

static unsigned toggle_item(unsigned slots, unsigned item) {
    unsigned hi = slots >> 4, lo = slots & 15;
    if (item == hi) return lo << 4;
    if (item == lo) return hi << 4;
    if (!slots) return item;
    if (!hi) return (lo << 4) | item;
    return lo ? slots : slots | item;
}

#include "cart_timer.h"
#include "decisions.h"
#include "audio.h"

#define MUSIC_SAVE ((volatile uint8_t *)0x0e000000)
static void draw_options(unsigned row, unsigned difficulty, unsigned music) {
    static const uint8_t highlight[] = {29,141,30,31,32};
    layer(0, highlight[row]);
    clear_map(1);
    patch(1, 142 + arranged, patch(1, 23 + music, patch(1, 19 + difficulty, 0)));
    REG(0) = 0x700;
}
// Track shade indices even when a custom palette repeats a color.
static struct { unsigned dark, odd, flash, dim; } tint __attribute__((section(".ewram")));

static void backdrop(unsigned dark) {
    tint.dark = dark;
    *(volatile uint16_t *)0x05000000 = picker.color[dark ? 4 : 1];
}

#include "street.h"
#include "aim.h"
#include "ice.h"

// BG3 overlays the street during the continue prompt. Preserve both
// tile caches and the HUD until the player decides whether to restart.
static void recovery_layer(unsigned id) {
    volatile uint16_t *map = (volatile uint16_t *)0x0600e000;
    for (unsigned i = 0; i < 640; ++i) map[i] = 320;
    patch(3,id,id >= 103 ? 0 : 320);
    REG(0x0e) = (28<<8) | (id >= 103 ? 0 : 2<<2);
    REG(0x1c) = REG(0x1e) = 0;
    REG(0x48) = id >= 95 && id < 103 ? 0x1e : 8;
    REG(0) = 0x3f40;
}

// The yard foreground spans screen blocks 28 and 29. Use block 27
// for the silhouette until both planes are visible.
static void yard_wipe(unsigned id) {
    volatile uint16_t *map = (volatile uint16_t *)0x0600d800;
    for (int k = 0; k < 640; ++k) map[k] = 320;
    patch_map(3,id,320,27);
    REG(14) = (27<<8) | 8;
    REG(0x1c) = REG(0x1e) = 0;
    REG(0x48) = 0x1e;
    REG(0) = 0x3f40;
}

// 2A:60AA restores lives and clears score. 20:494A selects the
// existing scene, with the three exceptions at 2A:60CC.
static void resume_player(StreetState *st) {
    unsigned section = st->section;
    if (section == 10 || section == 11) section = 9;
    if (section == 13) section = 12;
    st->section = section;
    st->blades = st->slide = 0;
    st->lives = st->difficulty == 0 ? 5 : st->difficulty == 3 ? 1 : 3;
    st->health = 20;
    st->score = st->target = st->broken = st->collected = 0;
    st->phase = st->run = st->ticks = st->protection = st->leaving_intro = 0;
    st->queued_stride = st->hit_clock = 0;
    st->attack_live = st->recovering = st->bar_timer = st->queued_effect = 0;
    st->duration = st->chain = st->rise = st->travel = st->drop = 0;
    st->shot_age = st->impact = st->freeze = st->flash = st->layer = 0;
    st->exit_open = st->go = st->half_step = 0;
    // Continue (2A:60AA) preserves 0216. Only a new loadout goes
    // through 2A:6317 and the priority scan at 20:4A00.
}

static void resume_scene(StreetState *st, unsigned section) {
    street_hud(st);
    section_start(st,section);
    if (section == 7) {
        factory_enter(st);
    } else if (section == 2) plant_scroll(0,-1,239,-1,0);
    else if (section == 1) tunnel_light();
    health_bar(st->health);
    hud_lives(st->lives);
    hud_number(0,196,16,8,244);
    if (!st->hide_ammo && st->item < 2) hud_number(st->ammo[st->item],125,14,2,236);
}

void play(void) {
    // Keep the first ROM access conservative. One sequential WS0 wait
    // lets the simultaneous hero and patrol uploads finish before line 0.
    REG(0x204) |= 0x10;
    // DMA3 copies the sprite renderer before any OAM update. The
    // converter appends its asset directory just after the load image.
    extern const uint32_t draw_source[];
    copy(draw_source,0x03000000,((uintptr_t)assets-(uintptr_t)draw_source)/4);
    palette_start();
    arranged = (MUSIC_SAVE[0] == 0xa1 && MUSIC_SAVE[1] == 0x5e) ^ !(REG(0x130) & R);
    palette_copy();
    tint.odd = tint.flash = tint.dim = 0;
    StreetState street;
    uint16_t stage_suffix[28];
    const uint8_t *sweep = (const uint8_t *)(assets + 8 + 144);
    for (unsigned bg = 0; bg < 4; bg++)
        REG(8 + 2 * bg) = (maps[bg] << 8) | (chars[bg] << 2) | bg | (bg == 2 ? 0x4000 : 0);
    layer(0, 0);
    layer(2, 2);
    // 20:40A6 and 24:7E91 expand the two cards in vertical columns.
    // Keep the side strips outside the window throughout both transfers.
    layer(1, 1);
    static const uint8_t license_edge[] = {8,34,60,85,111,137,163,190};
    static const uint8_t title_edge[] = {9,38,64,90,117,143,169};
    vblank();
    backdrop(0);
    REG(0x40) = ((20+license_edge[0])<<8) | 220;
    REG(0x44) = 160;
    REG(0x48) = 0;
    REG(0x4a) = 1;
    REG(0) = 0x2100;
    enum { COLD_BOOT, FIRST_LETTER, INTRO_DONE } intro = COLD_BOOT;
    static const uint8_t intervals[40] = {
        26,26,25,26,25,26,25,26,26,26,25,26,25,26,25,26,26,25,26,27,
        35,26,25,26,25,26,26,25,26,26,25,26,25,26,26,25,26,26,25,63
    };
    unsigned pending = 0, delayed_item = 0, landing_key = 0, paused = 0, pause_delay = 0;
    unsigned hook_first_period = 0;
    unsigned running_landing = 0;
    unsigned previous = 0, selection = 0, step = 0, ticks = 0;
    unsigned difficulty = 1, music = 0, row = 0, slots = 0;
    unsigned pose_period = 12, robin = 0, position = 0, pose = 0, delay = 0, settled = 1;
    // Timer 3 drives the light in ten-pixel steps. The first update falls
    // between ticks on the cold-boot route, then takes about ten frames.
    static const uint8_t travel[] = {10,10,10,11,10,11,10,10,10,10,9,9,10,10,9,10};
    // The code cue changes timer 3's phase before hero selection.
    static const uint8_t direct_travel[] = {9,10,10,11,9,9,10,10,9,9,9,9,10,9,9};
    static const uint8_t direct_idle[][5] = {{12,13,12,12,9},{9,11,9,9,10}};
    unsigned load_column = 0, held_exit = 0, next_stage = 0, credits = 0, focus = 0, decision = 0;
    unsigned history = 0, unlocked = 0, bonus_lives = 0;
    unsigned ending_frame = 0, campaign_end = 0, resume_card = 0;
    unsigned return_menu = 0, return_ticks = 0, return_delay = 0;
    enum { ENDING, END_WIPE, LICENSE, TITLE, SWEEP, MENU, OPTIONS, HERO, EQUIP, FLASH, CARD, STREET,
           GAME_OVER, CONTINUE_PROMPT, RESTART, END_CARD, TITLE_REVEAL, SHAFT, CLIMB, VAULT, LIFT, BRIDGE, BOSS_CARD, STAGE_END, NEXT_CARD, YARD, LAST_YARD, AIM_REVEAL, REVEAL } state = LICENSE;
    for (unsigned i = 0; i < sizeof snd; ++i) ((volatile uint8_t *)&snd)[i] = 0;
    timer_start();
    for (;;) {
        audio_render();
        vblank();
        audio_swap();
        // Missed timer IRQs per 256 overflows during BIOS DMA. On the
        // street 34B1..34CC occupies ~31552 of every 1.98M clocks.
        timer_update(paused || pause_delay,state==HERO ? 19 : state==EQUIP ? 21 :
                     state==STREET && !paused && !pause_delay ? 4 : 0);
        unsigned before = picker.index;
        unsigned keys = palette_keys(~REG(0x130) & 1023, PICK_NORMAL);
        if (before != picker.index) {
            backdrop(tint.dark);
            unsigned flash = tint.flash;
            street_colors(tint.dim);
            if (flash) aim_flash(1);
            interior_fill(tint.odd, 0);
        }
        unsigned sampled = previous;
        unsigned pressed = keys & ~previous;
        if (state == STREET) pressed |= landing_key;
        landing_key = 0;
        previous = keys;
        // Hold the closed wipe for four refreshes. Refill both FIFOs
        // between batches instead of missing three swaps during the load.
        if (load_column) {
            load_column = second_load(&street,load_column);
            continue;
        }
        ticks++;
        // 28:7E14 calls 20:45C4 before dispatching any of the four menus.
        // Store the low nibbles of the BIOS key IDs, newest first in ROM.
        if (state >= MENU && state <= EQUIP && (state != OPTIONS || ticks >= 13)) {
            if (snd.effect == 17) continue;
            if (pressed) {
                unsigned key = pressed == UP ? 3 : pressed == DOWN ? 4 :
                    pressed == LEFT ? 5 : pressed == RIGHT ? 6 :
                    pressed == R ? 12 : pressed == B ? 14 :
                    pressed == L || (state == MENU && selection == 2 && pressed == A) ? 13 : 11;
                history = (history << 4) | key;
                int lives = (history & 0xfffff) == 0xd54c6;
                int items = (history & 0xffff) == 0xe355;
                if (lives || items || (history & 0xffffff) == 0xcecece) {
                    history = 0;
                    effect(17);
                    snd.gap = 10*BLOCK;
                    if (lives) {
                        if (state >= HERO && next_stage) street.lives = 30;
                        else bonus_lives = 1;
                    } else if (items) {
                        unlocked = 1;
                        street.items = ALL_ITEMS;
                        street.item = 0;
                        street.hide_ammo = 1;
                    } else {
                        return_menu = state;
                        return_ticks = ticks;
                        return_delay = delay;
                        music_start(5,0);
                        snd.delay = snd.gap-1 + ((snd.length<<16)+snd.rate-1)/snd.rate;
                        state = ENDING;
                        ticks = 0;
                        continue;
                    }
                    // The last direction still reaches the current handler.
                }
            }
        }
        // 2A:61CC requests sound 0E before the bat wipe. The DAC
        // starts ten refreshes later. The boss door closes first.
        if ((ticks == 1 && (state == RESTART || state == SHAFT || state == CLIMB ||
             state == VAULT || state == LIFT || state == BRIDGE || state == STAGE_END ||
             state == YARD || state == LAST_YARD)) || (state == BOSS_CARD && ticks == 62)) {
            effect(14);
            if (snd.effect == 14) {
                snd.gap = 10*BLOCK;
            }
        }
        if (state == LICENSE) {
            if (ticks < sizeof license_edge) {
                REG(0x40) = ((20+license_edge[ticks])<<8) | 220;
                continue;
            }
            if (ticks == sizeof license_edge) REG(0) = 0x100;
            if (ticks < 192-sizeof title_edge) continue;
            if (ticks < 192) {
                REG(0x40) = (20<<8) | (20+title_edge[ticks-(192-sizeof title_edge)]);
                REG(0x48) = 2;
                REG(0) = 0x2300;
                continue;
            }
            layer(0, 1);
            REG(0) = 0x100;
            // BG3 shares title character space and is needed on selection.
            layer(3, 33);
            state = TITLE;
            ticks = 0;
        } else if (state == OPTIONS) {
            // 28:729E -> 748C draws the labels before the first poll.
            // Keep the selected menu visible during the transfer.
            if (ticks < 13) continue;
            if (ticks == 13) {
                layer(2, 18);
                draw_options(row, difficulty, music);
            }
            if (!pressed) continue;
            if ((pressed & UP) && row) row--;
            if ((pressed & DOWN) && row < 4) row++;
            if (pressed & (LEFT | RIGHT)) {
                if (row == 0) difficulty = (difficulty + ((pressed & LEFT) ? 3 : 1)) & 3;
                if (row == 1) {
                    arranged ^= 1;
                    MUSIC_SAVE[1] = arranged ? 0x5e : 0x5f;
                    MUSIC_SAVE[0] = arranged ? 0xa1 : 0xa0;
                    music_start(snd.song,0);
                }
                if (row == 2) music = (pressed & LEFT) ? (music ? music-1 : 5) : (music == 5 ? 0 : music+1);
            }
            if ((pressed & A) && row == 3) music_start(music+1,0);
            if ((pressed & A) && (row == 0 || row == 4)) {
                state = MENU;
                if (snd.song != 1) music_start(1,0);
                selection = 1;
                step = 4;
                layer(2, 2);
            } else {
                draw_options(row, difficulty, music);
                continue;
            }
        } else if (state == HERO) {
            if ((pressed & RIGHT && !robin) || (pressed & LEFT && robin)) {
                robin ^= 1;
                pose_period = 9;
                ticks = 0;
                delay = unlocked && !next_stage ? 4 : 3;
                settled = 0;
            }
            unsigned target = robin ? 16 : 0;
            if ((pressed & A) && position == target && settled) {
                // The same DAC stream runs faster without the equipment redraw.
                effect_at(14, next_stage ? 5813 : unlocked ? 5905 : 5572);
                if (next_stage == 3) {
                    state = AIM_REVEAL;
                    ticks = 0;
                    continue;
                }
                if (unlocked) {
                    REG(0x18) = 0;
                    music_start(0,0);
                    goto start_stage;
                }
                state = EQUIP;
                held_exit = 0;
                slots = row = 0;
                REG(0x18) = 0;
                layer(2, 47);
                draw_equipment(row, slots);
                continue;
            }
            if (ticks < delay) continue;
            ticks = 0;
            if (position != target) {
                position = robin ? position+1 : position-1;
                REG(0x18) = 80-position*10;
                pose = 0;
                delay = travel[robin ? position-1 : 15-position];
                if (position != target) {
                    if (unlocked && !next_stage)
                        delay = direct_travel[robin ? position-1 : 15-position];
                    layer(1, 36);
                    continue;
                }
            }
            else settled = 1;
            if (pose < 6) {
                pose++;
                layer(1, pose == 6 ? 36 : 36 + pose + 5*robin);
            }
            delay = 0;
            if (pose < 6 && unlocked && !next_stage) delay = direct_idle[robin][pose-1];
            else if (pose < 6 && next_stage == 4 && pose_period == 10) {
                // 28:78E7 checks the three-tick timer from 7E94.
                // Level 4 opening poses start at 5103, 5113, 5122,
                // 5133 and 5144. The resting image returns at 5153.
                static const uint8_t level4_idle[] = {10,9,11,11,9};
                delay = level4_idle[pose-1];
            } else if (pose < 6)
                delay = next_stage >= 2 && pose == 2 && pose_period == 10 ? 9 : pose_period;
            continue;
        } else if (state == EQUIP) {
            if (!pressed) continue;
            if (pressed & UP) row = row ? row-1 : 5;
            if (pressed & DOWN) row = row == 5 ? 0 : row+1;
            if (pressed & A) {
                if (row == 5) {
                    effect_at(14, next_stage ? 5869 : 5593);
                    music_start(0,0);
                    state = FLASH;
                    ticks = 0;
                } else {
                    unsigned next = toggle_item(slots, row+1);
                    if (next != slots) {
                        effect_at(14,5567);
                    }
                    slots = next;
                }
            }
            draw_equipment(row, slots);
            continue;
        } else if (state == FLASH) {
            // With both slots selected the first complete Batman card
            // replaces the equipment layer one refresh later.
            if (ticks == 57 && !next_stage && !robin && (slots >> 4) && (slots & 15)) continue;
            if (ticks >= 57) {
                unsigned pair = slots;
                if (!pair) pair = 0x12;
                // 28:7C3B fills the other slot whether the remaining
                // item was selected first (low nibble) or kept after
                // removing its partner (high nibble).
                if (!(pair >> 4)) pair <<= 4;
                if (!(pair & 15)) pair |= pair == 0x10 ? 2 : 1;
                unsigned items = (1u << (pair & 15)) | (1u << (pair >> 4));
                street.items = items;
                street.item = items & 2 ? 0 : items & 16 ? 1 : items & 4 ? 2 : items & 8 ? 3 : 4;
            start_stage:
                // 28:7BDE rebuilds the two slots if the code was entered
                // inside equipment selection. The skip flag survives.
                street.hide_ammo = unlocked;
                if (next_stage) {
                    // Resume after the equipment flash even when 2A:630B
                    // skipped the screen and the hero pose timer is live.
                    ticks = 57;
                    state = REVEAL;
                    street.hero = robin;
                    street.ammo[0] = street.ammo[1] = 10;
                    continue;
                }
                street.difficulty = difficulty;
                // 24:7E03 packs credits and difficulty into BF.
                credits = difficulty == 0 ? 5 : difficulty == 1 ? 3 : 1;
                street.hero = robin;
                // Keep the street reveal on the same actor clock.
                ticks = !unlocked && ticks == 58;
                state = CARD;
                REG(8) = (26<<8) | (2<<2);
                // Keep the card above both tile caches while the street loads.
                clear_map(0);
                patch(0, 64, 128);
                // Both BIOS lines are already complete for Robin and
                // for the delayed two-item card.
                if (robin || ticks) {
                    REG(0) = 0x100;
                    continue;
                }
                // The BIOS has drawn LEVE on the direct path and
                // LEVEL 1 plus the first S after equipment selection.
                volatile uint16_t *map = (volatile uint16_t *)0x0600d000;
                unsigned start = unlocked ? 6*32+14 : 10*32+8;
                unsigned width = unlocked ? 8 : 14;
                volatile uint32_t *tiles = (volatile uint32_t *)0x06008000;
                for (unsigned row = 0; row < 2; row++) {
                    unsigned first = start+row*32;
                    unsigned src = map[first];
                    for (unsigned i = 0; i < width; i++) {
                        if (!unlocked) stage_suffix[14*row+i] = map[first+i];
                        map[first+i] = map[4];
                    }
                    // Both partial lines end halfway through a tile.
                    for (unsigned y = 0; y < 8; y++)
                        tiles[(126+row)*8+y] = (tiles[src*8+y] & 0xffff) |
                                             (tiles[map[4]*8+y] & 0xffff0000);
                    map[first] = 126+row;
                    if (unlocked)
                        for (unsigned i = 6; i <= 22; i++) map[(10+row)*32+i] = map[4];
                }
                REG(0) = 0x100;
            } else {
                // 28:7DE4 advances the Start flash by four per redraw.
                // Bit 6 flips after 16 redraws. The opening equipment
                // screen reaches each edge one refresh before later wipes.
                unsigned phase = ticks + !next_stage;
                if (phase == 30u - (robin && !next_stage)) layer(0, 53);
                else if (phase == 15 || phase == 44) clear_map(0);
            }
            continue;
        } else if (state == CARD) {
            if (ticks == 1) {
                if (robin) continue;
                if (unlocked) {
                    patch(0,64,128);
                    continue;
                }
                volatile uint16_t *map = (volatile uint16_t *)0x0600d000;
                for (unsigned i = 0; i < 28; i++)
                    map[(10+i/14)*32 + 8+i%14] = stage_suffix[i];
                continue;
            }
            // Load hidden columns while the stage card is displayed.
            if (ticks <= 53) {
                unsigned col = (ticks-2)>>1;
                column((ticks-1) & 1,col,col,29);
            }
            unsigned reveal = unlocked ? 167+robin : 154;
            if (ticks == reveal-4-robin) {
                music_start(2,0);
                // BIOS clears the 200x160 panel before loading actors.
                volatile uint16_t *map = (volatile uint16_t *)0x0600d000;
                for (int y = 6; y < 12; y++)
                    for (int x = 6; x <= 22; x++) map[32*y+x] = map[4];
            }
            // Like the music cue, Robin's first movement sample is one
            // refresh earlier. Keep the same LCD reveal for both heroes.
            if (ticks == reveal-1-robin) pending = keys & (LEFT | RIGHT);
            if (ticks == reveal) {
                state = STREET;
                // 26:60F4 reads 0112 three counts before 28:6123.
                street_start(&street,pending,0);
                if (bonus_lives) {
                    street.lives = 30;
                    hud_lives(street.lives);
                    bonus_lives = 0;
                }
                pending = 0;
                // The reveal already consumed part of the first LCD interval.
                // Keep its measured duration separate from the IRQ phase.
                ticks = street.variant == 1 ? 23 : 90;
            }
            continue;
        } else if (state == GAME_OVER) {
            if (ticks == 1) recovery_layer(79);
            if (ticks < 179) continue;
            music_start(0,0);
            ticks = focus = decision = 0;
            if (credits) {
                recovery_layer(80+3*(credits-1));
                // On timer expiry the first LCD transfer falls inside
                // 2A:6094, before service 81 finishes the choice labels.
                if (street.section == 13 && street.exit_open == 1 && !street.countdown)
                    patch(3,138,624);
                // BIOS service 81 initially selects YES without inversion.
                focus = 1;
                delay = 30;
                state = CONTINUE_PROMPT;
            } else {
                recovery_layer(103);
                music_start(6,0);
                state = END_CARD;
            }
            continue;
        } else if (state == CONTINUE_PROMPT) {
            // BIOS service 81 plays one key sound per accepted edge.
            if (!decision && (pressed & (A|LEFT|RIGHT))) bios_key_sound(1);
            if (ticks == 1 && street.section == 13 && street.exit_open == 1 && !street.countdown)
                recovery_layer(80+3*(credits-1));
            if (!decision && (pressed & (LEFT|RIGHT))) {
                focus = pressed & LEFT ? 1 : 2;
                // The input service takes about four refreshes. Finish the
                // current blink phase before inverting the new choice.
                delay += 4;
            }
            if (ticks >= delay && (ticks-delay)%30 == 0) {
                unsigned invert = ((ticks-delay)/30)&1 ? 0 : focus;
                recovery_layer(80+3*(credits-1)+invert);
            }
            if (!decision && (pressed & A)) decision = ticks+7;
            if (ticks != decision) continue;
            ticks = 0;
            if (focus == 2) {
                recovery_layer(103);
                music_start(6,0);
                state = END_CARD;
            } else {
                --credits;
                state = RESTART;
                REG(0x48) = 6;
            }
            continue;
        } else if (state == RESTART) {
            if (ticks == 1) {
                hud_lives(difficulty == 0 ? 5 : difficulty == 3 ? 1 : 3);
                REG(0x48) = 0x17;
                REG(0) = 0x3740;
            }
            if (!street.section && (ticks == 61 || ticks == 120)) {
                street.layer = 0;
                if (ticks == 61 && !street.section) balcony_wall(&street,1);
                if (ticks == 120) {
                    street.action = 53;
                    street.y = floor_anchor(&street,53);
                }
                street_frame(&street);
            }
            static const uint8_t changes[] = {61,73,80,87,94,100,106,123,130,137,144,151};
            for (unsigned i = 0; i < sizeof changes; ++i)
                if (ticks == changes[i]) recovery_layer(95+(i < 7 ? i : 12-i));
            if (street.section) {
                unsigned area = street.section;
                // The flags at 20:4959 are read before C8 is remapped.
                // C0 bit 5 routes these scenes through the card at 2A:6332.
                unsigned card = area == 3 || area == 5 || area >= 8;
                unsigned start = !card && area != 2 ? 120 :
                                 area >= 9 && area <= 11 ? 104 : area == 3 ? 108 : 107;
                if (ticks == start) {
                    // A direct Continue can expose the backdrop before any
                    // ordinary stage transition has initialized color zero.
                    backdrop(0);
                    REG(0x48) = 8;
                    unsigned lost_area = area;
                    resume_player(&street);
                    if (card) {
                        area = street.section;
                        pending = delayed_item = held_exit = 0;
                        if (area == 8) {
                            clear_map(0);
                            patch(0,116,128);
                            REG(0) = 0x100;
                            state = BOSS_CARD;
                            ticks = 170;
                        } else {
                            clear_map(0);
                            patch(0,area == 3 ? 109 : area == 5 ? 112 : area == 9 ? 118 : 123,128);
                            REG(0) = 0x100;
                            next_stage = area == 3 ? 1 : area == 5 ? 2 : area == 9 ? 3 : 4;
                            state = NEXT_CARD;
                            resume_card = lost_area >= 10 ? 2 : 1;
                            ticks = area == 12 ? 0 : 1;
                        }
                        continue;
                    }
                    resume_scene(&street,area);
                    if (area == 7) load_column = second_load(&street,0);
                }
                if (area == 2 && ticks >= 107 && ticks < 115) {
                    const uint32_t *data = plant_data();
                    unsigned first = (ticks-107)*1024;
                    if (first < data[16])
                        copy(data+2517+first,0x06000000+first*4,
                            data[16]-first > 1024 ? 1024 : data[16]-first);
                }
                unsigned layers = area == 1 || area == 6 || area == 7 ? 0x17 : 0x15;
                if (ticks >= 123) REG(0x48) = (layers & ~1u) | 8;
                // First active views differ by scene (2A:63C6).
                unsigned reveal = area == 2 ? 163 : area == 4 ? 153 :
                                  area == 6 ? 154 : area == 7 ? 155 : 162;
                if (ticks < reveal) continue;
                if (area == 1) {
                    tunnel_enter(&street);
                    // Continue preserves the initial pose until the first input.
                    street.action = 53;
                    for (int i = 0; i < 3; ++i) street.patrol[i].timer = 1;
                }
                else if (area == 2) plant_enter(&street);
                else street_frame(&street);
                REG(0x48) = layers;
                REG(0) = 0x3740;
                backdrop(0);
                state = STREET;
                music_start((area&1) ? 3 : 2,0);
                pending = delayed_item = held_exit = 0;
                ticks = area == 1 ? 150 : 0;
                continue;
            }
            if (ticks == 157) {
                REG(0x48) = 0;
                if (!street.section && !street.camera && street.view_y == 239) balcony_wall(&street,0);
                // Every in-game shade comes from the chosen palette.
                backdrop(0);
            }
            // A scrolled loss leaves both tile caches at the old location.
            if (ticks >= 158 && (street.camera || street.view_y != 239)) {
                unsigned first = (ticks-158)*8;
                if (first < 52) {
                    for (unsigned i = first; i < first+8 && i < 52; ++i)
                        column(i&1,i>>1,i>>1,29);
                    continue;
                }
            }
            if (ticks >= 158) {
                street_start(&street,0,1);
                if (!street.hide_ammo && street.item < 2) hud_number(street.ammo[street.item],125,14,2,236);
                music_start(2,0);
                state = STREET;
                pending = delayed_item = 0;
                ticks = 130;
            }
            continue;
        } else if (state == END_CARD || state == TITLE_REVEAL) {
            if (state == END_CARD && ((pressed & A) || ticks >= 1920)) {
                music_start(0,0);
                REG(10) = (27<<8) | (1<<2);
                REG(0x14) = REG(0x16) = 0;
                layer(1,1);
                state = TITLE_REVEAL;
                ticks = 0;
            } else if (state == END_CARD) {
                if ((ticks+1) % 30 == 0) recovery_layer(103+(((ticks+1)/30)&1));
                continue;
            }
            static const uint8_t widths[] = {28,54,80,107,133,159,187};
            if (ticks < sizeof widths) {
                REG(0x40) = (20<<8) | (20+widths[ticks]);
                REG(0x42) = (20<<8) | 220;
                REG(0x46) = 160;
                REG(0x48) = 0x0802;
                REG(0) = 0x6b00;
            } else if (ticks == sizeof widths) {
                REG(0x40) = (20<<8) | 220;
                // The signal replaces the HUD tiles, including its bezel.
                // Use the title's own side strips during that upload.
                REG(0x4a) = 2;
                layer(2,2);
            } else {
                for (unsigned bg = 0; bg < 4; ++bg) {
                    REG(8+2*bg) = (maps[bg]<<8) | (chars[bg]<<2) | bg | (bg == 2 ? 0x4000 : 0);
                    REG(0x10+4*bg) = REG(0x12+4*bg) = 0;
                }
                selection = robin = position = pose = 0;
                settled = step = 1;
                pose_period = 12;
                layer(0,1);
                REG(0) = 0x100;
                REG(0x4a) = 1;
                layer(3,33);
                state = TITLE;
                ticks = 0;
                music_start(0,0);
                continue;
            }
            continue;
        } else if (state == BOSS_CARD) {
            // 24:74D1 closes the exit. 2A:62BA advances to section 8
            // without returning to equipment selection.
            static const uint16_t frames[] = {122,133,140,147,154,161,167,329,335,342,348,355,361};
            for (unsigned i = 0; i < sizeof frames/sizeof *frames; ++i) {
                if (ticks != frames[i]) continue;
                recovery_layer(95+(i < 7 ? i : 13-i));
                REG(0x48) = i < 7 ? 0x1e : 0x1c;
            }
            if (ticks == 168) {
                clear_map(0);
                patch(0,116,128);
                REG(0) = 0x100;
            }
            if (ticks == 326) {
                section_start(&street,8);
            }
            if (ticks == 329) {
                street_hud(&street);
                health_bar(street.health);
                hud_lives(street.lives);
                hud_number(street.score,196,16,8,244);
                if (!street.hide_ammo && street.item < 2) hud_number(street.ammo[street.item],125,14,2,236);
            }
            if (ticks == 367) REG(0x48) = 0;
            if (ticks == 368) {
                REG(0x48) = 0x15;
                REG(0) = 0x3740;
            }
            if (ticks == 370) {
                street.patrol[16].frame = 1;
                street_frame(&street);
                REG(0) = 0x3740;
                music_start(2,0);
                pending = delayed_item = 0;
                state = STREET;
                ticks = 0;
            }
            continue;
        } else if (state == NEXT_CARD) {
            if (next_stage >= 2 && ticks == 145) layer(3,33);
            if (ticks == (next_stage == 4 ? 147 : next_stage >= 2 && next_stage != 3 ? 149 : 150)) {
                // 20:44F9 and 4504 select the menu score. The first
                // reticle room keeps it through 2A:63E6.
                music_start(1,0);
                if (next_stage != 3) resume_card = 0;
                state = EQUIP;
                slots = row = 0;
                for (unsigned bg = 0; bg < 4; ++bg) {
                    REG(8+2*bg) = (maps[bg]<<8) | (chars[bg]<<2) | bg | (bg == 2 ? 0x4000 : 0);
                    REG(0x10+4*bg) = REG(0x12+4*bg) = 0;
                }
                if (next_stage >= 2 && next_stage != 13) {
                    state = HERO;
                    ticks = position = pose = robin = 0;
                    settled = 1;
                    pose_period = 10;
                    delay = 10;
                    layer(2,34);
                    layer(1,36);
                    layer(0,35);
                    REG(0x18) = 80;
                    REG(0) = 0xf00;
                } else if (unlocked) {
                    // 2A:630B enters the second half of the wipe directly.
                    music_start(0,0);
                    goto start_stage;
                } else {
                    layer(2,47);
                    draw_equipment(row,slots);
                }
            }
            continue;
        } else if (state == LAST_YARD || state == YARD) {
            static const uint8_t frames[] = {60,71,78,85,91,97,103,113,119,125,132,139,145,151};
            for (unsigned i = 0; i < sizeof frames; ++i) {
                if (ticks != frames[i]) continue;
                if (state == LAST_YARD && !i) aim_draw(&street);
                if (state == YARD && i < 6) recovery_layer(95+i);
                else yard_wipe(95+(i <= 6 ? i : 13-i));
                REG(0x48) = 0x1e;
            }
            if (ticks == 104) {
                // Skip the cartridge's 2A:630E menu. Match confirming
                // the default pair without changing the unlock flag.
                if (state == LAST_YARD && !unlocked) {
                    street.items = (1u << 1) | (1u << 2);
                    street.item = 0;
                    street.ammo[0] = street.ammo[1] = 10;
                }
                aim_start(&street,robin,state == LAST_YARD ? 2 : 1);
                aim_draw(&street);
            }
            if (ticks == 152) {
                REG(0x48) = 0x17;
                REG(0) = 0x3740;
                music_start(state == LAST_YARD ? 3 : 2,0);
                state = STREET;
                ticks = pending = 0;
            }
            continue;
        } else if (state == AIM_REVEAL) {
            static const uint8_t close[] = {24,36,48,60,67,74,80};
            if (!resume_card && ticks == 22) {
                // 2A:6759 initializes before the masked reveal at 6225.
                // Stage OBJ while the hero screen still hides sprites.
                int section = street.section;
                aim_setup(&street,robin,0);
                aim_draw(&street);
                REG(0x14) = 0;
                street.section = section;
            }
            if (!resume_card && ticks == 23) {
                // Tiles 342..417 lie between the hero screen's BG0
                // and BG1 tiles. Only these rows show in the first mask.
                aim_rows(9,2);
            }
            if (!resume_card && ticks == 25) {
                // WINOUT still shows BG0. Install the HUD bezel before
                // the gate overwrites the hero selection tiles.
                int section = street.section;
                street.section = 9;
                aim_hud(&street);
                street.section = section;
                REG(10) = (30<<8) | 0x4002;
                REG(12) = (27<<8) | 7;
            }
            if (!resume_card && ticks >= 26 && ticks <= 31)
                aim_rows(3*(ticks-26)+(ticks >= 29 ? 2 : 0),3);
            for (unsigned i = 0; i < sizeof close; ++i)
                if (ticks == close[i]+(resume_card && (i == 3 || i == 4))) {
                    recovery_layer(101-i);
                    REG(0x48) = resume_card ? 8 : i == 6 ? 0 : 0x1e;
                }
            if (ticks == close[0] && !resume_card) {
                // Sky 2A:7F69 ends at row 112. Transparent floor
                // pixels below it expose the dark clear color until
                // the final mask gives way to the light page.
                backdrop(1);
                aim_scene(0);
            }
            if (!resume_card && ticks == 80)
                backdrop(0);
            if (ticks == 81) {
                // The card resets C8 but keeps D5. Hero confirmation
                // advances D5 from 2 to 3, selecting the first yard.
                if (resume_card) aim_start(&street,robin,resume_card);
                else street.section = 9;
            }
            if (!resume_card && ticks == 84) {
                REG(0x48) = 0x17;
                REG(0) = 0x3740;
            }
            if (ticks == (resume_card ? 85 : 86)) {
                resume_card = 0;
                aim_draw(&street);
                REG(0x48) = 0x17;
                REG(0) = 0x3740;
                state = STREET;
                ticks = pending = 0;
            }
            continue;
        } else if (state == REVEAL) {
            // 20:4504 returns directly to the second half of 2A:6280.
            static const uint8_t open[] = {71,77,84,91,98,105};
            for (unsigned i = 0; i < sizeof open; ++i) {
                if (ticks != open[i]) continue;
                recovery_layer(101-i);
                REG(0x48) = next_stage == 2 ? 0x1e : 0x1c;
            }
            if (next_stage == 13) {
                if (ticks == 71) {
                    REG(0x48) = 8;
                    street.section = 13;
                    street.view_y = 223;
                    street.camera = street.lob_frame = street.spark = street.facing_left = 0;
                    street.x = 70;
                    street.floor_y = 373;
                    street.y = floor_anchor(&street,53);
                    street.action = 53;
                    street.phase = street.run = street.ice_clock = 0;
                    // 0288 and D1 at the start of the final fight.
                    street.ray_count = street.ray_hits = street.shards = 0;
                    street.panel_tick = 237;
                    street.panel_phase = 0;
                    // 24:6745 indexes 912C with the difficulty, as at 66F4.
                    const uint8_t *boss = (const uint8_t *)(boss_objects()+63);
                    street.ice_guard[0] = (Patrol){170,343,-1,0,1,0,0,0,boss[122+street.difficulty]};
                    street.blast_age = street.shot_age = street.freeze = street.leaving_intro = 0;
                    street.exit_open = 0;
                    street.chain = street.falling = street.duration = street.impact = 0;
                    street.protection = street.bar_timer = 0;
                    street_hud(&street);
                    ice_scroll(1,0,223,-1,-1);
                    ice_draw(&street);
                }
                if (ticks == 73) {
                    health_bar(street.health);
                    hud_lives(street.lives);
                    hud_number(street.score,196,16,8,244);
                    REG(0x48) = 0x1c;
                }
                if (ticks == 111) REG(0x48) = 0;
                if (ticks == 113) {
                    REG(0x48) = 0x15;
                    REG(0) = 0x3740;
                    state = STREET;
                    ticks = pending = 0;
                    music_start(3,0);
                }
                continue;
            }
            if (next_stage == 4) {
                if (ticks == 71) {
                    REG(0x48) = 8;
                    ice_start(&street,0);
                }
                if (ticks == 73) {
                    health_bar(street.health);
                    hud_lives(street.lives);
                    hud_number(street.score,196,16,8,244);
                    REG(0x48) = 0x1c;
                }
                if (ticks == 111) REG(0x48) = 0;
                if (ticks == 113) {
                    ice_draw(&street);
                    REG(0x48) = 0x15;
                    REG(0) = 0x3740;
                    state = STREET;
                    ticks = pending = 0;
                    music_start(2,0);
                }
                continue;
            }
            if (ticks == 71) {
                street_hud(&street);
                section_start(&street,next_stage == 2 ? 5 : 3);
                factory_enter(&street);
                if (next_stage == 2) {
                    // Both tile caches are still replacing the equipment
                    // screen. Keep the opaque part of the wipe on BG3.
                    REG(0x48) = 8;
                    load_column = second_load(&street,0);
                }
                else plant_scroll(0,-1,239,-1,1);
            }
            if (ticks == 72) {
                if (next_stage == 2) REG(0x48) = 0x1e;
                health_bar(street.health);
                hud_lives(street.lives);
                hud_number(street.score,196,16,8,244);
            }
            if (ticks == 111) REG(0x48) = 0;
            if (ticks == 112) {
                // BIOS has drawn the hero icon and the tens digit only.
                REG(0x40) = (20<<8) | 50;
                REG(0x42) = (50<<8) | 220;
                REG(0x46) = 160;
                REG(0x48) = 0x1415;
                REG(0) = 0x7740;
            }
            if (ticks == 113) {
                sample_timer(&street);
                spawn_guard(&street);
                street.ticks = 1;
                REG(0x40) = (20<<8) | 220;
                REG(0x48) = next_stage == 2 ? 0x17 : 0x15;
                REG(0) = 0x3740;
                state = STREET;
                music_start(3,0);
                pending = delayed_item = ticks = 0;
            }
            continue;
        } else if (state == STAGE_END) {
            static const uint8_t close[] = {62,73,80,86,93,99};
            for (unsigned i = 0; i < sizeof close; ++i)
                if (ticks == close[i]+(street.section == 11)) {
                    if (street.section == 11) {
                        if (!i) aim_draw(&street);
                        yard_wipe(95+i);
                    }
                    else {
                        recovery_layer(95+i);
                        REG(0x48) = 0x1c;
                    }
                }
            if (ticks == (street.section == 12 ? 107 : street.section == 8 ? 102 : street.section == 11 ? 106 : 105)) {
                clear_map(0);
                patch(0,street.section == 12 ? 125 : street.section == 11 ? 123 : street.section == 8 ? 118 : street.section == 4 ? 112 : 109,128);
                REG(0) = 0x100;
                state = NEXT_CARD;
                next_stage = street.section == 12 ? 13 : street.section == 11 ? 4 : street.section == 8 ? 3 : street.section == 4 ? 2 : 1;
                ticks = 0;
            }
            continue;
        } else if (state == SHAFT || state == CLIMB || state == VAULT || state == LIFT || state == BRIDGE) {
            // 2A:6280 switches scenes under the smallest bat silhouette.
            static const uint8_t changes[] = {60,72,79,86,92,99,105,116,123,130,137,144,151,157};
            for (unsigned i = 0; i < sizeof changes; ++i) {
                if (ticks != changes[i]) continue;
                recovery_layer(95+(i < 7 ? i : 13-i));
                REG(0x48) = i < 7 ? 0x1e : 0x1c;
            }
            if (ticks == 106) {
                section_start(&street,state == BRIDGE ? 7 : state == LIFT ? 6 : state == VAULT ? 4 : state == SHAFT ? 1 : 2);
                if (state == BRIDGE) {
                    factory_enter(&street);
                    REG(0x48) = 8;
                    load_column = second_load(&street,0);
                }
                if (state == CLIMB) {
                    REG(0x48) = 0x1c;
                    plant_scroll(0,-1,239,-1,0);
                }
            }
            if (state == CLIMB && ticks >= 106 && ticks < 114) {
                const uint32_t *data = plant_data();
                unsigned first = (ticks-106)*1024;
                if (first < data[16])
                    copy(data+2517+first,0x06000000+first*4,
                         data[16]-first > 1024 ? 1024 : data[16]-first);
            }
            if (ticks == 111 && state == SHAFT) tunnel_light();
            if (ticks == 158) {
                if (state == CLIMB) patch(3,108,320);
                REG(0x48) = state == CLIMB ? 8 : 0;
                backdrop(0);
            }
            if (ticks == 159 && state == CLIMB) REG(0x48) = 0x15;
            if (ticks == (state == SHAFT ? 159 : 161)) {
                if (state == SHAFT) tunnel_enter(&street);
                else if (state == CLIMB) plant_enter(&street);
                else street_frame(&street);
                REG(0x48) = state == SHAFT || state == LIFT || state == BRIDGE ? 0x17 : 0x15;
                REG(0) = 0x3740;
                state = STREET;
                music_start((street.section & 1) ? 3 : 2,0);
                pending = delayed_item = 0;
                ticks = street.section == 1 ? 150 : 5;
            }
            continue;
        } else if (state == STREET) {
            // 20:418A retains C2 through the card and equipment menu.
            // Action 53 requires a new edge before entering a run.
            if (held_exit) {
                sampled &= ~held_exit;
                held_exit &= keys;
            }
            if ((pressed & START) && !pause_delay) {
                paused ^= 1;
                snd.hold = paused;
                pause_delay = 8;
                pending = delayed_item = street.queued_effect = 0;
            }
            if (pause_delay || paused) {
                if (pause_delay && !--pause_delay) {
                    // The masked BIOS key cue leaves 0112 frozen but
                    // 05:2398 -> 2115 reloads B4 at both pause edges.
                    // Preserve the suspended game's PCM/wave cursor.
                    snd.timer.b4 = 10;
                    snd.timer.elapsed = 0;
                    pause_street(paused);
                    if (street.section == 2 || street.section == 3)
                        interior_fill(street.camera,street.view_y < 0 ? 0 : street.view_y);
                    if (!paused && street.bar_timer) enemy_bar(street.bar_left,1,street.bar_width);
                }
                --ticks;
                continue;
            }
            // 21:6057 and 6E56 dispatch the cycle edge before use,
            // jump and strike. Keep distinct presses on separate frames.
            if ((street.section < 9 || street.section == 13) && (pressed & L))
                pressed &= ~(A|B|R);
            // 21:60AE/60FD need a new horizontal press from pose 23.
            // Simultaneous Down and a direction enter a stationary crouch.
            if (street.action == 23 && (keys & DOWN) && (pressed & (LEFT|RIGHT)))
                pending |= CROUCH_TURN | (pressed & (LEFT|RIGHT));
            if (street.section == 13) {
                pending |= pressed & (A|B|L|R);
                street.ice_clock += 100;
                // 178 full countdown intervals span 6452 refreshes.
                unsigned period = street.exit_open == 1 ? 302 : 295;
                // 24:683F takes 19 ticks through the first four stages.
                // Leftward contact spans 51-52 refreshes. The rightward
                // chase takes 56. Both keep the panel clock independent.
                if (!street.exit_open && street.ray_dir < 0 && street.ray_count && street.ray_count < 5)
                    period = 270;
                if (street.ice_clock >= period) {
                    street.ice_clock -= period;
                    freeze_step(&street,(keys & (DOWN|LEFT|RIGHT))|pending);
                    pending = 0;
                    if (street.exit_open == 2) {
                        // 24:7481 waits for the completion flag before 7E99.
                        // Finish the last kick before switching the LCD.
                        if (!street.countdown) {
                            for (unsigned bg = 0; bg < 4; ++bg) {
                                REG(8+2*bg) = (maps[bg]<<8) | (chars[bg]<<2) | bg | (bg == 2 ? 0x4000 : 0);
                                REG(0x10+4*bg) = REG(0x12+4*bg) = 0;
                            }
                            layer(2,127);
                            layer(0,128);
                            // Switch the window off as soon as the new
                            // bezel is ready. BG1 starts transparent.
                            clear_map(1);
                            REG(0) = 0x700;
                            patch(1,129,0);
                            selection = ending_frame = 0;
                            step = 1;
                            campaign_end = 1;
                            // The first complete frame is already visible
                            // on this refresh (Tigerbyte 13113..13131).
                            delay = 19;
                            music_start(5,0);
                            state = ENDING;
                            ticks = 140;
                        }
                    } else if (!street.lives || (street.exit_open && !street.countdown)) {
                        state = GAME_OVER;
                        effect(0);
                        music_start(6,0);
                        ticks = 0;
                    }
                }
                continue;
            }
            if (street.section == 12) {
                // Ten actor ticks take about 28 LCD refreshes at rest.
                int interval = 280;
                if (street.action == 84)
                    interval = street.freeze > 16 ? 266 : 305;
                else if (keys & (LEFT|RIGHT|UP|DOWN))
                    interval = street.ledge || street.phase || street.view_y+street.y <= 568 ? 300 : 305;
                // Subsequent cracks take 53-54 refreshes per 20 stationary ticks.
                else if (street.ice_repeat)
                    interval = 266;
                street.ice_clock += 100;
                if (street.ice_clock >= interval) {
                    street.ice_clock -= interval;
                    if (street.ledge > 1 && street.ledge < 12) street.ice_clock += 30;
                    ice_step(&street,keys);
                    if (street.ledge && street.exit_open) {
                        state = STAGE_END;
                        music_start(0,0);
                        ticks = 0;
                    }
                }
                if (!street.lives) {
                    state = GAME_OVER;
                    effect(0);
                    music_start(6,0);
                    ticks = 0;
                }
                continue;
            }
            if (street.section >= 9) {
                if (!street.aim_enemy[0].lives &&
                    !street.aim_enemy[1].lives && !street.aim_enemy[2].lives &&
                    !street.aim_enemy[3].lives) {
                    // The yard holds the last drawn pose until the
                    // wipe. Only then does 2A:7B3B see the empty slot.
                    if (street.section == 9) aim_draw(&street);
                    state = street.section == 9 ? YARD : street.section == 10 ? LAST_YARD : STAGE_END;
                    aim_flash(0);
                    music_start(0,0);
                    ticks = 0;
                    continue;
                }
                int interval = street.aim_tick == 0 ? 1 :
                               street.section == 10 && street.aim_tick == 18 ? 6 : 3;
                // 2A:6ADC advances every 38-39 refreshes while the
                // center enemy is still behind cover in the first yard.
                if (street.section == 9 && street.aim_tick > 18 && street.aim_tick < 72 &&
                    !street.throws[0].age && !street.throws[1].age &&
                    street.aim_tick % 5 == 0) ++interval;
                // In flight, 2A:6ADC advances every 33-34 refreshes
                // at the gate and about 36 in the last yard.
                if (street.section == 9 && (street.throws[0].age || street.throws[1].age)
                    && street.aim_tick % 5 == 0) interval = 2;
                // 2A:669F and 6833. The yard redraw is shorter after
                // the 81-pixel tractor scrolls off. In the throw tapes
                // the hand cycles in about 42 vs 43 refreshes.
                if (street.section == 10 && street.aim_tick == 12) ++interval;
                if (street.section == 10 && street.aim_tick > 18 &&
                    (street.throws[0].age || street.throws[1].age)) {
                    if (street.camera >= 81) {
                        int phase = street.aim_tick % 9;
                        if (phase == 3 || phase == 7) interval = 2;
                    } else if (street.camera) {
                        // Center view, 2A:6830. The truck takes about
                        // 67 refreshes per 24 ticks with the truck intact
                        // and 70 as it breaks apart.
                        // From the penultimate hit to the last contact,
                        // 2A:6830 advances 15 ticks in 41 refreshes when
                        // the reticle stays still. A redraw costs extra.
                        if (street.moving_hp[1] == 4 && street.cover[2]) {
                            if (!(keys & (LEFT|RIGHT|UP|DOWN)) && street.aim_tick % 4 == 0) interval = 2;
                        } else if (street.moving_hp[1] > 6 ?
                                   street.aim_tick*5 % 24 < 5 : (street.aim_tick+3) % 12 == 0) interval = 2;
                    } else {
                        // At the left stop the last two hits and debris
                        // take 109 refreshes for 39 timer steps once the
                        // truck has cleared. Damage flashes also shorten
                        // some intervals below.
                        int period = !street.moving_hp[1] && street.cover[2] <= 5 ? 12 : 7;
                        if (street.aim_tick % period == 0) interval = 2;
                    }
                }
                if (street.section == 10 && street.flash % 4 == 2 &&
                    (!street.camera || street.camera >= 81 ||
                     !(street.throws[0].age || street.throws[1].age))) interval = 2;
                // Idle EE rolls over slightly later after the first
                // damage flash (the second hit reaches E8=12).
                if (street.section == 10 && street.aim_tick > 48 &&
                    !street.throws[0].age && !street.throws[1].age &&
                    street.aim_tick % 20 == 0) ++interval;
                int advance = ticks >= interval;
                aim_step(&street,keys,advance);
                if (advance) ticks = 0;
                if (!street.lives) {
                    aim_flash(0);
                    state = GAME_OVER;
                    effect(0);
                    music_start(6,0);
                    ticks = 0;
                }
                continue;
            }
            // The first Left press exits the starting pose before the
            // next logic tick when held across two input samples.
            if (street.action == 53 && (keys & sampled & LEFT) && ticks < 200)
                street.leaving_intro = 1;
            unsigned latch = street.action == 23 ? A : street.action == 53 ? 0 : DOWN;
            if ((street.action >= 15 && street.action <= 22) ||
                (street.action >= 24 && street.action <= 27) ||
                (street.action <= 3 && street.rear.frame && ticks >= 200)) latch |= B;
            // 21:7088 dispatches a fresh Down before jump (70A6).
            // Resolve simultaneous edges before the two latches split them.
            if (street.action >= 15 && street.action <= 22 && (pressed & DOWN))
                pressed &= ~A;
            // Down alone is latched after the current movement tick.
            // Down+B runs immediately, so 21:7336 must also see any
            // horizontal release on this same refresh.
            if (street.action >= 15 && street.action <= 22 &&
                (pressed & (DOWN|B)) == (DOWN|B)) {
                latch &= ~(DOWN|B);
                sampled &= keys | ~(LEFT|RIGHT);
            }
            if ((pressed & A) && street.action == 12 && ticks < 100) pending |= EARLY_JUMP;
            unsigned delayed_jump = (pressed & A) && street.action <= 3 && ticks >= 200;
            if (delayed_jump) latch |= A;
            pending |= pressed & (A|B|DOWN) & ~latch;
            // Hundredths of a refresh per logic tick. The opening patrol
            // and the stationary contact have different measured cadences.
            unsigned period = 304;
            // On Robin's alternate loadout the slow walk through pose 4
            // takes one more refresh over the first 30 updates.
            if (street.hero && street.item == 1 && street.action == 53 &&
                street.variant == 2 && !street.section) period = 307;
            // Type 1 advances twice per pose. The half-step which
            // moves the sprite on screen spends longer in the LCD copy.
            if (street.variant == 1 && street.action == 53 &&
                street.guard_frame >= 5 && street.guard_frame <= 10) {
                if (street.guard_timer == 1 && !street.half_step) period = 316;
                if (street.guard_timer == 2 && street.half_step) period = 292;
            }
            if (street.variant == 1 && street.action >= 15 && street.action <= 22) {
                int gap = street.guard-street.camera-street.x;
                if (gap <= 60 && gap > 35) period = 327;
                if (gap <= 35) period = 301;
                // The fast type 1 walk takes three ticks per four pixels.
                // Its opening approach keeps a three-refresh cadence.
                if (street.difficulty >= 2 && street.guard_frame >= 5 &&
                    street.guard_frame <= 10) period = 292;
            }
            if (street.variant == 1 && (street.action == 50 || street.action == 57 ||
                                        street.action == 58)) period = 301;
            if (street.facing_left && street.action >= 15 && street.action <= 22)
                period = 301;
            if (street.facing_left && street.action <= 3) period = 311;
            if (street.hero && street.action >= 15 && street.action <= 22) period = 296;
            if (street.action == 12 || street.action == 54 || street.action == 10 ||
                street.action == 55 || street.action == 52 || street.action == 94) period = 301;
            if ((street.action >= 4 && street.action <= 9) ||
                street.action == 13 || street.action == 14) period = 306;
            if (street.action == 48) period = 337;
            // 26:74A8 falls through to DEC. Six updates span 18 LCD
            // refreshes during a first-street dodge by either guard.
            if (evade_offset(street.variant,street.guard_frame)) period = street.variant == 3 ? 302 : 300;
            int extra_patrol = street.patrol[1].x-street.camera <= 240;
            if (guard_reacting(&street)) period = extra_patrol ? 300 : 263;
            // F809 type 2 runs the same 26:6ABD recoil as F801.
            if (street.rear_type == 2 && street.rear.frame >= 15 && snd.effect == 8)
                period = 263;
            // The final knockback pose outlasts the throw sound.
            if (street.variant != 2 && guard_reacting(&street) &&
                !extra_patrol) {
                if (street.variant == 1) period = snd.effect ? 258 : 287;
                else if (!snd.effect) period = 297;
            }
            if (extra_patrol && street.action >= 4 && street.action <= 9) period = 326;
            if (street.bar_timer && street.guard_frame == 1) {
                period = 312;
                // During a chained strike the LCD spends longer on wind-up
                // and switches to the contact pose on the following short tick.
                if (street.action == 8) period = street.duration > 1 ? 360 : 292;
            }
            // Melee hit stop spans the three stagger ticks and the return
            // to idle or knockback. The first update also draws the HP bar.
            if (street.impact) period = street.impact == 4 ? (street.guard_lives ? 464 : 515) : 411;
            // A low hit retains the stagger cadence on the first bar draw.
            if (street.impact && (street.action == 23 || street.action == 48)) period = 411;
            if (street.health < 20) {
                // The hit sound keeps the shorter interval even when 0211
                // resumes a stride before the standing delay would end.
                period = street.freeze || street.hit_clock ? 270 : 299;
                // The first two hit updates still include the reaction change.
                if (street.variant == 2 && street.guard_frame == 11)
                    period = street.guard_timer >= 11 ? 284 : street.freeze ? 265 : 270;
            }
            if (street.variant == 1 && street.guard_frame >= 19 && street.guard_frame <= 21) {
                // A lob takes ten preparation ticks and two seven-tick
                // poses. The damage sample temporarily changes cadence.
                if (snd.effect == 19) period = 265;
                else if (snd.effect != 8) {
                    // 2801=19 lasts ten normal ticks (36..66) when the
                    // hero is still in the opening pose. No hero redraw.
                    period = street.guard_frame != 19 ? 300 : street.action == 53 ? 299 : 318;
                }
            }
            // Running away during a lob redraws both the stride and the
            // projectile. Eight steps take 26 refreshes (94..120).
            if (street.variant == 1 && street.facing_left && street.action >= 15 &&
                street.action <= 22 && street.lob_frame && street.lob_frame <= 5) period = 325;
            // The rear throw's damage sample continues after recovery.
            if (street.rear_type == 1 && street.rear.frame >= 19 && street.rear.frame <= 21 &&
                snd.effect == 19 && !street.freeze) period = 262;
            if (street.action == 28 || street.action == 29) period = 380;
            if (street.action == 30) period = street.rise >= 60 ? 375 : street.rise >= 30 ? 352 : 300;
            if (street.action == 30 && street.rear.frame)
                period = street.rise >= 60 ? 389 : street.rise >= 30 ? 324 : 300;
            if (street.action == 30 && street.rear.frame && street.patrol[10].frame != 14)
                period -= 5;
            if (street.view_y < 239 && street.action <= 3) period = 299;
            if (street.floor_y <= 305 && street.camera && street.action <= 3) {
                period = (street.rear.frame && street.patrol[10].frame == 14) || street.freeze ? 325 : 299;
                if (street.floor_y == 161 && street.patrol[9].frame && street.patrol[9].frame < 12)
                    period = 289;
            }
            if (street.floor_y < 389 && street.bar_timer &&
                street.action >= 4 && street.action <= 9) period = 328;
            if (street.floor_y < 389 && snd.effect == 19) period = street.camera ? (street.freeze ? 270 : 262) : 267;
            if (street.floor_y < 389 && snd.effect == 8) period = 275;
            if (street.floor_y < 389 && street.impact)
                period = street.impact == 4 ? 540 : 425;
            if (street.action == 23 && street.camera && street.floor_y < 389) period = 321;
            if (street.action == 96 || street.action == 97) period = 309;
            if (street.falling == 2) period = street.camera ? 311 : 309;
            if (street.floor_y < 389 && street.camera && street.action >= 15 && street.action <= 22)
                period = street.rear.frame && street.rear.dir < 0 ? 302 : 305;
            if (street.rear_type == 1 && street.variant == 1 &&
                (street.falling == 2 || street.action == 23)) period = 300;
            // The crouch and score redraw outlast the pickup sample.
            // Count LCD refreshes independently of the resampling rate.
            if (street.pickup_delay) {
                if (snd.effect && snd.effect != 7) street.pickup_delay = 0;
                else if (--street.pickup_delay && !street.queued_effect)
                    period = street.rear.frame ? (street.pickup_delay > 26 ? 485 : 360) :
                                                 (street.pickup_delay > 30 ? 560 : 377);
            }
            // Command 9 delays the first tether draw by about two refreshes.
            if (street.action == 28 && street.duration == 5) period = hook_first_period;
            else if ((pending & R) && street.item == 2 &&
                     (street.action < 28 || street.action == 53)) period += 145;
            if (street.action >= 31 && street.action <= 35)
                period = street.travel || street.action >= 34 ? 305 : 299;
            if (street.health < 20 && street.rear.frame && street.guard_frame &&
                street.floor_y == 389 && street.action >= 15 && street.action <= 22) period += 5;
            if (street.queued_effect == 7 && street.action >= 15 && street.action <= 22)
                period += 175;
            if (street.spark) period = street.spark == 4 ? 475 : 411;
            // Both heavy street slots continue to walk during hit audio.
            if (street.floor_y == 389 && street.rear_type == 1 && street.variant == 1) {
                if (street.impact) period = 420;
                else if (street.action >= 15 && street.action <= 22) period = 300;
            }
            if (street.variant == 2 && street.guard_frame >= 12 && street.guard_frame <= 14 &&
                street.action <= 3 && street.health < 20 && !street.freeze)
                period = (street.guard_frame == 12 && street.guard_timer > 1 ? 293 : 294) +
                         (street.difficulty == 3);
            if (street.action == 46 || street.action == 47)
                period = snd.effect == 19 ? 266 : 301;
            // C8=2 starts with one fixed guard. It advances every three
            // refreshes from the first idle pose until it reaches Batman.
            if (street.section == 2 && !street.freeze && street.health == 20) {
                period = 300;
                if (street.patrol[0].frame >= 12 && street.patrol[0].frame <= 14)
                    period = street.patrol[0].frame == 14 ? 282 : 260;
                else if (street.action >= 15 && street.action <= 22)
                    period = street.floor_y == 389 ? 306 : 301;
            }
            // 26:6316 scans both patrol lists and the additional object slots.
            if (street.section == 3 && !street.freeze) {
                if (street.action == 53) period = held_exit ? 308 : 304;
                else if (street.shot_age || (snd.effect == 8 && !street.impact)) period = 266;
                else if (street.action <= 3 || street.action == 50 ||
                         street.action == 57 || street.action == 58) period = 304;
            }
            if (street.section == 8)
                period = street.impact ? 411 : street.action >= 40 && street.action <= 42 ? 267 : 301;
            if (street.section == 4 && street.action == 11 && !street.hero) period = 320;
            // The alternate throw uses the slower sample 11 interrupt path.
            // 21:780D advances the projectile every other actor tick.
            if (!street.impact && !street.freeze) {
                // 21:6177 skips the ammunition redraw with unlimited
                // throws. Effect 8 advances 0112 by about 153 counts in
                // 41 refreshes. Recoil can outlast the wave refills.
                if (!street.section && !street.camera && street.floor_y == 389 &&
                    street.items == ALL_ITEMS) {
                    if (snd.effect == 8) period = 268;
                    else if (!snd.effect && guard_reacting(&street)) period = 301;
                }
                // 21:782A takes eight updates from the second sweep
                // through removal. Both opening throws span 33 refreshes.
                if (snd.effect == 11)
                    period = street.opening_throw && !street.section &&
                             street.items != ALL_ITEMS ? 413 : 411;
                else if (street.action >= 59 && street.action <= 61)
                    period = street.hero && street.opening_throw && !street.section &&
                             street.items != ALL_ITEMS ? 307 : 311;
                // Before the first guard reaches the viewport the cartridge
                // has less to draw. Once he is inside, Batman's full redraw
                // cadence keeps the projectile and recoil transfers together.
                else if (street.opening_throw && !street.section && street.floor_y == 389 &&
                         (street.hero || (street.items != ALL_ITEMS &&
                                          street.guard-street.camera >= 200))) {
                    if (street.action == 58 && street.duration == 1) period -= 100;
                    else if (street.items != ALL_ITEMS && street.shot_age && snd.effect == 8) period = 268;
                }
            }
            // From the initial stance Robin's LCD handoff can start one
            // refresh earlier. Keep the sampled edge until the actor tick.
            if ((pressed & A) && street.action == 53 &&
                ticks + (street.hero ? 199 : 99) >= period)
                pending |= JUMP_ON_TICK;
            // 21:727A arms a rising kick between two 21:645D movements.
            // A buffered standing jump can still have a pose waiting for
            // the LCD. The next movement must already count down 0210.
            if ((pressed & B) && !(pending & A) && street.action == 12 &&
                street.lcd_action == 12 && !street.freeze) {
                if (ticks + (street.hero ? 199 : 99) < period) {
                    begin_kick(&street);
                    street.duration = trajectories()[464+30];
                    // In the slow ascent (21:6C03) at the end of the
                    // opening guard's pose 11 the Batman input poll can
                    // coincide with 20:4223. Earlier in the ascent the
                    // poll precedes that tick by two timer interrupts.
                    // C0.4 is already set at 21:727A, so 28:6133 draws
                    // the first kick position before the next movement.
                    int on_tick = street.rise && street.rise <= 10 &&
                                  !street.section && !street.camera &&
                                  street.variant == 2 && street.guard_frame == 11 &&
                                  ticks + 199 >= period;
                    street.lcd_action = on_tick ? street.action : 0;
                    pending &= ~B;
                } else if (!street.rise) pending |= APEX_STRIKE;
            }
            // 21:7264 can install the kick between movement updates.
            // In that case 20:4BCC counts down on the next update.
            // Robin's LCD handoff uses the same one-refresh lead as
            // the standing kick above.
            // The first street and the upper patrol have different poll
            // phases. The balcony jump moves twice before the first LCD copy.
            int street_run = !street.section && street.floor_y == 389;
            if (street.action == 52 && (pressed & B)) {
                // In the type 2 patrol's last half-step and fast walk,
                // 21:7264 can read zero travel before 72E7 renews it.
                int exhausted = street_run && !street.travel && street.variant == 2 &&
                                street.guard_timer == 1 &&
                                (street.half_step || street.guard_frame >= 5);
                if (ticks + (street.hero && !exhausted ? 199 : 99) >= period)
                    pending |= RUN_KICK_ON_TICK;
            }
            ticks += 99; // the loop has already advanced by one
            // 20:40F5 cannot sample 4197 during the LCD pass. Model the
            // measured gaps in the first patrol's ground and recoil draws
            // in hundredths of a refresh. Preserve the last sampled level,
            // so a held press survives a gap but a missed release does not
            // manufacture a second edge. See check_item_input --double.
            if (!street.section && ((keys ^ sampled) & (L|R))) {
                unsigned phase = ticks >= period ? ticks-period : ticks;
                // run_step holds every stride for two steps. The repeated
                // cel leaves time to poll even on the slow patrol pass.
                int stride = street.action >= 15 && street.action <= 22 && !(street.run&1);
                int busy = (stride || street.action == 23) && street.variant == 1 &&
                           phase+25 >= period;
                // During impact audio the two attacks have different
                // draw phases, as do recoil and the standing recovery.
                if (street.freeze && street.variant == 1 && street.guard_frame == 19)
                    busy = phase >= 95 && phase < 120;
                if (street.freeze && street.variant == 2 && street.guard_frame == 11) {
                    // street_tick switches 36 to 1 as freeze reaches 4.
                    unsigned start = street.freeze-(ticks >= period) > 4 ? 75 : 110;
                    busy = phase >= start && phase < start+25;
                }
                if (busy) {
                    previous = (previous & ~(L|R)) | (sampled & (L|R));
                    pressed &= ~(L|R);
                }
            }
            // A rejected 21:625A edge must not survive the pose change
            // or reserve the slot against L. On descent the LCD copy can
            // delay 20:4143 until after landing (second half of refresh).
            unsigned landing_use = street.action == 54 && ticks >= period && ticks-period < 50
                                 ? pressed & (L|R) : 0;
            if ((pressed & R) && street.item != 4 && !item_pose_allowed(&street)) pressed &= ~R;
            // 28:6E44 samples 0216 before the actors finish drawing.
            // In stance 53 use the same patrol split as the reveal clock.
            // Measured over 77 switches per route, in hundredths of a refresh.
            // Robin samples one refresh early as on the opening jump.
            // The inventory code skips the ammunition pass at 28:6E6E.
            if (street.action == 53 && !street.hide_ammo) {
                unsigned hud = ticks + (street.hero ? 100 : street.variant == 1 ? 50 : 20);
                if (hud >= period && hud < period+100 && ((pending|delayed_item) & L)) {
                    refresh_item(&street);
                    pending &= ~L;
                    delayed_item &= ~L;
                }
            }
            // 21:7295 can follow the last ground displacement in the
            // same refresh. Robin can also start the ascent one refresh
            // before the next tick, after the ground step has finished.
            if (street_run && street.action >= 15 && street.action <= 22 && (pressed & A)) {
                if (ticks >= period) {
                    pending &= ~A;
                    latch |= A;
                } else if (street.hero && ticks+96 >= period) {
                    pending |= EARLY_JUMP;
                    if (ticks+72 >= period) pending |= JUMP_ON_TICK;
                }
            }
            // A running stride can already be in progress when Down
            // reaches 21:71B7 one refresh before the next motion tick.
            if (street.action >= 15 && street.action <= 22 && (pressed & DOWN) &&
                (keys & (LEFT|RIGHT)) && ticks < period && ticks+100 >= period)
                pending |= CROUCH_STRIDE;
            if (ticks >= period) {
                ticks -= period;
                // 21:61B2 before the movement pass. With the slow type-2
                // stride Robin's opening edge reaches 59 before DEC 0210.
                // A fast walk still has the full four ticks on that edge.
                if ((pressed & R) && !((pressed|pending) & (A|B|L)) &&
                    street.hero && !street.section && street.action == 53 &&
                    street.item == 1 && street.variant == 2 &&
                    street.guard_frame >= 1 && street.guard_frame <= 4 &&
                    !street.freeze && !street.shot_age && begin_throw(&street,1))
                    pressed &= ~R;
                if ((pressed & R) && street.item == 4 && !street.shot_age &&
                    !street.freeze && street.action == 12 && !(pressed & L)) {
                    hero_action(&street,R);
                    pressed &= ~R;
                }
                if (running_landing && (pressed & B)) pending |= LANDING_STRIKE;
                if (street.section == 8 && (pressed & B)) pending |= STRIKE_ON_TICK;
                int descending = street.action == 94;
                if (pending & L) refresh_item(&street);
                // 20:418F sets both the direction and its edge before
                // 21:6354 selects the next pose on the final standing tick.
                if (street.action == 1 && street.freeze == 1 && !(sampled & (LEFT|RIGHT)) &&
                    (pressed & (LEFT|RIGHT)) == (street.facing_left ? LEFT : RIGHT)) {
                    sampled |= pressed & (LEFT|RIGHT);
                    street.run = 1;
                }
                street_tick(&street,(sampled & (LEFT | RIGHT | DOWN)) | (pending & ~L));
                // C3 already contains the edge at the end of the landing
                // frame. 21:6057 consumes it on the following pass.
                if (landing_use && street.action == 1) {
                    landing_key = landing_use;
                    pressed &= ~landing_use;
                }
                running_landing = descending && street.action == 1;
                pending = 0;
                const uint16_t *exit = (const uint16_t *)tunnel_data()+4;
                int x = street.camera+street.x;
                if (!street.section && street.exit_open && x >= exit[0] && x <= exit[1] &&
                    street.view_y+street.y >= exit[2]) {
                    state = SHAFT;
                    ticks = 0;
                    music_start(0,0);
                    continue;
                }
                if (street.section == 8 && street.target && !street.patrol[17].frame) {
                    state = STAGE_END;
                    ticks = 0;
                    music_start(0,0);
                    continue;
                }
                if (street.section == 7 && (street.broken&3) == 3 &&
                    !street.patrol[16].frame && !street.patrol[17].frame &&
                    x >= 3905 && x <= 3927 && street.view_y+street.y >= 320) {
                    state = BOSS_CARD;
                    ticks = 0;
                    music_start(0,0);
                    continue;
                }
                if (street.section == 6 && street.go) {
                    state = BRIDGE;
                    ticks = 0;
                    music_start(0,0);
                    continue;
                }
                if (street.section == 5) {
                    const uint16_t *gate = (const uint16_t *)lift_data();
                    int y = street.view_y+street.y;
                    if (x >= gate[2] && y >= gate[0] && y <= gate[1]) {
                        state = LIFT;
                        ticks = 0;
                        music_start(0,0);
                        continue;
                    }
                }
                if (street.section == 4 && street.broken == 6 && !street.exit_open) {
                    state = STAGE_END;
                    ticks = 0;
                    music_start(0,0);
                    continue;
                }
                if (street.section == 3) {
                    const uint16_t *gate = (const uint16_t *)vault_data();
                    if (x >= gate[0] && x <= gate[1] && street.view_y+street.y >= gate[2]) {
                        state = VAULT;
                        ticks = 0;
                        music_start(0,0);
                        continue;
                    }
                }
                // 21:7B3C tests the right edge within the upper platform band.
                if (street.section == 2) {
                    const uint16_t *gate = (const uint16_t *)factory_data()+4;
                    int y = street.view_y+street.y;
                    if (y >= gate[0] && y <= gate[1] && x >= gate[2]) {
                        state = STAGE_END;
                        held_exit = sampled & (LEFT|RIGHT);
                        ticks = 0;
                        music_start(0,0);
                        continue;
                    }
                }
                // 21:7AF2 tests the upper opening while ascending.
                if (street.section == 1 && (street.action == 12 || street.action == 52 ||
                    street.action == 55 || street.action == 10)) {
                    const uint16_t *upper = (const uint16_t *)plant_data()+4;
                    if (x >= upper[0] && x <= upper[1] && street.y <= upper[2]) {
                        state = CLIMB;
                        ticks = 0;
                        music_start(0,0);
                        continue;
                    }
                }
                if (!street.lives) {
                    state = GAME_OVER;
                    ticks = 0;
                    effect(0);
                    music_start(6,0);
                    continue;
                }
            } else if (!street.section && street.subframes) {
                street_present(&street,0);
            }
            if (street.section == 6) lift_scroll(&street);
            // 21:6116 updates 0216 on each edge. Only the icon waits for the LCD.
            // A use latched on a previous refresh owns its original slot.
            unsigned late_item = street.hero && street.action == 53 && !street.item ? R : 0;
            // 21:6209 bypasses 625A. Activating blades ends the cape
            // immediately even though a second cape would be refused.
            if ((pressed & R) && street.item == 4 &&
                !((pending|pressed) & (A|B|L)) && !street.shot_age && !street.freeze &&
                (street.action == 99 || street.action == 53 || street.action <= 3 ||
                 street.action == 12 || street.action == 52 || street.action == 54 ||
                 street.action == 49 || street.action == 55)) {
                hero_action(&street,R);
                pressed &= ~R;
            }
            // 21:6235 locks CF.3 on the input poll. The first draw
            // consumes one of the five ticks in pose 28.
            if ((pressed & R) && (street.item == 2 || street.item == 3) && !street.shot_age &&
                !((pending|pressed) & (A|B|L)) && !street.recovering &&
                (!street.freeze || street.action == 1) && item_pose_allowed(&street)) {
                street.freeze = 0;
                if (street.item == 2) {
                    // Finish the previous pose's LCD interval before drawing the tether.
                    hook_first_period = period+145;
                    ground_pose(&street,28,5);
                    effect(9);
                } else {
                    // 21:61F6 precedes even the first 24:766B hit test.
                    if (street.run & 1) horizontal(&street,street.facing_left ? -2 : 2);
                    ground_pose(&street,99,40);
                }
                pending &= ~R;
                pressed &= ~R;
            }
            if ((pressed & R) && street.item < 2 && !street.shot_age &&
                !(pending & (A|B)) && !(pressed & (A|B)) && !street.recovering &&
                (!street.freeze || street.action == 1) && item_pose_allowed(&street) &&
                begin_throw(&street,1+(late_item && ticks+100 >= period))) {
                street.freeze = 0;
                pending &= ~R;
                pressed &= ~R;
            }
            pending |= (pressed & (R|latch) & ~late_item) | delayed_item;
            if (delayed_jump) pending |= EARLY_JUMP;
            // 24:782C tests the crouch written by this input scan, even
            // between motion ticks. The next actor pass draws the pickup
            // and consumes the first countdown tick.
            if ((!street.section || street.section == 3) && (pressed & DOWN) && (pending & DOWN) &&
                !((pending|pressed) & (A|B|L|R)) && !street.freeze &&
                !street.falling && !street.duration && !street.recovering &&
                (street.action <= 3 || street.action == 53 || street.action == 56)) {
                unsigned reward = street.section ? 1u<<3 : 1u<<7;
                if (pickup_at(&street,23,floor_anchor(&street,23)) == reward &&
                    hero_action(&street,DOWN) && street.action == 23) {
                    ++street.duration;
                    award_item(&street,reward,0);
                    // The icon pass consumes L without switching slots.
                    if (!street.item && street.items != ALL_ITEMS) pending |= L;
                    pending &= ~DOWN;
                }
            }
            if (pressed & (R|DOWN)) queue_effect(&street,pending | (pressed & L));
            delayed_item = pressed & late_item;
            // 21:6116 can reach 6D86 during hit pose 36. Cycling does
            // not interrupt recoil or unlock the other action buttons.
            if ((pressed & L) && !(pending & R) &&
                (!street.freeze || street.action == 1 || street.action == 36) && cycle_item(&street))
                delayed_item |= L;
            continue;
        } else if (state == END_WIPE) {
            // The victory path returns to the title. Keep pose eight
            // under the moving edge while WIN0 exposes the new columns.
            static const uint8_t columns[] = {11,40,66,92,119,145,171};
            if (ticks < sizeof columns) {
                REG(0x40) = (20<<8) | (20+columns[ticks]);
                continue;
            }
            REG(0) = 0x800;
            layer(0,1);
            REG(0) = 0x100;
            REG(0x4a) = 1;
            REG(14) = (maps[3]<<8) | (chars[3]<<2) | 3;
            layer(2,2);
            layer(3,33);
            state = TITLE;
            ticks = 3;
            selection = robin = position = pose = history = 0;
            settled = step = 1;
            pose_period = 12;
            continue;
        } else if (state == ENDING) {
            // 24:7E99 draws eight poses per cycle. The last update
            // returns to the menu before the LCD presents pose eight.
            // Measured LCD hold times include the BIOS column expansion
            // and timer quantization on the US cartridge.
            static const uint8_t ending_hold[] = {
                19,11,11,11,11,11,10,12,11,12,11,11,11,11,10,11,
                12,11,11,11,11,11,11,11,11,12,11,11,11,11,10,11,
                12,11,11,11,11,11,10,12,11,11,11,12,11,10,11,11,
                12,11,11,11,11,11,10,12,11,12,11,11,11,11,10,11,
                12,11,11,11,11,11,10,11,12,11,11,11,11,11,11,11,
                11,12,11,11,11,11,10,11,12,11,11,11,12,10,11,11,
                12,11,11,11,11,11,10,12,11,11,11,11,11,11,10,12,
                11,11,11,12,11,10,11,11,12,11,11,11,11,11,10,12,
                11,12,11,11,11,11,10,11,12,11,11,11,11,11,11,11,
                11,11,11,12,11,10,11
            };
            if (ticks < 140) continue;
            if (ticks == 140) {
                REG(0x18) = 0;
                REG(0) = 0x700;
                layer(2,127);
                layer(0,128);
                layer(1,129);
                ending_frame = 0;
                delay = ending_hold[0];
                continue;
            }
            if (!(pressed & A)) {
                if (--delay) continue;
                if (++ending_frame < sizeof ending_hold) {
                    delay = ending_hold[ending_frame];
                    if (campaign_end) {
                        // Different timer phase after 24:74BD. Each shifted
                        // boundary delays the next pose by one refresh.
                        static const uint8_t shifted[] = {46,72,77,81,88,92,106,109,111,114,115,
                            118,120,125,127,136,138,139,140,141,146,147,150};
                        for (unsigned j = 0; j < sizeof shifted; ++j) {
                            if (ending_frame+1 == shifted[j]) ++delay;
                            if (ending_frame == shifted[j]) --delay;
                        }
                        if (ending_frame == 149) {
                            // The background uses tiles 0..200. Tiles 208..627
                            // fit before the first screen block at tile 640.
                            REG(14) = (maps[3]<<8) | (2<<2) | 3;
                            clear_map(3);
                            patch_map(2,1,208,maps[3]);
                        }
                    }
                    layer(1,129+(ending_frame&7));
                    continue;
                }
            }
            if (campaign_end) {
                campaign_end = 0;
                music_start(0,0);
                REG(14) = (maps[3]<<8) | (2<<2) | 3;
                if (ending_frame < 150) {
                    clear_map(3);
                    patch_map(2,1,208,maps[3]);
                }
                layer(1,136);
                REG(0x40) = (20<<8) | 31;
                REG(0x44) = 160;
                REG(0x48) = 8;
                REG(0x4a) = 7;
                REG(0) = 0x2f00;
                state = END_WIPE;
                ticks = 0;
                continue;
            }
            music_start(1,0);
            state = return_menu;
            ticks = return_ticks;
            delay = return_delay;
            if (state == OPTIONS) {
                layer(2,18);
                draw_options(row,difficulty,music);
                continue;
            }
            if (state == HERO) {
                layer(2,34);
                layer(1,pose && pose < 6 ? 36+pose+5*robin : 36);
                layer(0,35);
                REG(0x18) = 80-position*10;
                REG(0) = 0xf00;
                continue;
            }
            if (state == EQUIP) {
                layer(2,47);
                draw_equipment(row,slots);
                continue;
            }
            layer(2,2);
        } else if (state == MENU) {
            if (intro == FIRST_LETTER) {
                layer(0,16);
                intro = INTRO_DONE;
            }
            if (pressed & A) {
                if (selection == 0) {
                    effect_at(14,5741);
                    state = HERO;
                    next_stage = 0;
                    ticks = pose = 0;
                    delay = unlocked ? 14 : 13;
                    layer(2, 34);
                    layer(1, 36);
                    layer(0, 35);
                    REG(0x18) = 80;
                    REG(0) = 0xf00;
                } else if (selection == 1) {
                    effect_at(14,5895);
                    snd.gap = 10*BLOCK;
                    state = OPTIONS;
                    ticks = row = 0;
                }
                continue;
            }
            unsigned next = selection;
            if ((pressed & RIGHT) && next < 2) next++;
            if ((pressed & LEFT) && next) next--;
            if (next == selection) continue;
            selection = next;
            step = selection == 0 ? 1 : selection == 1 ? 4 : 8;
        } else if (state == SWEEP && ((pressed & A) || (step == 39 && ticks >= intervals[step]))) {
            effect(0);
            if (pressed & A) bios_key_sound(2);
            // 24:7DCB sets BF=31 on every title-to-menu transition.
            difficulty = 1;
            bonus_lives = unlocked = history = street.hide_ammo = 0;
            music_start(1, (pressed & A) ? 32 : 1);
            state = MENU;
            step = 1;
        } else if (state == TITLE) {
            if (ticks < 182 && !(pressed & A)) continue;
            // Allow a quick press, release and second press to skip
            // both screens without starting a two-frame PCM fragment.
            if (!(pressed & A)) effect(18);
            state = SWEEP;
            ticks = step = 0;
        } else {
            // 24:7DB4 ends the repeated cue at step 40. The final
            // picture stays up while the menu loads for 36 refreshes.
            if (!step && ticks == 2 && snd.effect != 18) effect(18);
            if (step == 39 && ticks == 27) {
                effect(0);
                // The natural end has a single BIOS cue at frame 1414.
                // Keep the existing timer model for the automatic wipe.
                snd.keys_left = 1;
                snd.key_pos = 0;
            }
            // 24:7D77 samples the timer at a different phase on cold boot.
            unsigned span = intervals[step];
            if (intro == COLD_BOOT) {
                if (step == 24 || step == 27 || step == 35) ++span;
                if (step == 25 || step == 28 || step == 36) --span;
            }
            if (ticks < span) continue;
            ticks = 0;
            step++;
        }
        if (state == SWEEP || state == MENU) {
            layer(1, 3 + sweep[step]);
            layer(0, (state == MENU ? 16 : 14) + ((step >> 1) & 1));
            REG(0) = 0x700;
            if (state == MENU && intro == COLD_BOOT) {
                intro = INTRO_DONE;
                // The first LCD transfer stops after the E of EXIT.
                if (!(pressed & A)) {
                    volatile uint16_t *map = (volatile uint16_t *)0x0600d000;
                    for (int y = 4; y < 6; ++y)
                        for (int x = 19; x < 24; ++x) map[32*y+x] = 0;
                    patch(0,139,507);
                    intro = FIRST_LETTER;
                }
            }
        }
    }
}
