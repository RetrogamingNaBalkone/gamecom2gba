/* SM8500 / SM8521 instruction semantics for the game.com runtime.
 * Encodings follow the published SM8500 instruction set as modelled by MAME and
 * the Tigerbyte reference emulator used for this project's original captures. */
#include "sm8500.h"
#include "gamecom.h"

#define IWRAM_CODE __attribute__((section(".iwram.code"), target("arm"), noinline))

__attribute__((section(".iwram.data"))) sm8500_t cpu;

static const uint8_t pair_reg[8] = { 0, 8, 2, 10, 4, 12, 6, 14 };

__attribute__((section(".iwram.data"))) static int bus;   /* byte accesses after the opcode */

static inline uint8_t rb(uint16_t a) {
    bus++;
    if (a < 0x10) return cpu.reg[(cpu.ps0 & 0xf8) + a];
    return gc_read(a);
}
static inline void wb(uint16_t a, uint8_t v) {
    bus++;
    if (a < 0x10) { cpu.reg[(cpu.ps0 & 0xf8) + a] = v; return; }
    gc_write(a, v);
}
static inline uint16_t rw(uint16_t a) { return (uint16_t)(rb(a) << 8 | rb((uint16_t)(a + 1))); }
static inline void ww(uint16_t a, uint16_t v) { wb(a, (uint8_t)(v >> 8)); wb((uint16_t)(a + 1), (uint8_t)v); }
static __attribute__((noinline)) uint8_t fetch(void) {
    uint16_t address = cpu.pc++;
    if (address >= 0x2000 && address < 0xa000) {
        bus++;
        return gc_rom_windows[(address >> 13) - 1][address & 0x1fff];
    }
    return rb(address);
}
static inline uint16_t fetchw(void) { uint16_t h = fetch(); return (uint16_t)(h << 8 | fetch()); }

static inline void push8(uint8_t v) { cpu.sp--; if (!(cpu.sys & 0x40)) cpu.sp &= 0xff; wb(cpu.sp, v); }
static inline uint8_t pop8(void) { uint8_t v = rb(cpu.sp); cpu.sp++; if (!(cpu.sys & 0x40)) cpu.sp &= 0xff; return v; }
static inline void push16(uint16_t v) { push8((uint8_t)v); push8((uint8_t)(v >> 8)); }
static inline uint16_t pop16(void) { uint16_t h = pop8(); return (uint16_t)(h << 8 | pop8()); }

