#include "native_race.h"

extern const uint8_t assets[];

enum {
    LEFT_EDGE = -128 * 16, RIGHT_EDGE = 127 * 16,
    LEFT_RECOVERY = -126 * 16, RIGHT_RECOVERY = 111 * 16,
    DRY_CURVE_PERIODS = 18, WET_CURVE_PERIODS = 12,
    RIVAL_TRAVEL = 46, BRAKE_STOP_PERIODS = 81, BRAKE_STOP_SPEED = 64 * 256,
    RANKED_OPENING_RIVAL = 0x10d00,
    RIVAL_MOVING_CALLBACKS = 12, RIVAL_STOPPED_CALLBACKS = 6,
    RIVAL_REVIEW_PERIODS = 6,
    TRAFFIC_LOOP_CYCLES = 5890,
    REAR_BIOS_WINDOW = 836, REAR_PCM_WINDOW = 116,
    STOPPED_REAR_BIOS_WINDOW = 1082, STOPPED_REAR_PCM_WINDOW = 1007,
    DRY_COAST_STEERING_WINDOW = 4145,
    DAMAGED_REAR_CHECKS = 8,
    RIVAL_CONTACT_WIDTH = 160, RIVAL_RANK_CLEARANCE = 0x300
};

void indy_race_start(indy_race_t *race, unsigned rain, unsigned distance) {
    race->distance = distance;
    race->speed_q8 = 160 * 256;
    race->lateral_q4 = 0;
    race->brake_frames = 0;
    race->contact_cooldown = 0;
    race->contacts = 0;
    race->rival_distance = race->distance + 4096;
    race->wall_hold = 0;
    race->curve_frames = 0;
    race->wall_locked = 0;
    race->coast_frames = 0;
    race->rain = (uint8_t)rain;
    race->rolling_coast = 0;
    race->rival_hold = race->rival_impact = 0;
    race->brake_hold = 0;
#ifdef INDY_ORDERED_MIXER
    race->rail_recovery = 0;
#endif
#ifdef INDY_STORED_CONTACTS
    race->camera_hold = 0;
#endif
#ifdef INDY_SCHEDULED_THROTTLE
    race->throttle_phase = 0;
    race->wall_pose_ready = race->wall_slot_ready = 0;
    race->wall_check_in = 0;
#endif
    race->steering_left = race->steering_right = 0;
    race->steering_pose = 0;
}

static unsigned steering_pressure(unsigned pressure, unsigned held) {
    if (held) return pressure < 125 ? pressure + 2 : 127;
    return pressure > 7 ? pressure - 7 : 0;
}

void indy_steering_pose_step(indy_race_t *race, unsigned keys) {
    if (!race->speed_q8) {
        race->steering_left = race->steering_right = 0;
        race->steering_pose = 0;
        return;
    }
    race->steering_left = (uint8_t)steering_pressure(race->steering_left, keys & INDY_LEFT);
    race->steering_right = (uint8_t)steering_pressure(race->steering_right, keys & INDY_RIGHT);
    /* 80:48E6 quantizes the difference of the two steering counters. */
    int delta = race->steering_right - race->steering_left;
    unsigned magnitude = (unsigned)(delta < 0 ? -delta : delta);
    unsigned neutral = delta < 0 ? 2 : 4;
    int pose = magnitude <= neutral ? 0 : 1 + (int)((magnitude - (delta >= 0)) >> 4);
    if (pose > 4) pose = 4;
    race->steering_pose = (int8_t)(delta < 0 ? -pose : pose);
}

static void rival_interrupt(indy_race_t *race, int short_hold) {
    race->rival_impact = short_hold ? INDY_IMPACT_SHORT : INDY_IMPACT_LONG;
    race->rival_hold = short_hold ? 18 : 58;
    if (!short_hold) indy_audio_event(INDY_SFX_BUMP);
}

static void advance_traffic_random(indy_grid_t *grid, unsigned clock);

#ifdef INDY_STORED_CONTACTS
/* 81:6BDE advances active ordinary cars two pages, with lap carry. */
static __attribute__((noinline)) void push_ordinary_rivals(indy_grid_t *grid, unsigned distance) {
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        indy_rival_t *record = &grid->records[i];
        if (record->lane != INDY_EMPTY_RIVAL && record->speed >= 3)
            record->position += distance;
    }
}
#endif

static void rival_contact(indy_race_t *race, int direct, indy_grid_t *grid, unsigned type, unsigned clock) {
#ifdef INDY_STORED_CONTACTS
    int stored_scan = grid != 0;
#else
    const int stored_scan = 0;
#endif
    if (race->wall_hold || race->rival_hold ||
        (!stored_scan && (race->contact_cooldown || !race->speed_q8))) return;
    /* 80:4366 draws another clock sample only for type 1. */
    if (grid && (type == 1 || type == 2)) {
        /* 80:430D latches the contact before testing the mixer byte. */
        if (grid->hazard_contact_latched) return;
        grid->hazard_contact_latched = 1;
        if (type == 1) advance_traffic_random(grid, clock);
        unsigned roll = grid->traffic_random >> 8;
        if (roll <= 0x60) return;
        ++race->contacts;
        if (!stored_scan) race->contact_cooldown = INDY_TRIAL_CONTACT_COOLDOWN;
        rival_interrupt(race, roll > 0xb0 || (roll == 0xb0 && type == 1));
        return;
    }
    ++race->contacts;
    /* A ranked scan can respond again as soon as fresh bounds overlap. */
    if (!stored_scan) race->contact_cooldown = INDY_TRIAL_CONTACT_COOLDOWN;
    /* Type zero enters the direct response at 80:43AB, skipping the edge test. */
    if (direct || (grid && !type)) {
        unsigned speed = race->speed_q8 >> 8;
        if (speed > 200 || (stored_scan && !speed)) {
            /* 80:4407 sends a direct hit at rest through the full stop. */
            race->speed_q8 = 0;
            race->rival_impact = INDY_IMPACT_STOP;
            race->rival_hold = INDY_RIVAL_STOP_HOLD;
            indy_audio_event(INDY_SFX_WALL);
            return;
        }
        if (speed > 100) {
            /* 80:4404 enters the short interruption for ordinary impacts. */
#ifdef INDY_STORED_CONTACTS
            if (grid) push_ordinary_rivals(grid, 0x400); /* 80:43A3 calls 6BDE twice. */
#endif
            rival_interrupt(race, 1);
            return;
        }
    }
    unsigned loss = 64 * 256;
    race->speed_q8 = race->speed_q8 > loss ? race->speed_q8 - loss : 0;
    indy_audio_event(INDY_SFX_CONTACT);
}

static unsigned travel(unsigned speed, unsigned bend, int ranked, unsigned motion_passes) {
    /* 81:751A counts whole steps of 16 mph in the tightest section and
     * 32 mph elsewhere. Use the measured average pass rate of each mode. */
    unsigned steps = speed >> (bend == 8 ? 12 : 13);
    if (!steps && speed > 32 * 256) steps = 1;
    return steps * (ranked ? motion_passes * 8 : 115) >> 3;
}

static inline unsigned next_traffic_phase(const indy_grid_t *grid, int pcm_active) {
    unsigned phase = grid->traffic_timer_phase + (pcm_active ?
        2 * TRAFFIC_PCM_TICK % TRAFFIC_LOOP_CYCLES : 2 * TRAFFIC_BIOS_TICK % TRAFFIC_LOOP_CYCLES);
    if (phase >= TRAFFIC_LOOP_CYCLES) phase -= TRAFFIC_LOOP_CYCLES;
    return phase;
}

