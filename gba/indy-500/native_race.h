#ifndef INDY_NATIVE_RACE_H
#define INDY_NATIVE_RACE_H

#include <stdint.h>
#include "native_timeline.h"

enum { INDY_FRAME_CYCLES = 280896, INDY_KEY_MASK = 0x3ff, INDY_FRAME_HISTORY = 8 };
enum { INDY_FRAME_PCM_ACTIVE = 1 << 10 };
enum { INDY_RANKED_MOTION_PASSES = 12 };
extern volatile uint16_t native_traffic_clock;
extern volatile uint32_t indy_vblank_frame;
extern volatile uint32_t indy_vblank_samples[INDY_FRAME_HISTORY];

enum {
    INDY_PROFILE_INPUT, INDY_PROFILE_PLAYER_READY, INDY_PROFILE_BOUNDS,
    INDY_PROFILE_CONTACT, INDY_PROFILE_RACE_READY, INDY_PROFILE_AUDIO, INDY_PROFILE_VIDEO,
    INDY_PROFILE_REAR_SCHEDULE, INDY_PROFILE_DRAW_SCHEDULE, INDY_PROFILE_REAR_CHECK,
    INDY_PROFILE_DRAW_PASSES, INDY_PROFILE_MOTION_PASSES
};
#ifdef INDY_PROFILE_RANKED
void indy_profile_ranked(unsigned stage, uint32_t value);
#else
#define indy_profile_ranked(stage, value) ((void)0)
#endif

typedef struct {
    uint32_t distance;
    uint16_t speed_q8;
    int16_t lateral_q4;
    uint8_t brake_frames;
    uint8_t contact_cooldown;
    uint16_t contacts;
    uint32_t rival_distance;
    uint8_t wall_hold;
    uint8_t curve_frames;
    uint8_t wall_locked;
    uint8_t coast_frames;
    uint8_t rain;
    uint8_t rolling_coast;
    uint8_t rival_hold;
    uint8_t rival_impact;
    uint8_t brake_hold;
    uint8_t steering_left, steering_right;
    int8_t steering_pose;
#ifdef INDY_ORDERED_MIXER
    uint16_t rail_recovery;
#endif
#ifdef INDY_STORED_CONTACTS
    uint8_t camera_hold;
#endif
#ifdef INDY_SCHEDULED_THROTTLE
    uint8_t throttle_phase;
    uint8_t wall_pose_ready, wall_slot_ready;
    uint32_t wall_check_in;
#endif
} indy_race_t;

enum { INDY_MEDIUM, INDY_EASY, INDY_HARD };
enum { INDY_OPTION_DIFFICULTY, INDY_OPTION_SOUND, INDY_OPTION_WEATHER, INDY_OPTION_EXIT };
typedef struct {
    uint8_t row, difficulty, sound, rain;
} indy_options_t;

typedef struct {
    uint16_t player_ticks;
    uint16_t fastest[3];
    uint16_t cutoff_ticks;
    uint8_t rank;
} indy_trial_result_t;

typedef struct {
    uint16_t ticks;
    uint16_t podium[3];
    uint8_t place;
    uint8_t retired;
} indy_standings_t;

enum { INDY_VISIBLE_RIVALS = 3, INDY_EMPTY_RIVAL = -128 };
enum { INDY_RANKED_VIEW_DISTANCE = 0x1200 };
enum {
    INDY_RIVAL_LEVEL_BAND = INDY_RANKED_VIEW_DISTANCE >> 8,
    INDY_RIVAL_BEHIND_BAND
};
typedef struct {
    int16_t gap;
    int8_t lane;
    uint8_t depth_band;
} indy_visible_rival_t;

typedef struct {
    uint32_t position;
    int8_t lane; /* Scaled presentation lane. */
    uint8_t speed;
    uint8_t lane_byte; /* Signed lane byte used by cartridge traffic rules. */
} indy_rival_t;

#ifdef INDY_ORDERED_MIXER
typedef struct {
    uint8_t lateral, curvature, phase, full_size;
    uint8_t edge_x, edge_y;
} indy_collision_view_t;