static uint8_t add8(uint8_t a, uint8_t b, int carry) {
    unsigned c = carry && (cpu.ps1 & SM_FC), r = (unsigned)a + b + c;
    uint8_t f = cpu.ps1 & (SM_FB | SM_FI);
    if (r > 0xff) f |= SM_FC;
    if (!(r & 0xff)) f |= SM_FZ;
    if (r & 0x80) f |= SM_FS;
    if (!carry) { if (((b ^ a ^ 0x80) & (r ^ a)) & 0x80) f |= SM_FV; }
    else if (((b ^ a) & (r ^ a)) & 0x80) f |= SM_FV;
    if ((a ^ b ^ r) & 0x10) f |= SM_FH;
    cpu.ps1 = f;
    return (uint8_t)r;
}
static uint8_t sub8(uint8_t a, uint8_t b, int borrow, int store) {
    unsigned c = borrow && (cpu.ps1 & SM_FC), r = (unsigned)a - b - c;
    uint8_t f = cpu.ps1 & (store ? (SM_FB | SM_FI) : (SM_FB | SM_FI | SM_FH | SM_FD));
    if (r > 0xff) f |= SM_FC;
    if (!(r & 0xff)) f |= SM_FZ;
    if (r & 0x80) f |= SM_FS;
    if (((b ^ a) & (r ^ a)) & 0x80) f |= SM_FV;
    if (store) { f |= SM_FD; if ((a ^ b ^ r) & 0x10) f |= SM_FH; }
    cpu.ps1 = f;
    return (uint8_t)r;
}
static uint8_t logic8(uint8_t r) {
    uint8_t f = cpu.ps1 & (SM_FC | SM_FD | SM_FH | SM_FB | SM_FI);
    if (!r) f |= SM_FZ;
    if (r & 0x80) f |= SM_FS;
    cpu.ps1 = f;
    return r;
}
static void alu8(int op, uint16_t dst, uint8_t src) {
    uint8_t a = rb(dst), r;
    switch (op & 7) {
    case 0: sub8(a, src, 0, 0); return;
    case 1: r = add8(a, src, 0); break;
    case 2: r = sub8(a, src, 0, 1); break;
    case 3: r = add8(a, src, 1); break;
    case 4: r = sub8(a, src, 1, 1); break;
    case 5: r = logic8(a & src); break;
    case 6: r = logic8(a | src); break;
    default: r = logic8(a ^ src); break;
    }
    wb(dst, r);
}
static uint16_t add16(uint16_t a, uint16_t b, int carry) {
    unsigned c = carry && (cpu.ps1 & SM_FC), r = (unsigned)a + b + c;
    uint8_t f = cpu.ps1 & (SM_FB | SM_FI);
    if (r > 0xffff) f |= SM_FC;
    if (!(r & 0xffff)) f |= SM_FZ;
    if (r & 0x8000) f |= SM_FS;
    if (((b ^ a) & (r ^ a)) & 0x8000) f |= SM_FV;
    if ((a ^ b ^ r) & 0x10) f |= SM_FH;
    cpu.ps1 = f;
    return (uint16_t)r;
}
static uint16_t sub16(uint16_t a, uint16_t b, int borrow, int store) {
    unsigned c = borrow && (cpu.ps1 & SM_FC), r = (unsigned)a - b - c;
    uint8_t f = cpu.ps1 & (store ? (SM_FB | SM_FI) : (SM_FB | SM_FI | SM_FH | SM_FD));
    if (r > 0xffff) f |= SM_FC;
    if (!(r & 0xffff)) f |= SM_FZ;
    if (r & 0x8000) f |= SM_FS;
    if (((b ^ a) & (r ^ a)) & 0x8000) f |= SM_FV;
    if (store) { f |= SM_FD; if ((a ^ b ^ r) & 0x10) f |= SM_FH; }
    cpu.ps1 = f;
    return (uint16_t)r;
}
static uint16_t logic16(uint16_t r) {
    uint8_t f = cpu.ps1 & (SM_FC | SM_FD | SM_FH | SM_FB | SM_FI);
    if (!r) f |= SM_FZ;
    if (r & 0x8000) f |= SM_FS;
    cpu.ps1 = f;
    return r;
}
static void alu16(int op, uint16_t dst, uint16_t src) {
    uint16_t a = rw(dst), r;
    switch (op & 7) {
    case 0: sub16(a, src, 0, 0); return;
    case 1: r = add16(a, src, 0); break;
    case 2: r = sub16(a, src, 0, 1); break;
    case 3: r = add16(a, src, 1); break;
    case 4: r = sub16(a, src, 1, 1); break;
    case 5: r = logic16(a & src); break;
    case 6: r = logic16(a | src); break;
    default: r = logic16(a ^ src); break;
    }
    ww(dst, r);
}
static uint8_t inc8(uint8_t v) {
    uint8_t r = (uint8_t)(v + 1), f = cpu.ps1 & (SM_FC | SM_FD | SM_FH | SM_FB | SM_FI);
    if (!r) f |= SM_FZ;
    if (r & 0x80) f |= SM_FS;
    if (r == 0x00) f |= SM_FV;   /* reference behaviour: FF -> 00 */
    cpu.ps1 = f; return r;
}
static uint8_t dec8(uint8_t v) {
    uint8_t r = (uint8_t)(v - 1), f = cpu.ps1 & (SM_FC | SM_FD | SM_FH | SM_FB | SM_FI);
    if (!r) f |= SM_FZ;
    if (r & 0x80) f |= SM_FS;
    if (r == 0xff) f |= SM_FV;   /* reference behaviour: 00 -> FF */
    cpu.ps1 = f; return r;
}
static uint8_t neg8(uint8_t v) {
    uint8_t r = (uint8_t)-v, f = cpu.ps1 & (SM_FD | SM_FH | SM_FB | SM_FI);
    if (!r) f |= SM_FC | SM_FZ;
    if (r & 0x80) f |= SM_FS;
    if (r == 0x80) f |= SM_FV;
    cpu.ps1 = f; return r;
}
static uint8_t com8(uint8_t v) { return logic8((uint8_t)~v); }
/* kind: 0 rr, 1 rl, 2 rrc, 3 rlc, 4 srl, 5 sra, 6 sll */
static uint8_t shift8(int kind, uint8_t v) {
    uint8_t f = cpu.ps1 & (SM_FD | SM_FH | SM_FB | SM_FI), r = 0, c = (cpu.ps1 & SM_FC) != 0;
    switch (kind) {
    case 0: r = (uint8_t)(v >> 1 | v << 7); if (v & 1) f |= SM_FC; break;
    case 1: r = (uint8_t)(v << 1 | v >> 7); if (v & 0x80) f |= SM_FC; break;
    case 2: r = (uint8_t)(v >> 1 | c << 7); if (v & 1) f |= SM_FC; break;
    case 3: r = (uint8_t)(v << 1 | c); if (v & 0x80) f |= SM_FC; break;
    case 4: r = (uint8_t)(v >> 1); if (v & 1) f |= SM_FC; break;
    case 5: r = (uint8_t)(v >> 1 | (v & 0x80)); if (v & 1) f |= SM_FC; break;
    default: r = (uint8_t)(v << 1); if (v & 0x80) f |= SM_FC; break;
    }
    if (!r) f |= SM_FZ;
    if (r & 0x80) f |= SM_FS;
    if (kind == 1 || kind == 3) { if ((v ^ r) & 0x80) f |= SM_FV; }
    else if (kind == 0 || kind == 2) { if (((v ^ r) & 0x80) && !(r & 0x80)) f |= SM_FV; }
    cpu.ps1 = f;
    return r;
}
static uint8_t da8(uint8_t v) {
    unsigned r = v; uint8_t f = cpu.ps1;
    if (f & SM_FD) {
        if (f & SM_FC) r += (f & SM_FH) ? 0x9a : 0xa0;
        else if (f & SM_FH) r += 0xfa;
    } else if (f & SM_FC) {
        r += (f & SM_FH) ? 0x66 : ((r & 0x0f) < 10 ? 0x60 : 0x66);
    } else if (f & SM_FH) {
        if ((r & 0xf0) < 0xa0) r += 0x06; else { r += 0x66; f |= SM_FC; }
    } else if ((r & 0x0f) < 10) {
        if ((r & 0xf0) >= 0xa0) { r += 0x60; f |= SM_FC; }
    } else {
        if ((r & 0xf0) < 0x90) r += 0x06; else { r += 0x66; f |= SM_FC; }
    }
    f &= (uint8_t)~(SM_FZ | SM_FS);
    if (!(r & 0xff)) f |= SM_FZ;
    if (r & 0x80) f |= SM_FS;
    cpu.ps1 = f;
    return (uint8_t)r;
}
static uint8_t unary(int sub, uint8_t v) {   /* 0-15: clr neg com rr rl rrc rlc srl inc dec sra sll da swap */
    switch (sub) {
    case 0: return 0;
    case 1: return neg8(v);
    case 2: return com8(v);
    case 3: return shift8(0, v);
    case 4: return shift8(1, v);
    case 5: return shift8(2, v);
    case 6: return shift8(3, v);
    case 7: return shift8(4, v);
    case 8: return inc8(v);
    case 9: return dec8(v);
    case 10: return shift8(5, v);
    case 11: return shift8(6, v);
    case 12: return da8(v);
    default: return (uint8_t)(v >> 4 | v << 4);
    }
}
static inline int cond(unsigned cc) {
    /* One row per CZSV combination. The low bits describe F, LT, LE, ULE,
     * OV, MI, Z and C. The high bits describe their inverses. */
    static const uint16_t predicates[16] __attribute__((section(".iwram.rodata"))) = {
        0xff00, 0xe916, 0xd926, 0xcf30, 0xb34c, 0xa15e, 0x916e, 0x837c,
        0x7788, 0x619e, 0x51ae, 0x47b8, 0x33cc, 0x21de, 0x11ee, 0x03fc
    };
    return (predicates[cpu.ps1 >> 4] >> cc) & 1;
}