static int steer(indy_race_t *race, unsigned keys, unsigned mph, unsigned bend,
                 const indy_grid_t *grid, int pcm_active
#ifdef INDY_SCHEDULED_THROTTLE
                 , int steer_ready
#endif
                 ) {
    int lateral = race->lateral_q4;
    int direction = !!(keys & INDY_RIGHT) - !!(keys & INDY_LEFT);
    if (!mph) return lateral;
    if (bend < 4) {
        race->curve_frames = 0;
        return lateral + direction * (int)(mph * 3 >> 3);
    }
#ifdef INDY_SCHEDULED_THROTTLE
    if (grid && !pcm_active && !race->rain && !direction && !(keys & INDY_BRAKE)) {
        /* 81:7505 pushes outward once when the post-travel check is ready. */
        race->curve_frames = 0;
        unsigned kick = mph >> 3;
        return lateral + (steer_ready ? (int)(kick ? kick : 2) * 16 : 0);
    }
#endif

    /* 81:745B samples the shared timer after drawing and rear admission.
     * Use the measured phase window for the dry rolling-start coast;
     * 81:7505 supplies the step size. */
    if (grid && race->rolling_coast && !race->rain && !direction) {
        race->curve_frames = 0;
        if (grid->record_review > 1 || next_traffic_phase(grid, pcm_active) >= DRY_COAST_STEERING_WINDOW)
            return lateral;
        unsigned kick = mph >> 3;
        return lateral + (int)(kick ? kick : 2) * 16;
    }

    /* Both bends turn left. At high speed on the throttle the outer
     * rail wins over an inward steering request. Braking lets it bite. */
    if (direction > 0) lateral += (int)(mph * 3 >> 3);
    if (++race->curve_frames == (race->rain ? WET_CURVE_PERIODS : DRY_CURVE_PERIODS)) {
        race->curve_frames = 0;
        unsigned kick = mph >= 16 ? mph >> 3 : 2;
        if (direction < 0 && ((keys & INDY_BRAKE) || !(keys & INDY_ACCELERATE) || mph < 192))
            lateral -= (int)kick * 16;
        else if (direction <= 0)
            lateral += (int)kick * 16;
    }
    return lateral;
}

#ifdef INDY_SCHEDULED_THROTTLE
__attribute__((noinline, section(".iwram.code")))
static unsigned scheduled_throttle(indy_race_t *race, unsigned speed, unsigned limit,
                                   unsigned passes, unsigned step, unsigned bend, unsigned *advance) {
    unsigned phase = race->throttle_phase;
    step *= 256;
    /* 81:783A wraps the throttle accumulator before 81:785B changes speed. */
    while (passes && speed < limit) {
        unsigned shift = (speed >> 8) <= 128 ? 5 : 4;
        unsigned until_gain = (255 - phase) >> shift;
        unsigned unchanged = passes < until_gain ? passes : until_gain;
        *advance += travel(speed, bend, 1, unchanged);
        phase += unchanged << shift;
        passes -= unchanged;
        if (!passes) break;
        phase = (phase + (1u << shift)) & 255;
        unsigned next = (speed ? speed : 32 * 256) + step;
        speed = next < limit ? next : limit;
        *advance += travel(speed, bend, 1, 1);
        --passes;
    }
    phase += passes * ((speed >> 8) <= 128 ? 32 : 16);
    *advance += travel(speed, bend, 1, passes);
    race->throttle_phase = (uint8_t)phase;
    return speed;
}

__attribute__((section(".iwram.code"), noinline))
static unsigned scheduled_manual_throttle(indy_race_t *race, unsigned speed, unsigned limit,
                                          unsigned threshold, unsigned passes, unsigned step,
                                          unsigned bend, unsigned *advance) {
    unsigned phase = race->throttle_phase;
    step *= 256;
    while (passes--) {
        /* 80:48B8 applies the 4EFC cut before throttle, once per pass. */
        if (speed >= threshold) speed -= 10 * 256;
        phase += speed <= 128 * 256 ? 32 : 16;
        if (phase >= 256) {
            phase -= 256;
            if (speed < limit) speed = (speed ? speed : 32 * 256) + step;
        }
        if (speed > limit) speed = limit;
        *advance += travel(speed, bend, 1, 1);
    }
    race->throttle_phase = (uint8_t)phase;
    return speed;
}
#endif

