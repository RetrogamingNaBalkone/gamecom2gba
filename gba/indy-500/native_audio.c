#include "../palette.h"
#include "native_race.h"
#include "sound_fifo.h"

enum {
    VBLANK_IRQ = 1, AUDIO_LATCH_IRQ = 1 << 2,
    DISPSTAT_VBLANK_IRQ = 1 << 3, DISPSTAT_VCOUNT_IRQ = 1 << 5,
    AUDIO_LATCH_SCANLINE = 192,
    GBA_CLOCK_HZ = 1 << 24,
    SHORT_IMPACT_PITCH = 7 * 8 + 1,
    IMPACT_WAVE_PERIOD = 0x2ff - 1, IMPACT_NOISE_PERIOD = 0x4aa - 1,
    IMPACT_NOISE_LEVEL = 0x2f & 31
};

static void race_palette(void) {
    volatile uint16_t *bg = (volatile uint16_t *)0x05000000;
    palette_copy();
    bg[0] = picker.color[1];
    bg[7] = bg[256+7] = bg[272+7] = picker.color[2];
    for (unsigned i = 1; i <= 4; ++i) bg[272+i] = picker.color[i];
}

static int16_t engine_wave[2][32] __attribute__((section(".iwram.audio")));
static int8_t impact_wave[32] __attribute__((section(".iwram.audio")));
static uint32_t start_sample_timer __attribute__((section(".iwram.audio"))) =
    0x00800000u | (uint16_t)-INDY_FIFO_TIMER_PERIOD;
static const uint8_t *gear_base;
static const uint32_t *engine_pitch;
static uint16_t pcm_codebook[128] __attribute__((section(".iwram_scratch")));
static const struct { unsigned offset, bytes; } *effects;
static unsigned pending_pitch, pending_screen, pending_effect;
static volatile union {
    uint32_t word;
    uint16_t screen_pitch;
} audio_frame;
static unsigned pitch_index, audio_screen, effect_request;
volatile uint8_t native_audio_effect;
volatile uint16_t native_traffic_clock;
volatile uint32_t indy_vblank_frame;
volatile uint32_t indy_vblank_samples[INDY_FRAME_HISTORY];
static uint32_t traffic_clock_phase;
static unsigned previous_screen;
static unsigned phase0 __attribute__((section(".iwram.audio")));
static unsigned phase1 __attribute__((section(".iwram.audio")));
static unsigned step0 __attribute__((section(".iwram.audio")));
static unsigned step1 __attribute__((section(".iwram.audio")));
static unsigned impact_noise_phase, impact_noise_output;
static uint32_t impact_noise_lfsr = 0x89abcdef;
static struct {
    const uint8_t *data;
    unsigned position, length, phase, code, level;
    int output;
} pcm __attribute__((section(".iwram.audio")));

__attribute__((target("arm"), section(".iwram.code"), noinline)) static unsigned pcm_fill(void) {
    const uint8_t *data = pcm.data;
    unsigned position = pcm.position, length = pcm.length, phase = pcm.phase, code = pcm.code;
    int level = (int)pcm.level, output = pcm.output;
    unsigned words = 0;
    do {
        uint32_t word = 0;
        for (unsigned lane = 0; lane < 4 && position < length; ++lane) {
            phase += INDY_SAMPLE_CYCLES;
            if (phase >= INDY_PCM_CYCLES) {
                phase -= INDY_PCM_CYCLES;
                unsigned nibble = (data[position >> 1] >> ((position & 1) * 4)) & 15;
                ++position;
                output = (level - 128) / 2;
                unsigned entry = pcm_codebook[((nibble >> 1) | code) & 127];
                code = entry >> 8;
                int delta = entry & 255;
                level += (nibble & 1) ? -delta : delta;
                if (level < 0) level = 0;
                if (level > 255) level = 255;
            }
            word |= (uint32_t)(uint8_t)output << (lane * 8);
        }
        /* Pad only the final PCM word. The caller can fill later words with the engine. */
        SND32(0x040000a0) = word;
        ++words;
    } while (words < INDY_FIFO_HALF / 4 && position < length);

    pcm.position = position;
    pcm.phase = phase;
    pcm.code = code;
    pcm.level = (unsigned)level;
    pcm.output = output;
    return words;
}

static inline int engine_sample(unsigned *a, unsigned *b, unsigned step0, unsigned step1) {
    int mixed = engine_wave[0][*a >> 16] + engine_wave[1][*b >> 16];
    *a = (*a + step0) & ((32u << 16) - 1);
    *b = (*b + step1) & ((32u << 16) - 1);
    return mixed / 8;
}