/* Register-indirect operand through an 8-bit pointer register (opcodes 20-29). */
static uint16_t ea_byte_pointer(uint8_t *dst) {
    uint8_t m = fetch(); uint16_t s;
    switch (m & 0xc0) {
    case 0x00: s = rb(m & 7); break;
    case 0x40: s = rb(m & 7); wb(m & 7, (uint8_t)(s + 1)); break;
    case 0x80: { uint8_t i = fetch(); s = (m & 7) ? (uint16_t)(i + rb(m & 7)) : i; } break;
    default: s = (uint8_t)(rb(m & 7) - 1); wb(m & 7, (uint8_t)s); break;
    }
    *dst = (m >> 3) & 7;
    return s;
}
/* Register-indirect operand through a 16-bit pointer pair (opcodes 30-3B). */
static uint16_t ea_word_pointer(uint8_t *dst, int step) {
    uint8_t m = fetch(); uint16_t s, p = pair_reg[m & 7];
    switch (m & 0xc0) {
    case 0x00: s = rw(p); break;
    case 0x40: s = rw(p); ww(p, (uint16_t)(s + step)); break;
    case 0x80: { uint16_t i = fetchw(); s = (m & 7) ? (uint16_t)(i + rw(p)) : i; } break;
    default: s = (uint16_t)(rw(p) - step); ww(p, s); break;
    }
    *dst = (m >> 3) & 7;
    return s;
}

static const uint8_t vector_of[SM_IRQ_LINES] = { 0x00, 0x02, 0x06, 0x08, 0x0e, 0x12, 0x16, 0x1a };
static const uint8_t level_of[SM_IRQ_LINES] = { 8, 8, 7, 6, 5, 4, 3, 2 };
static const uint8_t irq_mask[SM_IRQ_LINES] = { 0x80, 0x40, 0x10, 0x08, 0x01, 0x40, 0x10, 0x04 };

void sm8500_raise(int line) {
    cpu.pending |= (uint16_t)(1u << line);
    uint16_t ir = (uint16_t)(0x12 + (line >= SM_IRQ_TIM1));
    gc_write(ir, (uint8_t)(gc_ram[ir] | irq_mask[line]));
}

extern uint16_t gc_vector(uint8_t index);   /* internal ROM vector table */
extern int gc_pcm_interrupt(void);
extern int gc_idle_loop(uint16_t branch, uint16_t target);

void sm8500_push_interrupt(void) {
    push8((uint8_t)cpu.pc);
    push8((uint8_t)(cpu.pc >> 8));
    push8(cpu.ps1);
    cpu.ps1 &= (uint8_t)~SM_FI;
}

static void take_interrupts(void) {
    static const uint8_t first_line[16] = { 0, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 2, 0, 1, 0 };
    unsigned pending = cpu.pending & ((1u << SM_IRQ_LINES) - 1);
    while (pending) {
        int line = pending & 15 ? first_line[pending & 15] : 4 + first_line[pending >> 4];
        uint16_t bit = (uint16_t)(1u << line);
        uint16_t ir = (uint16_t)(0x12 + (line >= SM_IRQ_TIM1));
        uint8_t mask = irq_mask[line], requests = gc_ram[ir];
        pending &= pending - 1;
        if (!(requests & mask)) { cpu.pending &= ~bit; continue; }
        cpu.halted = cpu.stopped = 0;
        if (!(gc_ram[ir - 2] & mask) || !(cpu.ps1 & SM_FI) || (cpu.ps0 & 7) >= level_of[line]) continue;
        cpu.pending &= ~bit;
        if (line == SM_IRQ_TIM1 && gc_pcm_interrupt()) {
            gc_write(ir, (uint8_t)(gc_ram[ir] & ~mask));
            return;
        }
        sm8500_push_interrupt();
        cpu.pc = gc_vector(vector_of[line]);
        gc_write(ir, (uint8_t)(gc_ram[ir] & ~mask));
        return;
    }
}

__attribute__((section(".romcode"))) void sm8500_reset_state(void) {
    for (unsigned i = 0; i < sizeof cpu; ++i) ((uint8_t *)&cpu)[i] = 0;
}

#ifdef SM8500_PROFILE
void sm8500_profile(uint16_t pc);
#endif

#if !defined(SM8500_REFERENCE) && !defined(SM8500_PROFILE)
/* A ROM delay of NOP; NOP; NOP; DBNZ rn,-5. DBNZ leaves PS1 intact.
 * Stop at the ordinary instruction boundary whenever the slice is too short. */
static int run_delay(uint16_t at) {
    if (at < 0x2000 || at >= 0xa000 || (at & 0x1fff) > 0x1ffb || cpu.cycles < 12) return 0;
    const uint8_t *code = gc_rom_windows[(at >> 13) - 1] + (at & 0x1fff);
    if (code[1] != 0xff || code[2] != 0xff || (code[3] & 0xf8) != 0x70 || code[4] != 0xfb) return 0;
    uint8_t *counter = &cpu.reg[(cpu.ps0 & 0xf8) + (code[3] & 7)];
    unsigned remaining = *counter ? *counter : 256;
    unsigned cost = remaining * 16 - 4;  /* 6 NOP cycles + 10 taken / 6 untaken DBNZ */
    if ((unsigned)cpu.cycles >= cost) {
        *counter = 0;
        cpu.pc = (uint16_t)(at + 5);
        cpu.last_cycles = 6;
    } else {
        unsigned iterations = (unsigned)cpu.cycles / 16;
        if (!iterations) return 0;
        cost = iterations * 16;
        *counter = (uint8_t)(remaining - iterations);
        cpu.pc = at;
        cpu.last_cycles = 10;
    }
    cpu.cycles -= (int)cost;
    return 1;
}