/* Catch-up can run seven driving steps before publishing the next audio command. */
__attribute__((section(".iwram.code")))
void indy_race_step(indy_race_t *race, unsigned keys, unsigned speed_limit, unsigned gear_limit,
                    const uint8_t *course, const indy_grid_t *grid, int pcm_active, unsigned damage
#ifdef INDY_SCHEDULED_MOTION
                    , unsigned motion_passes
#endif
#ifdef INDY_SCHEDULED_THROTTLE
                    , unsigned throttle_step, int steer_ready
#endif
                    ) {
#ifndef INDY_SCHEDULED_MOTION
    const unsigned motion_passes = INDY_RANKED_MOTION_PASSES;
#endif
    int ranked = grid != 0;
    race->rival_distance += RIVAL_TRAVEL;
    unsigned restart_speed = 0;
    if (race->wall_hold) {
        if (--race->wall_hold) return;
        /* 80:549E pulls back from the two rails by different amounts. */
        race->lateral_q4 = race->lateral_q4 < 0 ? LEFT_RECOVERY : RIGHT_RECOVERY;
        restart_speed = 34;
    } else if (race->rival_hold) {
        if (--race->rival_hold) return;
        unsigned impact = race->rival_impact;
        race->rival_impact = 0;
        if (impact == INDY_IMPACT_STOP) restart_speed = 33;
    }
    if (restart_speed) {
#ifdef INDY_SCHEDULED_THROTTLE
        if (ranked) {
            /* 80:54B0 calls 81:789D during the final crash draw. Normal
             * acceleration and travel resume on the following pass. */
            race->speed_q8 = gear_limit ? 32 * 256 : 0;
            race->steering_left = race->steering_right = 0;
            race->steering_pose = 0;
            return;
        }
#endif
        if ((keys & (INDY_ACCELERATE | INDY_BRAKE)) == INDY_ACCELERATE) {
            race->speed_q8 = (uint16_t)(restart_speed * 256);
            race->distance += travel(race->speed_q8, indy_bend_at(course, race->distance), ranked, motion_passes);
        }
        return;
    }
    unsigned speed = race->speed_q8;
#ifdef INDY_SCHEDULED_THROTTLE
    int scheduled_manual = ranked && gear_limit && !race->brake_hold &&
                           (keys & (INDY_ACCELERATE | INDY_BRAKE)) == INDY_ACCELERATE;
#endif
    /* The cartridge's manual limiter (80:4EFC) subtracts 10 mph on
     * every main-loop pass at or above the selected gear threshold. */
    unsigned threshold = gear_limit * 256;
#ifdef INDY_SCHEDULED_THROTTLE
    if (threshold && !scheduled_manual)
#else
    if (threshold)
#endif
        while (speed >= threshold) speed -= 10 * 256;
    unsigned bend = indy_bend_at(course, race->distance);
#ifdef INDY_SCHEDULED_THROTTLE
    unsigned throttle_advance = 0;
    int scheduled_acceleration = 0;
#endif
    if (race->brake_hold) {
        /* 81:78E9 keeps the low-speed stop pending until the cue
         * completes, even after the player releases B. */
        if (--race->brake_hold == 0) speed = 0;
        else if ((keys & (INDY_ACCELERATE | INDY_BRAKE)) == INDY_ACCELERATE && speed < 72 * 256)
            speed = speed + 375 < 72 * 256 ? speed + 375 : 72 * 256;
    } else if (keys & INDY_BRAKE) {
        /* The cart scrubs speed more gradually while braking and
         * steering into a tight turn than it does with B alone. */
        if (++race->brake_frames == 5) {
            race->brake_frames = 0;
            unsigned braking = (bend >= 4 && (keys & INDY_LEFT) ? 4 : 10) * 256;
            if (speed > BRAKE_STOP_SPEED) speed -= braking;
        }
        if (speed && speed <= BRAKE_STOP_SPEED) {
            race->brake_hold = BRAKE_STOP_PERIODS;
            race->brake_frames = 0;
            indy_audio_event(INDY_SFX_BRAKE_STOP);
        }
    } else {
        race->brake_frames = 0;
        if (keys & INDY_ACCELERATE) {
            unsigned limit = speed_limit * 256;
            unsigned gain = threshold ? 480 : speed < 150 * 256 ? 375 : 220;
#ifdef INDY_SCHEDULED_THROTTLE
            if (scheduled_manual) {
                scheduled_acceleration = 1;
                speed = scheduled_manual_throttle(race, speed, limit, threshold, motion_passes,
                                                  throttle_step, bend, &throttle_advance);
            } else
#endif
            if (speed > limit) speed -= speed - limit < 512 ? speed - limit : 512;
#ifdef INDY_SCHEDULED_THROTTLE
            else if (ranked && !threshold) {
                if (speed < limit) {
                    scheduled_acceleration = 1;
                    speed = scheduled_throttle(race, speed, limit, motion_passes, throttle_step, bend, &throttle_advance);
                } else {
                    unsigned rate = (speed >> 8) <= 128 ? 32 : 16;
                    race->throttle_phase += motion_passes * rate;
                }
            }
#endif
            else speed += speed + gain < limit ? gain : limit - speed;
        } else if (ranked || race->rolling_coast) {
            /* Off-throttle engine drag after the rolling start. */
            if (++race->coast_frames == (ranked ? 4 : 3)) {
                race->coast_frames = 0;
                if (speed > 60 * 256) speed -= speed > 65 * 256 ? 5 * 256 : speed - 60 * 256;
            }
        } else {
            speed -= speed < 32 ? speed : 32;
        }
    }
    if (keys & (INDY_ACCELERATE | INDY_BRAKE)) {
        race->coast_frames = 0;
        race->rolling_coast = 0;
    }
#ifdef INDY_SCHEDULED_THROTTLE
    if (!scheduled_manual)
#endif
        if (threshold && speed >= threshold) speed -= 10 * 256;
    unsigned advance = travel(speed, bend, ranked, motion_passes);
#ifdef INDY_SCHEDULED_THROTTLE
    if (scheduled_acceleration) advance = throttle_advance;
#endif
    race->distance += advance;
    bend = indy_bend_at(course, race->distance);
    if (!bend) race->wall_locked = 0;
    int lateral = steer(race, keys, speed >> 8, bend, grid, pcm_active
#ifdef INDY_SCHEDULED_THROTTLE
                        , steer_ready
#endif
                        );
    if (lateral <= LEFT_EDGE + 16 || lateral >= RIGHT_EDGE - 16) {
        int left = lateral < 0;
        int edge = left ? LEFT_EDGE : RIGHT_EDGE;
        int at_rail = left ? lateral <= edge : lateral >= edge;
        if (at_rail) lateral = edge;
        /* 81:75C4 exempts damaged cars steering right off throttle in
         * two course ranges. 81:75F1 also respects the crash and brake state. */
        unsigned page = (race->distance >> 8) & 0xff;
        int steering_exempt = !left && damage >= 31 && speed &&
                              (keys & (INDY_RIGHT | INDY_ACCELERATE)) == INDY_RIGHT &&
                              (page - 5 <= 0x1e || page - 0x80 <= 0x1e);
        int rail_active = !race->brake_hold && !race->wall_locked && !steering_exempt;
        /* 81:7617 has no speed threshold on the left. The right branch
         * also accepts a Right input independently of the speed tests. */
        int right_hit = speed >= 151 * 256 || (keys & INDY_RIGHT) ||
                        (!(keys & INDY_ACCELERATE) && speed >= 55 * 256);
        if (rail_active && at_rail && (left || right_hit)) {
            race->lateral_q4 = (int16_t)lateral;
            race->speed_q8 = 0;
            race->brake_frames = 0;
            race->wall_hold = INDY_WALL_HOLD;
#ifdef INDY_SCHEDULED_THROTTLE
            if (ranked) {
                race->wall_hold = INDY_WALL_DRAW_COUNT;
                race->wall_pose_ready = race->wall_slot_ready = 0;
                race->wall_check_in = 0;
            }
#endif
            race->wall_locked = 1;
            return;
        }
        /* 81:760C and 81:7612 push the car inward one pixel from a rail. */
        if (rail_active && !at_rail && lateral == edge + (left ? 16 : -16))
            lateral += (left ? 5 : -5) * 16;
    }
    race->lateral_q4 = (int16_t)lateral;
    if (race->contact_cooldown) --race->contact_cooldown;
    race->speed_q8 = (uint16_t)speed;
    /* The qualifying loop at 80:41D2 checks the rails and skips the
     * ranked collision scans at 80:42DE–42EC. */
}

void indy_grid_start(indy_grid_t *grid, unsigned place) {
#ifndef INDY_ORDERED_MIXER
    grid->traffic_random = 0;
    grid->traffic_ea = 2;
#endif
    grid->traffic_timer_phase = 0;
    grid->place = (uint8_t)place;
    grid->hazards_this_lap = 0;
    grid->record_review = RIVAL_REVIEW_PERIODS;
    grid->front_attempt_this_lap = 0;
    grid->rear_checks = 0;
    grid->deferred_passes = 0;
    grid->front_lane_adjustments = 0;
    grid->hazard_contact_latched = 0;
#ifdef INDY_ORDERED_MIXER
    grid->rear_recovery_checks = 0;
    grid->player_bounds = 0;
    grid->bounds_contact = 0;
    grid->bounds_match = 0;
#ifdef INDY_STORED_CONTACTS
    grid->impact_bounds = 0;
#endif
#endif
#if defined(INDY_ORDERED_TRAFFIC) && !defined(INDY_ORDERED_MIXER)
    grid->traffic_timer = (indy_traffic_timer_t){.tick_in = TRAFFIC_BIOS_TICK, .ticks = 2};
#endif
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        grid->records[i].lane = INDY_EMPTY_RIVAL;
        grid->visible[i] = (indy_visible_rival_t){0, INDY_EMPTY_RIVAL, 0};
#ifdef INDY_ORDERED_MIXER
        grid->rival_bounds[i] = 0;
#endif
    }
}

void indy_grid_cross_line(indy_grid_t *grid) {
    /* 81:6000 creates the sole opponent on the opening roll. The native
     * roll shows its own scripted rival until the line. */
    grid->records[0] = (indy_rival_t){RANKED_OPENING_RIVAL, -INDY_RIVAL_LANE, 0x6e, 0xa0};
}

/* 81:7184 searches in record order. The lane marker is separate from
 * speed because type zero is an occupied record. */
static indy_rival_t *free_rival(indy_grid_t *grid) {
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        if (grid->records[i].lane == INDY_EMPTY_RIVAL) return &grid->records[i];
    }
    return 0;
}

static unsigned ordinary_rivals(const indy_grid_t *grid) {
    unsigned count = 0;
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        const indy_rival_t *record = &grid->records[i];
        count += record->lane != INDY_EMPTY_RIVAL && (record->speed == 0 || record->speed >= 3);
    }
    return count;
}

/* 83:768E rotates each byte through carry using the elapsed clock bytes. */
#ifdef INDY_ORDERED_MIXER
/* The batch runs on ARM in IWRAM. Keep the per-pass mix in the same mode. */
__attribute__((target("arm"), always_inline))
#endif
static inline uint16_t traffic_mix(unsigned state, unsigned clock, int reverse) {
    unsigned minute = clock >> 8;
    unsigned second = clock & 0xff;
    unsigned low = state & 0xff;
    unsigned high = state >> 8;
    unsigned sum;
    if (reverse) {
        low = (low - 1) & 0xff;
        unsigned clock_term = (second >> 1) | ((minute & 1) << 7);
        sum = ((low >> 2) | ((low & 1) << 7) | ((second & 1) << 6)) + clock_term + ((low >> 1) & 1);
        high = ((high >> 2) | ((high & 1) << 7) | ((sum >> 8) << 6)) - clock_term - ((high >> 1) & 1) - 1;
    } else {
        low = (low + 1) & 0xff;
        sum = (((low << 2) & 0xff) | (low >> 7) | ((second >> 7) << 1)) +
              ((minute << 1) & 0xff) + ((low >> 6) & 1);
        high = (((high << 2) & 0xff) | (high >> 7) | ((sum >> 8) << 1)) +
               (((second << 1) & 0xff) | (minute >> 7)) + ((high >> 6) & 1) + 1;
    }
    return (uint16_t)(((high & 0xff) << 8) | (sum & 0xff));
}

