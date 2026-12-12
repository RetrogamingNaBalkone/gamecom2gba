#include <stdint.h>

extern const uint32_t assets[];
#define REG(offset) (*(volatile uint16_t *)(0x04000000u + (offset)))
#define DMA ((volatile uint32_t *)0x040000d4)

static void copy(const uint32_t *src, unsigned dst, unsigned words) {
    DMA[0] = (uintptr_t)src;
    DMA[1] = dst;
    DMA[2] = 0x84000000 | words;
}

static void layer(unsigned bg, unsigned id) {
    const uint32_t *table = assets + 8;
    const uint32_t *data = table + (table[id] >> 2);
    copy(data, 0x06000000 + (29 + bg) * 2048, 320);
    copy(data + 321, 0x06000000 + bg * 16384, data[320]);
}

static void vblank(void) {
    while (REG(6) >= 160) {}
    while (REG(6) < 160) {}
}

void play(void) {
    const uint8_t *sweep = (const uint8_t *)(assets + 8 + 18);
    for (unsigned bg = 0; bg < 3; bg++)
        REG(8 + 2 * bg) = ((29 + bg) << 8) | (bg << 2) | bg;
    layer(0, 0);
    layer(2, 2);
    layer(1, 3);
    vblank();
    REG(0) = 0x100;
    // Interval from one signal update to the next in 59.73 Hz frames.
    // Includes the halfway sound restart and the wait before menu entry.
    static const uint8_t intervals[40] = {
        26,26,25,26,25,26,25,26,26,26,25,26,25,26,25,26,26,25,26,27,
        35,26,25,26,25,26,26,25,26,26,25,26,25,26,26,25,26,26,25,63
    };
    unsigned previous = 0, selection = 0, step = 0, ticks = 0;
    enum { LICENSE, TITLE, SWEEP, MENU } state = LICENSE;
    for (;;) {
        vblank();
        unsigned keys = ~REG(0x130) & 0x3ff;
        unsigned pressed = keys & ~previous;
        previous = keys;
        ticks++;
        if (state == LICENSE) {
            if (ticks < 184) continue;
            layer(0, 1);
            state = TITLE;
            ticks = 0;
        } else if (state == MENU) {
            unsigned next = selection;
            if ((pressed & 16) && next < 2) next++;
            if ((pressed & 32) && next) next--;
            if (next == selection) continue;
            selection = next;
            step = selection == 0 ? 1 : selection == 1 ? 4 : 8;
        } else if ((pressed & 1) || (state == SWEEP && step == 39 && ticks >= intervals[step])) {
            state = MENU;
            step = 1;
        } else if (state == TITLE) {
            if (ticks < 182) continue;
            state = SWEEP;
            ticks = step = 0;
        } else {
            if (ticks < intervals[step]) continue;
            ticks = 0;
            step++;
        }
        if (state == SWEEP || state == MENU) {
            layer(1, 3 + sweep[step]);
            layer(0, (state == MENU ? 16 : 14) + ((step >> 1) & 1));
            REG(0) = 0x700;
        }
    }
}
