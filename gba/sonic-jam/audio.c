/* Native two-channel sequencer (20:584B/5AAC/5B3B) and Direct Sound.
 * Timers 0/1 keep the FIFO alive independently of rendering. Timer 2/3
 * remain available to the level profiler. No guest CPU executes here. */
#include "sonic.h"
#include "audio.h"

/* 8192 output samples/s: 600 game.com crystal cycles equal 2048 GBA
 * CPU cycles. Every sequencer/PCM/pitch phase below uses the former. */
enum { GC_SAMPLE_CYCLES = 600, TIMER_PERIOD = 2048, HALF_FIFO = 16, TIMER_IRQ = 16 };
#define AUDIO_CODE SONIC_HOT
static const uint8_t *audio_assets;
static int16_t waveform[16][32] IWRAM;
static uint32_t pitch_increment[70] IWRAM;
static uint8_t envelope[256] IWRAM;
static volatile unsigned pending_sound, paused;
static unsigned music_id, tick_phase, note_tick;
static unsigned score_period;
/* Restore the source scores' nominal 60 Hz SMPS tempos, independently of
 * wavetable pitch and PCM playback. See docs/sonic-jam/music-tempo.md.
 * One quarter is 32 duration units here versus 24 ticks in those scores.
 * Period = 24576 * 75 / (150 * (256 - tempo_modifier) / 256). */
static const uint16_t score_periods[9] = {
    24576, 13981, 15808, 12288, 14364, 12288, 12533, 12385, 16384
};
static union { int8_t samples[16]; uint32_t words[4]; } mix_buffer IWRAM;
static struct Channel {
    unsigned pc, delay, active, period, volume, envelope_position, envelope_end;
    unsigned phase, increment, gain;
} channels[2] IWRAM;
static struct {
    const int8_t *data;
    unsigned count, position, phase, period;
} pcm IWRAM;

/* Read-only diagnostics for the test harness: counts include real IRQ time. */
volatile struct {
    char magic[16];
    uint32_t samples, ticks, notes[2], effects, last_effect, max_cycles;
    uint32_t pitch[2], volume[2], total_cycles, interrupts;
} sonic_audio_debug EWRAM;

AUDIO_CODE static void note(unsigned ch)
{
    struct Channel *c = &channels[ch];
    unsigned pitch = rb(0x21, c->pc);
    c->delay = rb(0x21, c->pc + 2);
    c->volume = 0;
    c->gain = rb(0x21, c->pc + 1);
    c->envelope_position = c->envelope_end = 0;
    c->active = pitch != 0;
    if (pitch && pitch != 0x80) {
        unsigned index = pitch >= 0x10 && pitch < 0x56 ? pitch - 0x10 : 0;
        c->period = rw(0x20, 0x5bcd + 2 * index);
        c->increment = pitch_increment[index];
    } else c->increment = 0;
    sonic_audio_debug.pitch[ch] = pitch;
    sonic_audio_debug.notes[ch]++;
}

AUDIO_CODE static void begin_music(unsigned id)
{
    music_id = id;
    score_period = score_periods[id];
    note_tick = tick_phase = 0;
    for (unsigned ch = 0; ch < 2; ++ch) {
        struct Channel *c = &channels[ch];
        c->phase = 0;
        c->pc = id ? rw(0x20, (ch ? 0x5f6d : 0x5f5d) + 2 * (id - 1)) : 0;
        if (id) note(ch);
        else c->active = c->increment = 0;
    }
}

AUDIO_CODE static void music_tick(void)
{
    sonic_audio_debug.ticks++;
    /* 20:584B advances a three-byte note every fifth system tick (retimed per song in this port).
     * The first tick also loads the envelope (0176 starts at zero). */
    if (!note_tick) {
        note_tick = 5;
        for (unsigned ch = 0; ch < 2; ++ch) {
            struct Channel *c = &channels[ch];
            if (c->active && !--c->delay) { c->pc += 3; note(ch); }
        }
    } else {
        for (unsigned ch = 0; ch < 2; ++ch) {
            struct Channel *c = &channels[ch];
            unsigned amplitude = 0;
            if (c->active && !c->envelope_end) {
                unsigned e = envelope[c->envelope_position];
                if (e && ((e - 128) & 127)) {
                    amplitude = ((e - 128) * 2) & 255;
                    if (c->envelope_position <= 252) c->envelope_position += 3;
                } else c->envelope_end = 1;
            }
            unsigned product = amplitude * c->gain;
            unsigned volume = (product + 1 + (product >> 8)) >> 8;
            c->volume = (volume < 31 ? volume : 31) >> 1;
            sonic_audio_debug.volume[ch] = c->volume;
        }
    }
    --note_tick;
}

#if defined(__arm__)
__attribute__((target("arm")))
#endif
static inline __attribute__((always_inline)) unsigned audio_cycles(void)
{
    unsigned high = REG16(0x0400010c), low = REG16(0x04000108);
    /* Timer 2 may wrap between the two loads. Match the level/video
     * counter snapshots so a carry cannot look like a 2^32-cycle IRQ. */
    if (REG16(0x0400010c) != high) {
        high = REG16(0x0400010c);
        low = REG16(0x04000108);
    }
    return high << 16 | low;
}

