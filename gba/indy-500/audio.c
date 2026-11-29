/* Clock game.com sound at its original rate in simulated time. The GBA IRQ
 * maintains Direct Sound FIFO A even while an expensive game period is running. */
#include "../gamecom.h"
#include "../sm8500.h"
#include "audio.h"
#include "sound_fifo.h"

#define REG16(address) (*(volatile uint16_t *)(address))
#define REG32(address) (*(volatile uint32_t *)(address))

enum {
    SAMPLE_CYCLES = INDY_SAMPLE_CYCLES, PCM_CYCLES = INDY_PCM_CYCLES, QUEUE_SIZE = 512
};

static int8_t period_pcm[GC_CYCLES_PER_FRAME / SAMPLE_CYCLES + 1];
static uint8_t pcm_queue[QUEUE_SIZE];
static volatile unsigned pcm_read, pcm_write;
static unsigned pcm_count, wave_phase[2], sample_cycle, noise_phase;
static unsigned wave_period[2], wave_step[2];
static uint32_t noise_lfsr = 0x89abcdef;
static int noise_output, last_output;
static int native_dac;
static struct {
    const uint8_t *source, *end, *codebook;
    unsigned phase, high_nibble, code, level;
    int output;
} pcm;

static unsigned tone_period(unsigned reg) {
    return (unsigned)((gc_ram[reg] & 15) << 8 | gc_ram[reg + 1]);
}

static inline unsigned tone_step(unsigned channel, unsigned period, int enabled) {
    if (!enabled || period < 2) return 0;
    if (wave_period[channel] != period) {
        wave_period[channel] = period;
        wave_step[channel] = (SAMPLE_CYCLES << 16) / (period - 1);
    }
    return wave_step[channel];
}

static void sync_sound(int cycle) {
    if (cycle > GC_CYCLES_PER_FRAME) cycle = GC_CYCLES_PER_FRAME;
    if (cycle < 0 || sample_cycle >= (unsigned)cycle) return;
    int sample = !native_dac && !(gc_ram[0xbc] & 0x20) && (gc_ram[0x40] & 0x8f) == 0x88
        ? ((int)gc_ram[0x4e] - 128) / 2 : 0;
    for (; sample_cycle < (unsigned)cycle; sample_cycle += SAMPLE_CYCLES) {
        period_pcm[pcm_count++] = (int8_t)sample;
    }
}

/* The SDK arms timer 1 after setting both banked PCM pointers. Let Direct
 * Sound run that stream at the crystal rate while the guest keeps its own
 * timer and completion events. Other direct DAC writes use the queue. */
static void configure_pcm(uint8_t control, uint8_t reload) {
    sync_sound(gc_frame_cycle());
    native_dac = 0;
    uint16_t target = (uint16_t)(gc_ram[0x102] << 8 | gc_ram[0x103]);
    const uint8_t *reg = cpu.reg + 0x38;
    unsigned first = reg[2] << 8 | reg[3], last = reg[6] << 8 | reg[7];
    unsigned bank = reg[4], end_bank = reg[8];
    const uint8_t *media = 0;
    if (control == 0x80 && reload == 208 && !(gc_ram[0xbc] & 0x20) &&
        (target == 0x357f || (target == 0x5c7e && gc_ram[0xa6] == 0x80)) &&
        first >= 0x6000 && first < 0x8000 && last >= 0x6000 && last < 0x8000 &&
        bank <= end_bank && (bank < 0x20) == (end_bank < 0x20)) {
        unsigned limit = bank < 0x20 ? 0x40000 : gc_media.cart_mask + 1;
        media = bank < 0x20 ? gc_media.bios : gc_media.cart;
        first = ((bank << 13) & (limit - 1)) + first - 0x6000;
        last = ((end_bank << 13) & (limit - 1)) + last - 0x6000;
        if (last <= first || last >= limit) media = 0;
    }
    REG16(0x04000208) = 0;
    pcm.source = media ? media + first : 0;
    pcm.end = media ? media + last : 0;
    pcm.codebook = gc_media.bios + 0x56d4;
    pcm.phase = PCM_CYCLES - SAMPLE_CYCLES;
    pcm.high_nibble = 0;
    pcm.code = reg[1];
    pcm.level = 128;
    pcm.output = 0;
    native_dac = media != 0;
    REG16(0x04000208) = 1;
}