static inline uint16_t get_pair(const uint8_t *reg) {
    return (uint16_t)(reg[0] << 8 | reg[1]);
}

static inline void set_pair(uint8_t *reg, uint16_t value) {
    reg[0] = (uint8_t)(value >> 8);
    reg[1] = (uint8_t)value;
}

static inline int ram_stack(unsigned count) {
    return (cpu.sys & 0x40) && cpu.sp >= 0x80 && (unsigned)cpu.sp + count <= 0x1000;
}

/* BIOS service 2F when no keyboard scan or queued event is due. A whole
 * polling pass can be charged at once, including the scratch return address
 * left behind by CALL 441A. Key scans and non-empty queues use the interpreter. */
static int run_bios_wait(void) {
    enum { POLL_CYCLES = 62, EMPTY_RETURN_CYCLES = 86 };
    uint8_t events = gc_ram[0xbd];
    if ((events & 8) || cpu.sp < 0x82 || !ram_stack(4) ||
        get_pair(gc_ram + 0xb8) != get_pair(gc_ram + 0xba)) return 0;
    int returns = (events & 4) != 0;
    int cycles = returns ? EMPTY_RETURN_CYCLES : POLL_CYCLES;
    if (cpu.cycles < cycles || (!returns && (!(gc_ram[0xa8] & 1) || gc_idle_hints))) return 0;
    set_pair(gc_ram + cpu.sp - 2, 0x43d1);
    cpu.ps1 = (cpu.ps1 & (SM_FD | SM_FH | SM_FB | SM_FI)) | SM_FZ;
    if (returns) {
        uint8_t *reg = cpu.reg + (cpu.ps0 & 0xf8);
        reg[0] = reg[1] = 0;
        cpu.pc = get_pair(gc_ram + cpu.sp + 2);
        cpu.sp += 4;
    } else {
        cycles *= cpu.cycles / POLL_CYCLES;
    }
    cpu.cycles -= cycles;
    cpu.last_cycles = 10;
    return 1;
}

/* The kernel ABI dispatcher is a native table lookup. Keep its scratch
 * pointer and flags observable and stop at the same interrupt boundary. */
static int run_bios_dispatch(void) {
    enum { CLR_SHIFT = 12, LOOKUP_STORE = 28, POP_JUMP = 23 };
    const int cycles = CLR_SHIFT + LOOKUP_STORE + POP_JUMP;
    if (cpu.cycles < cycles || !ram_stack(2)) return 0;
    uint8_t *reg = &cpu.reg[cpu.ps0 & 0xf8];
    unsigned offset = 0x1da4 + 2 * reg[7];
    if (offset >= 0x1fff) return 0;
    const uint8_t *entry = gc_rom_windows[0] + offset;
    shift8(6, reg[7]);
    shift8(3, 0);
    gc_ram[0x12a] = entry[0];
    gc_ram[0x12b] = entry[1];
    reg[6] = gc_ram[cpu.sp++];
    reg[7] = gc_ram[cpu.sp++];
    cpu.pc = get_pair(entry);
    cpu.cycles -= cycles;
    cpu.last_cycles = 15;
    return 1;
}

/* Native entry and return for the external BIOS timer-1 callback. Its
 * registers and stack remain visible to the original cartridge handlers. */
static int run_bios_timer(uint16_t at) {
    if (cpu.yield || gc_ram[0x25] != 2) return 0;
    if (at == 0x2133) {
        const int cycles = 35;
        if (cpu.cycles < cycles) return 0;
        gc_ram[0xa4] = cpu.ps0;
        cpu.ps0 = 0x38;
        cpu.reg[0x38 + 14] = gc_ram[0x26];
        gc_write(0x26, gc_ram[0xa6]);
        cpu.pc = get_pair(gc_ram + 0x102);
        cpu.cycles -= cycles;
        cpu.last_cycles = 15;
        return 1;
    }
    const int cycles = 20;
    if (cpu.cycles < cycles || !ram_stack(3)) return 0;
    gc_write(0x26, cpu.reg[(cpu.ps0 & 0xf8) + 14]);
    cpu.ps0 = gc_ram[0xa4];
    cpu.ps1 = gc_ram[cpu.sp++];
    cpu.pc = get_pair(gc_ram + cpu.sp);
    cpu.sp += 2;
    cpu.cycles -= cycles;
    cpu.last_cycles = 8;
    return 1;
}

/* Two SDK PCM decoders use the same operation: apply the signed
 * differential nibble, refresh the codebook state, and saturate the DAC.
 * The port clocks the actual DAC write in the preceding cartridge block. */
static int run_pcm_delta(uint16_t join) {
    if (cpu.yield || gc_ram[0x25] != 2 || cpu.cycles < 74) return 0;
    uint8_t *reg = &cpu.reg[cpu.ps0 & 0xf8];
    unsigned negative = reg[0] & 1;
    uint8_t index = (uint8_t)((((reg[0] >> 1) & 7) | reg[1]) << 1);
    const uint8_t *codebook = gc_rom_windows[0] + 0x16d4 + index;
    reg[12] = 0;
    reg[13] = index;
    reg[0] = codebook[0];
    reg[1] = codebook[1];
    uint8_t old = gc_ram[0xb0];
    uint8_t result = negative ? sub8(old, reg[0], 0, 1) : add8(old, reg[0], 0);
    int clipped = (cpu.ps1 & SM_FC) != 0;
    gc_ram[0xb0] = clipped ? (negative ? 0 : 255) : result;
    /* SRL, MOVM, MOV, BR C, SLL, CLR, indexed MOVW, ADD/SUB, JMP NC. */
    int cycles = negative ? 64 : 60;
    if (clipped) cycles += negative ? 10 : 4;
    cpu.pc = join;
    cpu.cycles -= cycles;
    cpu.last_cycles = !negative && clipped ? 4 : 6;
    return 1;
}

static inline uint8_t *plain_byte(uint8_t *reg, uint8_t address) {
    if (address < 0x10) return reg + address;
    if (address >= 0x80) return gc_ram + address;
    return 0;
}