#ifdef INDY_ORDERED_MIXER
static void advance_traffic_mixes(indy_grid_t *grid, unsigned clock, unsigned count);
#endif

static void advance_traffic_random(indy_grid_t *grid, unsigned clock) {
#ifdef INDY_ORDERED_MIXER
    advance_traffic_mixes(grid, clock, 1);
#else
    grid->traffic_random = traffic_mix(grid->traffic_random, clock, grid->traffic_ea & 2);
#endif
}

/* 81:605C avoids the empty-record marker and clamps the candidate at the edges. */
static unsigned traffic_lane_byte(unsigned random) {
    unsigned candidate = (uint8_t)~((random >> 8) + random);
    if (candidate >= 0x80 && candidate < 0x90) return 0x90;
    if (candidate >= 0x60 && candidate < 0x80) return 0x5f;
    return candidate;
}

static uint8_t rear_lane_byte(const indy_grid_t *grid, const indy_race_t *race) {
    int lateral = race->lateral_q4 / 16;
    int bend = indy_bend_at(assets + INDY_COURSE, race->distance);
    int lane;
    /* 81:70B9–7161 selects fixed lanes at the edges and in tight turns. */
    if (lateral >= 0x5f) lane = 16;
    else if (lateral <= -112) lane = -32;
    else if (lateral <= -80) lane = 0;
    else if (lateral >= 0 && bend >= 6) {
        static const int8_t inside_lanes[] = {-64, -56, -48, -32, -24};
        lane = lateral < 80 ? inside_lanes[lateral >> 4] : 0;
    } else {
        unsigned candidate = traffic_lane_byte(grid->traffic_random);
        if (lateral >= 0) lane = (candidate >= 0x80 && candidate < 0xa0 ? (int)candidate : 0xa0) - 256;
        else if (bend >= 6 && lateral > -32) lane = 111;
        else lane = candidate >= 74 && candidate < 0x80 ? (int)candidate : 74;
    }
    return (uint8_t)lane;
}

/* 81:703F?70A5 checks all other records before changing place. */
static void spawn_rear_rival(indy_grid_t *grid, const indy_race_t *race, int damaged) {
    indy_rival_t *slot = free_rival(grid);
    if (!slot) return;

    unsigned player = race->distance;
    unsigned edge = ((player >> 8) + 0x0d) & 0xff;
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        const indy_rival_t *record = &grid->records[i];
        if (record->lane == INDY_EMPTY_RIVAL) continue;
        if (!record->speed) return;
        if (record->speed >= 3 && ((record->position >> 16) != (player >> 16) ||
                                    ((record->position >> 8) & 0xff) <= edge)) return;
    }

    if (grid->place < 33) ++grid->place;
    unsigned nominal = damaged ? 0xbe : assets[INDY_RIVAL_SPEEDS + grid->place / 6];
    uint8_t lane_byte = rear_lane_byte(grid, race);
    int8_t lane = (int8_t)lane_byte * 3 / 16;
    *slot = (indy_rival_t){(player & ~0xffu) + 0x200, lane, (uint8_t)nominal, lane_byte};
    if (!race->speed_q8) indy_audio_event(INDY_SFX_REAR_PASS);
}

/* 81:6E62?6F95 creates forward traffic at high speed. */
static void spawn_front_rival(indy_grid_t *grid, const indy_race_t *race, int timer_ready, unsigned clock) {
    unsigned player = race->distance;
    unsigned page = (player >> 8) & 0xff;
    unsigned place = grid->place;
    unsigned random = grid->traffic_random;
    int alternate = place >= 2 && place <= 5 && (!timer_ready || (random >> 8) >= 0x60);
    if (ordinary_rivals(grid) >= (alternate ? 2u : 1u)) return;
    if (alternate) {
        /* Spend the attempt before the depth and speed checks. */
        if (grid->front_attempt_this_lap) return;
        grid->front_attempt_this_lap = 1;
    }

    indy_rival_t *slot = free_rival(grid);
    if (!slot || page >= 0xfa) return;
    unsigned lane_byte = traffic_lane_byte(random);
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        const indy_rival_t *record = &grid->records[i];
        if (record->lane == INDY_EMPTY_RIVAL) continue;
        /* 81:6EF4 applies the same-lap gate outside the first five places. */
        if (place > 5 && (record->position >> 16) != (player >> 16)) return;
        if (((record->position >> 8) & 0xff) > page + 6) return;
        lane_byte = (lane_byte & 0x7f) | ((record->lane_byte ^ 0x80) & 0x80);
    }

    unsigned speed_index = place / 6;
    if (place == 1) {
        /* 81:6046 updates F0 even when the later speed check rejects the car. */
        unsigned sum = (uint8_t)(random + (random >> 8));
        grid->traffic_random = (uint16_t)((random & 0xff00) | sum);
        speed_index = sum % 6;
    }
    unsigned nominal = assets[INDY_RIVAL_SPEEDS + speed_index];
    if (nominal > (race->speed_q8 >> 8) + 50) return;

    /* The adjusted front slot gets type zero at 81:6F7E after the extra mix. */
    random = grid->traffic_random;
    if ((player >> 16) >= 2 && (random & 0xff) <= 0xa0 && (random >> 8) > 0x60 &&
        grid->front_lane_adjustments < 2) {
        ++grid->front_lane_adjustments;
        if (lane_byte < 0x20) lane_byte = 0x20;
        else if (lane_byte > 0xd0) lane_byte = 0xd0;
        advance_traffic_random(grid, clock);
        nominal = 0;
    }
    if (lane_byte == 0x80) return;

    int lane = (int8_t)lane_byte * 3 / 16;
    if (!lane && (lane_byte & 0x80)) lane = -1;
    *slot = (indy_rival_t){(player & ~0xffu) + 0x1100, (int8_t)lane, (uint8_t)nominal, (uint8_t)lane_byte};
}

/* 81:6DCC?6E61 inserts the type 1/2 hazards from lap two onward. */
static void spawn_track_hazard(indy_grid_t *grid, const indy_race_t *race, unsigned clock) {
    unsigned player = race->distance;
    if (indy_bend_at(assets + INDY_COURSE, player) > 2 ||
        ordinary_rivals(grid) == INDY_VISIBLE_RIVALS) return;
    /* 81:6DEB?6E26 consumes one draw at the gate and another before
     * checking for a hazard already on the track or the per-lap limit. */
    advance_traffic_random(grid, clock);
    if (traffic_lane_byte(grid->traffic_random) <= 0xa0) return;
    advance_traffic_random(grid, clock);
    if (grid->hazards_this_lap >= 2) return;
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        const indy_rival_t *record = &grid->records[i];
        if (record->lane != INDY_EMPTY_RIVAL && record->speed <= 3) return;
    }
    indy_rival_t *slot = free_rival(grid);
    if (!slot) return;

    unsigned lane = traffic_lane_byte(grid->traffic_random);
    if (lane < 0x30) lane = 0x30;
    else if (lane > 0xc0) lane = 0xc0;
    unsigned nominal = (grid->traffic_random >> 8) <= 0x40 ? 2 : 1;
    unsigned position = (player & ~0xffffu) | ((player + 0x1100) & 0xffff);
    *slot = (indy_rival_t){position, (int8_t)((int8_t)lane * 3 / 16), (uint8_t)nominal, (uint8_t)lane};
    ++grid->hazards_this_lap;
}

/* 81:720A–7278 varies record speed with the player's speed, damage and bend.
 * Aggregate the observed callback cadence into a native simulation step. */
