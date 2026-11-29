#include "native_timeline.h"

#ifdef INDY_ORDERED_TRAFFIC
enum { TRAFFIC_DRAW_CYCLES = 80000, DAMAGED_REAR_PCM_WINDOW = 116 };

typedef struct {
    uint16_t cycles, video_remainder, video_passes;
} traffic_loop_t;

enum { TRAFFIC_ROLL, TRAFFIC_HOLD, TRAFFIC_STOP, TRAFFIC_LOW_SPEED, TRAFFIC_DRIVING };

#define TRAFFIC_SPAN(cycles) {cycles, TRAFFIC_VIDEO_CYCLES % (cycles), TRAFFIC_VIDEO_CYCLES / (cycles)}
static const traffic_loop_t traffic_loops[][2] = {
    [TRAFFIC_ROLL] = {TRAFFIC_SPAN(3146), TRAFFIC_SPAN(8849)},
    [TRAFFIC_HOLD] = {TRAFFIC_SPAN(2994), TRAFFIC_SPAN(8967)},
    [TRAFFIC_STOP] = {TRAFFIC_SPAN(4297), TRAFFIC_SPAN(12281)},
    [TRAFFIC_LOW_SPEED] = {TRAFFIC_SPAN(5201), TRAFFIC_SPAN(16446)},
    [TRAFFIC_DRIVING] = {TRAFFIC_SPAN(5755), TRAFFIC_SPAN(16446)},
};

#ifdef INDY_ORDERED_MIXER
static const traffic_loop_t qualifying_loops[][2] = {
    [TRAFFIC_ROLL] = {TRAFFIC_SPAN(3296), TRAFFIC_SPAN(9315)},
    [TRAFFIC_HOLD] = {TRAFFIC_SPAN(3463), TRAFFIC_SPAN(10383)},
    [TRAFFIC_STOP] = {TRAFFIC_SPAN(4039), TRAFFIC_SPAN(4039 * 3)},
    [TRAFFIC_LOW_SPEED] = {TRAFFIC_SPAN(4937), TRAFFIC_SPAN(4937 * 3)},
    [TRAFFIC_DRIVING] = {TRAFFIC_SPAN(4969), TRAFFIC_SPAN(4969 * 3)},
};

/* Measured at 80:4227, the timer-slot write at 80:4E30, and the
 * following drawing check. Scene work continues after the timer is armed. */
typedef struct {
    uint32_t before_rearm, after_rearm;
} traffic_draw_timing_t;

static const traffic_draw_timing_t ranked_draw_timing[][2] = {
    [TRAFFIC_ROLL] = {{76900, 21600}, {463400, 58900}},
    [TRAFFIC_HOLD] = {{77000, 21500}, {220200, 64900}},
    [TRAFFIC_STOP] = {{76600, 22800}, {208800, 62600}},
    [TRAFFIC_LOW_SPEED] = {{78300, 23700}, {210500, 66800}},
    [TRAFFIC_DRIVING] = {{79500, 24400}, {215800, 67500}},
};
#endif

static unsigned ordered_rear_window(unsigned speed, int damaged, int pcm) {
    if (damaged) return pcm ? DAMAGED_REAR_PCM_WINDOW : 1113;
    if (speed <= 60) return pcm ? 2313 : 826;
    return pcm ? 3741 : 1086;
}

#ifdef INDY_ORDERED_MIXER
static void count_traffic_mixes(indy_traffic_window_t *events, unsigned first, unsigned last,
                                const traffic_loop_t *loop, unsigned rear) {
    if (!rear && last == TRAFFIC_VIDEO_CYCLES && first < loop->cycles) {
        events->before_rear += loop->video_passes + (first <= loop->video_remainder);
        return;
    }
    for (unsigned check = first; check <= last; check += loop->cycles) {
        if (rear && check > rear) ++events->after_rear;
        else ++events->before_rear;
    }
}
#endif

static inline unsigned traffic_tick_in(indy_traffic_timer_t *timer, int pcm, unsigned period) {
    unsigned tick = timer->tick_in;
    if (pcm != timer->pcm) {
        const unsigned old_service = (timer->pcm ? TRAFFIC_PCM_TICK : TRAFFIC_BIOS_TICK) / 10;
        unsigned services = 1;
        while (tick > old_service) {
            tick -= old_service;
            ++services;
        }
        /* Keep the ten-service divider, restart the sample/service phase. */
        tick = services * (period / 10);
        timer->pcm = (uint8_t)pcm;
    }
    return tick;
}