/* Execute common ROM instructions without fetching operands through the
 * memory bus. All memory operands in a block must be ordinary RAM.
 * Returning at the first I/O or unsupported instruction retains the
 * interpreter's exact instruction boundaries and timing side effects. */
static void run_rom_block(uint16_t at) {
    uint16_t pc = at;
    unsigned window = (pc >> 13) - 1;
    const uint8_t *code = gc_rom_windows[window];
    uint8_t *reg = &cpu.reg[cpu.ps0 & 0xf8];
    uint16_t sp = cpu.sp;
    int left = cpu.cycles;
    unsigned cost = cpu.last_cycles;
    for (;;) {
        unsigned offset = pc & 0x1fff;
        if (left <= 0 || (unsigned)((pc >> 13) - 1) != window || offset > 0x1ffc) break;
        const uint8_t *op = code + offset;
        unsigned kind = op[0];
        if (kind >= 0xd0 && kind <= 0xdf) {
            int taken = cond(kind & 15);
            pc = (uint16_t)(pc + 2 + (taken ? (int8_t)op[1] : 0));
            cost = taken ? 8 : 4;
        } else if (kind >= 0x90 && kind <= 0x9f) {
            pc = cond(kind & 15) ? get_pair(op + 1) : (uint16_t)(pc + 3);
            cost = 6;
        } else if (kind >= 0x80 && kind <= 0xaf) {
            uint8_t *byte = plain_byte(reg, op[1]);
            if (!byte) break;
            unsigned mask = 1u << (kind & 7);
            if (kind >= 0xa0) {
                *byte = (uint8_t)(kind & 8 ? *byte | mask : *byte & ~mask);
                pc += 2;
                cost = 4;
            } else {
                if (pc == 0x43f3 && gc_idle_hints) break;
                int taken = !!(kind & 8) == !!(*byte & mask);
                pc = (uint16_t)(pc + 3 + (taken ? (int8_t)op[2] : 0));
                cost = taken ? 10 : 6;
            }
        } else if (kind >= 0xb0 && kind <= 0xbf) {
            uint8_t *byte = plain_byte(reg, op[1]);
            if (!byte) break;
            if (kind & 8) *byte = reg[kind & 7];
            else reg[kind & 7] = *byte;
            pc += 2;
            cost = 4;
        } else if (kind >= 0xc0 && kind <= 0xc7) {
            reg[kind & 7] = op[1];
            pc += 2;
            cost = 2;
        } else if (kind >= 0x78 && kind <= 0x7f) {
            set_pair(reg + pair_reg[kind & 7], get_pair(op + 1));
            pc += 3;
            cost = 6;
        } else if (kind >= 0x70 && kind <= 0x77) {
            int taken = --reg[kind & 7] != 0;
            pc = (uint16_t)(pc + 2 + (taken ? (int8_t)op[1] : 0));
            cost = taken ? 10 : 6;
        } else if (kind == 0x49) {
            if (!(cpu.sys & 0x40) || sp < 0x82 || sp > 0x1000) break;
            uint16_t return_pc = (uint16_t)(pc + 3);
            gc_ram[--sp] = (uint8_t)return_pc;
            gc_ram[--sp] = (uint8_t)(return_pc >> 8);
            pc = get_pair(op + 1);
            cost = 12;
        } else if (kind == 0xf8) {
            if (!(cpu.sys & 0x40) || sp < 0x80 || sp > 0x0ffe) break;
            pc = get_pair(gc_ram + sp);
            sp += 2;
            cost = 10;
        } else if (kind < 0x0e) {
            uint8_t *byte = plain_byte(reg, op[1]);
            if (!byte) break;
            *byte = unary(kind, *byte);
            pc += 2;
            cost = 4;
        } else if (kind == 0x48 || kind == 0x58 || kind == 0x50) {
            uint8_t *destination = plain_byte(reg, op[2]);
            if (!destination) break;
            if (kind == 0x48) {
                const uint8_t *source = plain_byte(reg, op[1]);
                if (!source) break;
                *destination = *source;
            } else if (kind == 0x58) {
                *destination = op[1];
            } else {
                sub8(*destination, op[1], 0, 0);
            }
            pc += 3;
            cost = kind == 0x48 ? 6 : 4;
        } else if (kind >= 0xfa && kind <= 0xfe) {
            if (kind == 0xfd && cpu.pending) break;
            if (kind == 0xfa) cpu.ps1 &= (uint8_t)~SM_FC;
            else if (kind == 0xfb) cpu.ps1 ^= SM_FC;
            else if (kind == 0xfc) cpu.ps1 |= SM_FC;
            else if (kind == 0xfd) cpu.ps1 |= SM_FI;
            else cpu.ps1 &= (uint8_t)~SM_FI;
            ++pc;
            cost = 2;
        } else {
            break;
        }
        left -= (int)cost;
    }
    if (left == cpu.cycles) return;
    cpu.pc = pc;
    cpu.sp = sp;
    cpu.cycles = left;
    cpu.last_cycles = (uint8_t)cost;
}

static inline uint8_t read_rle_byte(uint8_t *reg) {
    uint16_t source = get_pair(reg);
    set_pair(reg, (uint16_t)(source + 1));
    return rb(source);
}

/* External BIOS page 5, 5BEE–5C1A. Translate the inner RLE loop one
 * output byte at a time. Each iteration charges the executed path's
 * cycles, leaving interrupts and I/O to the scheduler. */