__attribute__((section(".iwram.code"), noinline))
static int ranked_record_travel(unsigned nominal, const indy_race_t *race, int lane, int damaged
#ifdef INDY_SCHEDULED_MOTION
                                , unsigned motion_passes
#endif
                                ) {
    unsigned speed = race->speed_q8 >> 8;
    if (nominal <= 2) {
        /* 81:71D5–7207 shifts hazards back toward the driver as the car moves. */
        int steps = speed >= 160 ? 3 : speed >= 100 ? 2 : speed != 0;
#ifdef INDY_SCHEDULED_MOTION
        return -steps * (int)motion_passes;
#else
        return -steps * RIVAL_MOVING_CALLBACKS;
#endif
    }
    unsigned shift = 5;
    if (damaged) shift = 3;
    else if (speed >= nominal + 10) shift = 6;
    else if (nominal >= speed + 60) shift = speed <= 50 ? 2 : 3;
    else if (lane >= 0 && indy_bend_at(assets + INDY_COURSE, race->distance) > 2) shift = 7;

    unsigned travel = nominal >> shift;
    /* 81:724E–7263 keeps a moving traffic record from rounding to zero. */
    if (!travel && nominal > 32) travel = 1;
    if (speed >= 226 && travel > 4) travel = 4;
#ifdef INDY_SCHEDULED_MOTION
    return (int)travel * (int)motion_passes;
#else
    return (int)travel * (speed ? RIVAL_MOVING_CALLBACKS : RIVAL_STOPPED_CALLBACKS);
#endif
}

/* 81:62CD calls 6D9F only when a car record clears behind the player.
 * From lap 5, up to two passes can be deferred near the front of the field. */
static void credit_ranked_pass(indy_grid_t *grid, unsigned lap) {
    if (grid->place > 1) {
        if (lap >= 5 && (grid->traffic_random >> 8) <= 0x50 &&
            grid->deferred_passes < 2 && grid->place <= 7)
            ++grid->deferred_passes;
        else
            --grid->place;
    }
    grid->traffic_ea = 4;
}

static inline void advance_traffic_direction(indy_grid_t *grid, unsigned speed) {
    if (speed && !grid->traffic_ea)
        grid->traffic_ea = speed <= 64 ? 4 : speed <= 128 ? 3 : speed <= 160 ? 2 : 1;
    --grid->traffic_ea;
}

#ifndef INDY_ORDERED_MIXER
static unsigned review_traffic_clock(indy_grid_t *grid, unsigned speed, int pcm_active) {
    unsigned phase = next_traffic_phase(grid, pcm_active);
    grid->traffic_timer_phase = (uint16_t)phase;
    advance_traffic_direction(grid, speed);
    return phase;
}
#endif

#ifndef INDY_ORDERED_TRAFFIC
static unsigned rear_check_window(unsigned speed, int damaged, int pcm) {
    if (!speed && !damaged) return pcm ? STOPPED_REAR_PCM_WINDOW : STOPPED_REAR_BIOS_WINDOW;
    return pcm ? REAR_PCM_WINDOW : REAR_BIOS_WINDOW;
}
#endif

#ifdef INDY_ORDERED_TRAFFIC
#ifdef INDY_ORDERED_MIXER
__attribute__((target("arm"), section(".iwram.code"), noinline))
static void advance_traffic_mixes(indy_grid_t *grid, unsigned clock, unsigned count) {
    if (!count) return;
    unsigned state = grid->traffic_random;
    if (grid->traffic_ea & 2) {
        while (count--) state = traffic_mix(state, clock, 1);
    } else {
        while (count--) state = traffic_mix(state, clock, 0);
    }
    grid->traffic_random = (uint16_t)state;
}

#ifdef INDY_SCHEDULED_THROTTLE
static __attribute__((noinline)) void mix_across_restart(indy_grid_t *grid, unsigned clock, unsigned count,
                                                         uint8_t *restart_pass) {
    unsigned before_restart = *restart_pass < count ? *restart_pass : count;
    advance_traffic_mixes(grid, clock, before_restart);
    *restart_pass -= before_restart;
    /* 81:7851 resets EA after the traffic handler on the pass that starts
     * the player from rest. Only subsequent passes see that direction. */
    if (!*restart_pass) {
        grid->traffic_ea = 2;
        advance_traffic_mixes(grid, clock, count - before_restart);
    }
}

static __attribute__((target("arm"), always_inline)) inline void advance_ranked_mixes(
    indy_grid_t *grid, unsigned clock, unsigned count, uint8_t *restart_pass) {
    if (*restart_pass) mix_across_restart(grid, clock, count, restart_pass);
    else advance_traffic_mixes(grid, clock, count);
}
#endif
#endif

unsigned indy_grid_roll_clock(indy_grid_t *grid, unsigned clock, int pcm_active) {
#ifdef INDY_ORDERED_MIXER
    indy_traffic_window_t events = indy_traffic_schedule(&grid->traffic_timer, 160, 0, pcm_active, 1,
                                                         INDY_TRAFFIC_NORMAL, INDY_TRAFFIC_CHASE);
    advance_traffic_mixes(grid, clock, events.before_rear + events.after_rear);
    if (events.draw_cycle) advance_traffic_direction(grid, 160);
    advance_traffic_mixes(grid, clock, events.after_draw);
    return events.before_rear + events.after_rear + events.after_draw;
#else
    (void)clock;
    indy_traffic_schedule(&grid->traffic_timer, 160, 0, pcm_active, 1, INDY_TRAFFIC_NORMAL, INDY_TRAFFIC_CHASE);
    return 0;
#endif
}
#endif

#ifdef INDY_ORDERED_MIXER
__attribute__((target("arm"), section(".iwram.code")))
void indy_grid_road_advance(indy_grid_t *grid, unsigned count) {
    grid->road_phase = (uint8_t)((grid->road_phase + count) % 6);
}

void indy_grid_trial_clock_start(indy_grid_t *grid) {
    grid->traffic_ea = 2;
    grid->traffic_timer = (indy_traffic_timer_t){.tick_in = TRAFFIC_BIOS_TICK, .ticks = 2};
}

void indy_grid_trial_clock(indy_grid_t *grid, const indy_trial_clock_step_t *step) {
    unsigned clock = step->clock;
    unsigned speed = step->speed;
    indy_traffic_window_t events = indy_traffic_schedule(&grid->traffic_timer, speed, 0, step->pcm,
                                                         step->rolling, step->wall_hold, INDY_TRAFFIC_QUALIFYING);
    advance_traffic_mixes(grid, clock, events.before_rear + events.after_rear);
    if (events.draw_cycle) advance_traffic_direction(grid, speed);
    advance_traffic_mixes(grid, clock, events.after_draw);
    if (step->reset_direction) grid->traffic_ea = step->reset_direction;
    unsigned passes = events.before_rear + events.after_rear + events.after_draw;
    indy_grid_road_advance(grid, (step->phase_fast ? passes : 0) + step->phase_extra);
}
#endif

static int rear_attempt(indy_grid_t *grid, const indy_race_t *race, unsigned speed, unsigned ordinary,
                        int damaged, int manual) {
    /* Both branches increment 0272 and clear it before checking spacing. */
    unsigned threshold = damaged ? DAMAGED_REAR_CHECKS : 3;
    if (damaged) {
        if (ordinary) return 0;
    } else {
        unsigned random = grid->traffic_random;
        if (ordinary >= 2 || speed > (manual ? 100u : 180u) || (random & 0xff) > 0xa0 ||
            (grid->place == 33 && (random >> 8) <= 0x30)) return 0;
#ifdef INDY_ORDERED_MIXER
        /* 81:7006 gates 0272 with the two-check divider at 0270 during
         * the rail recovery. Ordinary checks clear the divider. */
        if (race->rail_recovery && (ordinary || ++grid->rear_recovery_checks < 2)) return 0;
        grid->rear_recovery_checks = 0;
#endif
    }
#ifndef INDY_ORDERED_MIXER
    (void)race;
#endif
    if (++grid->rear_checks < threshold) return 0;
    grid->rear_checks = 0;
    return 1;
}

