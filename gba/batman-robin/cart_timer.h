#ifndef BATMAN_CART_TIMER_H
#define BATMAN_CART_TIMER_H

#include <stdint.h>

// Crystal clocks per timer 1 overflow (TM1D times the TM1C prescaler).
enum { CART_NORMAL = 24*1024, CART_WAVE = 21*1024, CART_PCM = 208 };

typedef struct {
    uint16_t period, elapsed;
    uint8_t value, b4, ac, ad, flags;
} CartTimer;

// The BIOS sets B4 to ten at 2115 but preserves 0112 across the handoff.
static inline CartTimer cart_timer_init(unsigned value, unsigned b4) {
    return (CartTimer){.period=CART_NORMAL, .value=value, .b4=b4};
}

// Only a write to TM1C/TM1D restarts the hardware interval. The menu,
// pause, room change and Continue do not reinitialise either game counter.
static inline void cart_timer_mode(CartTimer *t, unsigned period) {
    t->period = period;
    t->elapsed = 0;
    if (period == CART_PCM) {
        t->ac = 3;   // 20:58C8
        t->ad = 40;  // 20:58CB
    }
}

static inline void cart_timer_bios_pcm(CartTimer *t) {
    cart_timer_mode(t,CART_PCM);
    t->ad = 118; // BIOS 05:56C5, then 40 at 35D0
}

static inline void cart_timer_bios_restore(CartTimer *t) {
    cart_timer_mode(t,CART_NORMAL);
    t->b4 = 10; // 2398 calls 210C including 2115, unlike 20:5909
}

// The last sample may restore the BIOS vector before AD is decremented.
static inline int cart_timer_dac_ready(CartTimer *t) {
    if (--t->ac) return 0;
    t->ac = 3;
    return 1;
}

static inline unsigned cart_timer_tick(CartTimer *t) {
    // Wave refill joins the normal vector at 20:5ED5.
    if (t->flags & 0x90) return 0;
    ++t->value;
    if (--t->b4) return 0;
    t->b4 = 10;
    return 1;
}

static inline unsigned cart_timer_sample(CartTimer *t) {
    if (--t->ad) return 0;
    t->ad = 40;
    return cart_timer_tick(t);
}

static inline unsigned cart_timer_irq(CartTimer *t) {
    if (t->period != CART_PCM) return cart_timer_tick(t);
    return cart_timer_dac_ready(t) ? cart_timer_sample(t) : 0;
}

// Split at changes of interrupt enable, mode or A8. A masked overflow is
// lost, but the hardware prescaler continues to run.
static inline unsigned cart_timer_advance(CartTimer *t, unsigned clocks, int enabled) {
    unsigned updates = 0;
    while (clocks >= (unsigned)t->period - t->elapsed) {
        clocks -= t->period - t->elapsed;
        t->elapsed = 0;
        if (enabled) updates += cart_timer_irq(t);
    }
    t->elapsed += clocks;
    return updates;
}

#endif