/* 81:73D2 selects two quiet waves and the louder SG2 channel during
 * impact mode 6. PCM still owns the output while a sample plays. */
__attribute__((target("arm"), section(".iwram.code"), noinline))
static void impact_fill(unsigned words) {
    unsigned a = phase0, b = phase1;
    unsigned phase = impact_noise_phase, noise = impact_noise_output;
    uint32_t state = impact_noise_lfsr;
    const unsigned step = (INDY_SAMPLE_CYCLES << 16) / IMPACT_WAVE_PERIOD;
    for (unsigned i = words; i < INDY_FIFO_HALF / 4; ++i) {
        uint32_t packed = 0;
        for (unsigned lane = 0; lane < 4; ++lane) {
            phase += INDY_SAMPLE_CYCLES;
            if (phase >= IMPACT_NOISE_PERIOD) {
                phase -= IMPACT_NOISE_PERIOD;
                uint32_t next = indy_noise_shift(state, 1);
                noise ^= (state ^ next) & 1;
                state = next;
            }
            int sample = 2 * impact_wave[a >> 16] + 4 * impact_wave[b >> 16] +
                         (noise ? 7 : -8) * IMPACT_NOISE_LEVEL;
            a = (a + step) & ((32u << 16) - 1);
            b = (b + step) & ((32u << 16) - 1);
            packed |= (uint32_t)(uint8_t)(sample / 8) << (lane * 8);
        }
        SND32(0x040000a0) = packed;
    }
    phase0 = a;
    phase1 = b;
    impact_noise_lfsr = state;
    impact_noise_phase = phase;
    impact_noise_output = noise;
}

__attribute__((target("arm"), always_inline)) static inline void engine_refill(void) {
    unsigned screen = audio_screen;
    unsigned effect = native_audio_effect;
    unsigned request = effect_request;
    if (request) {
        effect = request;
        pcm.data = (const uint8_t *)effects + effects[effect].offset;
        pcm.position = 0;
        pcm.length = effects[effect].bytes * 2;
        pcm.phase = INDY_PCM_CYCLES - INDY_SAMPLE_CYCLES;
        pcm.code = 0x7e;
        pcm.level = 128;
        pcm.output = 0;
        effect_request = 0;
    }
    if (!request && screen != previous_screen &&
        (previous_screen == INDY_RACING || previous_screen == INDY_INTRO || previous_screen == INDY_STARTUP))
        effect = 0;
    previous_screen = screen;
    unsigned words = effect ? pcm_fill() : 0;
    if (effect && pcm.position == pcm.length) effect = 0;
    native_audio_effect = (uint8_t)effect;
    if (words == INDY_FIFO_HALF / 4) return;
    if (pitch_index == SHORT_IMPACT_PITCH) {
        impact_fill(words);
        return;
    }
    unsigned first = step0, second = step1;
    if (!first || !second) {
        for (unsigned i = words; i < INDY_FIFO_HALF / 4; ++i)
            SND32(0x040000a0) = 0;
        return;
    }
    unsigned a = phase0, b = phase1;
    for (unsigned i = words; i < INDY_FIFO_HALF / 4; ++i) {
        uint32_t packed = 0;
        for (unsigned lane = 0; lane < 4; ++lane)
            packed |= (uint32_t)(uint8_t)engine_sample(&a, &b, first, second) << (lane * 8);
        SND32(0x040000a0) = packed;
    }
    phase0 = a;
    phase1 = b;
}

