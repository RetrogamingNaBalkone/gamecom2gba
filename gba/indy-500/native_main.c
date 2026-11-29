#include "native_race.h"

#define IO16(address) (*(volatile uint16_t *)(address))

enum { RETRY_YES_DELAY = 38, RETRY_NO_DELAY = 41 };
enum { FIRST_RIVAL_GAP = 1174 };
/* Display edges in the cartridge boot replay from the game entry at 80:4020. */
static const uint16_t startup_phase_at[INDY_STARTUP_PHASES] = {
    0, 7, 305, 316, 328, 340, 352, 364,
    448, 463, 479, 494, 510, 525, 541, 556, 572, 587, 603, 618, 635,
    651, 667, 683, 699, 716, 732, 748, 764, 778, 790, 802, 814,
    826, 844, 862, 880, 898, 916, 933, 951, 969, 987, 1005, 1023
};
enum { STARTUP_LOGO_CUE_PHASE = 7, STARTUP_STADIUM_CUE_PHASE = 8, STARTUP_PERIODS = 1042 };
enum { RANKED_RESULTS_PERIODS = 2 * INDY_RESULTS_DELAY,
       WINNER_CONFETTI_PERIODS = 99, WINNER_PERIODS = 175 };
#ifdef INDY_STORED_CONTACTS
enum { RANKED_CAMERA_HOLD = 17 };
#endif
typedef struct {
    unsigned start, line;
    uint8_t periods, advance, neutral_speed;
    uint8_t banner_start, ready_cue, go_cue;
    uint16_t rival_gap;
} roll_profile_t;

static const roll_profile_t automatic_roll = {57364, 7, 195, 41, 155, 43, 142, 174, FIRST_RIVAL_GAP};
static const roll_profile_t manual_roll = {57419, 27, 199, 40, 145, 43, 146, 177, FIRST_RIVAL_GAP};
static const roll_profile_t qualifying_retry = {57374, 13, 207, 39, 0, 43, 149, 173, 4096};
static const roll_profile_t ranked_roll = {INDY_ROLL_START, INDY_RANKED_LINE, INDY_ROLL_PERIODS, 41, 0, 43, 146, 170, 0};
static const roll_profile_t *roll_profile;
enum {
    TRIAL_TICK_UNITS = INDY_WALL_HOLD,
    TRIAL_CLOCK_MOVE = TRIAL_TICK_UNITS / 3,
    TRIAL_CLOCK_STOP = 36,
    RANKED_SECOND = 20 * TRIAL_TICK_UNITS,
    RANKED_CLOCK_START = 9619 * TRIAL_TICK_UNITS,
    RANKED_CLOCK_BONUS = 60 * RANKED_SECOND
};

extern const uint8_t assets[];
indy_race_t native_race;
indy_trial_result_t native_trial_result;
indy_standings_t native_standings;
indy_grid_t native_grid;
indy_options_t native_options;
volatile uint32_t native_steps, native_frames, native_render_peak, native_race_entry_cycles;
#ifdef INDY_ORDERED_MIXER
volatile uint32_t native_trial_complete_peak;
#endif
volatile uint16_t native_audio_publish_line;
volatile uint32_t native_menu_peak, native_menu_stage_peak;
volatile uint16_t native_menu_audio_publish_line;
volatile uint32_t native_elapsed;
volatile uint32_t native_trial_clock;
volatile uint32_t native_ranked_clock, native_ranked_elapsed;
volatile uint8_t native_screen, native_car, native_manual, native_gear, native_cockpit;
volatile uint8_t native_finished, native_finish_frames;
volatile uint8_t native_ranked_mode, native_roll, native_timed_out;
volatile uint8_t native_damage;
volatile uint8_t native_title_choice, native_ranked_target;
volatile uint8_t native_retry_no;
volatile uint8_t native_intro_page;
static uint8_t go_frames;

static uint32_t clock_read(void) {
    unsigned low, high;
    do {
        high = IO16(0x0400010c);
        low = IO16(0x04000108);
    } while (high != IO16(0x0400010c));
    return (high << 16) | low;
}

#ifdef INDY_PROFILE_RANKED
enum { INDY_PROFILE_CAPACITY = 128 };
typedef struct {
    uint32_t cycle, step, value;
    uint32_t stage;
} indy_ranked_sample_t;

volatile indy_ranked_sample_t indy_ranked_profile[INDY_PROFILE_CAPACITY];
volatile uint32_t indy_ranked_profile_count;

void indy_profile_ranked(unsigned stage, uint32_t value) {
    uint32_t count = indy_ranked_profile_count;
    volatile indy_ranked_sample_t *sample = &indy_ranked_profile[count % INDY_PROFILE_CAPACITY];
    sample->cycle = clock_read();
    sample->step = native_steps;
    sample->value = value;
    sample->stage = stage;
    indy_ranked_profile_count = count + 1;
}
#endif

#ifdef INDY_ORDERED_MIXER
static uint32_t wait_for_race_frame(uint32_t previous) {
    for (;;) {
        uint32_t frame = indy_vblank_frame;
        unsigned line = IO16(0x04000006);
        if (frame != previous && line >= 160) return frame;
        /* Avoid sleeping across an already serviced VBlank. Check the
         * sequence without HALT on the scanlines around the boundary. */
        if (line < 159 || line > 160)
            __asm__ volatile("swi 0x02" ::: "r0", "r1", "r2", "r3", "cc", "memory");
    }
}
#endif

static inline void publish_audio(volatile uint16_t *latest_line) {
    indy_audio_commit();
    unsigned line = IO16(0x04000006);
    if (line > *latest_line) *latest_line = (uint16_t)line;
}

#ifdef INDY_SCHEDULED_MOTION
__attribute__((noinline))
static unsigned display_road_distance(unsigned steps) {
    static uint32_t history[3];
    static uint32_t displayed;
    static unsigned next;
    static int active;
    unsigned distance = native_race.distance;
    int smooth = native_ranked_mode && !native_roll && !native_finished &&
                 native_race.speed_q8 && !native_race.wall_hold && !native_race.rival_hold &&
                 !native_race.rail_recovery && !native_race.camera_hold;
    /* Draw stalled periods from recent travel without predicting past the player.
     * A resumed frame has no new sample and keeps the last displayed position. */
    if (!smooth || !active || steps > 1 || distance - displayed > 1024) {
        history[0] = history[1] = history[2] = displayed = distance;
        next = 0;
    } else if (steps) {
        displayed = (distance + history[0] + history[1] + history[2]) >> 2;
        history[next] = distance;
        if (++next == 3) next = 0;
    }
    active = smooth;
    return displayed;
}
#endif

