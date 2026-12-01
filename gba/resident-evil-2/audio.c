#include "audio.h"
#include "audio_timing.h"

#define REG16(a) (*(volatile uint16_t *)(a))
#define REG32(a) (*(volatile uint32_t *)(a))
static const uint32_t *samples;
static unsigned sample_id, sample_length;
static unsigned game_clock,clock_raw,clock_sample;

static unsigned period_at(unsigned sample)
{
    const struct PcmTiming *timing=&pcm_timing[sample_id-1];
    unsigned block=sample/128;
    return block<timing->count?pcm_periods[timing->offset+block]:timing->tail;
}
static void update_rate(unsigned sample)
{
    REG16(0x04000100)=(uint16_t)-period_at(sample);
}
unsigned re2_audio_game_clock(void)
{
    unsigned now=REG16(0x04000108);
    unsigned elapsed=(uint16_t)(now-clock_raw);
    clock_raw=now;
    if (sample_id) {
        unsigned played=REG16(0x04000104),quiet=0;
        if (played>=sample_length) {
            /* The PCM can end between VBlanks. Count the rest of that
             * interval at the ordinary BIOS clock rate, not as silence
             * played by the still-running FIFO timer. */
            quiet=clock_sample>=sample_length?elapsed:
                ((played-sample_length)*pcm_timing[sample_id-1].tail+32)/64;
            if (quiet>elapsed) quiet=elapsed;
            played=sample_length;
        }
        game_clock+=(played-clock_sample)*4096u+quiet*125u;
        clock_sample=played;
    } else game_clock+=elapsed*125u;
    /* Q12 equivalent DAC values: the idle BIOS clock is 200 Hz, each
     * clock unit is 40 DAC values during PCM, and Timer 2 is 262144 Hz.
     * Thus idle ticks contribute 8000/262144 = 125/4096 values each.
     * 21:62A6 waits eleven units, exactly 440 values. */
    return game_clock;
}
unsigned re2_audio_game_frames(unsigned ticks)
{
    unsigned cycles=0;
    if (sample_id) {
        unsigned position=REG16(0x04000104);
        if (position<sample_length) {
            unsigned count=ticks/4096u;
            if (count>sample_length-position) count=sample_length-position;
            ticks-=count*4096u;
            while (count) {
                unsigned block=128-(position&127);
                if (block>count) block=count;
                cycles+=block*period_at(position);
                position+=block;count-=block;
            }
            if (position<sample_length) {
                cycles+=(ticks*period_at(position))/4096u;
                ticks=0;
            }
        }
    }
    cycles+=(ticks*64u)/125u;
    return cycles/280896u;
}
int re2_audio_active(void)
{
    return sample_id != 0;
}

void re2_audio_init(const uint8_t *assets)
{
    samples = (const uint32_t *)assets;
    game_clock=clock_raw=clock_sample=0;
    REG16(0x04000084) = 0x80;
    REG16(0x04000082) = 0x0b06;
}

void re2_audio_tick(void)
{
    re2_audio_game_clock();
    if (!sample_id) return;
    unsigned position=REG16(0x04000104);
    if (position >= sample_length) {
        REG16(0x04000102) = 0;
        REG16(0x040000c6) = 0;
        REG16(0x04000106) = 0;
        REG16(0x04000082) = 0x0b06;
        sample_id = 0;
    } else {
        /* About one hundred samples play before the next VBlank. Take
         * the period at the midpoint. Timer 0 latches it on overflow. */
        update_rate(position+50);
    }
}

void re2_sound_restart(unsigned id)
{
    if (!id || id > 24) return;
    re2_audio_game_clock();
    const uint32_t *pcm = (const uint32_t *)((const uint8_t *)samples + samples[id-1]);
    REG16(0x04000102) = 0;
    REG16(0x040000c6) = 0;
    REG16(0x04000082) = 0x0b06;
    REG16(0x04000106) = 0;
    REG16(0x04000104) = 0;
    REG16(0x04000106) = 0x84;
    REG32(0x040000bc) = (uintptr_t)(pcm + 1);
    REG32(0x040000c0) = 0x040000a0;
    REG16(0x040000c6) = 0xb640;
    sample_length = pcm[0];
    sample_id = id;
    clock_sample=0;
    clock_raw=REG16(0x04000108);
    update_rate(0);
    REG16(0x04000102) = 0x80;
}

void re2_sound(unsigned id)
{
    re2_audio_tick();
    if (!sample_id || sample_id > id) re2_sound_restart(id);
}
