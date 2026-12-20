/* FIFO A keeps the original speech / player DMA path. FIFO B receives
   sixteen samples per Timer 3 interrupt, paced by the same crystal as
   Timer 0. Timer 1 remains available for the speech cursor. */
typedef struct {
    unsigned phase, step, volume, age;
} MusicVoice;

static struct {
    MusicVoice part[2];
    int8_t wave[32];
    uint8_t envelope[32];
    const int8_t *effect;
    unsigned left;
} synth __attribute__((section(".ewram")));

static void synth_effect(const int8_t *data,unsigned length) {
    unsigned enabled=REG16(0x04000208);
    REG16(0x04000208)=0;
    synth.effect=data;
    synth.left=length;
    __asm__ volatile("" ::: "memory");
    REG16(0x04000208)=enabled;
}

static void synth_note(unsigned i,unsigned step,unsigned volume) {
    REG16(0x04000208)=0;
    synth.part[i]=(MusicVoice){0,step,volume,0};
    __asm__ volatile("" ::: "memory");
    REG16(0x04000208)=1;
}

static void synth_silence(void) {
    synth_note(0,0,0);
    synth_note(1,0,0);
}

/* Original driver 20:4A41 and 4B7A. Five ticks per score unit.
   At 7876 Hz one 5 ms interval is 39.38 samples. */
static inline __attribute__((always_inline,target("arm"))) unsigned synth_level(MusicVoice *v) {
    if (!v->step || v->age>=32*65536) return 0;
    unsigned level=synth.envelope[v->age>>16];
    v->age+=26625; /* 16 * 2130 * 200 * 65536 / 16777216 */
    unsigned product=level*v->volume+1;
    return (product+(product>>8))>>9; /* floor(level*volume/255) / 2 */
}

// This leaf handler runs from IWRAM. Keep all calls inlined.
__attribute__((target("arm"),section(".synth_irq"),used)) static void synth_irq(void) {
    REG16(0x04000202)=64;
    MusicVoice *a=synth.part,*b=a+1;
    unsigned p=a->phase,q=b->phase;
    int u=synth_level(a),v=synth_level(b);
    if (muted) u=v=0;
    for (unsigned i=0;i<4;i++) {
        unsigned word=0;
        for (unsigned j=0;j<32;j+=8) {
            // Keep the melody audible over speech without boosting monster PCM.
            // Two signed waves at volume 15 peak at 240 before scaling.
            int mix=synth.wave[(p>>11)&31]*u+synth.wave[(q>>11)&31]*v;
            int sample=(mix+1+(mix>>31))>>1;
            p+=a->step;
            q+=b->step;
            if (synth.left) {
                sample+=*synth.effect++;
                --synth.left;
                if (sample>127) sample=127;
                if (sample< -128) sample=-128;
            }
            word|=(unsigned)(uint8_t)sample<<j;
        }
        *(volatile uint32_t *)0x040000a4=word;
    }
    a->phase=p;
    b->phase=q;
}

static void synth_init(void) {
    REG16(0x04000208)=0;
    const uint8_t *data=sound_data(37);
    for (unsigned i=0;i<32;i++) {
        synth.wave[i]=((data[i>>1]>>(4*(i&1)))&15)-8;
        synth.envelope[i]=data[16+i];
    }
    synth.part[0].step=synth.part[1].step=0;
    extern const uint32_t synth_start[],synth_end[];
    copy_words(synth_start,0x03006000,((uintptr_t)synth_end-(uintptr_t)synth_start)/4);
    *(volatile uintptr_t *)0x03007ffc=0x03006000;
}

static void synth_start_timer(void) {
    REG16(0x04000082)=0xb30e;
    for (unsigned i=0;i<8;i++) *(volatile uint32_t *)0x040000a4=0;
    REG16(0x0400010c)=(uint16_t)-(16*PCM_DIVISOR);
    REG16(0x04000202)=64;
    REG16(0x04000200)=64;
    REG16(0x0400010e)=0xc0;
    REG16(0x04000208)=1;
}