static void run_bios_rle(void) {
    uint8_t *reg = &cpu.reg[cpu.ps0 & 0xf8];
    do {
        uint16_t destination = get_pair(reg + 2);
        if (destination < 0xfc00) return;
        uint16_t run = get_pair(reg + 6);
        int cycles = 8; /* CMPW RR06,#0 */
        sub16(run, 0, 0, 0);
        if (run) {
            set_pair(reg + 6, sub16(run, 1, 0, 1));
            cycles += 4 + 8 + 8; /* BR Z, DECW, BR T */
        } else {
            reg[4] = read_rle_byte(reg);
            cycles += 8 + 12; /* BR Z, MOV R4,@RR0+ */
            if (reg[10] & 8) {
                cycles += 10; /* BBS taken, literal */
            } else {
                cycles += 6 + 4; /* BBS untaken, CMP R4,#C0 */
                sub8(reg[4], 0xc0, 0, 0);
                if (reg[4] == 0xc0) {
                    reg[7] = read_rle_byte(reg);
                    reg[6] = read_rle_byte(reg);
                    reg[4] = read_rle_byte(reg);
                    set_pair(reg + 6, sub16(get_pair(reg + 6), 1, 0, 1));
                    cycles += 8 + 3 * 12 + 8; /* BR Z, long run, DECW */
                } else if (reg[4] < 0xc0) {
                    cycles += 4 + 8; /* BR Z untaken, BR C taken */
                } else {
                    reg[4] = logic8((uint8_t)(reg[4] & 0x3f));
                    reg[7] = unary(9, reg[4]);
                    reg[4] = read_rle_byte(reg);
                    cycles += 4 + 4 + 6 + 4 + 4 + 12 + 8; /* short run */
                }
            }
        }
        gc_ext[destination - 0xe000] = reg[4];
        set_pair(reg + 2, (uint16_t)(destination + 1));
        --reg[5];
        cpu.last_cycles = reg[5] ? 10 : 6;
        cpu.cycles -= cycles + 12 + cpu.last_cycles; /* MOV @RR2+,R4, DBNZ */
        if (!reg[5]) {
            cpu.pc = 0x5c1b;
            return;
        }
    } while (cpu.cycles >= 112);
}
#endif