void indy_collision_road(const uint8_t *data, indy_collision_view_t *view);
enum { INDY_BOUNDS_MISS, INDY_BOUNDS_GLANCE, INDY_BOUNDS_DIRECT };
uint32_t indy_player_bounds(const uint8_t *data, unsigned cockpit, int pose, unsigned lateral);
unsigned indy_bounds_contact(uint32_t player, uint32_t rival);
uint32_t indy_rival_bounds(const uint8_t *data, const indy_collision_view_t *view,
                           unsigned depth, unsigned lane, unsigned type, uint32_t scratch);
#ifdef INDY_STORED_CONTACTS
static inline int indy_rival_can_draw(uint32_t bounds) {
    unsigned width = (uint8_t)(bounds >> 16);
    unsigned height = bounds >> 24;
    return (bounds & 0xffff) && (uint8_t)bounds < 200 && (uint8_t)(bounds >> 8) < 160 &&
           width && width <= 128 && height && height <= 128;
}
#endif
#endif

typedef struct {
    indy_rival_t records[INDY_VISIBLE_RIVALS];
    indy_visible_rival_t visible[INDY_VISIBLE_RIVALS];
    uint16_t traffic_random;
    uint16_t traffic_timer_phase;
    uint8_t place;
    uint8_t hazards_this_lap;
    uint8_t record_review;
    uint8_t front_attempt_this_lap;
    uint8_t traffic_ea;
    uint8_t rear_checks;
    uint8_t deferred_passes;
    uint8_t front_lane_adjustments;
    uint8_t hazard_contact_latched;
#ifdef INDY_ORDERED_MIXER
    uint8_t rear_recovery_checks;
#endif
#ifdef INDY_ORDERED_TRAFFIC
    indy_traffic_timer_t traffic_timer;
#endif
#ifdef INDY_ORDERED_MIXER
    uint32_t rival_bounds[INDY_VISIBLE_RIVALS];
    uint32_t player_bounds;
    uint8_t bounds_contact; /* Match eligible in the current race state. */
    uint8_t bounds_match;   /* First match in the stored rectangles. */
    uint8_t road_phase, bounds_phase;
#ifdef INDY_STORED_CONTACTS
    uint32_t impact_bounds;
    uint8_t impact_slot;
    uint32_t rival_sprite[INDY_VISIBLE_RIVALS], impact_sprite;
#endif
#endif
} indy_grid_t;

enum { INDY_RIVAL_STYLE_COUNT = 3, INDY_RIVAL_SPRITE_FLIP = 0x100 };

enum {
    INDY_ACCELERATE = 1, INDY_BRAKE = 2, INDY_SELECT = 4, INDY_START = 8,
    INDY_LEFT = 0x20, INDY_RIGHT = 0x10, INDY_VIEW = 0x40, INDY_DOWN = 0x80,
    INDY_SHIFT_UP = 0x200, INDY_SHIFT_DOWN = 0x100
};
enum {
    INDY_TITLE, INDY_CARS, INDY_TRANSMISSION, INDY_RACING, INDY_PAUSED, INDY_RESULTS,
    INDY_STANDINGS, INDY_OPTIONS, INDY_RETRY, INDY_INTRO, INDY_STARTUP, INDY_WINNER
};
enum {
    INDY_BANNER_NONE, INDY_BANNER_FINISH, INDY_BANNER_ROLLING, INDY_BANNER_TIMEOUT,
    INDY_BANNER_READY, INDY_BANNER_GO
};
enum {
    INDY_SFX_BUMP = 0x02, INDY_SFX_CONTACT = 0x03, INDY_SFX_WALL = 0x04,
    INDY_SFX_BONUS = 0x05, INDY_SFX_CONFIRM = 0x07,
    INDY_SFX_PAUSE = 0x08, INDY_SFX_MOVE = 0x09, INDY_SFX_TRANSMISSION = 0x0b,
    INDY_SFX_AUTO = 0x0c, INDY_SFX_MANUAL = 0x0d,
    INDY_SFX_LADIES = 0x0e, INDY_SFX_GENTLEMEN = 0x0f, INDY_SFX_ENGINES = 0x10, INDY_SFX_ROLL = 0x11,
    INDY_SFX_READY = 0x12, INDY_SFX_GO = 0x13, INDY_SFX_BRAKE_STOP = 0x1a,
    INDY_SFX_REAR_PASS = 0x1c, INDY_SFX_STARTUP = 0x1e
};
enum { INDY_RIVAL_LANE = 18, INDY_WALL_HOLD = 141, INDY_WALL_CUE_DELAY = 13 };
enum { INDY_TRIAL_CONTACT_COOLDOWN = 45 };
#ifdef INDY_SCHEDULED_THROTTLE
enum { INDY_WALL_DRAW_COUNT = 18, INDY_WALL_DRAW_CUE = 16 };
#endif
enum { INDY_IMPACT_STOP = 2, INDY_IMPACT_SHORT = 6, INDY_IMPACT_LONG = 7 };
enum { INDY_RIVAL_STOP_HOLD = 146 };
enum { INDY_TRIAL_TARGET = 5, INDY_FINISH_DELAY = 120, INDY_FINISH_COCKPIT_ENTRY = 18,
       INDY_RESULTS_DELAY = 75, INDY_WINNER_POSES = 11 };