static unsigned ranked_hud_seconds(uint32_t clock) {
    static uint32_t second_floor;
    static unsigned seconds;
    if (clock < second_floor || clock - second_floor >= RANKED_SECOND) {
        seconds = clock / RANKED_SECOND;
        second_floor = seconds * RANKED_SECOND;
    }
    return seconds;
}

static unsigned finish_duration(void) {
    return INDY_FINISH_DELAY + (native_ranked_mode && native_cockpit ? INDY_FINISH_COCKPIT_ENTRY : 0);
}

static void finish_race(void) {
    native_finished = 1;
    native_finish_frames = native_timed_out ? INDY_TIMEOUT_BANNER : finish_duration();
}

enum { PAUSE_CONTINUE, PAUSE_RESTART, PAUSE_EXIT, PAUSE_ITEMS };

static void trial_start(int retry) {
    roll_profile = retry ? &qualifying_retry : native_manual ? &manual_roll : &automatic_roll;
    indy_race_start(&native_race, native_options.rain, roll_profile->start);
#ifdef INDY_ORDERED_MIXER
    indy_grid_trial_clock_start(&native_grid);
    native_trial_complete_peak = 0;
#endif
    native_cockpit = 0;
    native_gear = 3;
    native_ranked_mode = native_timed_out = 0;
    native_roll = roll_profile->periods;
    go_frames = 0;
    native_race.rolling_coast = 1;
    native_finished = native_finish_frames = 0;
    native_elapsed = 0;
    native_trial_clock = 0;
    native_steps = native_frames = native_render_peak = 0;
    native_audio_publish_line = 0;
    native_screen = INDY_RACING;
    indy_audio_event(INDY_SFX_ROLL);
}

static void standings_exit(void) {
    native_title_choice = native_retry_no = 0;
    native_options.row = INDY_OPTION_DIFFICULTY;
    native_options.difficulty = INDY_MEDIUM;
    native_options.sound = 0;
    native_screen = native_timed_out ? INDY_TITLE : INDY_RETRY;
}

static void ranked_start(void) {
    static const uint8_t lap_targets[] = {16, 11, 21};
    roll_profile = &ranked_roll;
    indy_race_start(&native_race, native_options.rain, roll_profile->start);
    native_race.rolling_coast = 1;
    indy_grid_start(&native_grid, native_trial_result.rank);
    native_ranked_mode = 1;
    native_ranked_target = lap_targets[native_options.difficulty];
    native_roll = roll_profile->periods;
    go_frames = 0;
    native_damage = 0;
    native_timed_out = native_finished = native_finish_frames = 0;
    native_cockpit = 0;
    native_gear = 3;
    native_ranked_clock = RANKED_CLOCK_START;
    native_ranked_elapsed = 0;
    native_steps = native_frames = native_render_peak = 0;
    native_audio_publish_line = 0;
    native_screen = INDY_RACING;
    indy_audio_event(INDY_SFX_ROLL);
}

static void rolling_step(unsigned keys) {
    unsigned remaining = native_roll;
    int steering = !!(keys & INDY_RIGHT) - !!(keys & INDY_LEFT);
    native_race.distance += roll_profile->advance;
    if (--native_roll == 0) {
        native_race.distance = roll_profile->line;
        go_frames = 12;
        if (roll_profile->neutral_speed && !(keys & INDY_ACCELERATE)) {
            native_race.speed_q8 = roll_profile->neutral_speed * 256;
            native_race.coast_frames = UINT8_MAX;
        }
    }
    native_race.lateral_q4 = remaining % 6 == 0 && native_roll ? (int16_t)(steering * 20 * 16) : 0;

    /* Leave the introductory sentence time to finish before READY. */
    unsigned elapsed = roll_profile->periods - native_roll;
    if (elapsed == roll_profile->ready_cue) indy_audio_event(INDY_SFX_READY);
    if (elapsed == roll_profile->go_cue) indy_audio_event(INDY_SFX_GO);
}

static void introduction_step(unsigned age) {
    /* Published frames of the 83:6AAB sequence in the AT reference,
     * counted from transmission confirmation. */
    static const uint16_t scroll[] = {
        191, 200, 209, 218, 242, 256, 269, 281, 293, 305, 316, 325,
        334, 343, 352, 361, 370, 379, 401, 413, 424, 436, 447, 459,
        471, 483, 492, 501, 510, 519, 528, 537, 545, 554
    };
    unsigned visual_age = age + native_manual;
    if (native_intro_page < sizeof scroll / sizeof scroll[0] && visual_age == scroll[native_intro_page])
        ++native_intro_page;
    if (age == (native_manual ? 43 : 44))
        indy_audio_event(native_manual ? INDY_SFX_MANUAL : INDY_SFX_AUTO);
    if (age == (native_manual ? 105 : 118)) {
        indy_audio_event(INDY_SFX_LADIES);
    }
    if (age == (native_manual ? 238 : 239)) indy_audio_event(INDY_SFX_GENTLEMEN);
    if (age == (native_manual ? 398 : 400)) {
        indy_audio_event(INDY_SFX_ENGINES);
    }
    if (age == (native_manual ? 562 : 563)) trial_start(0);
}

#ifdef INDY_ORDERED_MIXER
enum { RAIL_RECOVERY_STOP = 386, RAIL_RECOVERY_RESTART = 678 };