IWRAM_CODE void sm8500_run(void) {
    cpu.yield = 0;
    unsigned interrupt_state = 16;
    while (cpu.cycles > 0 && !cpu.trapped && !cpu.yield) {
        if (cpu.pending) {
            /* Request/enable writes end the slice. Within it only the
             * interrupt mask and priority can make a pending line eligible. */
            unsigned state = (cpu.ps0 & 7) | ((cpu.ps1 & SM_FI) << 3);
            if (state != interrupt_state) {
                interrupt_state = state;
                take_interrupts();
            }
        }
        if (cpu.halted || cpu.stopped) return;
        uint16_t at = cpu.pc;
#if !defined(SM8500_REFERENCE) && !defined(SM8500_PROFILE)
        if (at == 0x3d90 && gc_ram[0x25] == 2 && !cpu.yield && run_bios_dispatch()) continue;
        if ((at == 0x2133 || at == 0x2142) && run_bios_timer(at)) continue;
        if (at == 0x35a8 && run_pcm_delta(0x35c3)) continue;
        if (at == 0x5ca9 && gc_ram[0x26] == 0x80 && run_pcm_delta(0x5cc4)) continue;
        if (at == 0x43ce && gc_ram[0x26] == 5 && !cpu.yield && run_bios_wait()) continue;
        if (at == 0x5bee && gc_ram[0x26] == 5 && !cpu.yield && cpu.cycles >= 112) {
            run_bios_rle();
            if (cpu.pc != at || cpu.cycles < 112) continue;
        }
#endif
#ifdef SM8500_PROFILE
        sm8500_profile(at);
#endif
        uint8_t op = fetch(), m, d, a1, a2;
#if !defined(SM8500_REFERENCE) && !defined(SM8500_PROFILE)
        /* The pending lines were serviced above. Plain RAM operations
         * leave their eligibility unchanged until the next instruction slice. */
        if ((op < 0x0e || op >= 0x48) && op != 0xff && !cpu.yield && at >= 0x2000 && at < 0xa000) {
            int before = cpu.cycles;
            run_rom_block(at);
            if (cpu.cycles != before) continue;
        }
#endif
        uint16_t p, t;
        int cyc = -1;   /* fixed timing; otherwise two cycles per operand or data access */
        bus = 0;
        if (op <= 0x0f) {
            uint8_t r = fetch(), v = rb(r);
            if (op == 0x0e) push8(v);
            else if (op == 0x0f) wb(r, pop8());
            else wb(r, unary(op, v));
        } else if (op <= 0x17) {
            m = fetch();
            if (!(m & 0xc0)) alu8(op, (m >> 3) & 7, rb(m & 7));
        } else switch (op) {
        case 0x18: a1 = fetch(); ww(a1, add16(rw(a1), 1, 0)); break;
        case 0x19: a1 = fetch(); ww(a1, sub16(rw(a1), 1, 0, 1)); break;
        case 0x1a: case 0x1b: {
            m = fetch();
            uint8_t pr = (m & 0xc0) ? m : (m >> 3) & 7;
            int sub = (m & 0xc0) ? 0 : (m & 7);
            uint16_t target = rb(pr);
            uint8_t v = rb(target);
            if (op == 0x1b && sub == 6) push8(v);
            else if (op == 0x1b && sub == 7) wb(target, pop8());
            else wb(target, unary(sub + (op == 0x1b ? 8 : 0), v));
            break;
        }
        case 0x1c: case 0x1d: {
            m = fetch(); uint8_t disp = fetch();
            p = (m & 0x38) ? (uint16_t)(disp + rb((m >> 3) & 7)) : (uint16_t)(0xff00 + disp);
            uint8_t v = rb(p), bit = (uint8_t)(1 << (m & 7));
            wb(p, op == 0x1c ? (uint8_t)(v & ~bit) : (uint8_t)(v | bit));
            break;
        }
        case 0x1e: a1 = fetch(); push16(rw(a1)); break;
        case 0x1f: a1 = fetch(); ww(a1, pop16()); break;
        case 0x20: case 0x21: case 0x22: case 0x23: case 0x24: case 0x25: case 0x26: case 0x27:
            p = ea_byte_pointer(&d); alu8(op, d, rb(p)); break;
        case 0x28: p = ea_byte_pointer(&d); wb(d, rb(p)); break;
        case 0x29: p = ea_byte_pointer(&d); wb(p, rb(d)); break;
        case 0x2a: case 0x2b: {
            m = fetch(); uint8_t disp = fetch(); int8_t off = (int8_t)fetch();
            p = (m & 0x38) ? (uint16_t)(disp + rb((m >> 3) & 7)) : (uint16_t)(0xff00 + disp);
            int set = (rb(p) >> (m & 7)) & 1;
            cyc = 10;
            if (op == 0x2a ? !set : set) { cpu.pc = (uint16_t)(cpu.pc + off); cyc = (m & 0x38) ? 14 : 16; }
            break;
        }
        case 0x2c: a1 = fetch(); t = rw(a1); ww(a1, (t & 0x80) ? (uint16_t)(t | 0xff00) : (uint16_t)(t & 0xff)); break;
        case 0x2e: cpu.ps0 = fetch(); bus++; break;
        case 0x2f: a1 = fetch(); a2 = fetch(); cpu.ps1 &= (uint8_t)~(SM_FV | SM_FZ);
            if (!(rb(a1) & a2)) cpu.ps1 |= SM_FZ; break;
        case 0x30: case 0x31: case 0x32: case 0x33: case 0x34: case 0x35: case 0x36: case 0x37:
            p = ea_word_pointer(&d, 1); alu8(op, d, rb(p)); break;
        case 0x38: p = ea_word_pointer(&d, 1); wb(d, rb(p)); break;
        case 0x39: p = ea_word_pointer(&d, 1); wb(p, rb(d)); break;
        case 0x3a: p = ea_word_pointer(&d, 2); ww(pair_reg[d], rw(p)); break;
        case 0x3b: p = ea_word_pointer(&d, 2); ww(p, rw(pair_reg[d])); break;
        case 0x3c: m = fetch(); if (!(m & 0xc0)) ww(pair_reg[(m >> 3) & 7], rw(pair_reg[m & 7])); break;
        case 0x3e: case 0x3f:
            m = fetch();
            if (!(m & 0xc0)) {
                t = rw(pair_reg[m & 7]);
                cyc = op == 0x3e ? 7 : (cpu.sys & 0x40) ? 14 : 11;
            } else if ((m & 0xc0) == 0x40) {
                uint16_t e = fetchw();
                int indexed = (m & 0x38) != 0;
                if (indexed) e = (uint16_t)(e + rb((m >> 3) & 7));
                t = rw(e);
                cyc = op == 0x3e ? (indexed ? 19 : 15)
                    : (cpu.sys & 0x40) ? (indexed ? 26 : 22) : (indexed ? 23 : 19);
            } else { cpu.trapped = 1; cpu.trap_pc = at; return; }
            if (op == 0x3f) push16(cpu.pc);
            cpu.pc = t;
            break;
        case 0x40: case 0x41: case 0x42: case 0x43: case 0x44: case 0x45: case 0x46: case 0x47:
            a1 = fetch(); a2 = fetch(); alu8(op, a2, rb(a1)); break;
        case 0x48: a1 = fetch(); a2 = fetch(); wb(a2, rb(a1)); break;
        case 0x49: t = fetchw(); push16(cpu.pc); cpu.pc = t; cyc = (cpu.sys & 0x40) ? 12 : 10; break;
        case 0x4a: a1 = fetch(); a2 = fetch(); ww(a2, rw(a1)); break;
        case 0x4b: a1 = fetch(); t = fetchw(); ww(a1, t); break;
        case 0x4c: case 0x4d: {
            a1 = fetch(); a2 = fetch();
            uint16_t r = (uint16_t)(rb(a2 | 1) * (op == 0x4c ? rb(a1) : a1));
            ww(a2, r);
            cpu.ps1 &= (uint8_t)~(SM_FZ | SM_FV);
            if (!r) cpu.ps1 |= SM_FZ;
            cyc = 24;
            break;
        }
        case 0x4e: {
            a1 = fetch(); a2 = fetch(); uint8_t bit = (uint8_t)(1 << (a1 & 7));
            if ((a1 & 0xc0) == 0x40) { uint8_t v = rb(a2); wb(a2, (cpu.ps1 & SM_FB) ? (uint8_t)(v | bit) : (uint8_t)(v & ~bit)); }
            else if (!(a1 & 0xc0)) { cpu.ps1 &= (uint8_t)(SM_FC | SM_FS | SM_FD | SM_FH | SM_FI); cpu.ps1 |= (rb(a2) & bit) ? SM_FB : SM_FZ; }
            break;
        }
        case 0x4f: {
            a1 = fetch(); a2 = fetch(); uint8_t bit = a1 & 7;
            uint8_t s1 = (uint8_t)(rb(a2) & (1 << bit)), s2 = (uint8_t)(((cpu.ps1 & SM_FB) >> 1) << bit);
            switch (a1 & 0xc0) {
            case 0x00: cpu.ps1 &= (uint8_t)~(SM_FZ | SM_FV); if (s1 == s2) cpu.ps1 |= SM_FZ; break;
            case 0x40: cpu.ps1 &= (uint8_t)~(SM_FZ | SM_FV | SM_FB); cpu.ps1 |= (s1 & s2) ? SM_FB : SM_FZ; break;
            case 0x80: cpu.ps1 &= (uint8_t)~(SM_FZ | SM_FV | SM_FB); cpu.ps1 |= (s1 | s2) ? SM_FB : SM_FZ; break;
            default: cpu.ps1 &= (uint8_t)~(SM_FZ | SM_FV | SM_FB); cpu.ps1 |= (s1 ^ s2) ? SM_FB : SM_FZ; break;
            }
            break;
        }
        case 0x50: case 0x51: case 0x52: case 0x53: case 0x54: case 0x55: case 0x56: case 0x57:
            a1 = fetch(); a2 = fetch(); alu8(op, a2, a1); break;
        case 0x58: a1 = fetch(); a2 = fetch(); wb(a2, a1); break;
        case 0x5a: case 0x5b: {
            m = fetch(); uint16_t pair = pair_reg[m & 7]; uint8_t imm;
            switch (m & 0xc0) {
            case 0x00: p = rw(pair); imm = fetch(); break;
            case 0x40: p = rw(pair); ww(pair, (uint16_t)(p + 1)); imm = fetch(); break;
            case 0x80: { uint8_t disp = fetch(); p = (uint16_t)(rw(pair) + disp); imm = fetch(); } break;
            default: p = (uint16_t)(rw(pair) - 1); ww(pair, p); imm = fetch(); break;
            }
            if (op == 0x5a) sub8(rb(p), imm, 0, 0); else wb(p, imm);
            break;
        }
        case 0x5c: {
            a1 = fetch(); a2 = fetch(); cpu.ps1 &= (uint8_t)~(SM_FZ | SM_FV);
            uint8_t dv = rb((uint16_t)(a1 + 1));
            if (dv) { uint16_t n = rw(a2), q = (uint16_t)(n / dv); wb(a1, (uint8_t)(n % dv)); ww(a2, q); if (!q) cpu.ps1 |= SM_FZ; }
            else cpu.ps1 |= SM_FV;
            cyc = 47;
            break;
        }
        case 0x5d:
            a1 = fetch(); a2 = fetch(); cpu.ps1 &= (uint8_t)~(SM_FZ | SM_FV);
            if (a1) { uint16_t q = (uint16_t)(rw(a2) / a1); ww(a2, q); if (!q) cpu.ps1 |= SM_FZ; }
            else cpu.ps1 |= SM_FV;
            cyc = 44;
            break;
        case 0x5e: a1 = fetch(); m = fetch(); a2 = fetch(); wb(a1, (uint8_t)((rb(a1) & m) | rb(a2))); break;
        case 0x5f: a1 = fetch(); m = fetch(); a2 = fetch(); wb(a1, (uint8_t)((rb(a1) & m) | a2)); break;
        case 0x60: case 0x61: case 0x62: case 0x63: case 0x64: case 0x65: case 0x66: case 0x67:
            a1 = fetch(); a2 = fetch(); alu16(op, a2, rw(a1)); break;
        case 0x68: case 0x69: case 0x6a: case 0x6b: case 0x6c: case 0x6d: case 0x6e: case 0x6f:
            a1 = fetch(); t = fetchw(); alu16(op, a1, t); break;
        case 0x70: case 0x71: case 0x72: case 0x73: case 0x74: case 0x75: case 0x76: case 0x77: {
            int8_t off = (int8_t)fetch(); uint8_t v = (uint8_t)(rb(op & 7) - 1);
            wb(op & 7, v);
            cyc = 6;
            if (v) { cpu.pc = (uint16_t)(cpu.pc + off); cyc = 10; }
            break;
        }
        case 0x78: case 0x79: case 0x7a: case 0x7b: case 0x7c: case 0x7d: case 0x7e: case 0x7f:
            t = fetchw(); ww(pair_reg[op & 7], t); break;
        default:
            if (op >= 0x80 && op <= 0x8f) {
                uint8_t r = fetch(); int8_t off = (int8_t)fetch();
                int set = (rb(r) >> (op & 7)) & 1;
                cyc = 6;
                if ((op & 8) ? set : !set) {
                    cpu.pc = (uint16_t)(cpu.pc + off); cyc = 10;
                    if (off < 0 && gc_idle_loop(at, cpu.pc)) { cpu.cycles -= cyc; cpu.halted = 1; return; }
                }
            } else if (op >= 0x90 && op <= 0x9f) {
                t = fetchw(); if (cond(op & 15)) cpu.pc = t;
                cyc = 6;
            } else if (op >= 0xa0 && op <= 0xaf) {
                uint8_t r = fetch(), v = rb(r), bit = (uint8_t)(1 << (op & 7));
                wb(r, (op & 8) ? (uint8_t)(v | bit) : (uint8_t)(v & ~bit));
            } else if (op >= 0xb0 && op <= 0xb7) { uint8_t r = fetch(); wb(op & 7, rb(r)); }
            else if (op >= 0xb8 && op <= 0xbf) { uint8_t r = fetch(); wb(r, rb(op & 7)); }
            else if (op >= 0xc0 && op <= 0xc7) { uint8_t i = fetch(); wb(op & 7, i); }
            else if (op >= 0xc8 && op <= 0xcf) { uint8_t i = fetch(); wb((uint16_t)(0x10 + (op & 7)), i); }
            else if (op >= 0xd0 && op <= 0xdf) {
                int8_t off = (int8_t)fetch();
                cyc = 4;
                if (cond(op & 15)) { cpu.pc = (uint16_t)(cpu.pc + off); cyc = 8; }
            } else if (op >= 0xe0 && op <= 0xef) {
                uint8_t i = fetch(); push16(cpu.pc); cpu.pc = (uint16_t)(0x1000 | (op & 15) << 8 | i);
                cyc = (cpu.sys & 0x40) ? 12 : 9;
            } else switch (op) {
                case 0xf0: cpu.stopped = 1; break;
                case 0xf1: cpu.halted = 1; break;
                case 0xf8: cpu.pc = pop16(); cyc = (cpu.sys & 0x40) ? 10 : 8; break;
                case 0xf9: cpu.ps1 = pop8(); cpu.pc = pop16(); cyc = 8; break;
                case 0xfa: cpu.ps1 &= (uint8_t)~SM_FC; break;
                case 0xfb: cpu.ps1 ^= SM_FC; break;
                case 0xfc: cpu.ps1 |= SM_FC; break;
                case 0xfd: cpu.ps1 |= SM_FI; break;
                case 0xfe: cpu.ps1 &= (uint8_t)~SM_FI; break;
                case 0xff:
#if !defined(SM8500_REFERENCE) && !defined(SM8500_PROFILE)
                    if (!cpu.yield && run_delay(at)) continue;
#endif
                    break;
                default: cpu.trapped = 1; cpu.trap_pc = at; return;
            }
        }
        if (cyc < 0) { cyc = 2 * (bus - 1); if (cyc < 2) cyc = 2; }
        cpu.cycles -= cyc;
        cpu.last_cycles = (uint8_t)cyc;
        /* Return at HALT so the scheduler can start an armed blit before any wake-up. */
        if (cpu.halted || cpu.stopped) return;
    }
}