static int rival_depth(unsigned player, unsigned position) {
    int gap = (int32_t)position - (int32_t)player;
    if (gap <= 0 || (position >> 16) > (player >> 16) + 1) return -1;
    return gap - ((player ^ position) >> 16 ? 0x100 : 0);
}

static unsigned rival_clearance(unsigned player, unsigned position) {
    unsigned clearance = player - position;
    /* The lap check selects a 16-bit clearance window at 81:6223. */
    if ((position >> 16) < (player >> 16))
        clearance = (uint16_t)(clearance - 0x100) + 0x100u;
    return clearance;
}

#ifdef INDY_ORDERED_MIXER
__attribute__((section(".iwram.code"), noinline))
static void update_rival_bounds(indy_grid_t *grid, const indy_rival_t *records,
                                unsigned player, int lateral, int pose, unsigned cockpit,
                                unsigned retain_retired) {
    indy_profile_ranked(INDY_PROFILE_BOUNDS, player);
    const uint8_t *data = assets + INDY_COLLISION_DATA;
    const uint8_t *depth_table = data + 24 + (0x5c7f - 0x599f);
    indy_collision_view_t view = {
        .lateral = (uint8_t)(lateral / 16),
        .curvature = indy_bend_at(assets + INDY_COURSE, player),
        .phase = grid->road_phase,
        .full_size = 1
    };
    indy_collision_road(data, &view);
    grid->player_bounds = indy_player_bounds(assets + INDY_CHASE_BOUNDS, cockpit,
                                             pose, view.lateral);
    grid->bounds_phase = view.phase;
    /* 81:60C9 calls the special-type phase, then falls through to the
     * ordinary phase. Each phase stores only its own types. */
    uint32_t scratch[2] = {0, 0};
    grid->bounds_match = 0;
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        const indy_rival_t *rival = &records[i];
        unsigned retain = retain_retired & (1u << i);
        uint32_t bounds = 0;
        int depth = 6;
        if (rival->lane == INDY_EMPTY_RIVAL) {
            depth = -1;
            if (retain) bounds = grid->rival_bounds[i];
        } else if (rival->position > player) {
            unsigned ahead = (unsigned)rival_depth(player, rival->position);
            depth = ahead < INDY_RANKED_VIEW_DISTANCE ? depth_table[ahead >> 8] : -1;
        } else if (rival->position < player) {
            if (rival_clearance(player, rival->position) < RIVAL_RANK_CLEARANCE) depth = 7;
            else {
                depth = -1;
                if (retain) bounds = grid->rival_bounds[i];
            }
        }
        if (depth >= 0) {
            unsigned special = rival->speed >= 1 && rival->speed <= 3;
            bounds = indy_rival_bounds(data, &view, depth, rival->lane_byte, rival->speed, scratch[special]);
            scratch[special] = bounds;
#ifdef INDY_STORED_CONTACTS
            /* Keep the inputs from this draw, including when the slot is replaced on impact. */
            unsigned shape = (unsigned)depth + (!rival->speed ? 23 : special ? 38 : 0);
            grid->rival_sprite[i] = shape | (unsigned)rival->lane_byte << 8 |
                                   (unsigned)view.lateral << 16 | (unsigned)view.curvature << 24;
#endif
        }
        grid->rival_bounds[i] = bounds;
        if (bounds && !grid->bounds_match) {
            unsigned contact = indy_bounds_contact(grid->player_bounds, bounds);
            if (contact != INDY_BOUNDS_MISS)
                grid->bounds_match = (uint8_t)(i * 2 + contact);
        }
    }
}
#endif

#ifdef INDY_SCHEDULED_THROTTLE
static __attribute__((noinline)) unsigned retire_at_draw(indy_grid_t *grid, indy_rival_t *records,
                                                         unsigned player) {
    unsigned retained = 0;
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        indy_rival_t *record = &records[i];
        if (record->lane == INDY_EMPTY_RIVAL) continue;
        if (record->position > player) {
            if ((unsigned)rival_depth(player, record->position) < INDY_RANKED_VIEW_DISTANCE) continue;
        } else {
            if (rival_clearance(player, record->position) < RIVAL_RANK_CLEARANCE) continue;
            if (record->speed > 3) credit_ranked_pass(grid, player >> 16);
            else if (record->speed) {
                grid->hazard_contact_latched = 0;
                /* The special draw may already have written this rectangle. */
                retained |= 1u << i;
            }
        }
        record->lane = grid->records[i].lane = INDY_EMPTY_RIVAL;
    }
    return retained;
}
#endif

#ifdef INDY_STORED_CONTACTS
static __attribute__((noinline)) int apply_stored_contact(indy_grid_t *grid, indy_race_t *race,
                                                           unsigned match, unsigned type, unsigned clock,
                                                           unsigned cockpit, uint32_t bounds,
                                                           unsigned sprite) {
    grid->bounds_contact = (uint8_t)match;
    unsigned slot = (match - 1) >> 1;
    unsigned contacts = race->contacts;
    indy_profile_ranked(INDY_PROFILE_CONTACT, match);
    rival_contact(race, !(match & 1), grid, type, clock);
    if (race->contacts == contacts) return 0;
    grid->impact_bounds = bounds;
    grid->impact_slot = (uint8_t)slot;
    grid->impact_sprite = sprite;
    if (race->rival_hold) return 0;

    /* 80:43F4 advances ordinary records and draws new bounds before
     * returning to the regular scan at 40DB. */
    push_ordinary_rivals(grid, 0x200);
    unsigned retained = 0;
#ifdef INDY_SCHEDULED_THROTTLE
    retained = retire_at_draw(grid, grid->records, race->distance);
#endif
    update_rival_bounds(grid, grid->records, race->distance, race->lateral_q4, race->steering_pose,
                        cockpit, retained);
    return 1;
}
#endif

