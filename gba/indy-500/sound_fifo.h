#ifndef INDY_SOUND_FIFO_H
#define INDY_SOUND_FIFO_H

#include <stdint.h>

#define SND16(address) (*(volatile uint16_t *)(address))
#define SND32(address) (*(volatile uint32_t *)(address))

enum {
    INDY_FIFO_HALF = 16, INDY_FIFO_TIMER_PERIOD = 2048, INDY_TIMER1_IRQ = 1 << 4,
    INDY_SAMPLE_CYCLES = 600, INDY_PCM_CYCLES = 624
};

static inline unsigned indy_pcm_predict(const uint8_t *codebook, unsigned nibble,
                                        unsigned *code, unsigned level) {
    unsigned index = (uint8_t)(((nibble >> 1) | *code) << 1);
    int delta = codebook[index];
    *code = codebook[index + 1];
    int next = (int)level + ((nibble & 1) ? -delta : delta);
    return next < 0 ? 0 : next > 255 ? 255 : (unsigned)next;
}

static inline int indy_wave_sample(const uint8_t *table, unsigned *phase, unsigned increment, unsigned volume) {
    unsigned step = *phase >> 16;
    *phase = (*phase + increment) & ((32u << 16) - 1);
    uint8_t wave = table[step >> 1];
    int value = (step & 1) ? wave >> 4 : wave & 15;
    return (value - 8) * (int)volume;
}

/* At most sixteen shifts keep the new bits away from every feedback tap. */
static inline uint32_t indy_noise_shift(uint32_t state, unsigned steps) {
    uint32_t taps = state ^ (state >> 5) ^ (state >> 8) ^ (state >> 13);
    return (state >> steps) | ((taps & ((1u << steps) - 1)) << (32 - steps));
}

static inline void indy_fifo_prepare(void (*irq)(void)) {
    SND16(0x04000208) = 0;
    SND32(0x03007ffc) = (uintptr_t)irq;
    SND16(0x04000084) = 0x80;
    SND16(0x04000088) = 0x0200;
    SND16(0x04000082) = 0x0b04;
    for (unsigned i = 0; i < 8; ++i) SND32(0x040000a0) = 0;
    SND16(0x04000202) = INDY_TIMER1_IRQ;
    SND16(0x04000104) = (uint16_t)-INDY_FIFO_HALF;
    SND16(0x04000100) = (uint16_t)-INDY_FIFO_TIMER_PERIOD;   /* 8192 samples per second */
}

static inline void indy_fifo_run_clock(void) {
    SND16(0x04000106) = 0x00c4;
    SND16(0x04000102) = 0x0080;
}

static inline void indy_fifo_start(void (*irq)(void)) {
    indy_fifo_prepare(irq);
    SND16(0x04000200) = INDY_TIMER1_IRQ;
    indy_fifo_run_clock();
    SND16(0x04000208) = 1;
}

#endif