enum { INDY_ROLL_PERIODS = 199, INDY_ROLL_START = 57414, INDY_RANKED_LINE = 0x10008 };
enum { INDY_TIMEOUT_BANNER = 80, INDY_TIMEOUT_RESULTS = 151 };
enum {
    INDY_COURSE = 32, INDY_ENGINE_WAVE = INDY_COURSE + 256,
    INDY_AUTO_GEAR = INDY_ENGINE_WAVE + 16, INDY_GEAR_BASE = INDY_AUTO_GEAR + 256,
    INDY_GEAR_LIMIT = INDY_GEAR_BASE + 8, INDY_CAR_LIMIT = INDY_GEAR_LIMIT + 8,
    INDY_ENGINE_PITCH = INDY_CAR_LIMIT + 8, INDY_BEZEL = INDY_ENGINE_PITCH + 7 * 8 * 8,
    INDY_SKY_TILES = 175, INDY_CAR_TILES = 192,
    INDY_RIVAL_TILES = 36, INDY_COCKPIT_FRAME_TILES = 3 * 64 + 32,
    INDY_SKY = INDY_BEZEL + 30 * 20 * 32, INDY_CAR = INDY_SKY + INDY_SKY_TILES * 32,
    INDY_RIVAL = INDY_CAR + INDY_CAR_TILES * 32,
    INDY_RAIN_SKY = INDY_RIVAL + INDY_RIVAL_TILES * 32,
    INDY_SPLASH_TILES = 32, INDY_SPLASH = INDY_RAIN_SKY + INDY_SKY_TILES * 32,
    INDY_PAUSE_OBJ_TILE = 256 + INDY_RIVAL_TILES + 2 * INDY_COCKPIT_FRAME_TILES + INDY_SPLASH_TILES,
    INDY_PCM_CODEBOOK = INDY_SPLASH + INDY_SPLASH_TILES * 32,
    INDY_TRIAL_TIMES = INDY_PCM_CODEBOOK + 256,
    INDY_STANDINGS_STEPS = INDY_TRIAL_TIMES + 10 * 4,
    INDY_RIVAL_SPEEDS = INDY_STANDINGS_STEPS + 8,
    INDY_COCKPIT_OFFSET = INDY_RIVAL_SPEEDS + 8,
    INDY_WALL_CRASH_OFFSET = INDY_COCKPIT_OFFSET + 4,
    INDY_FINISH_ART_OFFSET = INDY_WALL_CRASH_OFFSET + 4,
    INDY_COLLISION_DATA = INDY_FINISH_ART_OFFSET + 4,
    INDY_CHASE_BOUNDS = INDY_COLLISION_DATA + 780,
    INDY_PRESENTATION_OFFSET = INDY_CHASE_BOUNDS + 24,
    INDY_AUDIO_EFFECTS = INDY_PRESENTATION_OFFSET + 4
};

void indy_race_start(indy_race_t *race, unsigned rain, unsigned distance);
void indy_race_step(indy_race_t *race, unsigned keys, unsigned speed_limit, unsigned gear_limit,
                    const uint8_t *course, const indy_grid_t *grid, int pcm_active, unsigned damage
#ifdef INDY_SCHEDULED_MOTION
                    , unsigned motion_passes
#endif
#ifdef INDY_SCHEDULED_THROTTLE
                    , unsigned throttle_step, int steer_ready
#endif
                    );
