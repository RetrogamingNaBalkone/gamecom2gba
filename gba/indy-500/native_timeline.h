#ifndef INDY_NATIVE_TIMELINE_H
#define INDY_NATIVE_TIMELINE_H

#include <stdint.h>

enum { TRAFFIC_VIDEO_CYCLES = 82287, TRAFFIC_BIOS_TICK = 245760, TRAFFIC_PCM_TICK = 249600 };
enum { INDY_TRAFFIC_NORMAL, INDY_TRAFFIC_IMPACT, INDY_TRAFFIC_CAMERA };
#ifdef INDY_SCHEDULED_THROTTLE
enum { INDY_TRAFFIC_WALL = INDY_TRAFFIC_CAMERA + 1 };

/* Wall draws cost more in the curved sections. This is the time from a
 * ready draw check to the slot-2 rearm, including the crash drawing path. */
static inline unsigned indy_wall_draw_cycles(unsigned mode, int pcm) {
    static const uint32_t cycles[][2] = {
        {73500, 217200}, {74800, 221800}, {76500, 226500}, {80000, 239000}, {84000, 250500}
    };
    return cycles[mode - INDY_TRAFFIC_WALL][pcm];
}
#endif

#ifdef INDY_ORDERED_TRAFFIC
enum { INDY_TRAFFIC_CHASE, INDY_TRAFFIC_QUALIFYING, INDY_TRAFFIC_COCKPIT };

typedef struct {
    uint32_t tick_in, rearm_in, draw_in;
    uint16_t rear_in, ready_in;
    uint8_t ticks, pcm;
#ifdef INDY_SCHEDULED_THROTTLE
    uint16_t steer_in;
#endif
} indy_traffic_timer_t;

/* Offsets are relative to the start of this simulated period. Zero denotes
 * an absent event. Mixer passes remain grouped between state changes. */
typedef struct {
    uint32_t rear_cycle;
#ifdef INDY_ORDERED_MIXER
    uint32_t draw_cycle;
    uint8_t before_rear, after_rear, after_draw;
#ifdef INDY_SCHEDULED_THROTTLE
    uint8_t steer_ready;
    uint8_t followup_scan, restart_pass;
#endif
#endif
} indy_traffic_window_t;

indy_traffic_window_t indy_traffic_schedule(indy_traffic_timer_t *timer, unsigned speed,
                                           int damaged, int pcm, int rolling, int impact, int scene);
#ifdef INDY_SCHEDULED_THROTTLE
void indy_traffic_idle(indy_traffic_timer_t *timer, int pcm);
#endif
#endif

#endif
