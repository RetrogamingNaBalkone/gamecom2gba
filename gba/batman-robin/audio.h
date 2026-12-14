// Timer 0 clocks exactly 304 FIFO samples in 280896 cycles.
enum { BLOCK = 304 };
typedef struct {
    const uint32_t *score;
    unsigned phase, step, left, gain, env, level;
} Voice;

typedef struct {
    int8_t buffer[2][BLOCK+32];
    unsigned bank, running, hold, song, delay, clock, tick;
    Voice voice[2];
    const uint8_t *sample;
    unsigned effect, length, pos, rate, gap, repeat;
    int8_t music[2][BLOCK+32];
    unsigned cue, cue_frames;
    int last_music;
} Sound;
static Sound snd __attribute__((section(".ewram")));

static const uint32_t *sound_data(void) {
    return assets + 8 + (assets[8+78] >> 2);
}

static const uint32_t *sound_entry(unsigned id) {
    const uint32_t *base = sound_data();
    return base + (base[id-1] >> 2);
}

static void music_start(unsigned song, unsigned delay) {
    snd.song = song;
    snd.delay = delay * BLOCK;
    snd.clock = 16777216;
    snd.tick = 0;
    snd.last_music = 0;
    for (unsigned i = 0; i < 2; i++) {
        Voice *v = snd.voice+i;
        v->score = song ? sound_entry(20+song+6*i) : 0;
        // 20:5BB6 and 5C46 change the score and envelope, not wave RAM.
        // Keep the oscillator position initialized at cold boot.
        v->step = v->left = v->level = 0;
    }
}

static void effect_at(unsigned id, unsigned frequency) {
    // 20:4B18 sets C1.4 until this sample finishes. Music uses FIFO B.
    if (id && snd.effect == 20) return;
    snd.repeat = id == 18;
    snd.effect = id;
    // Keep the 0112 estimate independent of the playback pitch. Count
    // the same 61 complete refreshes of DAC work as the actor model.
    snd.cue = id == 14 || id == 9 ? id : 0;
    snd.cue_frames = snd.cue ? 62 : 0;
    snd.gap = snd.pos = 0;
    if (!id) return;
    const uint32_t *data = sound_entry(id);
    snd.sample = (const uint8_t *)(data+1);
    snd.length = data[0];
    // 20:5764 writes one DAC value per decoded nibble. 20:5E33
    // refills 32 samples at once. Rates follow elapsed cartridge cycles
    // on the first street, including LCD and actor update overhead.
    // Gallery effect 20 takes 27.95 to 28.04 refreshes for 2729 intervals.
    static const uint16_t hz[21] = {
        0,5804,7240,5650,5650,5650,5650,6212,7240,6197,5650,
        5806,5650,5650,5869,5650,5650,5930,6511,7257,5820
    };
    snd.rate = (frequency ? frequency : hz[id])*924u/256;
}

static void effect(unsigned id) {
    effect_at(id,0);
}

// 20:57D0. Each duration unit spans five timer events, four of
// which advance the envelope. A lead terminator loops both parts.
static void music_tick(const uint8_t *env) {
    if (!snd.tick && !snd.voice[0].left && !snd.voice[0].score[1]) {
        // 20:4488 and 4499 rewind the scores without reloading wave RAM.
        // Leave the oscillators and fractional timer running across the loop.
        for (unsigned i = 0; i < 2; ++i) {
            snd.voice[i].score = sound_entry(20+snd.song+6*i);
            snd.voice[i].left = 0;
        }
    }
    for (unsigned i = 0; i < 2; i++) {
        Voice *v = snd.voice+i;
        if (!snd.tick) {
            if (!v->left) {
                v->step = v->score[0];
                v->gain = v->score[1] & 255;
                v->left = v->score[1] >> 8;
                if (!v->left) { v->level = 0; continue; }
                v->score += 2;
                v->env = 0;
                // 20:5BD5/5C65 clear the volume on key-on.
                v->level = 0;
            }
            --v->left;
        } else {
            // 20:5ABB/5AD8 divide by 255, clamp to 31, then halve.
            // Scores only use gains 0 and 31. Fold the two divisions.
            unsigned product = v->gain * env[v->env];
            v->level = v->step ? (product + (product >> 8) + 1) >> 9 : 0;
            if (v->env < 31) ++v->env;
        }
    }
    if (++snd.tick == 5) snd.tick = 0;
}