static int ranked_rail_recovery(unsigned keys) {
    if (native_race.rail_recovery) {
        unsigned remaining = --native_race.rail_recovery;
        if (remaining == INDY_PIT_PERIODS - RAIL_RECOVERY_STOP) native_race.speed_q8 = 0;
        if (remaining == INDY_PIT_PERIODS - RAIL_RECOVERY_RESTART) {
            native_race.speed_q8 = 160 * 256;
            native_gear = 3;
            native_race.steering_left = native_race.steering_right = 0;
            native_race.steering_pose = 0;
            native_grid.traffic_ea = 2;
        }
        return remaining != 0;
    }

    /* 80:488D calls 81:75C4 before moving the player. The accepted
     * path at 4892 clears damage and enters mode 03. */
    if ((keys & (INDY_RIGHT | INDY_ACCELERATE)) != INDY_RIGHT || native_damage < 31)
        return 0;
    unsigned page = native_race.distance >> 8 & 0xff;
    if (native_race.wall_hold || native_race.rival_hold || !native_race.speed_q8 ||
        native_race.lateral_q4 < 0 ||
        (page - 5 > 0x1e && page - 0x80 > 0x1e)) return 0;

    native_race.rail_recovery = INDY_PIT_PERIODS;
    native_race.brake_hold = 0;
    native_damage = 0;
    return 1;
}
#endif

#ifdef INDY_SCHEDULED_THROTTLE
/* 80:547B checks slot zero inside the crash draw and 5482 rearms it for
 * one tick. The slot shares the service phase of the ranked draw timer. */
static __attribute__((noinline)) int ranked_wall_draw(unsigned draw_cycle, unsigned mode, int pcm) {
    unsigned check = native_race.wall_check_in;
    if (draw_cycle) check = draw_cycle + indy_wall_draw_cycles(mode, pcm) - (pcm ? 11000 : 2000);
    unsigned period = pcm ? TRAFFIC_PCM_TICK : TRAFFIC_BIOS_TICK;
    unsigned next_tick = native_grid.traffic_timer.tick_in;
    unsigned tick = next_tick > period - TRAFFIC_VIDEO_CYCLES ? next_tick + TRAFFIC_VIDEO_CYCLES - period : 0;
    if (check && check <= TRAFFIC_VIDEO_CYCLES) {
        native_race.wall_check_in = 0;
        native_race.wall_pose_ready = 1;
        int ready = native_race.wall_slot_ready || (tick && tick <= check);
        native_race.wall_slot_ready = tick > check;
        return ready;
    }
    native_race.wall_check_in = check ? check - TRAFFIC_VIDEO_CYCLES : 0;
    native_race.wall_slot_ready |= tick != 0;
    return 0;
}

/* Catch-up replays this path up to seven times before the sound latch. */
__attribute__((noinline))
#endif
static void ranked_step(unsigned keys, unsigned limit, unsigned gear_limit, unsigned clock, int pcm_active) {
    unsigned previous = native_race.distance;
    int previous_lateral = native_race.lateral_q4;
    unsigned rolling = native_roll;
    unsigned phase_brake = 0;
#ifdef INDY_SCHEDULED_MOTION
    indy_traffic_window_t window;
#endif
    if (rolling) {
#ifdef INDY_ORDERED_MIXER
        unsigned passes = indy_grid_roll_clock(&native_grid, clock, pcm_active);
#elif defined(INDY_ORDERED_TRAFFIC)
        indy_grid_roll_clock(&native_grid, clock, pcm_active);
#endif
        rolling_step(keys);
#ifdef INDY_ORDERED_MIXER
        indy_grid_road_advance(&native_grid, passes + (native_race.distance >> 8) - (previous >> 8));
#endif
        if (!native_roll) indy_grid_cross_line(&native_grid);
    } else {
        unsigned wall_before = native_race.wall_hold;
        int full_stop_before = native_race.rival_impact == INDY_IMPACT_STOP;
        unsigned amount = TRIAL_CLOCK_MOVE;
        if (wall_before || full_stop_before)
            amount = TRIAL_CLOCK_STOP;
        else if (native_race.rival_hold)
            amount = native_race.rival_impact == INDY_IMPACT_SHORT ? 47 : 34;
        if (native_damage >= 32 && limit > 160) limit = 160;
        int recovering = 0;
#ifdef INDY_ORDERED_MIXER
        unsigned old_brake = native_race.brake_frames;
        unsigned old_speed = native_race.speed_q8;
#ifdef INDY_STORED_CONTACTS
        recovering = native_race.camera_hold || ranked_rail_recovery(keys);
#else
        recovering = ranked_rail_recovery(keys);
#endif
#endif
#ifdef INDY_SCHEDULED_MOTION
        int traffic_mode = native_race.wall_hold || native_race.rival_hold ? INDY_TRAFFIC_IMPACT : INDY_TRAFFIC_NORMAL;
#ifdef INDY_SCHEDULED_THROTTLE
        unsigned restart_pass = 0;
        if (!old_speed && !native_race.brake_hold &&
            (keys & (INDY_ACCELERATE | INDY_BRAKE)) == INDY_ACCELERATE)
            restart_pass = 1 + ((255 - native_race.throttle_phase) >> 5);
        if (wall_before)
            traffic_mode = INDY_TRAFFIC_WALL + (indy_bend_at(assets + INDY_COURSE, previous) >> 1);
        else if (native_race.camera_hold && !pcm_active) traffic_mode = INDY_TRAFFIC_CAMERA;
#endif
        window = indy_traffic_schedule(&native_grid.traffic_timer, native_race.speed_q8 >> 8,
                                       native_damage >= 32, pcm_active, 0, traffic_mode,
                                       native_cockpit ? INDY_TRAFFIC_COCKPIT : INDY_TRAFFIC_CHASE);
        unsigned motion_passes = window.before_rear + window.after_rear + window.after_draw;
        indy_profile_ranked(INDY_PROFILE_MOTION_PASSES, motion_passes);
#endif
#ifdef INDY_SCHEDULED_THROTTLE
        int wall_advanced = wall_before && ranked_wall_draw(window.draw_cycle, traffic_mode, pcm_active);
        recovering |= wall_before && !wall_advanced;
#endif
        if (!recovering)
            indy_race_step(&native_race, keys, limit, gear_limit, assets + INDY_COURSE,
                           &native_grid, pcm_active, native_damage
#ifdef INDY_SCHEDULED_MOTION
                           , motion_passes
#endif
#ifdef INDY_SCHEDULED_THROTTLE
                           , native_car + 1, window.steer_ready
#endif
                           );
#ifdef INDY_SCHEDULED_THROTTLE
        if (native_race.speed_q8 && restart_pass <= motion_passes)
            window.restart_pass = (uint8_t)restart_pass;
        if (native_manual && (wall_before || full_stop_before) && !native_race.wall_hold && !native_race.rival_hold)
            native_gear = 1;
#endif
#ifdef INDY_ORDERED_MIXER
        phase_brake = (keys & INDY_BRAKE) && old_brake == 4 && !native_race.brake_frames &&
                      !native_race.wall_hold && native_race.speed_q8 < old_speed;
#endif
        if (!wall_before && native_race.wall_hold && native_damage < 32) native_damage += 3;
        native_ranked_elapsed += amount;
        if (native_ranked_clock <= amount) native_ranked_clock = 0;
        else native_ranked_clock -= amount;
        unsigned lap = native_race.distance >> 16;
        unsigned target = native_ranked_target;
        /* 80:4E36 enters FINISH with D1 intact. 80:5031 displays that place. */
        if (lap >= target) {
            finish_race();
        }
        else if (!native_ranked_clock) {
            native_timed_out = 1;
            finish_race();
            indy_audio_event(INDY_SFX_WALL);
        } else if (lap != (previous >> 16) && (lap & 3) == 0 && lap + 1 < target) {
            native_ranked_clock += RANKED_CLOCK_BONUS;
            indy_audio_event(INDY_SFX_BONUS);
        }
#ifdef INDY_SCHEDULED_THROTTLE
        if (wall_advanced && native_race.wall_hold == INDY_WALL_DRAW_CUE)
#else
        if (native_race.wall_hold == INDY_WALL_HOLD - INDY_WALL_CUE_DELAY)
#endif
            indy_audio_event(INDY_SFX_WALL);
    }
    unsigned prior_hold = native_race.rival_hold;
    if (!native_finished && !rolling) {
        indy_profile_ranked(INDY_PROFILE_PLAYER_READY, native_race.distance);
        indy_grid_step(&native_grid, &native_race, previous,
                       native_damage >= 32, native_manual, clock, pcm_active,
                       native_cockpit, previous_lateral, phase_brake
#ifdef INDY_SCHEDULED_MOTION
                       , &window
#endif
                       );
    }
    if (!prior_hold && native_race.rival_hold) {
#ifdef INDY_ORDERED_MIXER
        /* A new impact mode replaces the rail recovery countdown. */
        native_race.rail_recovery = 0;
#endif
#ifdef INDY_STORED_CONTACTS
        native_race.camera_hold = 0;
#endif
        unsigned damage = native_race.rival_impact == INDY_IMPACT_STOP ? 3 : 1;
        if (native_damage < (damage == 1 ? UINT8_MAX : 32)) native_damage += damage;
        if (native_damage >= 32 && native_race.speed_q8 > 160 * 256)
            native_race.speed_q8 = 160 * 256;
    }
}