void indy_steering_pose_step(indy_race_t *race, unsigned keys);
void indy_trial_rank(indy_trial_result_t *result, unsigned ticks, const uint16_t *times, uint32_t seed);
void indy_ranked_podium(indy_standings_t *standings, unsigned laps, unsigned phase,
                       const uint8_t *steps, uint16_t traffic_random);
void indy_grid_start(indy_grid_t *grid, unsigned place);
void indy_grid_cross_line(indy_grid_t *grid);
#ifdef INDY_ORDERED_TRAFFIC
unsigned indy_grid_roll_clock(indy_grid_t *grid, unsigned clock, int pcm_active);
#endif
#ifdef INDY_ORDERED_MIXER
typedef struct {
    uint16_t clock;
    uint8_t speed, rolling, wall_hold, pcm, reset_direction;
    uint8_t phase_fast, phase_extra;
} indy_trial_clock_step_t;

void indy_grid_road_advance(indy_grid_t *grid, unsigned count);
void indy_grid_trial_clock_start(indy_grid_t *grid);
void indy_grid_trial_clock(indy_grid_t *grid, const indy_trial_clock_step_t *step);
#endif
void indy_grid_step(indy_grid_t *grid, indy_race_t *race, unsigned previous,
                    int damaged, int manual, unsigned clock, int pcm_active,
                    unsigned cockpit, int previous_lateral, unsigned phase_brake
#ifdef INDY_SCHEDULED_MOTION
                    , const indy_traffic_window_t *window
#endif
                    );
void indy_grid_project(indy_grid_t *grid, unsigned player);
static inline unsigned indy_bend_at(const uint8_t *course, uint32_t distance) {
    return course[(distance >> 8) & 255];
}
static inline int indy_camera_q4(const indy_race_t *race) {
    return race->lateral_q4 * 3 / 16;
}
static inline int indy_chase_shift(unsigned lateral) {
    if (lateral >= 0x50 && lateral <= 0x7f) return lateral & 0x2f;
    if (lateral >= 0x80 && lateral <= 0xaf) return -(int)(~lateral & 0x2f);
    return 0;
}
static inline int indy_rival_gap(const indy_race_t *race) {
    return (int16_t)(race->rival_distance - race->distance);
}
void indy_display_init(const uint8_t *assets);
int indy_prepare_race_view(const uint8_t *assets);
void indy_prepare_wall_crash(void);
enum { INDY_PIT_PERIODS = 1111 };
void indy_race_show(unsigned rain);
void indy_race_pause(void);
void indy_race_pause_overlay(int visible);
void indy_race_present(const indy_race_t *race, unsigned cockpit, const indy_grid_t *grid,
                       unsigned phase, unsigned steps, unsigned rolling, unsigned finish_overlay
#ifdef INDY_SCHEDULED_MOTION
                       , unsigned road_distance
#endif
                       );
void indy_finish_present(const indy_race_t *race, unsigned cockpit, unsigned phase, unsigned age,
                         unsigned ranked);
void indy_engine_init(const uint8_t *assets);
void indy_engine_speed(unsigned mph, unsigned gear, int short_impact);
void indy_audio_screen(unsigned screen);
void indy_audio_event(unsigned effect);
void indy_audio_commit(void);
void indy_text_init(void);
void indy_startup_animate(unsigned phase);
void indy_menu_publish(void);
enum { INDY_STARTUP_PHASES = 2 + 6 + 25 + 12 };
void indy_menu_show(unsigned screen, unsigned car, unsigned manual, unsigned choice,
                    const indy_options_t *options, const indy_trial_result_t *result,
                    const indy_standings_t *standings);
void indy_race_hud(unsigned speed, unsigned lap, unsigned gear, unsigned car, unsigned manual);
void indy_grid_hud(unsigned place, unsigned seconds);
void indy_pause_hud(int visible, unsigned choice);
void indy_turn_hud(unsigned bend);
void indy_race_banner(unsigned banner);
void indy_damage_hud(unsigned damage, unsigned page);

#endif