static void render_effects(int8_t *dst) {
    unsigned j = 0;
    while (j < BLOCK && !snd.hold) {
        if (snd.gap) {
            if (--snd.gap) {
                dst[j++] = 0;
                continue;
            }
            if (snd.repeat) {
                effect(18);
                snd.repeat = 0;
            }
        }
        if (!snd.effect) break;
        unsigned pos = snd.pos, rate = snd.rate, end = snd.length << 16;
        const int8_t *sample = (const int8_t *)snd.sample;
        do {
            const int8_t *p = sample + (pos >> 16);
            dst[j++] = p[0] + (((p[1]-p[0])*(int)(pos & 65535)) >> 16);
            pos += rate;
        } while (j < BLOCK && pos < end);
        snd.pos = pos;
        if (pos >= end) {
            if (snd.repeat) snd.gap = 10*BLOCK;
            snd.effect = 0;
        }
    }
    while (j < BLOCK) dst[j++] = 0;
}

static void audio_render(void) {
    if (!snd.hold && snd.cue_frames && !--snd.cue_frames) snd.cue = 0;
    render_effects(snd.buffer[snd.bank]);
    int8_t *bgm = snd.music[snd.bank];
    unsigned j = 0;
    if (snd.hold || !snd.song) {
        while (j < BLOCK) bgm[j++] = 0;
        return;
    }
    if (snd.delay) {
        unsigned lead = snd.delay < BLOCK ? snd.delay : BLOCK;
        snd.delay -= lead;
        while (j < lead) bgm[j++] = 0;
    }
    const int8_t *wave = (const int8_t *)(sound_data()+32);
    int previous = snd.last_music;
    while (j < BLOCK) {
        if (snd.clock >= 16777216) {
            snd.clock -= 16777216;
            music_tick((const uint8_t *)wave+32);
        }
        // Keep both oscillators in registers between envelope changes.
        unsigned a = snd.voice[0].phase, b = snd.voice[1].phase;
        unsigned da = snd.voice[0].step, db = snd.voice[1].step;
        int la = snd.voice[0].level, lb = snd.voice[1].level;
        unsigned clock = snd.clock;
        do {
            // The stepped 20:5EDC waves have stronger upper harmonics
            // through FIFO B. At 18157 Hz a 3:1 two-tap filter rolls off
            // near 5.5 kHz. Round symmetrically before the 8-bit store.
            int mix = wave[a>>27]*la + wave[b>>27]*lb;
            int filtered = 3*mix + previous;
            bgm[j++] = (filtered + 8 + (filtered >> 31)) >> 4;
            previous = mix;
            a += da;
            b += db;
            clock += 924*200;
        } while (j < BLOCK && clock < 16777216);
        snd.voice[0].phase = a;
        snd.voice[1].phase = b;
        snd.clock = clock;
    }
    snd.last_music = previous;
}

static void audio_swap(void) {
    volatile uint32_t *dma = (volatile uint32_t *)0x040000bc;
    dma[2] = 0;
    dma[5] = 0;
    if (!snd.running) {
        REG(0x84) = 0x80;
        // FIFO A (effects) and B (music) share timer 0 and both speakers.
        REG(0x82) = 0xbb0c;
        for (int i = 0; i < 8; ++i) {
            *(volatile uint32_t *)0x040000a0 = 0;
            *(volatile uint32_t *)0x040000a4 = 0;
        }
    }
    dma[0] = (uintptr_t)snd.buffer[snd.bank];
    dma[1] = 0x040000a0;
    dma[2] = 0xb6400004;
    dma[3] = (uintptr_t)snd.music[snd.bank];
    dma[4] = 0x040000a4;
    dma[5] = 0xb6400004;
    snd.bank ^= 1;
    if (!snd.running) {
        REG(0x100) = (uint16_t)-924;
        REG(0x102) = 0x80;
        snd.running = 1;
    }
}