__attribute__((target("arm"), section(".iwram.code")))
void indy_grid_step(indy_grid_t *grid, indy_race_t *race, unsigned previous,
                    int damaged, int manual, unsigned clock, int pcm_active,
                    unsigned cockpit, int previous_lateral, unsigned phase_brake
#ifdef INDY_SCHEDULED_MOTION
                    , const indy_traffic_window_t *window
#endif
                    ) {
#ifndef INDY_ORDERED_MIXER
    (void)cockpit;
    (void)previous_lateral;
    (void)phase_brake;
#endif
    unsigned player = race->distance;
    unsigned lap = player >> 16;
    if (lap != (previous >> 16)) {
        grid->hazards_this_lap = 0;
        grid->front_attempt_this_lap = 0;
        grid->deferred_passes = 0;
        grid->front_lane_adjustments = 0;
    }

    unsigned speed = race->speed_q8 >> 8;
    unsigned review = grid->record_review;
    int review_now = review <= 1;
    grid->record_review = (uint8_t)(review_now ? RIVAL_REVIEW_PERIODS : review - 1);
#ifdef INDY_ORDERED_TRAFFIC
#ifdef INDY_ORDERED_MIXER
    if (review_now) grid->traffic_timer_phase = (uint16_t)next_traffic_phase(grid, pcm_active);
#else
    if (review_now) review_traffic_clock(grid, speed, pcm_active);
#endif
#ifdef INDY_SCHEDULED_MOTION
    indy_traffic_window_t events = *window;
#else
    indy_traffic_window_t events = indy_traffic_schedule(&grid->traffic_timer, speed, damaged, pcm_active, 0,
                                                         race->wall_hold || race->rival_hold, INDY_TRAFFIC_CHASE);
#endif
    int rear_timer = events.rear_cycle != 0;
#ifdef INDY_ORDERED_MIXER
    if (events.rear_cycle) indy_profile_ranked(INDY_PROFILE_REAR_SCHEDULE, events.rear_cycle);
    if (events.draw_cycle) indy_profile_ranked(INDY_PROFILE_DRAW_SCHEDULE, events.draw_cycle);
    int traffic_enabled = !race->wall_hold;
#ifdef INDY_SCHEDULED_THROTTLE
    /* 81:6BCC skips the entire traffic routine during the full-stop mode. */
    traffic_enabled &= race->rival_impact != INDY_IMPACT_STOP;
#endif
    rear_timer &= traffic_enabled;
    int frozen_bounds = race->rail_recovery || race->wall_hold || race->rival_impact == INDY_IMPACT_STOP;
    int phase_fast = speed >= 128 && !frozen_bounds && !race->rival_hold;
#ifdef INDY_STORED_CONTACTS
    phase_fast &= !race->camera_hold;
    unsigned previous_match = grid->bounds_match;
    /* 80:42FA/43BE/43CD reads the live record type after testing the
     * saved rectangle. The sprite still belongs to its last draw. */
    unsigned previous_type = 0, previous_sprite = 0;
    uint32_t previous_bounds = 0;
    if (previous_match && events.draw_cycle) {
        unsigned slot = (previous_match - 1) >> 1;
        previous_type = grid->records[slot].speed;
        previous_bounds = grid->rival_bounds[slot];
        previous_sprite = grid->rival_sprite[slot];
    }
    int sample_draw = events.draw_cycle && !frozen_bounds;
    int draw_after_rear = sample_draw && rear_timer && events.rear_cycle < events.draw_cycle;
    unsigned retain_retired = 0;
#ifdef INDY_SCHEDULED_MOTION
    unsigned motion_passes = events.before_rear + events.after_rear + events.after_draw;
#endif
    int draw_fraction = 0;
    if (sample_draw) {
        unsigned before_draw = events.before_rear + events.after_rear;
        /* A check ends the preceding pass, including its movement callback.
         * While a draw is in progress, elapsed cycles do not imply travel. */
        draw_fraction = before_draw ? 256 : 0;
        if (events.after_draw)
            draw_fraction = before_draw * 256u / (before_draw + events.after_draw);
        indy_profile_ranked(INDY_PROFILE_DRAW_PASSES, (before_draw << 16) | events.after_draw);
    }
    indy_rival_t draw_records[INDY_VISIBLE_RIVALS];
    unsigned draw_player = previous + (int)(player - previous) * draw_fraction / 256;
    int draw_lateral = previous_lateral + (race->lateral_q4 - previous_lateral) * draw_fraction / 256;
#endif
#ifdef INDY_SCHEDULED_THROTTLE
    unsigned draw_phase_extra = 0;
    if (sample_draw) {
        /* 81:754C advances E6 when the sampled movement crosses a page.
         * A modeled brake pulse also precedes a draw that ends the work. */
        draw_phase_extra = (draw_player >> 8) - (previous >> 8);
        if (!events.after_draw) draw_phase_extra += phase_brake;
    }
    if (phase_fast || draw_phase_extra)
        indy_grid_road_advance(grid, (phase_fast ? events.before_rear + events.after_rear : 0) + draw_phase_extra);
#else
    if (phase_fast)
        indy_grid_road_advance(grid, events.before_rear + events.after_rear);
#endif
#ifndef INDY_STORED_CONTACTS
    if (events.draw_cycle && !frozen_bounds)
        update_rival_bounds(grid, grid->records, previous, previous_lateral, race->steering_pose, cockpit, 0);
#endif
#endif
#else
    int rear_timer = review_now && review_traffic_clock(grid, speed, pcm_active) <
                                 rear_check_window(speed, damaged, pcm_active);
#endif
#ifndef INDY_SCHEDULED_THROTTLE
    unsigned rear_ordinary = rear_timer ? ordinary_rivals(grid) : 0;
#endif
#ifndef INDY_STORED_CONTACTS
    int contact_gap = RIVAL_CONTACT_WIDTH;
    unsigned contact_type = 0;
    int camera = indy_camera_q4(race);
#endif
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        indy_rival_t *record = &grid->records[i];
        int lane = record->lane;
#ifdef INDY_STORED_CONTACTS
        if (sample_draw) draw_records[i] = *record;
#endif
        if (lane == INDY_EMPTY_RIVAL) continue;
        unsigned type = record->speed;
#ifndef INDY_STORED_CONTACTS
        int start_gap = (int32_t)record->position - (int32_t)previous;
#endif
        int delta = ranked_record_travel(type, race, lane, damaged
#ifdef INDY_SCHEDULED_MOTION
                                         , motion_passes
#endif
                                         );
        record->position += delta;
#ifdef INDY_STORED_CONTACTS
        if (sample_draw) draw_records[i].position += delta * draw_fraction / 256;
#endif
#ifndef INDY_SCHEDULED_THROTTLE
        int gap = (int32_t)record->position - (int32_t)player;
        if (gap > 0) {
            int depth = rival_depth(player, record->position);
            if (review_now && (unsigned)depth >= INDY_RANKED_VIEW_DISTANCE) {
                record->lane = INDY_EMPTY_RIVAL;
#ifdef INDY_STORED_CONTACTS
                if (draw_after_rear) draw_records[i].lane = INDY_EMPTY_RIVAL;
#endif
            }
            continue;
        }

        if (review_now && rival_clearance(player, record->position) >= RIVAL_RANK_CLEARANCE) {
            if (type > 3) credit_ranked_pass(grid, lap);
            else if (type) {
                grid->hazard_contact_latched = 0;
#ifdef INDY_STORED_CONTACTS
                /* An ordinary depth pass can retire a special record after
                 * its rectangle phase already ran. Keep that write. */
                retain_retired |= 1u << i;
#endif
            }
            record->lane = INDY_EMPTY_RIVAL;
#ifdef INDY_STORED_CONTACTS
            if (draw_after_rear) draw_records[i].lane = INDY_EMPTY_RIVAL;
#endif
        }
#endif
#ifndef INDY_STORED_CONTACTS
        if (contact_gap != RIVAL_CONTACT_WIDTH || start_gap <= 0) continue;
        int lateral = camera - lane * 16;
        if (lateral <= -RIVAL_CONTACT_WIDTH || lateral >= RIVAL_CONTACT_WIDTH) continue;
        /* The cartridge dispatches the first overlapping slot, even if
         * that slot's impact handler then ignores the contact. */
        contact_gap = lateral;
        contact_type = type;
#endif
    }

#ifdef INDY_STORED_CONTACTS
    /* Sample both sides at the same fraction of the scheduled passes. */
    if (sample_draw && !draw_after_rear) {
#ifdef INDY_SCHEDULED_THROTTLE
        retain_retired = retire_at_draw(grid, draw_records, draw_player);
#endif
        update_rival_bounds(grid, draw_records, draw_player, draw_lateral, race->steering_pose, cockpit,
                            retain_retired);
    }
#endif
#ifdef INDY_SCHEDULED_THROTTLE
    /* 80:42C7 runs these handlers only after the loop reaches traffic.
     * A rear check is evidence of a pass even across a period boundary. */
    int traffic_pass = traffic_enabled && (motion_passes || rear_timer);
#else
    const int traffic_pass = 1;
#endif
    if (traffic_pass && !damaged && speed >= 129
#ifdef INDY_ORDERED_MIXER
        && !race->rail_recovery
#endif
        ) spawn_front_rival(grid, race, review_now, clock);
    if (traffic_pass && review_now && lap >= 2 && !race->wall_hold && !race->rival_hold
#ifdef INDY_ORDERED_MIXER
        && !race->rail_recovery
#endif
        )
        spawn_track_hazard(grid, race, clock);
#ifdef INDY_ORDERED_MIXER
    if (traffic_enabled) {
#ifdef INDY_SCHEDULED_THROTTLE
        advance_ranked_mixes(grid, clock, events.before_rear, &events.restart_pass);
#else
        advance_traffic_mixes(grid, clock, events.before_rear);
#endif
    }
#endif
    if (rear_timer) {
#ifdef INDY_ORDERED_MIXER
        indy_profile_ranked(INDY_PROFILE_REAR_CHECK, events.rear_cycle);
#endif
#ifdef INDY_SCHEDULED_THROTTLE
        /* The front handler and any preceding depth pass can change occupancy. */
        unsigned rear_ordinary = ordinary_rivals(grid);
#endif
        if (rear_attempt(grid, race, speed, rear_ordinary, damaged, manual))
            spawn_rear_rival(grid, race, damaged);
    }

