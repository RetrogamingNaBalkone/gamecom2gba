#ifndef SONIC_H
#define SONIC_H
#include <stdint.h>

#define REG16(a) (*(volatile uint16_t *)(a))
#define REG32(a) (*(volatile uint32_t *)(a))
#define EWRAM __attribute__((section(".ewram"), aligned(4)))
/* Fast internal work RAM for data that the hot loops touch (zeroed at boot). */
#define IWRAM __attribute__((section(".iwram"), aligned(4)))
#if defined(__arm__) || defined(__thumb__)
#define SONIC_HOT __attribute__((target("arm"), section(".iwram.code")))
#else
#define SONIC_HOT
#endif
#define COUNT(x) (sizeof(x) / sizeof((x)[0]))

/* Converter sections (converter/sonic-jam/SonicConversion.cs). */
enum { SECTION_VIDEO, SECTION_SCREENS, SECTION_LEVELS, SECTION_SPRITES, SECTION_TABLES, SECTION_AUDIO };
const uint8_t *section(unsigned id);
/* Publish the raw-key edge and discard the independent BIOS-style event. */
unsigned sonic_input_poll(void);

/* Cartridge banks 20-2F as copied by the converter. Addresses use the CPU
 * window of the original, so 27:8630 reads bank 27 at offset 0630. */
extern const uint8_t *cart_banks;   /* section(SECTION_TABLES), set by play() */
static inline const uint8_t *cart(unsigned bank, unsigned pc)
{
    return cart_banks + ((bank - 0x20) << 13) + (pc & 0x1fff);
}
static inline unsigned rb(unsigned bank, unsigned pc) { return *cart(bank, pc); }
static inline unsigned rw(unsigned bank, unsigned pc)
{
    const uint8_t *p = cart(bank, pc);
    return p[0] << 8 | p[1];
}
#define sbyte(value) ((int8_t)(value))

/* GBA keys, active high. */
enum {
    KEY_A = 1, KEY_B = 2, KEY_SELECT = 4, KEY_START = 8, KEY_RIGHT = 16, KEY_LEFT = 32,
    KEY_UP = 64, KEY_DOWN = 128, KEY_R = 256, KEY_L = 512
};
#endif