AUDIO_CODE static void audio_irq(void)
{
    if (!(REG16(0x04000202) & TIMER_IRQ)) return;
    REG16(0x04000202) = TIMER_IRQ;
    unsigned start = audio_cycles();
    unsigned request = pending_sound;
    if (request) {
        const uint32_t *directory = (const uint32_t *)audio_assets;
        unsigned id = request - 1;
        const uint32_t *data = (const uint32_t *)(audio_assets + directory[id]);
        pcm.data = (const int8_t *)(data + 2);
        pcm.count = data[0]; pcm.period = data[1];
        pcm.position = pcm.phase = 0;
        pending_sound = 0;
        sonic_audio_debug.effects++;
        sonic_audio_debug.last_effect = id;
    }
    unsigned phase0 = channels[0].phase, phase1 = channels[1].phase;
    unsigned increment0 = channels[0].increment, increment1 = channels[1].increment;
    unsigned clock = tick_phase, is_paused = paused;
    const int16_t *wave0 = waveform[increment0 && !is_paused ? channels[0].volume : 0];
    const int16_t *wave1 = waveform[increment1 && !is_paused ? channels[1].volume : 0];
    unsigned tick_period = score_period;
    /* Separate the two passes to keep the music and PCM cursors in ARM
     * registers instead of spilling both sets in the inner sample loop. */
    for (unsigned i = 0; i < HALF_FIFO; ++i) {
        if (!is_paused) {
            clock += GC_SAMPLE_CYCLES;
            if (clock >= tick_period) {
                clock -= tick_period;
                music_tick();
                increment0 = channels[0].increment; increment1 = channels[1].increment;
                wave0 = waveform[increment0 ? channels[0].volume : 0];
                wave1 = waveform[increment1 ? channels[1].volume : 0];
            }
        }
        mix_buffer.samples[i] = (int8_t)((wave0[phase0 >> 16] + wave1[phase1 >> 16]) / 4);
        phase0 = (phase0 + increment0) & ((32u << 16) - 1);
        phase1 = (phase1 + increment1) & ((32u << 16) - 1);
    }
    if (pcm.count) {
        unsigned count = pcm.count, position = pcm.position, pcm_phase = pcm.phase, period = pcm.period;
        const int8_t *data = pcm.data;
        for (unsigned i = 0; i < HALF_FIFO && count; ++i) {
            /* Clamp peaks when half-level PCM overlaps both music voices. */
            int mixed = mix_buffer.samples[i] + data[position] / 2;
            mix_buffer.samples[i] = mixed > 127 ? 127 : mixed < -128 ? -128 : mixed;
            pcm_phase += GC_SAMPLE_CYCLES;
            while (pcm_phase >= period) { pcm_phase -= period; ++position; }
            if (position >= count) count = 0;
        }
        pcm.position = position; pcm.phase = pcm_phase; pcm.count = count;
    }
    for (unsigned i = 0; i < HALF_FIFO / 4; ++i) REG32(0x040000a0) = mix_buffer.words[i];
    channels[0].phase = phase0; channels[1].phase = phase1;
    tick_phase = clock;
    sonic_audio_debug.samples += HALF_FIFO;
    /* Timer 2/3 is a cascaded free-running cycle counter in the level. */
    unsigned end = audio_cycles();
    unsigned elapsed = end - start;
    if (elapsed > sonic_audio_debug.max_cycles) sonic_audio_debug.max_cycles = elapsed;
    sonic_audio_debug.total_cycles += elapsed;
    sonic_audio_debug.interrupts++;
}

void sonic_audio_init(void)
{
    score_period = score_periods[0];
    audio_assets = section(SECTION_AUDIO);
    static const char magic[16] = "SONIC-AUDIO-V1";
    for (unsigned i = 0; i < 16; ++i) sonic_audio_debug.magic[i] = magic[i];
    for (unsigned i = 0; i < 32; ++i) {
        unsigned v = rb(0x20, 0x5ed1 + (i >> 1));
        int sample = (int)(i & 1 ? v >> 4 : v & 15) - 8;
        for (unsigned volume = 0; volume < 16; ++volume) {
            int value = sample * (int)volume;
            // Precompute music gain outside the FIFO interrupt. PCM stays at half level.
            value += value / 2;
            waveform[volume][i] = (int16_t)value;
        }
    }
    for (unsigned i = 0; i < 70; ++i) pitch_increment[i] = (GC_SAMPLE_CYCLES << 16) / (rw(0x20, 0x5bcd + 2 * i) - 1);
    for (unsigned i = 0; i < 256; ++i) envelope[i] = rb(0x20, 0x59e4 + i);
    REG16(0x04000208) = 0;
    REG32(0x03007ffc) = (uintptr_t)audio_irq;
    REG16(0x04000084) = 0x80;
    REG16(0x04000088) = 0x0200;
    REG16(0x04000082) = 0x0b04;
    for (unsigned i = 0; i < 8; ++i) REG32(0x040000a0) = 0;
    REG16(0x04000104) = (uint16_t)-HALF_FIFO;
    REG16(0x04000100) = (uint16_t)-TIMER_PERIOD;
    REG16(0x04000202) = TIMER_IRQ;
    REG16(0x04000200) = TIMER_IRQ;
    REG16(0x04000106) = 0xc4;
    REG16(0x04000102) = 0x80;
    REG16(0x04000208) = 1;
}

void sonic_audio_frame(void)
{
    /* 20:5EE1 restarts a completed two-channel song from its directory. */
    if (music_id && !channels[0].active && !paused) {
        REG16(0x04000208) = 0;
        begin_music(music_id);
        REG16(0x04000208) = 1;
    }
}

void sonic_sound(unsigned selector)
{
    if (selector < 256 && ((const uint32_t *)audio_assets)[selector]) pending_sound = selector + 1;
}

void sonic_music(unsigned id)
{
    if (id > 8) return;
    REG16(0x04000208) = 0;
    begin_music(id);
    REG16(0x04000208) = 1;
}

void sonic_music_pause(unsigned value)
{
    REG16(0x04000208) = 0;
    if (value) pcm.count = pending_sound = 0;
    else if (paused && music_id) begin_music(music_id);
    paused = value;
    REG16(0x04000208) = 1;
}