#ifdef INDY_STORED_CONTACTS
static void ranked_camera_switch(void) {
    /* 81:72A0 accepts the switch only when RCD is zero. Modes 01
     * and 02 then pause the player while the ranked field continues. */
    if (native_race.camera_hold || native_race.wall_hold ||
        native_race.rail_recovery || native_race.rival_hold) return;
    native_cockpit ^= 1;
    native_race.camera_hold = RANKED_CAMERA_HOLD;
}
#endif

static unsigned race_banner(void) {
    if (native_roll) {
        unsigned elapsed = roll_profile->periods - native_roll;
        if (elapsed >= roll_profile->go_cue) return INDY_BANNER_GO;
        if (elapsed >= roll_profile->ready_cue) return INDY_BANNER_READY;
        if (elapsed >= roll_profile->banner_start) return INDY_BANNER_ROLLING;
    }
    if (go_frames) return INDY_BANNER_GO;
    if (native_finished && native_timed_out) return INDY_BANNER_TIMEOUT;
    if (!native_finish_frames) return INDY_BANNER_NONE;
    if (native_finish_frames > INDY_FINISH_DELAY) return INDY_BANNER_NONE;
    return INDY_BANNER_FINISH;
}

static unsigned winner_pose(unsigned age) {
    if (age < 51) return 10;
    if (age >= WINNER_CONFETTI_PERIODS) return 0;
    return 9 - (age - 51) / 6;
}

static unsigned retirement_pose(void) {
    unsigned age = INDY_TIMEOUT_BANNER - native_finish_frames;
    if (age < 7) return 0;
    static const uint8_t starts[] = {7, 8, 16, 24, 32, 40, 48, 56, 65, 73};
    unsigned pose = 0;
    while (pose + 1 < sizeof starts && age >= starts[pose + 1]) ++pose;
    return 11 - pose;
}

static int options_step(unsigned pressed) {
    unsigned vertical = pressed & (INDY_VIEW | INDY_DOWN);
    unsigned horizontal = pressed & (INDY_LEFT | INDY_RIGHT);
    int moved = vertical == INDY_VIEW || vertical == INDY_DOWN;
    if (moved) native_options.row = (native_options.row + (vertical == INDY_VIEW ? 3 : 1)) & 3;
    unsigned row = native_options.row;
    if (horizontal == INDY_LEFT || horizontal == INDY_RIGHT) {
        int left = horizontal == INDY_LEFT;
        switch (row) {
        case INDY_OPTION_DIFFICULTY:
            native_options.difficulty = (uint8_t)((native_options.difficulty + (left ? 1 : 2)) % 3);
            break;
        case INDY_OPTION_SOUND:
            native_options.sound = (uint8_t)((native_options.sound + (left ? 4 : 1)) % 5);
            break;
        case INDY_OPTION_WEATHER:
            native_options.rain ^= 1;
            break;
        }
        moved |= row != INDY_OPTION_EXIT;
    }
    if ((pressed & INDY_BRAKE) ||
        (row == INDY_OPTION_EXIT && (pressed & INDY_ACCELERATE))) {
        indy_audio_event(INDY_SFX_CONFIRM);
        native_screen = INDY_TITLE;
    } else if (row == INDY_OPTION_SOUND && (pressed & INDY_ACCELERATE)) {
        /* The cartridge's SFX 1 points to the same stream as ID 02. */
        static const uint8_t tracks[] = {2, 3, 4, 5, 0x1c};
        indy_audio_event(tracks[native_options.sound]);
    }
    return moved;
}