__attribute__((target("arm"), section(".iwram.code"))) static void engine_irq(void) {
    unsigned pending = SND16(0x04000202) & (INDY_TIMER1_IRQ | VBLANK_IRQ | AUDIO_LATCH_IRQ);
    SND16(0x04000202) = (uint16_t)pending;
    if (pending & VBLANK_IRQ) {
        /* End the scanline transfers even if the main loop skips a frame.
         * Their source addresses have advanced to the end of the tables. */
        SND16(0x040000ba) = 0; /* road DMA0 */
        /* The traffic mixer uses elapsed time from the display clock.
         * Count full periods from the first VBlank handled after the title draw. */
        traffic_clock_phase += INDY_FRAME_CYCLES;
        if (traffic_clock_phase >= GBA_CLOCK_HZ) {
            traffic_clock_phase -= GBA_CLOCK_HZ;
            unsigned clock = native_traffic_clock + 1;
            if ((clock & 255) == 60) clock += 256 - 60;
            native_traffic_clock = clock == (60 << 8) ? 0 : (uint16_t)clock;
        }
    }
    if (pending & AUDIO_LATCH_IRQ) {
        uint32_t frame = audio_frame.word;
        audio_screen = frame & 255;
        unsigned pitch = audio_screen == INDY_RACING ? (frame >> 8) & 255 : 0;
        if (pitch != pitch_index) {
            pitch_index = pitch;
            if (pitch && pitch != SHORT_IMPACT_PITCH) {
                step0 = engine_pitch[(pitch - 1) * 2];
                step1 = engine_pitch[(pitch - 1) * 2 + 1];
            } else {
                step0 = step1 = 0;
            }
        }
        if (frame >> 16) effect_request = frame >> 16;
        audio_frame.word = frame & 0xffff;
    }
    if (pending & INDY_TIMER1_IRQ) engine_refill();
    if (pending & VBLANK_IRQ) {
        uint32_t frame = indy_vblank_frame + 1;
        unsigned keys = (unsigned)~SND16(0x04000130) & INDY_KEY_MASK;
        unsigned before = picker.index;
        keys = palette_keys(keys, PICK_NORMAL);
        if (before != picker.index) race_palette();
        unsigned pcm_active = native_audio_effect ? INDY_FRAME_PCM_ACTIVE : 0;
        /* Publish the sound state after any FIFO refill on this same edge. */
        indy_vblank_samples[frame % INDY_FRAME_HISTORY] = (native_traffic_clock << 16) | pcm_active | keys;
        indy_vblank_frame = frame;
        SND16(0x03007ff8) |= VBLANK_IRQ;
    }
}

void indy_engine_init(const uint8_t *assets) {
    palette_start();
    race_palette();
    const uint8_t *wave = assets + INDY_ENGINE_WAVE;
    for (unsigned i = 0; i < 32; ++i) {
        unsigned phase = i << 16;
        engine_wave[0][i] = (int16_t)indy_wave_sample(wave, &phase, 0, 16);
        engine_wave[1][i] = (int16_t)indy_wave_sample(wave, &phase, 0, 31);
        impact_wave[i] = (int8_t)indy_wave_sample(wave, &phase, 0, 1);
    }
    gear_base = assets + INDY_GEAR_BASE;
    engine_pitch = (const uint32_t *)(assets + INDY_ENGINE_PITCH);
    const uint16_t *codebook = (const uint16_t *)(assets + INDY_PCM_CODEBOOK);
    for (unsigned i = 0; i < sizeof pcm_codebook / sizeof pcm_codebook[0]; ++i)
        pcm_codebook[i] = codebook[i];
    effects = (const void *)(assets + INDY_AUDIO_EFFECTS);
    indy_fifo_prepare(engine_irq);
    SND16(0x04000106) = 0x00c4; /* Timer 1 counts samples from Timer 0. */
    /* DMA2 starts Timer 0 on the next VBlank, at a fixed phase before the CPU handles the IRQ. */
    SND32(0x040000c8) = (uintptr_t)&start_sample_timer;
    SND32(0x040000cc) = 0x04000100;
    SND32(0x040000d0) = 0x94000001u;
    SND16(0x04000202) = VBLANK_IRQ | AUDIO_LATCH_IRQ;
    SND16(0x04000004) = (AUDIO_LATCH_SCANLINE << 8) | DISPSTAT_VBLANK_IRQ | DISPSTAT_VCOUNT_IRQ;
    SND16(0x04000200) = INDY_TIMER1_IRQ | VBLANK_IRQ | AUDIO_LATCH_IRQ;
    SND16(0x04000208) = 1;
}

void indy_audio_screen(unsigned screen) {
    pending_screen = screen;
}

void indy_audio_event(unsigned effect) {
    pending_effect = effect;
}

void indy_engine_speed(unsigned mph, unsigned gear, int short_impact) {
    if (short_impact) {
        pending_pitch = SHORT_IMPACT_PITCH;
        return;
    }
    unsigned base = gear_base[gear];
    unsigned rpm = mph > base ? (mph - base) >> 4 : 0;
    pending_pitch = mph ? 1 + 8 * gear + (rpm < 8 ? rpm : 7) : 0;
}

void indy_audio_commit(void) {
    unsigned state = pending_screen | (pending_pitch << 8);
    if (pending_effect || (audio_frame.screen_pitch & 255) != pending_screen) {
        /* Publish the new cue and its state together, or discard the old screen's cue. */
        audio_frame.word = state | (pending_effect << 16);
        pending_effect = 0;
    } else {
        /* A same-screen update must leave any unlatched cue for the IRQ.
         * A halfword store avoids a read-modify-write race with its clear. */
        audio_frame.screen_pitch = (uint16_t)state;
    }
}