#ifdef INDY_ORDERED_MIXER
    if (traffic_enabled) {
#ifdef INDY_SCHEDULED_THROTTLE
        advance_ranked_mixes(grid, clock, events.after_rear, &events.restart_pass);
#else
        advance_traffic_mixes(grid, clock, events.after_rear);
#endif
    }
    if (events.draw_cycle) {
#ifdef INDY_STORED_CONTACTS
        if (draw_after_rear) {
            /* An arrival has no travel in the earlier part of this period. */
            for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i)
                if (draw_records[i].lane == INDY_EMPTY_RIVAL)
                    draw_records[i] = grid->records[i];
#ifdef INDY_SCHEDULED_THROTTLE
            retain_retired = retire_at_draw(grid, draw_records, draw_player);
#endif
            update_rival_bounds(grid, draw_records, draw_player, draw_lateral, race->steering_pose, cockpit,
                                retain_retired);
        }
#endif
        /* 81:60EB reaches 60F8 during ranked rail repair. Release the
         * slots on the depth pass even while player motion is frozen. */
        if (frozen_bounds) {
            grid->bounds_match = 0;
            for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
                grid->rival_bounds[i] &= 0xffff0000u;
#ifdef INDY_STORED_CONTACTS
                grid->records[i].lane = INDY_EMPTY_RIVAL;
#else
                if (race->rail_recovery) grid->records[i].lane = INDY_EMPTY_RIVAL;
#endif
            }
        }
        advance_traffic_direction(grid, speed);
    }
    if (traffic_enabled) {
#ifdef INDY_SCHEDULED_THROTTLE
        advance_ranked_mixes(grid, clock, events.after_draw, &events.restart_pass);
#else
        advance_traffic_mixes(grid, clock, events.after_draw);
#endif
    }
    /* 81:751F advances on fast motion callbacks. 81:754C and
     * 81:78E2 also advance when motion carries or high-speed braking fires. */
    unsigned carries = (player >> 8) - (previous >> 8);
    unsigned phase_remaining = carries + phase_brake;
#ifdef INDY_SCHEDULED_THROTTLE
    phase_remaining -= draw_phase_extra;
#endif
    indy_grid_road_advance(grid, (phase_fast ? events.after_draw : 0) + phase_remaining);
    /* Moving a record leaves its last stored overlap unchanged. */
#ifndef INDY_STORED_CONTACTS
    grid->bounds_contact = race->wall_hold || race->rival_impact == INDY_IMPACT_STOP ? 0 : grid->bounds_match;
#endif
#else
    advance_traffic_random(grid, clock);
#endif
#ifdef INDY_STORED_CONTACTS
    grid->bounds_contact = 0;
    if (!race->wall_hold && race->rival_impact != INDY_IMPACT_STOP) {
        unsigned before_draw = events.before_rear + events.after_rear;
        if (events.draw_cycle && before_draw && previous_match)
            apply_stored_contact(grid, race, previous_match, previous_type, clock, cockpit,
                                 previous_bounds, previous_sprite);

        unsigned match = grid->bounds_match;
        if ((events.draw_cycle ? events.after_draw : before_draw) && match && !race->rival_hold) {
            unsigned slot = (match - 1) >> 1;
            int refreshed = apply_stored_contact(grid, race, match, grid->records[slot].speed,
                                                 clock, cockpit, grid->rival_bounds[slot],
                                                 grid->rival_sprite[slot]);
#ifdef INDY_SCHEDULED_THROTTLE
            /* The cartridge replay reached the next glancing response 40,804
             * cycles after the first, including the immediate depth redraw. */
            if (refreshed && events.followup_scan && grid->bounds_match) {
                match = grid->bounds_match;
                slot = (match - 1) >> 1;
                apply_stored_contact(grid, race, match, grid->records[slot].speed,
                                     clock, cockpit, grid->rival_bounds[slot],
                                     grid->rival_sprite[slot]);
            }
#else
            (void)refreshed;
#endif
        }
    }
#else
    if (contact_gap != RIVAL_CONTACT_WIDTH)
        rival_contact(race, contact_gap > -64 && contact_gap < 64, grid, contact_type, clock);
#endif
}

__attribute__((target("arm"), section(".iwram.code")))
void indy_grid_project(indy_grid_t *grid, unsigned player) {
    unsigned count = 0;
    for (unsigned i = 0; i < INDY_VISIBLE_RIVALS; ++i) {
        const indy_rival_t *record = &grid->records[i];
        if (record->lane == INDY_EMPTY_RIVAL) continue;
        int gap;
        unsigned band;
        if (record->position > player) {
            int depth = rival_depth(player, record->position);
            if ((unsigned)depth >= INDY_RANKED_VIEW_DISTANCE) continue;
            gap = (int)(record->position - player);
            band = (unsigned)depth >> 8;
        } else {
            unsigned clearance = rival_clearance(player, record->position);
            if (clearance >= RIVAL_RANK_CLEARANCE) continue;
            gap = -(int)clearance;
            band = clearance ? INDY_RIVAL_BEHIND_BAND : INDY_RIVAL_LEVEL_BAND;
        }

        indy_visible_rival_t rival = {(int16_t)gap, record->lane, (uint8_t)band};
        for (unsigned at = 0; at < count; ++at) {
            if (rival.gap < grid->visible[at].gap) {
                indy_visible_rival_t farther = grid->visible[at];
                grid->visible[at] = rival;
                rival = farther;
            }
        }
        grid->visible[count++] = rival;
    }
    while (count < INDY_VISIBLE_RIVALS)
        grid->visible[count++] = (indy_visible_rival_t){0, INDY_EMPTY_RIVAL, 0};
}

void indy_trial_rank(indy_trial_result_t *result, unsigned ticks, const uint16_t *times, uint32_t seed) {
    /* The cartridge advances its clock-driven RNG twice before selecting
     * two limits. Seed the native picks with the simulation step count. */
    seed = seed * 1664525u + 1013904223u;
    unsigned target = times[2 * ((seed >> 24) % 10)];
    seed = seed * 1664525u + 1013904223u;
    unsigned slow = times[2 * ((seed >> 24) % 10) + 1];
    unsigned step = (slow - target) / 44;
    if (ticks > UINT16_MAX) ticks = UINT16_MAX;
    unsigned rank = 34 + (ticks & 7);
    result->player_ticks = (uint16_t)ticks;
    for (unsigned i = 0; i < 32; ++i) {
        unsigned time = target;
        if (rank > 33 && ticks <= target) {
            rank = i + 1;
            time = ticks;
        }
        if (i < 3) result->fastest[i] = (uint16_t)time;
        if (i == 31) result->cutoff_ticks = (uint16_t)time;
        target += i % 3 == 0 ? 2 * step : step;
    }
    result->rank = (uint8_t)rank;
}

void indy_ranked_podium(indy_standings_t *standings, unsigned laps, unsigned phase,
                       const uint8_t *steps, uint16_t traffic_random) {
    int time = standings->ticks;
    int step = steps[phase + 2] | 0x20;
    int first, second, third;
    if (standings->retired) {
        /* 80:4F95 reads F0 and F1 as left by the last traffic update. */
        int lap_time = 800 + ((traffic_random >> 8) & 127);
        step = lap_time & 255;
        first = (traffic_random & 255) + (int)laps * lap_time;
        second = first + step;
        third = first + 3 * step;
    } else if (standings->place == 1) {
        first = time;
        second = time + step;
        third = time + 3 * step;
    } else if (standings->place == 2) {
        first = time - step;
        second = time;
        third = time + 2 * step;
    } else if (standings->place == 3) {
        second = time - steps[phase];
        first = second - step;
        third = time;
    } else {
        first = time - 5 * step;
        second = time - 3 * step;
        third = time - step;
    }
    standings->podium[0] = (uint16_t)first;
    standings->podium[1] = (uint16_t)second;
    standings->podium[2] = (uint16_t)third;
}
