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
    CartTimer timer;
    unsigned stamp, fraction, pcm_frames;
    unsigned bios_writes, bios_clocks, redraw_irqs;
    int last_music;
    unsigned cue_pos, cue_rate, cue_end, key_pos, keys_left, duck_music;
} Sound;
// Keep Sound at EWRAM offset zero for the FIFO trace probes.
static Sound snd __attribute__((section(".ewram.sound")));

static unsigned arranged __attribute__((section(".ewram")));

static const uint32_t *sound_data(unsigned id) {
    return assets + 8 + (assets[8+id] >> 2);
}

static const uint32_t *sound_entry(unsigned id) {
    const uint32_t *base = sound_data(id > 20 && arranged ? 140 : 78);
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
    snd.bios_writes = snd.bios_clocks = 0;
    // 20:58C3 switches the vector immediately. A delayed first audible
    // sample during a wipe does not run the ordinary 200 Hz timer.
    unsigned period = !id ? CART_NORMAL :
                      (id==2 || id==8 || id==19) ? CART_WAVE : CART_PCM;
    if (id || snd.timer.period!=period) cart_timer_mode(&snd.timer,period);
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
    // Separate audible cursor for faster cues. The original pos/rate still
    // drive BIOS sample counts, input timing and street simulation.
    // 34 audible values per 32 logical steps for the paired waves.
    snd.cue_end = (period == CART_WAVE ? snd.length/32*34 : snd.length) << 16;
    snd.cue_rate = 0;
    snd.cue_pos = 0;
    if (period == CART_WAVE) {
        // Both DAC samples flank the 32 wave steps in each refill.
        snd.cue_rate = 7442u*34*924/(32*256);
    } else if (id == 1 || id == 18) {
        // Recorded melee impacts and both opening sweeps. The logical
        // sample cursor still controls the title animation and repeats.
        snd.cue_rate = (id == 1 ? 7100u : 7958u)*924/256;
    } else if (id == 14) {
        unsigned hz14 = frequency == 5895 ? 7975 : frequency == 5741 ? 7680 :
                        (frequency == 5572 || frequency == 5567 || frequency == 5593) ? 6600 : 0;
        snd.cue_rate = hz14*924u/256;
    }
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

// TM2 at CPU/64 is independent of sprite and LCD work. One tick is
// 75/4 cartridge crystal clocks. Retain the fraction across VBlanks.
static void timer_start(void) {
    // The first complete display transfer finishes at mGBA refresh 3.
    // The opening (before any skip input) uses the 1513-refresh offset
    // from check_signal. At 1516 the cartridge vector has just taken over.
    snd.timer = cart_timer_init(184,9);
    snd.timer.elapsed = 14*1024;
    REG(0x10a) = 0;
    REG(0x108) = 0;
    REG(0x10a) = 0x81;
}

static void bios_key_sound(unsigned count) {
    snd.keys_left = count;
    snd.key_pos = 0;
    cart_timer_bios_pcm(&snd.timer);
    snd.bios_writes = count*638;
    snd.bios_clocks = 0;
}

static void timer_update(int paused, int redraw) {
    unsigned now = REG(0x108);
    unsigned delta = (uint16_t)(now-snd.stamp);
    snd.stamp = now;
    unsigned q = delta*75 + snd.fraction;
    snd.fraction = q & 3;
    unsigned clocks = q >> 2;
    // PCM progress is measured in accepted DAC writes below. Count only
    // the part outside that sample here (including any leading gap).
    unsigned covered = (snd.pcm_frames*924*75)>>8;
    snd.pcm_frames = 0;
    snd.timer.flags = paused ? 0x10 : 0;
    if (snd.bios_writes) {
        // Each 638-write BIOS cue spans about 534k crystal clocks
        // including masked IRQs (05:56A3).
        clocks += snd.bios_clocks;
        while (snd.bios_writes && clocks >= 838) {
            clocks -= 838;
            --snd.bios_writes;
            if (!snd.bios_writes || snd.bios_writes==638)
                cart_timer_bios_restore(&snd.timer);
            cart_timer_sample(&snd.timer);
            if (snd.bios_writes==638) cart_timer_bios_pcm(&snd.timer);
        }
        snd.bios_clocks = snd.bios_writes ? clocks : 0;
    }
    if (snd.timer.period != CART_PCM && clocks > covered) {
        clocks -= covered;
        if (redraw && !paused) {
            // BIOS 34B0..34CA masks timer 1 during LCD transfers.
            // Approximate the measured missed IRQ fraction across polls.
            while (clocks >= (unsigned)snd.timer.period-snd.timer.elapsed) {
                unsigned interval = snd.timer.period-snd.timer.elapsed;
                snd.redraw_irqs += redraw;
                cart_timer_advance(&snd.timer,interval,snd.redraw_irqs < 256);
                snd.redraw_irqs &= 255;
                clocks -= interval;
            }
        }
        cart_timer_advance(&snd.timer,clocks,!paused);
    }
    if (!snd.effect && snd.timer.period == CART_WAVE)
        cart_timer_mode(&snd.timer,CART_NORMAL);
}

static void render_effects(int8_t *dst) {
    unsigned j = 0;
    while (j < BLOCK && !snd.hold) {
        if (snd.keys_left && !snd.effect) {
            // After 32 offsets, the 32-step wave and 32-byte envelope.
            const int8_t *key = (const int8_t *)(sound_data(78)+48);
            unsigned pos = snd.key_pos;
            do {
                const int8_t *p = key + (pos >> 16);
                dst[j++] = p[0] + (((p[1]-p[0])*(int)(pos & 65535)) >> 16);
                pos += 7930u*924/256;
            } while (j < BLOCK && pos < (638u << 16));
            if (pos >= (638u << 16)) {
                --snd.keys_left;
                pos = 0;
            }
            snd.key_pos = pos;
            continue;
        }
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
        int wave = snd.timer.period==CART_WAVE;
        unsigned first = j;
        unsigned pos = snd.pos, rate = snd.rate, end = snd.length << 16;
        const int8_t *sample = (const int8_t *)snd.sample;
        if (snd.cue_rate) {
            unsigned cursor = snd.cue_pos;
            unsigned audible_end = snd.cue_end;
            do {
                int value = 0;
                if (cursor < audible_end) {
                    const int8_t *p = sample + (cursor >> 16);
                    value = p[0] + (((p[1]-p[0])*(int)(cursor & 65535)) >> 16);
                    cursor += snd.cue_rate;
                }
                dst[j++] = value;
                pos += rate;
            } while (j < BLOCK && pos < end);
            snd.cue_pos = cursor;
        } else
        do {
            const int8_t *p = sample + (pos >> 16);
            dst[j++] = p[0] + (((p[1]-p[0])*(int)(pos & 65535)) >> 16);
            pos += rate;
        } while (j < BLOCK && pos < end);
        if (!wave) {
            unsigned writes = ((pos < end ? pos : end) >> 16) - (snd.pos >> 16);
            snd.pcm_frames += j-first;
            while (writes--) cart_timer_sample(&snd.timer);
            if (pos >= end) cart_timer_mode(&snd.timer,CART_NORMAL);
        }
        snd.pos = pos;
        if (pos >= end) {
            if (snd.repeat) snd.gap = 10*BLOCK;
            snd.effect = 0;
        }
    }
    while (j < BLOCK) dst[j++] = 0;
}

static void audio_render(void) {
    // Keep the score running under the paired waves, melee hits and
    // confirmation sound. Restore full gain as soon as the cue ends.
    snd.duck_music = snd.effect && !snd.gap &&
                     (snd.timer.period == CART_WAVE || snd.effect == 1 || snd.effect == 14) &&
                     (snd.cue_rate ? snd.cue_pos : snd.pos) < snd.cue_end;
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
    const int8_t *wave = (const int8_t *)(sound_data(arranged ? 140 : 78)+32);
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
            // The original mix has 25% more gain. Round both symmetrically.
            filtered *= arranged ? 4 : 5;
            bgm[j++] = (filtered + 32 + (filtered >> 31)) >> 6;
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
    // SOUNDCNT_H bit 3 controls FIFO B. Never reset either FIFO here.
    REG(0x82) = snd.duck_music ? 0x3304 : 0x330c;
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