#ifdef INDY_SCHEDULED_THROTTLE
void indy_traffic_idle(indy_traffic_timer_t *timer, int pcm) {
    const unsigned period = pcm ? TRAFFIC_PCM_TICK : TRAFFIC_BIOS_TICK;
    unsigned tick = traffic_tick_in(timer, pcm, period);
    if (tick <= TRAFFIC_VIDEO_CYCLES) {
        tick += period;
        if (timer->ticks) --timer->ticks;
    }
    timer->tick_in = tick - TRAFFIC_VIDEO_CYCLES;
}
#endif

/* The two-tick slot is free-running on the cartridge service clock. A
 * successful draw check schedules a rearm after the simulated draw cost.
 * GBA OBJ and tile updates do not advance this clock. */
#ifdef INDY_ORDERED_MIXER
__attribute__((target("arm"), section(".iwram.code")))
#endif
indy_traffic_window_t indy_traffic_schedule(indy_traffic_timer_t *timer, unsigned speed, int damaged,
                                           int pcm, int rolling, int impact, int scene) {
    int qualifying = scene == INDY_TRAFFIC_QUALIFYING;
    unsigned path = rolling ? TRAFFIC_ROLL : impact ? TRAFFIC_HOLD : !speed ? TRAFFIC_STOP :
                    speed <= 60 ? TRAFFIC_LOW_SPEED : TRAFFIC_DRIVING;
    const traffic_loop_t *loop = &traffic_loops[path][pcm];
    unsigned draw_cycles = TRAFFIC_DRAW_CYCLES;
    unsigned after_rearm = loop->cycles;
#ifdef INDY_ORDERED_MIXER
    if (qualifying) {
        loop = &qualifying_loops[path][pcm];
        draw_cycles = 60000;
        after_rearm = loop->cycles;
    } else {
        draw_cycles = ranked_draw_timing[path][pcm].before_rearm;
        after_rearm = ranked_draw_timing[path][pcm].after_rearm;
    }
#else
    (void)qualifying;
#endif
#ifdef INDY_SCHEDULED_THROTTLE
    if (!qualifying && damaged && path == TRAFFIC_DRIVING && !pcm && speed >= 128 && speed < 192) {
        /* At damage 32 the front and rear traffic routines take separate
         * paths. Most 80:4227 intervals at the 160 mph cap are 5,800–5,900 cycles. */
        static const traffic_loop_t damaged_speed = TRAFFIC_SPAN(5850);
        loop = &damaged_speed;
    }

    /* Switching cameras bypasses player input and movement, but leaves the
     * ranked drawing timer running. The BIOS route has its own pass cost. */
    if (impact >= INDY_TRAFFIC_WALL) {
        draw_cycles = indy_wall_draw_cycles(impact, pcm);
    } else if (!qualifying && impact == INDY_TRAFFIC_CAMERA && !pcm) {
        static const traffic_loop_t camera_loop = TRAFFIC_SPAN(4954);
        loop = &camera_loop;
        draw_cycles = 81920;
        after_rearm = 23600;
    } else if (scene == INDY_TRAFFIC_COCKPIT && !pcm && path >= TRAFFIC_LOW_SPEED) {
        /* 80:5835 selects the cockpit draw at 5961 before the slot write
         * at 4E30. The measured post-rearm delay is shared across views. */
        draw_cycles = path == TRAFFIC_LOW_SPEED ? 85000 : 84600;
    }
#endif
    unsigned span = loop->cycles;
    const unsigned period = pcm ? TRAFFIC_PCM_TICK : TRAFFIC_BIOS_TICK;
    unsigned tick = traffic_tick_in(timer, pcm, period);

    unsigned rearm = timer->rearm_in;
    unsigned ticks = timer->ticks;
    unsigned rear = timer->rear_in;
    unsigned draw = timer->draw_in;
#ifdef INDY_SCHEDULED_THROTTLE
    unsigned steer = timer->steer_in;
    int steer_enabled = !qualifying && !rolling && !impact && speed && !pcm;
    if (!steer_enabled) steer = 0;
#endif
#ifdef INDY_ORDERED_MIXER
    unsigned first_mix = rearm ? TRAFFIC_VIDEO_CYCLES + 1 : draw ? draw : span;
    unsigned last_mix = TRAFFIC_VIDEO_CYCLES;
    unsigned resume_mix = TRAFFIC_VIDEO_CYCLES + 1;
    unsigned ready = timer->ready_in;
    int draw_ready = ready && ready <= TRAFFIC_VIDEO_CYCLES;
    if (draw_ready) first_mix = last_mix = ready;
#endif
    int tick_before_rearm = 0;
    if (rearm && rearm <= TRAFFIC_VIDEO_CYCLES) {
        ticks = 2;
        tick_before_rearm = tick < rearm;
        draw = rearm + after_rearm;
#ifdef INDY_ORDERED_MIXER
        if (draw_ready) resume_mix = draw;
        else first_mix = draw;
#endif
        rearm = 0;
    }
    if (!tick_before_rearm && tick <= TRAFFIC_VIDEO_CYCLES && ticks && !--ticks) {
        unsigned next_draw = draw;
        while (next_draw <= tick) next_draw += span;
#ifdef INDY_ORDERED_MIXER
        if (next_draw < last_mix) last_mix = next_draw;
        ready = next_draw;
        draw_ready = next_draw <= TRAFFIC_VIDEO_CYCLES;
#endif
        /* These windows approximate the time available to the rear check
         * for each path. The event can straddle a display period. */
        if (!qualifying) {
            unsigned window = ordered_rear_window(speed, damaged, pcm);
            if (next_draw <= tick + span && tick + span - next_draw < window)
                rear = next_draw - span + window;
        }
#ifdef INDY_SCHEDULED_THROTTLE
        /* 81:745B checks after traffic and forward travel. Compare the expiry
         * with the steering callback in the pass whose draw check was busy. */
        if (steer_enabled) {
            unsigned offset = speed <= 128 ? 2554 : 2743;
            unsigned until_draw = next_draw - tick;
            if (until_draw <= span && span - until_draw < offset)
                steer = next_draw - span + offset;
        }
#endif
        rearm = next_draw + draw_cycles;
        if (rearm <= TRAFFIC_VIDEO_CYCLES) {
            ticks = 2;
            draw = rearm + after_rearm;
#ifdef INDY_ORDERED_MIXER
            resume_mix = draw;
#endif
            rearm = 0;
        }
    }

    if (tick <= TRAFFIC_VIDEO_CYCLES) tick += period;
    timer->tick_in = tick - TRAFFIC_VIDEO_CYCLES;
    timer->rearm_in = rearm ? rearm - TRAFFIC_VIDEO_CYCLES : 0;
    if (rearm) draw = 0;
    else if (draw >= TRAFFIC_VIDEO_CYCLES) draw -= TRAFFIC_VIDEO_CYCLES;
    else {
        draw += span - loop->video_remainder;
        while (draw >= span) draw -= span;
    }
    timer->draw_in = draw;
    timer->rear_in = rear > TRAFFIC_VIDEO_CYCLES ? (uint16_t)(rear - TRAFFIC_VIDEO_CYCLES) : 0;
    timer->ticks = (uint8_t)ticks;
    indy_traffic_window_t events = {.rear_cycle = rear <= TRAFFIC_VIDEO_CYCLES ? rear : 0};
#ifdef INDY_SCHEDULED_THROTTLE
    timer->steer_in = steer > TRAFFIC_VIDEO_CYCLES ? (uint16_t)(steer - TRAFFIC_VIDEO_CYCLES) : 0;
    events.steer_ready = steer && steer <= TRAFFIC_VIDEO_CYCLES;
#endif
#ifdef INDY_ORDERED_MIXER
    timer->ready_in = ready > TRAFFIC_VIDEO_CYCLES ? (uint16_t)(ready - TRAFFIC_VIDEO_CYCLES) : 0;
    /* Charge the ordinary mix at the next draw check. That check marks
     * completion of the preceding pass, including its rear handler. */
    count_traffic_mixes(&events, first_mix, last_mix, loop, rear);
    for (unsigned check = resume_mix; check <= TRAFFIC_VIDEO_CYCLES; check += span)
        ++events.after_draw;
    events.draw_cycle = draw_ready ? ready : 0;
#ifdef INDY_SCHEDULED_THROTTLE
    /* Keep the remaining cycles after the first complete pass for a
     * contact that redraws the rectangles and returns to the main loop. */
    if (!draw_ready && first_mix <= last_mix)
        events.followup_scan = last_mix - first_mix >= 40804;
#endif
#endif
    return events;
}

#undef TRAFFIC_SPAN
#endif