void play(void) {
    indy_display_init(assets);
    indy_text_init();
    /* Use the current VBlank if there's time to draw and arm the audio clock. */
    while (IO16(0x04000006) >= 208) {}
    while (IO16(0x04000006) < 160) {}
    native_screen = INDY_STARTUP;
    indy_audio_screen(native_screen);
    indy_engine_init(assets);
    IO16(0x0400010e) = 0x84; /* cascade timers 2 and 3 into a cycle counter */
    IO16(0x0400010a) = 0x80;
    indy_menu_show(native_screen, 0, 0, 0, &native_options, 0, 0);
    uint32_t previous_frame = 0;
    unsigned previous = INDY_KEY_MASK;
    unsigned results_wait = 0;
    unsigned shown_banner = INDY_BANNER_NONE;
    int driving = 0;
    unsigned introduction_age = 0;
    unsigned transmission_voice = 0;
    unsigned startup_age = 0, startup_phase = 0;
    unsigned setup_age = 0;
    unsigned winner_age = 0;
    unsigned pause_choice = PAUSE_CONTINUE;
    for (;;) {
#ifdef INDY_ORDERED_MIXER
        uint32_t frame = wait_for_race_frame(previous_frame);
        uint32_t now = clock_read();
#else
        /* VBlankIntrWait sleeps between display edges. Timer 1 still feeds
         * the audio FIFO while the BIOS waits for the VBlank IRQ flag. */
        __asm__ volatile("swi 0x05" ::: "r0", "r1", "r2", "r3", "cc", "memory");
        uint32_t now = clock_read();
        uint32_t frame = indy_vblank_frame;
#endif
        unsigned elapsed_frames = frame - previous_frame;
        previous_frame = frame;
        unsigned keys = indy_vblank_samples[frame % INDY_FRAME_HISTORY] & INDY_KEY_MASK;
        unsigned pressed = keys & ~previous;
        previous = keys;
        unsigned screen = native_screen, car = native_car, manual = native_manual;
        unsigned old_choice = native_title_choice;
        unsigned old_retry = native_retry_no;
        unsigned old_intro = native_intro_page;
        unsigned change = pressed & (INDY_LEFT | INDY_RIGHT);
        int moved_options = 0;
        int changed_startup = 0;
        int changed_winner = 0;
        int moved_pause = 0;
        int restarting = 0;
        unsigned old_setup_phase = screen == INDY_CARS ? (setup_age + 11) / 12 : setup_age / 12 % 21;
        switch (screen) {
        case INDY_STARTUP:
            startup_age += elapsed_frames;
            if ((pressed & INDY_ACCELERATE) || startup_age >= STARTUP_PERIODS)
                native_screen = INDY_TITLE;
            else {
                unsigned next_phase = startup_phase;
                while (next_phase + 1 < INDY_STARTUP_PHASES &&
                       startup_age >= startup_phase_at[next_phase + 1])
                    ++next_phase;
                if (startup_phase < STARTUP_STADIUM_CUE_PHASE && next_phase >= STARTUP_STADIUM_CUE_PHASE)
                    indy_audio_event(INDY_SFX_STARTUP);
                else if (startup_phase < STARTUP_LOGO_CUE_PHASE && next_phase >= STARTUP_LOGO_CUE_PHASE)
                    indy_audio_event(INDY_SFX_BONUS);
                changed_startup = startup_phase != next_phase;
                startup_phase = next_phase;
            }
            break;
        case INDY_TITLE:
            if (pressed & INDY_VIEW) native_title_choice = 0;
            if (pressed & INDY_DOWN) native_title_choice = 1;
            if (pressed & INDY_ACCELERATE) {
                native_options.row = INDY_OPTION_DIFFICULTY;
                native_screen = native_title_choice ? INDY_OPTIONS : INDY_CARS;
            }
            break;
        case INDY_OPTIONS:
            moved_options = options_step(pressed);
            break;
        case INDY_CARS:
            if (change == INDY_LEFT) native_car = car ? car - 1 : 4;
            if (change == INDY_RIGHT) native_car = car < 4 ? car + 1 : 0;
            if (car != native_car) setup_age = 48;
            else if (setup_age) --setup_age;
            if (pressed & INDY_BRAKE) native_screen = INDY_TITLE;
            else if (pressed & INDY_ACCELERATE) {
                transmission_voice = 37;
                native_screen = INDY_TRANSMISSION;
            }
            break;
        case INDY_TRANSMISSION:
            ++setup_age;
            if (change == INDY_LEFT) native_manual = 0;
            if (change == INDY_RIGHT) native_manual = 1;
            if (pressed & INDY_BRAKE) {
                transmission_voice = 0;
                native_screen = INDY_CARS;
            }
            else if (pressed & INDY_ACCELERATE) {
                transmission_voice = 0;
                introduction_age = native_intro_page = 0;
                native_screen = INDY_INTRO;
            } else if (transmission_voice && --transmission_voice == 0)
                indy_audio_event(INDY_SFX_TRANSMISSION);
            break;
        case INDY_INTRO:
            if (pressed & INDY_BRAKE) native_screen = INDY_TRANSMISSION;
            else introduction_step(++introduction_age);
            break;
        case INDY_RACING:
            if (pressed & INDY_START) {
                pause_choice = PAUSE_CONTINUE;
                native_screen = INDY_PAUSED;
            }
            else if (native_finished) {
                if (!native_finish_frames) {
                    if (results_wait) {
                        if (--results_wait == 0)
                            native_screen = native_ranked_mode ? INDY_STANDINGS : INDY_RESULTS;
                        else if (native_ranked_mode && results_wait == INDY_RESULTS_DELAY) {
                            if (!native_timed_out && native_grid.place == 1) {
                                results_wait = 0;
                                winner_age = 0;
                                native_screen = INDY_WINNER;
                            } else {
                                indy_audio_event(INDY_SFX_CONFIRM);
                            }
                        }
                    } else if (!(keys & INDY_ACCELERATE)) {
                        results_wait = native_timed_out ? INDY_TIMEOUT_RESULTS :
                                       native_ranked_mode ? RANKED_RESULTS_PERIODS : INDY_RESULTS_DELAY;
                        indy_audio_event(INDY_SFX_CONFIRM);
                    }
                }
            }
            break;
        case INDY_WINNER: {
            unsigned old_age = winner_age;
            winner_age += elapsed_frames;
            if (old_age < WINNER_CONFETTI_PERIODS && winner_age >= WINNER_CONFETTI_PERIODS)
                indy_audio_event(INDY_SFX_CONFIRM);
            if (winner_age >= WINNER_PERIODS) native_screen = INDY_STANDINGS;
            changed_winner = winner_pose(old_age) != winner_pose(winner_age);
            break;
        }
        case INDY_RESULTS:
            if (pressed & INDY_BRAKE) {
                results_wait = 0;
                native_screen = INDY_TITLE;
            } else if (results_wait) {
#ifdef INDY_ORDERED_MIXER
                /* The cartridge starts the grid loop during the last 15
                 * periods of the results transition on the reference route. */
                if (results_wait <= 15) {
                    uint32_t sample = indy_vblank_samples[frame % INDY_FRAME_HISTORY];
                    if (results_wait == 15) {
                        native_grid.traffic_ea = 2;
#ifdef INDY_SCHEDULED_THROTTLE
                        /* 80:41ED -> 5A16 rearms slot two on entry to the
                         * grid. Keep the shared tick phase and replace the
                         * remaining qualification draw and rear checks. */
                        native_grid.traffic_timer.rearm_in = 74353;
                        native_grid.traffic_timer.draw_in = 0;
                        native_grid.traffic_timer.rear_in = 0;
                        native_grid.traffic_timer.ready_in = 0;
#endif
                    }
                    indy_grid_roll_clock(&native_grid, sample >> 16, !!(sample & INDY_FRAME_PCM_ACTIVE));
                }
#endif
                if (--results_wait == 0) ranked_start();
            } else if (pressed & INDY_ACCELERATE) {
                indy_audio_event(INDY_SFX_CONFIRM);
                if (native_trial_result.rank <= 33) results_wait = INDY_RESULTS_DELAY;
                else native_screen = INDY_TITLE;
            }
            break;
        case INDY_STANDINGS:
            if (results_wait) {
                if (--results_wait == 0) standings_exit();
            } else if (pressed & INDY_ACCELERATE) {
                indy_audio_event(INDY_SFX_CONFIRM);
                if (native_timed_out) standings_exit();
                else results_wait = INDY_RESULTS_DELAY;
            } else if (pressed & INDY_BRAKE) {
                indy_audio_event(INDY_SFX_CONFIRM);
                standings_exit();
                native_screen = INDY_TITLE;
            }
            break;
        case INDY_RETRY:
            if (results_wait) {
                if (--results_wait == 0) {
                    if (native_retry_no) native_screen = INDY_TITLE;
                    else {
                        native_options.difficulty = INDY_HARD;
                        trial_start(1);
                    }
                }
            } else if (pressed & INDY_BRAKE) {
                indy_audio_event(INDY_SFX_CONFIRM);
                native_screen = INDY_TITLE;
            } else {
                if (pressed & INDY_VIEW) native_retry_no = 0;
                if (pressed & INDY_DOWN) native_retry_no = 1;
                if (pressed & INDY_ACCELERATE) {
                    indy_audio_event(INDY_SFX_CONFIRM);
                    results_wait = native_retry_no ? RETRY_NO_DELAY : RETRY_YES_DELAY;
                }
            }
            break;
        case INDY_PAUSED:
            if (pressed & INDY_START) native_screen = INDY_RACING;
            else if (pressed & INDY_ACCELERATE) {
                if (pause_choice == PAUSE_EXIT) native_screen = INDY_TITLE;
                else if (pause_choice == PAUSE_CONTINUE) native_screen = INDY_RACING;
                else {
                    /* 80:46A0 returns to qualifying even from the ranked race. */
                    trial_start(1);
                    restarting = 1;
                }
            } else {
                unsigned vertical = pressed & (INDY_VIEW | INDY_DOWN);
                moved_pause = vertical == INDY_VIEW || vertical == INDY_DOWN;
                if (moved_pause)
                    pause_choice = (pause_choice + (vertical == INDY_VIEW ? PAUSE_ITEMS - 1 : 1)) % PAUSE_ITEMS;
            }
            break;
        }
        if (native_screen == INDY_RACING && (screen == INDY_INTRO || screen == INDY_RETRY || restarting)) {
            results_wait = 0;
            driving = 0;
        }
        unsigned limit = assets[INDY_CAR_LIMIT + native_car];
        int changed_choice = screen == native_screen &&
                             (moved_options || old_choice != native_title_choice || old_retry != native_retry_no);
        int changed_intro = screen == INDY_INTRO && old_intro != native_intro_page;
        int changed_car = car != native_car || manual != native_manual;
        if (screen != native_screen) setup_age = 0;
        unsigned setup_phase = native_screen == INDY_CARS ? (setup_age + 11) / 12 : setup_age / 12 % 21;
        int changed_setup = (screen == INDY_CARS || screen == INDY_TRANSMISSION) &&
                            setup_phase != old_setup_phase;
        indy_audio_screen(native_screen);
        if (screen != native_screen && native_screen == INDY_PAUSED)
            indy_audio_event(INDY_SFX_PAUSE);
        else if (screen != native_screen &&
                 (native_screen == INDY_INTRO || (screen == INDY_CARS && native_screen == INDY_TRANSMISSION)))
            indy_audio_event(INDY_SFX_MOVE);
        else if (screen <= INDY_TRANSMISSION && screen != native_screen)
            indy_audio_event(INDY_SFX_CONFIRM);
        else if (changed_car || moved_pause || (changed_choice && !(pressed & INDY_ACCELERATE)))
            indy_audio_event(INDY_SFX_MOVE);
        if (native_screen != INDY_RACING) {
            indy_engine_speed(0, 0, 0);
            publish_audio(&native_menu_audio_publish_line);
            if (screen != native_screen && (screen == INDY_PAUSED || native_screen == INDY_PAUSED)) {
                int paused = native_screen == INDY_PAUSED;
                indy_race_pause_overlay(paused);
                indy_pause_hud(paused, pause_choice);
            } else if (moved_pause) {
                indy_pause_hud(1, pause_choice);
            }
            if (native_screen != INDY_PAUSED) indy_menu_publish();
            if (screen == INDY_RACING || screen == INDY_PAUSED) indy_race_pause();
#ifdef INDY_SCHEDULED_THROTTLE
            /* The BIOS keeps ticking in qualifying results. Once the grid
             * loop starts it advances the same timer in the case above. */
            if (native_screen == INDY_RESULTS && (!results_wait || results_wait >= 15)) {
                uint32_t sample = indy_vblank_samples[frame % INDY_FRAME_HISTORY];
                indy_traffic_idle(&native_grid.traffic_timer, !!(sample & INDY_FRAME_PCM_ACTIVE));
            }
#endif
            if (indy_prepare_race_view(assets)) indy_prepare_wall_crash();
            uint32_t cycles = clock_read() - now;
            if (cycles > native_menu_peak) native_menu_peak = cycles;
            if (native_screen != INDY_PAUSED &&
                (screen != native_screen || changed_car || changed_choice || changed_intro || changed_setup || changed_winner)) {
                if (native_screen == INDY_RESULTS) {
                    const uint16_t *times = (const uint16_t *)(assets + INDY_TRIAL_TIMES);
                    indy_trial_rank(&native_trial_result, native_trial_clock / TRIAL_TICK_UNITS,
                                    times, native_steps);
                }
                if (native_screen == INDY_STANDINGS && screen != native_screen) {
                    native_standings.ticks = (uint16_t)(native_ranked_elapsed / TRIAL_TICK_UNITS);
                    native_standings.place = native_grid.place;
                    native_standings.retired = native_timed_out;
                    indy_ranked_podium(&native_standings, native_ranked_target,
                                       (native_race.distance >> 6) % 6, assets + INDY_STANDINGS_STEPS,
                                       native_grid.traffic_random);
                }
                unsigned choice = native_title_choice;
                if (native_screen == INDY_RETRY) choice = native_retry_no;
                if (native_screen == INDY_INTRO) choice = native_intro_page;
                if (native_screen == INDY_WINNER) choice = winner_pose(winner_age);
                if (native_screen == INDY_CARS || native_screen == INDY_TRANSMISSION) choice = setup_phase;
                indy_menu_show(native_screen, native_car, native_manual, choice,
                               &native_options, &native_trial_result, &native_standings);
            } else if (changed_startup) {
                indy_startup_animate(startup_phase);
            }
            cycles = clock_read() - now;
            if (cycles > native_menu_stage_peak) native_menu_stage_peak = cycles;
            continue;
        }
        /* The resume frame shows the frozen race. A new race starts with
         * one entry step. Otherwise retain one older sample for input edges. */
        unsigned steps = screen == INDY_RACING ? elapsed_frames : screen != INDY_PAUSED || restarting;
        if (steps >= INDY_FRAME_HISTORY) steps = INDY_FRAME_HISTORY - 1;
#ifdef INDY_ORDERED_MIXER
        indy_trial_clock_step_t trial_clock_steps[INDY_FRAME_HISTORY - 1];
        unsigned trial_clock_count = 0;
#endif
        for (uint32_t tick = frame - steps + 1; tick != frame + 1; ++tick) {
            uint32_t sample = indy_vblank_samples[tick % INDY_FRAME_HISTORY];
            unsigned held = sample & INDY_KEY_MASK;
            if (screen == INDY_RACING && !native_finished) {
                unsigned edges = held & ~indy_vblank_samples[(tick - 1) % INDY_FRAME_HISTORY];
                if (edges & INDY_VIEW) {
#ifdef INDY_STORED_CONTACTS
                    if (native_ranked_mode && !native_roll) ranked_camera_switch();
                    else
#endif
                        native_cockpit ^= 1;
                }
                unsigned shift = manual && !native_roll ? edges & (INDY_SHIFT_UP | INDY_SHIFT_DOWN) : 0;
#ifdef INDY_ORDERED_MIXER
                if (native_race.rail_recovery) shift = 0;
#endif
                if (shift == INDY_SHIFT_UP && native_gear < 6) ++native_gear;
                if (shift == INDY_SHIFT_DOWN && native_gear > 1) --native_gear;
            }
            unsigned gear_limit = manual ? assets[INDY_GEAR_LIMIT + native_gear] : 0;
            driving |= (held & (INDY_ACCELERATE | INDY_BRAKE | INDY_LEFT | INDY_RIGHT)) != 0;
            if (go_frames) --go_frames;
#ifdef INDY_ORDERED_MIXER
            indy_trial_clock_step_t *trial_clock = 0;
            unsigned previous_page = native_race.distance >> 8;
            unsigned previous_brake = native_race.brake_frames;
            if (!native_finished && !native_ranked_mode && screen == INDY_RACING) {
                trial_clock = &trial_clock_steps[trial_clock_count++];
                *trial_clock = (indy_trial_clock_step_t){
                    .clock = sample >> 16,
                    .speed = native_race.speed_q8 >> 8,
                    .rolling = native_roll != 0,
                    .wall_hold = native_race.wall_hold,
                    .pcm = !!(sample & INDY_FRAME_PCM_ACTIVE),
                };
            }
#endif
            if (native_finished) {
                if (native_finish_frames && --native_finish_frames == 0 && native_timed_out)
                    native_race.speed_q8 = 0; /* 80:57E0–57ED stops the car on the final pose. */
                if (native_ranked_mode && !native_timed_out && !results_wait) {
                    unsigned amount = TRIAL_CLOCK_MOVE;
                    native_ranked_clock = native_ranked_clock > amount ? native_ranked_clock - amount : 0;
                }
            } else if (native_ranked_mode) {
                if (screen == INDY_RACING) {
                    indy_profile_ranked(INDY_PROFILE_INPUT, sample & 0xffff);
                    ranked_step(held, limit, gear_limit, sample >> 16, !!(sample & INDY_FRAME_PCM_ACTIVE));
                    indy_profile_ranked(INDY_PROFILE_RACE_READY, native_race.distance);
                }
            } else if (native_roll) {
                if (screen == INDY_RACING) {
                    rolling_step(held);
                    native_race.rival_distance = native_race.distance + (native_roll ? 4096 : roll_profile->rival_gap);
                    if (!native_roll) driving = 1;
                }
            } else if (driving) {
                unsigned stopped = native_race.wall_hold;
#ifdef INDY_ORDERED_MIXER
                unsigned old_speed = native_race.speed_q8;
                unsigned old_lap = native_race.distance >> 16;
#endif
                indy_race_step(&native_race, held, limit, gear_limit, assets + INDY_COURSE, 0, 0, 0
#ifdef INDY_SCHEDULED_MOTION
                               , 0
#endif
#ifdef INDY_SCHEDULED_THROTTLE
                               , 0, 0
#endif
                               );
#ifdef INDY_ORDERED_MIXER
                /* 81:7851 runs when acceleration restarts from zero.
                 * 81:7597 calls 73CB on lap wraps after the opening lap. */
                if (trial_clock && !old_speed && native_race.speed_q8) trial_clock->reset_direction = 2;
                unsigned lap = native_race.distance >> 16;
                if (trial_clock && lap > 1 && lap != old_lap) trial_clock->reset_direction = 4;
#endif
                ++native_elapsed;
                /* An original wall hold advances 36 trial ticks in 141
                 * periods. Normal driving advances one tick every three. */
                native_trial_clock += stopped ? TRIAL_CLOCK_STOP : TRIAL_CLOCK_MOVE;
                if (native_race.wall_hold == INDY_WALL_HOLD - INDY_WALL_CUE_DELAY)
                    indy_audio_event(INDY_SFX_WALL);
                if ((native_race.distance >> 16) + 1 >= INDY_TRIAL_TARGET) finish_race();
            }
#ifdef INDY_ORDERED_MIXER
            if (trial_clock) {
                trial_clock->phase_fast = (trial_clock->rolling || native_race.speed_q8 >= 128 * 256) &&
                                          !native_race.wall_hold && !native_race.rival_hold;
                unsigned phase_brake = (held & INDY_BRAKE) && previous_brake == 4 && !native_race.brake_frames &&
                                       !native_race.wall_hold && (native_race.speed_q8 >> 8) < trial_clock->speed;
                trial_clock->phase_extra = (uint8_t)((native_race.distance >> 8) - previous_page + phase_brake);
            }
#endif
#ifdef INDY_STORED_CONTACTS
            if (native_race.camera_hold) --native_race.camera_hold;
            else
#endif
#ifdef INDY_ORDERED_MIXER
                if (!native_race.rail_recovery)
#endif
                if (!native_roll && !native_finished) indy_steering_pose_step(&native_race, held);
            ++native_steps;
        }
        unsigned speed = native_race.speed_q8 >> 8;
        int silent_engine = native_roll || (native_finished && (native_timed_out || results_wait));
        if (!native_manual && !native_roll) native_gear = assets[INDY_AUTO_GEAR + speed];
#ifdef INDY_ORDERED_MIXER
        silent_engine |= native_race.rail_recovery != 0;
#endif
        indy_engine_speed(silent_engine ? 0 : speed, native_gear,
                          !native_finished && native_race.rival_impact == INDY_IMPACT_SHORT);
        /* The sound command is latched at line 192, earlier than the
         * deadline for graphics writes at the start of the visible frame. */
        publish_audio(&native_audio_publish_line);
        if (native_ranked_mode) indy_profile_ranked(INDY_PROFILE_AUDIO, IO16(0x04000006));

        if (screen == INDY_PAUSED) {
            indy_race_pause_overlay(0);
            indy_pause_hud(0, pause_choice);
        }
        if (screen != INDY_RACING && (screen != INDY_PAUSED || restarting)) {
            indy_race_show(native_race.rain);
            if (!native_ranked_mode) indy_grid_hud(0, 0);
        }
#ifndef INDY_STORED_CONTACTS
        if (native_ranked_mode && !native_roll && !native_finished && steps)
            indy_grid_project(&native_grid, native_race.distance);
#endif
        unsigned road_phase = (native_race.distance >> 7) % 3;
#ifdef INDY_ORDERED_MIXER
        road_phase = native_grid.road_phase % 3;
#endif
        unsigned finish_age = 0, finish_overlay = 0;
        if (native_finished) {
            if (native_timed_out) finish_overlay = retirement_pose();
            else {
                finish_age = finish_duration() - native_finish_frames;
                if (native_ranked_mode && native_cockpit &&
                    finish_age >= 5 && finish_age < INDY_FINISH_COCKPIT_ENTRY)
                    finish_overlay = finish_age < 11 ? 12 : 13;
            }
        }
        const indy_grid_t *picture_grid = native_ranked_mode && !native_finished ? &native_grid : 0;
        indy_race_present(&native_race, native_cockpit, picture_grid,
                          road_phase, steps, native_roll || native_finished, finish_overlay
#ifdef INDY_SCHEDULED_MOTION
                          , display_road_distance(steps)
#endif
                          );
#ifdef INDY_STORED_CONTACTS
        native_grid.impact_bounds = 0;
#endif
        if (native_finished && !native_timed_out && !finish_overlay)
            indy_finish_present(&native_race, native_cockpit, road_phase, finish_age, native_ranked_mode);
        unsigned banner = race_banner();
        if (shown_banner != banner) {
            indy_race_banner(banner);
            shown_banner = banner;
        }
        unsigned lap = (native_race.distance >> 16) + (!native_ranked_mode && !native_roll);
        indy_race_hud(speed, lap, native_gear, native_car, native_manual);
        unsigned damage = native_finished ? (native_timed_out ? 32 : 0) : native_damage;
        indy_damage_hud(native_ranked_mode ? damage : 0, (native_race.distance >> 8) & 255);
        if (native_ranked_mode) indy_grid_hud(native_grid.place, ranked_hud_seconds(native_ranked_clock));
        if (native_ranked_mode) indy_profile_ranked(INDY_PROFILE_VIDEO, IO16(0x04000006));
        uint32_t cycles = clock_read() - now;
        if (screen != INDY_RACING && screen != INDY_PAUSED) native_race_entry_cycles = cycles;
        else if (cycles > native_render_peak) native_render_peak = cycles;
        ++native_frames;
#ifdef INDY_ORDERED_MIXER
        /* Qualification only uses this state when it enters ranked racing.
         * Apply sampled steps in order after publishing the current frame. */
        if (trial_clock_count) {
            for (unsigned i = 0; i < trial_clock_count; ++i)
                indy_grid_trial_clock(&native_grid, &trial_clock_steps[i]);
            unsigned complete = clock_read() - now;
            if (complete > native_trial_complete_peak) native_trial_complete_peak = complete;
        }
#endif
    }
}