static int next_pcm(void) {
    if (!pcm.source) return 0;
    pcm.phase += SAMPLE_CYCLES;
    if (pcm.phase >= PCM_CYCLES) {
        pcm.phase -= PCM_CYCLES;
        unsigned nibble = *pcm.source >> (pcm.high_nibble * 4) & 15;
        pcm.output = ((int)pcm.level - 128) / 2;
        pcm.level = indy_pcm_predict(pcm.codebook, nibble, &pcm.code, pcm.level);
        if (pcm.high_nibble && ++pcm.source == pcm.end) pcm.source = 0;
        pcm.high_nibble ^= 1;
    }
    return pcm.output;
}

static int noise_sample(unsigned period, unsigned volume) {
    noise_phase += SAMPLE_CYCLES;
    if (noise_phase >= period) {
        unsigned steps = noise_phase / period;
        noise_phase -= steps * period;
        unsigned first_bit = noise_lfsr & 1;
        while (steps) {
            /* For up to sixteen shifts, inserted bits cannot reach tap 13. */
            unsigned batch = steps > 16 ? 16 : steps;
            noise_lfsr = indy_noise_shift(noise_lfsr, batch);
            steps -= batch;
        }
        noise_output ^= first_bit ^ (noise_lfsr & 1);
    }
    return (noise_output ? 7 : -8) * (int)volume;
}

void indy_audio_finish_period(void) {
    sync_sound(GC_CYCLES_PER_FRAME);
    sample_cycle -= GC_CYCLES_PER_FRAME;
    unsigned write = pcm_write;
    unsigned available = QUEUE_SIZE - (write - pcm_read);
    unsigned count = pcm_count < available ? pcm_count : available;
    for (unsigned i = 0; i < count; ++i)
        pcm_queue[(write + i) & (QUEUE_SIZE - 1)] = (uint8_t)period_pcm[i];
    __asm__ volatile ("" ::: "memory");
    pcm_write = write + count;
    pcm_count = 0;
}

/* BIOS enters this ARM routine with its interrupt return address in LR.
 * A full FIFO has room for these four words after sixteen timer ticks. */
__attribute__((target("arm"), section(".iwram.code"))) static void audio_irq(void) {
    REG16(0x04000202) = INDY_TIMER1_IRQ;
    unsigned read = pcm_read, write = pcm_write;
    unsigned phase0 = wave_phase[0], phase1 = wave_phase[1];
    unsigned control = gc_ram[0x40], period0 = tone_period(0x46), period1 = tone_period(0x48), period2 = tone_period(0x4c);
    int muted = (gc_ram[0xbc] & 0x20) != 0;
    unsigned volume0 = gc_ram[0x42] & 31, volume1 = gc_ram[0x44] & 31, volume2 = gc_ram[0x4a] & 31;
    unsigned step0 = tone_step(0, period0, (control & 0x81) == 0x81);
    unsigned step1 = tone_step(1, period1, (control & 0x82) == 0x82);
    int noise = (control & 0x84) == 0x84 && period2 > 1;
    for (unsigned i = 0; i < INDY_FIFO_HALF / 4; ++i) {
        uint32_t word = 0;
        for (unsigned byte = 0; byte < 4; ++byte) {
            if (read != write) last_output = (int8_t)pcm_queue[read++ & (QUEUE_SIZE - 1)];
            else if (last_output) last_output -= last_output / 4 + (last_output > 0 ? 1 : -1);
            int mix = 0;
            if (pcm.source) {
                mix = next_pcm();
            } else {
                if (step0) mix += indy_wave_sample(gc_ram + 0x60, &phase0, step0, volume0);
                if (step1) mix += indy_wave_sample(gc_ram + 0x70, &phase1, step1, volume1);
                if (noise) mix += noise_sample(period2 - 1, volume2);
                mix = mix / 8 + last_output;
                if (mix < -128) mix = -128;
                if (mix > 127) mix = 127;
            }
            if (!muted) word |= (uint32_t)(uint8_t)mix << (byte * 8);
        }
        REG32(0x040000a0) = word;
    }
    wave_phase[0] = phase0;
    wave_phase[1] = phase1;
    pcm_read = read;
}

void indy_audio_init(void) {
    gc_sound_sync = sync_sound;
    gc_timer1_hook = configure_pcm;
    indy_fifo_start(audio_irq);
}
